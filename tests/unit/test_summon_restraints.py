"""Real restraint receipts around honest independent summoned-body views."""
from copy import copy
from dataclasses import fields, replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.unit.test_companion_weighted_net import Preparation, release, reserve, throw
from tests.unit.test_faith_prayer_conditions import source as prayer_source
from tests.unit.test_pc_weighted_net import source as net_source
from towr.domain.action_execution_models import AttackActionExecutionRequest
from towr.domain.armour_models import ArmourLoadout, ShieldKind
from towr.domain.attack_models import AttackRequest, DamageImpactSpec
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_action_models import execute_faith_prayer, faith_prayer_declaration
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_summon_models import SummonedNpcSource, initial_summoned_npc_state
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_briarroot_models import (
    BriarrootWeaponKind, PcBriarrootBinding, PcBriarrootReleaseProof,
    apply_briarroot_release, apply_briarroot_update, briarroot_allows_give_ground,
    briarroot_recovery_options, build_briarroot_release, expected_briarroot_update,
    external_briarroot_conditions, validate_briarroot_bindings,
)
from towr.domain.pc_generated_equipment import npc_protection_test
from towr.domain.pc_melee_result_models import PcAttackProof, initial_pc_melee_state
from towr.domain.pc_summon_tactics_models import summon_test_request
from towr.domain.pc_weighted_net_models import (
    PcNetLocation, PcNetRecoverKind, selected_weighted_net_recovery,
    weighted_net_for_actor, weighted_net_recovery_options, weighted_net_has_usable_attack,
)
from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
from towr.domain.protection_models import ProtectionPreparationRequest, ProtectionTestOption
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import KernelAttackRequest
from towr.domain.test_models import InlineProfile, Skill
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionKind, CombatActionSlotRequest, CombatTurnStartRequest,
)
from towr.rules.attack_action_execution import execute_attack_action
from towr.rules.protection_preparation import prepare_protection
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.turn_resolution import reserve_combat_action_slot, start_combat_turn


def prepared(*, npcs=1, shield=False, summoner='pc1', wounded=False):
    scenario = net_source(distance=RangedWeaponRange.CLOSE, npcs=npcs)
    if shield:
        source = scenario.enemies[0].definition.generated_components
        enemy = replace(source, weapons=initial_generated_weapons(GeneratedWeapon.STAFF),
            throwing=None, ballistic_skill=None, armour=ArmourLoadout(shield=ShieldKind.BRIARROOT)).participant('minion1')
        scenario = replace(scenario, enemies=(enemy, *scenario.enemies[1:]))
    original = initial_pc_melee_state(scenario)
    template = prayer_source(PrayerId.HOWL_OF_THE_WOLF)
    ledger = replace(template.payment.source_request.observance,
        source=replace(template.observance.source, actor_id=summoner, battle_id=scenario.id))
    clock = original.round_state
    if summoner in scenario.npc_activation_order:
        clock = replace(clock, completed_turn_entity_ids=scenario.player_activation_order)
    turn = start_combat_turn(CombatTurnStartRequest('actual:prayer:turn', clock, summoner))
    reserved = reserve_combat_action_slot(CombatActionSlotRequest('actual:prayer:reserve', turn.state,
        summoner, faith_prayer_declaration(PrayerId.HOWL_OF_THE_WOLF), ActionSlotGrant.STANDARD))
    activation = replace(template.activation, actor_id=summoner, battle_id=scenario.id,
        target_ids=(summoner,), instance_id='actual:howl:'+summoner, activation_turn_id=turn.request_id,
        activation_action_id='actual:prayer', source=ledger.miracles.access)
    payment = execute_faith_prayer(replace(template.payment.source_request, id='actual:prayer',
        observance=ledger, round_state=reserved.state, turn_start=turn, activation=activation))
    creature = SummonedNpcSource(PaidPrayerEffectSource(payment, ledger, original.battlefield))
    row = initial_summoned_npc_state(creature)
    if wounded:
        row = replace(row, snapshot=replace(row.snapshot, state=replace(row.snapshot.state,
            injury=replace(row.snapshot.state.injury, wounds=1,
                conditions=ConditionState(frozenset((Condition.DRAINED,)))))))
    values = {item.name:getattr(original,item.name) for item in fields(original)}
    values.update(summons=(row,), battlefield=replace(creature.initial_battlefield,
        spatial=replace(creature.initial_battlefield.spatial, round_number=2)), exited_npc_ids=())
    return Preparation(**values), creature.actor_id


def natural_defended(*, attack_id='clamping_jaws', npcs=1):
    state, actor = prepared(shield=True, npcs=npcs)
    state.battlefield = with_actor_placement(state.battlefield,actor,
        state.battlefield.spatial.placement_for(actor).zone_id,close_to_ids=('minion1',))
    reserve(state,actor,CombatActionKind.ATTACK)
    profile = next(profile for profile in state.summons[0].source.definition.attacks if profile.id==attack_id)
    test = summon_test_request(state,actor,'actual:natural:test',Skill.MELEE,attack=True)
    attack = AttackRequest('actual:natural',test,None,
        DamageImpactSpec(profile.damage,state.enemy('minion1').state.current_resilience),True,False)
    defence_profile, defender = npc_protection_test(state,'minion1',actor,'actual:defence')
    protection = prepare_protection(ProtectionPreparationRequest('actual:prepared-defence','minion1',attack,
        Skill.MELEE,True,False,True,True,defence_profile.skill,
        (ProtectionTestOption('minion1',defence_profile.skill,defender),)))
    target=state.enemy('minion1')
    kernel=KernelAttackRequest('actual:natural:kernel','minion1',protection.attack,
        target.definition.injury_policy,target.state.injury,False,False)
    request=AttackActionExecutionRequest('actual:natural:execute',state.round_state,actor,'minion1',1,kernel)
    execution=execute_attack_action(request,SequenceRandom([10]*3+[1]*defender.profile.base_dice))
    intent=PcAttackWeaponIntent('actual:natural',actor,'minion1',Skill.MELEE,None,defence_profile.skill,
        None,defence_profile)
    proof=PcAttackProof(request,protection,execution,None,weapon_intent=intent)
    state.round_state=execution.state
    state.history=(proof,)
    reaction=expected_briarroot_update(state)
    if reaction is None:raise AssertionError('actual successful Shield Defence did not bind the natural attack')
    for name,value in apply_briarroot_update(state,reaction).items():setattr(state,name,value)
    state.history=(*state.history,reaction)
    return state, actor, reaction


class SummonRestraintTests(TestCase):
    def test_normal_attack_queries_admit_actual_summon_and_keep_unknown_actor_guard(self):
        state,actor=prepared()
        self.assertTrue(briarroot_allows_give_ground(state,actor))
        self.assertEqual(external_briarroot_conditions(state,actor),frozenset())
        with self.assertRaises(ValueError):briarroot_allows_give_ground(state,'foreign')

    def test_real_net_throw_and_own_brawn_release_preserve_wound_drained_without_hands_or_fate(self):
        state,actor=prepared(wounded=True)
        bound,_=throw(state,'minion1',actor)
        item=weighted_net_for_actor(bound,'minion1')
        reserve(bound,actor,CombatActionKind.RECOVER)
        options=weighted_net_recovery_options(bound,actor)
        self.assertEqual(tuple(option.kind for option in options),(PcNetRecoverKind.RELEASE,))
        self.assertTrue(weighted_net_has_usable_attack(bound,actor))
        proof,updates=release(bound,actor,item)
        self.assertEqual(proof.request.choice.test.profile,InlineProfile(5,3))
        self.assertIsNone(proof.fate_decline)
        injury=updates['summons'][0].snapshot.state.injury
        self.assertEqual(injury.wounds,1)
        self.assertTrue(injury.conditions.has(Condition.DRAINED))
        self.assertFalse(injury.conditions.has(Condition.BURDENED))
        self.assertIs(proof.item.location,PcNetLocation.FREE)

    def test_automatic_existing_ally_selects_real_release_for_active_movement_blocked_wolf(self):
        state,actor=prepared()
        bound,_=throw(state,'minion1',actor)
        zone=bound.battlefield.spatial.placement_for(actor).zone_id
        adjacent=bound.battlefield.spatial.graph.adjacent_zone_ids(zone)[0]
        bound.battlefield=with_actor_placement(bound.battlefield,'minion1',adjacent)
        bound.battlefield=with_actor_placement(bound.battlefield,'pc2',zone,close_to_ids=(actor,))
        reserve(bound,'pc2',CombatActionKind.RECOVER)
        selected=selected_weighted_net_recovery(bound,'pc2')
        self.assertIsNotNone(selected)
        self.assertEqual(selected.target_id,actor)
        self.assertIs(selected.kind,PcNetRecoverKind.RELEASE)
        reserve(bound,actor,CombatActionKind.RECOVER)
        self.assertEqual(selected_weighted_net_recovery(bound,actor).target_id,actor)

    def test_releasing_one_net_preserves_second_net_and_independent_actual_natural_binding(self):
        state,actor=prepared(npcs=2)
        bound,_=throw(state,'minion1',actor)
        both,_=throw(bound,'minion2',actor)
        _,updates=release(both,actor,weighted_net_for_actor(both,'minion1'))
        self.assertTrue(updates['summons'][0].snapshot.state.injury.conditions.has(Condition.BURDENED))
        single,_=throw(state,'minion1',actor)
        single.briarroot_bindings=(PcBriarrootBinding('prepared:independent-vines','minion1',actor,
            actor+':natural:clamping_jaws','prepared:natural-attack',0,kind=BriarrootWeaponKind.NATURAL),)
        _,updates=release(single,actor,weighted_net_for_actor(single,'minion1'))
        self.assertTrue(updates['summons'][0].snapshot.state.injury.conditions.has(Condition.BURDENED))

    def test_both_real_natural_attacks_bind_with_complete_printed_source_and_no_mount(self):
        for attack_id in ('clamping_jaws','rending_claws'):
            state,actor,reaction=natural_defended(attack_id=attack_id)
            with self.subTest(attack_id=attack_id):
                binding,=state.briarroot_bindings
                self.assertIs(binding.kind,BriarrootWeaponKind.NATURAL)
                self.assertEqual(binding.weapon_id,actor+':natural:'+attack_id)
                self.assertTrue(pc_actor_injury(state,actor).conditions.has(Condition.BURDENED))
                validate_briarroot_bindings(state)
                wrong=replace(binding,weapon_id=actor+':natural:'+
                    ('rending_claws' if attack_id=='clamping_jaws' else 'clamping_jaws'))
                changed=copy(state)
                changed.briarroot_bindings=(wrong,)
                changed.history=(state.history[0],replace(reaction,bindings=(wrong,)))
                with self.assertRaises(ValueError):validate_briarroot_bindings(changed)

    def test_own_real_briarroot_brawn_recover_updates_summon_and_preserves_a_net(self):
        for another_net in (False,True):
            state,actor,_=natural_defended(npcs=2)
            if another_net:state,_=throw(state,'minion2',actor)
            self.assertEqual(briarroot_recovery_options(state,actor),(state.briarroot_bindings[0].id,))
            reserve(state,actor,CombatActionKind.RECOVER)
            request=build_briarroot_release(state,state.briarroot_bindings[0].id)
            self.assertEqual(request.choice.test.profile,InlineProfile(5,3))
            result=execute_recover_action(request,SequenceRandom([1]*5))
            proof=PcBriarrootReleaseProof(request,result,state.briarroot_bindings[0].id,state.briarroot_bindings,())
            updates=apply_briarroot_release(state,proof)
            self.assertEqual(updates['summons'][0].snapshot.state.injury.conditions.has(Condition.BURDENED),another_net)
            self.assertEqual(updates['enemies'],state.enemies)

    def test_wrong_side_cannot_free_summon_and_unknown_natural_actor_cannot_gain_brawn(self):
        state,actor=prepared(summoner='minion1')
        state.briarroot_bindings=(PcBriarrootBinding('prepared:vines','pc1',actor,
            actor+':natural:clamping_jaws','prepared:natural',0,kind=BriarrootWeaponKind.NATURAL),)
        row=state.summons[0]
        state.summons=(replace(row,snapshot=replace(row.snapshot,state=replace(row.snapshot.state,
            injury=replace(row.snapshot.state.injury,conditions=ConditionState(frozenset((Condition.BURDENED,))))))),)
        self.assertEqual(briarroot_recovery_options(state,'pc2'),())
        self.assertEqual(briarroot_recovery_options(state,'minion1'),('prepared:vines',))
        self.assertEqual(weighted_net_recovery_options(state,'foreign'),())

"""Actual paid body sources with explicit K1 clocks and physical owner views.

Only birth is a native frame. Prepared own turns/Charge and injury inputs are
component fixtures, without a fabricated native journal or skipped admission.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.unit.test_companion_attack_wrappers import PreparedAttackView
from tests.unit.test_reinforcement_npc_inventory import pistol_creature
from tests.unit.test_summoned_attack_mechanics import first_attack
from towr.domain.charge_models import ChargeMovementRequest
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_summon_models import white_wolf_wound_application
from towr.domain.injury_models import ProfileNpcType,ProfileWoundRequest
from towr.domain.pc_actor_models import pc_actor_npc_update
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof,battlefield_after_manoeuvre
from towr.domain.pc_battlefield_movement_models import PcBattlefieldRecoverProof
from towr.domain.pc_generated_ranged_advice import npc_repeater_bonus
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,prepare_pc_melee_state,pc_melee_action_id,pc_selected_npc_attack_profile,prepare_pc_weapon_kernel,
)
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
from towr.domain.pc_summon_registry_models import pc_summon
from towr.domain.pc_summoned_attack_models import SummonedPinAndTearGrant
from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
from towr.domain.ranged_weapon_profiles import RangedWeaponRange,REPEATER_SHOOTING_BONUS_RULE_ID
from towr.domain.test_models import TestRequest
from towr.domain.turn_models import (
    ActionSlotGrant,CombatActionDeclaration,CombatActionKind,CombatActionSlotRequest,
    CombatRoundState,CombatTurnParticipant,CombatTurnStartRequest,ManoeuvreKind,
)
from towr.domain.weapon_catalog import WeaponKind
from towr.engine.pc_action_execution import _resolve_recover_step
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.charge_action_execution import execute_charge_movement
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.turn_resolution import reserve_combat_action_slot,start_combat_turn


def own_turn(state,actor,kind=CombatActionKind.ATTACK,*,round_number=2):
    side=state.enemy(actor).state.side
    opponent=state.enemy('minion1').state.side
    clock=CombatRoundState(round_number,(CombatTurnParticipant(actor,side),CombatTurnParticipant('minion1',opponent)))
    start=start_combat_turn(CombatTurnStartRequest('component:own:start',clock,actor))
    declaration=CombatActionDeclaration(kind,manoeuvre=ManoeuvreKind.CHARGE if kind is CombatActionKind.MANOEUVRE else None)
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('component:own:reserve',start.state,
        actor,declaration,ActionSlotGrant.STANDARD))
    values={name:getattr(state,name) for name in state.__dataclass_fields__}
    values['round_state']=reserved.state
    field=replace(state.battlefield,spatial=replace(state.battlefield.spatial,round_number=round_number))
    zone=field.spatial.placement_for(actor).zone_id
    values['battlefield']=with_actor_placement(field,actor,zone,close_to_ids=('minion1',))
    return PreparedAttackView(_base=state,**values)


def kernel(view,actor):
    identifier=pc_melee_action_id(view,actor)
    use=npc_attack_weapon_use(view,actor,'minion1')
    arguments={} if use is None else {'weapon_use':use}
    intent=build_pc_explicit_attack_weapon_intent(view,actor,'minion1',identifier,**arguments)
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    return prepare_pc_weapon_kernel(view,intent,identifier,charge=current_pc_charge(view,actor))[0]


class ReinforcementWolfHookTests(TestCase):
    @classmethod
    def setUpClass(cls):
        source=reinforcement_source();context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        gun=pistol_creature()
        weapon=replace(gun.weapons[0],kind=WeaponKind.REPEATER_PISTOL,initially_loaded=True)
        gun=replace(gun,gm_confirmation_id=context.gm_confirmation_id,weapons=(weapon,))
        specs=(*offer.reinforcements,replace(offer.reinforcements[1],id='repeater',npc=gun))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
            miracle_offers=(replace(offer,reinforcements=specs),))))
        cls.before=prepare_pc_melee_state(source)
        cls.birth=build_pc_miracle(cls.before,'pc',offer.id)
        cls.actual=PcMeleeStep(cls.before,cls.birth).state
        cls.wolf=cls.actual.reinforcements[0].source
        cls.shooter=cls.actual.reinforcements[2].source

    def test_arrived_claws_use_own_damage_fearsome_and_give_ground_without_a_howl_row(self):
        actor=self.wolf.actor_id
        view=own_turn(self.actual,actor)
        self.assertIsNone(pc_summon(view,actor))
        profile=pc_selected_npc_attack_profile(view,actor)
        self.assertEqual(profile.id,'rending_claws')
        prepared=kernel(view,actor)
        self.assertEqual(prepared.attack.impact_spec.damage,profile.damage)
        self.assertEqual(prepared.attack.impact_spec.damage.base,6)
        self.assertTrue(prepared.can_target_leave_zone)
        self.assertEqual(tuple(effect.rule_id for effect in prepared.attack.secondary_effects),
            (self.wolf.abilities.fearsome_rule_id,))

    def test_real_prepared_charge_selects_jaws_and_forbids_give_ground(self):
        actor=self.wolf.actor_id
        view=own_turn(self.actual,actor,CombatActionKind.MANOEUVRE)
        zone=view.battlefield.spatial.placement_for(actor).zone_id
        other=view.battlefield.spatial.graph.adjacent_zone_ids(zone)[0]
        view.battlefield=with_actor_placement(view.battlefield,'minion1',other)
        request=ChargeMovementRequest('component:charge',view.round_state,view.battlefield.spatial,
            actor,'minion1',1,self.wolf.profile.speed,ConditionState(),RangedWeaponRange.MEDIUM,False)
        result=execute_charge_movement(request,SequenceRandom(()))
        field=battlefield_after_manoeuvre(view,result,'minion1')
        charge=PcBattlefieldChargeProof(request,result,view.battlefield,field)
        view.history=(*view.history,charge);view.battlefield=field;view.round_state=result.round_state
        profile=pc_selected_npc_attack_profile(view,actor)
        self.assertEqual(profile.id,'clamping_jaws')
        prepared=kernel(view,actor)
        self.assertEqual(prepared.attack.impact_spec.damage.base,5)
        self.assertFalse(prepared.can_target_leave_zone)

    def test_actual_paid_wolf_pin_and_tear_slot_selects_claws(self):
        source,request,execution=first_attack(self.wolf)
        grant=SummonedPinAndTearGrant(source,request,execution)
        second=reserve_combat_action_slot(CombatActionSlotRequest(grant.slot_request_id,execution.state,
            grant.actor_id,CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,
            grant.rule_id,pin_and_tear=grant))
        view=own_turn(self.actual,self.wolf.actor_id)
        view.round_state=second.state
        self.assertEqual(pc_selected_npc_attack_profile(view,self.wolf.actor_id).id,'rending_claws')

    def test_engine_uses_actual_natural_recover_and_preserves_w1_drained(self):
        actor=self.wolf.actor_id
        view=own_turn(self.actual,actor,CombatActionKind.RECOVER)
        old=view.enemy(actor).state.injury
        request=ProfileWoundRequest('component:w1',ProfileNpcType.BRUTE,old,target_id=actor)
        result=resolve_profile_wound(request)
        drained=white_wolf_wound_application(self.wolf,request,result)
        injury=replace(result.state,conditions=ConditionState(frozenset((*drained.state.conditions,Condition.PRONE))))
        view.__dict__.update(pc_actor_npc_update(view,actor,injury=injury))
        proof=_resolve_recover_step(view,SequenceRandom(()),_Decisions())
        self.assertIs(type(proof),PcBattlefieldRecoverProof)
        self.assertEqual(proof.request.actor_id,actor)
        self.assertEqual(proof.injury.wounds,1)
        self.assertTrue(proof.injury.conditions.has(Condition.DRAINED))
        self.assertFalse(proof.injury.conditions.has(Condition.PRONE))
        self.assertIsNone(view.enemy(actor).state.weapon_inventory)

    def test_full_repeater_uses_real_stats_without_generated_wrapper(self):
        actor=self.shooter.actor_id
        view=own_turn(self.actual,actor,round_number=self.actual.source.max_rounds)
        profile=pc_selected_npc_attack_profile(view,actor)
        snapshot=view.enemy(actor)
        self.assertIsNone(snapshot.definition.generated_components)
        attacker=TestRequest('component:shot',profile.test_profile)
        before=(view.reinforcements,view.history,view.round_state)
        self.assertTrue(npc_repeater_bonus(view,actor,attacker,None,'minion1'))
        prepared=kernel(view,actor)
        self.assertTrue(any(mod.rule_id==REPEATER_SHOOTING_BONUS_RULE_ID
            for mod in prepared.attack.attacker_test.dice_modifiers))
        self.assertEqual(prepared.attack.impact_spec.damage.base,5)
        self.assertEqual((view.reinforcements,view.history,view.round_state),before)


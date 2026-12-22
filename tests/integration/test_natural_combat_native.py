"""Standalone natural attacks, actual actor anatomy and second-action grants."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.monstrosity_models import MonstrosityNaturalAttack
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_natural_combat_models import NpcNaturalCombatSource,NATURAL_CHARGE_RULE_ID
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event,initial_pc_melee_state
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide


def battle(kind,*,distance='medium',players=1):
    source=magic_battle('staff',distance=distance,players=players,pc_ws=1,pc_strength=1)
    actor=source.enemy_activation_order[0]
    npc=source.enemies[0].definition.generated_components
    minion=kind in ('wolf','spider','boar')
    attack=lambda name,mod=0,**kwargs:MonstrosityNaturalAttack(name,Skill.MELEE,mod,**kwargs)
    attacks={
        'wolf':(attack('clamping_jaws',forbids_give_ground=True),),
        'spider':(attack('poisonous_fangs',drained_on_hit=True),),
        'boar':(attack('goring_tusks',charge_bonus=True),),
        'white_wolf':(attack('clamping_jaws',forbids_give_ground=True),attack('rending_claws',1)),
        'bear':(attack('crushing_weight',2,prone_on_hit=True,base_dice_modifier=-1),attack('sweeping_claws')),
        'razorgor':(attack('razor_tusks',charge_bonus=True),),
    }[kind]
    speed=MovementSpeed.NORMAL if kind=='bear' else MovementSpeed.FAST
    armour=2 if kind=='boar' else 1 if kind in ('bear','razorgor') else 0
    natural=NpcNaturalCombatSource('gm:natural:'+kind,attacks,speed,armour,
        pin_and_tear=('clamping_jaws','rending_claws') if kind=='white_wolf' else None,
        enduring_strength=kind=='bear',fearsome=not minion)
    bands=(None if minion else BruteWoundSource('gm:brute:'+kind,
        drained_from_wounds=1 if kind in ('bear','white_wolf') else None,melee_die_per_wound=kind=='razorgor'))
    strength=3 if minion else 5
    npc=replace(npc,weapons=(),weapon_skill=4 if kind=='bear' else 3,strength=strength,
        toughness=strength,agility=3 if kind in ('boar','bear','razorgor') else 4,
        melee=3 if kind in ('wolf','spider','bear') else 4,athletics=4 if kind in ('wolf','white_wolf') else 3,
        endurance=3,natural_combat=natural,brute_wounds=bands,
        injury_policy=TargetInjuryPolicy.MINION if minion else TargetInjuryPolicy.BRUTE,
        wound_limit=None if minion else 2 if kind=='white_wolf' else 3,
        support=NpcSupportSource('gm:spider',scitter_scatter=True) if kind=='spider' else None)
    return replace(source,enemies=(npc.participant(actor),),facts=replace(source.facts,no_ambush=False),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


class NaturalCombatTests(TestCase):
    def test_exact_standalone_sources_and_no_invented_hands(self):
        from towr.domain.pc_hand_use_models import pc_actor_usable_hands
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        for kind,resilience in (('wolf',3),('spider',3),('boar',5),('white_wolf',5),('bear',6),('razorgor',6)):
            with self.subTest(kind=kind):
                source=battle(kind)
                actor=source.enemy_activation_order[0]
                state=initial_pc_melee_state(source)
                self.assertEqual(pc_actor_usable_hands(state,actor),())
                self.assertFalse(state.enemy(actor).state.wields_weapon)
                self.assertEqual(state.enemy(actor).state.current_resilience.total,resilience)
                self.assertEqual(tuple(row.skill for row in state.enemy(actor).definition.protection),(Skill.ATHLETICS,))
                self.assertIs(pc_battlefield_actor_speed(state,actor),MovementSpeed.NORMAL if kind=='bear' else MovementSpeed.FAST)

    def test_actual_natural_wolf_spider_boar_strikes(self):
        for kind in ('wolf','spider','boar'):
            with self.subTest(kind=kind):
                source=battle(kind)
                actor=source.enemy_activation_order[0]
                step=first_step(source,PcAttackProof,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
                proof=pc_melee_proof_event(step.proof)
                self.assertIsNotNone(proof.weapon_intent.natural_attack)
                self.assertIsNone(proof.weapon_intent.attack_use)
                if kind=='wolf':self.assertFalse(proof.request.kernel_request.can_target_leave_zone)
                if kind=='spider':self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.DRAINED))
                if kind=='boar':
                    attack=proof.request.kernel_request.attack
                    self.assertTrue(any(row.rule_id==NATURAL_CHARGE_RULE_ID for row in attack.attacker_test.dice_modifiers))
                    self.assertTrue(any(row.rule_id==NATURAL_CHARGE_RULE_ID for row in attack.impact_spec.damage_modifiers))

    def test_pin_and_tear_actual_jaws_charge_then_paid_claws(self):
        from towr.domain.pc_natural_combat_models import NaturalPinAndTearGrant
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        source=battle('white_wolf')
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        selected=tuple(event for row in result.steps if type(event:=pc_melee_proof_event(row.proof)) is PcAttackProof
            and event.request.actor_id==actor)
        first,second=selected
        self.assertEqual(first.weapon_intent.natural_attack.id,'clamping_jaws')
        self.assertIsNotNone(first.request.charge_movement)
        self.assertEqual(second.weapon_intent.natural_attack.id,'rending_claws')
        self.assertIsNone(second.request.charge_movement)
        self.assertIs(type(second.execution.slot.pin_and_tear),NaturalPinAndTearGrant)
        self.assertEqual(first.request.target_id,second.request.target_id)
        self.assertIsNone(result.unsupported)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))

    def test_bear_hits_another_close_enemy_with_its_second_action(self):
        source=battle('bear',distance='close',players=2)
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        first,second=tuple(event for row in result.steps if type(event:=pc_melee_proof_event(row.proof)) is PcAttackProof
            and event.request.actor_id==actor)
        self.assertEqual(first.weapon_intent.natural_attack.id,'crushing_weight')
        self.assertEqual(first.weapon_intent.natural_attack.test_profile.base_dice,3)
        self.assertEqual(first.weapon_intent.natural_attack.test_profile.maximum_dice,8)
        self.assertNotEqual(first.request.target_id,second.request.target_id)
        self.assertIsNotNone(second.execution.slot.enduring_strength)
        self.assertIsNone(result.unsupported)

    def test_book_creatures_retain_all_exact_printed_attack_and_protection_values(self):
        from towr.domain.book_natural_creature_sources import (giant_wolf_creature_source,
            giant_spider_creature_source,giant_boar_creature_source,bear_creature_source,
            razorgor_creature_source,demigryph_creature_source,pegasus_creature_source)
        from towr.adapters._faith_reinforcement_json import _npc,_npc_document
        from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError
        fixtures=((giant_wolf_creature_source,3,((3,3,3),),(4,4)),
            (giant_spider_creature_source,3,((3,3,3),),(4,3)),
            (giant_boar_creature_source,5,((3,4,3),),(3,3)),
            (bear_creature_source,6,((3,3,7),(4,3,5)),(3,3)),
            (razorgor_creature_source,6,((3,4,5),),(3,3)),
            (demigryph_creature_source,4,((4,4,5),),(4,3)),
            (pegasus_creature_source,3,((3,3,3),),(4,4)))
        for factory,resilience,attacks,protection in fixtures:
            with self.subTest(factory=factory.__name__):
                source=factory('gm:book')
                self.assertEqual(source.definition.resilience.total,resilience)
                self.assertEqual(tuple((row.test_profile.base_dice,row.test_profile.threshold,row.damage.base)
                    for row in source.definition.attacks),attacks)
                profile,=source.definition.protection
                self.assertEqual((profile.test_profile.base_dice,profile.test_profile.threshold),protection)
                self.assertEqual(_npc(_npc_document(source),path='/npc',error_type=PcMeleeSimulationInputError),source)

    def test_paid_book_arrival_uses_natural_attack_and_current_resilience(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_reinforcement_json import spec,validator,parse
        from towr.adapters._faith_reinforcement_json import reinforcements_document
        from towr.domain.book_natural_creature_sources import giant_boar_creature_source
        from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.pc_npc_weapon_inventory import npc_selected_weapon_profile
        from towr.domain.pc_hand_use_models import pc_actor_usable_hands
        card=giant_boar_creature_source('gm:book')
        specs=(spec(identifier='boar',npc=card),)
        wire=reinforcements_document(specs)
        validator().validate(wire)
        self.assertEqual(parse(wire),specs)
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer,=context.miracle_offers
        offer=replace(offer,reinforcements=(replace(offer.reinforcements[0],npc=card),))
        source=replace(source,battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        state=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=state.reinforcements[0].source.actor_id
        self.assertEqual(npc_selected_weapon_profile(state,actor),card.definition.attacks[0])
        self.assertEqual(npc_current_resilience(state,actor).total,5)
        self.assertEqual(pc_actor_usable_hands(state,actor),())

    def test_dark_spirit_uses_actual_broken_recipient_for_both_bonuses(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.pc_ingestion_models import PcIngestionProof
        from towr.domain.pc_npc_ability_models import DARK_SPIRIT_RULE_ID
        from towr.domain.pc_npc_ability_models import pc_npc_wound_dice_modifiers
        from towr.domain.pc_actor_models import pc_actor_injury
        source=battle('bear',distance='close')
        actor=source.enemy_activation_order[0]
        component=source.enemies[0].definition.generated_components
        component=replace(component,support=NpcSupportSource('gm:spirit',dark_spirit=True,child_of_the_forest=True))
        source=replace(source,enemies=(component.participant(actor),),battlefield=replace(source.battlefield,
            toxin_exposures=(exposure(target='pc',anchor_actor_id=actor,failure_conditions=(Condition.BROKEN,)),)))
        exposed=first_step(source,PcIngestionProof,rng=Constant(10))
        self.assertTrue(pc_actor_injury(exposed.state,'pc').conditions.has(Condition.BROKEN))
        step=first_step(source,PcAttackProof,before=exposed.state,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
        proof=pc_melee_proof_event(step.proof)
        self.assertTrue(any(row.rule_id==DARK_SPIRIT_RULE_ID for row in proof.request.kernel_request.attack.attacker_test.dice_modifiers))
        self.assertTrue(any(row.rule_id==DARK_SPIRIT_RULE_ID for row in proof.request.kernel_request.wound_dice_modifiers))
        self.assertFalse(any(row.rule_id==DARK_SPIRIT_RULE_ID for row in pc_npc_wound_dice_modifiers(
            component.participant(actor).definition,initial_pc_melee_state(source).participant('pc').injury)))

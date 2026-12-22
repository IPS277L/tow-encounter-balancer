"""Book Swarm examples retain complete source, physical items and native arrival."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.unit.test_faith_reinforcement_json import parse,spec,validator
from towr.adapters._faith_reinforcement_json import reinforcements_document
from towr.domain.book_swarm_sources import rat_swarm_creature_source,snotling_swarm_creature_source
from towr.domain.condition_models import Condition
from towr.domain.faith_creature_source_models import CreatureCharacteristics,CreatureSkills
from towr.domain.pc_reinforcement_arrival_models import validate_reinforcement_creature_execution_source
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_catalog import WeaponKind


def cards():
    return (rat_swarm_creature_source('gm:rat'),
        snotling_swarm_creature_source('gm:snotling',projectile_count=3),
        snotling_swarm_creature_source('gm:snotling',projectile_count=3,starts_throwing=True))


class BookSwarmSourceTests(TestCase):
    def test_book_and_full_source_json_preserve_literal_profiles(self):
        rat,melee,throwing=cards()
        self.assertEqual(rat.characteristics,CreatureCharacteristics(2,0,2,2,4,4,2,1))
        self.assertEqual(rat.skills,CreatureSkills(3,1,1,1,1,1,3,1,3,1,2,3,1,1,1,1))
        self.assertEqual(melee.characteristics,CreatureCharacteristics(2,2,2,2,3,4,1,1))
        self.assertEqual(melee.skills,CreatureSkills(3,1,1,3,1,3,1,1,1,3,2,3,1,1,1,1))
        self.assertEqual(rat.definition.swarm.extermination_successes,5)
        self.assertEqual(melee.definition.swarm.extermination_successes,6)
        bite,=rat.definition.attacks
        self.assertEqual((bite.test_profile.base_dice,bite.test_profile.threshold,bite.damage.base),(2,3,2))
        self.assertIsNone(bite.hands)
        hit,shot=melee.definition.attacks
        self.assertEqual((hit.test_profile.base_dice,hit.test_profile.threshold,hit.damage.base),(2,3,2))
        self.assertEqual((shot.test_profile.base_dice,shot.test_profile.threshold,shot.damage.base),(2,3,3))
        self.assertEqual((shot.range_min,shot.range_max),(RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM))
        self.assertEqual(throwing.weapons[1].quantity,3)
        values=tuple(spec(identifier=f'card:{index}',npc=card) for index,card in enumerate(cards()))
        wire=reinforcements_document(values)
        validator().validate(wire)
        self.assertEqual(parse(json.loads(json.dumps(wire))),values)
        for card in cards():
            protection,=card.definition.protection
            self.assertEqual((protection.skill,protection.test_profile.base_dice,protection.test_profile.threshold),
                (Skill.ATHLETICS,4,3))
            validate_reinforcement_creature_execution_source(card)
            for side in CombatSide:
                body=card.initial_snapshot('body',side).state
                self.assertEqual(body.injury.wounds,0)
                self.assertEqual(set(row.condition for row in body.injury.conditions.immunities),set(Condition))
                self.assertFalse(hasattr(body,'fate'))
        self.assertIs(throwing.initial_snapshot('body',CombatSide.OPPOSITION).state.weapon_inventory.active.kind,
            WeaponKind.ASSORTED_PROJECTILES)

    def test_actual_daemon_arrival_uses_same_book_melee_pool_on_ordinary_paid_attack(self):
        from tests.integration.test_daemon_rift_native import daemon_scene,DAEMON_ROLL,BattleDice,DAEMON,effects
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        for card in cards()[:2]:
            with self.subTest(card=card.definition.id):
                result=run_pc_melee_scenario(daemon_scene(npc=card),BattleDice(DAEMON_ROLL))
                arrival,=effects(result,DAEMON)
                actor=arrival.proof.result.actor_id
                self.assertIn(actor,arrival.state.battlefield.swarm_actor_ids)
                proof,=(row for row in result.state.history if type(row) is PcAttackProof
                    and row.request.actor_id==actor)
                test=proof.request.kernel_request.attack.attacker_test
                self.assertEqual((test.profile.base_dice,test.profile.threshold),(2,3))
                self.assertEqual(sum(row.amount for row in test.dice_modifiers
                    if row.rule_id=='RULE-COMBAT-007:outnumbering'),1)
                self.assertIsNone(proof.glorious)
                self.assertIsNone(result.unsupported)

    def test_actual_paid_miracle_registers_book_body_geometry(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_battlefield_models import battlefield_range
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer,=context.miracle_offers
        spec=replace(offer.reinforcements[0],npc=cards()[0],
            arrival=replace(offer.reinforcements[0].arrival,close_actor_ids=()))
        offer=replace(offer,reinforcements=(spec,))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        state=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=state.reinforcements[0].source.actor_id
        self.assertIn(actor,state.battlefield.swarm_actor_ids)
        self.assertIs(battlefield_range(state.battlefield,actor,'pc'),RangedWeaponRange.CLOSE)

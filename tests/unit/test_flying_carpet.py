"""Actual enchanted mount effects and the paid ground/air transitions."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_flight import source,preparation_view,NeverRoll,R
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.enchanted_item_models import EnchantedItems
from towr.domain.pc_mount_models import (
    CarpetMount,actor_can_fly,mount_resilience_bonus,pc_is_mounted,
    expected_pc_dismount,updated_pc_mounts,
)
from towr.domain.pc_mount_attack_models import available_pc_attack_mount
from towr.domain.pc_battlefield_models import battlefield_is_midair,with_actor_placement
from towr.domain.pc_battlefield_movement_models import aerialmovement_permission
from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
from towr.domain.pc_carpet_models import PcCarpetMoveProof,expected_pc_carpet_move
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.condition_models import Condition
from towr.domain.movement_models import MovementSpeed
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def carpet_source(*, distance=R.SHORT, ranged=False, rounds=1, **declarations):
    original=source(distance=distance,ranged=ranged,mounted=False)
    member=replace(original.party[0],enchanted_items=EnchantedItems(flying_carpet=True,**declarations))
    return replace(original,party=(member,),facts=replace(original.facts,unmounted=False),max_rounds=rounds)


class FlyingCarpetTests(PcPreparedAssertions, TestCase):
    def test_bilocation_rift_departure_releases_the_single_carpet_body_binding(self):
        from tests.integration.test_pc_bilocation_combat import scenario,steps
        from tests.integration.test_fascinating_rift_native import RIFT_DICE
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_battlefield_models import PcAirspaceSpec
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_fascinating_rift_models import PcFascinatingRift,PcFascinatingRiftClose
        from towr.domain.pc_melee_result_models import PcMeleeOutcome
        original=scenario(R.CLOSE,reason=8,damage=1)
        for body in BilocationBody:
            member=replace(original.party[0],pc=replace(original.party[0].pc,willpower=9),
                enchanted_items=EnchantedItems(flying_carpet=True,carpet_body=body))
            battle=replace(original,party=(member,),facts=replace(original.facts,unmounted=False),
                battlefield=replace(original.battlefield,airspace=PcAirspaceSpec(),
                    fascinating_rifts=(PcFascinatingRift('pc1','gm:rift',0,('pc1',)),)))
            def dice(seed):return PrefixDice([1]*5+[9]*3+list(RIFT_DICE)+[10]*60)
            result=run_pc_melee_scenario(battle,dice(0))
            closure,=steps(result,PcFascinatingRiftClose)
            self.assertIs(result.outcome,PcMeleeOutcome.PARTY_DEFEATED)
            self.assertIsNone(closure.state.mounts[0].carpet_body_id)
            self.assertEqual(closure.state.mounts[0].mounted,body is BilocationBody.FIRST)
            if body is BilocationBody.SECOND:
                self.assertEqual(closure.state.mounts[0].carpet_zone_id,'arena:zone:1')
            self.assert_same(battle,factory=dice)

    def test_bilocation_airborne_caster_falls_when_carpet_passes_to_second_body(self):
        from tests.integration.test_pc_bilocation_combat import scenario,steps
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.pc_bow_scenarios import make_pc_bow_scenario
        from towr.domain.pc_battlefield_models import PcAirspaceSpec
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_bilocation_combat import PcBilocationAppearance
        from towr.domain.pc_falling_models import PcFallingProof
        from towr.domain.test_models import Skill
        original=scenario(R.MEDIUM,damage=1)
        member=original.party[0]
        bow=make_pc_bow_scenario(max_rounds=1,backup=False).party[0]
        member=replace(member,pc=replace(member.pc,weapon=bow.pc.weapon,
            ranged=replace(bow.pc.ranged,ballistic_skill=1,shooting=1),initiative=5,dexterity=5),
            combat_equipment=bow.combat_equipment,initial_weapon_hand=bow.initial_weapon_hand,
            enchanted_items=EnchantedItems(flying_carpet=True,carpet_body=BilocationBody.SECOND))
        enemy,=original.enemies
        enemy=replace(enemy,definition=replace(enemy.definition,protection=(replace(enemy.definition.protection[0],
            skill=Skill.ATHLETICS),)))
        battle=replace(original,party=(member,),enemies=(enemy,),facts=replace(original.facts,unmounted=False),
            battlefield=replace(original.battlefield,airspace=PcAirspaceSpec()))
        result=run_pc_melee_scenario(battle,Constant(1))
        appearance,=steps(result,PcBilocationAppearance)
        fall,=steps(result,PcFallingProof)
        self.assertTrue(battlefield_is_midair(appearance.source.battlefield,'pc1'))
        self.assertEqual(fall.proof.request.bilocation_target.body_id,'pc1')
        self.assertFalse(actor_can_fly(fall.source,'pc1'))
        self.assertFalse(battlefield_is_midair(fall.state.battlefield,'pc1'))
        self.assert_same(battle,factory=lambda seed:Constant(1))

    def test_bilocation_unsupported_appearance_falls_before_first_turn(self):
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_spatial_spells import unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario,steps
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_battlefield_models import PcAirspaceSpec
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_bilocation_combat import PcBilocationAppearance
        from towr.domain.pc_falling_models import PcFallingProof
        from towr.domain.turn_models import CombatTurnStartResult
        original=unmemorised(scenario(R.MEDIUM,damage=1))
        member=replace(original.party[0],enchanted_items=EnchantedItems(flying_carpet=True,carpet_body=BilocationBody.FIRST))
        fact,=original.battlefield.bilocations
        battle=with_spells(replace(original,party=(member,),facts=replace(original.facts,unmounted=False),
            battlefield=replace(original.battlefield,airspace=PcAirspaceSpec(),
                bilocations=(replace(fact,second_zone_id='arena:air:0'),))),seed())
        result=run_pc_melee_scenario(battle,Constant(1))
        appearance,=steps(result,PcBilocationAppearance)
        fall,=steps(result,PcFallingProof)
        self.assertIs(fall.proof.request.source_dismount,appearance.proof)
        self.assertEqual(fall.proof.request.bilocation_target,appearance.proof.falling_body)
        self.assertFalse(actor_can_fly(fall.source,'pc1'))
        self.assertTrue(battlefield_is_midair(fall.source.battlefield,'pc1'))
        self.assertFalse(battlefield_is_midair(fall.state.battlefield,'pc1'))
        first_turn=steps(result,CombatTurnStartResult)[0]
        self.assertLess(result.steps.index(fall),result.steps.index(first_turn))
        self.assert_same(battle,factory=lambda seed:Constant(1))

    def test_bilocation_focusing_never_duplicates_a_physically_assigned_carpet(self):
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_spatial_spells import unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario,steps
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_battlefield_models import PcAirspaceSpec
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_bilocation_combat import (
            PcBilocationAppearance,PcBilocationRevealProof,bilocation_body_targets,bilocation_body_view,
        )
        for body in BilocationBody:
            with self.subTest(body=body):
                original=unmemorised(scenario(R.CLOSE))
                member=replace(original.party[0],enchanted_items=EnchantedItems(flying_carpet=True,carpet_body=body))
                battle=with_spells(replace(original,party=(member,),facts=replace(original.facts,unmounted=False),
                    battlefield=replace(original.battlefield,airspace=PcAirspaceSpec())),seed())
                result=run_pc_melee_scenario(battle,Constant(1))
                appearance,=steps(result,PcBilocationAppearance)
                self.assertTrue(actor_can_fly(appearance.source,'pc1'))
                self.assertFalse(appearance.state.companions)
                for placement,target in bilocation_body_targets(appearance.state,'pc1').items():
                    view=bilocation_body_view(appearance.state,target)
                    flying=(target.body_id=='pc1')==(body is BilocationBody.FIRST)
                    self.assertEqual(actor_can_fly(view,'pc1'),flying)
                    self.assertEqual(pc_battlefield_actor_speed(view,'pc1'),
                        MovementSpeed.FAST if flying else MovementSpeed.NORMAL)
                reveal,=steps(result,PcBilocationRevealProof)
                lost=reveal.proof.impact.target.body_id==appearance.state.mounts[0].carpet_body_id
                self.assertEqual(reveal.state.mounts[0].mounted,not lost)
                self.assertIsNone(reveal.state.mounts[0].carpet_body_id)
                self.assertEqual(pc_is_mounted(reveal.state,'pc1'),not lost)
                if lost:
                    self.assertEqual(reveal.state.mounts[0].carpet_zone_id,
                        reveal.source.battlefield.spatial.placement_for('pc1').zone_id)
                self.assert_same(battle,factory=lambda seed:Constant(1))

    def test_carpet_has_no_animal_or_armour_and_actual_fast_flight(self):
        state=prepare_pc_melee_state(carpet_source())
        self.assertEqual(len(state.mounts),1)
        self.assertIs(state.mounts[0].mount,CarpetMount.FLYING_CARPET)
        self.assertFalse(state.companions)
        self.assertTrue(actor_can_fly(state,'pc1'))
        self.assertTrue(pc_is_mounted(state,'pc1'))
        self.assertEqual(mount_resilience_bonus(state,'pc1'),0)
        self.assertIsNone(available_pc_attack_mount(state,'pc1'))
        self.assertIs(pc_battlefield_actor_speed(state,'pc1'),MovementSpeed.FAST)

    def test_generated_rider_uses_same_actual_flight_without_animal_or_extra_action(self):
        from tests.unit.test_talent_actor_source import npc
        original=source(distance=R.SHORT,mounted=False)
        owner=replace(npc(),enchanted_items=EnchantedItems(flying_carpet=True))
        battle=replace(original,enemies=(owner.participant('minion1'),),
            facts=replace(original.facts,unmounted=False))
        state=prepare_pc_melee_state(battle)
        self.assertTrue(actor_can_fly(state,'minion1'))
        self.assertEqual(state.enemy('minion1').state.current_resilience,owner.participant('minion1').state.current_resilience)
        self.assertFalse(state.companions)
        self.assertIsNone(available_pc_attack_mount(state,'minion1'))
        self.assert_same(battle,factory=lambda seed:NeverRoll())

    def test_actual_difficult_terrain_bypass_depends_on_air_route(self):
        from towr.domain.pc_scene_feature_models import PcZoneFeatures,difficult_terrain_crossed
        original=carpet_source()
        state=preparation_view(replace(original,battlefield=replace(original.battlefield,
            zone_features=(PcZoneFeatures(0,True),))))
        origin=state.battlefield.spatial.placement_for('pc1').zone_id
        air=next(zone for zone,ground in state.battlefield.air_to_ground if ground==origin)
        self.assertEqual(difficult_terrain_crossed(state,'pc1',state.battlefield,(),moved=True),(origin,))
        self.assertEqual(difficult_terrain_crossed(state,'pc1',state.battlefield,(air,),moved=True,flying=True),())

    def test_arriving_full_creature_owns_actual_carpet_without_companion(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import authored
        from towr.domain.pc_battlefield_models import PcAirspaceSpec
        from towr.domain.pc_miracle_models import build_pc_miracle
        original=reinforcement_source()
        context=original.battlefield.faith_context
        offer=context.miracle_offers[0]
        creature=replace(authored(),enchanted_items=EnchantedItems(flying_carpet=True))
        offer=replace(offer,reinforcements=(replace(offer.reinforcements[0],npc=creature),))
        battle=replace(original,battlefield=replace(original.battlefield,airspace=PcAirspaceSpec(),
            faith_context=replace(context,miracle_offers=(offer,))))
        state=prepare_pc_melee_state(battle)
        after=PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        actor=after.reinforcements[0].source.actor_id
        self.assertTrue(actor_can_fly(after,actor))
        self.assertEqual(mount_resilience_bonus(after,actor),0)
        self.assertFalse(any(row.rider_id==actor for row in after.companions))
        self.assertIsNone(available_pc_attack_mount(after,actor))

    def test_takeoff_respects_actual_ground_enemy_and_starts_in_actual_zone(self):
        for distance,allowed in ((R.CLOSE,False),(R.SHORT,True)):
            with self.subTest(distance=distance):
                state=preparation_view(carpet_source(distance=distance))
                origin=state.battlefield.spatial.placement_for('pc1').zone_id
                air=next(zone for zone,ground in state.battlefield.air_to_ground if ground==origin)
                self.assertEqual(aerialmovement_permission(state,'pc1',(air,)),allowed)

    def test_ranged_rider_uses_actual_air_zone_and_prepared_execution(self):
        battle=carpet_source(ranged=True)
        result=run_pc_melee_scenario(battle,NeverRoll())
        self.assertTrue(any(battlefield_is_midair(step.state.battlefield,'pc1')
            for step in result.steps))
        self.assert_same(battle,factory=lambda seed:NeverRoll())

    def test_forced_dismount_drops_flight_in_actual_zone(self):
        state=preparation_view(carpet_source())
        origin=state.battlefield.spatial.placement_for('pc1').zone_id
        air=next(zone for zone,ground in state.battlefield.air_to_ground if ground==origin)
        state.battlefield=with_actor_placement(state.battlefield,'pc1',air)
        member=state.participant('pc1')
        state.party=(replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.PRONE))),)
        proof=expected_pc_dismount(state)
        self.assertEqual(proof.state.carpet_zone_id,air)
        state.mounts=updated_pc_mounts(state,proof)
        state.history=(*state.history,proof)
        self.assertFalse(actor_can_fly(state,'pc1'))
        from towr.domain.pc_falling_models import expected_pc_falling_request
        self.assertEqual(expected_pc_falling_request(state).actor_id,'pc1')

    def test_declared_ground_dismount_and_mount_spend_one_free_move(self):
        battle=carpet_source(rounds=2,carpet_dismount_rounds=(1,),carpet_mount_rounds=(2,))
        result=run_pc_melee_scenario(battle,NeverRoll())
        moves=[step for step in result.steps if type(step.proof) is PcCarpetMoveProof]
        self.assertEqual(len(moves),2)
        for step in moves:
            self.assertIn('pc1',step.state.battlefield.spatial.free_move_used_entity_ids)
            self.assertEqual(step.proof,expected_pc_carpet_move(step.source))
            self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
        self.assertFalse(moves[0].proof.mount.mounted)
        self.assertTrue(moves[1].proof.mount.mounted)

"""A paused real Charge retains its original action and earns no early attack."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_battlefield_manoeuvre_native import scene,Misses
from tests.helpers import SequenceRandom
from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,pc_melee_action_id,pc_melee_action_declaration,PcAttackProof
from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
from towr.domain.pc_portal_manoeuvre_models import build_pc_portal_manoeuvre,execute_pc_portal_manoeuvre
from towr.domain.pc_water_hazard_models import expected_pc_water_hazard
from towr.domain.pc_water_route_models import pending_pc_water_route
from towr.domain.pc_water_manoeuvre_models import execute_pc_water_manoeuvre
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant,ManoeuvreKind
from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact,WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency
from towr.engine.pc_melee_runner import complete_pc_melee_step,_Decisions
from towr.engine.pc_water_execution import resolve_pc_water_hazard,resolve_pc_water_route
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def charge_source():
    source=scene(RangedWeaponRange.EXTREME)
    member=source.party[0]
    source=replace(source,party=(replace(member,fate=replace(member.fate,rating=0,session_spend_limit=0)),))
    field=prepare_pc_melee_state(source).battlefield
    origin=field.spatial.placement_for('pc1').zone_id
    target=field.spatial.placement_for('minion1').zone_id
    first=next(zone for zone in field.spatial.graph.adjacent_zone_ids(origin)
        if any(field.spatial.graph.are_adjacent(other,target) for other in field.spatial.graph.adjacent_zone_ids(zone)))
    middle=next(zone for zone in field.spatial.graph.adjacent_zone_ids(first)
        if field.spatial.graph.are_adjacent(zone,target))
    water=WaterScene((WaterZoneFact('river','gm:river',middle,True),),(
        WaterPassageFact('enter','gm:enter',first,middle,middle,True),
        WaterPassageFact('leave','gm:leave',middle,target,middle,True)),(
        WaterHazardFact('cold','gm:cold',middle,WaterHazardKind.OTHER_WATER,
            WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,
            Skill.ENDURANCE,1,False,(Condition.DRAINED,)),))
    return replace(source,battlefield=replace(source.battlefield,water=water))


class WaterManoeuvreTests(TestCase):
    def test_long_charge_settles_each_hazard_before_route_tail_and_one_real_attack(self):
        state=prepare_pc_melee_state(charge_source());actor='pc1';decisions=_Decisions()
        def commit(proof):
            nonlocal state
            state=complete_pc_melee_step(state,proof).state
        commit(start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',state.round_state,actor)))
        from towr.domain.pc_battlefield_movement_models import expected_pc_action_positioning
        commit(expected_pc_action_positioning(state))
        declaration=pc_melee_action_declaration(state)
        self.assertIs(declaration.manoeuvre,ManoeuvreKind.CHARGE)
        commit(reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,actor)+':reserve',
            state.round_state,actor,declaration,ActionSlotGrant.STANDARD)))
        movement=execute_pc_portal_manoeuvre(build_pc_portal_manoeuvre(state),SequenceRandom((1,)*40),decisions)
        commit(movement)
        self.assertTrue(movement.segments[0].paused_water)
        self.assertIsNone(current_pc_charge(state,actor))
        self.assertFalse(state.round_state.active_turn.action_slots[-1].closed)
        hazards=0
        for _ in range(8):
            if expected_pc_water_hazard(state) is not None:
                commit(resolve_pc_water_hazard(state,Misses(),decisions));hazards+=1
            elif pending_pc_water_route(state) is not None:
                self.assertIsNone(current_pc_charge(state,actor))
                commit(resolve_pc_water_route(state,SequenceRandom(()),decisions))
            else:break
        self.assertEqual(hazards,2)
        completed=execute_pc_water_manoeuvre(state,SequenceRandom(()),decisions)
        self.assertIsNotNone(completed.charge_movement)
        commit(completed)
        self.assertIsNotNone(current_pc_charge(state,actor))
        strike=resolve_reserved_pc_step(state,Misses(),decisions)
        self.assertIs(type(strike),PcAttackProof)
        self.assertEqual(strike.request.charge_movement,completed.charge_movement)
        self.assertEqual(sum(row.amount for row in strike.request.kernel_request.attack.attacker_test.dice_modifiers
            if row.rule_id=='RULE-COMBAT-009:charge-melee-bonus'),0)
        self.assertTrue(state.participant(actor).injury.conditions.has(Condition.DRAINED))
        commit(strike)
        self.assertEqual(len(state.round_state.active_turn.action_slots),1)
        self.assertTrue(state.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(replace(state),state)

    def test_paid_run_keeps_real_optional_athletics_after_base_water_hazard(self):
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcRangedProfile,PcTwoHandedGrip
        from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
        from towr.domain.pc_battlefield_movement_models import expected_pc_action_positioning
        for value,succeeds in ((1,True),(10,False)):
            with self.subTest(success=succeeds):
                source=charge_source();member=source.party[0]
                member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.WARBOW,
                    ranged=PcRangedProfile(3,4,ammunition_supply_confirmed=True),initiative=3,awareness=4),
                    initial_weapon_hand=PcTwoHandedGrip.BOTH,combat_equipment=(
                        PcWeaponItem('bow:held',PcMeleeWeapon.WARBOW,PcItemLocation.HELD,PcTwoHandedGrip.BOTH),))
                source=replace(source,party=(member,),battlefield=replace(source.battlefield,
                    two_handed_max_range=RangedWeaponRange.SHORT))
                state=prepare_pc_melee_state(source);actor='pc1';decisions=_Decisions()
                def commit(proof):
                    nonlocal state
                    state=complete_pc_melee_step(state,proof).state
                def settle():
                    for _ in range(8):
                        if expected_pc_water_hazard(state) is not None:
                            commit(resolve_pc_water_hazard(state,Misses(),decisions))
                        elif pending_pc_water_route(state) is not None:
                            commit(resolve_pc_water_route(state,SequenceRandom(()),decisions))
                        else:return
                    self.fail('finite water phases did not settle')
                commit(start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',state.round_state,actor)))
                commit(expected_pc_action_positioning(state))
                declaration=pc_melee_action_declaration(state)
                self.assertIs(declaration.manoeuvre,ManoeuvreKind.RUN)
                commit(reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,actor)+':reserve',
                    state.round_state,actor,declaration,ActionSlotGrant.STANDARD)))
                movement=execute_pc_portal_manoeuvre(build_pc_portal_manoeuvre(state),SequenceRandom(()),decisions)
                self.assertTrue(movement.segments[0].paused_water)
                commit(movement);settle()
                completion=execute_pc_water_manoeuvre(state,SequenceRandom((value,)*30),decisions)
                self.assertEqual(completion.athletics.result.succeeded,succeeds)
                before=state.battlefield.spatial.placement_for(actor).zone_id
                commit(completion);settle()
                after=state.battlefield.spatial.placement_for(actor).zone_id
                self.assertEqual(before!=after,succeeds)
                self.assertEqual(state.participant(actor).injury.conditions.has(Condition.STAGGERED),not succeeds)
                self.assertEqual(len(state.round_state.active_turn.action_slots),1)
                self.assertTrue(state.round_state.active_turn.action_slots[0].executed)
                self.assertIsNone(execute_pc_water_manoeuvre(state,SequenceRandom(()),decisions))
                self.assertEqual(replace(state),state)

"""C48 source/action boundaries; native route histories are separate tests."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_battlefield_manoeuvre import charge,clock,NoRoll
from tests.unit.test_faith_morr_death import protection
from tests.integration.test_pc_morr_combat import Constant
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.faith_morr_portal_manoeuvre_models import MorrPortalAthletics
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.pc_portal_manoeuvre_models import _close,PortalManoeuvreAthletics
from towr.domain.portal_run_extension_models import PortalRunExtensionAthleticsSource
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import ManoeuvreKind
from towr.rules.test_resolution import resolve_test


class PortalManoeuvreSourceTests(TestCase):
    def test_committed_no_step_closes_exact_original_budget_without_fake_attack_or_refund(self):
        for kind in (ManoeuvreKind.RUN,ManoeuvreKind.CHARGE,ManoeuvreKind.MOVE_CAREFULLY):
            before=clock(kind)
            after=_close(before,'actual:portal-attempt','hero')
            slot=after.active_turn.action_slots[0]
            self.assertTrue(slot.executed)
            self.assertIs(slot.declaration.manoeuvre,kind)
            self.assertEqual(len(after.active_turn.action_slots),1)
            self.assertEqual(slot.execution.source_request_id,'actual:portal-attempt')
            with self.assertRaises(ValueError):_close(after,'actual:repeat','hero')
            with self.assertRaises(ValueError):_close(before,'actual:other','enemy')

    def test_real_failed_athletics_changes_only_stagger_and_keeps_each_protected_body(self):
        request=charge(RangedWeaponRange.LONG)
        test=resolve_test(request.athletics_test,Constant(10))
        witness=PortalManoeuvreAthletics(request.athletics_test,test)
        self.assertEqual(witness.result,test)
        for body in (CharacterInjuryState(),ProfileInjuryState(0,2)):
            initial=protection(body)
            receipt=MorrPortalAthletics('hero',body,request,test)
            after=append_morr_mortality(initial,receipt)
            self.assertEqual(after.state,replace(body,conditions=body.conditions.with_condition(Condition.STAGGERED)))
            self.assertEqual(after.pending_causes,initial.pending_causes)
            self.assertTrue(after.current_contact.active)
            with self.assertRaises(ValueError):append_morr_mortality(after,receipt)

    def test_success_or_foreign_roll_cannot_be_substituted_for_actual_athletics_failure(self):
        request=charge(RangedWeaponRange.LONG)
        test=resolve_test(request.athletics_test,Constant(10))
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.CRITICALLY_INJURED,))))
        receipt=MorrPortalAthletics('hero',body,request,test)
        self.assertTrue(receipt.state.conditions.has(Condition.CRITICALLY_INJURED))
        for change in (dict(target_id='enemy'),dict(test=resolve_test(request.athletics_test,Constant(1))),
                dict(previous_state=replace(body,conditions=body.conditions.with_condition(Condition.DRAINED)))):
            with self.assertRaises((ValueError,TypeError)):replace(receipt,**change)
        bad=deepcopy(test)
        object.__setattr__(bad.trace,'successes',True)
        with self.assertRaises((ValueError,TypeError)):replace(receipt,test=bad)
        with self.assertRaises(TypeError):PortalRunExtensionAthleticsSource(None,request)

    def test_prepared_broken_extension_is_available_only_while_base_is_unsafe_and_not_after_terrain(self):
        """Explicit query geometry; this is not a fabricated native history."""
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_broken_battlefield_models import build_pc_broken_run
        from towr.domain.pc_portal_manoeuvre_models import _broken_extension
        from towr.domain.spatial_models import ZoneGraph,ZoneConnection,SpatialEntityPlacement
        from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant
        from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
        from towr.rules.run_action_execution import execute_run_action
        source=automatic_source(pc_count=1,enemy_count=2)
        source=replace(source,battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG),
            facts=replace(source.facts,can_leave_zone=True))
        initial=initial_pc_melee_state(source);actor=source.party[0].actor_id
        enemies=source.enemy_activation_order
        member=replace(initial.participant(actor),injury=CharacterInjuryState(
            conditions=ConditionState(frozenset((Condition.BROKEN,)))))
        field=initial.battlefield
        spatial=replace(field.spatial,graph=ZoneGraph(('z0','z1','z2'),(ZoneConnection('z0','z1'),ZoneConnection('z1','z2'))),
            placements=(SpatialEntityPlacement(actor,'players','z0'),SpatialEntityPlacement(enemies[0],'opposition','z0'),
                SpatialEntityPlacement(enemies[1],'opposition','z1')),free_move_used_entity_ids=(actor,))
        clock=start_combat_turn(CombatTurnStartRequest('prepared:broken-start',initial.round_state,actor)).state
        clock=reserve_combat_action_slot(CombatActionSlotRequest('prepared:broken-run',clock,actor,
            CombatActionDeclaration(CombatActionKind.MANOEUVRE,ManoeuvreKind.RUN),ActionSlotGrant.STANDARD)).state
        query=MorrPhysicalView(initial,dict(party=(member,),battlefield=replace(field,spatial=spatial,close_pairs=()),round_state=clock))
        request=build_pc_broken_run(query);base=execute_run_action(request)
        after=MorrPhysicalView(query,dict(battlefield=replace(query.battlefield,spatial=base.spatial_state),round_state=base.round_state))
        extension=_broken_extension(after,base)
        self.assertIsNotNone(extension)
        self.assertEqual(extension.destination_zone_id,'z2')
        self.assertTrue(extension.actor_conditions.has(Condition.BROKEN))
        self.assertIsNone(_broken_extension(after,base,terrain=True))
        safe=replace(base.spatial_state,placements=tuple(replace(row,zone_id='z2') if row.entity_id==actor else row
            for row in base.spatial_state.placements))
        self.assertIsNone(_broken_extension(MorrPhysicalView(after,dict(battlefield=replace(after.battlefield,spatial=safe))),base))

    def test_prepared_run_extension_uses_real_terrain_origin_and_after_base_body(self):
        from tests.unit.test_pc_battlefield_manoeuvre import native_source,reserve_native
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_battlefield_manoeuvre_models import build_pc_battlefield_run,build_pc_battlefield_run_extension
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.rules.run_action_execution import execute_run_action
        for difficult in (False,True):
            source=native_source(RangedWeaponRange.EXTREME)
            if difficult:source=replace(source,battlefield=replace(source.battlefield,zone_features=(PcZoneFeatures(0,True),)))
            prepared=reserve_native(tactical_snapshot(source),ManoeuvreKind.RUN)
            actor=prepared.round_state.active_turn.actor_id;target=source.enemy_activation_order[0]
            request=build_pc_battlefield_run(prepared,target)
            allowance=execute_run_action(request)
            field=replace(with_actor_placement(prepared.battlefield,actor,allowance.destination_zone_id),spatial=allowance.spatial_state)
            member=prepared.participant(actor)
            member=replace(member,injury=replace(member.injury,conditions=member.injury.conditions.with_condition(Condition.DRAINED)))
            current=MorrPhysicalView(prepared,dict(battlefield=field,party=(member,),round_state=allowance.round_state))
            extension=build_pc_battlefield_run_extension(current,allowance,target,base_battlefield=prepared.battlefield)
            if difficult:self.assertIsNone(extension)
            else:
                self.assertIsNotNone(extension)
                self.assertTrue(extension.actor_conditions.has(Condition.DRAINED))
            with self.assertRaisesRegex(ValueError,'real before-base'):
                build_pc_battlefield_run_extension(current,allowance,target)

    def test_prepared_broken_prefers_known_clear_neighbor_and_does_not_promote_unknown_geometry(self):
        """A genuine paid ward, then an explicitly isolated Broken query."""
        from tests.support.portal_manoeuvre_scenarios import portal_manoeuvre_source
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.faith_portal_scene_models import PortalRouteFact,PortalRouteRelation
        from towr.domain.faith_undead_prayer_models import UndeadMind,PortalSide
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_broken_battlefield_models import _route
        for declared_clear in (True,False):
            source=portal_manoeuvre_source(distance=RangedWeaponRange.CLOSE,mover='pc',mind=UndeadMind.MINDLESS)
            context=source.battlefield.faith_context;scene=context.portal_scene;offer=scene.boundaries[0]
            origin=scene.initial_sides[0].zone_id
            preview=prepare_pc_melee_state(source)
            adjacent=preview.battlefield.spatial.graph.adjacent_zone_ids(origin)
            first,last=adjacent[0],adjacent[1]
            routes=(PortalRouteFact('actual:blocked-neighbor','gm:blocked',origin,first,
                PortalRouteRelation.CROSSING,origin,PortalSide.FIRST,PortalSide.SECOND,1),)
            if declared_clear:
                routes=(*routes,PortalRouteFact('actual:clear-neighbor','gm:clear',origin,last,PortalRouteRelation.CLEAR))
            source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
                portal_scene=replace(scene,boundaries=(replace(offer,routes=routes),)))))
            initial=prepare_pc_melee_state(source)
            action=execute_pc_prayer_action(build_pc_prayer_action(initial,'ally',PrayerId.PORTALS_THRESHOLD,(offer.shape.boundary_id,)))
            paid=PcMeleeStep(initial,PcPrayerEffectProof(action,prepare_pc_portal_effect(initial,action))).state
            member=paid.participant('pc')
            member=replace(member,injury=replace(member.injury,conditions=member.injury.conditions.with_condition(Condition.BROKEN)))
            query=MorrPhysicalView(paid,dict(party=(member,)))
            planned=_route(query,'pc',1)
            self.assertEqual(planned,((last,),last) if declared_clear else ((first,),first))

"""C47 actual attached sources retain distinct animal health and placement."""
from dataclasses import replace
from unittest import TestCase

from tests.support.portal_mounts import mounted_portal_scene
from towr.domain.faith_undead_prayer_models import UndeadMind
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_portal_prayer_models import pc_portal_physical_subjects
from towr.domain.condition_models import Condition


class PortalMountSourceTests(TestCase):
    def test_existing_animal_profile_wound_and_intrinsic_drained_are_not_replaced_by_initial_health(self):
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_actor_models import pc_actor_npc_update
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
        from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
        from towr.rules.injury_resolution import resolve_profile_wound
        state=prepare_pc_melee_state(mounted_portal_scene(mount=CombatMount.DEMIGRYPH,mind=UndeadMind.SENTIENT))
        before=state.companions[0].snapshot.state.injury
        wound=resolve_profile_wound(ProfileWoundRequest('actual:animal-wound',ProfileNpcType.BRUTE,before))
        injury=companion_wound_band_injury(companion_profile(state,'pc:mount'),wound.state)
        current=MorrPhysicalView(state,pc_actor_npc_update(state,'pc:mount',injury=injury))
        source=pc_portal_physical_subjects(current,'pc')[1][1]
        self.assertEqual(source.current_body.snapshot.state.injury.wounds,1)
        self.assertTrue(source.current_body.snapshot.state.injury.conditions.has(Condition.DRAINED))
        self.assertEqual(source.original_body.snapshot.state.injury.wounds,0)
        self.assertEqual(source.profile,companion_profile(state,'pc:mount'))

    def test_own_drained_removes_animal_glorious_without_borrowing_rider_fate(self):
        from unittest.mock import patch
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_npc_update
        from towr.domain.pc_companion_effect_models import companion_test_request
        from towr.domain.test_models import Skill,DiceModifier,QualityModifier,TestQuality
        state=prepare_pc_melee_state(mounted_portal_scene(mind=UndeadMind.SENTIENT))
        body=state.companions[0].snapshot.state.injury
        current=MorrPhysicalView(state,pc_actor_npc_update(state,'pc:mount',injury=replace(
            body,conditions=body.conditions.with_condition(Condition.DRAINED))))
        # Isolate the Condition transform from the separately owned ongoing
        # effects supplier. This does not admit a fabricated magic invocation.
        supplied=((DiceModifier('test:bonus',1),DiceModifier('test:penalty',-1)),(
            QualityModifier('test:glorious',TestQuality.GLORIOUS),QualityModifier('test:grim',TestQuality.GRIM)))
        with patch('towr.domain.pc_ongoing_test_models.pc_ongoing_test_modifiers',return_value=supplied):
            actual=companion_test_request(current,'pc:mount','actual:own-willpower',Skill.WILLPOWER)
        self.assertEqual(actual.dice_modifiers,(supplied[0][1],))
        self.assertEqual(actual.quality_modifiers,(supplied[1][1],))

    def test_remount_requires_actual_same_side_instead_of_joining_across_the_line(self):
        from tests.integration.test_pc_portal_mounts import active
        from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount,execute_pc_portal_dismount
        from towr.domain.pc_portal_prayer_models import (PcPortalLocalMoveIntent,PortalPhysicalView,
            pc_portal_remount_permitted,validate_pc_portal_remount)
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.domain.faith_undead_prayer_models import PortalSide
        from tests.helpers import SequenceRandom
        before=active();zone=before.battlefield.spatial.placement_for('pc').zone_id
        identifier=pc_melee_action_id(before,'pc')+':portal-dismount:'+str(len(before.history))
        intent=PcPortalLocalMoveIntent(identifier+':local','pc','actual:mounted-line',zone,PortalSide.FIRST,PortalSide.SECOND)
        request=build_pc_portal_dismount(before,'pc',intent)
        self.assertTrue(pc_portal_remount_permitted(request.segment_request.view,'pc','pc:mount'))
        proof=execute_pc_portal_dismount(request,SequenceRandom(()))
        actual=PortalPhysicalView(MorrPhysicalView(before,proof.updates),proof.result.histories,proof.result.sides)
        self.assertFalse(pc_portal_remount_permitted(actual,'pc','pc:mount'))
        with self.assertRaisesRegex(ValueError,'different or unknown Portal sides'):
            validate_pc_portal_remount(actual,'pc','pc:mount')
        unknown=replace(actual,sides=tuple(fact for fact in actual.sides if fact.actor_id!='pc:mount'))
        self.assertFalse(pc_portal_remount_permitted(unknown,'pc','pc:mount'))

    def test_existing_current_json_roundtrips_real_mount_mind_and_physical_side_sources(self):
        import json
        from towr.adapters._pc_melee_scenario_json import scenario_document,parse_scenario
        from towr.adapters.pc_melee_json_errors import PcMeleeInputError
        from towr.adapters.pc_melee_json_schema import _validator
        source=mounted_portal_scene(mind=UndeadMind.SENTIENT,rider_undead=True)
        wire=json.loads(json.dumps(scenario_document(source)))
        _validator('request').evolve(schema={'$ref':'urn:towr:pc-melee:common:1#/$defs/scenario'}).validate(wire)
        result=parse_scenario(wire,path_prefix='$.scenario',error_type=PcMeleeInputError)
        self.assertEqual(result,source)
        self.assertEqual(result.battlefield.faith_context.portal_scene.undead_minds,
            source.battlefield.faith_context.portal_scene.undead_minds)
        self.assertNotIn('attached_subject',wire['battlefield']['faith_context']['portal_scene'])

    def test_airborne_dismount_preparation_requires_its_real_fall_owner(self):
        from types import SimpleNamespace
        from tests.integration.test_pc_portal_mounts import active
        from towr.domain.pc_portal_dismount_models import _prepare
        from towr.domain.pc_battlefield_models import PcAirspaceSpec,with_actor_placement
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        before=active();source=before.source
        source=replace(source,battlefield=replace(source.battlefield,airspace=PcAirspaceSpec()))
        ground=prepare_pc_melee_state(source)
        # A proposed physical view tests this source boundary only; it is not
        # an admitted flying step or a replacement for a real Fly receipt.
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.rules.turn_resolution import start_combat_turn
        ground=commit(ground,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(ground,'pc')+':start',ground.round_state,'pc')))
        air=ground.battlefield.air_to_ground[0][0]
        current=MorrPhysicalView(ground,{'battlefield':with_actor_placement(ground.battlefield,'pc',air)})
        with self.assertRaisesRegex(ValueError,'actual falling/landing'):
            _prepare(SimpleNamespace(source=current,actor_id='pc',id='test:airborne',intent=()))

    def test_voluntary_preparation_retains_the_actual_body_and_uses_foot_speed(self):
        from tests.integration.test_pc_portal_mounts import active
        from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount
        from towr.domain.pc_portal_prayer_models import PcPortalLocalMoveIntent
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.domain.faith_undead_prayer_models import PortalSide
        from towr.domain.movement_models import MovementSpeed
        before=active();actor='pc';zone=before.battlefield.spatial.placement_for(actor).zone_id
        identifier=pc_melee_action_id(before,actor)+':portal-dismount:'+str(len(before.history))
        local=PcPortalLocalMoveIntent(identifier+':local',actor,'actual:mounted-line',zone,PortalSide.FIRST,PortalSide.SECOND)
        request=build_pc_portal_dismount(before,actor,local)
        self.assertIs(request.source,before)
        self.assertEqual(request.body.snapshot,before.companions[0].snapshot)
        self.assertEqual(request.body.retained_since_round,before.round_state.round_number)
        self.assertEqual(request.plan.speed,MovementSpeed.NORMAL)
        self.assertEqual(request.segment_request.view.battlefield.spatial.placement_for('pc:mount').zone_id,zone)
        self.assertTrue(before.mounts[0].mounted)
        self.assertFalse(request.mount.mounted)
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in before.battlefield.spatial.placements))
        # A mounted Fast source cannot launder two Zones into this foot move.
        graph=before.battlefield.spatial.graph;one=graph.adjacent_zone_ids(zone)[0]
        two=next(value for value in graph.adjacent_zone_ids(one) if value!=zone)
        with self.assertRaisesRegex(ValueError,'exceeds the creature'):
            build_pc_portal_dismount(before,actor,(one,two))

    def test_attached_source_binds_actual_health_and_never_creates_a_second_entity(self):
        state=prepare_pc_melee_state(mounted_portal_scene(mind=UndeadMind.SENTIENT))
        subjects=pc_portal_physical_subjects(state,'pc')
        self.assertEqual(tuple(actor for actor,_ in subjects),('pc','pc:mount'))
        source=subjects[1][1]
        self.assertEqual(source.current_body,state.companions[0])
        self.assertEqual(source.original_body.snapshot.state.injury.wounds,0)
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in state.battlefield.spatial.placements))
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in state.round_state.participants))
        wrong=replace(source.current_body,snapshot=replace(source.current_body.snapshot,state=replace(
            source.current_body.snapshot.state,injury=replace(source.current_body.snapshot.state.injury,
                conditions=source.current_body.snapshot.state.injury.conditions.with_condition(Condition.DRAINED)))))
        with self.assertRaisesRegex(ValueError,'current health'):
            replace(source,current_body=wrong)
        with self.assertRaises((TypeError,ValueError)):replace(source,mounted=replace(source.mounted,mounted=False))
        with self.assertRaises((TypeError,ValueError)):replace(source,rider_entity_id='minion1')

    def test_lower_companion_source_uses_the_real_pc_allied_npc_and_enemy_sides(self):
        from tests.integration.test_pc_initial_morr_prayer import allied_source
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_mount_companion_owner import initial_pc_companions
        from towr.domain.turn_models import CombatSide
        source=allied_source();pc=replace(source.party[0],mount=CombatMount.HORSE)
        allies=tuple(replace(row.definition.generated_components,mount=CombatMount.HORSE).participant(
            row.state.actor_id,side=row.state.side) for row in source.npc_allies)
        enemies=tuple(replace(row.definition.generated_components,mount=CombatMount.HORSE).participant(
            row.state.actor_id,side=row.state.side) for row in source.enemies)
        actual=replace(source,party=(pc,),npc_allies=allies,enemies=enemies,facts=replace(source.facts,unmounted=False))
        rows=initial_pc_companions(actual)
        self.assertEqual({row.rider_id:row.snapshot.state.side for row in rows},
            {'pc':CombatSide.PLAYERS_AND_ALLIES,'ally':CombatSide.PLAYERS_AND_ALLIES,'minion1':CombatSide.OPPOSITION})

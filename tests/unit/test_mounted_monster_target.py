"""Mounted Monstrosity body/geometry ownership (PG1.4 V124; GM1.1 VII92)."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_mount_companion_owner import source
from towr.domain.pc_actor_models import (
    pc_active_actor_ids, pc_attack_target_ids, pc_spatial_actor_id,
)
from towr.domain.pc_battlefield_models import PcBattlefieldSpec, battlefield_range
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.pc_scene_feature_models import PcVisibilityFact, scene_attack_visibility, scene_sight_clear
from towr.domain.pc_short_opening_models import pc_enemy_range
from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.test_models import Skill
from towr.domain.pc_mounted_monster_target_models import MountedMonsterTarget, declared_mounted_monster_target


def mounted_source():
    original = source()
    pc = replace(original.party[0], mount=CombatMount.GRIFFON, rider_kind=RiderKind.HUMAN)
    npc = replace(original.enemies[0].definition.generated_components,
        mount=CombatMount.GRIFFON,rider_kind=RiderKind.HUMAN)
    return replace(original,party=(pc,),enemies=(npc.participant('minion1'),))


class MountedMonsterTargetTests(TestCase):
    def test_direct_target_has_the_shared_placement_without_an_extra_turn(self):
        state = initial_pc_melee_state(mounted_source())
        self.assertEqual(pc_active_actor_ids(state),('pc1','minion1'))
        self.assertEqual(tuple(row.entity_id for row in state.battlefield.spatial.placements),
            ('pc1','minion1'))
        self.assertEqual(tuple(row.entity_id for row in state.round_state.participants),
            ('pc1','minion1'))
        for actor, rider in (('pc1','minion1'),('minion1','pc1')):
            with self.subTest(actor=actor):
                body = rider + ':mount'
                self.assertEqual(pc_attack_target_ids(state,actor),(rider,body))
                self.assertEqual(pc_spatial_actor_id(state,body),rider)
                self.assertEqual(state.battlefield.spatial.placement_for(body),
                    state.battlefield.spatial.placement_for(rider))
                self.assertIs(battlefield_range(state.battlefield,actor,body),Range.CLOSE)
                self.assertIs(pc_enemy_range(state,actor,body),Range.CLOSE)
                self.assertTrue(pc_battlefield_attack_available(state,actor,body))
                visibility = scene_attack_visibility(state,actor,body,Skill.MELEE)
                self.assertTrue(visibility.visible)
                self.assertEqual(visibility.target_id,body)
                self.assertEqual(visibility.target_zone_id,
                    state.battlefield.spatial.placement_for(rider).zone_id)

    def test_regular_steed_does_not_become_a_separate_direct_target(self):
        state = initial_pc_melee_state(source())
        self.assertEqual(pc_attack_target_ids(state,'pc1'),('minion1',))
        self.assertEqual(pc_spatial_actor_id(state,'minion1:mount'),'minion1:mount')
        self.assertFalse(pc_battlefield_attack_available(state,'pc1','minion1:mount'))

    def test_shared_visibility_blocks_an_attack_on_the_other_body(self):
        scenario = mounted_source()
        scenario = replace(scenario,facts=replace(scenario.facts,all_opponents_close=False),
            battlefield=PcBattlefieldSpec(Range.MEDIUM,Range.LONG,
            visibility=(PcVisibilityFact('pc1','minion1',False),)))
        state = initial_pc_melee_state(scenario)
        self.assertIs(pc_enemy_range(state,'pc1','minion1:mount'),Range.MEDIUM)
        self.assertFalse(scene_sight_clear(state,'pc1','minion1:mount'))
        self.assertFalse(scene_attack_visibility(state,'pc1','minion1:mount',Skill.SHOOTING).visible)

    def test_explicit_declaration_changes_only_its_actual_round_and_rider(self):
        source = mounted_source()
        state = initial_pc_melee_state(source)
        self.assertEqual(declared_mounted_monster_target(state,'pc1','minion1'),'minion1')
        source = replace(source,mounted_monster_targets=(MountedMonsterTarget('pc1','minion1',1,'gm:target'),))
        state = initial_pc_melee_state(source)
        self.assertEqual(declared_mounted_monster_target(state,'pc1','minion1'),'minion1:mount')
        self.assertEqual(declared_mounted_monster_target(state,'minion1','pc1'),'pc1')
        with self.assertRaises(ValueError):
            replace(source,mounted_monster_targets=(MountedMonsterTarget('pc1','minion1',1,'gm:target'),
                MountedMonsterTarget('pc1','minion1',1,'gm:repeat')))

    def test_alias_cannot_invent_a_separate_position_or_spend_movement(self):
        from towr.domain.spatial_models import AttachedEntityAlias
        from towr.domain.pc_battlefield_models import with_actor_placement
        state = initial_pc_melee_state(mounted_source())
        field = state.battlefield
        spatial = field.spatial
        zone = spatial.placement_for('minion1').zone_id
        with self.assertRaises(ValueError):
            with_actor_placement(field,'minion1:mount',zone)
        with self.assertRaises(ValueError):
            replace(spatial,attached_aliases=(*spatial.attached_aliases,
                AttachedEntityAlias('invented','minion1:mount')))
        with self.assertRaises(ValueError):
            replace(state,battlefield=replace(field,spatial=replace(spatial,attached_aliases=())))

    def test_detachment_retains_independent_monstrosity_without_talent(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_actor_models import pc_companion_turn_eligible
        from towr.domain.pc_melee_result_models import PcMeleeStep
        from towr.domain.pc_mount_models import expected_pc_dismount
        from towr.domain.pc_mount_retention_models import expected_pc_mount_retention, MonstrosityRetentionSource
        original = initial_pc_melee_state(mounted_source())
        member = original.party[0]
        # Prepared actual Prone prefix; native proof still owns detachment.
        state = replace(original,party=(replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.PRONE))),))
        dismounted = PcMeleeStep(state,expected_pc_dismount(state)).state
        self.assertNotIn('pc1:mount',tuple(row.body_id for row in dismounted.battlefield.spatial.attached_aliases))
        retention = expected_pc_mount_retention(dismounted)
        self.assertIs(type(retention.source),MonstrosityRetentionSource)
        retained = PcMeleeStep(dismounted,retention).state
        self.assertEqual(pc_spatial_actor_id(retained,'pc1:mount'),'pc1:mount')
        self.assertIn('pc1:mount',pc_active_actor_ids(retained))
        self.assertFalse(pc_companion_turn_eligible(retained,'pc1:mount'))
        self.assertNotIn('pc1:mount',tuple(row.entity_id for row in retained.round_state.participants))
        self.assertEqual(retention.previous.snapshot,retention.state.snapshot)
        self.assertIs(battlefield_range(retained.battlefield,'pc1','pc1:mount'),Range.CLOSE)
        with self.assertRaises(ValueError):
            PcMeleeStep(retained,retention)

    def test_retained_monstrosity_can_charge_after_its_riders_defeat(self):
        from towr.domain.pc_actor_models import pc_companion_turn_eligible
        from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre, build_pc_battlefield_charge
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_npc_recover_selected
        from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_round_participants, pc_melee_action_id
        from towr.domain.pc_mount_models import expected_pc_dismount
        from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
        from towr.domain.turn_models import (CombatRoundAdvanceRequest, CombatTurnStartRequest, ManoeuvreKind,
            CombatActionSlotRequest, CombatActionDeclaration, CombatActionKind, ActionSlotGrant)
        from towr.rules.turn_resolution import advance_combat_round, start_combat_turn, reserve_combat_action_slot
        base = mounted_source()
        source = replace(base,max_rounds=2, facts=replace(base.facts,all_opponents_close=False),
            battlefield=replace(base.battlefield,initial_range=Range.MEDIUM))
        initial = initial_pc_melee_state(source)
        rider=initial.enemies[0]
        # Prepared defeated profile rider as in the direct-retention test.
        injury=replace(rider.state.injury,wounds=rider.state.injury.wound_limit,defeated=True)
        state=replace(initial,enemies=(replace(rider,state=replace(rider.state,injury=injury)),))
        state=PcMeleeStep(state,expected_pc_dismount(state)).state
        state=PcMeleeStep(state,expected_pc_mount_retention(state)).state
        self.assertIn('minion1:mount',pc_active_actor_ids(state))
        state=replace(state,round_state=replace(state.round_state,completed_turn_entity_ids=('pc1','minion1')))
        participants=pc_melee_round_participants(state)
        state=PcMeleeStep(state,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
            state.round_state,participants))).state
        actor='minion1:mount'
        self.assertTrue(pc_companion_turn_eligible(state,actor))
        state=replace(state,round_state=replace(state.round_state,completed_turn_entity_ids=('pc1',)))
        state=PcMeleeStep(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',
            state.round_state,actor))).state
        proposal=proposed_pc_battlefield_manoeuvre(state)
        self.assertIs(proposal.kind,ManoeuvreKind.CHARGE)
        self.assertEqual(proposal.actor_id,actor)
        self.assertEqual(proposal.target_id,'pc1')
        self.assertFalse(pc_battlefield_npc_recover_selected(state))
        declaration=CombatActionDeclaration(CombatActionKind.MANOEUVRE,manoeuvre=ManoeuvreKind.CHARGE)
        from towr.domain.pc_melee_result_models import pc_melee_action_declaration
        self.assertEqual(pc_melee_action_declaration(state),declaration)
        state=replace(state,round_state=reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,declaration,ActionSlotGrant.STANDARD)).state)
        charge=build_pc_battlefield_charge(state,'pc1')
        self.assertEqual(charge.actor_id,actor)
        self.assertEqual(charge.target_id,'pc1')

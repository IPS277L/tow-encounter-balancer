"""Real Portal movement cannot erase Charge's beginning-of-turn restriction.

Portal/dismount journals below are genuine. The later reserved clocks are
explicit read-only preparation views, not claimed native battle transitions.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_portal_mounts import active
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.pc_battlefield_manoeuvre_models import build_pc_battlefield_charge
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.pc_melee_result_models import PcMeleeStep,pc_melee_action_id
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent,build_pc_portal_movement,execute_pc_portal_movement,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import (
    ActionSlotGrant,CombatActionDeclaration,CombatActionKind,CombatActionSlotRequest,ManoeuvreKind,
)
from towr.rules.turn_resolution import reserve_combat_action_slot


def prepared_charge(state,round_number):
    clock=replace(state.round_state,round_number=round_number,
        active_turn=replace(state.round_state.active_turn,action_slots=()))
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('prepared:charge:reserve',clock,'pc',
        CombatActionDeclaration(CombatActionKind.MANOEUVRE,ManoeuvreKind.CHARGE),ActionSlotGrant.STANDARD))
    field=replace(state.battlefield,spatial=replace(state.battlefield.spatial,round_number=round_number))
    return MorrPhysicalView(state,dict(round_state=reserved.state,battlefield=field))


class PortalChargeOriginTests(TestCase):
    def test_existing_faith_free_movement_preserves_the_same_beginning_of_turn_source(self):
        from tests.integration.test_pc_prayer_effects import connected
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move,execute_pc_faith_free_move
        before,paid=connected(PrayerId.STAGS_LEAP)
        before=PcMeleeStep(before,paid).state
        self.assertIs(battlefield_range(before.battlefield,'pc','minion1'),RangedWeaponRange.CLOSE)
        graph=before.battlefield.spatial.graph
        origin=before.battlefield.spatial.placement_for('pc').zone_id
        first=graph.adjacent_zone_ids(origin)[0]
        after=PcMeleeStep(before,execute_pc_faith_free_move(build_pc_faith_free_move(
            before,'pc',(first,)))).state
        with self.assertRaisesRegex(ValueError,'began|begin|Close|close'):
            build_pc_battlefield_charge(prepared_charge(after,1),'minion1')
        self.assertFalse(build_pc_battlefield_charge(prepared_charge(after,2),
            'minion1').actor_began_turn_in_enemy_close_range)

    def test_real_portal_and_dismount_keep_the_original_close_prohibition_only_for_that_turn(self):
        from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount,execute_pc_portal_dismount
        for dismount in (False,True):
            with self.subTest(dismount=dismount):
                before=active(mount=CombatMount.HORSE,mind=None)
                self.assertIs(battlefield_range(before.battlefield,'pc','minion1'),RangedWeaponRange.CLOSE)
                kind='portal-dismount' if dismount else 'portal-move'
                identifier=pc_melee_action_id(before,'pc')+':'+kind+':'+str(len(before.history))
                zone=before.battlefield.spatial.placement_for('pc').zone_id
                intent=PcPortalLocalMoveIntent(identifier+':local','pc','actual:mounted-line',zone,
                    PortalSide.FIRST,PortalSide.SECOND)
                build,execute=((build_pc_portal_dismount,execute_pc_portal_dismount) if dismount else
                    (build_pc_portal_movement,execute_pc_portal_movement))
                after=PcMeleeStep(before,execute(build(before,'pc',intent) if dismount else build(before,intent),
                    SequenceRandom(()))).state
                self.assertIs(battlefield_range(after.battlefield,'pc','minion1'),RangedWeaponRange.SHORT)
                with self.assertRaisesRegex(ValueError,'began|begin|Close|close'):
                    build_pc_battlefield_charge(prepared_charge(after,1),'minion1')
                self.assertFalse(build_pc_battlefield_charge(prepared_charge(after,2),
                    'minion1').actor_began_turn_in_enemy_close_range)

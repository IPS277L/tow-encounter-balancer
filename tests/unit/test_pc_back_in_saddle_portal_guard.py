"""Prepared physical source guards, not admission of a fabricated native frame."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_portal_mounts import active
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.magic_models import WizardMagicState
from towr.domain.pc_back_in_saddle_models import configure_back_in_saddle_recover
from towr.domain.pc_melee_result_models import pc_melee_action_id
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount, execute_pc_portal_dismount
from towr.domain.pc_portal_prayer_models import PcPortalLocalMoveIntent, PortalPhysicalView
from towr.domain.recover_models import RecoverMountFollowUp, RecoverStandardChoice


class BackInSaddlePortalRequestGuards(TestCase):
    def test_prefilled_mount_cannot_bypass_opposite_or_unknown_sides_before_recover(self):
        before = active()
        zone = before.battlefield.spatial.placement_for('pc').zone_id
        identifier = pc_melee_action_id(before, 'pc') + ':portal-dismount:' + str(len(before.history))
        intent = PcPortalLocalMoveIntent(identifier + ':local', 'pc', 'actual:mounted-line',
            zone, PortalSide.FIRST, PortalSide.SECOND)
        request = build_pc_portal_dismount(before, 'pc', intent)
        choice = RecoverStandardChoice(WizardMagicState(),
            mount=RecoverMountFollowUp('recover:mount', 'pc', 'pc:mount', True, False))
        # This actual proposed dismount view keeps both bodies on the same side.
        self.assertEqual(configure_back_in_saddle_recover(request.segment_request.view,
            'pc', 'recover', choice), choice)
        crossing = execute_pc_portal_dismount(request, SequenceRandom(()))
        opposite = PortalPhysicalView(MorrPhysicalView(before, crossing.updates),
            crossing.result.histories, crossing.result.sides)
        unknown = replace(opposite,
            sides=tuple(fact for fact in opposite.sides if fact.actor_id != 'pc:mount'))
        for state in (opposite, unknown):
            with self.subTest(sides=state.sides):
                with self.assertRaisesRegex(ValueError, 'different or unknown Portal sides'):
                    configure_back_in_saddle_recover(state, 'pc', 'recover', choice)
                # Ordinary callers without a mount follow-up retain their choice.
                ordinary = replace(choice, mount=None)
                self.assertEqual(configure_back_in_saddle_recover(state,
                    'pc', 'recover', ordinary), ordinary)

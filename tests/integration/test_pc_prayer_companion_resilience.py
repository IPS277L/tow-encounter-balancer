"""Real paid auras follow actual animal geometry without a second mounted target."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.portal_mounts import mounted_portal_scene
from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_catalog import PrayerId,prayer_definition
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect


def paid_mount(prayer):
    source=mounted_portal_scene(mount=CombatMount.HORSE,mind=None)
    member=replace(source.party[0],talents=faith_talents(3,deity=prayer_definition(prayer).deity))
    before=prepare_pc_melee_state(replace(source,party=(member,)))
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',prayer,('pc',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    return PcMeleeStep(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state


class PrayerCompanionResilienceTests(TestCase):
    def test_paid_prayers_do_not_create_independent_geometry_for_a_ridden_animal(self):
        for prayer in (PrayerId.STAGS_LEAP,PrayerId.SHIELD_OF_MYRMIDIA):
            with self.subTest(prayer=prayer):
                state=paid_mount(prayer)
                body=state.companions[0].snapshot
                self.assertEqual(body.state.current_resilience,body.definition.resilience)
                self.assertNotIn('pc:mount',tuple(row.entity_id for row in state.battlefield.spatial.placements))
                self.assertNotIn('pc:mount',tuple(row.entity_id for row in state.round_state.participants))
                self.assertEqual(replace(state),state)

    def test_actual_dismount_gives_the_separate_body_its_real_current_aura_once(self):
        from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount,execute_pc_portal_dismount
        from towr.domain.pc_portal_prayer_models import PcPortalLocalMoveIntent
        state=paid_mount(PrayerId.SHIELD_OF_MYRMIDIA)
        zone=state.battlefield.spatial.placement_for('pc').zone_id
        identifier=pc_melee_action_id(state,'pc')+':portal-dismount:'+str(len(state.history))
        intent=PcPortalLocalMoveIntent(identifier+':local','pc','actual:mounted-line',zone,
            PortalSide.FIRST,PortalSide.SECOND,close_to_ids=('pc:mount','minion1'))
        proof=execute_pc_portal_dismount(build_pc_portal_dismount(state,'pc',intent),SequenceRandom(()))
        after=PcMeleeStep(state,proof).state
        body=after.companions[0].snapshot
        self.assertEqual(body.state.current_resilience.total,body.definition.resilience.total+1)
        self.assertEqual(body.state.current_resilience.non_armour_bonus,1)
        self.assertEqual(body.state.injury,state.companions[0].snapshot.state.injury)
        self.assertEqual(after.participant('pc').fate,state.participant('pc').fate)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertFalse(after.mounts[0].mounted)
        self.assertEqual(replace(after),after)

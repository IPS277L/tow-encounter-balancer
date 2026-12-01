"""An actual protected body's Portal Tests and independent Drained receipt."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_initial_morr_prayer import allied_source
from tests.integration.test_pc_morr_combat import finish_turn
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import (
    FaithPortalScene,PortalBoundaryOffer,PortalRouteFact,PortalRouteRelation,PortalActorSideFact,
)
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.faith_undead_prayer_models import (
    FaithUndeadCreatureFact,UndeadMind,PortalThresholdShape,PortalShapeKind,PortalSide,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent,prepare_pc_portal_effect,build_pc_portal_movement,execute_pc_portal_movement,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts


class PortalMorrTests(TestCase):
    def test_paid_crossing_preserves_the_actual_protection_and_updates_its_same_body(self):
        source=allied_source();member=source.party[0]
        member=replace(member,talents=faith_talents(3,deity=DeityId.MORR),
            faith=FaithBattleSource('gm:pc-faith',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
            pc=replace(member.pc,reason=3,willpower=5))
        zone=source.facts.zone_id+':zone:0'
        shape=PortalThresholdShape('actual:line','gm:line',PortalShapeKind.LINE,(zone,))
        path=PortalRouteFact('actual:step','gm:step',zone,zone,PortalRouteRelation.CROSSING,
            zone,PortalSide.FIRST,PortalSide.SECOND,1)
        context=source.battlefield.faith_context
        portal=FaithPortalScene(context.gm_confirmation_id,(PortalBoundaryOffer(shape,('pc',),(path,)),),
            (FaithUndeadCreatureFact('gm:pc-undead','pc',UndeadMind.SENTIENT),),
            (PortalActorSideFact('initial:side','gm:side',shape.boundary_id,'pc',zone,PortalSide.FIRST),))
        context=replace(context,portal_scene=portal,consciousness=(*context.consciousness,
            FaithConsciousnessFact('gm:pc-awake','pc',True)))
        source=replace(source,party=(member,),battlefield=replace(source.battlefield,faith_context=context))
        before=prepare_pc_melee_state(source)
        ward=execute_pc_morr_prayer(build_pc_morr_prayer(before,'ally','pc'))
        protected=PcMeleeStep(before,ward).state
        ready=finish_turn(protected)
        action=execute_pc_prayer_action(build_pc_prayer_action(ready,'pc',PrayerId.PORTALS_THRESHOLD,
            (shape.boundary_id,)))
        active=PcMeleeStep(ready,PcPrayerEffectProof(action,prepare_pc_portal_effect(ready,action))).state
        identifier=pc_melee_action_id(active,'pc')+':portal-move:'+str(len(active.history))
        intent=PcPortalLocalMoveIntent(identifier+':local','pc',shape.boundary_id,zone,
            PortalSide.FIRST,PortalSide.SECOND,close_to_ids=('ally','minion1'))
        move=execute_pc_portal_movement(build_pc_portal_movement(active,intent),
            SequenceRandom((1,1,1,10,10,10)))
        after=PcMeleeStep(active,move).state
        ledger=next(row for row in after.morr_protections if row.target_id=='pc')
        self.assertEqual(ledger.state,after.participant('pc').injury)
        self.assertTrue(ledger.state.conditions.has(Condition.DRAINED))
        self.assertTrue(ledger.current_contact.active)
        self.assertEqual(ledger.state.wounds,active.participant('pc').injury.wounds)
        self.assertEqual(after.participant('pc').fate,active.participant('pc').fate)
        self.assertEqual(after.round_state,active.round_state)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertEqual(replace(after),after)
        # A distinct legal branch breaks the real two-hand contact at the
        # movement phase, before an enclosing Run could request its next Test.
        separated=execute_pc_portal_movement(build_pc_portal_movement(active,
            replace(intent,close_to_ids=('minion1',))),SequenceRandom((1,1,1,10,10,10)))
        settled=next(row for row in separated.result.updates['morr_protections'] if row.target_id=='pc')
        self.assertFalse(settled.current_contact.active)
        separate_after=PcMeleeStep(active,separated).state
        self.assertEqual(separate_after.morr_protections,(settled,))
        self.assertEqual(separate_after.participant('pc').injury,settled.state)

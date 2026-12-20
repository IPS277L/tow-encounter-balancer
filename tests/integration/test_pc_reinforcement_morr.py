"""Real Miracle arrival/contact closure followed by independent Howl expiry."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_summon_morr import scene,settle
from tests.integration.test_pc_summons import invocation
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.faith_miracle_reinforcement_models import MiracleArrival
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,pc_melee_round_participants
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_reinforcement_end_models import expected_pc_reinforcement_battle_end
from towr.domain.pc_summon_models import expected_pc_summon_battle_end
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.rules.turn_resolution import advance_combat_round


class PcReinforcementMorrTests(TestCase):
    def test_departed_living_ward_keeps_its_closed_archive_during_later_howl_expiry(self):
        description=scene()
        from tests.integration.test_pc_initial_morr_prayer import source as priest_source
        pc=priest_source(held=False,rank=3).party[0]
        context=description.battlefield.faith_context
        zone=prepare_pc_melee_state(description).battlefield.spatial.placement_for('pc').zone_id
        template=reinforcement_source().battlefield.faith_context.miracle_offers[0].reinforcements[0]
        spec=replace(template,arrival=MiracleArrival(zone,('pc','minion1'),()))
        offer=FaithMiracleOffer('gm:morr-help',context.gm_confirmation_id,DeityId.MORR,
            MiracleTiming.OWN_TURN,MiracleCost.FREE,(),('pc',),reinforcements=(spec,))
        ally=replace(description.npc_allies[0].definition.generated_components,weapon_skill=6,strength=6,melee=6)
        from towr.domain.turn_models import CombatSide
        description=replace(description,party=(pc,),npc_allies=(ally.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),battlefield=replace(description.battlefield,
            faith_context=replace(context,portal_scene=None,miracle_offers=(offer,))))
        state=prepare_pc_melee_state(description)
        state=PcMeleeStep(state,invocation(state,'ally')).state
        state=finish_turn(state)
        state=PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        target=state.reinforcements[0].source.actor_id
        state=PcMeleeStep(state,execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc',target))).state
        self.assertTrue(state.morr_protections[0].current_contact.active)
        state=finish_turn(state)
        state=finish_turn(settle(strike(start_attack(state),attacker_value=10)))
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
            state.source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
        state=settle(strike(start_attack(state)))
        self.assertFalse(state.live_enemies)
        from towr.domain.pc_faith_battle_end_models import expected_pc_faith_battle_end
        prayers = expected_pc_faith_battle_end(state)
        self.assertIsNotNone(prayers)
        state = PcMeleeStep(state, prayers).state
        ending=expected_pc_reinforcement_battle_end(state)
        state=PcMeleeStep(state,ending).state
        archived=state.morr_protections[0]
        self.assertTrue(state.reinforcements[0].departed)
        self.assertTrue(archived.current_contact.physically_broken)
        self.assertFalse(archived.current_contact.active)
        self.assertFalse(archived.dead)
        self.assertEqual(archived.state.wounds,0)
        self.assertNotIn(target,tuple(row.entity_id for row in state.battlefield.spatial.placements))
        expiry=expected_pc_summon_battle_end(state)
        self.assertIsNotNone(expiry)
        after=PcMeleeStep(state,expiry).state
        self.assertEqual(after.morr_protections,(archived,))
        self.assertTrue(after.summons[0].vanished)
        self.assertEqual(after.reinforcements,state.reinforcements)
        self.assertEqual(replace(after),after)

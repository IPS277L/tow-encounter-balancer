"""Manann's actual declared current route keeps body/resources and exposures."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from tests.helpers import SequenceRandom
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_world_context_models import FaithWorldContext
from towr.domain.faith_world_favour_models import ManannWaterFacts
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id,validate_pc_melee_state_source
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.turn_models import CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn
from towr.domain.water_scene_models import WaterScene,WaterZoneFact,ManannRescueEvent,WaterRescuePhase
from towr.domain.pc_water_rescue_models import expected_pc_water_rescue,execute_pc_water_rescue,bound_manann_water_facts


def rescue_source(*,hazards=(),fallen=True):
    source=description(PrayerId.WATERWALK)
    actual=prepare_pc_melee_state(source)
    origin=actual.battlefield.spatial.placement_for('pc').zone_id
    destination=actual.battlefield.spatial.graph.adjacent_zone_ids(origin)[0]
    context=source.battlefield.faith_context
    fact=ManannWaterFacts('gm:drift','pc','drift',True,fallen,True,destination,False)
    world=FaithWorldContext(context.gm_confirmation_id,('pc','minion1'),manann_water=(fact,))
    event=ManannRescueEvent('current','gm:current','pc','drift',1,WaterRescuePhase.START_OWN_TURN,
        origin,(destination,))
    water=WaterScene((WaterZoneFact('open','gm:open',origin,True),),hazards=hazards,rescues=(event,))
    source=replace(source,battlefield=replace(source.battlefield,water=water,faith_context=replace(context,world=world)))
    return source


def active(source):
    state=prepare_pc_melee_state(source)
    start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'pc')+':start',state.round_state,'pc'))
    return PcMeleeStep(state,PcFaithCombatProof(state,start)).state


class PcWaterRescueTests(TestCase):
    def test_future_generated_faith_body_uses_its_own_template_and_actual_first_turn(self):
        from tests.integration.test_pc_initial_morr_prayer import source as priest_source
        from tests.unit.test_talent_actor_source import npc
        from tests.unit.test_faith_sources import faith_talents
        from tests.integration.test_pc_morr_combat import commit,finish_turn
        from tests.integration.test_pc_world_prayers import miss_turn
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
        from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementSpec,MiracleArrival,MiracleReinforcementDisposition,CreatureNature
        from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
        from towr.domain.talent_models import DeityId,TalentOwnerFacts
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import pc_melee_round_participants,pc_melee_next_actor
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.rules.turn_resolution import advance_combat_round
        from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
        from towr.domain.pc_prayer_intent_models import PcFaithPrayerChoice
        from towr.domain.pc_faith_models import actor_faith
        source=priest_source(held=True,rank=3,deity=DeityId.MANANN)
        actual=prepare_pc_melee_state(source);origin=actual.battlefield.spatial.placement_for('pc').zone_id
        destination=actual.battlefield.spatial.graph.adjacent_zone_ids(origin)[0]
        context=source.battlefield.faith_context
        creature=replace(npc(),talents=faith_talents(1,deity=DeityId.MANANN),
            faith=FaithBattleSource('gm:arriving-faith',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),endurance=4)
        spec=MiracleReinforcementSpec('mariner',creature,MiracleArrival(origin,('pc','minion1'),()),
            MiracleReinforcementDisposition.REMAIN,nature=CreatureNature.CORPOREAL,conscious=True)
        offer=FaithMiracleOffer('gm:mariner',context.gm_confirmation_id,DeityId.MANANN,
            MiracleTiming.OWN_TURN,MiracleCost.FREE,(),('pc',),reinforcements=(spec,))
        selector=MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,True,'pc',offer.id,spec.id)
        drift=ManannWaterFacts('gm:future-drift',None,'future-drift',True,True,True,destination,False,body_source=selector)
        world=FaithWorldContext(context.gm_confirmation_id,('pc','minion1'),manann_water=(drift,))
        event=ManannRescueEvent('future-current','gm:future-current',None,'future-drift',2,
            WaterRescuePhase.START_OWN_TURN,origin,(destination,),body_source=selector)
        water=WaterScene((WaterZoneFact('future-sea','gm:sea',origin,True),),rescues=(event,))
        source=replace(source,max_rounds=3,battlefield=replace(source.battlefield,water=water,
            faith_context=replace(context,world=world,miracle_offers=(offer,))))
        state=prepare_pc_melee_state(source)
        self.assertIsNone(expected_pc_water_rescue(state))
        self.assertEqual(bound_manann_water_facts(state,'pc'),())  # no summoner template loan
        birth=build_pc_miracle(state,'pc',offer.id);state=PcMeleeStep(state,birth).state
        actor=state.reinforcements[0].source.actor_id
        own=actor_faith(state,actor)
        self.assertEqual(own.observance.source.actor_id,actor)
        self.assertEqual(len(bound_manann_water_facts(state,actor)),1)
        self.assertIsNone(expected_pc_water_rescue(state))  # body waits until its actual round/turn
        choice=PcFaithPrayerChoice('pc',PrayerId.WATERWALK,('pc',))
        state=PcMeleeStep(state,execute_pc_prayer_choice(state,choice,SequenceRandom(()),None)).state
        state=finish_turn(state);state=miss_turn(state)
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(state.source.id+':r1:advance',
            state.round_state,pc_melee_round_participants(state))))
        state=PcMeleeStep(state,execute_pc_prayer_choice(state,choice,SequenceRandom(()),None)).state
        state=finish_turn(state)
        self.assertEqual(pc_melee_next_actor(state),actor)
        start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',state.round_state,actor))
        state=commit(state,start)
        request=expected_pc_water_rescue(state)
        self.assertEqual(request.actor_id,actor)
        bound,=bound_manann_water_facts(state,actor)
        self.assertIsNone(bound.template.actor_id)
        self.assertEqual(bound.template.body_source,selector)
        self.assertEqual(bound.facts.actor_id,actor)
        before=state;proof=execute_pc_water_rescue(request,SequenceRandom(()))
        after=PcMeleeStep(state,proof).state
        self.assertEqual(after.battlefield.spatial.placement_for(actor).zone_id,destination)
        self.assertEqual(after.enemy(actor).state.injury,before.enemy(actor).state.injury)
        self.assertFalse(hasattr(after.enemy(actor).state,'fate'))
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(actor_faith(after,actor).observance,own.observance)
        validate_pc_melee_state_source(pickle.loads(pickle.dumps(after)))

    def test_explicit_real_current_moves_without_action_or_free_budget_and_cannot_replay(self):
        before=active(rescue_source())
        request=expected_pc_water_rescue(before)
        self.assertIsNotNone(request)
        self.assertEqual(len(bound_manann_water_facts(before,'pc')),1)
        proof=execute_pc_water_rescue(request,SequenceRandom(()))
        after=PcMeleeStep(before,proof).state
        self.assertEqual(after.battlefield.spatial.placement_for('pc').zone_id,request.event.destination_zone_ids[-1])
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,())
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(after.participant('pc').injury,before.participant('pc').injury)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(after.participant('pc').weapon_inventory,before.participant('pc').weapon_inventory)
        self.assertIsNone(expected_pc_water_rescue(after))
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(after,proof)
        forged=deepcopy(proof);object.__setattr__(forged.request,'actor_id','minion1')
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(before,forged)
        validate_pc_melee_state_source(pickle.loads(pickle.dumps(after)))

    def test_only_pure_drowning_source_is_skipped_cold_still_uses_real_test(self):
        from towr.domain.water_scene_models import WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency
        from towr.domain.condition_models import Condition
        from towr.domain.test_models import Skill
        from towr.engine.pc_water_execution import resolve_pc_water_hazard,resolve_pc_water_route
        source=rescue_source();zone=source.battlefield.water.zones[0].zone_id
        drown=WaterHazardFact('drown','gm:drown',zone,WaterHazardKind.PURE_DROWNING,WaterHazardScope.IMMERSION,
            WaterHazardFrequency.CROSSING,Skill.ENDURANCE,2,True,())
        cold=replace(drown,id='cold',gm_confirmation_id='gm:cold',kind=WaterHazardKind.OTHER_WATER,
            failure_causes_wound=False,failure_conditions=(Condition.DRAINED,))
        source=replace(source,battlefield=replace(source.battlefield,water=replace(source.battlefield.water,hazards=(drown,cold))))
        before=active(source);request=expected_pc_water_rescue(before)
        physical=execute_pc_water_rescue(request,SequenceRandom(()))
        self.assertTrue(physical.result.paused_water)
        state=PcMeleeStep(before,physical).state
        skipped=resolve_pc_water_hazard(state,SequenceRandom(()))
        self.assertTrue(skipped.request.suppressed)
        self.assertIsNone(skipped.test);self.assertIsNone(skipped.result)
        state=PcMeleeStep(state,skipped).state
        actual=resolve_pc_water_hazard(state,SequenceRandom((10,)*20))
        self.assertFalse(actual.request.suppressed)
        self.assertFalse(actual.result.avoided)
        state=PcMeleeStep(state,actual).state
        self.assertTrue(state.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertFalse(state.participant('pc').injury.wounds)
        resumed=resolve_pc_water_route(state,SequenceRandom(()))
        after=PcMeleeStep(state,resumed).state
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,())
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        validate_pc_melee_state_source(pickle.loads(pickle.dumps(after)))

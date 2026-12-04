"""Actual parent Hazard tails and unchanged ongoing wave causes, C66."""
from copy import deepcopy
from dataclasses import fields,replace
from unittest import TestCase

from tests.support.pc_melee_fixtures import make_pc_melee_scenario, with_pc_melee_brute
from tests.support.pc_weapon_sources import initial_weapon_items
from tests.support.talent_sources import paid_talent
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof
from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof, PcInterceptorEndProof
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_models import PcMeleeWeapon, PcTwoHandedGrip
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event, prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.engine.pc_melee_runner import _run_pc_melee_loop, complete_pc_melee_step
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId


def wave_source():
    source = reinforcement_source()
    enemies = make_pc_melee_scenario(enemy_count=3, max_rounds=1)
    for i in range(1, 4):
        enemies = with_pc_melee_brute(enemies, 'minion'+str(i))
    cleaver = source.party[0]
    cleaver = replace(cleaver, pc=replace(cleaver.pc, weapon=PcMeleeWeapon.GREATAXE,
        weapon_skill=1, strength=5, toughness=20), initial_weapon_hand=PcTwoHandedGrip.BOTH,
        combat_equipment=initial_weapon_items(PcMeleeWeapon.GREATAXE, PcTwoHandedGrip.BOTH),
        talents=(*cleaver.talents, paid_talent(TalentId.CLEAVING_BLOW)),
        target_priority=enemies.party[0].target_priority, defeat_decisions=enemies.party[0].defeat_decisions)
    interceptor = replace(npc(), agility=5,
        talents=(paid_talent(TalentId.INTERCEPTOR),))
    stagger = FaithAilment('gm:existing-stagger', 'gm:existing-symptom', FaithAilmentKind.POISON,
        frozenset((Condition.STAGGERED,)))
    context = source.battlefield.faith_context
    offer = context.miracle_offers[0]
    offer = replace(offer, reinforcements=(replace(offer.reinforcements[1], npc=interceptor),))
    context = replace(context, miracle_offers=(offer,), ailments=(FaithAilmentState('minion2', (stagger,)),))
    return replace(source, party=(cleaver,), enemies=enemies.enemies, enemy_activation_order=enemies.enemy_activation_order,
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG, faith_context=context),
        max_rounds=1, facts=replace(source.facts, all_opponents_close=True, can_leave_zone=True,
            outnumbering_bonus_approved=False))


class InterceptorAreaNativeTests(TestCase):
    def assert_cold_receipt(self,step):
        copied=deepcopy(step.proof,{id(step.source):step.source})
        admitted=PcMeleeStep(step.source,copied).state
        # Admission validates the complete source journal. Compare its physical
        # result separately: recursive equality of the copied Faith DAG repeats
        # the same historical before-frame comparisons exponentially.
        for field in fields(type(admitted)):
            if field.name not in ('history','faith_combat_steps'):
                self.assertEqual(getattr(admitted,field.name),getattr(step.state,field.name),field.name)
        self.assertEqual(len(admitted.history),len(step.state.history))
        self.assertEqual(tuple(type(p) for p in admitted.history),tuple(type(p) for p in step.state.history))
        self.assertEqual(len(admitted.faith_combat_steps),len(step.state.faith_combat_steps))

    def test_dirty_coward_ack_retains_only_actual_ongoing_symptom(self):
        from towr.domain.pc_npc_catalog import create_pc_book_npc,PcBookNpcProfile
        from towr.domain.pc_cleaving_blow_models import PcCleavingMinionDefeatProof
        source=wave_source()
        goblin=create_pc_book_npc(PcBookNpcProfile.GOBLIN_WARRIOR_SPEAR,'minion2')
        primary=make_pc_melee_scenario().enemies[0]
        helpless=FaithAilment('gm:helpless','gm:helpless-cause',FaithAilmentKind.POISON,
            frozenset((Condition.DEFENCELESS,)))
        context=source.battlefield.faith_context
        context=replace(context,ailments=(*context.ailments,FaithAilmentState('minion1',(helpless,))))
        source=replace(source,enemies=(primary,goblin,source.enemies[2]),
            battlefield=replace(source.battlefield,faith_context=context))
        before=prepare_pc_melee_state(source)
        paid=PcMeleeStep(before,build_pc_miracle(before,'pc','gm:reinforcements')).state
        rows=[]
        class Reached(Exception):pass
        def consume(state,proof):
            step=complete_pc_melee_step(state,proof);rows.append(step)
            actual=pc_melee_proof_event(step.proof)
            if type(actual) is PcCleavingMinionDefeatProof:raise Reached
            return step.state
        def terminal(state,stop):raise AssertionError(('actual Dirty Coward ACK was not reached',stop))
        try:_run_pc_melee_loop(paid,PrefixDice((1,10,10)),consume,terminal)
        except Reached:pass
        final=rows[-1]
        injury=final.state.enemy('minion2').state.injury
        self.assertTrue(injury.defeated)
        self.assertEqual(injury.wounds,0)
        self.assertTrue(injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(final.state.pending,())
        self.assert_cold_receipt(final)

    def test_wave_ack_keeps_ongoing_stagger_without_forcing_a_retreat(self):
        source = wave_source()
        before = prepare_pc_melee_state(source)
        paid = PcMeleeStep(before, build_pc_miracle(before, 'pc', 'gm:reinforcements')).state
        rows = []
        class Reached(Exception): pass
        def consume(state, proof):
            step = complete_pc_melee_step(state, proof); rows.append(step)
            actual = pc_melee_proof_event(step.proof)
            if type(actual) is PcCleavingTargetProof and actual.request.target_id == 'minion3': raise Reached
            return step.state
        def terminal(state, stop): raise AssertionError(('actual area continuation was not reached', stop))
        try: _run_pc_melee_loop(paid, PrefixDice((1, 10, 10)), consume, terminal)
        except Reached: pass
        events = tuple(pc_melee_proof_event(step.proof) for step in rows)
        wave_first = next(i for i, p in enumerate(events) if type(p) is PcCleavingTargetProof)
        self.assertEqual(events[wave_first].request.target_id, 'minion2')
        self.assertFalse(any(type(p) is PcInterceptorDecisionProof for p in events))
        self.assertTrue(rows[-1].state.enemy('minion2').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(rows[-1].state.enemy('minion2').state.injury.wounds,1)
        self.assertEqual(rows[-1].state.interceptions, ())

    def test_actual_hazard_give_ground_suspends_and_restores_its_remaining_condition(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.iron_gut_models import IngestionKind
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        source=reinforcement_source()
        context=source.battlefield.faith_context;offer=context.miracle_offers[0]
        interceptor=replace(npc(),agility=5,talents=(paid_talent(TalentId.INTERCEPTOR),))
        offer=replace(offer,reinforcements=(replace(offer.reinforcements[1],npc=interceptor),))
        facts=(exposure('first-stagger',target='minion1',anchor_actor_id='pc',kind=IngestionKind.OTHER_POISON,
            failure_conditions=(Condition.STAGGERED,)),
            exposure('actual-tail',target='minion1',anchor_actor_id='pc',kind=IngestionKind.OTHER_POISON,
                failure_conditions=(Condition.STAGGERED,Condition.DRAINED),
                profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT))
        enemies=tuple(replace(row.definition.generated_components,endurance=4).participant(row.state.actor_id)
            for row in source.enemies)
        source=replace(source,enemies=enemies,battlefield=replace(source.battlefield,
            toxin_exposures=facts,faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        paid=PcMeleeStep(before,build_pc_miracle(before,'pc','gm:reinforcements')).state
        interceptor_id=paid.reinforcements[0].source.actor_id
        self.assert_actual_hazard_tail(paid,interceptor_id)

    def test_initial_short_hazard_tail_uses_same_actual_interceptor_protocol(self):
        from tests.integration.test_interceptor_native import scene
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.iron_gut_models import IngestionKind
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        source=scene()
        enemy=replace(npc(),endurance=4).participant('minion1')
        facts=(exposure('first-stagger',target='minion1',anchor_actor_id='pc1',kind=IngestionKind.OTHER_POISON,
            failure_conditions=(Condition.STAGGERED,)),
            exposure('actual-tail',target='minion1',anchor_actor_id='pc1',kind=IngestionKind.OTHER_POISON,
                failure_conditions=(Condition.STAGGERED,Condition.DRAINED),
                profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT))
        source=replace(source,enemies=(enemy,),battlefield=replace(source.battlefield,toxin_exposures=facts))
        self.assert_actual_hazard_tail(prepare_pc_melee_state(source),'pc2')

    def assert_actual_hazard_tail(self,paid,interceptor_id):
        from towr.domain.pc_hazard_stagger_models import PcHazardConditionsProof
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        rows=[]
        class Reached(Exception):pass
        def consume(state,proof):
            step=complete_pc_melee_step(state,proof);rows.append(step)
            actual=pc_melee_proof_event(step.proof)
            if (type(actual) is PcHazardConditionsProof
                    and any(type(pc_melee_proof_event(row.proof)) is PcInterceptorEndProof for row in rows)):
                raise Reached
            return step.state
        def terminal(state,stop):raise AssertionError(('actual parent condition not resumed',stop))
        try:_run_pc_melee_loop(paid,PrefixDice(()),consume,terminal)
        except Reached:pass
        events=tuple(pc_melee_proof_event(step.proof) for step in rows)
        ground=next(i for i,p in enumerate(events) if type(p) is PcPortalGiveGroundProof and p.give_ground_result is not None)
        strike=next(i for i,p in enumerate(events) if type(p) is PcImmediateStrikeProof)
        ended=next(i for i,p in enumerate(events) if type(p) is PcInterceptorEndProof)
        self.assertLess(ground,strike);self.assertLess(strike,ended);self.assertLess(ended,len(events)-1)
        self.assertEqual(events[strike].request.actor_id,interceptor_id)
        self.assertFalse(rows[strike].source.enemy('minion1').state.injury.conditions.has(Condition.DRAINED))
        self.assertTrue(rows[-1].state.enemy('minion1').state.injury.conditions.has(Condition.DRAINED))
        self.assertEqual(rows[strike].source.round_state,rows[strike].state.round_state)
        self.assertIsNone(events[strike].request.slot_index)
        self.assertEqual(rows[-1].state.interceptions,())
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(rows[strike].source,
                PcHazardConditionsProof(rows[strike].source,events[-1].stagger_id))
        # Re-admit a fresh receipt against its actual immutable cold prefix.
        # The independent Interceptor tests already deepcopy the full source;
        # duplicating this deeply shared C55 DAG makes equality exponential.
        self.assert_cold_receipt(rows[-1])

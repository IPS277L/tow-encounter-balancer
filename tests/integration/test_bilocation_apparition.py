"""Morr's Apparition recognizes each physical recipient independently."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_initial_apparition import source_for
from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_initial_bilocation import declaration, seed
from tests.integration.test_pc_bilocation_combat import steps
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_voice_and_apparition_spells import APPARITION_FACT
from tests.integration.test_casting_window_native import PrefixDice
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_apparition_models import (
    APPARITION, PcApparitionDiscovery, PcInitialApparitionAppearance, PcApparitionReassurance,
    active_apparitions,
)
from towr.domain.pc_bilocation_combat import (
    PcBilocationChannelStart, PcBilocationChannelEnd, bilocation_body_targets, bilocation_body_view,
)
from towr.domain.pc_bilocation_models import InitialSpellBody
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def initial_vision(body, *, reaction='fall', potency=2, allies=0):
    fact = dict(APPARITION_FACT, target_id='pc', imagined_wound_dice=[10, 10, 10], body='first' if body == 'both' else body,
        reaction=reaction)
    source = source_for(fact, allies=allies, bilocations=[declaration()])
    # Both the prior Bilocation and prior Apparition have a genuine source.
    source = with_spells(source, seed('pc'), prior_spell(APPARITION,('pc',),potency=potency))
    if body == 'both':
        source = replace(source,battlefield=replace(source.battlefield,apparitions=(
            replace(source.battlefield.apparitions[0],body=InitialSpellBody.BOTH),)))
    return source


class BilocationApparitionTests(PcPreparedAssertions, TestCase):
    def test_inherited_vision_has_two_distinct_recognition_checks(self):
        source = initial_vision('both',reaction='continue',potency=1)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        result = run_pc_melee_scenario(restored,Constant(1))
        first, second = steps(result,PcApparitionDiscovery)
        self.assertNotEqual(first.proof.body,second.proof.body)
        self.assertTrue(first.proof.ended)
        self.assertTrue(second.proof.ended)
        targets = bilocation_body_targets(first.state,'pc')
        self.assertEqual(sum(bool(active_apparitions(bilocation_body_view(first.state,body),'pc'))
            for body in targets.values()),1)
        self.assertFalse(active_apparitions(second.state))
        self.assertLess(result.steps.index(first),result.steps.index(steps(result,PcBilocationChannelEnd)[0]))
        self.assert_same(restored,factory=lambda _:Constant(1))

    def test_initial_fall_only_affects_named_second_body(self):
        source = initial_vision('second',potency=10)
        result = run_pc_melee_scenario(source,Constant(10))
        appearance, = steps(result,PcInitialApparitionAppearance)
        first, = (body for placement,body in bilocation_body_targets(appearance.state,'pc').items() if placement == 'pc')
        parked, = (body for placement,body in bilocation_body_targets(appearance.state,'pc').items() if placement != 'pc')
        self.assertFalse(appearance.state.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertTrue(bilocation_body_view(appearance.state,parked).participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertNotEqual(first,parked)
        check, = steps(result,PcApparitionDiscovery)
        self.assertEqual(check.proof.body,parked)
        self.assertFalse(check.proof.ended)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_paid_reassurance_releases_only_the_named_body(self):
        from towr.domain.pc_apparition_models import PcApparitionHelp
        from towr.domain.pc_bilocation_models import BilocationBody

        source = initial_vision('both',reaction='continue',potency=3,allies=1)
        caster,helper = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),talent_facts=None)
        helper = replace(helper,pc=replace(helper.pc,fellowship=4,leadership=5),talent_facts=None)
        source = replace(source,party=(caster,helper),battlefield=replace(source.battlefield,apparition_help=(
            PcApparitionHelp('ally:1','pc',1,'gm:help',BilocationBody.FIRST),)))
        result = run_pc_melee_scenario(source,Constant(1))
        reassurance, = steps(result,PcApparitionReassurance)
        self.assertTrue(reassurance.proof.ended)
        self.assertEqual(reassurance.proof.body.body_id,'pc')
        self.assertFalse(active_apparitions(reassurance.state,'pc'))
        parked, = (placement for placement in bilocation_body_targets(reassurance.state,'pc') if placement != 'pc')
        self.assertTrue(active_apparitions(reassurance.state,parked))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(reassurance.source,replace(reassurance.proof,body=None))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_cast_after_split_affects_only_named_second_body(self):
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.turn_models import CombatSide

        source = scenario_for(command_for(APPARITION,count=1,initial_range='close',
            bilocations=[declaration()],apparitions=[dict(APPARITION_FACT,caster_id='generated-npc:1',
                target_id='pc',body='second',reaction='fall')]))
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=()))
        npc = mage(champion=True)
        npc = replace(npc,reason=3,willpower=10,
            wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=(APPARITION,)))
        source = with_spells(replace(source,party=(caster,),enemies=(npc.participant('generated-npc:1'),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION)),seed('pc'))
        dice = (1,1,1,10,10,10)
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        vision, = (step for step in steps(result,PcMagicEffectProof) if step.proof.task.kind is PcMagicTaskKind.APPARITION)
        fall, = (step for step in steps(result,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.SPELL_CONDITION and step.proof.task.spell_condition is Condition.PRONE)
        self.assertEqual(vision.proof.task.bilocation_target,fall.proof.task.bilocation_target)
        self.assertNotEqual(vision.proof.task.bilocation_target.body_id,'pc')
        self.assertTrue(fall.state.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertFalse(active_apparitions(bilocation_body_view(fall.state,
            next(body for body in bilocation_body_targets(fall.state,'pc').values() if body.body_id=='pc')),'pc'))
        from towr.domain.pc_magic_source_models import pc_spell_definition
        from towr.domain.pc_countercasting_models import PcCastingCommitProof
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_spell_recast_models import _declared_spell_plan, PcMiscastRecastTarget, PcRecastRecipientBody
        repeat = PcMiscastRecastTarget('generated-npc:1',APPARITION.value,'gm:repeat',('pc',),
            recipient_bodies=(PcRecastRecipientBody('pc',BilocationBody.SECOND),))
        planned = _declared_spell_plan(vision.source,repeat,APPARITION,pc_spell_definition(APPARITION))
        # The release is already active. A second ongoing illusion on that
        # physical recipient must not silently target its unaffected copy.
        self.assertIsNone(planned.spell)
        committed, = steps(result,PcCastingCommitProof)
        planned = _declared_spell_plan(committed.source,repeat,APPARITION,pc_spell_definition(APPARITION))
        self.assertEqual(planned.targets,tuple(placement for placement,body in
            bilocation_body_targets(committed.source,'pc').items() if body == vision.proof.task.bilocation_target))
        self.assert_same(source,factory=lambda _:PrefixDice(dice))

    def test_revelation_preserves_only_surviving_delusion(self):
        from tests.integration.test_bilocation_pit import initial_pit
        from towr.domain.pc_apparition_models import ApparitionReaction, PcApparition
        from towr.domain.pc_bilocation_combat import PcBilocationRevealProof
        from towr.domain.pc_bilocation_models import BilocationBody

        for buried in BilocationBody:
            with self.subTest(buried=buried):
                source = initial_pit((buried,1))
                declaration = PcApparition('pc1','pc1',ApparitionReaction.CONTINUE,'gm:past-vision',
                    (10,10,10),InitialSpellBody.SECOND)
                source = replace(source,battlefield=replace(source.battlefield,apparitions=(declaration,)))
                source = replace(source,ongoing_spells=(*source.ongoing_spells,
                    prior_spell(APPARITION,('pc1',),caster='pc1',potency=10).bind(source)))
                result = run_pc_melee_scenario(source,Constant(1))
                reveal, = steps(result,PcBilocationRevealProof)
                self.assertEqual(bool(active_apparitions(reveal.state,'pc1')),buried is BilocationBody.FIRST)
                self.assert_same(source,factory=lambda _:Constant(1))

    def test_existing_delusion_is_inherited_by_actual_new_copy(self):
        from tests.integration.test_pc_bilocation_combat import scenario
        from towr.domain.pc_apparition_models import ApparitionReaction, PcApparition
        from towr.domain.pc_bilocation_combat import PcBilocationAppearance
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        declaration = PcApparition('pc1','pc1',ApparitionReaction.CONTINUE,'gm:past-vision',(10,10,10))
        source = replace(source,battlefield=replace(source.battlefield,apparitions=(declaration,)))
        source = with_spells(source,prior_spell(APPARITION,('pc1',),caster='pc1',potency=10))
        result = run_pc_melee_scenario(source,Constant(1))
        appearance, = steps(result,PcBilocationAppearance)
        self.assertTrue(active_apparitions(appearance.source,'pc1'))
        placements = bilocation_body_targets(appearance.state,'pc1')
        self.assertTrue(all(active_apparitions(appearance.state,placement) for placement in placements))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_channel_fleeing_consumes_its_own_movement_and_recover(self):
        from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof
        from towr.domain.pc_melee_result_models import PcRecoverProof

        source = initial_vision('second',reaction='flee',potency=10)
        result = run_pc_melee_scenario(source,Constant(10))
        start, = steps(result,PcBilocationChannelStart)
        end, = steps(result,PcBilocationChannelEnd)
        movement, = steps(result,PcBrokenMoveProof)
        recover, = steps(result,PcRecoverProof)
        check, = steps(result,PcApparitionDiscovery)
        self.assertEqual(check.proof.body.body_id,start.proof.cast_id+':bilocation-body')
        self.assertEqual(list(map(result.steps.index,(start,movement,recover,check,end))),
            sorted(map(result.steps.index,(start,movement,recover,check,end))))
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_dispelling_inherited_delusion_retains_both_physical_falls(self):
        from tests.integration.test_initial_apparition import source_for
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
        from towr.domain.turn_models import CombatSide

        victim = 'generated-npc:2'
        observer = 'generated-npc:1'
        source = source_for(dict(APPARITION_FACT,target_id=victim,body='first',reaction='fall'),count=2,
            bilocations=[declaration(victim)])
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),talent_facts=None)
        dispeller = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        copyist = mage(champion=True)
        copyist = replace(copyist,wizard=replace(copyist.wizard,lores=('illusion',),memorised_spells=()))
        source = replace(source,party=(caster,),enemies=(dispeller.participant(observer),copyist.participant(victim)),
            npc_ranged_policies=(),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        source = with_spells(source,seed(victim),prior_spell(APPARITION,(victim,),potency=3,access=(observer,)))
        source = replace(source,battlefield=replace(source.battlefield,apparitions=(
            replace(source.battlefield.apparitions[0],body=InitialSpellBody.BOTH),)))
        result = run_pc_melee_scenario(source,Constant(1))
        dispel, = steps(result,PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        self.assertEqual(dispel.proof.live_effect_target_ids,(victim,))
        for body in bilocation_body_targets(dispel.state,victim).values():
            view = bilocation_body_view(dispel.state,body)
            self.assertFalse(active_apparitions(view,victim))
            self.assertTrue(view.enemy(victim).state.injury.conditions.has(Condition.PRONE))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_dynamic_source_requires_actual_body_and_inherited_origin(self):
        from tests.integration.test_initial_bilocation_buffs import generated_document
        from towr.adapters.dynamic_encounter_json import (DynamicEncounterInputError, parse_dynamic_encounter_request,
            execute_dynamic_encounter, encode_dynamic_encounter_result)
        from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError
        from copy import deepcopy
        from random import Random

        raw = generated_document()
        actor = 'generated-npc:2'
        raw['party'][0]['magic']['lores'].append('illusion')
        raw['scene']['apparitions'] = [dict(APPARITION_FACT,target_id=actor,body='both')]
        raw['ongoing_spells'][0] = dict(instance_id='start:vision',spell=APPARITION.value,caster_id='pc',
            potency=3,recipient_ids=[actor],gm_confirmation_id='gm:past',accessible_actor_ids=[])
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        request = command.request
        rng = Random(23)
        roster = tuple(request.sample_npc(rng,index=index) for index in range(request.minimum_npcs))
        source = request.scenario(roster,'apparition:generated')
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        result = run_pc_melee_scenario(restored,Constant(10))
        self.assertEqual(len([step for step in steps(result,PcApparitionDiscovery) if step.proof.actor_id == actor]),2)
        for edit in ('missing','unbound','wrong'):
            with self.subTest(edit=edit):
                bad = deepcopy(raw)
                if edit == 'missing':
                    del bad['scene']['apparitions'][0]['body']
                elif edit == 'unbound':
                    bad['ongoing_spells'].pop(0)
                else:
                    bad['scene']['apparitions'][0]['body'] = 'third'
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(bad))
        bad = native_document(source)
        bad['scenario'].pop('ongoing_spells')
        with self.assertRaises(PcMeleeSimulationInputError):
            parse_pc_melee_simulation_request(json.dumps(bad))
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.battlefield.apparitions,source.battlefield.apparitions)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

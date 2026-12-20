"""Declared Mixing and abandonment use the real common Casting owner."""
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_tactics_fixtures import tactical_snapshot
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.magic_models import CastingAbandonmentOutcome, WizardMagicState
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_casting_choice_models import PcCastingAbandonment, PcMixingWinds, apply_mixing_winds
from towr.domain.pc_countercasting_models import PcCastingTestProof, completed_casting_proofs
from towr.domain.pc_magic_models import PcMagicInterruptionProof, PcMiscastRollProof, expected_magic_interruption
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event, pc_proof_executes_action
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import DiceModifier, TestProfile, TestRequest
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def source(*, mixing=(), abandonments=(), spells=(PcSpellId.LIGHTNING_BLAST,), lores=('elementalism',)):
    scenario = magic_scenario(reason=3,willpower=5,level=4,enemies=1,rounds=2,spells=spells,lores=lores)
    return replace(scenario, facts=replace(scenario.facts,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            mixing_winds=mixing,casting_abandonments=abandonments))


class CastingChoicesNativeTests(TestCase):
    def test_mixing_and_abandonment_execute_actual_declared_turns(self):
        scenario = source(mixing=(PcMixingWinds('pc1',1,1),),
            abandonments=(PcCastingAbandonment('pc1',2),))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(scenario))).request.scenario
        self.assertEqual(restored, scenario)
        battle = run_pc_melee_scenario(restored,PrefixDice((1,10,10,10)))
        self.assertIsNone(battle.unsupported)
        events = tuple(pc_melee_proof_event(step.proof) for step in battle.steps)
        first, second = (row for row in events if type(row) is PcCastingTestProof)
        self.assertEqual(first.execution.casting.mixing_winds_dice,1)
        self.assertEqual(first.execution.casting.miscast_dice_added,1)
        self.assertEqual(first.execution.casting.test.trace.rolled_dice,4)
        self.assertEqual(second.execution.casting.mixing_winds_dice,0)
        abandoned, = (step for step in battle.steps if type(step.proof) is PcMagicInterruptionProof)
        self.assertEqual(abandoned.proof.result.previous_state.casting_successes,1)
        self.assertIs(abandoned.proof.result.outcome,CastingAbandonmentOutcome.MISCAST_PREPARED)
        self.assertFalse(pc_proof_executes_action(abandoned.proof))
        self.assertEqual(abandoned.source.round_state,abandoned.state.round_state)
        roll, = (row for row in events if type(row) is PcMiscastRollProof)
        self.assertEqual(roll.request.pool_dice_count,1)
        self.assertEqual(roll.request.bonus_dice,0)
        with self.assertRaises(ValueError):
            PcMeleeStep(abandoned.state,abandoned.proof)

    def test_cap_allows_only_remaining_ordinary_dice(self):
        state = tactical_snapshot(source(mixing=(PcMixingWinds('pc1',1,10),)))
        test = TestRequest('test',TestProfile(3,5),(DiceModifier('other-help',2),))
        prepared = apply_mixing_winds(state,'pc1',test)
        self.assertEqual(prepared.dice_modifiers[-1].amount,1)
        from towr.domain.condition_models import Condition, ConditionState
        member = state.party[0]
        drained = replace(state,party=(replace(member,injury=replace(member.injury,
            conditions=ConditionState((Condition.DRAINED,)))),))
        self.assertEqual(apply_mixing_winds(drained,'pc1',test),test)

    def test_abandonment_with_zero_pool_clears_exact_active_casting(self):
        state = tactical_snapshot(source(abandonments=(PcCastingAbandonment('pc1',1),)))
        member = state.party[0]
        magic = WizardMagicState(0,1,'elementalism',1)
        state = replace(state,party=(replace(member,magic=magic),))
        proof = expected_magic_interruption(state)
        self.assertEqual(proof.result.state,WizardMagicState())
        self.assertIsNone(proof.preparation)

    def test_funded_optional_release_has_real_lifetime_and_bonus_die(self):
        state = tactical_snapshot(source(abandonments=(PcCastingAbandonment('pc1',1,cast_before_miscast=True),),
            spells=(PcSpellId.OAKEN_SHIELD,),lores=('battle_magic',)))
        member = state.party[0]
        magic = WizardMagicState(1,5,'battle_magic',3)
        state = replace(state,party=(replace(member,magic=magic),))
        proof = expected_magic_interruption(state)
        self.assertIs(proof.spell_id,PcSpellId.OAKEN_SHIELD)
        self.assertEqual(proof.preparation.follow_ups[-1].bonus_dice,1)
        self.assertEqual(proof.ongoing_origin.instance.execution,proof.targets)
        self.assertEqual(completed_casting_proofs((proof,)),(proof,))
        self.assertFalse(pc_proof_executes_action(proof))

    def test_dynamic_choices_force_wizard_on_guaranteed_generated_position(self):
        raw = json.loads(Path('docs/examples/dynamic/npc-magic.request.json').read_text(encoding='utf-8'))
        raw['scene']['mixing_winds'] = [{'actor_id':'generated-npc:1','round_number':1,'dice':1}]
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        generated = request.sample_npc(Random(0),index=0)
        self.assertEqual(generated.wizard.origin,'human')
        mutated = request.space.mutate(generated,Random(1),required_casting_choice=True,human_wizard_required=True)
        self.assertEqual(mutated.wizard.origin,'human')
        raw['search_space']['allowed_magic_sources'] = []
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_dynamic_abandonment_accepts_level_zero_touched_source_and_retains_it(self):
        from towr.domain.touched_by_winds_models import touched_magic_lore
        raw = json.loads(Path('docs/examples/dynamic/npc-magic.request.json').read_text(encoding='utf-8'))
        raw['search_space'].update(allowed_magic_sources=[],allowed_touched_lore_ids=['battle_magic'],
            allowed_origins=['human'])
        raw['scene']['casting_abandonments'] = [{'actor_id':'generated-npc:1','round_number':2}]
        raw['scene']['improvised_spells'] = [dict(id='dust',actor_id='generated-npc:1',
            gm_confirmation_id='gm:dust',target_id=raw['party'][0]['actor_id'],tier='petty',
            lore_id='battle_magic',description='Dust in the eyes',effect='condition',condition='blinded',
            range='close',arcane_paraphernalia=True)]
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        npc = request.sample_npc(Random(0),index=0)
        self.assertIsNone(npc.wizard)
        self.assertEqual(touched_magic_lore(npc.talents),'battle_magic')
        mutated = request.space.mutate(npc,Random(1),required_casting_choice=True,
            abandonment_touched_lores=frozenset(('battle_magic',)))
        self.assertEqual(touched_magic_lore(mutated.talents),'battle_magic')
        scenario = request.scenario((mutated,), 'touched-abandon')
        self.assertIsNone(scenario.enemies[0].definition.generated_components.wizard)
        raw['scene']['improvised_spells'][0]['arcane_paraphernalia'] = False
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_declared_abandonment_budget_allows_pre_action_and_paid_cast_miscast(self):
        from towr.simulation.pc_melee_models import PcMagicCount, validate_magic_counts
        scenario = source(abandonments=(PcCastingAbandonment('pc1',2),))
        counts = (PcMagicCount('pc1',2,0,3,0),)
        validate_magic_counts(counts,scenario,trials=1,actions=4,started_rounds=2,unsupported_trials=0)
        with self.assertRaises(ValueError):
            validate_magic_counts(counts,replace(scenario,battlefield=replace(scenario.battlefield,
                casting_abandonments=())),trials=1,actions=4,started_rounds=2,unsupported_trials=0)

    def test_bilocation_second_body_uses_own_declared_choices_and_shared_pool(self):
        from tests.integration.test_pc_bilocation_combat import scenario, steps
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from towr.domain.pc_bilocation_models import BilocationBody, PcBilocationTurn
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee
        from towr.simulation._pc_melee_trial_observer import PcMeleeTrialObserver
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_simulation import run_pc_melee_trial
        from unittest.mock import patch

        base = scenario(RangedWeaponRange.CLOSE,damage=1)
        member, = base.party
        member = replace(member,wizard=replace(member.wizard,
            memorised_spells=(PcSpellId.BILOCATION,PcSpellId.GLITTERING_ROBE)))
        fact, = base.battlefield.bilocations
        fact = replace(fact,turns=(PcBilocationTurn(1,BilocationBody.FIRST),PcBilocationTurn(2,BilocationBody.SECOND)))
        battle_source = with_spells(replace(base,max_rounds=2,party=(member,),
            battlefield=replace(base.battlefield,bilocations=(fact,),
                mixing_winds=(PcMixingWinds('pc1',1,1,BilocationBody.SECOND),),
                casting_abandonments=(PcCastingAbandonment('pc1',2,BilocationBody.SECOND,True),))),seed())
        values = (1,1,1,1,1,1)
        battle = run_pc_melee_scenario(battle_source,PrefixDice(values))
        self.assertIsNone(battle.unsupported)
        casts = steps(battle,PcCastingTestProof)
        self.assertIn(':bilocation:second:',casts[0].proof.request.id)
        self.assertEqual(casts[0].proof.execution.casting.mixing_winds_dice,1)
        self.assertTrue(all(cast.proof.execution.casting.mixing_winds_dice==0 for cast in casts[1:]))
        abandoned, = steps(battle,PcMagicInterruptionProof)
        self.assertTrue(abandoned.proof.source_action_id.endswith(':bilocation-body'))
        self.assertEqual(abandoned.proof.result.previous_state.casting_successes,
            casts[0].proof.execution.casting.latest_roll_successes)
        self.assertEqual(abandoned.proof.result.previous_state.miscast_dice,1)
        self.assertIs(abandoned.proof.spell_id,PcSpellId.GLITTERING_ROBE)
        self.assertEqual(abandoned.proof.preparation.follow_ups[-1].bonus_dice,1)
        self.assertEqual(len(steps(battle,PcMiscastRollProof)),1)
        observer = PcMeleeTrialObserver(battle_source)
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(battle_source),PrefixDice(values),
            on_transition=observer.observe)
        try:
            request = PcMeleeSimulationRequest(battle_source,42,1)
            with patch('towr.simulation.pc_melee_simulation.run_pc_melee_scenario',return_value=battle):
                expected = run_pc_melee_trial(request,0)
            actual = observer.record(0,request.seed_for(0),prepared)
            self.assertEqual(actual,expected)
            self.assertEqual(actual.magic_counts[0].miscasts,1)
            self.assertEqual(actual.magic_counts[0].casting_actions,len(casts))
            self.assertEqual(actual.magic_counts[0].spell_casts,
                sum(cast.spell_id is not None for cast in completed_casting_proofs(battle.state.history)))
            from towr.domain.pc_bilocation_combat import PcBilocationChannelStart
            self.assertEqual(len(steps(battle,PcBilocationChannelStart)),2)
        finally:
            prepared.close()

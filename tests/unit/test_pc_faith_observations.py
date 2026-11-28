"""Explicit GM inputs fold at a real source/history prefix, without combat admission."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import pickle
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.unit.test_pc_faith_source import source
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.faith_terminal_facts import terminal_facts
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithSceneContext
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_faith_models import initial_pc_faith,fold_pc_faith_actors,validate_native_faith
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn


def judgement(description,index,kind=FaithObservanceKind.BREACH,*,actor='pc',identifier='gm:breach'):
    return PcFaithGmJudgementProof(FaithObservanceEvent(identifier,actor,description.id,kind,
        identifier+':judgement',description.battlefield.faith_context.gm_confirmation_id),index)


def consciousness(description,index,value,*,actor='pc',identifier='gm:consciousness:update'):
    return PcFaithGmConsciousnessProof(FaithConsciousnessFact(identifier,actor,value),
        description.battlefield.faith_context.gm_confirmation_id,index)


class PcFaithObservationTests(TestCase):
    def test_actual_gm_breach_amends_and_permanent_loss_fold_without_erasing_initial_source(self):
        description=source();initial=initial_pc_faith(description)
        breach=judgement(description,0)
        amends=judgement(description,1,FaithObservanceKind.AMENDS,identifier='gm:amends')
        loss=judgement(description,2,FaithObservanceKind.PERMANENT_LOSS,identifier='gm:permanent')
        suspended=fold_pc_faith_actors(description,(breach,))
        restored=fold_pc_faith_actors(description,(breach,amends))
        final=fold_pc_faith_actors(description,(breach,amends,loss))
        self.assertFalse(suspended[0].observance.benefits_active)
        self.assertTrue(restored[0].observance.benefits_active)
        self.assertTrue(final[0].observance.permanently_lost)
        self.assertFalse(final[0].observance.benefits_active)
        self.assertEqual(final[0].observance.source,initial[0].observance.source)
        self.assertEqual(final[0].observance.entries,(breach.event,amends.event,loss.event))
        self.assertEqual(final[1:],initial[1:])
        with self.assertRaises(ValueError):
            fold_pc_faith_actors(description,(breach,amends,loss,
                judgement(description,3,FaithObservanceKind.AMENDS,identifier='gm:late-amends')))

    def test_consciousness_keeps_full_gm_receipts_and_explicit_false_then_true(self):
        description=source();initial=initial_pc_faith(description)[0]
        unconscious=consciousness(description,0,False)
        awake=consciousness(description,1,True,identifier='gm:awake-again')
        asleep=fold_pc_faith_actors(description,(unconscious,))[0]
        final=fold_pc_faith_actors(description,(unconscious,awake))[0]
        self.assertEqual(initial.current_consciousness,initial.initial_consciousness)
        self.assertFalse(asleep.current_consciousness.conscious)
        self.assertTrue(final.current_consciousness.conscious)
        self.assertEqual(final.current_consciousness,awake.fact)
        self.assertEqual(final.consciousness_observations,(unconscious,awake))
        self.assertEqual(final.initial_consciousness,initial.initial_consciousness)
        self.assertEqual(final.observance,initial.observance)
        self.assertEqual(pickle.loads(pickle.dumps(final)),final)
        with self.assertRaises(FrozenInstanceError):awake.after_step_count=99

    def test_prefix_counts_actual_other_receipts_and_release_does_not_change_actor_bank(self):
        description=source();prepared=prepare_pc_melee_state(description)
        turn=start_combat_turn(CombatTurnStartRequest('actual:turn',prepared.round_state,'pc'))
        release=PcMorrReleaseProof('release:morr','pc','actual:instance',1)
        update=consciousness(description,2,False)
        rows=fold_pc_faith_actors(description,(turn,release,update))
        self.assertFalse(rows[0].current_consciousness.conscious)
        self.assertEqual(rows,fold_pc_faith_actors(description,(turn,release,update)))
        self.assertEqual(fold_pc_faith_actors(description,(turn,release)),initial_pc_faith(description))
        with self.assertRaises(ValueError):fold_pc_faith_actors(description,(turn,release,replace(update,after_step_count=1)))

    def test_gm_confirmation_actual_battle_and_owned_actor_are_bound(self):
        description=source();proof=judgement(description,0)
        for event in (replace(proof.event,gm_confirmation_id='another:gm'),
                replace(proof.event,battle_id='another:battle'),replace(proof.event,actor_id='foreign')):
            with self.subTest(event=event),self.assertRaises(ValueError):
                fold_pc_faith_actors(description,(replace(proof,event=event),))
        update=consciousness(description,0,False)
        for proof in (replace(update,gm_confirmation_id='another:gm'),
                replace(update,fact=replace(update.fact,actor_id='foreign'))):
            with self.subTest(proof=proof),self.assertRaises(ValueError):fold_pc_faith_actors(description,(proof,))
        absent=source(scene=False)
        with self.assertRaises(ValueError):fold_pc_faith_actors(absent,(update,))

    def test_observations_do_not_grant_faith_to_a_non_owner(self):
        description=source()
        empty=make_pc_melee_scenario()
        plain=replace(empty,battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            faith_context=description.battlefield.faith_context),party=(replace(empty.party[0],
                policy=description.party[0].policy),),facts=replace(empty.facts,can_leave_zone=True))
        for proof in (judgement(plain,0),consciousness(plain,0,True)):
            with self.subTest(proof=proof),self.assertRaises(ValueError):fold_pc_faith_actors(plain,(proof,))

    def test_observation_ids_cannot_alias_initial_consciousness_terminal_or_each_other(self):
        description=source()
        context=replace(description.battlefield.faith_context,terminal_wounds=terminal_facts('pc'))
        description=replace(description,battlefield=replace(description.battlefield,faith_context=context))
        for identifier in (context.consciousness[0].id,context.terminal_wounds[0].id):
            for proof in (judgement(description,0,identifier=identifier),
                    consciousness(description,0,False,identifier=identifier)):
                with self.subTest(identifier=identifier),self.assertRaises(ValueError):
                    fold_pc_faith_actors(description,(proof,))
        first=judgement(description,0)
        repeated=consciousness(description,1,False,identifier=first.id)
        with self.assertRaises(ValueError):fold_pc_faith_actors(description,(first,repeated))
        other_actor=consciousness(description,1,False,actor='ally',identifier=first.id)
        with self.assertRaises(ValueError):fold_pc_faith_actors(description,(first,other_actor))

    def test_bank_validator_requires_exact_folded_receipts_and_rejects_rewind(self):
        description=source();history=(judgement(description,0),consciousness(description,1,False))
        bank=fold_pc_faith_actors(description,history)
        # This is a validation view of a prefix, not a completed native battle.
        view=SimpleNamespace(source=description,history=history,faith_actors=bank)
        validate_native_faith(view)
        for rows in (initial_pc_faith(description),bank[:1],tuple(reversed(bank))):
            with self.subTest(rows=rows),self.assertRaises(ValueError):
                validate_native_faith(SimpleNamespace(source=description,history=history,faith_actors=rows))
        with self.assertRaises(ValueError):
            validate_native_faith(SimpleNamespace(source=description,history=(),faith_actors=bank))

    def test_rows_require_actor_matched_distinct_source_ordered_observations(self):
        description=source();row=initial_pc_faith(description)[0]
        first=consciousness(description,0,False)
        for observations in ([first],(replace(first,fact=replace(first.fact,actor_id='ally')),),
                (first,first),(first,consciousness(description,0,True,identifier='another'))):
            with self.subTest(observations=observations),self.assertRaises((TypeError,ValueError)):
                replace(row,consciousness_observations=observations)
        with self.assertRaises(ValueError):
            replace(row,consciousness_observations=(replace(first,
                fact=replace(first.fact,id=row.initial_consciousness.id)),))

    def test_exact_child_types_boolean_and_nonnegative_integer_prefixes_are_required(self):
        description=source();event=judgement(description,0).event;fact=consciousness(description,0,True).fact
        for prefix in (-1,True,1.0,'0',None):
            for constructor,args in ((PcFaithGmJudgementProof,(event,prefix)),
                    (PcFaithGmConsciousnessProof,(fact,'gm:scene',prefix)),
                    (PcMorrReleaseProof,('release','pc','instance',prefix))):
                with self.subTest(constructor=constructor,prefix=prefix),self.assertRaises(TypeError):constructor(*args)
        with self.assertRaises(TypeError):PcFaithGmJudgementProof(replace(event,gm_confirmation_id=None),0)
        for factory in (lambda:PcFaithGmJudgementProof({},0),
                lambda:PcFaithGmConsciousnessProof({},'gm',0),
                lambda:PcFaithGmConsciousnessProof(fact,'',0),
                lambda:PcMorrReleaseProof('','pc','instance',0)):
            with self.assertRaises(TypeError):factory()
        with self.assertRaises(TypeError):fold_pc_faith_actors(description,[])

    def test_forged_nested_fact_or_event_cannot_enter_a_fold(self):
        description=source()
        for proof,field,value in ((consciousness(description,0,True),'conscious',1),
                (judgement(description,0),'actor_id',''),
                (judgement(description,0),'gm_confirmation_id',None)):
            forged=deepcopy(proof)
            child=forged.event if type(forged) is PcFaithGmJudgementProof else forged.fact
            object.__setattr__(child,field,value)
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):
                fold_pc_faith_actors(description,(forged,))

    def test_empty_no_faith_prefix_keeps_fast_path_without_rebuilding_prerequisites(self):
        description=make_pc_melee_scenario();prepared=prepare_pc_melee_state(description)
        with patch('towr.domain.pc_faith_models.pc_talent_owner_facts',side_effect=AssertionError('no rebuild')):
            self.assertEqual(fold_pc_faith_actors(description,()),())
            validate_native_faith(prepared)

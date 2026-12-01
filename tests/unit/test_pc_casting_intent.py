"""Deterministic C43 intent/forecast boundaries; native ward has integration tests."""
from dataclasses import dataclass,replace
from unittest import TestCase

from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_melee_scripted import ScriptedD10
from tests.unit.test_c26_magic_effects import Boundary,start
from towr.domain.pc_casting_intent_models import (
    PcCastingIntent,prepare_casting_intent,committed_spell_choice,casting_choice_value,
)
from towr.domain.pc_magic_actor_models import actor_willpower_test
from towr.domain.pc_magic_models import (
    spell_choice,build_pc_casting_request,guarded_casting_test,complete_pc_casting,
    project_pc_magic_step,project_pc_magic_step_updates,
)
from towr.domain.pc_magic_source_models import PcSpellId as S
from towr.domain.pc_melee_result_models import initial_pc_melee_state,PcFateDecline
from towr.domain.pc_tactical_models import _distribution
from towr.domain.turn_models import CombatActionKind
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection
from towr.rules.test_resolution import resolve_test,RerollAllFailures


def prepared():
    base=initial_pc_melee_state(magic_scenario(reason=2,willpower=5,rounds=2))
    state=Boundary(base,base.party,base.enemies,base.round_state,base.npc_magic,base.npc_champions)
    return start(state,'pc1',CombatActionKind.IMPROVISE)


@dataclass(frozen=True)
class SpatialBoundary:
    before:object
    battlefield:object

    def __getattr__(self,name):return getattr(self.before,name)


class PcCastingIntentTests(TestCase):
    def test_intent_retains_exact_spell_unique_nonempty_immutable_priority(self):
        for spell,targets,error in ((S.FIRE_BREATH,[],ValueError),
                (S.FIRE_BREATH,('a','a'),ValueError),(S.FIRE_BREATH,('',),ValueError),
                ('fire_breath',('a',),TypeError)):
            with self.subTest(spell=spell,targets=targets):
                with self.assertRaises(error):PcCastingIntent(spell,targets)

    def test_failed_funding_waits_and_does_not_change_spell_or_targets(self):
        state=prepared();intent=PcCastingIntent(S.LIGHTNING_BLAST,('minion2',))
        self.assertEqual(committed_spell_choice(state,'pc1',1,intent,available_successes=1),(None,(),0.))
        self.assertEqual(committed_spell_choice(state,'pc1',1,intent,available_successes=2)[:2],
            (S.LIGHTNING_BLAST,('minion2',)))

    def test_potency_limits_a_fixed_priority_without_damage_reranking(self):
        state=prepared();intent=PcCastingIntent(S.FIRE_BREATH,('minion2','minion1'))
        self.assertEqual(committed_spell_choice(state,'pc1',1,intent,available_successes=2)[1],('minion2',))
        self.assertEqual(committed_spell_choice(state,'pc1',2,intent,available_successes=2)[1],('minion2','minion1'))
        self.assertEqual(committed_spell_choice(state,'pc1',2,intent,available_successes=2,
            maximum_targets=1)[1],('minion2',))

    def test_lost_committed_target_is_not_replaced_by_another_opponent(self):
        state=prepared();intent=PcCastingIntent(S.LIGHTNING_BLAST,('minion1',))
        enemy=state.enemy('minion1')
        defeated=replace(enemy,state=replace(enemy.state,injury=replace(enemy.state.injury,
            wounds=enemy.state.injury.wound_limit,defeated=True)))
        state=replace(state,enemies=tuple(defeated if row.state.actor_id=='minion1' else row for row in state.enemies))
        self.assertEqual(committed_spell_choice(state,'pc1',2,intent,available_successes=2),(None,(),0.))

    def test_area_intent_does_not_follow_a_target_into_another_zone(self):
        state=prepared()
        graph=ZoneGraph(('here','there'),(ZoneConnection('here','there'),))
        field=PcBattlefieldState(SpatialBattleState(graph,(
            SpatialEntityPlacement('pc1','players','here'),
            SpatialEntityPlacement('minion1','enemies','here'),
            SpatialEntityPlacement('minion2','enemies','there'))),())
        observed=SpatialBoundary(state,field)
        intent=PcCastingIntent(S.FIRE_BREATH,('minion2','minion1'),zone_id='here')
        self.assertEqual(committed_spell_choice(observed,'pc1',2,intent,available_successes=2)[1],('minion1',))

    def test_resistance_cannot_cancel_the_committed_cast_decision_by_hindsight(self):
        from tests.unit.test_generated_npc_magic_resistance import scenario,npc
        state=initial_pc_melee_state(scenario((npc(),)))
        intent=PcCastingIntent(S.LIGHTNING_BLAST,('minion1',))
        # The actual Potency1 will be suppressed. The legal committed spell
        # still casts; a utility score of zero cannot silently change it to WAIT.
        self.assertEqual(committed_spell_choice(state,'pc1',1,intent,available_successes=2),
            (S.LIGHTNING_BLAST,('minion1',),0.))
        self.assertEqual(spell_choice(state,'pc1',1),(None,(),0.))

    def test_absent_ward_preserves_original_quality_and_post_test_choice(self):
        state=prepared();test=actor_willpower_test(state,'pc1','actual',casting=True)
        intent,actual=prepare_casting_intent(state,'pc1','elementalism',test)
        self.assertIsNone(intent);self.assertIs(actual,test)
        distribution=_distribution(test)
        # Two ordinary dice, each with p=1/2. A cast now contributes1/4;
        # the discounted next-Test branches contribute3/80 and3/20.
        # Post-Test selection remains available, with no unconditional Grim.
        self.assertAlmostEqual(casting_choice_value(state,'pc1',distribution,'elementalism'),.4375)

    def test_updates_api_has_same_canonical_result_and_rejects_forged_intent(self):
        state=prepared();request=build_pc_casting_request(state)
        rng=ScriptedD10((1,1))
        test=resolve_test(guarded_casting_test(request.casting_request),rng,decisions=RerollAllFailures())
        rng.assert_exhausted()
        decline=PcFateDecline('pc1',request.casting_request.test.id,'test',state.source.participant('pc1').fate_policy)
        proof=complete_pc_casting(state,test,decline,None)
        self.assertEqual(project_pc_magic_step(state,proof),replace(state,**project_pc_magic_step_updates(state,proof)))
        with self.assertRaises(ValueError):
            project_pc_magic_step_updates(state,replace(proof,intent=PcCastingIntent(S.FIRE_BREATH,('minion2',))))

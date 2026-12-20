"""PC Test/Fate execution shared by combat phases; RNG remains explicit."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.test_models import TestRequest, TestResult
    from towr.rules.dice import RandomSource
    from towr.rules.test_resolution import TestDecisionProvider

from towr.domain.condition_models import StaggerChoice
from towr.domain.pc_fate_test_models import build_pc_glorious_spend
from towr.domain.pc_generated_talents import pending_wild_glorious
from towr.domain.pc_melee_result_models import PcFateDecline
from towr.domain.test_models import Skill
from towr.rules.fate_resolution import spend_fate_for_glorious
from towr.rules.test_resolution import RerollAllFailures, complete_test, roll_test_initial


class PcCombatDecisions(RerollAllFailures):

    def choose_repeated_stagger(self, *, request, allowed_choices):
        if StaggerChoice.SUFFER_WOUND not in allowed_choices:
            raise ValueError('selected Wound strategy is unavailable')
        return StaggerChoice.SUFFER_WOUND

    def choose_wound_negation(self, *, request, table_roll, options):
        if options:
            raise ValueError('additional Wound negation is outside this PC scenario')
        return None

    def choose_monstrosity_impact(self, **kwargs):
        raise ValueError('Monstrosities are outside this PC scenario')

def decline_pc_fate(
    state: PcMeleeState, actor_id: str, source_id: str, window: str,
) -> PcFateDecline:
    return PcFateDecline(actor_id, source_id, window, state.source.participant(actor_id).fate_policy)

def resolve_pc_test(
    state: PcMeleeState, actor_id: str, skill: Skill, request: TestRequest,
    rng: RandomSource, decisions: TestDecisionProvider, *, area_attack: bool = False,
    allow_honour: bool = True,
) -> tuple[TestResult, PcFateDecline | None, FateGloriousSpendResult | None, TestRequest]:
    actual=_resolve_pc_test_result(state,actor_id,skill,request,rng,decisions,
        area_attack=area_attack,allow_honour=allow_honour)
    record=getattr(decisions,'record_oath_test_fate',None)
    if record is not None:
        result,_,glorious,_=actual
        fate=glorious.state if glorious is not None else state.participant(actor_id).fate
        if result.honour_bound is not None:fate=result.honour_bound.activation.fate_state
        record(actor_id,fate)
    return actual


def _resolve_pc_test_result(state,actor_id,skill,request,rng,decisions,*,area_attack=False,allow_honour=True):
    if request.automatic_failure_rule_id is not None:
        from towr.rules.test_resolution import automatic_test_failure
        return automatic_test_failure(request),decline_pc_fate(state,actor_id,request.id,'test'),None,request
    wild = pending_wild_glorious(state,actor_id)
    if skill is Skill.MELEE and wild is not None and wild.actor_id == actor_id:
        decisions = RerollAllFailures()
    initial = roll_test_initial(request, rng)
    from towr.domain.pc_oath_models import pc_can_honour_unmitigated, choose_pc_honour_outcome
    from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
    if (allow_honour and pc_can_honour_unmitigated(state, actor_id)
            and not any(value.rule_id == HONOUR_BOUND_GLORIOUS_RULE_ID
                for value in request.quality_modifiers)):
        raw = complete_test(initial, rng, decisions=decisions)
        return (
            choose_pc_honour_outcome(state, actor_id, request, raw, area_attack=area_attack),
            decline_pc_fate(state, actor_id, request.id, 'test'), None, request,
        )
    selected = build_pc_glorious_spend(state, actor_id, skill, initial, allow_honour=allow_honour)
    if selected is None:
        return (
            complete_test(initial, rng, decisions=decisions),
            decline_pc_fate(state, actor_id, request.id, 'test'), None, request,
        )
    spend = spend_fate_for_glorious(selected)
    return (
        complete_test(initial, rng, request=spend.test, decisions=RerollAllFailures()),
        None, spend, spend.test,
    )

"""Apply recorded action-paid dispelling; no RNG, timer or physical cleanup."""
from towr.domain.ongoing_spell_models import (OngoingDispelRequest, OngoingDispelResult,
    OngoingBoundSpellCompletionRequest, OngoingBoundSpellCompletionResult)


def resolve_ongoing_dispel(request: OngoingDispelRequest) -> OngoingDispelResult:
    return OngoingDispelResult(request)


def complete_bound_ongoing_dispel(request: OngoingBoundSpellCompletionRequest) -> OngoingBoundSpellCompletionResult:
    return OngoingBoundSpellCompletionResult(request)

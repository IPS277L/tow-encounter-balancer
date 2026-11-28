"""One real paid physical action; no spell ending or invented object HP."""
from towr.domain.bound_spell_object_models import (
    BoundSpellObjectDestructionRequest,BoundSpellObjectDestructionResult,_validate_request,
)
from towr.rules.dice import RandomSource
from towr.rules.test_resolution import TestDecisionProvider,resolve_test


def complete_bound_spell_object_destruction(request:BoundSpellObjectDestructionRequest,
        test_result=None)->BoundSpellObjectDestructionResult:
    return BoundSpellObjectDestructionResult(request,test_result)


def execute_bound_spell_object_destruction(request:BoundSpellObjectDestructionRequest,rng:RandomSource,
        *,decisions:TestDecisionProvider|None=None)->BoundSpellObjectDestructionResult:
    _validate_request(request)
    test=None if request.test is None else resolve_test(request.test,rng,decisions=decisions)
    return complete_bound_spell_object_destruction(request,test)

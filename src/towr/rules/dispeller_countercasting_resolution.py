"""Resolve recorded countercasting arithmetic without RNG or Miscast effects."""
from towr.domain.dispeller_countercasting_models import (
    DispellerCountercastingRequest, DispellerCountercastingResult,
)


def resolve_dispeller_countercasting(
    request: DispellerCountercastingRequest,
) -> DispellerCountercastingResult:
    return DispellerCountercastingResult(request)

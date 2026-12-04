"""Apply one actual final Leadership Test to Hold the Line, PG1.4 III76.

The enclosing action owner resolves this Test, including Fate/Honour, once.
This function draws no dice and leaves the completed Recover clock intact.
"""
from towr.domain.hold_the_line_models import HoldTheLineRequest, HoldTheLineResult
from towr.domain.test_models import TestResult


def resolve_hold_the_line(request: HoldTheLineRequest, leadership: TestResult) -> HoldTheLineResult:
    return HoldTheLineResult(request, leadership)

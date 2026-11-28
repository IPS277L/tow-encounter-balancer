"""Execute one real magical Willpower Test, without casting a spell or rolling Miscast."""
from towr.domain.magic_willpower_models import (MagicWillpowerTestRequest,
    MagicWillpowerTestResult,guarded_magic_willpower_test)
from towr.domain.test_models import TestResult
from towr.rules.dice import RandomSource
from towr.rules.test_resolution import TestDecisionProvider,resolve_test


def resolve_magic_willpower_test(request:MagicWillpowerTestRequest,rng:RandomSource,
        *,decisions:TestDecisionProvider|None=None)->MagicWillpowerTestResult:
    guarded=guarded_magic_willpower_test(request)
    test=resolve_test(guarded,rng,decisions=decisions)
    return complete_magic_willpower_test(request,test)


def complete_magic_willpower_test(request:MagicWillpowerTestRequest,
        test:TestResult)->MagicWillpowerTestResult:
    """Record the final source-bound Test after any lawful Fate/Honour window."""
    return MagicWillpowerTestResult(request,test)

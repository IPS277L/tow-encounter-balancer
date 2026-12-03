"""Pure profile Critical consequence; the real Test is already complete."""
from towr.domain.profile_critical_injury_models import ProfileCriticalInjuryTestResult


def resolve_profile_critical_injury_test(request,test):
    return ProfileCriticalInjuryTestResult(request,test)

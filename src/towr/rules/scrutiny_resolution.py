"""Complete real Scrutinise Tests without another roll or invented knowledge."""
from towr.domain.scrutiny_models import ScrutinyComparison, ScrutinyResult


def resolve_scrutiny_comparison(request, actor_test, opposition_test=None):
    return ScrutinyComparison(request, actor_test, opposition_test)


def resolve_scrutiny(request, actor_test, opposition_test=None):
    return ScrutinyResult(resolve_scrutiny_comparison(request, actor_test, opposition_test))

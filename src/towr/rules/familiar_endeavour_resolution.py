"""Resolve one real PG75/134–135 Endeavour, using the common Test owner."""
from towr.domain.familiar_endeavour_models import (
    SpellStudyRequest,SpellStudyResult,FamiliarResummonRequest,FamiliarResummonResult,
)
from towr.rules.test_resolution import resolve_test


def resolve_spell_study(request:SpellStudyRequest,rng,*,decisions=None)->SpellStudyResult:
    if type(request) is not SpellStudyRequest:
        raise TypeError('spell study requires its exact activity source')
    from dataclasses import replace
    if replace(request)!=request:raise ValueError('spell study changed its prepared source')
    result=resolve_test(request.prepared_test,rng,decisions=decisions)
    return SpellStudyResult(request,result)


def resolve_familiar_resummon(request:FamiliarResummonRequest,rng,*,decisions=None)->FamiliarResummonResult:
    if type(request) is not FamiliarResummonRequest:
        raise TypeError('Familiar re-summoning requires its exact activity source')
    from dataclasses import replace
    if replace(request)!=request:raise ValueError('re-summoning changed its actual source')
    result=resolve_test(request.prepared_test,rng,decisions=decisions)
    return FamiliarResummonResult(request,result)

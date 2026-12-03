"""One actual pre-table Wound may be replaced by its owner's Combatant.

PG1.4 III75, C62B: this is independent of Martyr and never invents a
Wounds Table result, Near Miss window, or a Wound on the Familiar.
"""
from __future__ import annotations

from typing import Protocol,TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
    from towr.domain.injury_models import ProfileWoundRequest
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,FixedCharacterWoundLifecycleRequest

FAMILIAR_COMBATANT_RULE_ID='RULE-TALENT-002:familiar-combatant'


class FamiliarWoundDecisionProvider(Protocol):
    def intercept_familiar_wound(self,*,request:CharacterWoundLifecycleRollRequest|FixedCharacterWoundLifecycleRequest|ProfileWoundRequest)->FamiliarDestructionResult|None:...


def intercept_familiar_wound(request,decisions)->FamiliarDestructionResult|None:
    """Ask only at an actual Wound boundary, before rolling or transferring it."""
    hook=getattr(decisions,'intercept_familiar_wound',None)
    if hook is None:return None
    if not callable(hook):raise TypeError('Familiar Wound interception requires an explicit callable decision')
    from towr.domain.injury_models import ProfileWoundRequest
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,FixedCharacterWoundLifecycleRequest
    from towr.domain.wound_expiry_models import _readmit_children
    if type(request) not in (CharacterWoundLifecycleRollRequest,FixedCharacterWoundLifecycleRequest,ProfileWoundRequest):
        raise TypeError('Combatant replaces an actual typed Character, fixed or Profile Wound')
    _readmit_children(request)
    body=request.state if type(request) is ProfileWoundRequest else request.wound.state
    if getattr(body,'dead',False):
        raise ValueError('Combatant cannot replace a Wound on an already dead body')
    result=hook(request=request)
    if result is None:return None
    validate_familiar_wound_interception(request,result)
    return result


def validate_familiar_wound_interception(request,result)->None:
    from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.wound_expiry_models import _readmit_children
    if type(result) is not FamiliarDestructionResult:
        raise TypeError('Familiar Wound decision returns its exact actual destruction receipt or None')
    _readmit_children(result)
    if not _same(result.source.wound,request):
        raise ValueError('Combatant receipt changed the complete actual incoming Wound preparation')


def canonical_familiar_hazard(request,recorded):
    """Replay a concrete intercepted Hazard; no Test or Wound die is rerolled."""
    from towr.domain.resolution_models import HazardResolutionRequest,HazardResolutionResult
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.wound_expiry_models import _readmit_children
    from towr.rules.hazard_resolution import resolve_hazard
    if type(request) is not HazardResolutionRequest or type(recorded) is not HazardResolutionResult:
        raise TypeError('Familiar Hazard replay retains the exact prepared source and recorded result')
    _readmit_children(request);_readmit_children(recorded)
    if recorded.familiar_destruction is None:
        raise ValueError('Familiar Hazard replay requires its actual recorded destruction')
    class NoDice:
        def randint(self,*args):raise ValueError('intercepted Hazard cannot invent a Wounds Table roll')
    class Recorded:
        def intercept_familiar_wound(self,*,request):
            validate_familiar_wound_interception(request,recorded.familiar_destruction)
            return recorded.familiar_destruction
        def choose_profile_wound_negation(self,**kwargs):
            return None if recorded.profile_wound is None else recorded.profile_wound.negated_by_rule_id
    expected=resolve_hazard(request,NoDice(),decisions=Recorded())
    if not _same(recorded,expected):raise ValueError('Familiar Hazard changed its complete actual arithmetic or Conditions')
    return expected

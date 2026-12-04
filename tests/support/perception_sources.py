"""Small explicit GM opportunities, without invented ratings or outcomes."""
from towr.domain.perception_models import (
    KnownLanguage, PerceptionKind, PerceptionCost, PerceptionOpportunity, PerceptionSource,
)


def perception_source(target, *, kind=PerceptionKind.DISTANT_THREAT,
        cost=PerceptionCost.IMPROVISE, opposed=True, test_required=True, reveal=False, hidden=False):
    lip=kind is PerceptionKind.LIP_READING
    return PerceptionSource('gm:visual-facts', (KnownLanguage('reikspiel','gm:known-language'),), (
        PerceptionOpportunity('observe','gm:actual-view',kind,cost,target,True,
            'The actual GM-confirmed information.',test_required,opposed=opposed,
            visible_lips_confirmed=lip,language_id='reikspiel' if lip else None,
            reveal_target_on_success=reveal,initially_hidden_from_observer_confirmed=hidden),))

"""Only the independent Carrying contribution to Burdened (PG1.4 IV92)."""
from dataclasses import replace
from towr.domain.condition_models import Condition,ConditionState


def carrying_conditions_after_change(conditions,*,previously_overloaded,overloaded,independent_burdened):
    if type(conditions) is not ConditionState:
        raise TypeError('Carrying requires its exact previous Conditions')
    replace(conditions)
    if any(type(value) is not bool for value in (previously_overloaded,overloaded,independent_burdened)):
        raise TypeError('Carrying contributions require exact boolean facts')
    if overloaded:return conditions.with_condition(Condition.BURDENED)
    if previously_overloaded and not independent_burdened:
        return conditions.without_condition(Condition.BURDENED)
    return conditions

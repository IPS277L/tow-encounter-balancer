"""A Hazard's completed Wound and Conditions prefix before its Stagger impact.

This is a view of an upstream canonical Hazard result, not a replacement result
or native admission proof. The actual request, immunity sources and recorded
Wound remain the responsibility of the Hazard owner.
"""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition, ConditionApplicationResult, ConditionState
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, ProfileWoundResult
from towr.domain.resolution_models import HazardResolutionResult, TargetInjuryState


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Hazard condition phase retains exact nonempty source identifiers')


def _conditions(value):
    if (type(value) is not ConditionState or type(value.conditions) is not frozenset
            or any(type(condition) is not Condition for condition in value.conditions)):
        raise TypeError('Hazard condition phase retains exact immutable Conditions')


def _injury(value):
    if type(value) not in (CharacterInjuryState, ProfileInjuryState):
        raise TypeError('Hazard condition phase requires the actual Character or Profile injury')
    _conditions(value.conditions)
    if replace(value) != value:
        raise ValueError('Hazard condition phase changed the actual injury source')


def _application_before(result, application, index):
    if type(application) is not ConditionApplicationResult:
        raise TypeError('Hazard condition phase retains exact application receipts')
    _conditions(application.state)
    if type(application.condition) is not Condition:
        raise TypeError('Hazard condition phase retains exact Condition values')
    if (type(application.blocked) is not bool
            or type(application.was_already_present) is not bool):
        raise TypeError('Hazard condition phase retains exact application flags')
    _identifier(application.source_rule_id)
    expected_id = f'{result.request_id}:failure-condition:{index}:{application.condition.value}'
    if (application.request_id != expected_id
            or application.condition is not result.failure_conditions[index]):
        raise ValueError('Hazard condition phase changed its indexed application order/source')
    if application.blocked:
        _identifier(application.blocked_by_rule_id)
        expected_rules = (application.blocked_by_rule_id,)
    else:
        if application.blocked_by_rule_id is not None:
            raise ValueError('an unblocked Hazard application cannot claim an immunity')
        expected_rules = (application.source_rule_id,)
        if not application.state.has(application.condition):
            raise ValueError('an accepted Hazard application must retain its Condition')
    if type(application.applied_rule_ids) is not tuple or application.applied_rule_ids != expected_rules:
        raise ValueError('Hazard application changed its actual effect or suppression source')
    if any(rule not in result.applied_rule_ids for rule in expected_rules):
        raise ValueError('Hazard result omitted an actual application source')
    before = application.state
    if not application.blocked and not application.was_already_present:
        before = before.without_condition(application.condition)
    if before.has(application.condition) is not application.was_already_present:
        raise ValueError('Hazard application changed its actual previous Conditions')
    return before


def _post_wound_state(result):
    completion = result.character_wound_completion
    if completion is not None:
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleCompletionResult
        if type(completion) is not CharacterWoundLifecycleCompletionResult:
            raise TypeError('Hazard condition phase retains the actual Wound completion')
        if (replace(completion) != completion or result.profile_wound is not None
                or result.character_wound != completion.source_request.roll.wound_result
                or result.wound_effect != completion.wound_effect):
            raise ValueError('Hazard condition phase changed its completed Character Wound')
        return completion.state
    if result.profile_wound is not None:
        if type(result.profile_wound) is not ProfileWoundResult or result.character_wound is not None:
            raise TypeError('Hazard condition phase retains its actual Profile Wound')
        return result.profile_wound.state
    if result.character_wound is not None:
        raise ValueError('Hazard Conditions cannot precede their Character Wound completion')
    return None


@dataclass(frozen=True, slots=True)
class HazardConditionPhase:
    result: HazardResolutionResult
    state: TargetInjuryState = field(init=False)
    deferred_conditions: tuple[Condition, ...] = field(init=False)
    application_index: int | None = field(init=False)

    def __post_init__(self):
        result = self.result
        if type(result) is not HazardResolutionResult:
            raise TypeError('Hazard condition phase requires its complete actual Hazard result')
        _identifier(result.request_id)
        _injury(result.state)
        if (type(result.avoided) is not bool
                or any(type(number) is not int or number < 0
                       for number in (result.successes, result.rating, result.shortfall))
                or result.shortfall != max(0, result.rating - result.successes)
                or result.avoided is not (result.shortfall == 0)):
            raise ValueError('Hazard condition phase changed its actual avoidance outcome')
        if (type(result.failure_conditions) is not tuple
                or any(type(condition) is not Condition for condition in result.failure_conditions)
                or type(result.condition_applications) is not tuple
                or len(result.failure_conditions) != len(result.condition_applications)
                or type(result.applied_rule_ids) is not tuple):
            raise TypeError('Hazard condition phase retains the complete immutable application chain')
        for rule in result.applied_rule_ids:
            _identifier(rule)
        index = None
        prefix = None
        previous = None
        initial = None
        for position, application in enumerate(result.condition_applications):
            before = _application_before(result, application, position)
            if initial is None:
                initial = before
            elif before != previous:
                raise ValueError('Hazard applications omit or reorder their actual Condition states')
            if index is None and application.condition is Condition.STAGGERED and not application.blocked:
                index, prefix = position, before
            previous = application.state
        if previous is not None and previous != result.state.conditions:
            raise ValueError('Hazard final Conditions differ from its actual application chain')
        if result.avoided or result.pending_character_wound is not None:
            if result.condition_applications:
                raise ValueError('Hazard Conditions cannot precede avoidance or pending Wound completion')
        else:
            body = _post_wound_state(result)
            if body is not None:
                _injury(body)
                if (type(body) is not type(result.state)
                        or replace(body, conditions=result.state.conditions) != result.state
                        or initial is not None and initial != body.conditions):
                    raise ValueError('Hazard application chain changed the completed Wound body')
        object.__setattr__(self, 'state', result.state if index is None else replace(result.state, conditions=prefix))
        object.__setattr__(self, 'deferred_conditions', () if index is None else result.failure_conditions[index:])
        object.__setattr__(self, 'application_index', index)

"""One Leadership continuation of an actual standard Recover, PG1.4 III76.

The battle owner supplies current eligibility and the prepared Leadership Test.
This boundary neither chooses a tactic nor grants another action. It uses
the accepted post-benefit C65 timing and retains the completed ordinary
Recover so an alternative treatment/condition Test cannot masquerade as one.
"""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverActionExecutionResult, RecoverConditionChange,
    RecoverMode, RecoverStandardChoice, RecoverStandardResult, _expected_recover_execution,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.talent_test_source import validate_completed_talent_test
from towr.domain.test_models import TestRequest, TestResult
from towr.domain.turn_models import CombatSide


HOLD_THE_LINE_RULE_ID = 'RULE-TALENT-002:hold-the-line'


def _identifier(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label + ' retains an exact nonempty identifier')


def _conditions(value):
    if type(value) is not ConditionState or type(value.conditions) is not frozenset:
        raise TypeError('Hold the Line retains exact immutable Condition snapshots')
    replace(value)


@dataclass(frozen=True, slots=True)
class HoldLineTarget:
    actor_id: str
    conditions: ConditionState
    side: CombatSide
    in_medium_range: bool
    can_hear: bool
    present_and_alive: bool = True
    removable: bool = True

    def __post_init__(self):
        _identifier(self.actor_id, 'Hold the Line target')
        _conditions(self.conditions)
        if type(self.side) is not CombatSide:
            raise TypeError('Hold the Line target retains its actual typed side')
        if any(type(value) is not bool for value in (
                self.in_medium_range, self.can_hear, self.present_and_alive, self.removable)):
            raise TypeError('Hold the Line target facts retain exact booleans')

    def eligible_for(self, actor_id, actor_side):
        return (self.actor_id != actor_id and self.side is actor_side
            and self.present_and_alive and self.in_medium_range and self.can_hear
            and not self.conditions.has(Condition.DEAFENED)
            and self.removable and self.conditions.has(Condition.STAGGERED))


@dataclass(frozen=True, slots=True)
class HoldTheLineRequest:
    id: str
    actor_id: str
    talent: AcquiredTalent
    leadership_test: TestRequest
    targets: tuple[HoldLineTarget, ...]
    standard_recover: RecoverActionExecutionResult = field(kw_only=True)
    actor_side: CombatSide = field(kw_only=True)

    def __post_init__(self):
        _identifier(self.id, 'Hold the Line request')
        _identifier(self.actor_id, 'Hold the Line actor')
        if type(self.talent) is not AcquiredTalent:
            raise TypeError('Hold the Line requires its actual acquired Talent')
        replace(self.talent)
        if self.talent.id is not TalentId.HOLD_THE_LINE:
            raise ValueError('another Talent cannot authorize Hold the Line')
        if type(self.leadership_test) is not TestRequest:
            raise TypeError('Hold the Line retains its exact prepared Leadership Test')
        replace(self.leadership_test)
        if type(self.standard_recover) is not RecoverActionExecutionResult:
            raise TypeError('Hold the Line requires the actual standard Recover receipt')
        recover = self.standard_recover
        source = recover.source_request
        if (type(source) is not RecoverActionExecutionRequest
                or source.mode is not RecoverMode.STANDARD
                or type(source.choice) is not RecoverStandardChoice
                or type(recover.resolution) is not RecoverStandardResult):
            raise ValueError('Hold the Line cannot accompany wound treatment or a condition-removal Test')
        _conditions(source.actor_conditions)
        replace(recover)
        if recover != _expected_recover_execution(source, recover.resolution):
            raise ValueError('Hold the Line changed its actual complete standard Recover execution')
        if self.actor_id != source.actor_id:
            raise ValueError('Hold the Line cannot borrow another actor\'s Recover')
        if (type(self.actor_side) is not CombatSide
                or source.round_state.participant_for(self.actor_id).side is not self.actor_side):
            raise ValueError('Hold the Line actor side differs from its actual Recover source')
        if type(self.targets) is not tuple or any(type(row) is not HoldLineTarget for row in self.targets):
            raise TypeError('Hold the Line retains an ordered immutable complete target source')
        if len({row.actor_id for row in self.targets}) != len(self.targets):
            raise ValueError('Hold the Line cannot count one ally twice')
        recovered = {row.entity_id: row.conditions for row in recover.resolution.condition_changes}
        for target in self.targets:
            replace(target)
            if target.actor_id in recovered and target.conditions != recovered[target.actor_id]:
                raise ValueError('Hold the Line cannot use an ally\'s stale pre-Recover Conditions')


@dataclass(frozen=True, slots=True)
class HoldTheLineResult:
    source_request: HoldTheLineRequest
    leadership: TestResult
    changes: tuple[RecoverConditionChange, ...] = field(init=False)

    def __post_init__(self):
        if type(self.source_request) is not HoldTheLineRequest:
            raise TypeError('Hold the Line retains its exact full request')
        source = self.source_request
        replace(source)
        validate_completed_talent_test(source.leadership_test, self.leadership)
        replace(self.leadership)
        eligible = tuple(row for row in source.targets if row.eligible_for(source.actor_id, source.actor_side))
        changes = tuple(RecoverConditionChange(row.actor_id, row.conditions,
            row.conditions.without_condition(Condition.STAGGERED), (Condition.STAGGERED,))
            for row in eligible[:self.leadership.effective_successes])
        object.__setattr__(self, 'changes', changes)

    @property
    def affected_actor_ids(self):
        return tuple(row.entity_id for row in self.changes)

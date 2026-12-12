"""Concrete Scrutinise sources, PG1.4 III77 and V109/117/129.

GM answers describe this target's actual thoughts at a concrete opportunity.
They neither force speech nor create motives from a creature's statistics.
Native callers own current body/range/round admission and Talent Requirements.
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from towr.domain.distraction_models import SnakeCharmerProtection
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_miracle_patient_models import MiraclePatientSource
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.test_models import (
    BasicOutcome, InlineProfile, OpposedSide, OpposedTestRequest, OpposedTestResult,
    Skill, TestProfile, TestRequest, TestResult, TieBreak,
)


SCRUTINY_RULE_ID = 'RULE-SOCIAL-001:scrutinise'
INTENSE_SCRUTINY_RULE_ID = 'RULE-TALENT-002:intense-scrutiny'


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Scrutinise retains exact nonempty source identifiers and truthful text')


class ScrutinyQuestion(str, Enum):
    EXPECT_NEXT = 'expect_next'
    PERSUADE_OFFER = 'persuade_offer'
    ANGER = 'anger'
    CALM = 'calm'
    TRUTHFUL = 'truthful'
    EMOTION = 'emotion'
    DESIRE = 'desire'
    FEAR = 'fear'
    SUPERIOR = 'superior'
    SUBORDINATES = 'subordinates'


ORDINARY_SCRUTINY_QUESTIONS = frozenset((ScrutinyQuestion.EXPECT_NEXT,
    ScrutinyQuestion.PERSUADE_OFFER, ScrutinyQuestion.ANGER, ScrutinyQuestion.CALM))
INTENSE_SCRUTINY_QUESTIONS = frozenset(ScrutinyQuestion) - ORDINARY_SCRUTINY_QUESTIONS


class ScrutinyDisclosure(str, Enum):
    NOTICES_INTEREST = 'notices_interest'
    DISCERNS_INTENT = 'discerns_intent'


@dataclass(frozen=True, slots=True)
class ScrutinyAnswer:
    question: ScrutinyQuestion
    value: str | bool
    gm_confirmation_id: str

    def __post_init__(self):
        _id(self.gm_confirmation_id)
        if type(self.question) is not ScrutinyQuestion:
            raise TypeError('Scrutinise answer requires its exact question')
        if self.question is ScrutinyQuestion.TRUTHFUL:
            if type(self.value) is not bool:
                raise TypeError('truthfulness requires the actual GM-confirmed boolean')
        else:
            _id(self.value)


@dataclass(frozen=True, slots=True)
class ScrutinyOpportunity:
    id: str
    gm_confirmation_id: str
    target_id: str | None
    closely_inspect_confirmed: bool
    skill: Skill
    opposed: bool
    answers: tuple[ScrutinyAnswer, ...]
    question_priority: tuple[ScrutinyQuestion, ...]
    complication_disclosure: ScrutinyDisclosure | None = None
    round_number: int = field(default=1, kw_only=True)
    target_wounds: int | None = field(default=None, kw_only=True)
    target_condition_snapshot: tuple[Condition, ...] | None = field(default=None, kw_only=True)
    hearing_required: bool = field(default=False, kw_only=True)
    sight_required: bool = field(default=True, kw_only=True)
    target_source: MiraclePatientSource | None = field(default=None, kw_only=True)

    @property
    def patient_source(self):
        """Reuse actual-body reference resolution; this grants no healing."""
        return self.target_source

    def __post_init__(self):
        for value in (self.id, self.gm_confirmation_id):
            _id(value)
        if (self.target_id is None) == (self.target_source is None):
            raise ValueError('Scrutinise retains one concrete target or one typed actual-body reference')
        if self.target_id is not None:
            _id(self.target_id)
        else:
            if type(self.target_source) is not MiraclePatientSource:
                raise TypeError('Scrutinise retains an exact typed existing-body source')
            replace(self.target_source)
        if type(self.closely_inspect_confirmed) is not bool or type(self.opposed) is not bool:
            raise TypeError('Scrutinise retains explicit exact GM opportunity/opposition facts')
        if type(self.skill) is not Skill or self.skill not in (Skill.AWARENESS, Skill.CHARM):
            raise ValueError('Scrutinise uses Awareness or Charm, not a fabricated Skill')
        if (type(self.answers) is not tuple or not self.answers
                or any(type(row) is not ScrutinyAnswer for row in self.answers)):
            raise TypeError('Scrutinise retains its immutable complete truthful GM answer bank')
        for row in self.answers:
            replace(row)
        questions = tuple(row.question for row in self.answers)
        if len(set(questions)) != len(questions):
            raise ValueError('Scrutinise cannot repeat or contradict an actual answer')
        if (type(self.question_priority) is not tuple or not self.question_priority
                or any(type(row) is not ScrutinyQuestion for row in self.question_priority)):
            raise TypeError('Scrutinise retains an explicit ordered question opportunity')
        if (len(set(self.question_priority)) != len(self.question_priority)
                or not set(self.question_priority) <= set(questions)):
            raise ValueError('Scrutinise questions require distinct actual GM answers')
        if self.complication_disclosure is not None and type(self.complication_disclosure) is not ScrutinyDisclosure:
            raise TypeError('Scrutinise Complication retains its declared concrete GM disclosure')
        if type(self.round_number) is not int or self.round_number < 1:
            raise TypeError('Scrutinise truth belongs to its actual positive round window')
        if type(self.hearing_required) is not bool or type(self.sight_required) is not bool:
            raise TypeError('Scrutinise sensory requirements retain exact GM approach facts')
        if self.target_wounds is not None and (type(self.target_wounds) is not int or self.target_wounds < 0):
            raise TypeError('Scrutinise body window retains an exact nonnegative Wound count')
        if self.target_condition_snapshot is not None:
            if (type(self.target_condition_snapshot) is not tuple
                    or any(type(row) is not Condition for row in self.target_condition_snapshot)
                    or len(set(self.target_condition_snapshot)) != len(self.target_condition_snapshot)):
                raise TypeError('Scrutinise retains its exact distinct target Condition window')


@dataclass(frozen=True, slots=True)
class ScrutinySource:
    gm_confirmation_id: str
    opportunities: tuple[ScrutinyOpportunity, ...] = ()

    def __post_init__(self):
        _id(self.gm_confirmation_id)
        if (type(self.opportunities) is not tuple
                or any(type(row) is not ScrutinyOpportunity for row in self.opportunities)):
            raise TypeError('Scrutinise retains an immutable concrete opportunity bank')
        for row in self.opportunities:
            replace(row)
        if len({row.id for row in self.opportunities}) != len(self.opportunities):
            raise ValueError('Scrutinise cannot repeat an opportunity identity')


def validate_scrutiny_source(talents, owner_facts, source):
    if source is None:
        return
    from towr.domain.talent_models import TalentOwnerFacts
    if type(source) is not ScrutinySource:
        raise TypeError('Scrutinise retains its exact complete source')
    replace(source)
    if owner_facts is not None:
        if type(owner_facts) is not TalentOwnerFacts:
            raise TypeError('Scrutinise retains its actual initial acquisition facts')
        replace(owner_facts)
    enhanced = any(set(row.question_priority) & INTENSE_SCRUTINY_QUESTIONS for row in source.opportunities)
    if enhanced and not any(type(row) is AcquiredTalent and row.id is TalentId.INTENSE_SCRUTINY for row in talents):
        raise ValueError('enhanced Scrutinise questions require actual Intense Scrutiny acquisition')


def _test(request):
    if type(request) is not TestRequest or type(request.profile) not in (TestProfile, InlineProfile):
        raise TypeError('Scrutinise retains its exact prepared actual Test profile')
    replace(request.profile)
    if replace(request) != request:
        raise ValueError('Scrutinise Test source changed its canonical prepared modifiers')
    if any(type(getattr(request, name)) is not tuple for name in (
            'dice_modifiers', 'quality_modifiers', 'success_modifiers', 'reroll_locks')):
        raise TypeError('Scrutinise Test retains immutable prepared modifiers')


@dataclass(frozen=True, slots=True)
class ScrutinyRequest:
    id: str
    actor_id: str
    talent: AcquiredTalent | None
    opportunity: ScrutinyOpportunity
    actor_test: TestRequest
    opposition_test: TestRequest | None = None
    snake_charmer: SnakeCharmerProtection | None = field(default=None, kw_only=True)
    target_conditions: ConditionState = field(default_factory=ConditionState, kw_only=True)
    tie_break: TieBreak = field(default_factory=lambda: TieBreak(
        'RULE-TEST-002:initiator', OpposedSide.INITIATOR), kw_only=True)

    @property
    def opposition_skill(self):
        return Skill.WILLPOWER if self.snake_charmer is None else self.snake_charmer.opportunity.skill

    def __post_init__(self):
        _id(self.id)
        _id(self.actor_id)
        if type(self.opportunity) is not ScrutinyOpportunity:
            raise TypeError('Scrutinise retains its exact concrete GM opportunity')
        replace(self.opportunity)
        if self.opportunity.target_id is None or self.opportunity.target_source is not None:
            raise ValueError('executing Scrutinise requires its actual resolved concrete target')
        if not self.opportunity.closely_inspect_confirmed or self.actor_id == self.opportunity.target_id:
            raise ValueError('Scrutinise requires actual permission to closely inspect another creature')
        if self.talent is not None:
            if type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.INTENSE_SCRUTINY:
                raise TypeError('enhanced Scrutinise retains the actual acquired Intense Scrutiny Talent')
            replace(self.talent)
        if self.talent is None and set(self.opportunity.question_priority) & INTENSE_SCRUTINY_QUESTIONS:
            raise ValueError('an enhanced question requires actual Intense Scrutiny acquisition')
        _test(self.actor_test)
        if type(self.target_conditions) is not ConditionState:
            raise TypeError('Scrutinise retains its actual target Condition snapshot')
        replace(self.target_conditions)
        should_oppose = self.opportunity.opposed and not self.target_conditions.has(Condition.DEFENCELESS)
        if should_oppose != (self.opposition_test is not None):
            raise ValueError('Scrutinise opposition must follow its GM source and actual Defenceless state')
        if self.snake_charmer is not None:
            if type(self.snake_charmer) is not SnakeCharmerProtection:
                raise TypeError('Scrutinise retains the actual Snake Charmer permission')
            replace(self.snake_charmer)
            offer = self.snake_charmer.opportunity
            if (not should_oppose or offer.actor_id != self.opportunity.target_id
                    or offer.target_id != self.actor_id):
                raise ValueError('Scrutinise opposition belongs to the actual distracted pair')
        if self.opposition_test is not None:
            _test(self.opposition_test)
            if self.opposition_test.id == self.actor_test.id:
                raise ValueError('Scrutinise cannot use the same Test identity for both creatures')
        if type(self.tie_break) is not TieBreak:
            raise TypeError('Scrutinise retains its actual opposed tie-break source')
        replace(self.tie_break)


@dataclass(frozen=True, slots=True)
class ScrutinyComparison:
    """Authenticated final Tests; answers are selected by ScrutinyResult."""
    source_request: ScrutinyRequest
    actor_test: TestResult
    opposition_test: TestResult | None = None
    comparison: OpposedTestResult | None = field(init=False)
    won: bool = field(init=False)
    consequence: BasicOutcome = field(init=False)
    disclosure: ScrutinyDisclosure | None = field(init=False)

    def __post_init__(self):
        from towr.domain.talent_test_source import validate_completed_talent_test
        from towr.domain.honour_bound_models import validate_honour_bound_test_source
        from towr.rules.opposed_test import complete_opposed_test
        from towr.rules.test_resolution import classify_basic_outcome
        request = self.source_request
        if type(request) is not ScrutinyRequest:
            raise TypeError('Scrutinise comparison retains its complete prepared source')
        replace(request)
        validate_completed_talent_test(request.actor_test, self.actor_test)
        validate_honour_bound_test_source(request.actor_test, self.actor_test, actor_id=request.actor_id)
        comparison = None
        if request.opposition_test is not None:
            validate_completed_talent_test(request.opposition_test, self.opposition_test)
            validate_honour_bound_test_source(request.opposition_test, self.opposition_test,
                actor_id=request.opportunity.target_id)
            comparison = complete_opposed_test(OpposedTestRequest(request.id + ':opposed',
                request.actor_test, request.opposition_test, request.tie_break), self.actor_test, self.opposition_test)
            won = comparison.winner is OpposedSide.INITIATOR
            consequence = comparison.consequence if won else BasicOutcome.FAILURE
        else:
            if self.opposition_test is not None:
                raise ValueError('unopposed Scrutinise cannot invent an opposing Test result')
            won = self.actor_test.succeeded
            consequence = classify_basic_outcome(self.actor_test)
        disclosure = (request.opportunity.complication_disclosure
            if won and consequence is BasicOutcome.MARGINAL_SUCCESS else None)
        for name, value in (('comparison', comparison), ('won', won), ('consequence', consequence),
                ('disclosure', disclosure)):
            object.__setattr__(self, name, value)


@dataclass(frozen=True, slots=True)
class ScrutinyResult:
    comparison: ScrutinyComparison
    revealed_answers: tuple[ScrutinyAnswer, ...] = field(init=False)

    def __post_init__(self):
        if type(self.comparison) is not ScrutinyComparison or replace(self.comparison) != self.comparison:
            raise ValueError('Scrutinise result retains its exact source-authenticated final comparison')
        opportunity = self.comparison.source_request.opportunity
        budget = self.comparison.actor_test.effective_successes if self.comparison.won else 0
        by_question = {row.question: row for row in opportunity.answers}
        object.__setattr__(self, 'revealed_answers', tuple(by_question[question]
            for question in opportunity.question_priority[:budget]))

    @property
    def source_request(self):
        return self.comparison.source_request

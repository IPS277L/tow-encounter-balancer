"""Concrete exceptional perception and true GM information, PG1.4 III75/78, V107.

An opportunity supplies facts, never inferred speech, a language, a numeric
bonus or permission to see through independent physical obstacles.
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from towr.domain.armour_models import ArmourLoadout, active_agilulf
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.distraction_models import SnakeCharmerProtection
from towr.domain.faith_miracle_patient_models import MiraclePatientSource
from towr.domain.keen_eyed_models import keen_eyed_available, keen_eyed_can_read_lips
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts
from towr.domain.test_models import (
    BasicOutcome, OpposedSide, OpposedTestRequest, OpposedTestResult, Skill, TestRequest, TestResult, TieBreak,
)


PERCEPTION_RULE_ID = 'RULE-TALENT-002:keen-eyed:perception'


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('visual perception retains exact nonempty source identifiers and truthful text')


class PerceptionKind(str, Enum):
    DISTANT_THREAT = 'distant_threat'
    TINY_DETAIL = 'tiny_detail'
    FORGERY = 'forgery'
    LIP_READING = 'lip_reading'
    FAINT_SOUND = 'faint_sound'

    @property
    def talent_id(self) -> TalentId:
        return TalentId.EXCEPTIONAL_HEARING if self is PerceptionKind.FAINT_SOUND else TalentId.KEEN_EYED


class PerceptionCost(str, Enum):
    INCIDENTAL = 'incidental'
    IMPROVISE = 'improvise'


@dataclass(frozen=True, slots=True)
class KnownLanguage:
    id: str
    gm_confirmation_id: str

    def __post_init__(self):
        _id(self.id)
        _id(self.gm_confirmation_id)


@dataclass(frozen=True, slots=True)
class PerceptionOpportunity:
    id: str
    gm_confirmation_id: str
    kind: PerceptionKind
    cost: PerceptionCost
    target_id: str | None
    observation_available_confirmed: bool
    information: str
    test_required: bool
    round_number: int = field(default=1, kw_only=True)
    target_source: MiraclePatientSource | None = field(default=None, kw_only=True)
    target_wounds: int | None = field(default=None, kw_only=True)
    target_condition_snapshot: tuple[Condition, ...] | None = field(default=None, kw_only=True)
    observer_zone_id: str | None = field(default=None, kw_only=True)
    target_zone_id: str | None = field(default=None, kw_only=True)
    opposed: bool = field(default=False, kw_only=True)
    visible_lips_confirmed: bool = field(default=False, kw_only=True)
    language_id: str | None = field(default=None, kw_only=True)
    reveal_target_on_success: bool = field(default=False, kw_only=True)
    initially_hidden_from_observer_confirmed: bool = field(default=False, kw_only=True)

    @property
    def patient_source(self):
        return self.target_source

    def __post_init__(self):
        for value in (self.id, self.gm_confirmation_id, self.information):
            _id(value)
        if type(self.kind) is not PerceptionKind or type(self.cost) is not PerceptionCost:
            raise TypeError('visual perception retains its exact kind and approved cost')
        if (self.target_id is None) == (self.target_source is None):
            raise ValueError('visual perception retains one concrete target or one typed actual-body reference')
        if self.target_id is not None:
            _id(self.target_id)
        else:
            if type(self.target_source) is not MiraclePatientSource:
                raise TypeError('visual perception retains an exact typed existing-body source')
            replace(self.target_source)
        for name in ('observation_available_confirmed', 'test_required', 'opposed',
                'visible_lips_confirmed', 'reveal_target_on_success',
                'initially_hidden_from_observer_confirmed'):
            if type(getattr(self, name)) is not bool:
                raise TypeError('visual perception uses exact GM-confirmed booleans')
        if type(self.round_number) is not int or self.round_number < 1:
            raise TypeError('visual perception belongs to its actual positive round window')
        if self.target_wounds is not None and (type(self.target_wounds) is not int or self.target_wounds < 0):
            raise TypeError('visual perception retains an exact nonnegative Wound window')
        if self.target_condition_snapshot is not None:
            if (type(self.target_condition_snapshot) is not tuple
                    or any(type(row) is not Condition for row in self.target_condition_snapshot)
                    or len(set(self.target_condition_snapshot)) != len(self.target_condition_snapshot)):
                raise TypeError('visual perception retains distinct actual target Conditions')
        for value in (self.observer_zone_id, self.target_zone_id):
            if value is not None:
                _id(value)
        if self.kind is PerceptionKind.LIP_READING:
            _id(self.language_id)
        elif self.language_id is not None or self.visible_lips_confirmed or not self.test_required:
            raise ValueError('exceptional perception needs a real Test; lip facts belong only to lip reading')
        if self.kind is PerceptionKind.FAINT_SOUND and (
                self.opposed or self.reveal_target_on_success or self.initially_hidden_from_observer_confirmed):
            raise ValueError('faint sound provides GM information without a visual reveal or opposed Stealth Test')
        if self.opposed and not self.test_required:
            raise ValueError('an opposed observation needs a real Awareness Test')


@dataclass(frozen=True, slots=True)
class PerceptionSource:
    gm_confirmation_id: str
    known_languages: tuple[KnownLanguage, ...] = ()
    opportunities: tuple[PerceptionOpportunity, ...] = ()

    def __post_init__(self):
        _id(self.gm_confirmation_id)
        for bank, cls in ((self.known_languages, KnownLanguage), (self.opportunities, PerceptionOpportunity)):
            if type(bank) is not tuple or any(type(row) is not cls for row in bank):
                raise TypeError('visual perception retains immutable complete source banks')
            for row in bank:
                replace(row)
            if len({row.id for row in bank}) != len(bank):
                raise ValueError('visual perception cannot repeat a language or opportunity identity')


def validate_perception_source(talents, owner_facts, source):
    if source is None:
        return
    if type(source) is not PerceptionSource:
        raise TypeError('visual perception retains its exact complete source')
    replace(source)
    if owner_facts is not None:
        if type(owner_facts) is not TalentOwnerFacts:
            raise TypeError('visual perception retains its actual initial acquisition facts')
        replace(owner_facts)
    required = {row.kind.talent_id for row in source.opportunities}
    if source.known_languages or not required:
        required.add(TalentId.KEEN_EYED)
    if not required <= {row.id for row in talents if type(row) is AcquiredTalent}:
        raise ValueError('exceptional perception needs the actual Keen Eyed or Exceptional Hearing acquisition')


def perception_language_ids(known_languages: tuple[KnownLanguage, ...],
        agilulf_armour: ArmourLoadout | None = None) -> tuple[str, ...]:
    languages = tuple(row.id for row in known_languages)
    if agilulf_armour is not None:
        if not active_agilulf(agilulf_armour):
            raise ValueError('Agilulf language requires the actual selected armour benefit')
        if 'bretonnian' not in languages:
            languages = (*languages,'bretonnian')
    return languages


@dataclass(frozen=True, slots=True)
class PerceptionRequest:
    id: str
    actor_id: str
    talent: AcquiredTalent
    known_languages: tuple[KnownLanguage, ...]
    opportunity: PerceptionOpportunity
    actor_conditions: ConditionState
    target_conditions: ConditionState
    actor_test: TestRequest | None = None
    opposition_test: TestRequest | None = None
    agilulf_armour: ArmourLoadout | None = field(default=None,kw_only=True)
    snake_charmer: SnakeCharmerProtection | None = field(default=None,kw_only=True)
    tie_break: TieBreak = field(default_factory=lambda: TieBreak(
        'RULE-TEST-002:initiator', OpposedSide.INITIATOR), kw_only=True)

    @property
    def opposition_skill(self):
        return Skill.STEALTH if self.snake_charmer is None else self.snake_charmer.opportunity.skill

    def __post_init__(self):
        _id(self.id)
        _id(self.actor_id)
        if type(self.opportunity) is not PerceptionOpportunity:
            raise TypeError('visual perception retains its exact current opportunity')
        replace(self.opportunity)
        if type(self.talent) is not AcquiredTalent or self.talent.id is not self.opportunity.kind.talent_id:
            raise TypeError('perception retains the actual acquisition for its observation')
        replace(self.talent)
        if (self.opportunity.target_id is None or self.opportunity.target_source is not None
                or not self.opportunity.observation_available_confirmed):
            raise ValueError('visual perception needs an actual observable target')
        if self.opportunity.target_id==self.actor_id and self.opportunity.opposed:
            raise ValueError('visual perception cannot oppose its own observation with a second Test')
        for value in (self.actor_conditions, self.target_conditions):
            if type(value) is not ConditionState:
                raise TypeError('visual perception retains actual Conditions of both bodies')
            replace(value)
        if (type(self.known_languages) is not tuple
                or any(type(row) is not KnownLanguage for row in self.known_languages)
                or len({row.id for row in self.known_languages})!=len(self.known_languages)):
            raise TypeError('visual perception retains its distinct actual known language sources')
        for language in self.known_languages:
            replace(language)
        language_ids = perception_language_ids(self.known_languages,self.agilulf_armour)
        if self.opportunity.kind is PerceptionKind.FAINT_SOUND:
            from towr.domain.exceptional_hearing_models import prepare_exceptional_hearing_awareness
            prepare_exceptional_hearing_awareness((self.talent,),self.actor_conditions,self.actor_test)
        elif not keen_eyed_available((self.talent,), self.actor_conditions):
            raise ValueError('exceptional visual perception is unavailable while Blinded')
        if self.opportunity.kind is PerceptionKind.LIP_READING and not keen_eyed_can_read_lips(
                (self.talent,), self.actor_conditions, spoken_language=self.opportunity.language_id,
                known_languages=language_ids,
                lips_visible=self.opportunity.visible_lips_confirmed):
            raise ValueError('lip reading requires visible lips and an actual known language')
        from towr.domain.scrutiny_models import _test
        if self.opportunity.test_required != (self.actor_test is not None):
            raise ValueError('visual perception keeps the actual GM-required Awareness Test')
        if self.actor_test is not None:
            _test(self.actor_test)
        should_oppose = (self.opportunity.opposed
            and not self.target_conditions.has(Condition.DEFENCELESS))
        if should_oppose != (self.opposition_test is not None):
            raise ValueError('visual opposition follows its GM source and actual Defenceless state')
        if self.snake_charmer is not None:
            if type(self.snake_charmer) is not SnakeCharmerProtection:
                raise TypeError('visual opposition retains its actual Snake Charmer permission')
            replace(self.snake_charmer)
            offer = self.snake_charmer.opportunity
            if (not should_oppose
                    or (offer.actor_id,offer.target_id) != (self.opportunity.target_id,self.actor_id)):
                raise ValueError('visual opposition changed the actual distracting pair')
        if self.opposition_test is not None:
            _test(self.opposition_test)
            if self.opposition_test.id == self.actor_test.id:
                raise ValueError('visual opponents retain separate actual Tests')
        if type(self.tie_break) is not TieBreak:
            raise TypeError('visual perception retains its actual opposed tie-break source')
        replace(self.tie_break)


@dataclass(frozen=True, slots=True)
class PerceptionResult:
    source_request: PerceptionRequest
    actor_test: TestResult | None = None
    opposition_test: TestResult | None = None
    comparison: OpposedTestResult | None = field(init=False)
    success: bool = field(init=False)
    consequence: BasicOutcome | None = field(init=False)
    information: str | None = field(init=False)
    revealed_target: bool = field(init=False)

    def __post_init__(self):
        from towr.domain.talent_test_source import validate_completed_talent_test
        from towr.domain.honour_bound_models import validate_honour_bound_test_source
        from towr.rules.opposed_test import complete_opposed_test
        from towr.rules.test_resolution import classify_basic_outcome
        request = self.source_request
        if type(request) is not PerceptionRequest or replace(request) != request:
            raise TypeError('visual perception result retains its exact prepared source')
        comparison = consequence = None
        success = True
        if request.actor_test is None:
            if self.actor_test is not None or self.opposition_test is not None:
                raise ValueError('test-free lip reading cannot invent dice or numerical successes')
        else:
            validate_completed_talent_test(request.actor_test, self.actor_test)
            validate_honour_bound_test_source(request.actor_test, self.actor_test, actor_id=request.actor_id)
            if request.opposition_test is None:
                if self.opposition_test is not None:
                    raise ValueError('unopposed visual perception cannot invent a target Test')
                success = self.actor_test.succeeded
                consequence = classify_basic_outcome(self.actor_test)
            else:
                validate_completed_talent_test(request.opposition_test, self.opposition_test)
                validate_honour_bound_test_source(request.opposition_test, self.opposition_test,
                    actor_id=request.opportunity.target_id)
                comparison = complete_opposed_test(OpposedTestRequest(request.id+':opposed',
                    request.actor_test, request.opposition_test, request.tie_break),
                    self.actor_test, self.opposition_test)
                success = comparison.winner is OpposedSide.INITIATOR
                consequence = comparison.consequence if success else BasicOutcome.FAILURE
        for name, value in (('comparison', comparison), ('success', success), ('consequence', consequence),
                ('information', request.opportunity.information if success else None),
                ('revealed_target', success and request.opportunity.reveal_target_on_success)):
            object.__setattr__(self, name, value)

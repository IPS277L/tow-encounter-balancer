"""C40 paid Drowned Man's Face and Blazing Sun condition preparations.

Pending Stagger uses the existing repeated-Stagger owner and its lawful price;
it never becomes an unconditional set insertion. Native actor/target admission,
once-only application and independent Condition causes remain native duties.
"""
from dataclasses import dataclass,field,replace
from towr.domain.distraction_models import SnakeCharmerProtection

from towr.domain.condition_models import Condition,ConditionState,ConditionApplicationRequest,StaggerRequest
from towr.domain.faith_catalog import PrayerId,prayer_definition
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source
from towr.domain.faith_prayer_duration_models import PrayerTurnDeadline,validate_prayer_turn_deadline
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult,_same
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill,OpposedTestRequest,OpposedTestResult,OpposedSide,TieBreak
from towr.rules.opposed_test import complete_opposed_test


def _conditions(value):
    if (type(value) is not ConditionState or type(value.conditions) is not frozenset
            or any(type(row) is not Condition for row in value.conditions)
            or not _same(value,replace(value))):
        raise TypeError('Prayer condition effects require exact actual immutable Conditions')


def _paid(source,prayer):
    validate_paid_prayer_effect_source(source)
    if source.activation.prayer_id is not prayer:raise ValueError('Prayer condition effect borrowed another paid Prayer')
    if not source.active:raise ValueError('suspended Faith cannot initiate a Prayer condition effect')


@dataclass(frozen=True,slots=True)
class DrownedManPrayerRequest:
    source:PaidPrayerEffectSource
    target_id:str
    willpower:PrayerTestRequest
    endurance:PrayerTestRequest
    opposed:OpposedTestRequest
    target_conditions:ConditionState
    snake_charmer:SnakeCharmerProtection|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _paid(self.source,PrayerId.DROWNED_MANS_FACE)
        actor=self.source.activation.actor_id
        if self.source.activation.target_ids!=(self.target_id,):
            raise ValueError('Drowned Man\u2019s Face requires its actual single paid target')
        field=self.source.activation_battlefield
        caster=field.spatial.placement_for(actor)
        target=field.spatial.placement_for(self.target_id)
        if actor==self.target_id or caster.side_id==target.side_id:
            raise ValueError('Drowned Man\u2019s Face targets an actual foe')
        if battlefield_range(field,actor,self.target_id) is RangedWeaponRange.EXTREME:
            raise ValueError('Drowned Man\u2019s Face exceeds its actual Long Range')
        clock=self.source.payment.round_state
        clock.participant_for(self.target_id)
        resistance = Skill.ENDURANCE
        if self.snake_charmer is not None:
            if type(self.snake_charmer) is not SnakeCharmerProtection:
                raise TypeError('opposed Prayer retains its exact Snake Charmer permission')
            replace(self.snake_charmer)
            offer = self.snake_charmer.opportunity
            if (offer.actor_id,offer.target_id) != (self.target_id,actor):
                raise ValueError('opposed Prayer changed the actual distracting pair')
            resistance = offer.skill
        for witness,owner,skill in ((self.willpower,actor,Skill.WILLPOWER),
                (self.endurance,self.target_id,resistance)):
            if type(witness) is not PrayerTestRequest or not _same(witness,replace(witness)):
                raise TypeError('Drowned Man\u2019s Face retains each actual prepared Prayer Test')
            if witness.actor_id!=owner or witness.skill is not skill:
                raise ValueError('Drowned Man\u2019s Face requires caster Willpower opposed by target Endurance')
        if type(self.opposed) is not OpposedTestRequest or type(self.opposed.tie_break) is not TieBreak:
            raise TypeError('Drowned Man\u2019s Face requires its actual typed Opposed Test and tie source')
        if not _same(self.opposed,replace(self.opposed)) or not _same(self.opposed.tie_break,replace(self.opposed.tie_break)):
            raise ValueError('Drowned Man\u2019s Face changed its prepared Opposed Test')
        if (self.opposed.initiator!=self.willpower.test or self.opposed.opponent!=self.endurance.test
                or self.willpower.test.id==self.endurance.test.id):
            raise ValueError('Drowned Man\u2019s Face replaced or aliased an actual prepared opposing Test')
        _conditions(self.target_conditions)


@dataclass(frozen=True,slots=True)
class DrownedManPrayerResult:
    source:DrownedManPrayerRequest
    opposed:OpposedTestResult
    successful:bool=field(init=False)
    deadline:PrayerTurnDeadline|None=field(init=False)
    stagger_request:StaggerRequest|None=field(init=False)

    def __post_init__(self):
        if type(self.source) is not DrownedManPrayerRequest or not _same(self.source,replace(self.source)):
            raise TypeError('Drowned Man\u2019s Face completion requires its complete paid/prepared source')
        if type(self.opposed) is not OpposedTestResult:
            raise TypeError('Drowned Man\u2019s Face completion requires the actual Opposed Test result')
        PrayerTestResult(self.source.willpower,self.opposed.initiator)
        PrayerTestResult(self.source.endurance,self.opposed.opponent)
        expected=complete_opposed_test(self.source.opposed,self.opposed.initiator,self.opposed.opponent)
        if not _same(self.opposed,expected):raise ValueError('Drowned Man\u2019s Face changed actual opposed arithmetic or tie outcome')
        successful=self.opposed.winner is OpposedSide.INITIATOR
        deadline=stagger=None
        if successful:
            deadline=PrayerTurnDeadline(self.source.source,self.source.target_id)
            activation=self.source.source.activation
            stagger=StaggerRequest(activation.instance_id+':drowned:stagger',self.source.target_conditions,
                False,self.source.target_id in self.source.source.activation_battlefield.spatial.gave_ground_entity_ids)
        object.__setattr__(self,'successful',successful)
        object.__setattr__(self,'deadline',deadline)
        object.__setattr__(self,'stagger_request',stagger)


def drowned_man_give_ground_prohibited(result:DrownedManPrayerResult,deadline:PrayerTurnDeadline)->bool:
    if type(result) is not DrownedManPrayerResult or not _same(result,replace(result)):
        raise ValueError('Drowned Man\u2019s Face requires its canonical actual opposed outcome')
    validate_prayer_turn_deadline(deadline)
    if result.deadline is None:raise ValueError('a failed Drowned Man\u2019s Face has no timed effect')
    _same_deadline_origin(result.deadline,deadline)
    return deadline.source.active and not deadline.expired


def _same_deadline_origin(initial,current):
    if (initial.subject_id!=current.subject_id or initial.source.payment!=current.source.payment
            or initial.source.activation_battlefield!=current.source.activation_battlefield
            or initial.source.observance.source!=current.source.observance.source
            or current.source.observance.entries[:len(initial.source.observance.entries)]!=initial.source.observance.entries):
        raise ValueError('Prayer condition deadline replaced its actual paid effect or current Faith history')


@dataclass(frozen=True,slots=True)
class BlazingSunRequest:
    source:PaidPrayerEffectSource
    affected_conditions:tuple[tuple[str,ConditionState],...]
    excluded_dead_actor_ids:tuple[str,...]=field(default=(),kw_only=True)
    excluded_peace_actor_ids:tuple[str,...]=field(default=(),kw_only=True)

    def __post_init__(self):
        _paid(self.source,PrayerId.BLAZING_SUN)
        actor=self.source.activation.actor_id
        if self.source.activation.target_ids!=(actor,):raise ValueError('Blazing Sun anchors its actual praying owner')
        field=self.source.activation_battlefield
        zone=field.spatial.placement_for(actor).zone_id
        # Spatial placements can also be physical objects (for example the
        # fastener opened by An Invitation). Only the actual encounter creature
        # roster proves a target here; a future insertion owner admits summons.
        creatures={row.entity_id for row in self.source.payment.round_state.participants}
        excluded=self.excluded_dead_actor_ids
        placed={row.entity_id for row in field.spatial.placements}
        if (type(excluded) is not tuple or any(type(value) is not str or not value.strip() for value in excluded)
                or len(set(excluded))!=len(excluded) or not set(excluded)<=creatures&placed or actor in excluded):
            raise ValueError('Blazing Sun dead exclusions require distinct actual participants other than its living owner')
        peace=self.excluded_peace_actor_ids
        if (type(peace) is not tuple or len(set(peace))!=len(peace) or actor in peace
                or set(peace)&set(excluded) or not set(peace)<=creatures&placed
                or any(type(value) is not str or not value.strip() for value in peace)):
            raise ValueError('Blazing Sun peace exclusions require actual distinct protected creatures')
        expected=tuple(row.entity_id for row in field.spatial.placements
            if row.entity_id in creatures and row.entity_id not in (*excluded,*peace)
            and row.entity_id!=actor and row.zone_id==zone)
        if type(self.affected_conditions) is not tuple:
            raise TypeError('Blazing Sun retains all actual immutable affected Condition sources')
        for pair in self.affected_conditions:
            if type(pair) is not tuple or len(pair)!=2:raise TypeError('Blazing Sun requires actual actor/Condition source pairs')
            _conditions(pair[1])
        if tuple(pair[0] for pair in self.affected_conditions)!=expected:
            raise ValueError('Blazing Sun affects every other actual creature in its Zone, including allies')


@dataclass(frozen=True,slots=True)
class BlazingSunResult:
    source:BlazingSunRequest
    deadline:PrayerTurnDeadline=field(init=False)
    applications:tuple[ConditionApplicationRequest,...]=field(init=False)

    def __post_init__(self):
        if type(self.source) is not BlazingSunRequest or not _same(self.source,replace(self.source)):
            raise TypeError('Blazing Sun requires its complete actual paid/Condition source')
        prayer=self.source.source
        deadline=PrayerTurnDeadline(prayer,prayer.activation.actor_id)
        applications=tuple(ConditionApplicationRequest(prayer.activation.instance_id+':blinded:'+str(len(actor))+':'+actor,
            conditions,Condition.BLINDED,prayer_definition(PrayerId.BLAZING_SUN).rule_id)
            for actor,conditions in self.source.affected_conditions)
        object.__setattr__(self,'deadline',deadline)
        object.__setattr__(self,'applications',applications)


def blazing_sun_effect_active(result:BlazingSunResult,deadline:PrayerTurnDeadline)->bool:
    if type(result) is not BlazingSunResult or not _same(result,replace(result)):
        raise ValueError('Blazing Sun requires its canonical actual condition preparations')
    validate_prayer_turn_deadline(deadline)
    _same_deadline_origin(result.deadline,deadline)
    # The light has already physically blinded its recipients. A subsequent
    # loss of Faith benefits cannot undo that completed flash.
    return not deadline.expired

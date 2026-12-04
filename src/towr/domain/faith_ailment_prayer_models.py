"""Bitter Carthasis, PG1.4 VII149, accepted C40C.

Poison/disease instances have actual independent symptom sources. A concrete
GM Complication decision is retained: PG108 supplies no universal probability
and a nine is not a Complication. Transferred symptoms are not a new disease.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourTestPurpose,faith_favour_test
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source,paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import DiceModifier,Skill
from towr.domain.minion_defeat_models import NpcDefeatDisposition


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty identifier')


class FaithAilmentKind(str,Enum):
    POISON='poison'
    DISEASE='disease'


@dataclass(frozen=True,slots=True)
class FaithAilmentPenalty:
    skill:Skill
    amount:int

    def __post_init__(self):
        if type(self.skill) is not Skill or type(self.amount) is not int or self.amount>=0:
            raise TypeError('an ailment retains a typed Skill and its actual negative dice penalty')


@dataclass(frozen=True,slots=True)
class FaithAilment:
    id:str
    gm_confirmation_id:str
    kind:FaithAilmentKind
    conditions:frozenset[Condition]=frozenset()
    penalties:tuple[FaithAilmentPenalty,...]=()

    def __post_init__(self):
        _id(self.id,'ailment');_id(self.gm_confirmation_id,'ailment GM source')
        if type(self.kind) is not FaithAilmentKind:raise TypeError('an ailment retains its actual poison/disease kind')
        if type(self.conditions) is not frozenset or any(type(row) is not Condition for row in self.conditions):
            raise TypeError('ailment Conditions retain their exact immutable typed sources')
        if type(self.penalties) is not tuple or any(type(row) is not FaithAilmentPenalty for row in self.penalties):
            raise TypeError('ailment penalties retain their exact immutable typed sources')
        for row in self.penalties:replace(row)
        if len({row.skill for row in self.penalties})!=len(self.penalties):
            raise ValueError('one ailment states one actual penalty per Skill')


@dataclass(frozen=True,slots=True)
class FaithTransferredSymptoms:
    invocation_id:str
    ailment:FaithAilment

    def __post_init__(self):
        _id(self.invocation_id,'symptom transfer invocation')
        if type(self.ailment) is not FaithAilment or replace(self.ailment)!=self.ailment:
            raise TypeError('transferred symptoms retain the actual original ailment')


@dataclass(frozen=True,slots=True)
class FaithAilmentState:
    actor_id:str
    ailments:tuple[FaithAilment,...]=()
    transferred:tuple[FaithTransferredSymptoms,...]=()

    def __post_init__(self):
        _id(self.actor_id,'ailment actor')
        for name,kind in (('ailments',FaithAilment),('transferred',FaithTransferredSymptoms)):
            rows=getattr(self,name)
            if type(rows) is not tuple or any(type(row) is not kind or replace(row)!=row for row in rows):
                raise TypeError('ailment state retains exact canonical typed symptom sources')
        if len({row.id for row in self.ailments})!=len(self.ailments):raise ValueError('actual ailments cannot alias')
        keys=tuple((row.invocation_id,row.ailment.id) for row in self.transferred)
        if len(set(keys))!=len(keys):raise ValueError('one Prayer cannot transfer the same symptom twice')

    @property
    def symptom_sources(self):return (*self.ailments,*(row.ailment for row in self.transferred))

    @property
    def conditions(self):
        return frozenset(condition for row in self.symptom_sources for condition in row.conditions)

    def test_modifiers(self,skill:Skill)->tuple[DiceModifier,...]:
        if type(skill) is not Skill:raise TypeError('ailment modifiers apply to an actual typed Skill')
        if replace(self)!=self:raise ValueError('ailment source changed its current symptoms')
        values=[]
        for source in self.ailments:
            values.extend(DiceModifier('RULE-FAITH-003:ailment:'+source.id+':'+skill.value,row.amount)
                for row in source.penalties if row.skill is skill)
        for transfer in self.transferred:
            values.extend(DiceModifier('RULE-FAITH-003:bitter-carthasis:'+transfer.invocation_id+':'+transfer.ailment.id+':'+skill.value,row.amount)
                for row in transfer.ailment.penalties if row.skill is skill)
        return tuple(values)


@dataclass(frozen=True,slots=True)
class FaithPrayerComplication:
    gm_confirmation_id:str
    test_id:str
    occurs:bool

    def __post_init__(self):
        _id(self.gm_confirmation_id,'Complication GM source');_id(self.test_id,'Complication actual Test')
        if type(self.occurs) is not bool:raise TypeError('Complication requires its exact actual GM decision')


@dataclass(frozen=True,slots=True)
class FaithBitterTreatmentFacts:
    """GM-approved treatment context, without selecting the actor's tactic.

    The success-count mapping is a declared scenario ruling, never a random
    probability inferred from particular die faces or an extra roll.
    """
    id:str
    gm_confirmation_id:str
    actor_id:str
    target_id:str
    available_ailment_ids:tuple[str,...]
    complication_on_success_counts:tuple[int,...]
    priest_defeat_disposition:NpcDefeatDisposition|None=None

    def __post_init__(self):
        for value,label in ((self.id,'treatment'),(self.gm_confirmation_id,'treatment GM source'),
                (self.actor_id,'treatment priest'),(self.target_id,'treatment patient')):_id(value,label)
        if self.actor_id==self.target_id:raise ValueError('Bitter treatment touches another actual patient')
        if type(self.available_ailment_ids) is not tuple or not self.available_ailment_ids:
            raise TypeError('treatment retains actual available ailment identities')
        for value in self.available_ailment_ids:_id(value,'available ailment')
        if len(set(self.available_ailment_ids))!=len(self.available_ailment_ids):raise ValueError('available ailments cannot alias')
        if (type(self.complication_on_success_counts) is not tuple
                or any(type(value) is not int or value<0 for value in self.complication_on_success_counts)
                or len(set(self.complication_on_success_counts))!=len(self.complication_on_success_counts)):
            raise TypeError('treatment retains exact distinct nonnegative actual success-count outcomes')
        if self.priest_defeat_disposition is not None and type(self.priest_defeat_disposition) is not NpcDefeatDisposition:
            raise TypeError('Bitter treatment retains its explicit actual NPC self-harm disposition')

    def complication_for(self,test:PrayerTestResult)->FaithPrayerComplication:
        if type(test) is not PrayerTestResult or replace(test)!=test:
            raise TypeError('GM treatment outcome retains its actual completed Endurance Test')
        if test.source.actor_id!=self.actor_id or test.source.skill is not Skill.ENDURANCE:
            raise ValueError('GM treatment cannot borrow another actor or Skill')
        return FaithPrayerComplication(self.gm_confirmation_id,test.source.test.id,
            test.test.effective_successes in self.complication_on_success_counts)


@dataclass(frozen=True,slots=True)
class BitterCarthasisResult:
    source:PaidPrayerEffectSource
    touch_confirmation_id:str
    patient:FaithAilmentState
    priest:FaithAilmentState
    selected_ids:tuple[str,...]
    test:PrayerTestResult
    complication:FaithPrayerComplication
    period_id:str=field(kw_only=True)
    after_patient:FaithAilmentState=field(init=False)
    after_priest:FaithAilmentState=field(init=False)
    cured_ids:tuple[str,...]=field(init=False)

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        _id(self.touch_confirmation_id,'actual touching GM confirmation')
        _id(self.period_id,'actual ailment period')
        activation=self.source.activation
        if activation.prayer_id is not PrayerId.BITTER_CARTHASIS or not self.source.active:
            raise ValueError('Bitter Carthasis requires its real currently effective paid Prayer')
        for value in (self.patient,self.priest):
            if type(value) is not FaithAilmentState or replace(value)!=value:raise TypeError('Prayer requires actual canonical ailment bodies')
        if self.priest.actor_id!=activation.actor_id or self.patient.actor_id==self.priest.actor_id or activation.target_ids!=(self.patient.actor_id,):
            raise ValueError('Bitter Carthasis touches another chosen actual patient')
        if battlefield_range(self.source.activation_battlefield,self.priest.actor_id,self.patient.actor_id) is not RangedWeaponRange.CLOSE:
            raise ValueError('touching requires actual Close, not just a shared Zone')
        if type(self.selected_ids) is not tuple or not self.selected_ids:
            raise TypeError('Prayer selects actual ordered ailment identities before its Test')
        for value in self.selected_ids:_id(value,'selected ailment')
        if len(set(self.selected_ids))!=len(self.selected_ids):raise ValueError('Prayer cannot select an ailment twice')
        ailments={row.id:row for row in self.patient.ailments}
        if not set(self.selected_ids)<=ailments.keys():raise ValueError('Prayer cannot cure a missing ailment or mere transferred symptoms')
        if type(self.test) is not PrayerTestResult or replace(self.test)!=self.test:
            raise TypeError('Prayer retains the actual completed Endurance Test')
        prepared=self.test.source
        if (prepared.actor_id!=self.priest.actor_id or prepared.skill is not Skill.ENDURANCE
                or prepared.test.id!=activation.activation_action_id+':endurance'):
            raise ValueError('Bitter Carthasis cannot borrow another actor, Skill or Test')
        expected=faith_favour_test(self.source.observance.effective_favour_source,prepared.test,
            FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS,self.source.payment.source_request.actor_conditions)
        if expected!=prepared.test:raise ValueError('the actual healing Test must retain Shallya\u2019s Favour')
        if type(self.complication) is not FaithPrayerComplication or replace(self.complication)!=self.complication:
            raise TypeError('Prayer retains the actual GM Complication decision')
        if self.complication.test_id!=prepared.test.id:raise ValueError('Complication belongs to another Test')
        cured=self.selected_ids[:self.test.test.effective_successes]
        transfer=tuple(FaithTransferredSymptoms(activation.instance_id,ailments[value]) for value in self.selected_ids)
        object.__setattr__(self,'cured_ids',cured)
        object.__setattr__(self,'after_patient',replace(self.patient,ailments=tuple(row for row in self.patient.ailments if row.id not in cured)))
        object.__setattr__(self,'after_priest',replace(self.priest,transferred=(*self.priest.transferred,*transfer))
            if self.complication.occurs else self.priest)


@dataclass(frozen=True,slots=True)
class FaithAilmentHistory:
    initial:tuple[FaithAilmentState,...]
    events:tuple[object,...]=()
    current:tuple[FaithAilmentState,...]=field(init=False)

    def __post_init__(self):
        if type(self.initial) is not tuple or type(self.events) is not tuple:
            raise TypeError('ailment history retains exact immutable original bodies and transitions')
        for state in self.initial:
            if type(state) is not FaithAilmentState or replace(state)!=state:raise TypeError('ailment history retains complete original bodies')
        if len({row.actor_id for row in self.initial})!=len(self.initial):raise ValueError('ailment bodies cannot alias')
        current={row.actor_id:row for row in self.initial};seen=set();slots=set();period=None
        from towr.domain.ingestion_models import AilmentExposureResult
        for event in self.events:
            if type(event) not in (BitterCarthasisResult,FaithHealingBoundary,AilmentExposureResult) or replace(event)!=event:
                raise TypeError('ailment history retains exact actual cure/calendar receipts')
            if type(event) is AilmentExposureResult:
                if event.id in seen or event.exposure_id in seen:
                    raise ValueError('one exposure cannot acquire symptoms twice')
                previous=current.get(event.previous.actor_id,FaithAilmentState(event.previous.actor_id))
                if previous!=event.previous:raise ValueError('new symptoms cannot rewind or borrow another body')
                seen.update((event.id,event.exposure_id))
                current[event.previous.actor_id]=event.current
                continue
            if type(event) is FaithHealingBoundary:
                if event.id in seen or period is not None and period!=event.before_period_id:
                    raise ValueError('an ailment calendar cannot alias or rewind a boundary')
                seen.add(event.id);period=event.after_period_id
                if event.moment is FaithHealingMoment.DAWN:
                    current={actor:replace(body,transferred=()) for actor,body in current.items()}
                continue
            activation=event.source.activation
            if period is not None and event.period_id!=period:
                raise ValueError('an ailment cure cannot rewind its actual current calendar period')
            period=event.period_id
            action=(activation.actor_id,activation.battle_id,activation.activation_action_id)
            slot=paid_prayer_slot_key(event.source)
            if activation.instance_id in seen or action in seen or slot in slots:
                raise ValueError('an actual ailment cure cannot repeat under an alias')
            seen.update((activation.instance_id,action));slots.add(slot)
            if current.get(event.patient.actor_id)!=event.patient or current.get(event.priest.actor_id)!=event.priest:
                raise ValueError('a cure cannot rewind or borrow another body\u2019s ailments')
            current[event.patient.actor_id]=event.after_patient;current[event.priest.actor_id]=event.after_priest
        object.__setattr__(self,'current',tuple(current.values()))


def ailment_conditions_after(before:FaithAilmentState,after:FaithAilmentState,current:ConditionState,
        independent:frozenset[Condition])->ConditionState:
    """Preserve external causes when a cure or actual dawn removes symptoms."""
    if any(type(row) is not FaithAilmentState or replace(row)!=row for row in (before,after)):
        raise TypeError('ailment Conditions require canonical before/after bodies')
    if before.actor_id!=after.actor_id:raise ValueError('ailment Conditions cannot transfer ownership')
    if type(current) is not ConditionState or type(current.conditions) is not frozenset:
        raise TypeError('ailment Conditions retain their actual immutable state')
    if type(independent) is not frozenset or any(type(row) is not Condition for row in independent):
        raise TypeError('independent Condition causes must be exact typed immutable sources')
    conditions=(current.conditions-(before.conditions-after.conditions-independent))|after.conditions
    return current.replacing(conditions)

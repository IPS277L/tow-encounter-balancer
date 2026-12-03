"""One GM-selected Shallya Miracle recovery, PG1.4 VII149.

This pure owner heals the selected injuries and can restore explicitly lost
limbs. Native admission proves the living patient, paid offer, limb-side facts
and any functional recovery; it does not fabricate a Tears Prayer or Test.
"""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_healing_prayer_models import _body,_heal
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.faith_miracle_patient_models import MiraclePatientSource
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,WoundConditionEffect,WoundRestrictionEffect,
    WoundEffectDuration,WoundRestriction,WoundEntryId,WoundRecordOrigin,
)
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.wound_table import lookup_wound


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty identifier')


def _limbs(values,label):
    if type(values) is not tuple or any(type(value) is not MorrLimb for value in values):
        raise TypeError(label+' retains an exact immutable tuple of actual limbs')
    if len(set(values))!=len(values):raise ValueError(label+' cannot repeat a limb')


@dataclass(frozen=True,slots=True)
class MiracleBodyFunction:
    conscious:bool
    usable_hands:tuple[WeaponGrip,...]
    voluntary_actions_allowed:bool
    voluntary_movement_allowed:bool

    def __post_init__(self):
        if any(type(value) is not bool for value in
                (self.conscious,self.voluntary_actions_allowed,self.voluntary_movement_allowed)):
            raise TypeError('Miracle body function retains exact GM booleans')
        if (type(self.usable_hands) is not tuple or any(type(hand) is not WeaponGrip
                or hand not in (WeaponGrip.LEFT,WeaponGrip.RIGHT) for hand in self.usable_hands)):
            raise TypeError('Miracle body function names exact individual actual hands')
        if len(set(self.usable_hands))!=len(self.usable_hands):
            raise ValueError('Miracle body function cannot repeat a hand')
        if not self.conscious and (self.voluntary_actions_allowed or self.voluntary_movement_allowed):
            raise ValueError('an unconscious restored patient cannot act or move voluntarily')


@dataclass(frozen=True,slots=True)
class ShallyaMiracleRecovery:
    id:str
    target_id:str|None
    wound_sequences:tuple[int,...]
    profile_wounds:int
    regrown_limbs:tuple[MorrLimb,...]
    still_breathing_confirmed:bool
    body_recoverable_confirmed:bool
    body_function:MiracleBodyFunction|None=None
    patient_source:MiraclePatientSource|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _id(self.id,'Miracle recovery')
        if self.patient_source is None:
            _id(self.target_id,'Miracle patient')
        elif (self.target_id is not None or type(self.patient_source) is not MiraclePatientSource
                or not _same(self.patient_source,replace(self.patient_source))):
            raise ValueError('Miracle recovery selects one concrete patient or one canonical source reference')
        if (type(self.wound_sequences) is not tuple
                or any(type(sequence) is not int or sequence<1 for sequence in self.wound_sequences)):
            raise TypeError('Miracle recovery selects exact positive injury sequences')
        if len(set(self.wound_sequences))!=len(self.wound_sequences):
            raise ValueError('Miracle recovery cannot select an injury twice')
        if type(self.profile_wounds) is not int or self.profile_wounds<0:
            raise TypeError('Miracle profile recovery requires an exact nonnegative Wound count')
        if bool(self.wound_sequences)==(self.profile_wounds>0):
            raise ValueError('Miracle recovery selects actual Character injuries or a positive Profile Wound count')
        _limbs(self.regrown_limbs,'Miracle regrowth')
        if any(type(value) is not bool for value in (self.still_breathing_confirmed,self.body_recoverable_confirmed)):
            raise TypeError('Shallya Miracle requires exact living/recoverable GM confirmations')
        if not self.still_breathing_confirmed or not self.body_recoverable_confirmed:
            raise ValueError('Shallya Miracle requires a still-breathing patient and recoverable body')
        if self.body_function is not None:
            if type(self.body_function) is not MiracleBodyFunction or not _same(self.body_function,replace(self.body_function)):
                raise TypeError('Miracle recovery retains its full exact body-function outcome')
        if self.regrown_limbs and self.body_function is None:
            raise ValueError('Miracle regrowth requires its explicit actual body-function outcome')


_ARMS=frozenset((MorrLimb.LEFT_ARM,MorrLimb.RIGHT_ARM))
_TERMINAL=frozenset((WoundEntryId.APPALLING_STRIKE,WoundEntryId.BISECTION,
    WoundEntryId.PIERCED_HEART,WoundEntryId.DECAPITATION))
_TERMINAL_LIMBS=frozenset((WoundEntryId.APPALLING_STRIKE,WoundEntryId.BISECTION))


def _injury(injury):
    if type(injury) not in (CharacterInjuryState,ProfileInjuryState):
        raise TypeError('Miracle recovery retains its actual Character or Profile injury')
    if (type(injury.conditions) is not ConditionState or type(injury.conditions.conditions) is not frozenset
            or any(type(condition) is not Condition for condition in injury.conditions.conditions)):
        raise TypeError('Miracle recovery retains exact immutable actual Conditions')
    if type(injury) is CharacterInjuryState:
        _body(injury)
        if type(injury.dead) is not bool:raise TypeError('Miracle patient death requires an exact boolean')
        for wound in injury.wounds:
            if (type(wound.sequence) is not int or type(wound.table_total) is not int
                    or type(wound.entry_id) is not WoundEntryId or type(wound.origin) is not WoundRecordOrigin
                    or type(wound.roll_values) is not tuple or any(type(die) is not int for die in wound.roll_values)
                    or any(type(value) is not bool for value in (wound.treated,wound.effect_resolved,wound.healed))):
                raise TypeError('Miracle recovery retains exact actual Wound records')
            if lookup_wound(wound.table_total).id is not wound.entry_id:
                raise ValueError('Miracle injury differs from its actual Wounds Table source')
        for effect in injury.active_wound_effects:
            if (type(effect.wound_sequence) is not int or type(effect.duration) is not WoundEffectDuration
                    or type(effect) is WoundConditionEffect and type(effect.condition) is not Condition
                    or type(effect) is WoundRestrictionEffect and type(effect.restriction) is not WoundRestriction):
                raise TypeError('Miracle recovery retains exact typed actual injury effects')
        if len(set(injury.active_wound_effects))!=len(injury.active_wound_effects):
            raise ValueError('Miracle recovery cannot alias an actual injury effect')
    elif (any(type(value) is not int for value in (injury.wounds,injury.wound_limit))
            or type(injury.defeated) is not bool):
        raise TypeError('Miracle Profile injury retains exact Wound counters and defeat state')
    if not _same(injury,replace(injury)):
        raise ValueError('Miracle recovery changed its canonical actual injury source')


def _restriction(injury,sequence,restriction):
    return any(type(effect) is WoundRestrictionEffect and effect.wound_sequence==sequence
        and effect.restriction is restriction and effect.duration is WoundEffectDuration.PERMANENT
        for effect in injury.active_wound_effects)


def _sources(injury,lost_limbs,limb_sources):
    _limbs(lost_limbs,'Miracle actual missing limbs')
    if type(limb_sources) is not tuple:
        raise TypeError('Miracle missing limbs retain an exact immutable injury/side mapping')
    for pair in limb_sources:
        if (type(pair) is not tuple or len(pair)!=2 or type(pair[0]) is not int or pair[0]<1
                or type(pair[1]) is not MorrLimb):
            raise TypeError('Miracle limb source pairs retain an exact positive injury and actual side')
    if len({limb for _,limb in limb_sources})!=len(limb_sources):
        raise ValueError('one missing limb cannot be aliased to multiple injury sources')
    if limb_sources and set(lost_limbs)!={limb for _,limb in limb_sources}:
        raise ValueError('Miracle missing limbs differ from their complete actual injury/side mapping')
    if type(injury) is not CharacterInjuryState:
        if lost_limbs or limb_sources:raise ValueError('Profile Wound counters cannot invent Character limb injuries')
        return
    for sequence,limb in limb_sources:
        if sequence>len(injury.wounds):raise ValueError('Miracle limb source lacks its actual injury')
        wound=injury.wounds[sequence-1]
        restriction=WoundRestriction.ARM_LOST if limb in _ARMS else WoundRestriction.LEG_LOST
        expected=WoundEntryId.SEVERED_ARM if limb in _ARMS else WoundEntryId.SEVERED_LEG
        if wound.entry_id is expected:
            if sum(other==sequence for other,_ in limb_sources)!=1:
                raise ValueError('one ordinary severed-limb injury cannot supply multiple missing limbs')
            if not _restriction(injury,sequence,restriction):
                raise ValueError('Miracle limb source lacks its actual permanent loss effect')
        elif wound.entry_id not in _TERMINAL_LIMBS:
            raise ValueError('Miracle missing limb belongs to another kind of injury')


def _repair_miracle_body(injury,wound_sequences,profile_wounds,regrown_limbs,body_function,
        independent_conditions,lost_limbs,limb_sources,*,require_change=True,
        profile_wound_conditions:frozenset[Condition]=frozenset()):
    """Shared selected physical repair; the caller owns deity and life admission."""
    _injury(injury)
    if (type(independent_conditions) is not frozenset
            or any(type(condition) is not Condition for condition in independent_conditions)):
        raise TypeError('Miracle healing preserves exact immutable independent Conditions')
    if not independent_conditions<=injury.conditions.conditions:
        raise ValueError('Miracle independent Conditions must belong to the actual preceding body')
    if (type(profile_wound_conditions) is not frozenset
            or any(type(condition) is not Condition for condition in profile_wound_conditions)):
        raise TypeError('Profile wound Conditions retain an exact immutable source snapshot')
    if profile_wound_conditions:
        if type(injury) is not ProfileInjuryState:
            raise ValueError('Character injuries cannot borrow a Profile wound Condition source')
        if (profile_wound_conditions!=frozenset((Condition.DRAINED,)) or injury.wounds<1
                or not profile_wound_conditions<=injury.conditions.conditions):
            raise ValueError('Profile wound Conditions require current numeric Wounds and their actual Drained')
    _sources(injury,lost_limbs,limb_sources)
    if type(injury) is ProfileInjuryState:
        if wound_sequences or regrown_limbs or profile_wounds<0 or require_change and profile_wounds<1:
            raise ValueError('Profile Miracle healing requires its own positive numeric Wounds')
        if injury.defeat_cause is not None:
            raise ValueError('numeric Profile recovery cannot erase an independent printed defeat cause')
        if profile_wounds>injury.wounds:
            raise ValueError('Profile Miracle healing cannot exceed the actual current Wounds')
        remaining=injury.wounds-profile_wounds
        conditions=injury.conditions
        if remaining==0:
            for condition in profile_wound_conditions-independent_conditions:
                conditions=conditions.without_condition(condition)
        return replace(injury,wounds=remaining,defeated=remaining>=injury.wound_limit,conditions=conditions)
    if profile_wounds or require_change and not wound_sequences:
        raise ValueError('Character Miracle healing requires its own selected table injuries')
    if any(sequence>len(injury.wounds) for sequence in wound_sequences):
        raise ValueError('Miracle healing cannot select an absent injury')
    if (any(injury.wounds[sequence-1].entry_id in _TERMINAL for sequence in wound_sequences)
            and body_function is None):
        raise ValueError('terminal Miracle recovery requires its explicit actual body-function outcome')
    if not set(regrown_limbs)<=set(lost_limbs):
        raise ValueError('Miracle cannot regrow an absent or already restored limb')
    mapping={limb:sequence for sequence,limb in limb_sources}
    if any(limb not in mapping or mapping[limb] not in wound_sequences for limb in regrown_limbs):
        raise ValueError('Miracle regrowth needs each actual missing limb mapped to a selected injury')
    restored_sequences={mapping[limb] for limb in regrown_limbs}
    after=injury
    for sequence in wound_sequences:
        wound=injury.wounds[sequence-1]
        if wound.healed:
            if sequence not in restored_sequences or not any(_restriction(injury,sequence,restriction)
                    for restriction in (WoundRestriction.ARM_LOST,WoundRestriction.LEG_LOST)) and wound.entry_id not in _TERMINAL_LIMBS:
                raise ValueError('an already healed injury needs a real selected permanent-loss regrowth')
        else:after=_heal(after,sequence,independent_conditions)
    removable={}
    for limb in regrown_limbs:
        sequence=mapping[limb]
        restrictions=removable.setdefault(sequence,set())
        restrictions.add(WoundRestriction.ARM_LOST if limb in _ARMS else WoundRestriction.LEG_LOST)
        if limb not in _ARMS:restrictions.add(WoundRestriction.SPEED_IS_SLOW)
    after=replace(after,active_wound_effects=tuple(effect for effect in after.active_wound_effects
        if not (type(effect) is WoundRestrictionEffect and effect.duration is WoundEffectDuration.PERMANENT
            and effect.restriction in removable.get(effect.wound_sequence,()))))
    if body_function is not None:
        remaining=set(lost_limbs)-set(regrown_limbs)
        if (WeaponGrip.LEFT in body_function.usable_hands and MorrLimb.LEFT_ARM in remaining
                or WeaponGrip.RIGHT in body_function.usable_hands and MorrLimb.RIGHT_ARM in remaining):
            raise ValueError('an unregrown missing arm cannot supply a restored usable hand')
    if require_change and _same(after,injury) and not regrown_limbs:
        raise ValueError('Miracle healing cannot replay an already completed or empty recovery')
    return after


def _values(spec,injury,independent_conditions,lost_limbs,limb_sources,profile_wound_conditions):
    if type(spec) is not ShallyaMiracleRecovery or not _same(spec,replace(spec)):
        raise TypeError('Miracle healing requires its full exact immutable GM recovery source')
    if spec.patient_source is not None:
        raise ValueError('Miracle healing needs its resolved actual patient, not an unbound source permission')
    if type(injury) is CharacterInjuryState and injury.dead:
        raise ValueError('Shallya Miracle cannot restore a dead patient to life')
    return _repair_miracle_body(injury,spec.wound_sequences,spec.profile_wounds,spec.regrown_limbs,
        spec.body_function,independent_conditions,lost_limbs,limb_sources,
        profile_wound_conditions=profile_wound_conditions)


@dataclass(frozen=True,slots=True)
class MiracleHealingTransition:
    spec:ShallyaMiracleRecovery
    before:CharacterInjuryState|ProfileInjuryState
    after:CharacterInjuryState|ProfileInjuryState
    independent_conditions:frozenset[Condition]
    lost_limbs:tuple[MorrLimb,...]
    limb_sources:tuple[tuple[int,MorrLimb],...]=()
    profile_wound_conditions:frozenset[Condition]=field(default=frozenset(),kw_only=True)

    def __post_init__(self):
        expected=_values(self.spec,self.before,self.independent_conditions,self.lost_limbs,self.limb_sources,
            self.profile_wound_conditions)
        _injury(self.after)
        if not _same(self.after,expected):
            raise ValueError('Miracle healing result differs from its full actual recovery and preceding injury')


def resolve_shallya_miracle_recovery(spec,injury,independent_conditions:frozenset[Condition],
        lost_limbs:tuple[MorrLimb,...]=(),*,limb_sources:tuple[tuple[int,MorrLimb],...]=(),
        profile_wound_conditions:frozenset[Condition]=frozenset())->MiracleHealingTransition:
    after=_values(spec,injury,independent_conditions,lost_limbs,limb_sources,profile_wound_conditions)
    return MiracleHealingTransition(spec,injury,after,independent_conditions,lost_limbs,limb_sources,
        profile_wound_conditions=profile_wound_conditions)

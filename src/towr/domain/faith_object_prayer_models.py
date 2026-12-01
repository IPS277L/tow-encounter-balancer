"""Actual fasteners and deception findings, PG1.4 VII146–147.

These are concrete paid Prayer transitions, not instructions interpreted from
text. Scene owners supply existing GM-confirmed objects/findings; this module
does not create a lock, decide an unknown truth or open an entire battle gate.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import (
    PaidPrayerEffectSource,validate_paid_prayer_effect_source,paid_prayer_slot_key,
)


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


def _ids(values,label):
    if type(values) is not tuple:raise TypeError(label+' requires an exact immutable tuple')
    for value in values:_id(value,label)
    if len(set(values))!=len(values):raise ValueError(label+' cannot repeat identifiers')


def _prayer(source,prayer):
    validate_paid_prayer_effect_source(source)
    if source.activation.prayer_id is not prayer:
        raise ValueError('the concrete effect requires its own actually paid Prayer')
    if not source.active:
        raise ValueError('a new Prayer effect requires currently observed Strictures')


class FaithFastenerKind(str,Enum):
    KNOT='knot'
    LOCK='lock'
    LATCH='latch'


@dataclass(frozen=True,slots=True)
class FaithFastenerState:
    id:str
    zone_id:str
    gm_confirmation_id:str
    kind:FaithFastenerKind
    secured:bool
    magical_ward_ids:tuple[str,...]=()

    def __post_init__(self):
        for name in ('id','zone_id','gm_confirmation_id'):_id(getattr(self,name),'fastener '+name)
        if type(self.kind) is not FaithFastenerKind:
            raise TypeError('a Prayer fastener requires its exact physical kind')
        if type(self.secured) is not bool:
            raise TypeError('a fastener requires its actual exact secured state')
        _ids(self.magical_ward_ids,'independent magical ward')


@dataclass(frozen=True,slots=True)
class FaithFastenerOpening:
    source:PaidPrayerEffectSource
    before:FaithFastenerState
    after:FaithFastenerState=field(init=False)

    def __post_init__(self):
        _prayer(self.source,PrayerId.AN_INVITATION)
        if type(self.before) is not FaithFastenerState or replace(self.before)!=self.before:
            raise TypeError('An Invitation retains its actual canonical fastener source')
        activation=self.source.activation
        if activation.target_ids!=(self.before.id,):
            raise ValueError('An Invitation opens the chosen actual knot, lock or latch')
        battlefield=self.source.activation_battlefield
        owner=battlefield.spatial.placement_for(activation.actor_id)
        if not battlefield.spatial.graph.contains(self.before.zone_id):
            raise ValueError('the fastener must exist in the actual activation scene')
        placed=next((row for row in battlefield.spatial.placements if row.entity_id==self.before.id),None)
        if placed is not None and placed.zone_id!=self.before.zone_id:
            raise ValueError('the fastener cannot replace its actual physical position')
        # Equal Zone is Short; a separately declared Close relation may cross
        # its edge. A neighbour Zone alone is Medium, never implicit Close.
        close=any(set(pair)=={activation.actor_id,self.before.id} for pair in battlefield.close_pairs)
        if owner.zone_id!=self.before.zone_id and not close:
            raise ValueError('An Invitation requires the actual fastener in Short Range')
        object.__setattr__(self,'after',replace(self.before,secured=False))


@dataclass(frozen=True,slots=True)
class FaithFastenerHistory:
    initial:FaithFastenerState
    openings:tuple[FaithFastenerOpening,...]=()
    current:FaithFastenerState=field(init=False)

    def __post_init__(self):
        if type(self.initial) is not FaithFastenerState or replace(self.initial)!=self.initial:
            raise TypeError('a fastener history requires its full actual initial object')
        if type(self.openings) is not tuple:
            raise TypeError('fastener history retains ordered immutable transitions')
        current=self.initial;seen=set();instances=set();slots=set();battle=None;previous_round=0
        for opening in self.openings:
            if type(opening) is not FaithFastenerOpening or replace(opening)!=opening:
                raise TypeError('a fastener history requires exact paid physical openings')
            invocation=opening.source.activation
            if battle is not None and invocation.battle_id!=battle:
                raise ValueError('one battle fastener history cannot mix battle sources')
            battle=invocation.battle_id
            identity=(invocation.actor_id,invocation.activation_action_id)
            slot=paid_prayer_slot_key(opening.source)
            if (identity in seen or invocation.instance_id in instances or slot in slots or opening.before!=current
                    or invocation.activation_round<previous_round):
                raise ValueError('a paid opening cannot repeat, alias or rewind its actual object')
            seen.add(identity);instances.add(invocation.instance_id);slots.add(slot)
            previous_round=invocation.activation_round;current=opening.after
        object.__setattr__(self,'current',current)


class FaithDeceptionKind(str,Enum):
    SPEECH='speech'
    WRITING='writing'
    ILLUSION='illusion'
    MIRACULOUS_TRICK='miraculous_trick'


@dataclass(frozen=True,slots=True)
class FaithDeceptionFact:
    id:str
    gm_confirmation_id:str
    kind:FaithDeceptionKind
    deceptive:bool
    nearby_actor_ids:tuple[str,...]

    def __post_init__(self):
        _id(self.id,'deception source');_id(self.gm_confirmation_id,'nearby deception GM confirmation')
        if type(self.kind) is not FaithDeceptionKind or type(self.deceptive) is not bool:
            raise TypeError('deception retains its exact kind and confirmed current fact')
        # PG147 prints no universal distance for "nearby". C33 supplies a
        # particular GM fact instead of equating it to Short or inventing LOS.
        _ids(self.nearby_actor_ids,'deception nearby actor')


@dataclass(frozen=True,slots=True)
class FaithTruthFinding:
    source:PaidPrayerEffectSource
    facts:tuple[FaithDeceptionFact,...]
    detected_ids:tuple[str,...]=field(init=False)

    def __post_init__(self):
        _prayer(self.source,PrayerId.TRUTH_WILL_OUT)
        actor=self.source.activation.actor_id
        if self.source.activation.target_ids!=(actor,):
            raise ValueError('Truth Will Out grants awareness to its praying owner')
        if type(self.facts) is not tuple:
            raise TypeError('a truth finding retains its actual immutable nearby facts')
        seen=set();actual={row.entity_id for row in self.source.activation_battlefield.spatial.placements}
        for fact in self.facts:
            if type(fact) is not FaithDeceptionFact or replace(fact)!=fact:
                raise TypeError('a truth finding retains exact canonical GM deception facts')
            if fact.id in seen:raise ValueError('a truth finding cannot repeat a deception source')
            if not set(fact.nearby_actor_ids)<=actual:
                raise ValueError('nearby deception cannot borrow an absent participant')
            seen.add(fact.id)
        # Only the presence of deception is learned. No replacement text,
        # hidden true answer, actor intention or automatic ambush is granted.
        object.__setattr__(self,'detected_ids',tuple(fact.id for fact in self.facts
            if fact.deceptive and actor in fact.nearby_actor_ids))

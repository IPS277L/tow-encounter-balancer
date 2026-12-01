"""Explicit C38 GM anatomy, PG1.4 Wounds Table191, V121 and VII145.

Stay Morr's Hand prevents death, not the actual injury. These facts record the
GM's predetermined physical outcome; they do not roll, heal, spend an action,
invent numbered penalties or by themselves bind a native battle transition.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from enum import Enum

from towr.domain.injury_models import WoundEntryId, WoundRecord, WoundRecordOrigin
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.wound_table import lookup_wound

if TYPE_CHECKING:
    from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt,ShallyaDeferredHealing


class MorrLimb(str, Enum):
    LEFT_ARM = 'left_arm'
    RIGHT_ARM = 'right_arm'
    LEFT_LEG = 'left_leg'
    RIGHT_LEG = 'right_leg'


class MorrTorsoOutcome(str, Enum):
    NONE = 'none'
    BISECTED = 'bisected'
    CRUSHED_BONES = 'crushed_bones'
    CHEST_RUINED = 'chest_ruined'


def _identifier(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


def _limbs(values, label):
    if type(values) is not tuple or any(type(value) is not MorrLimb for value in values):
        raise TypeError(label+' requires an exact tuple of typed limbs')
    if len(set(values)) != len(values):
        raise ValueError(label+' cannot repeat the same actual limb')


@dataclass(frozen=True, slots=True)
class MorrTerminalWoundFacts:
    id: str
    gm_confirmation_id: str
    target_id: str
    entry_id: WoundEntryId
    crushed_limbs: tuple[MorrLimb, ...]
    severed_limbs: tuple[MorrLimb, ...]
    torso: MorrTorsoOutcome
    conscious: bool
    usable_hands: tuple[WeaponGrip, ...]
    voluntary_actions_allowed: bool
    voluntary_movement_allowed: bool
    body_destroyed: bool

    def __post_init__(self):
        for value,label in ((self.id,'terminal Wound facts'),
                (self.gm_confirmation_id,'terminal Wound GM confirmation'),(self.target_id,'terminal Wound target')):
            _identifier(value,label)
        if type(self.entry_id) is not WoundEntryId or self.entry_id not in (
                WoundEntryId.APPALLING_STRIKE,WoundEntryId.BISECTION,
                WoundEntryId.PIERCED_HEART,WoundEntryId.DECAPITATION):
            raise ValueError('terminal Wound facts describe only actual Wounds24–27+')
        _limbs(self.crushed_limbs,'crushed limbs');_limbs(self.severed_limbs,'severed limbs')
        if set(self.crushed_limbs)&set(self.severed_limbs):
            raise ValueError('one limb cannot be both crushed and severed in the same declared outcome')
        if type(self.torso) is not MorrTorsoOutcome:
            raise TypeError('terminal Wound torso requires its exact typed GM outcome')
        for value in (self.conscious,self.voluntary_actions_allowed,self.voluntary_movement_allowed,self.body_destroyed):
            if type(value) is not bool:
                raise TypeError('terminal Wound functional facts require exact booleans')
        if not self.conscious and (self.voluntary_actions_allowed or self.voluntary_movement_allowed):
            raise ValueError('an unconscious subject cannot undertake voluntary actions or movement')
        if (type(self.usable_hands) is not tuple
                or any(type(hand) is not WeaponGrip or hand not in (WeaponGrip.LEFT,WeaponGrip.RIGHT)
                    for hand in self.usable_hands)):
            raise TypeError('terminal Wound usable hands require an exact tuple of individual hands')
        if len(set(self.usable_hands)) != len(self.usable_hands):
            raise ValueError('terminal Wound usable hands cannot repeat a hand')
        damaged=set(self.crushed_limbs)|set(self.severed_limbs)
        if (WeaponGrip.LEFT in self.usable_hands and MorrLimb.LEFT_ARM in damaged
                or WeaponGrip.RIGHT in self.usable_hands and MorrLimb.RIGHT_ARM in damaged):
            raise ValueError('a crushed or severed arm cannot supply a usable hand')
        if self.entry_id is WoundEntryId.APPALLING_STRIKE:
            if len(self.crushed_limbs)!=1 or not self.severed_limbs or self.torso is not MorrTorsoOutcome.NONE:
                raise ValueError('Appalling Strike retains one crushed limb and at least one other severed limb')
        elif self.entry_id is WoundEntryId.BISECTION:
            if self.torso not in (MorrTorsoOutcome.BISECTED,MorrTorsoOutcome.CRUSHED_BONES):
                raise ValueError('Bisection requires the explicitly selected physical outcome')
        elif self.entry_id is WoundEntryId.PIERCED_HEART:
            if self.torso is not MorrTorsoOutcome.CHEST_RUINED or damaged:
                raise ValueError('Pierced Heart retains the ruined chest without additional limb claims')
        elif self.torso is not MorrTorsoOutcome.NONE or damaged:
            raise ValueError('Decapitation retains the severed head without additional limb claims')
        if self.body_destroyed:
            if self.entry_id is not WoundEntryId.BISECTION or self.torso is not MorrTorsoOutcome.CRUSHED_BONES:
                raise ValueError('body destruction requires the explicit crushed-bones GM outcome')
            if self.conscious or self.usable_hands or self.voluntary_actions_allowed or self.voluntary_movement_allowed:
                raise ValueError('a destroyed body cannot supply consciousness, hands or voluntary activity')

    @property
    def head_severed(self):
        return self.entry_id is WoundEntryId.DECAPITATION

    def matches_wound(self, wound: WoundRecord) -> bool:
        """Match an actual canonical record and its table range, without RNG.

        Matching an entry does not prove the target or transition: the native
        owner must bind these GM facts to its complete injury receipt as well.
        """
        replace(self)
        if type(wound) is not WoundRecord:
            raise TypeError('terminal Wound matching requires its actual typed WoundRecord')
        if (type(wound.sequence) is not int or type(wound.table_total) is not int
                or type(wound.entry_id) is not WoundEntryId or type(wound.origin) is not WoundRecordOrigin
                or type(wound.roll_values) is not tuple
                or any(type(die) is not int for die in wound.roll_values)
                or any(type(value) is not bool for value in (wound.treated,wound.effect_resolved,wound.healed))):
            raise TypeError('terminal Wound matching retains exact record counters, dice, origin and flags')
        replace(wound)
        if lookup_wound(wound.table_total).id is not wound.entry_id:
            raise ValueError('terminal Wound record entry conflicts with its actual table total')
        return wound.entry_id is self.entry_id


@dataclass(frozen=True,slots=True)
class FaithTerminalRestorationOutcome:
    """Predetermined C41 GM function after healing a specific table outcome.

    This is input, not proof that healing has happened. Native execution binds
    it to the actual injury and paid Prayer before applying it.
    """
    id:str
    gm_confirmation_id:str
    target_id:str
    entry_id:WoundEntryId
    conscious:bool
    usable_hands:tuple[WeaponGrip,...]
    voluntary_actions_allowed:bool
    voluntary_movement_allowed:bool

    def __post_init__(self):
        for value,label in ((self.id,'restoration outcome'),(self.gm_confirmation_id,'restoration GM source'),
                (self.target_id,'restoration target')):_identifier(value,label)
        if type(self.entry_id) is not WoundEntryId or self.entry_id not in (
                WoundEntryId.APPALLING_STRIKE,WoundEntryId.BISECTION,
                WoundEntryId.PIERCED_HEART,WoundEntryId.DECAPITATION):
            raise ValueError('restoration outcome describes only terminal Wounds24–27+')
        for value in (self.conscious,self.voluntary_actions_allowed,self.voluntary_movement_allowed):
            if type(value) is not bool:raise TypeError('restored body function requires exact GM booleans')
        if not self.conscious and (self.voluntary_actions_allowed or self.voluntary_movement_allowed):
            raise ValueError('an unconscious restored body cannot act or move voluntarily')
        if type(self.usable_hands) is not tuple or any(type(hand) is not WeaponGrip
                or hand not in (WeaponGrip.LEFT,WeaponGrip.RIGHT) for hand in self.usable_hands):
            raise TypeError('restored hands are exact individual actual hands')
        if len(set(self.usable_hands))!=len(self.usable_hands):raise ValueError('restored hands cannot repeat')


@dataclass(frozen=True,slots=True)
class MorrTerminalPrayerRestoration:
    """C41: actual healing plus explicit functional recovery, not new damage.

    Original anatomy remains immutable. Crushed/torn tissue can heal; severed
    arms/legs remain absent. No equipment, action or Morr contact is restored.
    """
    original_facts:MorrTerminalWoundFacts
    healing:ShallyaTearsAttempt|ShallyaDeferredHealing
    outcome:FaithTerminalRestorationOutcome

    def __post_init__(self):
        from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt,ShallyaDeferredHealing,ShallyaTearsOutcome
        if type(self.outcome) is not FaithTerminalRestorationOutcome or replace(self.outcome)!=self.outcome:
            raise TypeError('restoration requires its complete declared GM outcome')
        if type(self.original_facts) is not MorrTerminalWoundFacts or replace(self.original_facts)!=self.original_facts:
            raise TypeError('restoration retains its actual complete original C38 physical damage')
        if type(self.healing) not in (ShallyaTearsAttempt,ShallyaDeferredHealing) or replace(self.healing)!=self.healing:
            raise TypeError('restoration requires its actual successful completed Prayer healing')
        attempt=self.attempt
        if type(self.healing) is ShallyaTearsAttempt and self.healing.outcome is not ShallyaTearsOutcome.IMMEDIATE:
            raise ValueError('a future promise does not yet restore the terminal body')
        if attempt.target_id!=self.original_facts.target_id or self.original_facts.body_destroyed:
            raise ValueError('restoration cannot borrow a body or restore a destroyed corpse')
        if self.outcome.target_id!=attempt.target_id or self.outcome.entry_id is not self.original_facts.entry_id:
            raise ValueError('restoration outcome belongs to another target or Wound entry')
        if not self.original_facts.matches_wound(self.healing.after.wounds[attempt.wound_sequence-1]):
            raise ValueError('restoration belongs to another actual terminal injury')
        if not self.healing.after.wounds[attempt.wound_sequence-1].healed:
            raise ValueError('restoration requires actual healing, not merely treatment')
        if (WeaponGrip.LEFT in self.usable_hands and MorrLimb.LEFT_ARM in self.severed_limbs
                or WeaponGrip.RIGHT in self.usable_hands and MorrLimb.RIGHT_ARM in self.severed_limbs):
            raise ValueError('Shallya\u2019s Tears cannot return a severed arm as a usable hand')

    @property
    def id(self):return self.outcome.id
    @property
    def gm_confirmation_id(self):return self.outcome.gm_confirmation_id
    @property
    def conscious(self):return self.outcome.conscious
    @property
    def usable_hands(self):return self.outcome.usable_hands
    @property
    def voluntary_actions_allowed(self):return self.outcome.voluntary_actions_allowed
    @property
    def voluntary_movement_allowed(self):return self.outcome.voluntary_movement_allowed

    @property
    def attempt(self):
        from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt
        return self.healing if type(self.healing) is ShallyaTearsAttempt else self.healing.attempt
    @property
    def wound_sequence(self):return self.attempt.wound_sequence
    @property
    def target_id(self):return self.original_facts.target_id
    @property
    def entry_id(self):return self.original_facts.entry_id
    @property
    def severed_limbs(self):return self.original_facts.severed_limbs
    @property
    def crushed_limbs(self):return ()
    @property
    def torso(self):return MorrTorsoOutcome.NONE
    @property
    def body_destroyed(self):return False
    @property
    def head_severed(self):return False

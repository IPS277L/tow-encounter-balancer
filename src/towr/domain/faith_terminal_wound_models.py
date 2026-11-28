"""Explicit C38 GM anatomy, PG1.4 Wounds Table191, V121 and VII145.

Stay Morr's Hand prevents death, not the actual injury. These facts record the
GM's predetermined physical outcome; they do not roll, heal, spend an action,
invent numbered penalties or by themselves bind a native battle transition.
"""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.injury_models import WoundEntryId, WoundRecord, WoundRecordOrigin
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.wound_table import lookup_wound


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

"""Heard sounds and concrete Golden Voice uses, PG1.4 III76/88 and V116.

A perfect imitation reproduces sound. It does not grant knowledge, determine
a listener's belief, manufacture gear, or supply a numeric combat benefit.
"""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts, has_talent


GOLDEN_VOICE_RULE_ID = 'RULE-TALENT-002:golden-voice'


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Golden Voice retains exact nonempty source identifiers and descriptions')


class GoldenVoiceKind(str, Enum):
    IMITATE = 'imitate'
    PRACTISE_MUSIC = 'practise_music'


class GoldenVoiceCost(str, Enum):
    INCIDENTAL = 'incidental'
    IMPROVISE = 'improvise'


@dataclass(frozen=True, slots=True)
class HeardSound:
    id: str
    gm_confirmation_id: str
    description: str

    def __post_init__(self):
        for value in (self.id, self.gm_confirmation_id, self.description):
            _id(value)


@dataclass(frozen=True, slots=True)
class GoldenVoiceOpportunity:
    id: str
    gm_confirmation_id: str
    kind: GoldenVoiceKind
    cost: GoldenVoiceCost
    sound_id: str | None = None

    def __post_init__(self):
        _id(self.id)
        _id(self.gm_confirmation_id)
        if type(self.kind) is not GoldenVoiceKind or type(self.cost) is not GoldenVoiceCost:
            raise TypeError('Golden Voice requires its exact concrete use and GM-approved cost')
        if self.kind is GoldenVoiceKind.IMITATE:
            _id(self.sound_id)
        elif self.sound_id is not None:
            raise ValueError('Music practice cannot borrow an imitation sample')


@dataclass(frozen=True, slots=True)
class GoldenVoiceSource:
    gm_confirmation_id: str
    voice_available_confirmed: bool
    heard_sounds: tuple[HeardSound, ...] = ()
    opportunities: tuple[GoldenVoiceOpportunity, ...] = ()

    def __post_init__(self):
        _id(self.gm_confirmation_id)
        if type(self.voice_available_confirmed) is not bool:
            raise TypeError('voice availability retains its exact GM-confirmed boolean')
        for bank, kind in ((self.heard_sounds, HeardSound), (self.opportunities, GoldenVoiceOpportunity)):
            if type(bank) is not tuple or any(type(row) is not kind for row in bank):
                raise TypeError('Golden Voice retains exact immutable complete source tuples')
            for row in bank:
                replace(row)
            if len({row.id for row in bank}) != len(bank):
                raise ValueError('Golden Voice cannot repeat a heard sample or concrete opportunity identity')
        samples = {row.id for row in self.heard_sounds}
        if any(row.kind is GoldenVoiceKind.IMITATE and row.sound_id not in samples
                for row in self.opportunities):
            raise ValueError('perfect imitation requires its actual confirmed heard sound')


def validate_golden_voice_source(talents, owner_facts, voice):
    if voice is None:
        return
    if type(voice) is not GoldenVoiceSource:
        raise TypeError('Golden Voice retains its exact complete source')
    replace(voice)
    if not has_talent(talents, TalentId.GOLDEN_VOICE):
        raise ValueError('voice opportunities require the actual acquired Golden Voice Talent')
    if owner_facts is None:
        owner_facts = TalentOwnerFacts()
    if type(owner_facts) is not TalentOwnerFacts:
        raise TypeError('Golden Voice retains the actual initial Lore facts')
    replace(owner_facts)
    if any(row.kind is GoldenVoiceKind.PRACTISE_MUSIC for row in voice.opportunities):
        if not any(lore.id == 'music' and not lore.magic for lore in owner_facts.lores):
            raise ValueError('Golden Voice practice requires the actual Music Trade Lore')


@dataclass(frozen=True, slots=True)
class GoldenVoiceResult:
    opportunity_id: str
    reproduced_sound: HeardSound | None
    music_lore_practised: bool

    def __post_init__(self):
        _id(self.opportunity_id)
        if type(self.music_lore_practised) is not bool:
            raise TypeError('Music practice retains its exact actual outcome')
        if self.reproduced_sound is not None:
            if type(self.reproduced_sound) is not HeardSound:
                raise TypeError('imitation retains the exact heard sample')
            replace(self.reproduced_sound)
        if (self.reproduced_sound is not None) == self.music_lore_practised:
            raise ValueError('a Golden Voice use reproduces one sound or practises Music')


def use_golden_voice(source, opportunity):
    if type(source) is not GoldenVoiceSource or type(opportunity) is not GoldenVoiceOpportunity:
        raise TypeError('Golden Voice use retains its exact complete source and opportunity')
    replace(source)
    replace(opportunity)
    if not source.voice_available_confirmed or opportunity not in source.opportunities:
        raise ValueError('Golden Voice use requires its actual available voice and concrete GM opportunity')
    sound = next((row for row in source.heard_sounds if row.id == opportunity.sound_id), None)
    return GoldenVoiceResult(opportunity.id, sound, opportunity.kind is GoldenVoiceKind.PRACTISE_MUSIC)

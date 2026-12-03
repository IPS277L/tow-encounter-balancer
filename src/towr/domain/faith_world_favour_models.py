"""Concrete narrative Favour queries, PG1.4 VII140–147.

Queries return only the printed knowledge or permission, from real GM facts.
They grant no success, movement, faction change, immunity to all psychology,
new meal, resurrection or universal probability for an actual game.
"""
from dataclasses import dataclass,field
from enum import Enum

from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_miracle_patient_models import MiraclePatientSource
from towr.domain.faith_undead_prayer_models import FaithCorpseFact
from towr.domain.faith_world_models import world_id,world_ids,world_bool,world_int,world_source
from towr.domain.talent_models import DeityId


def _active(observance,actor,deity):
    world_source(observance,FaithObservanceLedger)
    world_id(actor,'actual narrative Favour actor')
    if observance.source.actor_id != actor:
        raise ValueError('narrative Favour cannot borrow another actor actual world facts')
    return observance.benefits_active and observance.source.access.deity is deity


def _identifiers(value,names):
    for name in names:world_id(getattr(value,name),name)


@dataclass(frozen=True,slots=True)
class RhyaMealFact:
    gm_confirmation_id:str
    actor_id:str
    meal_id:str
    modest_or_better:bool

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','meal_id'))
        world_bool(self.modest_or_better,'actual modest meal')


def rhya_meal_satisfies_day(observance,fact:RhyaMealFact)->bool:
    world_source(fact,RhyaMealFact)
    return _active(observance,fact.actor_id,DeityId.RHYA) and fact.modest_or_better


@dataclass(frozen=True,slots=True)
class RhyaWelcomeFact:
    gm_confirmation_id:str
    actor_id:str
    settlement_id:str
    most_welcoming_home_id:str
    companion_ids:tuple[str,...]=()

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','settlement_id','most_welcoming_home_id'))
        world_ids(self.companion_ids,'actual travelling companion')


def rhya_welcoming_home(observance,fact:RhyaWelcomeFact)->str|None:
    world_source(fact,RhyaWelcomeFact)
    return fact.most_welcoming_home_id if _active(observance,fact.actor_id,DeityId.RHYA) else None


@dataclass(frozen=True,slots=True)
class TaalFollowingFact:
    gm_confirmation_id:str
    actor_id:str
    in_wilderness:bool
    being_followed:bool

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id'))
        world_bool(self.in_wilderness,'actual wilderness');world_bool(self.being_followed,'actual following')


def taal_knows_followed(observance,fact:TaalFollowingFact)->bool|None:
    world_source(fact,TaalFollowingFact)
    return fact.being_followed if _active(observance,fact.actor_id,DeityId.TAAL) and fact.in_wilderness else None


@dataclass(frozen=True,slots=True)
class MorrMortalityFact:
    gm_confirmation_id:str
    actor_id:str
    person_id:str
    currently_speaking_with:bool
    close_to_death:bool

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','person_id'))
        world_bool(self.currently_speaking_with,'actual current conversation')
        world_bool(self.close_to_death,'GM actual near-death fact')


def morr_knows_near_death(observance,fact:MorrMortalityFact)->bool|None:
    world_source(fact,MorrMortalityFact)
    return fact.close_to_death if _active(observance,fact.actor_id,DeityId.MORR) and fact.currently_speaking_with else None


@dataclass(frozen=True,slots=True)
class MorrCorpseAgeFact:
    gm_confirmation_id:str
    actor_id:str
    corpse:FaithCorpseFact
    touching:bool
    actual_age_seconds:int

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id'))
        world_source(self.corpse,FaithCorpseFact)
        world_bool(self.touching,'actual corpse touch')
        world_int(self.actual_age_seconds,'actual elapsed time since death')


def morr_corpse_age(observance,fact:MorrCorpseAgeFact)->int|None:
    world_source(fact,MorrCorpseAgeFact)
    return fact.actual_age_seconds if _active(observance,fact.actor_id,DeityId.MORR) and fact.touching else None


class WorldPenaltyCause(str,Enum):
    COLD='cold'
    UNNERVED_BY_DEATH='unnerved_by_death'
    OTHER='other'


@dataclass(frozen=True,slots=True)
class WorldPenaltyFact:
    gm_confirmation_id:str
    actor_id:str
    source_id:str
    cause:WorldPenaltyCause

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','source_id'))
        if type(self.cause) is not WorldPenaltyCause:raise TypeError('world penalty retains its actual GM-classified cause')


def narrative_penalty_prevented(observance,fact:WorldPenaltyFact)->bool:
    world_source(fact,WorldPenaltyFact)
    if fact.cause is WorldPenaltyCause.COLD:return _active(observance,fact.actor_id,DeityId.ULRIC)
    if fact.cause is WorldPenaltyCause.UNNERVED_BY_DEATH:return _active(observance,fact.actor_id,DeityId.MORR)
    _active(observance,fact.actor_id,DeityId.MORR)
    return False


@dataclass(frozen=True,slots=True)
class WildWolfFact:
    gm_confirmation_id:str
    actor_id:str
    wolf_id:str
    actual_wild_wolf:bool

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','wolf_id'))
        world_bool(self.actual_wild_wolf,'actual wild wolf classification')


class WolfRecognition(str,Enum):
    FELLOW_HUNTER_AND_POTENTIAL_RIVAL='fellow_hunter_and_potential_rival'


def ulric_wolf_recognition(observance,fact:WildWolfFact)->WolfRecognition|None:
    world_source(fact,WildWolfFact)
    return WolfRecognition.FELLOW_HUNTER_AND_POTENTIAL_RIVAL if (
        _active(observance,fact.actor_id,DeityId.ULRIC) and fact.actual_wild_wolf) else None


@dataclass(frozen=True,slots=True)
class RanaldGamblingFact:
    gm_confirmation_id:str
    actor_id:str
    environment_id:str
    opportunity_id:str

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','environment_id','opportunity_id'))


def ranald_gambling_opportunity(observance,fact:RanaldGamblingFact)->str|None:
    world_source(fact,RanaldGamblingFact)
    return fact.opportunity_id if _active(observance,fact.actor_id,DeityId.RANALD) else None


@dataclass(frozen=True,slots=True)
class RanaldWitnessFact:
    gm_confirmation_id:str
    actor_id:str
    incident_id:str
    caught_in_nefarious_activity:bool
    witness_ids:tuple[str,...]

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','incident_id'))
        world_bool(self.caught_in_nefarious_activity,'actual witnessed nefarious activity')
        world_ids(self.witness_ids,'actual witnesses')


def ranald_witnesses_cannot_agree(observance,fact:RanaldWitnessFact)->bool:
    world_source(fact,RanaldWitnessFact)
    return (_active(observance,fact.actor_id,DeityId.RANALD)
        and fact.caught_in_nefarious_activity and bool(fact.witness_ids))


@dataclass(frozen=True,slots=True)
class VerenaSpeechFact:
    gm_confirmation_id:str
    actor_id:str
    utterance_id:str
    contains_direct_falsehood:bool
    actual_listener_ids:tuple[str,...]

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','utterance_id'))
        world_bool(self.contains_direct_falsehood,'actual spoken falsehood')
        world_ids(self.actual_listener_ids,'actual listeners')


def verena_credible_to(observance,fact:VerenaSpeechFact)->tuple[str,...]:
    world_source(fact,VerenaSpeechFact)
    return fact.actual_listener_ids if (_active(observance,fact.actor_id,DeityId.VERENA)
        and not fact.contains_direct_falsehood) else ()


@dataclass(frozen=True,slots=True)
class VerenaReferenceFact:
    gm_confirmation_id:str
    actor_id:str
    library_id:str
    query_id:str
    reference_id:str

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','actor_id','library_id','query_id','reference_id'))


def verena_reference(observance,fact:VerenaReferenceFact)->str|None:
    world_source(fact,VerenaReferenceFact)
    return fact.reference_id if _active(observance,fact.actor_id,DeityId.VERENA) else None


@dataclass(frozen=True,slots=True)
class ManannWaterFacts:
    gm_confirmation_id:str
    actor_id:str|None
    context_id:str
    at_sea:bool
    fallen_into_open_water:bool
    cast_adrift:bool
    nearest_rescue_destination_id:str|None
    fishing_without_net_or_rod:bool
    gear_penalty_source_ids:tuple[str,...]=()
    body_source:MiraclePatientSource|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','context_id'))
        if self.actor_id is not None:world_id(self.actor_id,'actual Manann water actor')
        if (self.actor_id is None)==(self.body_source is None):
            raise ValueError('Manann water facts retain one actual actor or one typed future-body source')
        if self.body_source is not None:
            world_source(self.body_source,MiraclePatientSource)
        for name in ('at_sea','fallen_into_open_water','cast_adrift','fishing_without_net_or_rod'):
            world_bool(getattr(self,name),name)
        if self.nearest_rescue_destination_id is not None:
            world_id(self.nearest_rescue_destination_id,'actual nearest boat or dry land')
        if self.cast_adrift and self.nearest_rescue_destination_id is None:
            raise ValueError('a concrete Manann rescue retains the actual nearest boat or dry land')
        world_ids(self.gear_penalty_source_ids,'actual fishing equipment penalty')


@dataclass(frozen=True,slots=True)
class ManannWaterProtection:
    observance:FaithObservanceLedger
    facts:ManannWaterFacts
    prevents_seasickness:bool
    prevents_open_water_drowning:bool
    eventual_rescue_destination_id:str|None
    ignored_fishing_gear_penalty_ids:tuple[str,...]

    def __post_init__(self):
        world_source(self.facts,ManannWaterFacts)
        active=_active(self.observance,self.facts.actor_id,DeityId.MANANN)
        expected=(active and self.facts.at_sea,active and self.facts.fallen_into_open_water,
            self.facts.nearest_rescue_destination_id if active and self.facts.cast_adrift else None,
            self.facts.gear_penalty_source_ids if active and self.facts.fishing_without_net_or_rod else ())
        actual=(self.prevents_seasickness,self.prevents_open_water_drowning,
            self.eventual_rescue_destination_id,self.ignored_fishing_gear_penalty_ids)
        from towr.domain.faith_prayer_test_models import _same
        if not _same(actual,expected):raise ValueError('Manann world protection changed its actual source or printed effect')


def manann_water_protection(observance,facts:ManannWaterFacts)->ManannWaterProtection:
    world_source(facts,ManannWaterFacts)
    active=_active(observance,facts.actor_id,DeityId.MANANN)
    return ManannWaterProtection(observance,facts,active and facts.at_sea,active and facts.fallen_into_open_water,
        facts.nearest_rescue_destination_id if active and facts.cast_adrift else None,
        facts.gear_penalty_source_ids if active and facts.fishing_without_net_or_rod else ())

"""Closed initial Faith world JSON1; never parse future Prayer/Test receipts."""
from dataclasses import MISSING,fields,is_dataclass
from enum import Enum
from functools import lru_cache
from importlib.resources import files
import json

from jsonschema import Draft202012Validator
from referencing import Registry,Resource
from towr.adapters._json_common import build_value
from towr.adapters.ranged_json_errors import RangedInputError,RangedInputErrorCode as Code
from towr.domain.faith_world_context_models import FaithWorldContext,BeastCommandOffer,WORLD_COLLECTION_TYPES,SwordJusticeJudgementFact
from towr.domain.faith_weapon_prayer_models import SwordJusticeOutcome
from towr.domain.faith_beast_goal_models import BeastCombatGoal,BeastGoalKind,BeastCommandExit
from towr.domain.faith_world_models import (
    world_source,NaturalShelterOffer,NaturalShelterKind,HarvestOffer,HarvestFood,HarvestFoodKind,
    LivingCensus,LivingIndividual,ShipFacts,EagleViewFact,WorldSessionStart,RanaldGameFact,RanaldGameOutcome,
)
from towr.domain.faith_world_favour_models import (
    RhyaWelcomeFact,MorrCorpseAgeFact,WorldPenaltyFact,WorldPenaltyCause,
    RanaldWitnessFact,VerenaSpeechFact,ManannWaterFacts,
)
from towr.domain.faith_undead_prayer_models import FaithCorpseFact
from towr.domain.faith_object_prayer_models import FaithFastenerState,FaithFastenerKind,FaithDeceptionFact,FaithDeceptionKind


_ENUM_FIELDS={NaturalShelterOffer:{'kind':NaturalShelterKind},HarvestFood:{'kind':HarvestFoodKind},
    RanaldGameFact:{'outcome':RanaldGameOutcome},WorldPenaltyFact:{'cause':WorldPenaltyCause},
    FaithFastenerState:{'kind':FaithFastenerKind},FaithDeceptionFact:{'kind':FaithDeceptionKind},
    SwordJusticeJudgementFact:{'outcome':SwordJusticeOutcome},BeastCombatGoal:{'kind':BeastGoalKind}}
_ARRAY_FIELDS={BeastCommandOffer:('accessible_actor_ids',),NaturalShelterOffer:('fire_material_ids',),
    HarvestOffer:('fed_actor_ids',),LivingCensus:('complete_zone_ids',),ShipFacts:('blessing_access_actor_ids',),
    EagleViewFact:('viewed_object_ids',),WorldSessionStart:('pc_actor_ids',),RhyaWelcomeFact:('companion_ids',),
    FaithCorpseFact:('ritual_access_actor_ids',),RanaldWitnessFact:('witness_ids',),
    VerenaSpeechFact:('actual_listener_ids',),ManannWaterFacts:('gear_penalty_source_ids',),
    FaithFastenerState:('magical_ward_ids',),FaithDeceptionFact:('nearby_actor_ids',)}


def _invalid(error_type,path,message):
    raise error_type(Code.INVALID_INPUT,message,path=path)


def _object(raw,kind,path,error_type):
    if type(raw) is not dict:
        _invalid(error_type,path,kind.__name__+' requires an exact JSON object.')
    declared=tuple(row for row in fields(kind) if row.init)
    allowed={row.name for row in declared}
    required={row.name for row in declared if row.default is MISSING and row.default_factory is MISSING}
    if not required<=raw.keys() or raw.keys()-allowed:
        _invalid(error_type,path,kind.__name__+' requires its closed declared source fields.')


def _array(raw,path,error_type):
    if type(raw) is not list:
        _invalid(error_type,path,'World source collections require exact JSON arrays.')
    return raw


def _row(raw,kind,path,error_type):
    if kind is BeastCommandOffer and type(raw) is dict and 'beast_id' not in raw and 'beast_arrival_source' in raw:
        raw=dict(raw,beast_id=None)
    _object(raw,kind,path,error_type)
    values=dict(raw)
    for name,enum in _ENUM_FIELDS.get(kind,{}).items():
        if name in values:
            if type(values[name]) is not str:_invalid(error_type,path+'/'+name,'World enum requires an exact string.')
            values[name]=build_value(error_type,path+'/'+name,enum,values[name])
    for name in _ARRAY_FIELDS.get(kind,()):
        if name in values:values[name]=tuple(_array(values[name],path+'/'+name,error_type))
    if kind is HarvestOffer:
        values['food']=tuple(_row(item,HarvestFood,path+'/food/'+str(i),error_type)
            for i,item in enumerate(_array(values['food'],path+'/food',error_type)))
    elif kind is LivingCensus:
        values['individuals']=tuple(_row(item,LivingIndividual,path+'/individuals/'+str(i),error_type)
            for i,item in enumerate(_array(values['individuals'],path+'/individuals',error_type)))
    elif kind is MorrCorpseAgeFact:
        values['corpse']=_row(values['corpse'],FaithCorpseFact,path+'/corpse',error_type)
    elif kind is BeastCommandOffer:
        for name in ('combat_goal','misunderstood_goal'):
            if name in values and values[name] is not None:
                values[name]=_row(values[name],BeastCombatGoal,path+'/'+name,error_type)
    elif kind is BeastCombatGoal:
        if values.get('exit') is not None:
            values['exit']=_row(values['exit'],BeastCommandExit,path+'/exit',error_type)
    elif kind is ManannWaterFacts and values.get('body_source') is not None:
        from towr.adapters._faith_miracle_json import _patient_source
        values['body_source']=build_value(error_type,path+'/body_source',_patient_source,values['body_source'])
    selector_name='beast_arrival_source' if kind is BeastCommandOffer else 'target_arrival_source' if kind is BeastCombatGoal else None
    if selector_name is not None and values.get(selector_name) is not None:
        from towr.adapters._enchanted_item_json import parse_platter_arrival_source
        values[selector_name] = parse_platter_arrival_source(values[selector_name],
            path=path+'/'+selector_name, error_type=error_type)
    return build_value(error_type,path,kind,**values)


def parse_faith_world_context(raw,*,path='/world',error_type=RangedInputError)->FaithWorldContext|None:
    if raw is None:return None
    _object(raw,FaithWorldContext,path,error_type)
    values={'gm_confirmation_id':raw['gm_confirmation_id'],
        'actor_ids':tuple(_array(raw['actor_ids'],path+'/actor_ids',error_type))}
    for name,kind in WORLD_COLLECTION_TYPES:
        if name in raw:
            values[name]=tuple(_row(item,kind,path+'/'+name+'/'+str(i),error_type)
                for i,item in enumerate(_array(raw[name],path+'/'+name,error_type)))
    for name,kind in (('living_census',LivingCensus),('session_start',WorldSessionStart)):
        if name in raw:values[name]=None if raw[name] is None else _row(raw[name],kind,path+'/'+name,error_type)
    return build_value(error_type,path,FaithWorldContext,**values)


def _document(value):
    if isinstance(value,Enum):return value.value
    if type(value) is ManannWaterFacts:
        from towr.adapters._faith_miracle_json import _patient_source_document
        document={row.name:_document(getattr(value,row.name)) for row in fields(value)
            if row.init and row.name!='body_source'}
        if value.body_source is not None:document['body_source']=_patient_source_document(value.body_source)
        return document
    from towr.domain.pc_platter_models import PlatterArrivalSource
    if type(value) is PlatterArrivalSource:
        return {row.name:_document(getattr(value,row.name)) for row in fields(value)
            if row.init and getattr(value,row.name) is not None}
    if is_dataclass(value):return {row.name:_document(getattr(value,row.name)) for row in fields(value) if row.init}
    if type(value) is tuple:return [_document(item) for item in value]
    return value


def faith_world_context_document(source:FaithWorldContext|None)->dict|None:
    if source is None:return None
    world_source(source,FaithWorldContext)
    return _document(source)


@lru_cache(maxsize=1)
def _validator():
    schema=json.loads(files('towr.adapters.schemas').joinpath('faith-world-common.schema.json').read_bytes())
    common=json.loads(files('towr.adapters.schemas').joinpath('pc-melee-common.schema.json').read_bytes())
    Draft202012Validator.check_schema(schema)
    registry=Registry().with_resources((row['$id'],Resource.from_contents(row)) for row in (schema,common))
    return Draft202012Validator(schema,registry=registry)


def validate_faith_world_document(document)->None:
    """Validate the standalone current source shape using only packaged refs."""
    _validator().validate(document)

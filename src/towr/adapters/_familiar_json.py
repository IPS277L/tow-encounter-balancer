"""One current Familiar component source; mechanics remain in the domain."""
from dataclasses import asdict,replace
from enum import Enum

from towr.adapters._json_common import build_value
from towr.adapters._talent_json import _object
from towr.domain.familiar_battle_source_models import (
    FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind,FamiliarSensoryFact,
)
from towr.domain.familiar_models import FamiliarFacts,FamiliarPresence


def _plain(value):
    if isinstance(value,Enum):return value.value
    if isinstance(value,dict):return {key:_plain(item) for key,item in value.items()}
    if isinstance(value,(tuple,list)):return [_plain(item) for item in value]
    return value


def parse_familiar_source(value,*,path_prefix,error_type):
    if value is None:return None
    fields=('facts','location','readable_grimoire_confirmed','grimoire_transfer_reachable_confirmed',
        'speech_confirmed','focus_confirmed','sensory_facts')
    raw=_object(value,allowed=fields,required=('facts','location'),path=path_prefix,error_type=error_type)
    fact_fields=('id','gm_confirmation_id','alive','presence','nearby_confirmed','participation_confirmed','holding_grimoire_id')
    facts=_object(raw['facts'],allowed=fact_fields,required=fact_fields[:-1],path=path_prefix+'/facts',error_type=error_type)
    facts=build_value(error_type,path_prefix+'/facts',FamiliarFacts,**dict(facts,
        presence=build_value(error_type,path_prefix+'/facts/presence',FamiliarPresence,facts['presence'])))
    location=raw['location']
    if location is not None:
        location=_object(location,allowed=('kind','zone_id','reference_id','within_long_confirmed','several_miles_confirmed'),
            required=('kind',),path=path_prefix+'/location',error_type=error_type)
        location=build_value(error_type,path_prefix+'/location',FamiliarLocation,**dict(location,
            kind=build_value(error_type,path_prefix+'/location/kind',FamiliarLocationKind,location['kind'])))
    from towr.adapters._talent_json import _array
    observations=_array(raw.get('sensory_facts',[]),path=path_prefix+'/sensory_facts',error_type=error_type)
    senses=[]
    for index,item in enumerate(observations):
        path=path_prefix+'/sensory_facts/'+str(index)
        item=_object(item,allowed=('id','subject_id','seen','heard'),required=('id','subject_id','seen','heard'),path=path,error_type=error_type)
        senses.append(build_value(error_type,path,FamiliarSensoryFact,**item))
    return build_value(error_type,path_prefix,FamiliarBattleSource,facts,location,
        **{key:raw[key] for key in fields[2:-1] if key in raw},sensory_facts=tuple(senses))


def familiar_source_document(source):
    if source is None:return None
    if type(source) is not FamiliarBattleSource or replace(source)!=source:
        raise TypeError('Familiar export retains its complete canonical component')
    return _plain(asdict(source))

"""Current exceptional perception sources; GM information is retained verbatim."""
from dataclasses import asdict, replace

from towr.adapters._json_common import build_value
from towr.adapters._scrutiny_json import _plain
from towr.adapters._talent_json import (
    _object, _array, parse_acquired_talents, acquired_talents_document,
    parse_talent_owner_facts, talent_owner_facts_document,
)
from towr.application.generated_perception_sources import GeneratedPerceptionSource
from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_patient_models import MiraclePatientSource, MiraclePatientKind
from towr.domain.perception_models import (
    KnownLanguage, PerceptionKind, PerceptionCost, PerceptionOpportunity, PerceptionSource,
)


def parse_perception(value, *, path, error_type):
    if value is None:
        return None
    raw = _object(value,allowed=('gm_confirmation_id','known_languages','opportunities'),
        required=('gm_confirmation_id','known_languages','opportunities'),path=path,error_type=error_type)
    languages = []
    for index,row in enumerate(_array(raw['known_languages'],path=path+'/known_languages',error_type=error_type)):
        entry=path+'/known_languages/'+str(index)
        row=_object(row,allowed=('id','gm_confirmation_id'),required=('id','gm_confirmation_id'),
            path=entry,error_type=error_type)
        languages.append(build_value(error_type,entry,KnownLanguage,**row))
    opportunities=[]
    required=('id','gm_confirmation_id','kind','cost','target_id','observation_available_confirmed',
        'information','test_required')
    optional=('round_number','target_source','target_wounds','target_condition_snapshot','observer_zone_id',
        'target_zone_id','opposed','visible_lips_confirmed','language_id','reveal_target_on_success',
        'initially_hidden_from_observer_confirmed')
    for index,row in enumerate(_array(raw['opportunities'],path=path+'/opportunities',error_type=error_type)):
        entry=path+'/opportunities/'+str(index)
        row=_object(row,allowed=(*required,*optional),required=required,path=entry,error_type=error_type)
        values=dict(row)
        for name,kind in (('kind',PerceptionKind),('cost',PerceptionCost)):
            values[name]=build_value(error_type,entry+'/'+name,kind,row[name])
        if row.get('target_condition_snapshot') is not None:
            values['target_condition_snapshot']=tuple(build_value(error_type,
                entry+'/target_condition_snapshot/'+str(number),Condition,condition)
                for number,condition in enumerate(_array(row['target_condition_snapshot'],
                    path=entry+'/target_condition_snapshot',error_type=error_type)))
        target=row.get('target_source')
        if target is not None:
            target=_object(target,allowed=('kind','same_side_only','owner_id','offer_id','reinforcement_id'),
                required=('kind','same_side_only'),path=entry+'/target_source',error_type=error_type)
            values['target_source']=build_value(error_type,entry+'/target_source',MiraclePatientSource,
                **dict(target,kind=build_value(error_type,entry+'/target_source/kind',
                    MiraclePatientKind,target['kind'])))
        opportunities.append(build_value(error_type,entry,PerceptionOpportunity,**values))
    return build_value(error_type,path,PerceptionSource,raw['gm_confirmation_id'],tuple(languages),tuple(opportunities))


def perception_document(value):
    if value is None:
        return None
    if type(value) is not PerceptionSource or replace(value) != value:
        raise TypeError('perception export retains its canonical complete source')
    return _plain(asdict(value))


def parse_generated_perception_sources(value, *, path, error_type):
    result=[]
    for index,row in enumerate(_array(value,path=path,error_type=error_type)):
        entry=path+'/'+str(index)
        row=_object(row,allowed=('talents','perception','talent_facts'),
            required=('talents','perception'),path=entry,error_type=error_type)
        result.append(build_value(error_type,entry,GeneratedPerceptionSource,
            parse_acquired_talents(row['talents'],path=entry+'/talents',error_type=error_type),
            parse_perception(row['perception'],path=entry+'/perception',error_type=error_type),
            None if row.get('talent_facts') is None else parse_talent_owner_facts(
                row['talent_facts'],path=entry+'/talent_facts',error_type=error_type)))
    return tuple(result)


def generated_perception_sources_document(sources):
    if type(sources) is not tuple:
        raise TypeError('perception export retains its immutable full source bank')
    result=[]
    for source in sources:
        if type(source) is not GeneratedPerceptionSource or replace(source) != source:
            raise TypeError('perception export retains each canonical complete bundle')
        result.append(dict(talents=acquired_talents_document(source.talents),
            perception=perception_document(source.perception),
            talent_facts=None if source.talent_facts is None else talent_owner_facts_document(source.talent_facts)))
    return result

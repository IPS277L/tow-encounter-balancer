"""Closed current C66 exposure codec; no interpretation of the GM's facts."""
from dataclasses import asdict
from enum import Enum

from towr.adapters._json_common import build_value
from towr.adapters._talent_json import _object, _array
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentPenalty
from towr.domain.faith_miracle_patient_models import MiraclePatientSource, MiraclePatientKind
from towr.domain.ingestion_models import ToxinExposure, ToxinExposurePhase, validate_toxin_exposures
from towr.domain.iron_gut_models import IngestionKind
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.test_models import Skill


def parse_toxin_exposures(value, *, path, error_type):
    result=[]
    required=('id','gm_confirmation_id','round_number','phase','anchor_actor_id','target_id','kind',
        'avoidance_skill','rating','failure_causes_wound','failure_conditions')
    optional=('target_source','acquired_ailment','profile_defeat_disposition','environmental')
    for index,raw in enumerate(_array(value,path=path,error_type=error_type)):
        entry=path+'/'+str(index)
        raw=_object(raw,allowed=(*required,*optional),required=required,path=entry,error_type=error_type)
        def enum(kind,key):return build_value(error_type,entry+'/'+key,kind,raw[key])
        conditions=tuple(build_value(error_type,entry+'/failure_conditions/'+str(i),Condition,row)
            for i,row in enumerate(_array(raw['failure_conditions'],path=entry+'/failure_conditions',error_type=error_type)))
        reference=raw.get('target_source')
        if reference is not None:
            p=entry+'/target_source'
            reference=_object(reference,allowed=('kind','same_side_only','owner_id','offer_id','reinforcement_id'),
                required=('kind','same_side_only'),path=p,error_type=error_type)
            reference=build_value(error_type,p,MiraclePatientSource,**dict(reference,
                kind=build_value(error_type,p+'/kind',MiraclePatientKind,reference['kind'])))
        ailment=raw.get('acquired_ailment')
        if ailment is not None:
            p=entry+'/acquired_ailment'
            ailment=_object(ailment,allowed=('id','gm_confirmation_id','kind','conditions','penalties'),
                required=('id','gm_confirmation_id','kind','conditions','penalties'),path=p,error_type=error_type)
            symptoms=tuple(build_value(error_type,p+'/conditions/'+str(i),Condition,row)
                for i,row in enumerate(_array(ailment['conditions'],path=p+'/conditions',error_type=error_type)))
            if len(set(symptoms))!=len(symptoms):
                # The typed source below owns validation; never silently repair duplicates.
                def duplicate():raise ValueError('ailment Conditions cannot repeat')
                build_value(error_type,p+'/conditions',duplicate)
            penalties=[]
            for i,row in enumerate(_array(ailment['penalties'],path=p+'/penalties',error_type=error_type)):
                pp=p+'/penalties/'+str(i)
                row=_object(row,allowed=('skill','amount'),required=('skill','amount'),path=pp,error_type=error_type)
                penalties.append(build_value(error_type,pp,FaithAilmentPenalty,
                    build_value(error_type,pp+'/skill',Skill,row['skill']),row['amount']))
            ailment=build_value(error_type,p,FaithAilment,ailment['id'],ailment['gm_confirmation_id'],
                build_value(error_type,p+'/kind',FaithAilmentKind,ailment['kind']),frozenset(symptoms),tuple(penalties))
        disposition=raw.get('profile_defeat_disposition')
        if disposition is not None:disposition=build_value(error_type,entry+'/profile_defeat_disposition',NpcDefeatDisposition,disposition)
        result.append(build_value(error_type,entry,ToxinExposure,
            raw['id'],raw['gm_confirmation_id'],raw['round_number'],enum(ToxinExposurePhase,'phase'),
            raw['anchor_actor_id'],raw['target_id'],enum(IngestionKind,'kind'),enum(Skill,'avoidance_skill'),
            raw['rating'],raw['failure_causes_wound'],conditions,target_source=reference,
            acquired_ailment=ailment,profile_defeat_disposition=disposition,environmental=raw.get('environmental',False)))
    result=tuple(result)
    build_value(error_type,path,validate_toxin_exposures,result)
    return result


def _plain(value):
    if isinstance(value,Enum):return value.value
    if isinstance(value,dict):return {key:_plain(row) for key,row in value.items()}
    if isinstance(value,(tuple,list)):return [_plain(row) for row in value]
    if isinstance(value,frozenset):return [_plain(row) for row in sorted(value,key=lambda row:row.value)]
    return value


def toxin_exposures_document(values):
    validate_toxin_exposures(values)
    return [_plain(asdict(row)) for row in values]

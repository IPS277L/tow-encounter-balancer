"""Closed current JSON1 water facts; geometry and rules belong to the domain."""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.test_models import Skill
from towr.domain.water_scene_models import (
    WaterScene, WaterZoneFact, WaterSwimmingTest, WaterPassageFact, WaterHazardFact,
    ManannRescueEvent, WaterHazardKind, WaterHazardScope, WaterHazardFrequency, WaterRescuePhase,
)


def _json_value(value):
    if type(value) is dict:
        if any(type(key) is not str for key in value):raise TypeError('water JSON keys require exact strings')
        for item in value.values():_json_value(item)
    elif type(value) is list:
        for item in value:_json_value(item)
    elif value is not None and type(value) not in (str,int,bool):
        raise TypeError('water facts require exact JSON values and integer number tokens')


def _closed(raw,required,optional=()):
    if type(raw) is not dict:raise TypeError('water source requires its exact JSON object')
    if not set(required)<=raw.keys() or raw.keys()-set(required)-set(optional):
        raise ValueError('water source requires its complete closed declared fields')
    return raw


def _array(raw):
    if type(raw) is not list:raise TypeError('water collections require exact JSON arrays')
    return raw


def _enum(raw,kind):
    if type(raw) is not str:raise TypeError('water enum requires its exact JSON string')
    return kind(raw)


def _swimming(raw):
    if raw is None:return None
    raw=_closed(raw,{'required_successes','failure_destination_zone_id'})
    return WaterSwimmingTest(raw['required_successes'],raw['failure_destination_zone_id'])


def _zone(raw):
    raw=_closed(raw,{'id','gm_confirmation_id','zone_id','open_water'},{'initial_dry_actor_ids'})
    return WaterZoneFact(raw['id'],raw['gm_confirmation_id'],raw['zone_id'],raw['open_water'],
        tuple(_array(raw.get('initial_dry_actor_ids',[]))))


def _passage(raw):
    raw=_closed(raw,{'id','gm_confirmation_id','origin_zone_id','destination_zone_id','water_zone_id','swimmable'},
        {'swimming_test','dry'})
    return WaterPassageFact(raw['id'],raw['gm_confirmation_id'],raw['origin_zone_id'],raw['destination_zone_id'],
        raw['water_zone_id'],raw['swimmable'],_swimming(raw.get('swimming_test')),raw.get('dry',False))


def _hazard(raw):
    raw=_closed(raw,{'id','gm_confirmation_id','water_zone_id','kind','scope','frequency','avoidance_skill',
        'rating','failure_causes_wound'},{'failure_conditions','profile_defeat_disposition'})
    disposition=raw.get('profile_defeat_disposition')
    return WaterHazardFact(raw['id'],raw['gm_confirmation_id'],raw['water_zone_id'],
        _enum(raw['kind'],WaterHazardKind),_enum(raw['scope'],WaterHazardScope),
        _enum(raw['frequency'],WaterHazardFrequency),_enum(raw['avoidance_skill'],Skill),raw['rating'],
        raw['failure_causes_wound'],tuple(_enum(item,Condition) for item in _array(raw.get('failure_conditions',[]))),
        profile_defeat_disposition=None if disposition is None else _enum(disposition,NpcDefeatDisposition))


def _rescue(raw):
    from towr.adapters._faith_miracle_json import _patient_source
    raw=_closed(raw,{'id','gm_confirmation_id','context_id','round_number','phase','origin_zone_id','destination_zone_ids'},
        {'actor_id','body_source','destination_path_ids'})
    body=raw.get('body_source')
    return ManannRescueEvent(raw['id'],raw['gm_confirmation_id'],raw.get('actor_id'),raw['context_id'],
        raw['round_number'],_enum(raw['phase'],WaterRescuePhase),raw['origin_zone_id'],
        tuple(_array(raw['destination_zone_ids'])),body_source=None if body is None else _patient_source(body),
        destination_path_ids=tuple(_array(raw.get('destination_path_ids',[]))))


def parse_water_scene(raw)->WaterScene|None:
    if raw is None:return None
    _json_value(raw)
    raw=_closed(raw,(),{'zones','passages','hazards','rescues'})
    return WaterScene(tuple(_zone(row) for row in _array(raw.get('zones',[]))),
        tuple(_passage(row) for row in _array(raw.get('passages',[]))),
        tuple(_hazard(row) for row in _array(raw.get('hazards',[]))),
        tuple(_rescue(row) for row in _array(raw.get('rescues',[]))))


def water_scene_document(source:WaterScene|None)->dict|None:
    if source is None:return None
    if type(source) is not WaterScene or not _same(source,replace(source)):
        raise TypeError('water output requires its complete canonical typed scene source')
    from towr.adapters._faith_miracle_json import _patient_source_document
    zones=[dict(id=row.id,gm_confirmation_id=row.gm_confirmation_id,zone_id=row.zone_id,
        open_water=row.open_water,**({'initial_dry_actor_ids':list(row.initial_dry_actor_ids)}
            if row.initial_dry_actor_ids else {})) for row in source.zones]
    passages=[dict(id=row.id,gm_confirmation_id=row.gm_confirmation_id,origin_zone_id=row.origin_zone_id,
        destination_zone_id=row.destination_zone_id,water_zone_id=row.water_zone_id,swimmable=row.swimmable,
        swimming_test=None if row.swimming_test is None else dict(required_successes=row.swimming_test.required_successes,
            failure_destination_zone_id=row.swimming_test.failure_destination_zone_id),
        **({'dry':True} if row.dry else {})) for row in source.passages]
    hazards=[dict(id=row.id,gm_confirmation_id=row.gm_confirmation_id,water_zone_id=row.water_zone_id,
        kind=row.kind.value,scope=row.scope.value,frequency=row.frequency.value,avoidance_skill=row.avoidance_skill.value,
        rating=row.rating,failure_causes_wound=row.failure_causes_wound,
        failure_conditions=[item.value for item in row.failure_conditions],
        profile_defeat_disposition=None if row.profile_defeat_disposition is None else row.profile_defeat_disposition.value)
        for row in source.hazards]
    rescues=[]
    for row in source.rescues:
        document=dict(id=row.id,gm_confirmation_id=row.gm_confirmation_id,context_id=row.context_id,
            round_number=row.round_number,phase=row.phase.value,origin_zone_id=row.origin_zone_id,
            destination_zone_ids=list(row.destination_zone_ids))
        if row.actor_id is not None:document['actor_id']=row.actor_id
        if row.body_source is not None:document['body_source']=_patient_source_document(row.body_source)
        if row.destination_path_ids:document['destination_path_ids']=list(row.destination_path_ids)
        rescues.append(document)
    return dict(zones=zones,passages=passages,hazards=hazards,rescues=rescues)

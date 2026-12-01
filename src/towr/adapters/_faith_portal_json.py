"""Initial Portal geometry and undead minds; no future crossings or rolls."""
from dataclasses import replace

from towr.domain.faith_portal_scene_models import FaithPortalScene,PortalBoundaryOffer,PortalRouteFact,PortalRouteRelation,PortalActorSideFact
from towr.domain.faith_undead_prayer_models import PortalThresholdShape,PortalShapeKind,PortalSide,FaithUndeadCreatureFact,UndeadMind
from towr.domain.faith_portal_forced_models import PortalForcedPhase,PortalForcedHazardKind,PortalForcedHazardFact,PortalForcedRouteOutcome
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import NpcDefeatDisposition


def parse_faith_portal_scene(raw):
    from towr.adapters._faith_json import _object,_array,_enum
    if raw is None:return None
    if type(raw) is not dict:raise TypeError('Portal scene requires its exact JSON object')
    if 'gm_confirmation_id' not in raw or raw.keys()-{'gm_confirmation_id','boundaries','undead_minds','initial_sides','forced_outcomes'}:
        raise ValueError('Portal scene requires its closed initial physical fields')
    boundaries=[]
    for boundary in _array(raw.get('boundaries',[]),'Portal boundaries'):
        boundary=_object(boundary,{'shape','accessible_actor_ids','routes'},'Portal boundary')
        shape=_object(boundary['shape'],{'boundary_id','gm_confirmation_id','kind','zone_ids'},'Portal shape')
        shape=PortalThresholdShape(shape['boundary_id'],shape['gm_confirmation_id'],
            _enum(shape['kind'],PortalShapeKind,'Portal shape kind'),tuple(_array(shape['zone_ids'],'Portal shape Zones')))
        routes=[]
        for route in _array(boundary['routes'],'Portal routes'):
            required={'id','gm_confirmation_id','origin_zone_id','destination_zone_id','relation'}
            if type(route) is not dict:raise TypeError('Portal route requires its exact JSON object')
            if not required<=route.keys() or route.keys()-required-{'crossing_zone_id','from_side','to_side','crossing_order'}:
                raise ValueError('Portal route requires its closed physical fields')
            sides=tuple(None if route.get(key) is None else _enum(route[key],PortalSide,'Portal physical side')
                for key in ('from_side','to_side'))
            routes.append(PortalRouteFact(route['id'],route['gm_confirmation_id'],route['origin_zone_id'],
                route['destination_zone_id'],_enum(route['relation'],PortalRouteRelation,'Portal route relation'),
                route.get('crossing_zone_id'),*sides,route.get('crossing_order')))
        boundaries.append(PortalBoundaryOffer(shape,tuple(_array(boundary['accessible_actor_ids'],'Portal access')),tuple(routes)))
    minds=[]
    for mind in _array(raw.get('undead_minds',[]),'actual undead minds'):
        mind=_object(mind,{'gm_confirmation_id','actor_id','mind'},'actual undead mind')
        minds.append(FaithUndeadCreatureFact(mind['gm_confirmation_id'],mind['actor_id'],_enum(mind['mind'],UndeadMind,'undead mind')))
    sides=[]
    for side in _array(raw.get('initial_sides',[]),'Portal initial sides'):
        side=_object(side,{'id','gm_confirmation_id','boundary_id','actor_id','zone_id','side'},'Portal initial side')
        sides.append(PortalActorSideFact(side['id'],side['gm_confirmation_id'],side['boundary_id'],
            side['actor_id'],side['zone_id'],_enum(side['side'],PortalSide,'Portal physical side')))
    outcomes=[]
    for row in _array(raw.get('forced_outcomes',[]),'forced Portal outcomes'):
        required={'id','gm_confirmation_id','boundary_id','route_id','phase','blocked_zone_id',
            'resolution_zone_ids','resolution_path_ids'}
        if type(row) is not dict or not required<=row.keys() or row.keys()-required-{'hazard'}:
            raise ValueError('forced Portal outcome requires its closed physical source fields')
        hazard=row.get('hazard')
        if hazard is not None:
            fields={'id','gm_confirmation_id','kind','rating','failure_causes_wound','failure_conditions'}
            if type(hazard) is not dict:
                raise TypeError('forced Portal Hazard requires its exact JSON object')
            if not fields<=hazard.keys() or hazard.keys()-fields-{'profile_defeat_disposition'}:
                raise ValueError('forced Portal Hazard requires its closed physical source fields')
            disposition=hazard.get('profile_defeat_disposition')
            hazard=PortalForcedHazardFact(hazard['id'],hazard['gm_confirmation_id'],
                _enum(hazard['kind'],PortalForcedHazardKind,'actual forced Hazard kind'),hazard['rating'],
                hazard['failure_causes_wound'],tuple(_enum(value,Condition,'forced Hazard Condition')
                    for value in _array(hazard['failure_conditions'],'forced Hazard Conditions')),
                profile_defeat_disposition=None if disposition is None else
                    _enum(disposition,NpcDefeatDisposition,'forced Hazard profile defeat disposition'))
        outcomes.append(PortalForcedRouteOutcome(row['id'],row['gm_confirmation_id'],row['boundary_id'],
            row['route_id'],_enum(row['phase'],PortalForcedPhase,'forced Portal phase'),row['blocked_zone_id'],
            tuple(_array(row['resolution_zone_ids'],'actual forced fallback Zones')),
            tuple(_array(row['resolution_path_ids'],'actual forced fallback paths')),hazard))
    return FaithPortalScene(raw['gm_confirmation_id'],tuple(boundaries),tuple(minds),tuple(sides),tuple(outcomes))


def faith_portal_scene_document(source):
    if source is None:return None
    if type(source) is not FaithPortalScene or replace(source)!=source:
        raise TypeError('Portal output requires its actual canonical initial source')
    from towr.adapters._faith_world_json import _document
    return _document(source)

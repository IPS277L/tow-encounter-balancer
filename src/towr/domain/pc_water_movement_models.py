"""Actual water-edge permissions and ordered swimming Tests (C60).

These phase receipts are not native frames. The enclosing physical movement
owner retains its original intent and pays its actual free/Run/Charge budget.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import PrayerTestRequest,_same
from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate
from towr.domain.test_models import Skill
from towr.domain.water_scene_models import WaterScene,WaterPassageFact

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_portal_prayer_models import PortalPhysicalView


def water_scene(state):
    spec=state.source.battlefield
    result=None if spec is None else spec.water
    if result is not None:
        if type(result) is not WaterScene or replace(result)!=result:
            raise TypeError('water traversal retains the scene\'s complete canonical GM source')
    return result


def waterwalk_active(state,actor):
    """The actual praying body walks; its rider never lends it this benefit."""
    if state.battlefield is None:return False
    if not any(row.entity_id==actor for row in state.battlefield.spatial.placements):return False
    from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
    from towr.domain.faith_ongoing_prayer_models import waterwalk_allows_water_traversal
    return waterwalk_allows_water_traversal(pc_active_prayer_sources(state),actor,
        battle_id=state.source.id,battlefield=state.battlefield)


def water_edge_passage(state,first,last):
    scene=water_scene(state)
    if scene is None:return None
    return next((row for row in scene.passages
        if (row.origin_zone_id,row.destination_zone_id)==(first,last)),None)


def dry_water_edge(state,first,last):
    passage=water_edge_passage(state,first,last)
    return passage is not None and passage.dry


def dry_water_position(state,actor,zone=None):
    """Ordinary land, or a confirmed dry location in a mixed water Zone."""
    scene=water_scene(state)
    if scene is None:return True
    field=state.battlefield
    if zone is None:zone=field.spatial.placement_for(actor).zone_id
    if not any(row.zone_id==zone for row in scene.zones):return True
    return (actor,zone) in field.dry_water_positions


def set_dry_water_position(state,field,actors,zone,*,dry):
    scene=water_scene(state)
    if scene is None:return field
    facts=tuple(row for row in field.dry_water_positions if row[0] not in actors)
    if dry and any(row.zone_id==zone for row in scene.zones):
        facts=(*facts,*((actor,zone) for actor in actors))
    return replace(field,dry_water_positions=facts)


def refresh_dry_water_positions(field):
    """Discard confirmation after relocation/removal outside an ordered dry path."""
    if field is None or not field.dry_water_positions:return field
    actual={(row.entity_id,row.zone_id) for row in field.spatial.placements}
    facts=tuple(row for row in field.dry_water_positions if row in actual)
    return field if facts==field.dry_water_positions else replace(field,dry_water_positions=facts)


def dry_vehicle_path(state,actor,path):
    if not dry_water_position(state,actor):return False
    first=state.battlefield.spatial.placement_for(actor).zone_id
    scene=water_scene(state)
    water=set() if scene is None else {row.zone_id for row in scene.zones}
    for last in path:
        if (first in water or last in water) and not dry_water_edge(state,first,last):return False
        first=last
    return True


def water_edge_subjects(state,actor):
    from towr.domain.pc_portal_prayer_models import pc_portal_physical_subjects
    return tuple(identifier for identifier,_ in pc_portal_physical_subjects(state,actor))


def water_physical_subjects(state,actor):
    """Bodies exposed at one physical location, without voluntary permission.

    A periodic Hazard still reaches an unconscious animal awaiting dismount.
    The actual existing body bank is distinct from a new movement grant.
    """
    mounted=next((row for row in state.mounts if row.actor_id==actor and row.mounted),None)
    from towr.domain.pc_mount_models import CarpetMount
    if mounted is None or mounted.mount is CarpetMount.FLYING_CARPET:return (actor,)
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_companion_models import mount_companion_actor_id
    body_id=mount_companion_actor_id(actor)
    body=pc_companion(state,body_id)
    if body is None or body.rider_id!=actor:raise ValueError('water exposure lost its actual attached animal body')
    return actor,body_id


def water_edge_required(state,actor,first,last):
    """False for genuine air routes; a dry route never gains a swim check."""
    if first==last:return False  # Close positioning has no additional water edge.
    if dry_water_edge(state,first,last):return False
    scene=water_scene(state)
    if scene is None:return False
    water={row.zone_id for row in scene.zones}
    if first not in water and last not in water:return False
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    return not battlefield_is_midair(state.battlefield,actor)


def water_edge_permitted(state,actor,first,last,*,dry_origin=None):
    if dry_water_edge(state,first,last):
        return dry_water_position(state,actor,first) if dry_origin is None else dry_origin
    if not water_edge_required(state,actor,first,last):return True
    passage=water_edge_passage(state,first,last)
    return all(waterwalk_active(state,subject) or passage is not None and passage.swimmable
        for subject in water_edge_subjects(state,actor))


def water_path_permitted(state,actor,path):
    if type(path) is not tuple:raise TypeError('water traversal retains the actual immutable route')
    if state.battlefield is None:return not path
    first=state.battlefield.spatial.placement_for(actor).zone_id
    dry=dry_water_position(state,actor,first)
    scene=water_scene(state)
    water=set() if scene is None else {row.zone_id for row in scene.zones}
    for last in path:
        if not state.battlefield.spatial.graph.are_adjacent(first,last):return False
        if not water_edge_permitted(state,actor,first,last,dry_origin=dry):return False
        dry=last not in water or dry_water_edge(state,first,last)
        first=last
    return True


def water_touches_route(state,actor,path=()):
    scene=water_scene(state)
    if scene is None or state.battlefield is None:return False
    origin=state.battlefield.spatial.placement_for(actor).zone_id
    water={row.zone_id for row in scene.zones}
    return any(zone in water for zone in (origin,*path))


def water_crossing_hazards_present(state,actor,first,last,*,forced=False):
    from towr.domain.water_scene_models import WaterHazardFrequency
    scene=water_scene(state)
    return scene is not None and (forced or not dry_water_edge(state,first,last)) and any(row.frequency is WaterHazardFrequency.CROSSING
        and row.water_zone_id in (first,last) for row in scene.hazards)


def water_swimming_subjects(state,actor,first,last):
    if not water_edge_required(state,actor,first,last):return ()
    if not water_edge_permitted(state,actor,first,last):
        raise ValueError('water route requires actual surface permission or explicit swimmable passage')
    passage=water_edge_passage(state,first,last)
    if passage is None or passage.swimming_test is None:return ()
    return tuple(subject for subject in water_edge_subjects(state,actor) if not waterwalk_active(state,subject))


def water_following_dogs(state,actor,first,last):
    """A dog following on its own legs tests separately from its master's move."""
    from towr.domain.pc_trained_pet_models import following_dogs
    if not water_edge_required(state,actor,first,last):return ()
    passage=water_edge_passage(state,first,last)
    if passage is None or not passage.swimmable or passage.swimming_test is None:return ()
    return tuple(pet.actor_id for pet in following_dogs(state,actor) if pet.zone_id==first)


def _view_source(view):
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_portal_prayer_models import PortalPhysicalView
    current=view;seen=set()
    while type(current) in (MorrPhysicalView,PortalPhysicalView):
        if id(current) in seen:raise ValueError('water physical source cannot contain a cyclic proposed view')
        seen.add(id(current));current=current.previous
    if type(current) is not PcMeleeState:
        raise TypeError('water physical phase retains its complete genuine native source')
    return current


def _swimming_test(view,actor,passage,identifier):
    from towr.domain.pc_falling_models import prepare_physical_test
    from towr.domain.pc_oath_models import filter_honour_test
    actual=prepare_physical_test(view,actor,identifier,Skill.ATHLETICS)
    return PrayerTestRequest(actor,Skill.ATHLETICS,filter_honour_test(actual))


@dataclass(frozen=True,slots=True)
class PcWaterSwimmingRequest:
    id:str
    view:PcMeleeState|MorrPhysicalView|PortalPhysicalView
    moving_actor_id:str
    actor_id:str
    origin_zone_id:str
    destination_zone_id:str
    charge_echo:bool=field(default=False,kw_only=True)
    passage:WaterPassageFact=field(init=False)
    test:PrayerTestRequest=field(init=False)

    def __post_init__(self):
        _view_source(self.view)
        if type(self.charge_echo) is not bool:raise TypeError('swimming Charge echo flag must be explicit')
        if type(self.id) is not str or not self.id.strip():raise TypeError('swimming requires its actual ordered phase identifier')
        if self.view.battlefield.spatial.placement_for(self.moving_actor_id).zone_id!=self.origin_zone_id:
            raise ValueError('swimming starts from the actual current physical prefix')
        if self.actor_id not in (*water_swimming_subjects(self.view,self.moving_actor_id,
                self.origin_zone_id,self.destination_zone_id),*water_following_dogs(self.view,self.moving_actor_id,
                self.origin_zone_id,self.destination_zone_id)):
            raise ValueError('swimming Test requires this actual unblessed body and concrete water edge')
        passage=water_edge_passage(self.view,self.origin_zone_id,self.destination_zone_id)
        object.__setattr__(self,'passage',passage)
        test=_swimming_test(self.view,self.actor_id,passage,self.id+':athletics')
        from towr.domain.pc_battle_howl_models import battle_howl_quality
        if self.actor_id==self.moving_actor_id and self.charge_echo:
            test=replace(test,test=battle_howl_quality(self.view,self.actor_id,test.test))
        object.__setattr__(self,'test',test)


@dataclass(frozen=True,slots=True)
class PcWaterSwimmingProof:
    request:PcWaterSwimmingRequest
    fate:PcPrayerTestFate
    passed:bool=field(init=False)
    destination_zone_id:str=field(init=False)
    updates:dict=field(init=False,repr=False,compare=False)

    def __post_init__(self):
        if type(self.request) is not PcWaterSwimmingRequest or type(self.fate) is not PcPrayerTestFate:
            raise TypeError('swimming retains its complete current body/Test/Fate receipt')
        canonical=replace(self.request)
        if not _same(canonical,self.request) or not _same(self.fate.base,canonical.test):
            raise ValueError('swimming changed its actual prepared source or phase Test')
        from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
        from towr.domain.pc_prayer_projection import consume_pc_prayer_test
        changes=pc_prayer_test_resource_updates(self.request.view,self.fate)
        changes.setdefault('morr_protections',self.request.view.morr_protections)
        consume_pc_prayer_test(self.request.view,changes,self.fate.result)
        passed=self.fate.result.test.effective_successes>=self.request.passage.swimming_test.required_successes
        destination=(self.request.destination_zone_id if passed else
            self.request.passage.swimming_test.failure_destination_zone_id)
        object.__setattr__(self,'passed',passed)
        object.__setattr__(self,'destination_zone_id',destination)
        object.__setattr__(self,'updates',changes)


def execute_pc_water_swimming(request,rng,decisions=None):
    from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
    if type(request) is not PcWaterSwimmingRequest:raise TypeError('swimming execution requires its actual prepared phase')
    replace(request)
    return PcWaterSwimmingProof(request,resolve_pc_prayer_test(request.view,request.test,rng,decisions))


def validate_pc_water_swimming(proof,expected):
    if type(proof) is not PcWaterSwimmingProof or not _same(proof.request,expected):
        raise ValueError('water movement omitted or reordered an actual swimming Test')
    canonical=replace(proof)
    if (not _same(canonical,proof) or canonical.updates.keys()!=proof.updates.keys()
            or any(not _same(canonical.updates[key],proof.updates[key]) for key in canonical.updates)):
        raise ValueError('water movement changed a canonical physical/Test resource result')
    return canonical

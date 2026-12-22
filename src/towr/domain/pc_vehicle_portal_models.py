"""One dry ground vehicle route through actual Portal geometry (PG V125, VII145)."""
from __future__ import annotations

from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_vehicle_source_models import (
    CombatVehicleKind, PcCombatVehicleState, VehicleDriveMode, VehicleTractionAnimal,
    vehicle_state,
)


@dataclass(frozen=True, slots=True)
class PortalVehicleTractionBody:
    """The actual animal shares the carriage's physical placement and side."""
    vehicle: PcCombatVehicleState
    driver_id: str
    animal: VehicleTractionAnimal
    side_id: str
    conditions: ConditionState

    def __post_init__(self):
        if type(self.vehicle) is not PcCombatVehicleState or type(self.animal) is not VehicleTractionAnimal:
            raise TypeError('Portal traction retains the actual carriage and animal sources')
        if (self.driver_id not in self.vehicle.occupant_ids or self.animal not in self.vehicle.source.traction_animals
                or self.animal.id in self.vehicle.lost_traction_ids):
            raise ValueError('Portal traction must be physically joined to the current carriage')
        if self.conditions != _animal_conditions(self.vehicle, self.animal):
            raise ValueError('Portal traction must retain its actual own Conditions')

    @property
    def actor_id(self):
        return self.animal.id


def _animal_conditions(vehicle, animal):
    conditions = frozenset(condition for condition, affected in (
        (Condition.STAGGERED, vehicle.staggered_traction_ids),
        (Condition.BLINDED, vehicle.blinded_traction_ids),
    ) if animal.id in affected)
    return ConditionState(conditions)


def initial_vehicle_portal_sides(scene, vehicle):
    """The known position of an initially joined body also locates the chassis."""
    context = scene.faith_context
    if context is None or context.portal_scene is None:
        return (), ()
    from towr.domain.pc_portal_prayer_models import pc_portal_shared_sides
    actors = (*vehicle.occupant_ids, *(animal.id for animal in vehicle.traction_animals))
    facts = tuple(row for row in context.portal_scene.initial_sides if row.actor_id in actors)
    for actor in actors:
        facts = pc_portal_shared_sides(facts, vehicle.id, actor, vehicle.id+':initial-side')
    for actor in actors:
        facts = pc_portal_shared_sides(facts, vehicle.id, actor, vehicle.id+':initial-side')
    return (tuple(row for row in facts if row.actor_id != vehicle.id),
        tuple(row for row in facts if row.actor_id == vehicle.id))


def vehicle_boarding_portal_permitted(state, vehicle, actor):
    """Contact is on one confirmed physical side of each local line."""
    context = state.source.battlefield.faith_context
    if context is None or context.portal_scene is None or not state.faith_actors:
        return True
    from towr.domain.pc_portal_prayer_models import pc_portal_sides
    local = tuple(offer.shape.boundary_id for offer in context.portal_scene.boundaries
        if vehicle.zone_id in offer.shape.zone_ids)
    if not local:
        return True
    chassis = {row.boundary_id: row.side for row in vehicle.portal_sides}
    sides = {(row.boundary_id,row.actor_id): row.side for row in pc_portal_sides(state)}
    return all(boundary in chassis and all(sides.get((boundary,body)) is chassis[boundary]
        for body in (*vehicle.occupant_ids,actor)) for boundary in local)


def vehicle_portal_chassis_after(vehicle, drive, sides):
    """Only a collectively executed drive can change the chassis side."""
    from towr.domain.pc_portal_prayer_models import pc_portal_shared_sides
    # The driver's final side has already been checked for the entire convoy.
    facts = tuple(row for row in sides if row.actor_id == drive.driver_id)
    return tuple(row for row in pc_portal_shared_sides(facts, drive.driver_id, vehicle.source.id,
        drive.id+':chassis-side') if row.actor_id == vehicle.source.id)


def vehicle_portal_subjects(view, drive):
    """Current complete physical group; never invent independent actors for traction."""
    vehicle = vehicle_state(view, drive.vehicle_id)
    if vehicle is None or vehicle.wrecked or drive.driver_id not in vehicle.occupant_ids:
        raise ValueError('Portal vehicle movement requires its actual intact carriage and driver')
    driver = view.battlefield.spatial.placement_for(drive.driver_id)
    vehicle = replace(vehicle, zone_id=driver.zone_id, driver_id=drive.driver_id)
    occupants = (drive.driver_id, *(actor for actor in vehicle.occupant_ids if actor != drive.driver_id))
    if any((placement := view.battlefield.spatial.placement_for(actor)).zone_id != driver.zone_id
            or placement.side_id != driver.side_id for actor in occupants):
        raise ValueError('all actual vehicle occupants must remain physically joined on one side')
    animals = tuple(animal for animal in vehicle.source.traction_animals if animal.id not in vehicle.lost_traction_ids)
    if vehicle.source.kind is not CombatVehicleKind.PUMP_WAGON and (
            len(vehicle.source.traction_animals) != vehicle.source.traction_present or not animals):
        raise ValueError('Portal vehicle movement requires every confirmed actual traction animal')
    return (*tuple((actor, None) for actor in occupants), *tuple(
        (animal.id, PortalVehicleTractionBody(vehicle, drive.driver_id, animal, driver.side_id,
            _animal_conditions(vehicle, animal))) for animal in animals))


def vehicle_portal_sides(view, drive):
    from towr.domain.pc_portal_prayer_models import pc_portal_shared_sides
    subjects = vehicle_portal_subjects(view, drive)
    vehicle = vehicle_state(view, drive.vehicle_id)
    sides = pc_portal_shared_sides((*view.sides,*vehicle.portal_sides),
        drive.driver_id,vehicle.source.id,drive.id+':carriage-side')
    sides = tuple(row for row in sides if row.actor_id!=vehicle.source.id)
    for actor, _ in subjects[1:]:
        sides = pc_portal_shared_sides(sides, drive.driver_id, actor, drive.id+':carriage-side')
    # A known passenger or traction side may be the first actual witness.
    for actor, _ in subjects[1:]:
        sides = pc_portal_shared_sides(sides, drive.driver_id, actor, drive.id+':carriage-side')
    return sides


def vehicle_portal_request(state, drive, route, updates=None, *, close=False):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_portal_prayer_models import (
        PortalMovementBudget, PortalMovementPlan, PortalPhysicalView,
        PortalRouteSegmentRequest, pc_portal_segment_view,
    )
    view = pc_portal_segment_view(state, updates)
    vehicle = vehicle_state(view, drive.vehicle_id)
    view = PortalPhysicalView(view.previous, view.histories, vehicle_portal_sides(view, drive))
    plan = PortalMovementPlan(drive.driver_id, view.round_state, view.battlefield,
        pc_actor_injury(view, drive.driver_id).conditions, vehicle.speed, route,
        (drive.target_id,) if close else (), PortalMovementBudget.FREE if drive.mode is VehicleDriveMode.FREE else PortalMovementBudget.MANOEUVRE)
    return PortalRouteSegmentRequest(drive.id+':portal', view, plan, vehicle_drive=drive)


def vehicle_portal_route_known(state, drive, route):
    from towr.domain.pc_portal_prayer_models import _segment_paths
    try:
        request = vehicle_portal_request(state, drive, route, close=drive.mode is VehicleDriveMode.RAM)
        return _segment_paths(request, allow_missing=True) is not None
    except ValueError:
        return False


def traction_portal_creature(view, actor, attachment):
    """GM VII135/168: canonical Skeletal Steed has mindless Undead Minion."""
    from towr.domain.faith_undead_prayer_models import FaithUndeadCreatureFact, UndeadMind
    context = view.source.battlefield.faith_context
    fact = next((row for row in context.portal_scene.undead_minds if row.actor_id == actor), None)
    skeletal = attachment.animal.kind is CombatMount.SKELETAL_STEED
    if fact is not None and (not skeletal or fact.mind is not UndeadMind.MINDLESS):
        raise ValueError('Portal cannot relabel a confirmed canonical traction animal')
    return (fact or FaithUndeadCreatureFact(context.gm_confirmation_id, actor, UndeadMind.MINDLESS)) if skeletal else None


def validate_vehicle_portal_facts(scene):
    """Only actual joined bodies and their canonical minds can witness carriage sides."""
    from towr.domain.faith_undead_prayer_models import UndeadMind

    context = scene.faith_context
    if context is None or context.portal_scene is None:
        return
    portal = context.portal_scene
    minds = {row.actor_id: row.mind for row in portal.undead_minds}
    for vehicle in scene.combat_vehicles:
        traction_ids = {animal.id for animal in vehicle.traction_animals}
        actors = set(vehicle.occupant_ids) | traction_ids
        for animal in vehicle.traction_animals:
            if animal.id in minds and (animal.kind is not CombatMount.SKELETAL_STEED
                    or minds[animal.id] is not UndeadMind.MINDLESS):
                raise ValueError('Portal cannot relabel a confirmed canonical traction animal')
        if any(traction_ids.intersection(offer.accessible_actor_ids) for offer in portal.boundaries):
            raise ValueError('Portal traction cannot invoke its own Prayer')
        for offer in portal.boundaries:
            sides = {row.side for row in portal.initial_sides
                if row.boundary_id == offer.shape.boundary_id and row.actor_id in actors}
            if len(sides) > 1:
                raise ValueError('actual vehicle occupants and traction cannot begin on contradictory Portal sides')

"""Physical combat vehicle sources and current chassis/crew state, PG V124–126."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING
from towr.domain.movement_models import MovementSpeed
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_mount_models import BARDING_MOUNTS, CombatMount

if TYPE_CHECKING:
    from towr.domain.faith_portal_scene_models import PortalActorSideFact

VEHICLE_RULE_ID = 'RULE-VEHICLE-002:combat-vehicle'
VEHICLE_FAULT_RULE_ID = VEHICLE_RULE_ID + ':fault'
VEHICLE_RAM_RULE_ID = VEHICLE_RULE_ID + ':ram'
VEHICLE_FALL_RULE_ID = VEHICLE_RULE_ID + ':fall'



class CombatVehicleKind(str, Enum):
    TRADE_CART = 'trade_cart'
    LIGHT_CHARIOT = 'light_chariot'
    CHARIOT = 'chariot'
    PERSONAL_COACH = 'personal_coach'
    STAGECOACH = 'stagecoach'
    TRAVELLING_STAGE = 'travelling_stage'
    BAGGAGE_WAGON = 'baggage_wagon'
    PUMP_WAGON = 'pump_wagon'



@dataclass(frozen=True, slots=True)
class CombatVehicleProfile:
    speed: MovementSpeed
    resilience: int
    armoured: bool
    maximum_faults: int
    ram_damage: int
    occupants: int
    minimum_animals: int
    extra_animals: bool = False
    enclosed: bool = False
    railings: bool = False



_PROFILES = {
    CombatVehicleKind.TRADE_CART: CombatVehicleProfile(MovementSpeed.NORMAL,5,False,3,3,6,1),
    CombatVehicleKind.LIGHT_CHARIOT: CombatVehicleProfile(MovementSpeed.FAST,6,True,4,4,2,2,railings=True),
    CombatVehicleKind.CHARIOT: CombatVehicleProfile(MovementSpeed.FAST,7,True,5,5,3,2,True,railings=True),
    CombatVehicleKind.PERSONAL_COACH: CombatVehicleProfile(MovementSpeed.FAST,5,False,4,4,6,2,enclosed=True),
    CombatVehicleKind.STAGECOACH: CombatVehicleProfile(MovementSpeed.FAST,6,False,4,5,8,2,True,enclosed=True),
    CombatVehicleKind.TRAVELLING_STAGE: CombatVehicleProfile(MovementSpeed.NORMAL,5,False,5,3,6,2),
    CombatVehicleKind.BAGGAGE_WAGON: CombatVehicleProfile(MovementSpeed.NORMAL,5,False,6,3,8,2,True),
    CombatVehicleKind.PUMP_WAGON: CombatVehicleProfile(MovementSpeed.NORMAL,6,True,4,5,1,0),
}



def vehicle_profile(kind):
    if type(kind) is not CombatVehicleKind:raise TypeError('vehicle requires its exact printed kind')
    return _PROFILES[kind]



def _identifier(value):
    if type(value) is not str or not value.strip():raise ValueError('vehicle requires actual source identifiers')



def _ids(values):
    if type(values) is not tuple or len(set(values))!=len(values):raise ValueError('vehicle requires distinct immutable actor IDs')
    for value in values:_identifier(value)



def _integer(value,minimum):
    if type(value) is not int or value<minimum:raise ValueError('vehicle requires exact valid counts')



@dataclass(frozen=True,slots=True)
class VehicleTractionAnimal:
    id: str
    kind: CombatMount
    barding: bool=False

    def __post_init__(self):
        _identifier(self.id)
        if type(self.kind) is not CombatMount or self.kind not in (CombatMount.HORSE,CombatMount.BRETONNIAN_WARHORSE,
                CombatMount.ELVEN_STEED,CombatMount.SKELETAL_STEED,CombatMount.GIANT_BOAR,CombatMount.GIANT_WOLF):
            raise ValueError('vehicle traction requires its supported actual animal species')
        if type(self.barding) is not bool:raise TypeError('traction Barding requires exact bool')
        if self.barding and self.kind not in BARDING_MOUNTS:
            raise ValueError('traction Barding requires a compatible horse')


@dataclass(frozen=True,slots=True)
class PcCombatVehicleSource:
    id: str
    gm_confirmation_id: str
    kind: CombatVehicleKind
    driver_id: str
    passenger_ids: tuple[str,...] = ()
    traction_required: int|None = None
    traction_present: int|None = None
    secure_passenger_ids: tuple[str,...] = ()
    initial_faults: int = 0
    initial_speed_loss: int = 0
    initial_ablaze_rating: int = 0
    profile_defeat_disposition: NpcDefeatDisposition = NpcDefeatDisposition.KNOCKED_OUT
    traction_animals: tuple[VehicleTractionAnimal,...]=()

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.driver_id):_identifier(value)
        profile=vehicle_profile(self.kind)
        _ids(self.passenger_ids);_ids(self.secure_passenger_ids)
        if self.driver_id in self.passenger_ids or len(self.passenger_ids)+1>profile.occupants:
            raise ValueError('vehicle exceeds its printed actual occupants')
        if not set(self.secure_passenger_ids)<=set(self.occupant_ids):raise ValueError('secure passenger must actually be on board')
        if self.kind is CombatVehicleKind.PUMP_WAGON:
            if self.traction_required is not None or self.traction_present is not None or self.passenger_ids or self.secure_passenger_ids or self.traction_animals:
                raise ValueError('Pump Wagon propulsion and crew are one Snotling Swarm')
        else:
            _integer(self.traction_required,profile.minimum_animals);_integer(self.traction_present,0)
            if (not profile.extra_animals and self.traction_required!=profile.minimum_animals
                    or self.traction_present>self.traction_required):raise ValueError('carriage needs its confirmed actual team')
        if type(self.traction_animals) is not tuple or any(type(row) is not VehicleTractionAnimal for row in self.traction_animals):
            raise TypeError('traction animals require exact immutable confirmed sources')
        for row in self.traction_animals:replace(row)
        _ids(tuple(row.id for row in self.traction_animals))
        if self.traction_animals and self.traction_present!=len(self.traction_animals):
            raise ValueError('actual declared traction team must match the confirmed physically present count')
        for value in (self.initial_faults,self.initial_speed_loss,self.initial_ablaze_rating):_integer(value,0)
        if self.initial_faults>=profile.maximum_faults or self.initial_speed_loss>self.initial_faults:
            raise ValueError('initial vehicle needs a surviving chassis and confirmed prior faults')
        if type(self.profile_defeat_disposition) is not NpcDefeatDisposition or self.profile_defeat_disposition not in (
                NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            raise ValueError('vehicle fall retains an actual declared NPC harm disposition')

    @property
    def occupant_ids(self):return (self.driver_id,*self.passenger_ids)



class VehicleDriveMode(str, Enum):
    FREE='free'
    MANOEUVRE='manoeuvre'
    RAM='ram'



@dataclass(frozen=True,slots=True)
class PcVehicleDrive:
    id: str
    vehicle_id: str
    round_number: int
    driver_id: str
    destination_zone: int
    mode: VehicleDriveMode
    target_id: str|None=None
    intermediate_zone: int|None=None

    def __post_init__(self):
        for value in (self.id,self.vehicle_id,self.driver_id):_identifier(value)
        _integer(self.round_number,1)
        if type(self.destination_zone) is not int or self.intermediate_zone is not None and type(self.intermediate_zone) is not int:
            raise TypeError('vehicle drive requires exact ground Zone indexes')
        if type(self.mode) is not VehicleDriveMode:raise TypeError('vehicle drive needs its selected movement mode')
        if self.mode is VehicleDriveMode.RAM:_identifier(self.target_id)
        elif self.target_id is not None:raise ValueError('only Ram targets an actual enemy')
        if self.target_id==self.driver_id:raise ValueError('vehicle cannot Ram its own driver')



@dataclass(frozen=True,slots=True)
class PcVehicleAttack:
    id: str
    attacker_id: str
    vehicle_id: str
    round_number: int

    def __post_init__(self):
        for value in (self.id,self.attacker_id,self.vehicle_id):_identifier(value)
        _integer(self.round_number,1)



@dataclass(frozen=True,slots=True)
class PcVehicleLuggageFact:
    vehicle_id: str
    round_number: int
    owner_id: str
    weapon_id: str
    catcher_id: str|None = None

    def __post_init__(self):
        for value in (self.vehicle_id,self.owner_id,self.weapon_id):_identifier(value)
        if self.catcher_id is not None:_identifier(self.catcher_id)
        _integer(self.round_number,1)



class VehicleFaultKind(str, Enum):
    SCRATCHED='scratched'
    ROUGH_RIDE='rough_ride'
    LOST_LUGGAGE='lost_luggage'
    FALLEN_PASSENGER='fallen_passenger'
    LOCOMOTIVE_FAILURE='locomotive_failure'
    WRECK='wreck'



def vehicle_fault_kind(die):
    if type(die) is not int or not 1<=die<=10:raise ValueError('vehicle Fault requires one actual d10')
    return (VehicleFaultKind.SCRATCHED if die<=3 else VehicleFaultKind.ROUGH_RIDE if die<=5 else
        VehicleFaultKind.LOST_LUGGAGE if die<=7 else VehicleFaultKind.FALLEN_PASSENGER if die<=9 else VehicleFaultKind.LOCOMOTIVE_FAILURE)



@dataclass(frozen=True,slots=True)
class PcCombatVehicleState:
    source: PcCombatVehicleSource
    zone_id: str
    occupant_ids: tuple[str,...]
    driver_id: str|None
    faults: int
    speed_loss: int
    ablaze_rating: int
    moving_at_speed: bool=False
    previous_zone_id: str|None=None
    lost_traction_ids: tuple[str,...]=()
    staggered_traction_ids: tuple[str,...]=()
    blinded_traction_ids: tuple[str,...]=()
    portal_sides: tuple[PortalActorSideFact,...]=()
    dry_position: bool=True

    def __post_init__(self):
        if type(self.source) is not PcCombatVehicleSource:raise TypeError('vehicle state needs its exact physical source')
        _identifier(self.zone_id);_ids(self.occupant_ids)
        if self.previous_zone_id is not None:_identifier(self.previous_zone_id)
        if (len(self.occupant_ids)>vehicle_profile(self.source.kind).occupants
                or self.source.kind is CombatVehicleKind.PUMP_WAGON and not set(self.occupant_ids)<=set(self.source.occupant_ids)
                or self.driver_id is not None and self.driver_id not in self.occupant_ids):
            raise ValueError('vehicle state lost its actual occupants or driver')
        for value in (self.faults,self.speed_loss,self.ablaze_rating):_integer(value,0)
        if self.faults>vehicle_profile(self.source.kind).maximum_faults or self.speed_loss>self.faults:
            raise ValueError('vehicle state exceeds physical fault capacity')
        if type(self.moving_at_speed) is not bool:raise TypeError('vehicle speed fact requires exact bool')
        if type(self.dry_position) is not bool:raise TypeError('vehicle dry position requires exact bool')
        _ids(self.lost_traction_ids);_ids(self.staggered_traction_ids);_ids(self.blinded_traction_ids)
        animals={row.id for row in self.source.traction_animals}
        if (not set((*self.lost_traction_ids,*self.staggered_traction_ids,*self.blinded_traction_ids))<=animals
                or set(self.lost_traction_ids)&set((*self.staggered_traction_ids,*self.blinded_traction_ids))):
            raise ValueError('traction loss and Conditions retain their exact actual living team identities')
        if len(self.lost_traction_ids)>self.speed_loss:
            raise ValueError('each lost traction slot has its real locomotive speed impact')
        from towr.domain.faith_portal_scene_models import PortalActorSideFact
        if (type(self.portal_sides) is not tuple or any(type(row) is not PortalActorSideFact
                or row.actor_id!=self.source.id for row in self.portal_sides)
                or len({row.boundary_id for row in self.portal_sides})!=len(self.portal_sides)):
            raise ValueError('vehicle retains one actual chassis side per Portal boundary')
        if self.wrecked and (self.occupant_ids or self.driver_id is not None or self.moving_at_speed or self.ablaze_rating):
            raise ValueError('wrecked vehicle has no active occupants, drive or fire resolution')

    @property
    def wrecked(self):return self.faults==vehicle_profile(self.source.kind).maximum_faults

    @property
    def speed(self):
        if self.wrecked:return None
        profile=vehicle_profile(self.source.kind)
        base=(MovementSpeed.SLOW,MovementSpeed.NORMAL,MovementSpeed.FAST).index(profile.speed)
        missing=0 if self.source.kind is CombatVehicleKind.PUMP_WAGON else self.source.traction_required-self.source.traction_present
        level=base-self.speed_loss-missing
        return None if level<0 else (MovementSpeed.SLOW,MovementSpeed.NORMAL,MovementSpeed.FAST)[level]



def validate_combat_vehicle_scene(scene,player_ids,enemy_ids,max_rounds,*,descriptions=None,generated_ids=()):
    if scene is None:return
    sources=scene.combat_vehicles
    drives=scene.vehicle_drives
    attacks=scene.vehicle_attacks
    luggage=scene.vehicle_luggage
    from towr.domain.pc_vehicle_boarding_models import PcVehicleBoarding,PcVehicleDouse,VehicleBoardingMode
    boardings=getattr(scene,'vehicle_boardings',())
    douses=getattr(scene,'vehicle_douses',())
    for rows,kind in ((sources,PcCombatVehicleSource),(drives,PcVehicleDrive),(attacks,PcVehicleAttack),
            (luggage,PcVehicleLuggageFact),(boardings,PcVehicleBoarding),(douses,PcVehicleDouse)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):raise TypeError('vehicle scene needs exact immutable declarations')
        for row in rows:replace(row)
    ids=tuple(row.id for row in (*sources,*drives,*attacks,*boardings,*douses));_ids(ids)
    sides=(set(player_ids),set(enemy_ids))
    vehicles={row.id:row for row in sources};occupants=tuple(actor for row in sources for actor in row.occupant_ids);_ids(occupants)
    animal_ids=tuple(animal.id for row in sources for animal in row.traction_animals);_ids(animal_ids)
    if set(animal_ids)&set((*vehicles,*player_ids,*enemy_ids)):raise ValueError('traction animal cannot alias a chassis or other combatant')
    eligible={row.id:set(row.occupant_ids) for row in sources}
    boarding_turns=set()
    for row in boardings:
        source=vehicles.get(row.vehicle_id)
        if (source is None or row.round_number>max_rounds or not any({source.driver_id,row.actor_id}<=side for side in sides)
                or source.kind is CombatVehicleKind.PUMP_WAGON and row.actor_id!=source.driver_id):
            raise ValueError('boarding requires its actual compatible vehicle, actor and round')
        turn=(row.actor_id,row.round_number)
        if turn in boarding_turns:raise ValueError('one explicit board or leave each own turn')
        boarding_turns.add(turn)
        if row.mode is VehicleBoardingMode.BOARD:eligible[source.id].add(row.actor_id)
    if set(vehicles)&set((*player_ids,*enemy_ids)):raise ValueError('vehicle chassis cannot alias an actual actor')
    for row in sources:
        if not any(set(row.occupant_ids)<=side for side in sides):raise ValueError('vehicle crew must be actual members of one side')
        if any(eligible[row.id]&{crossing.driver_id,*crossing.passenger_ids} for crossing in scene.chariot_crossings):
            raise ValueError('vehicle crew cannot simultaneously use the separate declared chariot crossing')
        if descriptions is not None:
            for actor in eligible[row.id]:
                source=descriptions.get(actor)
                if source is None:
                    if actor in generated_ids:continue
                    raise ValueError('vehicle occupant requires its actual complete source')
                if getattr(source,'mount',None) is not None or getattr(getattr(source,'enchanted_items',None),'flying_carpet',False):
                    raise ValueError('vehicle occupants cannot also ride a mount')
                swarm=getattr(source,'swarm',None)
                if row.kind is CombatVehicleKind.PUMP_WAGON and (swarm is None or swarm.extermination_successes!=6):
                    raise ValueError('Pump Wagon requires its confirmed Snotling Swarm source')
                if row.kind is not CombatVehicleKind.PUMP_WAGON and swarm is not None:
                    raise ValueError('ordinary carriage requires actual individual occupants')
                from towr.domain.resolution_models import TargetInjuryPolicy
                if getattr(source,'injury_policy',None) is TargetInjuryPolicy.MONSTROSITY or getattr(source,'monstrosity',None) is not None:
                    raise ValueError('ordinary carriage cannot transport a Monstrosity')
                if row.kind is not CombatVehicleKind.PUMP_WAGON:
                    from towr.domain.pc_swarm_environment_models import swarm_environment_skill_profile
                    from towr.domain.test_models import Skill
                    if not hasattr(source,'protection'):
                        swarm_environment_skill_profile(getattr(source,'pc',source),Skill.ENDURANCE)
                    elif not any(option.skill is Skill.ENDURANCE for option in source.protection):
                        raise ValueError('vehicle passenger needs actual Endurance source')
    keys=set()
    for row in drives:
        source=vehicles.get(row.vehicle_id)
        if source is None or row.driver_id not in eligible[row.vehicle_id] or row.round_number>max_rounds:
            raise ValueError('drive requires its actual vehicle, crew and round')
        key=(row.vehicle_id,row.round_number,row.driver_id,row.mode is VehicleDriveMode.FREE)
        if key in keys:raise ValueError('vehicle has one declared free and paid drive each actual turn')
        keys.add(key)
        if row.target_id is not None and not any(row.driver_id in side and row.target_id in other for side,other in (sides,sides[::-1])):
            raise ValueError('Ram requires actual opposing target')
        from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS
        if any(not -3<=zone<=_INITIAL_ZONE_OFFSETS[scene.initial_range]+3 for zone in (row.destination_zone,row.intermediate_zone) if zone is not None):
            raise ValueError('vehicle drive requires actual battlefield ground Zones')
        if descriptions is not None and row.driver_id in descriptions and descriptions[row.driver_id] is not None:
            from towr.domain.pc_swarm_environment_models import swarm_environment_skill_profile
            from towr.domain.test_models import Skill
            driver=descriptions[row.driver_id]
            swarm_environment_skill_profile(getattr(driver,'pc',driver),Skill.DEXTERITY)
    keys=set()
    for row in attacks:
        source=vehicles.get(row.vehicle_id)
        if source is None or row.round_number>max_rounds or not any(source.driver_id in side and row.attacker_id in other for side,other in (sides,sides[::-1])):
            raise ValueError('vehicle attack requires an actual opposing chassis and round')
        key=(row.attacker_id,row.round_number)
        if key in keys:raise ValueError('only one declared vehicle Attack each own turn')
        keys.add(key)
    keys=set()
    for row in luggage:
        source=vehicles.get(row.vehicle_id)
        if source is None or row.round_number>max_rounds or row.owner_id not in eligible[row.vehicle_id] or (
                row.catcher_id is not None and row.catcher_id not in eligible[row.vehicle_id]):
            raise ValueError('luggage belongs to actual passengers on the declared vehicle')
        key=(row.vehicle_id,row.round_number)
        if key in keys:raise ValueError('one explicit luggage choice per vehicle and round')
        keys.add(key)
        if descriptions is not None and row.owner_id in descriptions and descriptions[row.owner_id] is not None:
            owner=descriptions[row.owner_id]
            if row.owner_id in player_ids and hasattr(owner,'pc'):
                from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
                inventory=initial_pc_weapon_inventory(owner)
                if row.weapon_id not in {item.id for item in inventory.items}:raise ValueError('vehicle luggage requires exact actual weapon unit')
            elif callable(getattr(owner,'participant',None)):
                inventory=owner.participant(row.owner_id).state.weapon_inventory
                if inventory is None or row.weapon_id not in {item.id for item in inventory.items}:
                    raise ValueError('vehicle luggage requires exact actual NPC weapon unit')
        if descriptions is not None and row.catcher_id in descriptions and descriptions[row.catcher_id] is not None:
            from towr.domain.pc_swarm_environment_models import swarm_environment_skill_profile
            from towr.domain.test_models import Skill
            catcher=descriptions[row.catcher_id]
            swarm_environment_skill_profile(getattr(catcher,'pc',catcher),Skill.DEXTERITY)
    keys=set()
    for row in douses:
        source=vehicles.get(row.vehicle_id)
        if source is None or row.round_number>max_rounds or row.actor_id not in set((*player_ids,*enemy_ids)):
            raise ValueError('vehicle dousing needs an actual chassis, actor and round')
        key=(row.actor_id,row.round_number)
        if key in keys:raise ValueError('one explicit dousing each own turn')
        keys.add(key)
    from towr.domain.pc_vehicle_traction_models import validate_vehicle_traction_scene
    validate_vehicle_traction_scene(scene,vehicles,eligible,sides,descriptions,max_rounds)
    from towr.domain.pc_vehicle_portal_models import validate_vehicle_portal_facts
    validate_vehicle_portal_facts(scene)



def _sources(state):
    scene=state.source.battlefield
    return () if scene is None else getattr(scene,'combat_vehicles',())



def _events(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_vehicle_models import VEHICLE_PROOFS
    for entry in state.history:
        event=pc_melee_proof_event(entry)
        if type(event) in VEHICLE_PROOFS:
            yield event



def vehicle_state(state,vehicle_id):
    source=next((row for row in _sources(state) if row.id==vehicle_id),None)
    if source is None:return None
    from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS
    zone=_zone(state,0 if source.driver_id in state.source.player_activation_order else
        _INITIAL_ZONE_OFFSETS[state.source.battlefield.initial_range])
    from towr.domain.pc_vehicle_portal_models import initial_vehicle_portal_sides
    _,chassis=initial_vehicle_portal_sides(state.source.battlefield,source)
    water=state.source.battlefield.water
    dry=water is None or all(row.zone_id!=zone or set(source.occupant_ids)<=set(row.initial_dry_actor_ids)
        for row in water.zones)
    current=PcCombatVehicleState(source,zone,source.occupant_ids,source.driver_id,source.initial_faults,
        source.initial_speed_loss,source.initial_ablaze_rating,portal_sides=chassis,dry_position=dry)
    from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
    last_drive_round=None
    for event in _events(state):
        if event.vehicle_id!=vehicle_id:continue
        current=event.after
        if type(event) is PcVehicleDriveProof:last_drive_round=event.drive.round_number
    if current.moving_at_speed and last_drive_round!=state.round_state.round_number:
        current=replace(current,moving_at_speed=False)
    return current



def actor_combat_vehicle(state,actor):
    sources=_sources(state)
    if not sources:return None
    scene=state.source.battlefield
    candidates={row.vehicle_id for row in getattr(scene,'vehicle_boardings',()) if row.actor_id==actor}
    return next((current for source in sources if (actor in source.occupant_ids or source.id in candidates)
        and actor in (current:=vehicle_state(state,source.id)).occupant_ids),None)



def vehicle_blocks_ordinary_move(state,actor):
    return actor_combat_vehicle(state,actor) is not None



def vehicle_passenger_blocks_ranged(state,actor,target):
    vehicle=actor_combat_vehicle(state,target)
    if vehicle is None or vehicle.driver_id==target:return False
    if actor in vehicle.occupant_ids:return False
    return vehicle_profile(vehicle.source.kind).enclosed



def vehicle_passenger_cover(state,actor,target):
    vehicle=actor_combat_vehicle(state,target)
    if vehicle is None or actor in vehicle.occupant_ids:return False
    return vehicle_profile(vehicle.source.kind).railings



def _ready(state):
    return not (state.pending or state.pending_wound is not None or state.magic_pending is not None
        or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions)



def _eligible_actor(state,actor):
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_injury
    from towr.domain.condition_models import Condition
    from towr.domain.pc_apparition_models import apparition_fleeing
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_gullet_models import gullet_containment
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    return (actor in pc_combatant_actor_ids(state) and _available_body(state,actor)
        and not pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)
        and not apparition_fleeing(state,actor) and pit_burial(state,actor) is None
        and gullet_containment(state,actor) is None and active_bilocation_channel(state) is None)



def _zone(state,index):return f'{state.source.facts.zone_id}:zone:{index}'

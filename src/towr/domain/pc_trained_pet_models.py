"""Trained Dogs and Hunting Birds, GM1.1 VII134.

These actual creatures have their own physical state but no combat activation.
Their presence cannot be used as an ordinary direct attack target.
"""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.attack_models import DamageProfile, ResilienceProfile
from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileInjuryState, injury_is_defeated
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.npc_roster_models import NpcDefinition, NpcParticipantSnapshot, NpcParticipantState, NpcProtectionProfile
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import InlineProfile, Skill, TestRequest, TestProfile
from towr.domain.turn_models import CombatSide
from towr.domain.faith_portal_scene_models import PortalActorSideFact

DOG_RULE_ID='RULE-PROFILE-CREATURE-001:mans-best-friend'
HUNTING_BIRD_RULE_ID='RULE-PROFILE-CREATURE-002:high-in-the-sky'


class TrainedPetKind(str, Enum):
    DOG='dog'
    HUNTING_BIRD='hunting_bird'


@dataclass(frozen=True, slots=True)
class TrainedPet:
    owner_id: str
    kind: TrainedPetKind
    gm_confirmation_id: str
    zone_id: str | None = None
    body: BilocationBody | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.owner_id,self.gm_confirmation_id)):
            raise TypeError('trained pet retains its actual owner and GM source')
        if type(self.kind) is not TrainedPetKind or self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('trained pet requires exact kind and optional physical body')
        if self.kind is TrainedPetKind.DOG and self.zone_id is not None:
            raise ValueError('trained Dog follows its actual owner')
        if self.kind is TrainedPetKind.HUNTING_BIRD and (type(self.zone_id) is not str or not self.zone_id.strip()):
            raise ValueError('trained Hunting Bird needs its actual aerial Zone')

    @property
    def actor_id(self):
        return self.owner_id+':pet:'+self.kind.value


def pet_definition(kind):
    dog=kind is TrainedPetKind.DOG
    rule=DOG_RULE_ID if dog else HUNTING_BIRD_RULE_ID
    name,dice,damage=('bite',3,3) if dog else ('raking_talons',2,2)
    attack=NpcAttackProfile(name,rule,Skill.MELEE,InlineProfile(dice,2),DamageProfile(damage),
        RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None)
    protection=NpcProtectionProfile(rule,Skill.ATHLETICS,InlineProfile(3 if dog else 4,3))
    return NpcDefinition('trained-pet:'+kind.value,rule,TargetInjuryPolicy.MINION,1,
        ResilienceProfile(damage),(attack,),(protection,))


@dataclass(frozen=True,slots=True)
class PcPetState:
    source: TrainedPet
    snapshot: NpcParticipantSnapshot
    zone_id: str | None
    fall_source_index: int | None = None
    entries: tuple[tuple[int,str,str], ...] = ()
    dry_position: bool = False
    dry_entries: tuple[tuple[int,str,str], ...] = ()
    portal_sides: tuple[PortalActorSideFact,...] = ()

    def __post_init__(self):
        if type(self.source) is not TrainedPet or type(self.snapshot) is not NpcParticipantSnapshot:
            raise TypeError('pet body retains its exact source and snapshot')
        replace(self.source);replace(self.snapshot)
        state=self.snapshot.state
        if (state.actor_id!=self.source.actor_id or self.snapshot.definition!=pet_definition(self.source.kind)
                or state.wields_weapon or state.holds_shield or state.available_attack_ids):
            raise ValueError('trained pet may not acquire weapons or an actual Attack turn')
        if self.zone_id is not None and (type(self.zone_id) is not str or not self.zone_id.strip()):
            raise TypeError('pet body retains its actual Zone')
        if self.fall_source_index is not None and (self.source.kind is not TrainedPetKind.HUNTING_BIRD
                or type(self.fall_source_index) is not int or self.fall_source_index<0):
            raise TypeError('only a Hunting Bird retains an actual fall source')
        if type(self.entries) is not tuple or any(type(row) is not tuple or len(row)!=3
                or type(row[0]) is not int or row[0]<0 or any(type(zone) is not str or not zone for zone in row[1:])
                or row[1]==row[2] for row in self.entries):
            raise TypeError('trained pet movement retains exact history-indexed Zone transitions')
        if type(self.dry_position) is not bool or type(self.dry_entries) is not tuple or not set(self.dry_entries)<=set(self.entries):
            raise ValueError('pet dry position and passages must retain their actual movement evidence')
        if (type(self.portal_sides) is not tuple or any(type(row) is not PortalActorSideFact or row.actor_id!=self.actor_id
                for row in self.portal_sides) or len({row.boundary_id for row in self.portal_sides})!=len(self.portal_sides)):
            raise ValueError('pet retains one actual physical side per Portal boundary')

    @property
    def actor_id(self):return self.source.actor_id


def validate_trained_pet_scene(scene,last_zone):
    rows=scene.trained_pets
    if type(rows) is not tuple or any(type(row) is not TrainedPet for row in rows):
        raise TypeError('trained pets require immutable typed scene sources')
    if len({row.actor_id for row in rows})!=len(rows):
        raise ValueError('one trained pet per kind and actual owner')
    for row in rows:
        replace(row)
        bilocation=any(item.caster_id==row.owner_id for item in scene.bilocations)
        if bilocation!=(row.body is not None):
            raise ValueError('trained pet needs one explicit body only for a Bilocation owner')
        if row.kind is TrainedPetKind.HUNTING_BIRD:
            if scene.airspace is None:raise ValueError('Hunting Bird requires configured airspace')
            try:index=int(row.zone_id.rsplit(':air:',1)[1])
            except (IndexError,ValueError) as error:raise ValueError('Hunting Bird needs an actual aerial Zone') from error
            if not -3<=index<=last_zone:raise ValueError('Hunting Bird needs an actual aerial Zone')


def validate_trained_pet_actors(scene,actor_ids,arena_id):
    known=set(actor_ids)
    for row in scene.trained_pets:
        if row.owner_id not in known or row.actor_id in known:
            raise ValueError('trained pet requires an actual distinct owner/body identity')
        if row.zone_id is not None and not row.zone_id.startswith(arena_id+':air:'):
            raise ValueError('Hunting Bird aerial Zone must belong to this battlefield')


def initial_pc_pets(source,battlefield=None):
    scene=source.battlefield
    if scene is None or not scene.trained_pets:return ()
    opposing=set(source.enemy_activation_order)
    if battlefield is None:
        from towr.domain.pc_battlefield_models import build_pc_initial_battlefield
        battlefield=build_pc_initial_battlefield(source)
    context=scene.faith_context
    portal=None if context is None else context.portal_scene
    sides=() if portal is None else portal.initial_sides
    if portal is not None:
        from towr.domain.pc_vehicle_portal_models import initial_vehicle_portal_sides
        bank={(row.boundary_id,row.actor_id):row for row in sides}
        for vehicle in scene.combat_vehicles:
            bodies,_=initial_vehicle_portal_sides(scene,vehicle)
            bank.update(((row.boundary_id,row.actor_id),row) for row in bodies)
        sides=tuple(bank.values())
    result=[]
    for row in scene.trained_pets:
        definition=pet_definition(row.kind)
        side=CombatSide.OPPOSITION if row.owner_id in opposing else CombatSide.PLAYERS_AND_ALLIES
        snapshot=NpcParticipantSnapshot(definition,NpcParticipantState(row.actor_id,definition.id,side,
            ProfileInjuryState(0,1),(),definition.resilience,False,False))
        if row.kind is TrainedPetKind.HUNTING_BIRD:
            zone=row.zone_id
        elif row.body is BilocationBody.SECOND:
            zone=None
        else:
            zone=battlefield.spatial.placement_for(row.owner_id).zone_id
        dry=(row.kind is TrainedPetKind.DOG and (row.owner_id,zone) in battlefield.dry_water_positions)
        pet_sides=() if row.kind is not TrainedPetKind.DOG or zone is None else tuple(
            replace(fact,id=row.actor_id+':initial:'+fact.boundary_id,actor_id=row.actor_id)
            for fact in sides if fact.actor_id==row.owner_id)
        result.append(PcPetState(row,snapshot,zone,dry_position=dry,portal_sides=pet_sides))
    return tuple(result)


def validate_pc_pets(state):
    initial=initial_pc_pets(state.source)
    rows=state.pets
    if (type(rows) is not tuple or any(type(row) is not PcPetState for row in rows)
            or tuple(row.source for row in rows)!=tuple(row.source for row in initial)):
        raise ValueError('pet bank changed its actual source-ordered bodies')
    for actual,original in zip(rows,initial):
        replace(actual)
        if actual.snapshot.state.side is not original.snapshot.state.side:
            raise ValueError('pet body changed its admitted owner side')
        if actual.snapshot.state.current_resilience!=original.snapshot.state.current_resilience:
            raise ValueError('trained pet resilience cannot invent equipment')
        if actual.zone_id is not None and not state.battlefield.spatial.graph.contains(actual.zone_id):
            raise ValueError('trained pet body requires an actual battlefield Zone')
        if actual.fall_source_index is not None and (actual.fall_source_index>=len(state.history)
                or actual.zone_id not in dict(state.battlefield.air_to_ground)):
            raise ValueError('Hunting Bird fall requires its actual aerial source history')
        prior=original.zone_id
        indices=[]
        for index,origin,destination in actual.entries:
            if (index>=len(state.history) or prior is not None and prior!=origin
                    or not all(state.battlefield.spatial.graph.contains(zone) for zone in (origin,destination))):
                raise ValueError('pet movement entries must extend their actual physical prefix')
            prior=destination;indices.append(index)
        if indices!=sorted(indices) or actual.entries and prior!=actual.zone_id:
            raise ValueError('pet movement entries lost their actual chronological position')


def pc_pet(state,actor):
    return next((row for row in getattr(state,'pets',()) if row.actor_id==actor),None)


def pet_owner_placement(state,pet):
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement, bilocation_body_targets
    owner=pet.source.owner_id
    if pet.source.body is None:return owner
    if not bilocation_body_targets(state,owner):
        # A declared future second body is not physically present until its
        # creation. An actual revealed body cannot continue supplying a dog.
        from towr.domain.pc_bilocation_combat import surviving_bilocation_target
        if surviving_bilocation_target(state,owner) is None:
            return owner if pet.source.body is BilocationBody.FIRST else None
    return declared_bilocation_placement(state,owner,pet.source.body)


def pet_zone(state,pet):
    return pet.zone_id


def _owner_zone(state,pet):
    placement=pet_owner_placement(state,pet)
    return next((row.zone_id for row in state.battlefield.spatial.placements
        if row.entity_id==placement),None)


def dog_close_to_owner(state,pet):
    from towr.domain.pc_gullet_models import gullet_containment
    from towr.domain.pc_water_movement_models import dry_water_position,water_scene
    owner=pet_owner_placement(state,pet)
    scene=water_scene(state)
    same_surface=(scene is None or not any(row.zone_id==pet.zone_id for row in scene.zones)
        or dry_water_position(state,owner,pet.zone_id)==pet.dry_position)
    return (pet.source.kind is TrainedPetKind.DOG and pet.zone_id is not None and same_surface
        and _owner_zone(state,pet)==pet.zone_id
        and dog_portal_contact(state,pet,owner)
        and gullet_containment(state,pet_owner_placement(state,pet)) is None)


def dog_portal_contact(state,pet,owner):
    context=state.source.battlefield.faith_context
    if context is None or context.portal_scene is None:return True
    relevant=tuple(offer.shape.boundary_id for offer in context.portal_scene.boundaries
        if pet.zone_id in offer.shape.zone_ids)
    if not relevant:return True
    from towr.domain.pc_portal_prayer_models import pc_portal_sides
    known={row.boundary_id:row.side for row in pet.portal_sides}
    owner_sides={row.boundary_id:row.side for row in pc_portal_sides(state) if row.actor_id==owner}
    return all(boundary in known and owner_sides.get(boundary) is known[boundary] for boundary in relevant)


def following_dogs(state,actor):
    return tuple(pet for pet in state.pets if not injury_is_defeated(pet.snapshot.state.injury)
        and dog_close_to_owner(state,pet) and pet_owner_placement(state,pet)==actor
        and not any(pet.snapshot.state.injury.conditions.has(value) for value in (
            Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN)))


def refresh_pet_positions(before,proof,updates):
    """Keep the one actual Dog near its ground-based owner after ordinary movement."""
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    if not before.pets:return
    after=MorrPhysicalView(before,updates)
    if (before.battlefield==after.battlefield and before.pets==after.pets
            and not any(row.zone_id is None for row in after.pets)):
        return
    current={pet.actor_id:pet for pet in after.pets}
    old={pet.actor_id:pet for pet in before.pets}
    from towr.domain.pc_water_hazard_models import _movement_segments
    from towr.domain.pc_spatial_miscast_models import miscast_transport_from_proof
    from towr.domain.pc_bilocation_combat import BILOCATION_PROOFS
    from towr.domain.pc_gullet_models import gullet_containment
    segments=_movement_segments(proof)
    history_index=len(after.history)-1
    for pet in after.pets:
        if pet.source.kind is TrainedPetKind.HUNTING_BIRD:
            injury=pet.snapshot.state.injury
            if (pet.zone_id in dict(after.battlefield.air_to_ground) and pet.fall_source_index is None
                    and (injury_is_defeated(injury) or injury.conditions.has(Condition.PRONE))):
                current[pet.actor_id]=replace(pet,fall_source_index=len(after.history)-1)
            continue
        if pet.source.kind is not TrainedPetKind.DOG or injury_is_defeated(pet.snapshot.state.injury):
            continue
        zone=_owner_zone(after,pet)
        if (zone is None or battlefield_is_midair(after.battlefield,zone,zone=True)
                or gullet_containment(after,pet_owner_placement(after,pet)) is not None):
            continue
        previous=old[pet.actor_id]
        if previous.zone_id is None and _owner_zone(before,previous) is None:
            from towr.domain.pc_bilocation_combat import PcBilocationAppearance
            if type(proof) is not PcBilocationAppearance:continue
            owner=pet_owner_placement(after,pet)
            context=after.source.battlefield.faith_context
            facts=()
            if context is not None and context.portal_scene is not None:
                from towr.domain.pc_portal_prayer_models import pc_portal_sides
                facts=tuple(replace(fact,id=pet.actor_id+':appearance:'+fact.boundary_id,actor_id=pet.actor_id)
                    for fact in pc_portal_sides(after) if fact.actor_id==owner)
            current[pet.actor_id]=replace(pet,zone_id=zone,dry_position=(owner,zone) in after.battlefield.dry_water_positions,portal_sides=facts)
            continue
        # The ordered movement owner handles its own per-edge pet swimming.
        if segments or miscast_transport_from_proof(proof) is not None or not _ordinary_pet_follow_source(proof):
            continue
        if (previous in following_dogs(before,pet_owner_placement(before,previous))
                and pet.zone_id==previous.zone_id and zone!=previous.zone_id):
            from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
            dry=type(proof) is PcVehicleDriveProof and (pet_owner_placement(after,pet),zone) in after.battlefield.dry_water_positions
            current[pet.actor_id]=replace(pet,zone_id=zone,dry_position=dry)
    updates['pets']=tuple(current[pet.actor_id] for pet in after.pets)
    # Record actual completed changes only. A paused or blocked edge grants no
    # automatic pet exposure merely because its owner attempted the move.
    result=[]
    for pet in updates['pets']:
        previous=old[pet.actor_id]
        if previous.zone_id is not None and pet.zone_id!=previous.zone_id:
            entries=[]
            origin=previous.zone_id
            for segment in segments:
                # The segment's immutable before and after pet bank supports
                # each actual water edge independently from its master's price.
                for row in segment.updates.get('pets',()):
                    if row.actor_id!=pet.actor_id or row.zone_id==origin:continue
                    route=segment.completed_zone_ids
                    if row.zone_id in route and origin==segment.request.plan.previous.spatial.placement_for(
                            segment.request.plan.actor_id).zone_id:
                        for destination in route[:route.index(row.zone_id)+1]:
                            entries.append((history_index,origin,destination));origin=destination
                    else:
                        entries.append((history_index,origin,row.zone_id));origin=row.zone_id
            if not segments and pet.source.kind is TrainedPetKind.DOG and type(proof) not in BILOCATION_PROOFS:
                from towr.domain.pc_petty_hazard_models import _entered_zones_for_proof
                actor=pet_owner_placement(before,previous)
                for mover,_,path in _entered_zones_for_proof(proof,before.battlefield,after.battlefield):
                    if mover!=actor:continue
                    for destination in path:
                        if origin==destination:continue
                        entries.append((history_index,origin,destination));origin=destination
            if origin!=pet.zone_id:entries.append((history_index,origin,pet.zone_id))
            from towr.domain.pc_water_movement_models import dry_water_edge
            from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
            from towr.domain.pc_portal_prayer_models import PortalMovementBudget
            dry_entries=tuple(entry for entry in entries if dry_water_edge(before,entry[1],entry[2]) and (
                type(proof) is PcVehicleDriveProof or segments and all(segment.request.plan.budget is not PortalMovementBudget.FORCED for segment in segments)))
            pet=replace(pet,entries=(*previous.entries,*entries),dry_entries=(*previous.dry_entries,*dry_entries))
        result.append(pet)
    updates['pets']=tuple(result)


def _ordinary_pet_follow_source(proof):
    """Only actual voluntary ground movement may move a passive Dog."""
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof,PcBattlefieldRunProof,PcBattlefieldCarefulProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    from towr.domain.pc_give_ground_models import PcGiveGroundProof
    from towr.domain.pc_bitter_stagger_models import PcBitterGiveGroundProof
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
    from towr.domain.pc_beast_movement_models import PcBeastMovementProof
    from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_shield_models import PcShieldApproachProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponApproachProof
    from towr.domain.pc_weighted_net_models import PcNetApproachProof
    return type(proof) in (PcBattlefieldMoveProof,PcBattlefieldChargeProof,PcBattlefieldRunProof,
        PcBattlefieldCarefulProof,PcBrokenMoveProof,PcBrokenRunProof,PcGiveGroundProof,PcBitterGiveGroundProof,
        PcFeignedFlightProof,PcChariotControlProof,PcVehicleDriveProof,PcBeastMovementProof,
        PcFaithFreeMoveResult,PcShortSizeHidingProof,PcTerrainTraversalProof,PcShieldApproachProof,
        PcBriarrootWeaponApproachProof,PcNetApproachProof)


def physically_present_pets(state):
    return tuple(row for row in getattr(state,'pets',())
        if not injury_is_defeated(row.snapshot.state.injury) and pet_zone(state,row) is not None)


def physical_area_targets(state,actor_ids,*,origin=None):
    from towr.domain.pc_bilocation_combat import physical_spell_targets
    from towr.domain.pc_gullet_models import gullet_area_target_allowed
    return tuple(target for target in (*physical_spell_targets(state,actor_ids),
        *(row.actor_id for row in physically_present_pets(state))) if gullet_area_target_allowed(state,origin,target))


def area_target_zone(state,actor):
    pet=pc_pet(state,actor)
    if pet is not None:return pet_zone(state,pet)
    return state.battlefield.spatial.placement_for(actor).zone_id


def area_target_range(state,first,second):
    from towr.domain.pc_battlefield_models import battlefield_range,_zone_distance
    first_pet,second_pet=pc_pet(state,first),pc_pet(state,second)
    if first_pet is None and second_pet is None:return battlefield_range(state.battlefield,first,second)
    first_position=pet_owner_placement(state,first_pet) if first_pet is not None and dog_close_to_owner(state,first_pet) else first
    second_position=pet_owner_placement(state,second_pet) if second_pet is not None and dog_close_to_owner(state,second_pet) else second
    if ((first_pet is None or dog_close_to_owner(state,first_pet))
            and (second_pet is None or dog_close_to_owner(state,second_pet))):
        return battlefield_range(state.battlefield,first_position,second_position)
    distance=_zone_distance(state.battlefield.spatial.graph,area_target_zone(state,first),area_target_zone(state,second))
    return (RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG,
        RangedWeaponRange.EXTREME)[min(distance,3)]


def hunting_bird_observation(state,owner,target,test_id):
    pet=pc_pet(state,owner+':pet:hunting_bird')
    if (pet is None or pet_owner_placement(state,pet)!=owner or injury_is_defeated(pet.snapshot.state.injury)
            or pet.zone_id not in dict(state.battlefield.air_to_ground)):return None
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions=pet.snapshot.state.injury.conditions
    if any(conditions.has(row) for row in (Condition.BLINDED,Condition.DEFENCELESS,Condition.BROKEN,Condition.PRONE)):
        return None
    master=pc_actor_injury(state,owner)
    if injury_is_defeated(master) or master.conditions.has(Condition.DEAFENED):return None
    scene=state.source.battlefield
    if any(row.observer_id==pet.actor_id and row.target_id==target and not row.visible for row in scene.visibility):return None
    zone=area_target_zone(state,target)
    if scene.crystal_columns:
        from towr.domain.pc_spatial_illusion_models import columns_between
        if columns_between(state,pet.zone_id,zone):return None
    from towr.domain.pc_scene_feature_models import scene_light_allows_sight
    if not scene_light_allows_sight(state,pet.actor_id,zone,area_target_range(state,pet.actor_id,target)):return None
    return pet,pet_physical_test(state,pet,test_id+':'+pet.actor_id,Skill.AWARENESS)


def hunting_bird_available(state,owner,target):
    return hunting_bird_observation(state,owner,target,'hunting-bird:availability') is not None


def dog_prevents_give_ground(state,actor,skill):
    if skill not in (Skill.MELEE,Skill.BRAWN):return False
    pet=pc_pet(state,actor+':pet:dog')
    if (pet is None or injury_is_defeated(pet.snapshot.state.injury)
            or pet_owner_placement(state,pet)!=actor or not dog_close_to_owner(state,pet)):return False
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions=pc_actor_injury(state,actor).conditions
    animal=pet.snapshot.state.injury.conditions
    return (not conditions.has(Condition.STAGGERED)
        and not any(animal.has(row) for row in (Condition.BROKEN,Condition.PRONE,Condition.DEFENCELESS)))


def pet_physical_test(state,pet,test_id,skill):
    dog=pet.source.kind is TrainedPetKind.DOG
    if skill is Skill.AWARENESS:profile=TestProfile(4,3 if dog else 4)
    elif skill is Skill.ATHLETICS:profile=TestProfile(3 if dog else 4,3)
    elif skill in (Skill.ENDURANCE,Skill.SURVIVAL):profile=TestProfile(3 if dog else 2,1)
    elif skill is Skill.WILLPOWER:profile=TestProfile(2 if dog else 1,2 if dog else 1)
    elif skill is Skill.MELEE:profile=TestProfile(3 if dog else 2,2)
    else:raise ValueError('pet physical Test requires its actual book Skill')
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    from towr.domain.test_models import QualityModifier,TestQuality
    dice,qualities=pc_ongoing_test_modifiers(state,pet.actor_id,skill)
    conditions=pet.snapshot.state.injury.conditions
    if conditions.has(Condition.DRAINED):
        dice=tuple(row for row in dice if row.amount<=0)
        qualities=tuple(row for row in qualities if row.quality is not TestQuality.GLORIOUS)
    if conditions.has(Condition.BLINDED) and skill not in (Skill.ENDURANCE,Skill.WILLPOWER):
        qualities=(*qualities,QualityModifier('RULE-HEALTH-008:blinded',TestQuality.GRIM))
    return TestRequest(test_id,profile,dice,qualities)

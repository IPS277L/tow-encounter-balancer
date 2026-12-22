"""Ground carriage's actual declared traction animals; damage to leashed team is a Fault (PG V125)."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING
from towr.domain.pc_vehicle_source_models import (_identifier,_integer,_ids,_ready,_eligible_actor,_events,
    _sources,vehicle_state,PcCombatVehicleState,VehicleTractionAnimal,VEHICLE_RULE_ID)
from towr.domain.condition_models import Condition
from towr.domain.turn_models import CombatActionKind

if TYPE_CHECKING:
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.pc_vehicle_source_models import PcVehicleDrive
    from towr.domain.test_models import TestRequest,TestResult
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.turn_models import ActionExecutionReceipt


@dataclass(frozen=True,slots=True)
class PcVehicleAnimalAttack:
    id: str
    vehicle_id: str
    round_number: int
    driver_id: str
    animal_id: str
    target_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.id,self.vehicle_id,self.driver_id,self.animal_id,self.target_id,self.gm_confirmation_id):_identifier(value)
        _integer(self.round_number,1)
        if self.driver_id==self.target_id:raise ValueError('traction attack requires another actual target')


@dataclass(frozen=True,slots=True)
class PcVehicleTractionLoss:
    vehicle_id: str
    round_number: int
    animal_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.vehicle_id,self.animal_id,self.gm_confirmation_id):_identifier(value)
        _integer(self.round_number,1)


@dataclass(frozen=True,slots=True)
class PcVehicleSkittish:
    id: str
    vehicle_id: str
    round_number: int
    driver_id: str
    animal_ids: tuple[str,...]
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.id,self.vehicle_id,self.driver_id,self.gm_confirmation_id):_identifier(value)
        _integer(self.round_number,1);_ids(self.animal_ids)
        if not self.animal_ids:raise ValueError('skittish control needs its actual frightened team')


@dataclass(frozen=True,slots=True)
class PcVehicleTractionRecovery:
    id: str
    vehicle_id: str
    round_number: int
    driver_id: str
    animal_id: str
    gm_confirmation_id: str
    condition: Condition=Condition.STAGGERED

    def __post_init__(self):
        for value in (self.id,self.vehicle_id,self.driver_id,self.animal_id,self.gm_confirmation_id):_identifier(value)
        _integer(self.round_number,1)
        if self.condition not in (Condition.STAGGERED,Condition.BLINDED) or type(self.condition) is not Condition:
            raise ValueError('traction recovery permits actual Staggered or Blinded')


def traction_animal(vehicle,identifier):
    return next((row for row in vehicle.source.traction_animals if row.id==identifier and identifier not in vehicle.lost_traction_ids),None)


def validate_vehicle_traction_scene(scene,vehicles,eligible,sides,descriptions,max_rounds):
    fields=((getattr(scene,'vehicle_animal_attacks',()),PcVehicleAnimalAttack),
        (getattr(scene,'vehicle_traction_losses',()),PcVehicleTractionLoss),
        (getattr(scene,'vehicle_skittish',()),PcVehicleSkittish),
        (getattr(scene,'vehicle_traction_recoveries',()),PcVehicleTractionRecovery))
    if not any(rows for rows,_ in fields):return
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.test_models import Skill
    seen=set()
    for rows,kind in fields:
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):raise TypeError('traction scene needs exact immutable declarations')
        used=set()
        for row in rows:
            replace(row)
            source=vehicles.get(row.vehicle_id)
            if source is None or row.round_number>max_rounds:
                raise ValueError('traction declaration requires its actual vehicle and round')
            identifiers=row.animal_ids if kind is PcVehicleSkittish else (row.animal_id,)
            if not set(identifiers)<={animal.id for animal in source.traction_animals}:
                raise ValueError('traction action must name its actual declared animals')
            if kind is PcVehicleTractionLoss:
                key=(row.vehicle_id,row.round_number)
            else:
                key=(row.driver_id,row.round_number)
                if row.driver_id not in eligible[row.vehicle_id]:raise ValueError('traction action requires actual eligible driver')
                if row.id in seen:raise ValueError('traction declarations require unique IDs')
                seen.add(row.id)
            if key in used:raise ValueError('one explicit traction event of this type per round and owner')
            used.add(key)
            if kind is PcVehicleAnimalAttack and not any(row.driver_id in side and row.target_id in other for side,other in (sides,sides[::-1])):
                raise ValueError('traction attack requires actual opposing target')
            if kind is PcVehicleSkittish and descriptions is not None and row.driver_id in descriptions and descriptions[row.driver_id] is not None:
                description=descriptions[row.driver_id]
                distract_skill_profile(getattr(description,'pc',description),Skill.LEADERSHIP,
                    definition=description if hasattr(description,'protection') else None)


def selected_vehicle_animal_attack(state,*,paid=False):
    if not _sources(state) or not _ready(state):return None
    scene=state.source.battlefield
    offers=getattr(scene,'vehicle_animal_attacks',())
    if not offers:return None
    turn=state.round_state.active_turn
    if turn is None or (not turn.action_slots if paid else bool(turn.action_slots)):return None
    if paid and (turn.action_slots[-1].closed or turn.action_slots[-1].declaration.kind is not CombatActionKind.ATTACK):return None
    actor=turn.actor_id
    if not _eligible_actor(state,actor):return None
    from towr.domain.pc_actor_models import pc_actor_injury,pc_attack_target_ids
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.pc_mount_companion_sources import mount_companion_profile
    from towr.domain.test_models import Skill
    from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
    if pc_actor_injury(state,actor).conditions.has(Condition.PRONE) or not oath_allows_attack(state,actor,Skill.MELEE):return None
    used={row.weapon_intent.vehicle_animal.id for raw in state.history if type(row:=pc_melee_proof_event(raw)) is PcAttackProof
        and row.weapon_intent.vehicle_animal is not None}
    for offer in offers:
        if (offer.id in used or offer.driver_id!=actor or offer.round_number!=state.round_state.round_number
                or offer.target_id not in pc_attack_target_ids(state,actor)):continue
        vehicle=vehicle_state(state,offer.vehicle_id)
        if vehicle is None or vehicle.wrecked or actor not in vehicle.occupant_ids:continue
        if vehicle.driver_id not in (None,actor):continue
        animal=traction_animal(vehicle,offer.animal_id)
        if animal is None or pc_enemy_range(state,actor,offer.target_id) is not RangedWeaponRange.CLOSE:continue
        if platter_prevents_violence(state,actor,offer.target_id) or scene_attack_visibility(state,actor,offer.target_id,Skill.MELEE).column_blocks_attack:continue
        return offer,vehicle,animal,mount_companion_profile(animal.kind,barding=animal.barding).definition.attacks[0]
    return None


def vehicle_traction_loss(state,vehicle):
    offer=next((row for row in getattr(state.source.battlefield,'vehicle_traction_losses',())
        if row.vehicle_id==vehicle.source.id and row.round_number==state.round_state.round_number
        and traction_animal(vehicle,row.animal_id) is not None),None)
    if offer is None:return vehicle
    return replace(vehicle,lost_traction_ids=(*vehicle.lost_traction_ids,offer.animal_id),
        staggered_traction_ids=tuple(row for row in vehicle.staggered_traction_ids if row!=offer.animal_id),
        blinded_traction_ids=tuple(row for row in vehicle.blinded_traction_ids if row!=offer.animal_id))


def build_vehicle_animal_intent(state,selected):
    from towr.domain.pc_vehicle_drive_models import vehicle_attack_protection_intent
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
    offer,vehicle,animal,profile=selected
    slots=state.round_state.active_turn.action_slots
    identifier=pc_melee_action_id(state,offer.driver_id)+(f':attack{len(slots)}' if len(slots)>1 else '')
    skill,use,protection=vehicle_attack_protection_intent(state,offer.driver_id,offer.target_id,identifier)
    return PcAttackWeaponIntent(identifier,offer.driver_id,offer.target_id,profile.skill,None,skill,use,protection,
        natural_attack=profile,vehicle_animal=offer)


def prepare_vehicle_animal_kernel(state,intent,action_id,charge):
    from towr.domain._pc_projection_common import _same
    from towr.domain.test_models import TestRequest,DiceModifier
    from towr.domain.pc_vehicle_drive_models import prepare_vehicle_attack_kernel
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_allows_outnumbering
    from towr.domain.pc_npc_ability_models import pc_npc_allows_enemy_higher_ground
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_npc_psychology_models import npc_psychology_attack_test
    from towr.domain.pc_gauntlet_models import gauntlet_attack_test
    selected=selected_vehicle_animal_attack(state,paid=bool(state.round_state.active_turn.action_slots))
    if selected is None or charge is not None or intent.action_id!=action_id:
        raise ValueError('traction attack requires its actual ordinary action and available animal')
    _same(intent,build_vehicle_animal_intent(state,selected),'traction attack changed its confirmed animal/profile or target')
    offer,vehicle,animal,profile=selected
    actor,target=offer.driver_id,offer.target_id
    modifiers=[]
    if state.source.facts.outnumbering_bonus_approved and pc_battlefield_allows_outnumbering(state,actor,target_id=target):
        modifiers.append(DiceModifier('RULE-COMBAT-007:outnumbering',1))
    if pc_actor_injury(state,target).conditions.has(Condition.PRONE) and (target in state.source.pc_activation_order
            or pc_npc_allows_enemy_higher_ground(pc_actor_npc_snapshot(state,target).definition)):
        modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground',1))
    test=TestRequest(action_id+':attack',profile.test_profile,tuple(modifiers))
    test=npc_psychology_attack_test(state,target,gauntlet_attack_test(state,actor,target,test))
    return prepare_vehicle_attack_kernel(state,intent,action_id,test,profile.damage,animal.id in vehicle.staggered_traction_ids)


@dataclass(frozen=True,slots=True)
class PcVehicleTractionExposureProof:
    intent: PcAttackWeaponIntent
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    round_number: int
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState

    @property
    def vehicle_id(self):return self.before.source.id
    @property
    def actor_id(self):return self.intent.actor_id
    @property
    def id(self):return self.intent.action_id+':traction-glamourweave'


def expected_vehicle_traction_exposure(state,intent):
    from towr.domain.pc_talisman_models import actor_has_talisman
    from towr.domain.talisman_models import TalismanKind
    from towr.domain.pc_ongoing_lifetime_models import elapsed_spell_days
    offer=intent.vehicle_animal
    if offer is None or not actor_has_talisman(state,offer.target_id,TalismanKind.GLAMOURWEAVE):return None
    vehicle=vehicle_state(state,offer.vehicle_id)
    if vehicle is None or traction_animal(vehicle,offer.animal_id) is None:return None
    previous=next((event for event in _events(state) if type(event) is PcVehicleTractionExposureProof
        and event.intent.vehicle_animal.animal_id==offer.animal_id and event.intent.target_id==offer.target_id
        and not elapsed_spell_days(state,event.round_number)),None)
    if previous is not None:return None
    after=replace(vehicle,blinded_traction_ids=tuple(dict.fromkeys((*vehicle.blinded_traction_ids,offer.animal_id))))
    return PcVehicleTractionExposureProof(intent,vehicle,after,state.round_state.round_number,state.battlefield,state.battlefield)


@dataclass(frozen=True,slots=True)
class PcVehicleTractionStaggerProof:
    attack_id: str
    actor_id: str
    animal_id: str
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState

    @property
    def vehicle_id(self):return self.before.source.id
    @property
    def id(self):return self.attack_id+':traction-stagger'


def pending_vehicle_traction_stagger(state):
    from towr.domain.resolution_models import AttackerStaggerRequest
    if not _sources(state) or not getattr(state.source.battlefield,'vehicle_animal_attacks',()) or not state.pending or type(state.pending[0]) is not AttackerStaggerRequest:return None
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
    attack=latest_pc_kernel_attack(state)
    if type(attack) is not PcAttackProof or attack.weapon_intent.vehicle_animal is None:return None
    offer=attack.weapon_intent.vehicle_animal
    vehicle=vehicle_state(state,offer.vehicle_id)
    if vehicle is None or offer.animal_id in vehicle.staggered_traction_ids:
        raise ValueError('traction miss must retain its actual available unstaggered animal')
    after=replace(vehicle,staggered_traction_ids=(*vehicle.staggered_traction_ids,offer.animal_id))
    return PcVehicleTractionStaggerProof(attack.request.kernel_request.attack.id,offer.driver_id,offer.animal_id,
        vehicle,after,state.battlefield,state.battlefield)


@dataclass(frozen=True,slots=True)
class PcVehicleTractionRecoveryProof:
    offer: PcVehicleTractionRecovery
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    receipt: ActionExecutionReceipt
    test: TestRequest|None
    result: TestResult|None
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState

    @property
    def vehicle_id(self):return self.offer.vehicle_id
    @property
    def actor_id(self):return self.offer.driver_id
    @property
    def id(self):return self.offer.id+':traction-recover'


def selected_vehicle_traction_recovery(state,*,paid=False):
    if not _sources(state) or not _ready(state):return None
    from towr.domain.pc_vehicle_boarding_models import _recover_slot
    offers=getattr(state.source.battlefield,'vehicle_traction_recoveries',())
    turn=state.round_state.active_turn
    if not offers or turn is None or not _recover_slot(state,paid):return None
    actor=turn.actor_id
    if not _eligible_actor(state,actor):return None
    used={row.offer.id for row in _events(state) if type(row) is PcVehicleTractionRecoveryProof}
    for offer in offers:
        if offer.id in used or offer.driver_id!=actor or offer.round_number!=state.round_state.round_number:continue
        vehicle=vehicle_state(state,offer.vehicle_id)
        if vehicle is None or vehicle.wrecked or actor not in vehicle.occupant_ids or vehicle.driver_id not in (None,actor):continue
        animal=traction_animal(vehicle,offer.animal_id)
        if animal is None or animal.id not in (vehicle.staggered_traction_ids if offer.condition is Condition.STAGGERED else vehicle.blinded_traction_ids):continue
        return offer,vehicle,animal
    return None


def vehicle_traction_recovery_test(selected):
    offer,vehicle,animal=selected
    if offer.condition is Condition.STAGGERED:return None
    from towr.domain.pc_mount_companion_sources import mount_companion_profile
    from towr.domain.test_models import Skill,TestRequest,TestProfile
    profile=mount_companion_profile(animal.kind,barding=animal.barding)
    return TestRequest(offer.id+':awareness',TestProfile(profile.characteristic_for_skill(Skill.AWARENESS),profile.skill_rating(Skill.AWARENESS)))


def complete_vehicle_traction_recovery(state,selected,result):
    from towr.domain.pc_melee_result_models import _test_result
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.turn_models import ActionExecutionReceipt
    offer,vehicle,animal=selected;actor=offer.driver_id
    test=vehicle_traction_recovery_test(selected)
    if test is None:
        if result is not None:raise ValueError('ordinary Staggered Recover has no Test')
    else:_test_result(test,result)
    changes={}
    if test is None or result.succeeded:
        bank='staggered_traction_ids' if offer.condition is Condition.STAGGERED else 'blinded_traction_ids'
        changes[bank]=tuple(row for row in getattr(vehicle,bank) if row!=animal.id)
    after=replace(vehicle,**changes)
    turn=state.round_state.active_turn;slot=turn.action_slots[-1]
    receipt=ActionExecutionReceipt(offer.id+':recover',VEHICLE_RULE_ID+':traction-recover',offer.id,offer.id,
        actor,state.round_state.round_number,slot.index,slot.declaration)
    updates={'round_state':replace(state.round_state,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],replace(slot,execution=receipt))))}
    injury=pc_injury_after_hand_use(state,actor,CombatActionKind.RECOVER,())
    if offer.condition is Condition.STAGGERED:
        # Standard Recover can also take its own applicable Prone and Miscast
        # benefits while its Staggered benefit goes to the confirmed animal.
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
        from towr.domain.pc_magic_models import external_magic_conditions
        from towr.domain.pc_necromancy_battlefield_models import dwellers_prevent_standing
        from towr.domain.pc_heavy_wound_models import has_ongoing_condition,add_critical,restriction_sources
        from towr.domain.injury_models import CharacterInjuryState,WoundConditionEffect,WoundEffectDuration,WoundRestriction
        if (injury.conditions.has(Condition.PRONE) and not dwellers_prevent_standing(state,actor)
                and Condition.PRONE not in (pc_prayer_ongoing_conditions(state,actor)|external_magic_conditions(state,actor))
                and (type(injury) is not CharacterInjuryState or not has_ongoing_condition(injury,Condition.PRONE))):
            injury=replace(injury,conditions=injury.conditions.without_condition(Condition.PRONE))
            if type(injury) is CharacterInjuryState:
                injury=replace(injury,active_wound_effects=tuple(row for row in injury.active_wound_effects if not (
                    type(row) is WoundConditionEffect and row.duration is WoundEffectDuration.UNTIL_REMOVED and row.condition is Condition.PRONE)))
                injury=add_critical(injury,restriction_sources(injury,WoundRestriction.REMOVING_PRONE_CAUSES_CRITICAL))
        from towr.domain.pc_magic_actor_models import actor_magic_capable,actor_magic_state,actor_magic_update
        if actor_magic_capable(state,actor):
            magic=actor_magic_state(state,actor)
            updates.update(actor_magic_update(state,actor,replace(magic,miscast_dice=max(0,magic.miscast_dice-1))))
    _put_injury(state,updates,actor,injury)
    return PcVehicleTractionRecoveryProof(offer,vehicle,after,receipt,test,result,state.battlefield,state.battlefield),updates


@dataclass(frozen=True,slots=True)
class PcVehicleTractionControlProof:
    offer: PcVehicleSkittish
    drive: PcVehicleDrive
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    test: TestRequest
    result: TestResult
    decline: PcFateDecline|None
    glorious: FateGloriousSpendResult|None
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState

    @property
    def vehicle_id(self):return self.offer.vehicle_id
    @property
    def actor_id(self):return self.offer.driver_id
    @property
    def id(self):return self.offer.id+':traction-control'
    @property
    def tests(self):return ((self.actor_id,self.test if self.glorious is None else self.glorious.test,self.result),)


def traction_control_for_drive(state,drive,vehicle):
    offers=getattr(state.source.battlefield,'vehicle_skittish',())
    if not offers:return None,None
    offer=next((row for row in offers if row.vehicle_id==drive.vehicle_id and row.round_number==drive.round_number
        and row.driver_id==drive.driver_id and any(traction_animal(vehicle,identifier) is not None for identifier in row.animal_ids)),None)
    if offer is None:return None,None
    proof=next((row for row in _events(state) if type(row) is PcVehicleTractionControlProof and row.offer==offer),None)
    return offer,proof


def selected_vehicle_traction_control(state):
    if not _sources(state) or not getattr(state.source.battlefield,'vehicle_skittish',()):return None
    from towr.domain.pc_vehicle_drive_models import selected_vehicle_drive
    turn=state.round_state.active_turn
    if turn is None:return None
    selected=selected_vehicle_drive(state,free=True) if not turn.action_slots else selected_vehicle_drive(state,paid=True)
    if selected is None:return None
    drive,vehicle,*_=selected
    offer,proof=traction_control_for_drive(state,drive,vehicle)
    if offer is None or proof is not None:return None
    return offer,drive,vehicle


def vehicle_traction_control_test(state,selected):
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.test_models import Skill
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    offer,drive,vehicle=selected
    return prepare_luckstone_test(state,offer.driver_id,_social_test(state,offer.driver_id,offer.id+':leadership',Skill.LEADERSHIP,None))


def complete_vehicle_traction_control(state,selected,result,decline=None,glorious=None):
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.test_models import Skill
    offer,drive,vehicle=selected;actor=offer.driver_id
    test=vehicle_traction_control_test(state,selected);updates={}
    project_distract_test(state,updates,actor,Skill.LEADERSHIP,test,result,decline,glorious)
    updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,result)
    return PcVehicleTractionControlProof(offer,drive,vehicle,vehicle,test,result,decline,glorious,state.battlefield,state.battlefield),updates


def execute_vehicle_traction_control(state,rng,decisions):
    selected=selected_vehicle_traction_control(state)
    if selected is None:return None
    offer,_,_=selected;actor=offer.driver_id
    from towr.domain.test_models import Skill
    test=vehicle_traction_control_test(state,selected)
    decline=glorious=None
    if actor in state.source.pc_activation_order:
        from towr.rules.pc_test_resolution import resolve_pc_test
        result,decline,glorious,_=resolve_pc_test(state,actor,Skill.LEADERSHIP,test,rng,decisions)
    else:
        from towr.rules.test_resolution import resolve_test
        result=resolve_test(test,rng,decisions=decisions)
    return complete_vehicle_traction_control(state,selected,result,decline,glorious)[0]





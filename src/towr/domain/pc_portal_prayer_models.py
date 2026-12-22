"""Actual Portal's Threshold invocation and source-bound physical movement.

GM geometry describes sides and directed paths, never future Test outcomes.
The ordinary native owner admits the whole receipt; preparation is not a move.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import FaithPortalScene,PortalRouteRelation
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult,_same
from towr.domain.faith_undead_prayer_models import (
    PortalThreshold,PortalThresholdHistory,PortalSide,PortalCrossingResult,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.test_models import Skill
from enum import Enum
from towr.domain.condition_models import ConditionState
from towr.domain.movement_models import MovementSpeed
from towr.domain.turn_models import CombatRoundState

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_faith_movement_models import PcFaithFreeMoveRequest
    from towr.domain.pc_vehicle_source_models import PcVehicleDrive


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('native Portal receipts retain exact nonempty identifiers')


def _scene(state):
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    result=None if context is None else context.portal_scene
    if type(result) is not FaithPortalScene:
        raise ValueError('Portal requires actual typed GM physical boundaries and creature facts')
    replace(result)
    return result


def _paid_view(before,action):
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.pc_actor_models import pc_actor_character_body,pc_actor_npc_update
    from towr.domain.injury_models import CharacterInjuryState
    actor=action.source_request.actor_id;updates={}
    if type(action.actor_injury) is CharacterInjuryState:
        body=pc_actor_character_body(before,actor)
        put_morr_body(before,updates,actor,injury=action.actor_injury,terminal_body=body.terminal_body)
    else:updates.update(pc_actor_npc_update(before,actor,injury=action.actor_injury))
    return MorrPhysicalView(before,updates)


def _willpower(view,actor,identifier):
    """Existing actual actor/Test preparation on a canonical proposed body view."""
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(view,actor) is not None:
        from towr.domain.pc_companion_effect_models import companion_test_request
        test=companion_test_request(view,actor,identifier,Skill.WILLPOWER)
    else:
        from towr.domain.pc_magic_actor_models import actor_willpower_test
        test=actor_willpower_test(view,actor,identifier)
    return PrayerTestRequest(actor,Skill.WILLPOWER,test)


@dataclass(frozen=True,slots=True)
class PcPortalPrayerEffect:
    threshold:PortalThreshold

    def __post_init__(self):
        if type(self.threshold) is not PortalThreshold or not _same(self.threshold,replace(self.threshold)):
            raise TypeError('native Portal retains its actual paid physical threshold and frozen Willpower')

    @property
    def source(self):return self.threshold.source


def prepare_pc_portal_effect(before,action):
    from towr.domain.pc_prayer_action_models import PcPrayerActionResult
    if type(action) is not PcPrayerActionResult:
        raise TypeError('Portal starts from its complete actual native paid Prayer')
    replace(action)
    if action.source_request.source is not before:
        raise ValueError('Portal payment changed its actual native before frame')
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    if source.activation.prayer_id is not PrayerId.PORTALS_THRESHOLD or not source.active:
        raise ValueError('Portal requires its actual active paid invocation')
    targets=source.activation.target_ids
    if len(targets)!=1:raise ValueError('Portal draws exactly its one declared physical boundary')
    offer=next((row for row in _scene(before).boundaries if row.shape.boundary_id==targets[0]),None)
    if offer is None or source.activation.actor_id not in offer.accessible_actor_ids:
        raise ValueError('Portal cannot invent a boundary or permission to physically draw it')
    frozen=_willpower(_paid_view(before,action),source.activation.actor_id,action.id+':portal:activation-willpower')
    from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
    # This profile is saved without rolling. Saving it cannot reserve a
    # session Talent for later rolls by an absent/dead caster.
    frozen=replace(frozen,test=replace(frozen.test,luckstone=None,quality_modifiers=tuple(
        value for value in frozen.test.quality_modifiers if value.rule_id!=HONOUR_BOUND_GLORIOUS_RULE_ID)))
    return PcPortalPrayerEffect(PortalThreshold(source,offer.shape,frozen))


def validate_pc_portal_effect(before,action,effect):
    if type(effect) is not PcPortalPrayerEffect:
        raise TypeError('Portal requires its actual connected threshold effect')
    canonical=prepare_pc_portal_effect(before,action)
    if not _same(effect,canonical):
        raise ValueError('Portal changed its actual boundary/payment/body or frozen Willpower source')


def apply_pc_portal_effect(before,proof,updates):
    # Generic native Prayer projection already pays the action and body price.
    # A threshold grants no extra action, movement, Condition or Test roll.
    validate_pc_portal_effect(before,proof.action,proof.effect)


@dataclass(frozen=True,slots=True)
class PcPortalLocalMoveIntent:
    id:str
    actor_id:str
    boundary_id:str
    zone_id:str
    from_side:PortalSide
    to_side:PortalSide
    close_to_ids:tuple[str,...]=()

    def __post_init__(self):
        for value in (self.id,self.actor_id,self.boundary_id,self.zone_id):_id(value)
        if (type(self.from_side) is not PortalSide or type(self.to_side) is not PortalSide
                or self.from_side is self.to_side):
            raise ValueError('a local Portal move selects its two actual different physical sides')
        if type(self.close_to_ids) is not tuple or len(set(self.close_to_ids))!=len(self.close_to_ids):
            raise TypeError('local Portal Close intent retains exact unique actor identities')
        for actor in self.close_to_ids:_id(actor)


class PortalMovementBudget(str,Enum):
    INTERCEPTOR='interceptor'
    SILVER_HORN='silver_horn'
    FREE='free'
    MANOEUVRE='manoeuvre'
    GIVE_GROUND='give_ground'
    FORCED='forced'
    WATER_CONTINUATION='water_continuation'


@dataclass(frozen=True,slots=True)
class PortalMovementPlan:
    """Derived physical route of one finite existing movement source owner.

    This is internal preparation, not wire input or permission to move. The
    native request recomputes it from its actual concrete intent and before.
    Root manoeuvre adapters use the same path/threshold owner after validating
    their own action/Test price; they do not supply a trusted result snapshot.
    """
    actor_id:str
    source_round:CombatRoundState
    previous:PcBattlefieldState
    actor_conditions:ConditionState
    speed:MovementSpeed
    traversed_zone_ids:tuple[str,...]
    close_to_ids:tuple[str,...]
    budget:PortalMovementBudget
    local_boundary_id:str|None=None
    local_from_side:PortalSide|None=None
    local_to_side:PortalSide|None=None
    physical_path_ids:tuple[str,...]=field(default=(),kw_only=True)
    stand_and_shoot_stop: tuple[str, bool] | None = field(default=None, kw_only=True)

    def __post_init__(self):
        _id(self.actor_id)
        if (type(self.source_round) is not CombatRoundState or type(self.previous) is not PcBattlefieldState
                or type(self.actor_conditions) is not ConditionState or type(self.speed) is not MovementSpeed
                or type(self.budget) is not PortalMovementBudget):
            raise TypeError('Portal plans retain their exact actual clock, field, body, Speed and budget source kind')
        replace(self.source_round);replace(self.previous);replace(self.actor_conditions)
        for values in (self.traversed_zone_ids,self.close_to_ids):
            if type(values) is not tuple:raise TypeError('Portal route and Close identities require immutable tuples')
            for value in values:_id(value)
            if len(set(values))!=len(values):raise ValueError('Portal paths/Close identities cannot repeat')
        origin=self.previous.spatial.placement_for(self.actor_id).zone_id
        last=origin
        for zone in self.traversed_zone_ids:
            if not self.previous.spatial.graph.are_adjacent(last,zone):
                raise ValueError('Portal movement must retain the actual consecutive Zone route')
            last=zone
        if self.local_boundary_id is not None:
            _id(self.local_boundary_id)
            if (self.traversed_zone_ids or type(self.local_from_side) is not PortalSide
                    or type(self.local_to_side) is not PortalSide or self.local_from_side is self.local_to_side):
                raise ValueError('a local Portal intent binds one real within-Zone side crossing')
        elif self.local_from_side is not None or self.local_to_side is not None:
            raise ValueError('ordinary movement cannot invent a local boundary-side declaration')
        if type(self.physical_path_ids) is not tuple:
            raise TypeError('selected physical paths require their exact ordered tuple')
        for identifier in self.physical_path_ids:_id(identifier)
        if self.stand_and_shoot_stop is not None:
            zone, at_close = self.stand_and_shoot_stop
            if (self.budget not in (PortalMovementBudget.MANOEUVRE, PortalMovementBudget.WATER_CONTINUATION)
                    or type(at_close) is not bool
                    or zone not in (origin, *self.traversed_zone_ids)
                    or at_close and (not self.close_to_ids or zone != last)):
                raise ValueError('Stand and Shoot must stop at a point on the actual Charge route')
        edge_count=(1 if self.local_boundary_id is not None or not self.traversed_zone_ids
            and (self.close_to_ids or self.physical_path_ids) else len(self.traversed_zone_ids))
        if self.physical_path_ids and len(self.physical_path_ids)!=edge_count:
            raise ValueError('selected physical paths must name every actual route edge once')


def _voluntary_portal_actor(before,actor):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    _id(actor)
    if pc_companion(before,actor) is not None:
        raise ValueError('the chosen passive companion policy admits waiting and self Recover, not voluntary Portal movement')
    field=before.battlefield
    if type(field) is not PcBattlefieldState:raise ValueError('Portal movement needs its actual explicit battlefield')
    injury=pc_actor_injury(before,actor)
    speed=pc_battlefield_actor_speed(before,actor)
    turn=before.round_state.active_turn
    from towr.domain.condition_models import Condition
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    if (turn is None or turn.actor_id!=actor or before.pending or before.pending_wound is not None
            or before.magic_pending is not None or before.casting_window is not None or before.ongoing_dispel_window is not None):
        raise ValueError('voluntary Portal movement requires the actual active turn and completed mandatory work')
    if (_confirmed_dead(before,actor,injury) or injury.conditions.has(Condition.DEFENCELESS)
            or actor in pc_justice_defeated_actor_ids(before)):
        raise ValueError('an incapacitated or confirmed dead body cannot voluntarily cross a Portal')
    from towr.domain.pc_faith_models import actor_faith
    owner=actor_faith(before,actor)
    if owner is not None and owner.current_consciousness is not None and not owner.current_consciousness.conscious:
        raise ValueError('known current unconsciousness prohibits voluntary Portal movement')
    if injury.conditions.has(Condition.BROKEN):
        raise ValueError('Broken Portal movement requires its actual mandatory movement phase owner')
    from towr.domain.pc_vehicle_source_models import actor_combat_vehicle
    if actor_combat_vehicle(before,actor) is not None:
        raise ValueError('a vehicle occupant requires the actual collective driving phase')
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    if current_pc_charge(before,actor) is not None:
        raise ValueError('the committed Charge must finish before another voluntary Portal movement')
    if actor in field.spatial.free_move_used_entity_ids:
        raise ValueError('Portal crossing cannot spend a second free movement')
    return field,injury,speed


def _compile_movement_plan(before,intent):
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof,battlefield_path_available
    from towr.domain.pc_faith_movement_models import PcFaithFreeMoveRequest,prepare_pc_faith_free_move_geometry
    actor=getattr(intent,'actor_id',None)
    field,injury,speed=_voluntary_portal_actor(before,actor)
    from towr.domain.pc_beast_movement_models import PcBeastExitPathIntent
    if type(intent) is PcBeastExitPathIntent:
        if not _same(intent,replace(intent)):
            raise ValueError('beast exit path replaced its actual source-derived path')
        replace(intent)
        if intent.source is not before:raise ValueError('exit path changed its actual preceding body/Portal source')
        return PortalMovementPlan(actor,before.round_state,field,injury.conditions,speed,
            (),(),PortalMovementBudget.FREE,physical_path_ids=(intent.path_id,))
    from towr.domain.pc_beast_movement_models import PcBeastMovementIntent
    if type(intent) is PcBeastMovementIntent:
        if not _same(intent,replace(intent)):
            raise ValueError('beast movement replaced its actual source-derived route')
        replace(intent)
        if intent.source is not before or intent.run:
            raise ValueError('Portal beast free movement requires its actual free-budget source')
        return PortalMovementPlan(actor,before.round_state,field,injury.conditions,speed,
            intent.traversed_zone_ids,intent.close_to_ids,PortalMovementBudget.FREE)
    if type(intent) is PcBattlefieldMoveProof:
        replace(intent)
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        actual=(intent.source_round,intent.previous,intent.actor_conditions,intent.speed)
        expected=(before.round_state,field,injury.conditions,speed)
        if actual!=expected:raise ValueError('Portal positioning changed its actual current actor/clock/body/field')
        validate_pc_melee_source_types(actual,expected)
        from towr.domain.pc_bilocation_combat import current_bilocation_target
        bilocated=current_bilocation_target(before,actor) is not None
        if intent.movement_request is None and not _same(intent.state,field) and not (bilocated and intent.close_to_ids):
            raise ValueError('within-Zone Portal positioning requires its explicit actual local path/side intent')
        route=() if intent.movement_request is None else intent.movement_request.traversed_zone_ids
        from towr.domain.pc_fascinating_rift_models import active_fascinating_rift
        if bilocated or active_fascinating_rift(before, actor, intent.target_id) is not None:
            from towr.domain.pc_battlefield_movement_models import expected_pc_action_positioning
            if not _same(intent,expected_pc_action_positioning(before)):
                raise ValueError('ordered movement requires the actual selected body and route')
        if not battlefield_path_available(before,actor,route,close_to_ids=intent.close_to_ids):
            raise ValueError('Portal positioning cannot bypass an actual non-Portal path/body restriction')
        return PortalMovementPlan(actor,before.round_state,field,injury.conditions,speed,route,
            intent.close_to_ids,PortalMovementBudget.FREE)
    if type(intent) is PcFaithFreeMoveRequest:
        if intent.source is not before:raise ValueError('Portal free move changed its actual owned before frame')
        prepare_pc_faith_free_move_geometry(intent)
        return PortalMovementPlan(actor,before.round_state,field,injury.conditions,speed,
            intent.traversed_zone_ids,(),PortalMovementBudget.FREE)
    if type(intent) is PcPortalLocalMoveIntent:
        replace(intent)
        if field.spatial.placement_for(actor).zone_id!=intent.zone_id:
            raise ValueError('local Portal move changed the actual actor Zone')
        if not battlefield_path_available(before,actor,(),close_to_ids=intent.close_to_ids):
            raise ValueError('local Portal movement cannot bypass actual Close/path restrictions')
        return PortalMovementPlan(actor,before.round_state,field,injury.conditions,speed,(),intent.close_to_ids,
            PortalMovementBudget.FREE,intent.boundary_id,intent.from_side,intent.to_side)
    raise TypeError('Portal accepts only its finite actual movement intent family')


@dataclass(frozen=True,slots=True)
class PcPortalMovementRequest:
    id:str
    source:PcMeleeState
    intent:PcBattlefieldMoveProof|PcFaithFreeMoveRequest|PcPortalLocalMoveIntent
    plan:PortalMovementPlan=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,pc_melee_action_id
        if type(self.source) is not PcMeleeState:
            raise TypeError('Portal movement retains its complete actual native before frame')
        # The enclosing native owner admits this exact full preceding frame.
        # Replaying it here would recursively re-admit every earlier segment
        # while validating this receipt's own concrete prepared source.
        _id(self.id)
        plan=_compile_movement_plan(self.source,self.intent)
        expected=pc_melee_action_id(self.source,plan.actor_id)+':portal-move:'+str(len(self.source.history))
        if self.id!=expected:raise ValueError('Portal attempt changed its actual history/turn ordinal identity')
        if type(self.intent) is PcPortalLocalMoveIntent and self.intent.id!=self.id+':local':
            raise ValueError('local Portal intent lost its one source-bound movement identity')
        object.__setattr__(self,'plan',plan)


def build_pc_portal_movement(before,intent):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return PcPortalMovementRequest(pc_melee_action_id(before,intent.actor_id)+':portal-move:'+str(len(before.history)),
        before,intent)


def _effects(state):
    if not getattr(state,'faith_actors',()):return ()
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    return tuple(row for row in state.history if type(row) is PcPrayerEffectProof
        and type(row.effect) is PcPortalPrayerEffect)


def _current_source(state,source):
    from towr.domain.pc_faith_models import actor_faith
    owner=actor_faith(state,source.activation.actor_id)
    if owner is None:raise ValueError('Portal lost its actual original acquired Faith owner')
    return replace(source,observance=owner.observance)


def pc_portal_physical_subjects(state,actor):
    """The spatial entity first, then its actual attached animal body (C47)."""
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_companion_models import mount_companion_actor_id
    from towr.domain.pc_mount_companion_owner import initial_pc_actor_companions
    from towr.domain.pc_companion_effect_models import companion_profile
    from towr.domain.faith_undead_prayer_models import PortalAttachedBodySource
    mounted=next((row for row in state.mounts if row.actor_id==actor and row.mounted),None)
    from towr.domain.pc_mount_models import CarpetMount
    if mounted is None or mounted.mount is CarpetMount.FLYING_CARPET:return ((actor,None),)
    body_id=mount_companion_actor_id(actor)
    current=pc_companion(state,body_id)
    original=next((row for row in initial_pc_actor_companions(state) if row.rider_id==actor),None)
    if current is None or original is None:raise ValueError('mounted Portal movement lost its actual original animal body')
    original=replace(original,retained_since_round=None)
    attached=PortalAttachedBodySource(actor,mounted,original,current,companion_profile(state,body_id),source=state)
    if body_id in tuple(row.entity_id for row in state.battlefield.spatial.placements):
        raise ValueError('a mounted Portal subject cannot also have an independent body Placement')
    return ((actor,None),(body_id,attached))


def _portal_creature(state,actor,attached,*,effective):
    """Actual GM mind, with the complete book animal as positive bio-source."""
    from towr.domain.pc_vehicle_portal_models import PortalVehicleTractionBody, traction_portal_creature
    if type(attached) is PortalVehicleTractionBody:
        return traction_portal_creature(state,actor,attached)
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if _confirmed_dead(state,actor,pc_actor_injury(state,actor)):
        return None  # Accepted C49: inert remains are not an active undead creature.
    scene=_scene(state);context=state.source.battlefield.faith_context
    creature=next((fact for fact in scene.undead_minds if fact.actor_id==actor),None)
    if creature is None:
        from towr.domain.pc_necromancy_models import scene_undead_creature
        fact = scene_undead_creature(state.source.battlefield, actor)
        if fact is not None:
            from towr.domain.faith_undead_prayer_models import FaithUndeadCreatureFact
            creature = FaithUndeadCreatureFact(context.gm_confirmation_id, actor, fact.mind)
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    arrival=pc_reinforcement(state,actor)
    if arrival is not None and arrival.source.undead_mind is not None:
        from towr.domain.faith_undead_prayer_models import FaithUndeadCreatureFact
        actual=FaithUndeadCreatureFact(context.gm_confirmation_id,actor,arrival.source.undead_mind)
        if creature is not None and creature!=actual:
            raise ValueError('Portal cannot replace the actual paid arrival creature mind')
        creature=actual
    from towr.domain.pc_summon_registry_models import pc_creature_undead_status
    status=pc_creature_undead_status(state,actor)
    from towr.domain.pc_brute_ability_models import actor_is_undead_warlord
    from towr.domain.pc_nehekharan_models import nehekharan_immortal
    if actor_is_undead_warlord(state,actor) or nehekharan_immortal(state,actor):
        from towr.domain.faith_undead_prayer_models import UndeadMind, FaithUndeadCreatureFact
        actual = FaithUndeadCreatureFact(context.gm_confirmation_id,actor,UndeadMind.SENTIENT)
        if creature is not None and creature != actual:
            raise ValueError('Portal cannot relabel a confirmed sentient undead ruler')
        creature = actual
    profile=None if attached is None else attached.profile
    if profile is None:
        from towr.domain.pc_actor_models import pc_companion
        if pc_companion(state,actor) is not None:
            from towr.domain.pc_companion_effect_models import companion_profile
            profile=companion_profile(state,actor)
    if profile is not None:
        if profile.undead:
            if status is False:raise ValueError('Portal cannot relabel a canonical undead mount as living')
            status=True
        elif status is None:status=False
    if effective and creature is None and status is not False:
        raise ValueError('Portal requires actual non-undead status or its explicit undead mind classification')
    return creature


@dataclass(frozen=True,slots=True)
class PortalPhysicalView:
    """Owner-local proposed bodies plus the exact independent Portal bank.

    This is preparation, never a native frame or an admission bypass. The
    native receipt rederives this bank from its complete preceding journal.
    """
    previous:PcMeleeState|MorrPhysicalView
    histories:tuple[PortalThresholdHistory,...]
    sides:tuple

    def __post_init__(self):
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.faith_portal_scene_models import PortalActorSideFact
        current=self.previous;seen=set()
        while type(current) in (MorrPhysicalView,PortalPhysicalView):
            if id(current) in seen:raise ValueError('Portal proposed source cannot contain cyclic views')
            seen.add(id(current));current=current.previous
        if type(current) is not PcMeleeState:
            raise TypeError('Portal proposed view must retain its actual complete native source through finite body views')
        for values,kind in ((self.histories,PortalThresholdHistory),(self.sides,PortalActorSideFact)):
            if type(values) is not tuple or any(type(row) is not kind for row in values):
                raise TypeError('Portal proposed view retains its exact finite source banks')

    def __getattr__(self,name):return getattr(self.previous,name)


def pc_portal_histories(state):
    if type(state) is PortalPhysicalView:return state.histories
    if not getattr(state,'faith_actors',()):return ()
    from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof
    from towr.domain.faith_healing_prayer_models import FaithHealingMoment
    from towr.domain.faith_undead_prayer_models import PortalDawnBoundary
    result={}
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
    for row in state.history:
        if type(row) is PcPrayerEffectProof and type(row.effect) is PcPortalPrayerEffect:
            threshold=row.effect.threshold
            if threshold.id in result:raise ValueError('one paid threshold invocation cannot recur')
            result[threshold.id]=PortalThresholdHistory(threshold)
        elif type(row) in pc_portal_movement_proof_types():
            histories,_=pc_portal_proof_banks(row)
            result={history.threshold.id:history for history in histories}
        elif type(row) is PcVehicleDriveProof and row.portal is not None:
            result={history.threshold.id:history for history in row.portal.histories}
        elif type(row) is PcFaithHealingBoundaryProof and row.boundary.moment is FaithHealingMoment.DAWN:
            for key,history in tuple(result.items()):
                if any(type(event) is PortalDawnBoundary for event in history.events):continue
                event=PortalDawnBoundary(row.id+':portal:'+key,row.boundary.gm_confirmation_id,
                    history.threshold.source.activation.battle_id,key)
                result[key]=replace(history,events=(*history.events,event))
    return tuple(result.values())


def pc_portal_sides(state):
    if type(state) is PortalPhysicalView:return state.sides
    context=state.source.battlefield.faith_context
    if context is None or context.portal_scene is None:
        if pc_portal_histories(state):
            raise ValueError('actual Portal histories require their physical scene')
        return ()
    scene=_scene(state)
    result={(row.boundary_id,row.actor_id):row for row in scene.initial_sides}
    from towr.domain.pc_vehicle_portal_models import initial_vehicle_portal_sides
    for vehicle in state.source.battlefield.combat_vehicles:
        bodies,_=initial_vehicle_portal_sides(state.source.battlefield,vehicle)
        result.update(((fact.boundary_id,fact.actor_id),fact) for fact in bodies)
    from towr.domain.pc_bilocation_combat import BILOCATION_PROOFS, portal_sides_after_bilocation
    from towr.domain.pc_raise_dead_models import raised_skeleton_arrival, skeleton_portal_sides
    from towr.domain.pc_spectral_steed_models import spectral_arrival_from_proof, PcSpectralEnd
    from towr.domain.pc_mount_models import PcDismountProof
    from towr.domain.pc_spatial_miscast_models import miscast_transport_from_proof, portal_sides_after_transport
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture, daemon_arrival_from_proof, daemon_portal_sides
    from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof, whistleblower_portal_sides
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
    bilocation_placements={}
    for row in state.history:
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_summon_models import PcSummonPrayerEffect,pc_summon_arrival_sides
        from towr.domain.pc_miracle_models import PcMiracleProof
        if type(row) is PcPrayerEffectProof and type(row.effect) is PcSummonPrayerEffect:
            for fact in pc_summon_arrival_sides(state.source.battlefield.faith_context,
                    tuple(result.values()),row.effect.creature):
                result[fact.boundary_id,fact.actor_id]=fact
        elif type(row) is PcMiracleProof:
            from towr.domain.pc_reinforcement_arrival_models import reinforcement_arrival_sides
            for arrival in row.reinforcements:
                for fact in reinforcement_arrival_sides(context,arrival):
                    result[fact.boundary_id,fact.actor_id]=fact
        elif (arrival:=raised_skeleton_arrival(row)) is not None:
            for fact in skeleton_portal_sides(arrival,context):
                result[fact.boundary_id,fact.actor_id]=fact
        elif (arrival := daemon_arrival_from_proof(row)) is not None:
            for fact in daemon_portal_sides(arrival, context):
                result[fact.boundary_id, fact.actor_id] = fact
        elif type(row) is PcWhistleblowerArrivalProof:
            for arrival in row.arrivals:
                for fact in whistleblower_portal_sides(arrival,context):
                    result[fact.boundary_id,fact.actor_id]=fact
        elif type(row) is PcDaemonDeparture:
            result = {key: fact for key, fact in result.items() if fact.actor_id != row.actor_id}
        elif type(row) is PcFascinatingRiftClose and row.entrant_id is not None:
            result = {key: fact for key, fact in result.items() if fact.actor_id not in row.departed_placements}
        elif (transport := miscast_transport_from_proof(row)) is not None:
            result = {(fact.boundary_id,fact.actor_id):fact for fact in
                portal_sides_after_transport(tuple(result.values()),transport,scene)}
        elif (steed := spectral_arrival_from_proof(row)) is not None:
            body = steed.companion.snapshot.state.actor_id
            zone = f'{state.source.facts.zone_id}:zone:{steed.source.zone}'
            if steed.round_number == 0 and not steed.mount.mounted:
                from towr.domain.faith_portal_scene_models import PortalActorSideFact
                for side in steed.source.portal_sides:
                    fact = PortalActorSideFact(steed.effect_id+':arrival-side:'+side.boundary_id,
                        context.gm_confirmation_id,side.boundary_id,body,zone,side.side)
                    result[fact.boundary_id,fact.actor_id] = fact
            else:
                anchor = steed.source.rider_id if steed.mount.mounted else steed.source.caster_id
                if steed.previous_battlefield.spatial.placement_for(anchor).zone_id == zone:
                    result={(fact.boundary_id,fact.actor_id):fact for fact in pc_portal_shared_sides(
                        tuple(result.values()),anchor,body,steed.effect_id+':arrival-side')}
        elif type(row) is PcSpectralEnd and row.disappears:
            body = row.arrival.companion.snapshot.state.actor_id
            result={key:fact for key,fact in result.items() if fact.actor_id != body}
        elif type(row) is PcDismountProof and row.spectral_field is not None:
            from towr.domain.pc_companion_models import mount_companion_actor_id
            body = mount_companion_actor_id(row.actor_id)
            # Its old side belonged to the position where this rider mounted.
            retained = tuple(fact for fact in result.values() if fact.actor_id != body)
            result={(fact.boundary_id,fact.actor_id):fact for fact in pc_portal_shared_sides(
                retained,row.actor_id,body,row.source_id+':spectral-side')}
        if type(row) in pc_portal_movement_proof_types():
            _,sides=pc_portal_proof_banks(row)
            result={(fact.boundary_id,fact.actor_id):fact for fact in sides}
        elif type(row) is PcVehicleDriveProof and row.portal is not None:
            result={(fact.boundary_id,fact.actor_id):fact for fact in row.portal.sides}
        elif type(row) in BILOCATION_PROOFS:
            result={(fact.boundary_id,fact.actor_id):fact for fact in
                portal_sides_after_bilocation(tuple(result.values()),row,bilocation_placements)}
        else:
            from towr.domain.pc_mount_retention_models import PcMountRetentionProof
            if type(row) is PcMountRetentionProof:
                result={(fact.boundary_id,fact.actor_id):fact for fact in pc_portal_shared_sides(
                    tuple(result.values()),row.source.actor_id,row.source.mount_id,
                    row.source_dismount.source_id+':retained-side')}
    return tuple(result.values())


def pc_portal_shared_sides(facts,rider,body_id,identifier):
    """An actual joined location witnesses both bodies, without new geometry."""
    from towr.domain.faith_portal_scene_models import PortalActorSideFact
    result={(row.boundary_id,row.actor_id):row for row in facts}
    boundaries=tuple(dict.fromkeys(row.boundary_id for row in facts if row.actor_id in (rider,body_id)))
    for boundary in boundaries:
        known=tuple(result[boundary,target] for target in (rider,body_id) if (boundary,target) in result)
        if any(fact.side is not known[0].side for fact in known):
            raise ValueError('the actual mounted pair cannot begin on contradictory Portal sides')
        for target in (rider,body_id):
            if (boundary,target) not in result:
                original=known[0]
                result[boundary,target]=PortalActorSideFact(identifier+':'+boundary+':'+target,
                    original.gm_confirmation_id,boundary,target,original.zone_id,original.side)
    return tuple(result.values())


def pc_portal_drained_conditions(state,actor,*,body=None):
    from towr.domain.condition_models import Condition
    if not getattr(state,'faith_actors',()):return frozenset()
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    body_id = portal_physical_body_id(state,actor,body=body)
    return (frozenset((Condition.DRAINED,)) if any(cause.crossing.request.physical_actor_id==body_id
        for history in pc_portal_histories(state) for cause in history.drained_causes) else frozenset())


def pc_portal_touches_route(state,actor,path=(),*,include_water=True):
    """Finite movement owners use this guard before a bare spatial receipt.

    Declared physical side state must remain truthful even before a Prayer is
    drawn. An absent relation is never permission to bypass its future line.
    """
    from towr.domain.pc_water_movement_models import water_touches_route
    if include_water and water_touches_route(state,actor,path):return True
    if not getattr(state,'faith_actors',()):return False
    spec=state.source.battlefield
    context=None if spec is None else spec.faith_context
    scene=None if context is None else context.portal_scene
    if scene is None or state.battlefield is None:return False
    if type(path) is not tuple:raise TypeError('Portal path guard requires the actual ordered Zone route')
    origin=state.battlefield.spatial.placement_for(actor).zone_id
    return any(zone in offer.shape.zone_ids for zone in (origin,*path) for offer in scene.boundaries)


def pc_portal_positioning_path_known(state,actor,path,close_to_ids):
    """Only complete GM route facts are available to the automatic approach."""
    spec = state.source.battlefield
    if spec.faith_context is None or spec.faith_context.portal_scene is None or not state.faith_actors:
        return True
    if not pc_portal_touches_route(state,actor,path):
        return True
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_actor_models import pc_actor_injury
    plan = PortalMovementPlan(actor,state.round_state,state.battlefield,pc_actor_injury(state,actor).conditions,
        pc_battlefield_actor_speed(state,actor),path,close_to_ids,PortalMovementBudget.FREE)
    request = PortalRouteSegmentRequest(state.source.id+':bilocation-route-preview',pc_portal_segment_view(state),plan)
    return _segment_paths(request,allow_missing=True) is not None


def pc_portal_failed_voluntary_intent(state,actor):
    """Automatic tactic only: after refusal continue the action from here."""
    if not getattr(state,'faith_actors',()):return None
    spec=state.source.battlefield
    context=None if spec is None else spec.faith_context
    if context is None or context.portal_scene is None:return None
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor:return None
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    body = current_bilocation_target(state,actor)
    from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
    for row in reversed(state.history):
        if type(row) not in (PcPortalMovementProof,PcPortalDismountMovementProof):continue
        plan=row.request.plan
        if (plan.actor_id==actor and plan.budget is PortalMovementBudget.FREE
                and plan.source_round.round_number==state.round_state.round_number and row.result.blocked
                and current_bilocation_target(row.source,actor)==body):return row
    return None


def pc_portal_remount_permitted(state,rider,body_id):
    """Existing remounts cannot silently carry a body across a real line.

    This query does not grant mounting permission or move either creature.
    The ordinary remount owner still checks its source, range and payment.
    """
    if not getattr(state,'faith_actors',()):return True
    spec=state.source.battlefield
    context=None if spec is None else spec.faith_context
    scene=None if context is None else context.portal_scene
    if scene is None or state.battlefield is None:return True
    from towr.domain.pc_actor_models import pc_companion
    body=pc_companion(state,body_id)
    if body is None or body.rider_id!=rider:return False
    present={row.entity_id:row.zone_id for row in state.battlefield.spatial.placements}
    if rider not in present or body_id not in present:return False
    sides={(fact.boundary_id,fact.actor_id):fact.side for fact in pc_portal_sides(state)}
    for offer in scene.boundaries:
        if not any(present[actor] in offer.shape.zone_ids for actor in (rider,body_id)):continue
        first=sides.get((offer.shape.boundary_id,rider));second=sides.get((offer.shape.boundary_id,body_id))
        if first is None or second is None or first is not second:return False
    return True


def validate_pc_portal_remount(state,rider,body_id):
    if not pc_portal_remount_permitted(state,rider,body_id):
        raise ValueError('remount across different or unknown Portal sides requires its actual ordered movement phase first')


@dataclass(frozen=True,slots=True)
class PortalRouteSegmentRequest:
    """One actual ordered route phase; enclosing owners pay their own budget.

    Run/Charge may use this preparation on an already paid proposed body.
    Only PcPortalMovementProof admits the ordinary FREE/local family here.
    """
    id:str
    view:PortalPhysicalView
    plan:PortalMovementPlan
    vehicle_drive:PcVehicleDrive|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _id(self.id)
        if type(self.view) is not PortalPhysicalView or type(self.plan) is not PortalMovementPlan:
            raise TypeError('Portal segment retains its exact proposed source and actual route phase')
        replace(self.plan)
        from towr.domain.pc_actor_models import pc_actor_injury
        if (not _same(self.plan.previous,self.view.battlefield)
                or not _same(self.plan.source_round,self.view.round_state)
                or not _same(self.plan.actor_conditions,pc_actor_injury(self.view,self.plan.actor_id).conditions)):
            raise ValueError('Portal segment changed its actual current field/clock/body phase')
        from towr.domain.pc_movement_block_models import pc_physical_path_blockers
        if self.plan.budget is not PortalMovementBudget.FORCED and pc_physical_path_blockers(
                self.view, self.plan.actor_id, self.plan.traversed_zone_ids):
            raise ValueError('Portal segment cannot cross a blocked physical obstacle')
        for history in self.view.histories:
            if type(history) is not PortalThresholdHistory or not _same(history,replace(history)):
                raise ValueError('Portal segment retained an invalid actual threshold history')
        if self.vehicle_drive is not None:
            from towr.domain.pc_vehicle_source_models import PcVehicleDrive, VehicleDriveMode, vehicle_state
            from towr.domain.pc_vehicle_portal_models import vehicle_portal_sides
            from towr.domain.pc_water_movement_models import dry_vehicle_path
            drive=self.vehicle_drive
            if type(drive) is not PcVehicleDrive:
                raise TypeError('Portal vehicle segment requires an actual typed drive')
            vehicle=vehicle_state(self.view,drive.vehicle_id)
            if (vehicle is None or drive not in self.view.source.battlefield.vehicle_drives
                    or drive.driver_id!=self.plan.actor_id or drive.round_number!=self.plan.source_round.round_number
                    or self.plan.budget is not (PortalMovementBudget.FREE if drive.mode is VehicleDriveMode.FREE else PortalMovementBudget.MANOEUVRE)
                    or self.plan.speed is not vehicle.speed
                    or self.plan.close_to_ids not in ((),(drive.target_id,))
                    or self.plan.local_boundary_id is not None or self.plan.physical_path_ids
                    or self.plan.stand_and_shoot_stop is not None
                    or not all(dry_vehicle_path(self.view,actor,self.plan.traversed_zone_ids)
                        for actor in vehicle.occupant_ids)
                    or not _same(self.view.sides,vehicle_portal_sides(self.view,drive))):
                raise ValueError('Portal segment changed its actual dry vehicle drive')

    def subjects(self, view):
        if self.vehicle_drive is None:
            return pc_portal_physical_subjects(view,self.plan.actor_id)
        from towr.domain.pc_vehicle_portal_models import vehicle_portal_subjects
        return vehicle_portal_subjects(view,self.vehicle_drive)

    def position(self, field, zone, close=()):
        if self.vehicle_drive is None:
            from towr.domain.pc_battlefield_models import with_actor_placement
            return with_actor_placement(field,self.plan.actor_id,zone,close_to_ids=close)
        from towr.domain.pc_vehicle_source_models import vehicle_state
        from towr.domain.pc_vehicle_drive_models import _close_field
        return _close_field(field,vehicle_state(self.view,self.vehicle_drive.vehicle_id),zone,
            close[0] if close else None)


@dataclass(frozen=True,slots=True)
class PortalRouteSegmentResult:
    request:PortalRouteSegmentRequest
    crossings:tuple[PortalCrossingResult,...]=()
    test_fates:tuple=()
    water_tests:tuple=()
    ordered_test_fates:tuple=field(init=False)
    histories:tuple=field(init=False)
    sides:tuple=field(init=False)
    battlefield:PcBattlefieldState=field(init=False)
    completed_zone_ids:tuple[str,...]=field(init=False)
    moved:bool=field(init=False)
    blocked:bool=field(init=False)
    interrupted:bool=field(init=False)
    paused_water:bool=field(init=False)
    paused_stand_and_shoot: bool = field(init=False)
    remaining_zone_ids:tuple[str,...]=field(init=False)
    updates:dict=field(init=False,repr=False,compare=False)

    def __post_init__(self):
        if type(self.request) is not PortalRouteSegmentRequest:
            raise TypeError('Portal segment result requires its exact full prepared source')
        replace(self.request)
        values=_calculate_segment(self.request,self.crossings,self.test_fates,self.water_tests)
        for name,value in values.items():object.__setattr__(self,name,value)


def _segment_paths(request, *, allow_missing=False):
    """Select an explicit consistent physical path; absence never means clear."""
    plan=request.plan;actor=plan.actor_id
    context=request.view.source.battlefield.faith_context
    if context is None or context.portal_scene is None:
        if (request.view.histories or request.view.sides or plan.local_boundary_id is not None
                or plan.physical_path_ids):
            raise ValueError('a physical Portal route requires its actual GM scene')
        boundaries=()
    else:
        scene=_scene(request.view)
        boundaries=scene.boundaries
    sides={(row.boundary_id,row.actor_id):row.side for row in request.view.sides}
    subjects=tuple(identifier for identifier,_ in request.subjects(request.view))
    origin=plan.previous.spatial.placement_for(actor).zone_id
    edges=tuple(zip((origin,*plan.traversed_zone_ids[:-1]),plan.traversed_zone_ids))
    if plan.local_boundary_id is not None or not edges and (plan.close_to_ids or plan.physical_path_ids
            or plan.budget is PortalMovementBudget.GIVE_GROUND):
        edges=((origin,origin),)
    selected=[]
    for edge_index,(first,last) in enumerate(edges):
        selected_path=None if not plan.physical_path_ids else plan.physical_path_ids[edge_index]
        relevant=tuple(offer for offer in boundaries if first in offer.shape.zone_ids or last in offer.shape.zone_ids)
        if not relevant:
            if selected_path is not None:
                declared=tuple(route for offer in boundaries for route in offer.routes
                    if route.id==selected_path and (route.origin_zone_id,route.destination_zone_id)==(first,last))
                if not declared or any(route.relation is not PortalRouteRelation.CLEAR for route in declared):
                    raise ValueError('selected unobstructed physical path lacks its actual clear route source')
            selected.append((first,last,()))
            continue
        pathids=((selected_path,) if selected_path is not None else tuple(dict.fromkeys(
            route.id for offer in relevant for route in offer.routes
            if (route.origin_zone_id,route.destination_zone_id)==(first,last))))
        candidates=[]
        for pathid in pathids:
            rows=[];valid=True
            for offer in relevant:
                route=next((row for row in offer.routes if row.id==pathid),None)
                if route is None:valid=False;break
                if route.relation is PortalRouteRelation.CROSSING:
                    known=tuple(sides[offer.shape.boundary_id,identifier] for identifier in subjects
                        if (offer.shape.boundary_id,identifier) in sides)
                    if not known or any(actual is not route.from_side for actual in known):valid=False;break
                rows.append((offer,route))
            if not valid:continue
            if plan.local_boundary_id is not None and not any(offer.shape.boundary_id==plan.local_boundary_id
                    and route.relation is PortalRouteRelation.CROSSING and route.from_side is plan.local_from_side
                    and route.to_side is plan.local_to_side for offer,route in rows):continue
            candidates.append(tuple(rows))
        if not candidates:
            if allow_missing:return None
            raise ValueError('Portal route needs actual GM path relations and the current physical side')
        # A selected path remains explicit. Automatic movement avoids a
        # known impossible mindless crossing when a declared alternative exists.
        if selected_path is None and plan.budget is not PortalMovementBudget.FORCED:
            from towr.domain.faith_undead_prayer_models import UndeadMind
            mindless=any(row.actor_id in subjects and row.mind is UndeadMind.MINDLESS
                for row in scene.undead_minds)
            if request.vehicle_drive is not None:
                from towr.domain.pc_vehicle_portal_models import PortalVehicleTractionBody
                from towr.domain.pc_mount_models import CombatMount
                mindless = mindless or any(type(body) is PortalVehicleTractionBody and body.animal.kind is CombatMount.SKELETAL_STEED
                    for _,body in request.subjects(request.view))
            if mindless:
                def blocked(rows):
                    return any(route.relation is PortalRouteRelation.CROSSING and any(
                        history.threshold.shape.boundary_id==offer.shape.boundary_id
                        and history.active and _current_source(request.view,history.threshold.source).active
                        for history in request.view.histories) for offer,route in rows)
                candidates.sort(key=blocked)
        rows=candidates[0]
        for offer,route in rows:
            if route.relation is PortalRouteRelation.CROSSING:
                for identifier in subjects:sides[offer.shape.boundary_id,identifier]=route.to_side
        selected.append((first,last,rows))
    return tuple(selected)


def _put_portal_injury(before,updates,actor,injury):
    from towr.domain.pc_drowned_prayer_models import _put_injury
    _put_injury(before,updates,actor,injury)


def _portal_independent_drained(view,actor):
    from towr.domain.condition_models import Condition
    from towr.domain.pc_ailment_prayer_models import pc_ailment_independent_conditions,pc_ailment_state
    # Query the remaining Portal bank, not the ambiguous old body flag.
    independent=pc_ailment_independent_conditions(view,actor)
    ailments=pc_ailment_state(view,actor).conditions
    return Condition.DRAINED in (independent|ailments)


def pc_portal_known_route_blocked(state,actor,path):
    """Read only known mindless prohibitions; unknown geometry grants nothing."""
    spec=state.source.battlefield
    if spec is None or spec.faith_context is None or spec.faith_context.portal_scene is None:return False
    if not pc_portal_touches_route(state,actor,path):return False
    from towr.domain.faith_undead_prayer_models import UndeadMind
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    subjects=tuple(identifier for identifier,_ in pc_portal_physical_subjects(state,actor))
    if not any(row.actor_id in subjects and row.mind is UndeadMind.MINDLESS
            and not _confirmed_dead(state,row.actor_id,pc_actor_injury(state,row.actor_id))
            for row in _scene(state).undead_minds):return False
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    plan=PortalMovementPlan(actor,state.round_state,state.battlefield,pc_actor_injury(state,actor).conditions,
        pc_battlefield_actor_speed(state,actor),path,(),PortalMovementBudget.MANOEUVRE)
    request=PortalRouteSegmentRequest(state.source.id+':known-portal-route:'+actor,pc_portal_segment_view(state),plan)
    paths=_segment_paths(request)  # Missing facts cannot be scored as a known legal alternative.
    return any(route.relation is PortalRouteRelation.CROSSING and any(
        history.active and history.threshold.shape.boundary_id==offer.shape.boundary_id
        and _current_source(request.view,history.threshold.source).active for history in request.view.histories)
        for _,_,rows in paths for offer,route in rows)


def _caster_presence(view,threshold):
    from towr.domain.faith_undead_prayer_models import PortalCasterPresence,PortalCasterStatus
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_actor_models import pc_actor_injury
    owner=threshold.source.activation.actor_id
    if owner not in tuple(row.entity_id for row in view.battlefield.spatial.placements):status=PortalCasterStatus.LEFT
    elif _confirmed_dead(view,owner,pc_actor_injury(view,owner)):status=PortalCasterStatus.DEAD
    else:status=PortalCasterStatus.PRESENT
    return PortalCasterPresence(_scene(view).gm_confirmation_id,owner,status)


def settle_portal_segment_contacts(request,changes,*,phase='completed'):
    """Settle a completed owner-local phase without inventing a native event.

    Its enclosing proof rederives this physical prefix and all contact prices.
    The request is an observation source, never an executed action receipt.
    """
    if not changes.get('morr_protections',request.view.morr_protections):return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_morr_combat_models import settle_morr_contacts
    from towr.domain.pc_melee_result_models import PcMeleeState
    current=request.view;layers=[]
    while type(current) in (PortalPhysicalView,MorrPhysicalView):
        if type(current) is MorrPhysicalView:layers.append(current.changes)
        current=current.previous
    if type(current) is not PcMeleeState:
        raise TypeError('Portal contact phase lost its actual native preceding frame')
    proposed={}
    for layer in reversed(layers):proposed.update(layer)
    proposed.update(changes)
    settle_morr_contacts(current,request,proposed,
        _portal_phase_id=request.id+':physical-contact:'+phase)
    changes.update(proposed)


def _calculate_segment(request,crossings,test_fates,water_tests=(),*,roll=None):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_undead_prayer_models import (PortalCrossingRequest,PortalCrossingGeometry,
        PortalCasterStatus,UndeadMind)
    from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate,pc_prayer_test_resource_updates
    from towr.domain.pc_prayer_projection import consume_pc_prayer_test
    from towr.domain.pc_opposed_test_models import pc_opposed_tie_break
    from towr.domain.test_models import OpposedTestRequest
    from towr.rules.opposed_test import complete_opposed_test
    from towr.domain.faith_portal_condition_models import PortalDrainedGroupApplication,PortalDrainedCleanup
    from towr.domain.pc_battlefield_models import with_actor_placement
    if type(crossings) is not tuple or type(test_fates) is not tuple or type(water_tests) is not tuple:
        raise TypeError('Portal segment retains exact immutable ordered crossings and Fate receipts')
    if any(type(row) is not PortalCrossingResult for row in crossings) or any(type(row) is not PcPrayerTestFate for row in test_fates):
        raise TypeError('Portal segment cannot replace actual crossing/Test source types')
    before=request.view;plan=request.plan;actor=plan.actor_id
    from towr.domain.pc_battle_howl_models import battle_howl_route_echo,battle_howl_quality
    charge_echo=battle_howl_route_echo(before,plan)
    histories={row.threshold.id:row for row in before.histories}
    sides={(row.boundary_id,row.actor_id):row for row in before.sides}
    changes={'morr_protections':before.morr_protections,'battlefield':before.battlefield}
    actualcross=[];actualtests=[];actualwater=[];orderedtests=[];crossindex=0;testindex=0;waterindex=0
    completed=[];blocked=False;moved=False;interrupted=False;water_attempted=False;paused_water=False
    origin = plan.previous.spatial.placement_for(actor).zone_id
    paused_stand_and_shoot = plan.stand_and_shoot_stop == (origin, False)
    def view():return PortalPhysicalView(MorrPhysicalView(before,dict(changes)),tuple(histories.values()),tuple(sides.values()))
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    def movement_price():
        if (plan.budget in (PortalMovementBudget.FREE,PortalMovementBudget.GIVE_GROUND,PortalMovementBudget.INTERCEPTOR,PortalMovementBudget.SILVER_HORN)
                and not _confirmed_dead(view(),actor,pc_actor_injury(view(),actor))):
            _portal_movement_body_price(before,changes,actor,request.id+':movement-body-use')
    def physical_prefix(phase):
        nonlocal interrupted
        movement_price()
        settle_portal_segment_contacts(request,changes,phase=phase)
        if (plan.budget is not PortalMovementBudget.FORCED
                and _confirmed_dead(view(),actor,pc_actor_injury(view(),actor))):interrupted=True
    def test(base,*,frozen=False):
        nonlocal testindex
        current=view()
        if roll is None:
            if testindex>=len(test_fates):raise ValueError('Portal omitted an actual opposed Test/Fate choice')
            receipt=test_fates[testindex]
        else:receipt=roll(current,base,frozen)
        if not _same(receipt.base,base):raise ValueError('Portal Test changed the current body/Skill/price or frozen source')
        if frozen:
            from towr.domain.talent_test_source import validate_completed_talent_test
            if receipt.decline is not None or receipt.glorious is not None or receipt.result.test.honour_bound is not None:
                raise ValueError('a dead or departed caster cannot spend Fate or act through a frozen opposition')
            validate_completed_talent_test(base.test,receipt.result.test)
            if not _same(receipt.result.source,base):raise ValueError('frozen opposition changed the saved activation Test')
        else:
            changes.update(pc_prayer_test_resource_updates(current,receipt))
            consume_pc_prayer_test(before,changes,receipt.result)
        actualtests.append(receipt);orderedtests.append(receipt);testindex+=1
        return receipt.result
    for edge_index,(original,last,path) in enumerate(_segment_paths(request)):
        if paused_stand_and_shoot:
            break
        from towr.domain.pc_water_movement_models import (
            water_swimming_subjects,PcWaterSwimmingRequest,PcWaterSwimmingProof,validate_pc_water_swimming,
            water_following_dogs,water_edge_required,water_edge_passage,dry_water_edge,
            dry_water_position,set_dry_water_position,
        )
        from towr.domain.pc_trained_pet_models import following_dogs
        from towr.domain.pc_battlefield_models import battlefield_is_midair
        subjects=request.subjects(view())
        dogs=tuple(dog for subject,attached in subjects if attached is None
            for dog in following_dogs(view(),subject))
        dog_destinations={}
        failed_water=False
        dry_edge=original!=last and plan.budget is not PortalMovementBudget.FORCED and dry_water_edge(view(),original,last)
        if dry_edge and not dry_water_position(view(),actor,original):
            raise ValueError('dry water passage requires actual dry origin')
        swimming=(() if plan.budget is PortalMovementBudget.FORCED else
            water_swimming_subjects(view(),actor,original,last))
        for swimmer in swimming:
            current=view()
            prepared=PcWaterSwimmingRequest(request.id+':water:'+str(waterindex),current,actor,swimmer,original,last,
                charge_echo=charge_echo)
            if roll is None:
                if waterindex>=len(water_tests):raise ValueError('water route omitted an actual swimming Test')
                receipt=validate_pc_water_swimming(water_tests[waterindex],prepared)
            else:receipt=PcWaterSwimmingProof(prepared,roll(current,prepared.test,False))
            changes.update(receipt.updates);actualwater.append(receipt);orderedtests.append(receipt.fate)
            waterindex+=1;water_attempted=True
            if not receipt.passed:
                failed_water=True
                if receipt.destination_zone_id==original:blocked=True
                break
        if blocked:break
        if not failed_water and not battlefield_is_midair(view().battlefield,last,zone=True):
            passage=water_edge_passage(view(),original,last)
            for dog in dogs:
                # The master may swim, walk on water or fly without the dog.
                # Keep the two physical creatures at the positions they can reach.
                water=water_edge_required(view(),actor,original,last)
                if water and (passage is None or not passage.swimmable):continue
                if plan.budget is PortalMovementBudget.FORCED:continue
                destination=last
                if dog.actor_id in water_following_dogs(view(),actor,original,last):
                    current=view()
                    prepared=PcWaterSwimmingRequest(request.id+':water:'+str(waterindex),current,actor,dog.actor_id,original,last)
                    if roll is None:
                        if waterindex>=len(water_tests):raise ValueError('water route omitted an actual Dog swimming Test')
                        receipt=validate_pc_water_swimming(water_tests[waterindex],prepared)
                    else:receipt=PcWaterSwimmingProof(prepared,roll(current,prepared.test,False))
                    changes.update(receipt.updates);actualwater.append(receipt);orderedtests.append(receipt.fate)
                    waterindex+=1
                    destination=receipt.destination_zone_id
                dog_destinations[dog.actor_id]=destination
        def move_following_dogs(zone,*,crossing=None):
            if not dog_destinations:return
            from towr.domain.faith_portal_scene_models import PortalActorSideFact
            moved=[]
            for dog in view().pets:
                if dog.actor_id not in dog_destinations:
                    moved.append(dog);continue
                destination=dog_destinations[dog.actor_id]
                if destination!=last and crossing is not None:
                    moved.append(dog);continue
                if crossing is None:zone_for_dog=destination
                else:zone_for_dog=zone
                facts=dog.portal_sides
                if crossing is not None:
                    boundary,route=crossing
                    known=next((fact for fact in facts if fact.boundary_id==boundary),None)
                    if known is None or known.side is not route.from_side:
                        # The animal is independent; a missing or opposite side
                        # never grants it the owner's actual movement.
                        del dog_destinations[dog.actor_id]
                        moved.append(dog);continue
                    fact=PortalActorSideFact(request.id+':dog-side:'+boundary+':'+dog.actor_id,
                        route.gm_confirmation_id,boundary,dog.actor_id,zone,route.to_side)
                    facts=(*tuple(row for row in facts if row.boundary_id!=boundary),fact)
                moved.append(replace(dog,zone_id=zone_for_dog,portal_sides=facts,
                    dry_position=dog.dry_position if zone_for_dog==dog.zone_id else dry_edge))
            changes['pets']=tuple(moved)
        ordered=sorted(((offer,route) for offer,route in path if route.relation is PortalRouteRelation.CROSSING),
            key=lambda pair:pair[1].crossing_order)
        for offer,route in ordered:
            boundary=offer.shape.boundary_id
            origin=view().battlefield.spatial.placement_for(actor).zone_id
            relevant=tuple(history for history in histories.values() if history.threshold.shape.boundary_id==boundary
                and not any(type(event).__name__=='PortalDawnBoundary' for event in history.events))
            current=view()
            effective=tuple(history for history in relevant if _current_source(current,history.threshold.source).active)
            subjects=request.subjects(current)
            # Classify every actual body before the first die. Missing animal
            # facts cannot be discovered only after the rider spent Fate.
            qualified=tuple((identifier,_portal_creature(current,identifier,attached,effective=bool(effective)))
                for identifier,attached in subjects)
            group=[]
            for subject,creature in qualified:
                for history in relevant if creature is not None else ():
                    threshold=history.threshold;current=view();identifier=request.id+':cross:'+str(len(actualcross))
                    attached=dict(request.subjects(current))[subject]
                    from towr.domain.pc_vehicle_portal_models import PortalVehicleTractionBody
                    traction=attached if type(attached) is PortalVehicleTractionBody else None
                    origin=current.battlefield.spatial.placement_for(actor if request.vehicle_drive is None or traction is not None else subject).zone_id
                    geometry=PortalCrossingGeometry(route.gm_confirmation_id,boundary,subject,route.from_side,
                        route.to_side,origin,last,route.crossing_zone_id)
                    presence=_caster_presence(current,threshold);source=_current_source(current,threshold.source)
                    needs=source.active and creature.mind is UndeadMind.SENTIENT
                    one=other=None;baseone=baseother=tie=None
                    if needs:
                        baseone=_willpower(current,subject,identifier+':creature-willpower')
                        if charge_echo and subject==actor:
                            baseone=replace(baseone,test=battle_howl_quality(current,actor,baseone.test))
                        one=test(baseone)
                        current=view()
                        if presence.status is PortalCasterStatus.PRESENT:
                            baseother=_willpower(current,threshold.source.activation.actor_id,identifier+':caster-willpower')
                            other=test(baseother)
                        else:
                            from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
                            frozen=threshold.activation_willpower.test
                            baseother=replace(threshold.activation_willpower,test=replace(frozen,luckstone=None,
                                id=identifier+':frozen-caster-willpower',quality_modifiers=tuple(
                                    value for value in frozen.quality_modifiers if value.rule_id!=HONOUR_BOUND_GLORIOUS_RULE_ID)))
                            other=test(baseother,frozen=True)
                        tie=pc_opposed_tie_break(current,subject,threshold.source.activation.actor_id)
                    from towr.domain.pc_bilocation_combat import portal_physical_body_id
                    body_id=subject if traction is not None else portal_physical_body_id(current,subject)
                    raw=PortalCrossingRequest(identifier,threshold,source,creature,geometry,current.battlefield,
                        traction.conditions if traction is not None else pc_actor_injury(current,subject).conditions,presence,
                        None if one is None else one.source,
                        None if other is None or presence.status is not PortalCasterStatus.PRESENT else other.source,tie,
                        attached_subject=attached if traction is None else None,traction_subject=traction,
                        physical_body_id=None if body_id==subject else body_id)
                    opposed=None if one is None else complete_opposed_test(OpposedTestRequest(identifier+':opposed',
                        one.source.test,other.source.test,tie),one.test,other.test)
                    actual=PortalCrossingResult(raw,one,other,opposed)
                    if roll is None:
                        if crossindex>=len(crossings) or not _same(crossings[crossindex],actual):
                            raise ValueError('Portal crossing changed the actual prepared geometry, Tests or opposition')
                    crossindex+=1;actualcross.append(actual)
                    if not actual.passed:
                        histories[threshold.id]=replace(history,events=(*history.events,actual))
                        blocked=True;break
                    group.append(actual)
                if blocked:break
            if blocked:break
            # Only now did the body really cross the physical line. Passing
            # one of several wards is not itself a separate physical move.
            for subject,_ in subjects:
                condition_before=view();fresh=[];cleanups=[]
                for actual in (event for event in group if event.request.creature.actor_id==subject):
                    history=histories[actual.request.threshold.id]
                    after=replace(history,events=(*history.events,actual));histories[history.threshold.id]=after
                    new=next((cause for cause in after.drained_causes if cause.crossing.request.id==actual.request.id),None)
                    if new is not None:fresh.append((after,new))
                    if after.removed_source_ids!=history.removed_source_ids:
                        cleanups.append(PortalDrainedCleanup(history,after))
                application=None
                if fresh:
                    application=PortalDrainedGroupApplication(request.id+':drained:'+str(len(actualcross))+':'+subject,
                        tuple(row[0] for row in fresh),tuple(row[1] for row in fresh))
                if fresh or cleanups:
                    from towr.domain.faith_morr_portal_models import MorrPortalConditionChange
                    receipt=MorrPortalConditionChange(request.id+':body:'+str(len(actualcross))+':'+subject,
                        subject,condition_before,tuple(histories.values()),
                        () if application is None else (application,),tuple(cleanups))
                    _apply_portal_condition_change(before,changes,receipt)
            field=request.position(view().battlefield,route.crossing_zone_id)
            if route.crossing_zone_id!=original:
                bodies=tuple(body for body,attached in subjects if attached is None)
                field=set_dry_water_position(view(),field,bodies,route.crossing_zone_id,dry=dry_edge)
            changes['battlefield']=field
            if route.crossing_zone_id==last and original!=last and (not completed or completed[-1]!=last):
                completed.append(last)
            from towr.domain.faith_portal_scene_models import PortalActorSideFact
            for subject,_ in subjects:
                sides[boundary,subject]=PortalActorSideFact(request.id+':side:'+boundary+':'+subject,route.gm_confirmation_id,
                    boundary,subject,route.crossing_zone_id,route.to_side)
            move_following_dogs(route.crossing_zone_id,crossing=(boundary,route))
            moved=True
            if route.crossing_zone_id!=origin:
                physical_prefix('crossing:'+str(len(actualcross)))
                if interrupted:break
        if blocked or interrupted:break
        positioned = request.position(view().battlefield,last)
        if original!=last:
            bodies=tuple(body for body,attached in request.subjects(view()) if attached is None)
            positioned=set_dry_water_position(view(),positioned,bodies,last,dry=dry_edge)
        if original == last and plan.budget is PortalMovementBudget.GIVE_GROUND:
            moved = moved or positioned != view().battlefield
        changes['battlefield']=positioned
        if original!=last:
            move_following_dogs(last)
            if not completed or completed[-1]!=last:completed.append(last)
            moved=True
            physical_prefix('edge:'+str(len(completed)))
            if interrupted:break
        if failed_water:
            blocked=True
            break
        from towr.domain.pc_water_movement_models import water_crossing_hazards_present
        if original!=last and water_crossing_hazards_present(view(),actor,original,last,forced=plan.budget is PortalMovementBudget.FORCED):
            paused_water=True
            paused_stand_and_shoot = plan.stand_and_shoot_stop == (last, False)
            break
        if plan.stand_and_shoot_stop == (last, False):
            paused_stand_and_shoot = True
            break
    field=view().battlefield
    if not blocked and not interrupted and not paused_water and not paused_stand_and_shoot and plan.close_to_ids:
        positioned=request.position(field,field.spatial.placement_for(actor).zone_id,plan.close_to_ids)
        moved=moved or positioned!=field
        field=positioned
        paused_stand_and_shoot = plan.stand_and_shoot_stop == (
            field.spatial.placement_for(actor).zone_id, True)
    if moved or water_attempted:
        if plan.budget is PortalMovementBudget.FREE:
            used=field.spatial.free_move_used_entity_ids
            if actor not in used:field=replace(field,spatial=replace(field.spatial,free_move_used_entity_ids=(*used,actor)))
        if not blocked and not interrupted and not paused_water and not paused_stand_and_shoot and not plan.close_to_ids:
            field=request.position(field,field.spatial.placement_for(actor).zone_id,plan.close_to_ids)
        changes['battlefield']=field
        movement_price()
    settle_portal_segment_contacts(request,changes)
    if roll is None and (crossindex!=len(crossings) or testindex!=len(test_fates) or waterindex!=len(water_tests)):
        raise ValueError('Portal retains no unused/replayed crossing or Test/Fate receipts')
    values=dict(histories=tuple(histories.values()),sides=tuple(sides.values()),battlefield=changes['battlefield'],
        completed_zone_ids=tuple(completed),moved=moved,blocked=blocked,interrupted=interrupted,updates=changes,
        paused_water=paused_water,paused_stand_and_shoot=paused_stand_and_shoot,
        remaining_zone_ids=plan.traversed_zone_ids[len(completed):] if paused_water or paused_stand_and_shoot else (),
        ordered_test_fates=tuple(orderedtests))
    if roll is not None:return values,tuple(actualcross),tuple(actualtests),tuple(actualwater)
    return values


def execute_pc_portal_segment(request,rng,decisions=None):
    from towr.rules.pc_prayer_test_resolution import resolve_pc_prayer_test
    from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate
    from towr.rules.test_resolution import resolve_test
    def roll(view,base,frozen):
        if not frozen:return resolve_pc_prayer_test(view,base,rng,decisions)
        from towr.domain.pc_prayer_test_fate_models import validate_pc_prayer_test_oath_scope
        validate_pc_prayer_test_oath_scope(None,base)
        return PcPrayerTestFate(base,PrayerTestResult(base,resolve_test(base.test,rng,decisions=decisions)))
    _,crossings,tests,water=_calculate_segment(request,(),(),roll=roll)
    return PortalRouteSegmentResult(request,crossings,tests,water)


def pc_portal_segment_view(before,updates=None):
    if type(before) is PortalPhysicalView and updates is None:
        return before
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    view=before if updates is None else MorrPhysicalView(before,updates)
    return PortalPhysicalView(view,pc_portal_histories(before),pc_portal_sides(before))


@dataclass(frozen=True,slots=True)
class PcPortalMovementProof:
    request:PcPortalMovementRequest
    result:PortalRouteSegmentResult

    def __post_init__(self):
        if type(self.request) is not PcPortalMovementRequest or type(self.result) is not PortalRouteSegmentResult:
            raise TypeError('native Portal move retains its full actual request and canonical segment')
        replace(self.request)
        canonical=PortalRouteSegmentRequest(self.request.id,pc_portal_segment_view(self.request.source),self.request.plan)
        if not _same(canonical,self.result.request):raise ValueError('Portal segment changed its actual native preceding phase')
        checked=replace(self.result)
        if not _same(checked,self.result):raise ValueError('Portal move changed a canonical derived body/field/history')
        if (type(self.result.updates) is not dict or self.result.updates.keys()!=checked.updates.keys()
                or any(not _same(self.result.updates[key],checked.updates[key]) for key in checked.updates)):
            raise ValueError('Portal move changed a cached typed physical update')

    @property
    def source(self):return self.request.source
    @property
    def id(self):return self.request.id


def execute_pc_portal_movement(request,rng,decisions=None):
    segment=PortalRouteSegmentRequest(request.id,pc_portal_segment_view(request.source),request.plan)
    return PcPortalMovementProof(request,execute_pc_portal_segment(segment,rng,decisions))


def apply_pc_portal_movement(before,proof,updates):
    if type(proof) is not PcPortalMovementProof or proof.source is not before:
        raise ValueError('Portal move must extend its exact actual complete preceding native frame')
    canonical=replace(proof)
    if not _same(canonical,proof):raise ValueError('Portal move changed its actual canonical physical result')
    updates.update(canonical.result.updates)


def pc_portal_fate_after_proof(actor,fate,proof):
    """Consume only actual ordered PC spends; saved corpse Tests never spend."""
    from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
    if type(proof) is PcVehicleDriveProof:
        spends=() if proof.portal is None else pc_portal_test_spends(proof.portal.ordered_test_fates)
    elif type(proof) not in pc_portal_movement_proof_types():return fate
    elif type(proof) in pc_portal_phase_proof_types():spends=proof.fate_spends
    else:spends=pc_portal_test_spends(proof.result.ordered_test_fates)
    for spend in spends:
        from towr.domain.honour_bound_models import HonourBoundUnmitigatedResult
        previous=(spend.source_request.fate_state if type(spend) is HonourBoundUnmitigatedResult else spend.previous_state)
        current=spend.fate_state if type(spend) is HonourBoundUnmitigatedResult else spend.state
        if previous.actor_id!=actor:continue
        if not _same(previous,fate):
            raise ValueError('Portal Willpower Fate must extend the actual preceding resource bank')
        fate=current
    return fate


def pc_portal_test_spends(receipts):
    """The two concrete paid Test choices, in their actual execution order."""
    return tuple(spend for receipt in receipts for spend in (
        receipt.glorious,None if receipt.result.test.honour_bound is None else receipt.result.test.honour_bound.activation)
        if spend is not None)


def pc_portal_movement_proof_types():
    from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
    return (PcPortalMovementProof,PcPortalDismountMovementProof,*pc_portal_phase_proof_types())


def pc_portal_phase_proof_types():
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    """Finite concrete phase owners, distinct from a generic event system."""
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
    from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
    from towr.domain.pc_water_rescue_models import PcWaterRescueProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof
    from towr.domain.pc_silver_horn_models import PcSilverHornEffectProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
    from towr.domain.pc_giant_models import PcGiantThrowProof
    from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof
    return (PcSilverHornEffectProof,PcInterceptorMovementProof,PcFeignedFlightProof,PcCunningPlanRetreatProof,PcGiantThrowProof,PcWhirlpoolDragProof,PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalForcedMovementProof,PcWaterRouteContinuationProof,PcWaterRescueProof,PcWaterManoeuvreCompletionProof)


def pc_portal_proof_banks(proof):
    if type(proof) in pc_portal_phase_proof_types():return proof.portal_histories,proof.portal_sides
    if type(proof) in pc_portal_movement_proof_types():return proof.result.histories,proof.result.sides
    raise TypeError('Portal history requires its actual concrete physical phase')


def apply_pc_portal_phase(before,proof,updates):
    from towr.domain.pc_silver_horn_models import PcSilverHornEffectProof,project_silver_horn
    if type(proof) is PcSilverHornEffectProof:
        updates.update(project_silver_horn(before,proof))
        return
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof,project_pc_feigned_flight
    if type(proof) is PcFeignedFlightProof:
        updates.update(project_pc_feigned_flight(before,proof))
        return
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof,project_cunning_plan_retreat
    if type(proof) is PcCunningPlanRetreatProof:
        updates.update(project_cunning_plan_retreat(before,proof))
        return
    from towr.domain.pc_giant_models import PcGiantThrowProof,project_giant_throw
    if type(proof) is PcGiantThrowProof:
        updates.update(project_giant_throw(before,proof))
        return
    from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof,project_whirlpool_drag
    if type(proof) is PcWhirlpoolDragProof:
        updates.update(project_whirlpool_drag(before,proof))
        return
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof,apply_pc_portal_manoeuvre
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof,apply_pc_portal_give_ground
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof,apply_pc_portal_forced_movement
    if type(proof) is PcPortalManoeuvreProof:return apply_pc_portal_manoeuvre(before,proof,updates)
    if type(proof) is PcPortalGiveGroundProof:return apply_pc_portal_give_ground(before,proof,updates)
    if type(proof) is PcPortalForcedMovementProof:return apply_pc_portal_forced_movement(before,proof,updates)
    raise TypeError('Portal movement has no admitted concrete phase owner')


def _apply_portal_condition_change(before,updates,receipt):
    from towr.domain.faith_morr_death_models import append_morr_mortality
    protections=list(updates.get('morr_protections',before.morr_protections))
    for index,ledger in enumerate(protections):
        if ledger.target_id==receipt.target_id:
            protections[index]=append_morr_mortality(ledger,receipt)
    updates['morr_protections']=tuple(protections)
    _put_portal_injury(before,updates,receipt.target_id,receipt.state)


def _portal_movement_body_price(before,updates,actor,identifier):
    """Existing incidental-action anatomy price, only for actual movement."""
    from towr.domain.pc_movement_body_models import apply_pc_movement_body_price
    apply_pc_movement_body_price(before,updates,actor,identifier)


def apply_pc_portal_boundary(before,boundary,updates):
    """The one actual shared calendar owner expires lines and own Drained."""
    from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
    from towr.domain.faith_undead_prayer_models import PortalDawnBoundary
    from towr.domain.faith_portal_condition_models import PortalDrainedCleanup
    from towr.domain.faith_morr_portal_models import MorrPortalConditionChange
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    if type(boundary) is not FaithHealingBoundary or not _same(boundary,replace(boundary)):
        raise TypeError('Portal expiry requires the actual existing complete GM calendar observation')
    if boundary.moment is not FaithHealingMoment.DAWN or not getattr(before,'faith_actors',()):return
    histories=pc_portal_histories(before)
    if not histories:return
    after=[];cleanups=[]
    for history in histories:
        if any(type(event) is PortalDawnBoundary for event in history.events):after.append(history);continue
        event=PortalDawnBoundary(boundary.id+':portal:'+history.threshold.id,boundary.gm_confirmation_id,
            history.threshold.source.activation.battle_id,history.threshold.id)
        following=replace(history,events=(*history.events,event));after.append(following)
        if history.drained_causes:cleanups.append(PortalDrainedCleanup(history,following))
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    actors=tuple(dict.fromkeys(cause.actor_id for cleanup in cleanups for cause in cleanup.removed_causes
        if cause.crossing.request.physical_actor_id == portal_physical_body_id(before,cause.actor_id)))
    for actor in actors:
        view=PortalPhysicalView(MorrPhysicalView(before,dict(updates)),histories,pc_portal_sides(before))
        receipt=MorrPortalConditionChange(boundary.id+':portal-body:'+actor,actor,view,tuple(after),(),
            tuple(cleanup for cleanup in cleanups if any(cause.actor_id==actor for cause in cleanup.removed_causes)))
        _apply_portal_condition_change(before,updates,receipt)

"""C66: finite off-turn interception windows, paid once and restored exactly."""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_interceptor_models import InterceptorEligibility, InterceptorPermission
from towr.domain.test_models import Skill
from towr.domain.pc_detachment_models import DetachmentTrigger,DetachmentPermission

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.resolution_models import GiveGroundResolutionResult
    from towr.domain.weapon_use_models import WeaponUse
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile


def _event(proof):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return pc_melee_proof_event(proof)


def _canonical(state):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    return canonical_pc_bound_frame(state)


def _source(source):
    from towr.domain.pc_melee_result_models import PcMeleeState
    if type(source) is not PcMeleeState:
        raise TypeError('Interceptor retains its complete canonical native before frame')


def require_interceptor_phase(source):
    _source(source)
    if (source.pending or source.pending_wound is not None or source.magic_pending is not None
            or new_interceptor_trigger(source) is not None or interceptor_body_pending(source)):
        raise ValueError('Interceptor phase waits for actual consequences and nested retreat reactions')


@dataclass(frozen=True, slots=True)
class InterceptorTrigger:
    history_index: int
    ground: GiveGroundResolutionResult

    def __post_init__(self):
        from towr.domain.resolution_models import GiveGroundResolutionResult
        if type(self.history_index) is not int or self.history_index < 0 or type(self.ground) is not GiveGroundResolutionResult:
            raise TypeError('Interceptor retains one actual completed Give Ground receipt')
        from towr.domain.wound_expiry_models import _readmit_children
        _readmit_children(self.ground)

    @property
    def target_id(self): return self.ground.mover_id


@dataclass(frozen=True, slots=True)
class PcInterceptorWindow:
    open_id: str
    candidates: tuple[str, ...]
    cursor: int = 0
    commit_id: str | None = None
    movement_id: str | None = None
    terrain_id: str | None = None
    strike_id: str | None = None

    def __post_init__(self):
        if type(self.open_id) is not str or not self.open_id.strip():
            raise TypeError('Interceptor window retains its exact opening receipt')
        if (type(self.candidates) is not tuple or len(set(self.candidates)) != len(self.candidates)
                or any(type(actor) is not str or not actor.strip() for actor in self.candidates)):
            raise TypeError('Interceptor window retains an ordered distinct actual actor bank')
        if type(self.cursor) is not int or not 0 <= self.cursor <= len(self.candidates):
            raise ValueError('Interceptor cursor cannot skip its actual candidate bank')
        for value in (self.commit_id,self.movement_id,self.terrain_id,self.strike_id):
            if value is not None and (type(value) is not str or not value.strip()):
                raise TypeError('Interceptor phases retain exact source receipt identities')
        if self.commit_id is None and any(value is not None for value in (self.movement_id,self.terrain_id,self.strike_id)):
            raise ValueError('Interceptor cannot move or strike before commitment')


def _ground(proof):
    from towr.domain.pc_give_ground_models import PcGiveGroundProof
    from towr.domain.pc_bitter_stagger_models import PcBitterGiveGroundProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
    if type(proof) in (PcGiveGroundProof,PcBitterGiveGroundProof): return proof.result
    if type(proof) is PcPortalGiveGroundProof: return proof.give_ground_result
    if type(proof) is PcFeignedFlightProof: return proof.ground
    if type(proof) is PcCunningPlanRetreatProof: return proof.give_ground_result
    return None


def _actors(state):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    active=pc_active_actor_ids(state)
    return tuple(dict.fromkeys((*(row.entity_id for row in state.round_state.participants if row.entity_id in active),*active)))


def _talent(state, actor):
    from towr.domain.talent_actor_models import actor_acquired_talents
    return next((row for row in actor_acquired_talents(state,actor) if row.id is TalentId.INTERCEPTOR),None)


def _facts(state,actor):
    from towr.domain.talent_actor_models import pc_talent_owner_facts,generated_talent_owner_facts
    if actor in state.source.pc_activation_order:return pc_talent_owner_facts(state.source.participant(actor))
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    source=pc_npc_creature_source(state,actor)
    if source is None:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        from towr.domain.talent_models import TalentOwnerFacts
        return pc_actor_npc_snapshot(state,actor).definition.talent_facts or TalentOwnerFacts()
    if type(source) is FullCreatureSource:
        from towr.domain.talent_models import TalentOwnerFacts
        return replace(source.definition.talent_facts or TalentOwnerFacts(),agility=source.characteristics.agility)
    return generated_talent_owner_facts(source)


def _used(state,actor):
    return any(type(proof:=_event(row)) is PcInterceptorDecisionProof and type(proof.grant) is InterceptorPermission
        and proof.actor_id==actor and proof.grant.round_number==state.round_state.round_number for row in state.history)


def _eligibility(state,trigger,actor):
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury,pc_opponent_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_changeling_models import latest_changeling_transformation
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    talent=_talent(state,actor)
    if talent is None or actor not in _actors(state) or trigger.target_id not in _actors(state):return None
    # Returning to a disguise cannot open a reaction to an earlier retreat.
    if latest_changeling_transformation(state,actor,history=state.history[trigger.history_index+1:]) is not None:
        return None
    before=trigger.ground.previous_state
    if actor not in tuple(row.entity_id for row in before.placements):return None
    if (state.battlefield.spatial.placement_for(actor).zone_id
            != before.placement_for(actor).zone_id):return None
    return InterceptorEligibility(actor,pc_actor_side(state,actor),pc_actor_side(state,trigger.target_id),
        state.round_state.round_number,talent,_facts(state,actor),pc_actor_injury(state,actor).conditions,
        trigger.ground,_used(state,actor),tuple(enemy for enemy in pc_opponent_ids(state,actor)
            if battlefield_range(state.battlefield,actor,enemy) is RangedWeaponRange.CLOSE))


def _new_give_ground_trigger(state):
    if state.battlefield is None or state.pending_wound is not None or state.magic_pending is not None:return None
    if not any(_talent(state,actor) is not None for actor in _actors(state)):return None
    from towr.domain.resolution_models import ConditionAfterGiveGroundRequest
    if state.pending and type(state.pending[0]) is ConditionAfterGiveGroundRequest:return None
    used={row.trigger.history_index for entry in state.history if type(row:=_event(entry)) is PcInterceptorOpenProof
        and type(row.trigger) is InterceptorTrigger}
    for index in range(len(state.history)-1,-1,-1):
        result=_ground(_event(state.history[index]))
        if result is None or result.origin_zone_id == result.destination_zone_id:continue
        if index in used:continue
        if result.state.round_number!=state.round_state.round_number:return None
        # A water crossing's real exposure belongs to the completed retreat,
        # before reactions to its new physical position. End-of-turn hazards
        # do not move ahead of this immediate permission.
        from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
        from towr.domain.pc_water_route_models import pending_pc_water_route
        from towr.domain.water_scene_models import WaterHazardFrequency
        hazard=expected_pc_water_hazard(state)
        if (hazard is not None and hazard.fact.frequency is WaterHazardFrequency.CROSSING
                or water_hazard_completion(state) is not None or pending_pc_water_route(state) is not None):return None
        return InterceptorTrigger(index,result)
    return None


def new_interceptor_trigger(state):
    from towr.domain.pc_detachment_models import new_detachment_trigger
    return _new_give_ground_trigger(state) or new_detachment_trigger(state)


def _history(state, identifier, kind):
    actual=next((row for entry in reversed(state.history) if type(row:=_event(entry)) is kind and row.id==identifier),None)
    if actual is None:raise ValueError('Interceptor phase lost its actual earlier native receipt')
    return actual


def interceptor_opening(state):
    return None if not state.interceptions else _history(state,state.interceptions[-1].open_id,PcInterceptorOpenProof)


def interceptor_suspends_phase(state,phase):
    """An actual enclosing phase waits while its Give Ground is intercepted."""
    if not getattr(state,'interceptions',()):return False
    opening=interceptor_opening(state)
    return phase in opening.source.history


def interceptor_suspends_index(state,index):
    return bool(getattr(state,'interceptions',()) and index<len(interceptor_opening(state).source.history))


def interceptor_aftermath_pending(state):
    """Immediate hit/retreat consequences finish before another candidate."""
    from towr.domain.pc_cleaving_blow_models import current_cleaving_wave,expected_cleaving_start
    if current_cleaving_wave(state) is not None or expected_cleaving_start(state) is not None:return True
    from towr.domain.pc_feigned_flight_models import feigned_flight_trigger
    from towr.domain.pc_riposte_models import pending_riposte
    from towr.domain.pc_weapon_area_models import current_weapon_area,weapon_hazard_completion
    return (feigned_flight_trigger(state) is not None or pending_riposte(state) is not None
        or current_weapon_area(state) is not None or weapon_hazard_completion(state) is not None)


def interceptor_body_pending(state):
    """Finite actual equipment/mount consequences cannot be skipped by proof."""
    from towr.domain.pc_shield_models import expected_pc_shield_drop
    from towr.domain.pc_npc_shield_models import expected_npc_shield_drop
    from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss
    if any(query(state) is not None for query in (expected_pc_shield_drop,expected_npc_shield_drop,
            expected_briarroot_weapon_loss)):return True
    from towr.domain.pc_runtime_features import PcMechanism,pc_mechanism_active
    if pc_mechanism_active(state,PcMechanism.BRIARROOT):
        from towr.domain.pc_briarroot_models import expected_briarroot_update
        from towr.domain.pc_melee_result_models import pc_melee_briarroot_weapon_drop
        if expected_briarroot_update(state) is not None or pc_melee_briarroot_weapon_drop(state) is not None:return True
    if pc_mechanism_active(state,PcMechanism.MOUNTS):
        from towr.domain.pc_mount_models import expected_pc_dismount
        from towr.domain.pc_falling_models import expected_pc_falling_request
        if expected_pc_dismount(state) is not None or expected_pc_falling_request(state) is not None:return True
    return False


def interceptor_commitment(state):
    if not state.interceptions or state.interceptions[-1].commit_id is None:return None
    return _history(state,state.interceptions[-1].commit_id,PcInterceptorDecisionProof)


def _able(state, actor):
    from towr.domain.pc_golden_voice_models import _available_body
    return _available_body(state,actor)


def _target_present(state,actor):
    from towr.domain.pc_miracle_patient_models import miracle_patient_present
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    return (actor in _actors(state) and miracle_patient_present(state,actor)
        and not _confirmed_dead(state,actor,pc_actor_injury(state,actor)))


def _can_intercept(state,actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    return (actor in _actors(state) and _able(state,actor)
        and not pc_actor_injury(state,actor).conditions.has(Condition.BROKEN))


def interceptor_ready_use(state,actor):
    """Only already-held implements or an actual natural Melee profile."""
    from towr.domain.pc_actor_models import pc_actor_inventory,pc_actor_npc_snapshot
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.weapon_use_models import build_weapon_use
    from towr.domain.pc_oath_models import oath_allows_attack
    inventory=pc_actor_inventory(state,actor)
    uses=[]
    if inventory is not None:
        if actor in state.source.pc_activation_order:
            from towr.domain.pc_weapon_inventory import _usable_pc_grips
            hands=_usable_pc_grips(state.participant(actor))
        else:
            from towr.domain.pc_npc_weapon_inventory import _usable_npc_grips
            hands=_usable_npc_grips(state,pc_actor_npc_snapshot(state,actor))
        for item in inventory.items:
            if item.location is not WeaponItemLocation.HELD:continue
            try:use=build_weapon_use(actor,inventory,item.id,usable_hands=hands)
            except ValueError:continue
            if use.skill is Skill.MELEE and oath_allows_attack(state,actor,Skill.MELEE,weapon_use=use):
                # Dual Wield retains both actual held sources and hands. It
                # never draws a carried contributor during the reaction.
                for other in inventory.items:
                    if other.id==item.id or other.location is not WeaponItemLocation.HELD:continue
                    try:combined=build_weapon_use(actor,inventory,item.id,(other.id,),usable_hands=hands)
                    except ValueError:continue
                    if not oath_allows_attack(state,actor,Skill.MELEE,weapon_use=combined):continue
                    use=combined
                    break
                uses.append(use)
    if uses:return min(uses,key=lambda use:use.primary_item_id),None
    if actor not in state.source.pc_activation_order:
        definition=pc_actor_npc_snapshot(state,actor).definition
        profile=next((row for row in definition.attacks if row.skill is Skill.MELEE and row.hands is None),None)
        if profile is not None:return None,profile
    return None


def interceptor_plan(state,trigger,actor):
    eligibility=_eligibility(state,trigger,actor)
    if eligibility is None or not eligibility.eligible or not _can_intercept(state,actor) or not _target_present(state,trigger.target_id):return None
    from towr.domain.pc_oath_models import oath_allows_attack
    if not oath_allows_attack(state,actor,Skill.MELEE):return None
    ready=interceptor_ready_use(state,actor)
    if ready is None:return None
    origin=state.battlefield.spatial.placement_for(actor).zone_id
    target=state.battlefield.spatial.placement_for(trigger.target_id).zone_id
    if target!=trigger.ground.destination_zone_id:return None
    path=() if origin==target else (target,)
    from towr.domain.pc_actor_models import pc_actor_injury
    if path and pc_actor_injury(state,actor).conditions.has(Condition.PRONE):return None
    if path and not state.battlefield.spatial.graph.are_adjacent(origin,target):return None
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available
    if not battlefield_path_available(state,actor,path,close_to_ids=(trigger.target_id,)):return None
    # Missing GM geometry is an unavailable route, never a paid attempt that
    # later fails at construction. Actual opposed crossings still roll after
    # commitment and retain their real partial movement and consequences.
    from towr.domain.pc_portal_prayer_models import (
        PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,
        pc_portal_segment_view,_segment_paths,
    )
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    route=PortalMovementPlan(actor,state.round_state,state.battlefield,pc_actor_injury(state,actor).conditions,
        pc_battlefield_actor_speed(state,actor),path,(trigger.target_id,),PortalMovementBudget.INTERCEPTOR)
    try:_segment_paths(PortalRouteSegmentRequest(state.source.id+':interceptor-route-preview:'+actor,
        pc_portal_segment_view(state),route))
    except ValueError:return None
    return eligibility,path,*ready


@dataclass(frozen=True,slots=True)
class PcInterceptorOpenProof:
    source:PcMeleeState
    trigger:InterceptorTrigger|DetachmentTrigger=field(init=False)
    candidates:tuple[str,...]=field(init=False)

    def __post_init__(self):
        _source(self.source)
        trigger=new_interceptor_trigger(self.source)
        if trigger is None:raise ValueError('Off-turn reaction opening needs an actual new movement trigger')
        object.__setattr__(self,'trigger',trigger)
        if type(trigger) is DetachmentTrigger:
            from towr.domain.pc_detachment_models import detachment_candidate
            candidates=detachment_candidate(self.source,trigger,_actors(self.source))
        else:
            candidates=tuple(actor for actor in _actors(self.source)
                if (context:=_eligibility(self.source,trigger,actor)) is not None and context.eligible)
        object.__setattr__(self,'candidates',candidates)

    @property
    def id(self):
        if type(self.trigger) is DetachmentTrigger:
            return self.source.source.id+':detachment:'+str(self.trigger.history_index)+':'+self.trigger.trooper_id
        return self.source.source.id+':intercept:'+str(self.trigger.history_index)


@dataclass(frozen=True,slots=True)
class PcInterceptorDecisionProof:
    source:PcMeleeState
    grant:InterceptorPermission|DetachmentPermission|None=field(init=False)
    path:tuple[str,...]=field(init=False)
    use:WeaponUse|None=field(init=False)
    natural:NpcAttackProfile|None=field(init=False)

    def __post_init__(self):
        require_interceptor_phase(self.source)
        if not self.source.interceptions:raise ValueError('Interceptor decision requires its actual window')
        window=self.source.interceptions[-1]
        if window.commit_id is not None or window.cursor>=len(window.candidates):raise ValueError('Interceptor decision is already closed')
        opening=interceptor_opening(self.source)
        if type(opening.trigger) is DetachmentTrigger:
            from towr.domain.pc_detachment_models import detachment_plan
            chosen=detachment_plan(self.source,opening.trigger,self.actor_id)
            aim=None
            if chosen is not None and not chosen[2]:
                from towr.domain.pc_npc_aim_models import current_npc_aim
                actual=current_npc_aim(self.source,self.actor_id)
                aim=actual if actual is not None and actual.bonus.target_id==opening.trigger.target_id else None
            grant=(None if chosen is None else DetachmentPermission(self.id,opening.trigger,self.actor_id,
                self.source.round_state,chosen[1].skill,chosen[2],aim))
            plan=None if chosen is None else (None,chosen[0],chosen[1],None)
        else:
            plan=interceptor_plan(self.source,opening.trigger,self.actor_id)
            grant=(None if plan is None else InterceptorPermission(self.id,plan[0],self.source.round_state))
        object.__setattr__(self,'grant',grant)
        object.__setattr__(self,'path',() if plan is None else plan[1])
        object.__setattr__(self,'use',None if plan is None else plan[2])
        object.__setattr__(self,'natural',None if plan is None else plan[3])

    @property
    def actor_id(self):return self.source.interceptions[-1].candidates[self.source.interceptions[-1].cursor]
    @property
    def id(self):return self.source.interceptions[-1].open_id+':actor:'+self.actor_id


@dataclass(frozen=True,slots=True)
class PcInterceptorAdvanceProof:
    source:PcMeleeState
    def __post_init__(self):
        require_interceptor_phase(self.source)
        if not self.source.interceptions or not interceptor_actor_finished(self.source):
            raise ValueError('Interceptor cannot skip its actual committed movement or strike')
    @property
    def id(self):return self.source.interceptions[-1].commit_id+':end'


@dataclass(frozen=True,slots=True)
class PcInterceptorEndProof:
    source:PcMeleeState
    def __post_init__(self):
        require_interceptor_phase(self.source)
        if (not self.source.interceptions or self.source.pending or self.source.pending_wound is not None
                or self.source.interceptions[-1].cursor!=len(self.source.interceptions[-1].candidates)):
            raise ValueError('Interceptor cannot restore a parent before its actual window is settled')
    @property
    def id(self):return self.source.interceptions[-1].open_id+':close'


def interceptor_can_strike(state):
    commit=interceptor_commitment(state)
    if commit is None or state.interceptions[-1].movement_id is None:return False
    from towr.domain.pc_interceptor_movement_models import interceptor_terrain_test,interceptor_route_pending
    if interceptor_route_pending(state) or interceptor_terrain_test(state) is not None:return False
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if type(commit.grant) is DetachmentPermission:
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
        from towr.domain.pc_actor_models import pc_actor_injury
        if not (bool(state.live_party and state.live_enemies) and _can_intercept(state,commit.actor_id)
                and _target_present(state,commit.grant.target_id) and interceptor_strike_use(state,commit) is not None):return False
        if commit.grant.charge:
            return (not pc_actor_injury(state,commit.actor_id).conditions.has(Condition.PRONE)
                and battlefield_range(state.battlefield,commit.actor_id,commit.grant.target_id) is RangedWeaponRange.CLOSE)
        if commit.grant.skill is Skill.SHOOTING:
            from towr.domain.pc_npc_ranged_models import _held_npc_ranged
            try:_held_npc_ranged(state,commit.actor_id,loaded=True)
            except ValueError:return False
        return pc_battlefield_attack_available(state,commit.actor_id,commit.grant.target_id)
    return (bool(state.live_party and state.live_enemies) and _can_intercept(state,commit.actor_id)
        and _target_present(state,commit.grant.target_id)
        and battlefield_range(state.battlefield,commit.actor_id,commit.grant.target_id) is RangedWeaponRange.CLOSE
        and (commit.use is None or interceptor_strike_use(state,commit) is not None))


def interceptor_strike_use(state,commit):
    """Keep the chosen physical implements; admit their actual current body."""
    if commit.use is None:return None
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    from towr.domain.weapon_use_models import build_weapon_use
    inventory=pc_actor_inventory(state,commit.actor_id)
    if inventory is None:return None
    try:
        use=build_weapon_use(commit.actor_id,inventory,commit.use.primary_item_id,
            commit.use.contributor_item_ids,usable_hands=pc_actor_usable_hands(state,commit.actor_id))
    except (ValueError,KeyError):return None
    for identifier in commit.use.item_ids:
        before,after=commit.use.inventory.item(identifier),inventory.item(identifier)
        if (before.source,before.initial_actor_id,before.source_item_id,before.unit_index,before.grip)!=(
                after.source,after.initial_actor_id,after.source_item_id,after.unit_index,after.grip):return None
    return use


def interceptor_actor_finished(state):
    if not state.interceptions or state.pending or state.pending_wound is not None or state.magic_pending is not None:return False
    window=state.interceptions[-1]
    from towr.domain.pc_interceptor_movement_models import interceptor_route_pending
    if interceptor_route_pending(state):return False
    from towr.domain.pc_interceptor_movement_models import interceptor_terrain_test
    if interceptor_terrain_test(state) is not None:return False
    if window.strike_id is not None and interceptor_aftermath_pending(state):return False
    if interceptor_body_pending(state):return False
    return window.commit_id is not None and window.movement_id is not None and (
        window.strike_id is not None or not interceptor_can_strike(state))


def build_pc_interceptor_strike(state):
    if (not state.interceptions or state.pending or state.pending_wound is not None
            or state.interceptions[-1].strike_id is not None or interceptor_body_pending(state)
            or not interceptor_can_strike(state)):return None
    commit=interceptor_commitment(state)
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    identifier=commit.id+':strike'
    if commit.use is not None:
        from towr.domain.enchanted_item_models import HailArrowWindow
        intent=build_pc_explicit_attack_weapon_intent(state,commit.actor_id,commit.grant.target_id,identifier,
            weapon_use=interceptor_strike_use(state,commit),
            hail_window=HailArrowWindow.DETACHMENT if type(commit.grant) is DetachmentPermission else None)
    else:
        intent=build_pc_explicit_attack_weapon_intent(state,commit.actor_id,commit.grant.target_id,identifier,
            natural_attack=commit.natural)
    from towr.domain.pc_melee_result_models import prepare_pc_weapon_kernel
    if type(commit.grant) is DetachmentPermission and commit.grant.charge:
        kernel,protection=prepare_pc_weapon_kernel(state,intent,identifier,charge=None,crown=None,reaction_charge=commit.grant)
    else:
        kernel,protection=prepare_pc_weapon_kernel(state,intent,identifier,charge=None,crown=None)
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeRequest
    return PcImmediateStrikeRequest(commit,state.round_state,kernel,intent),protection


def _stack_after(state,proof):
    from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof,PcInterceptorTerrainProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    stack=state.interceptions
    if type(proof) is PcInterceptorOpenProof:return (*stack,PcInterceptorWindow(proof.id,proof.candidates))
    if type(proof) is PcInterceptorEndProof:return stack[:-1]
    if not stack:raise ValueError('Interceptor phase lost its actual enclosing window')
    window=stack[-1]
    if type(proof) is PcInterceptorDecisionProof:
        window=(replace(window,cursor=window.cursor+1) if proof.grant is None else replace(window,commit_id=proof.id))
    elif type(proof) is PcInterceptorMovementProof:window=replace(window,movement_id=proof.id)
    elif type(proof) is PcInterceptorTerrainProof:window=replace(window,terrain_id=proof.id)
    elif type(proof) is PcInterceptorAdvanceProof:window=PcInterceptorWindow(window.open_id,window.candidates,window.cursor+1)
    elif type(proof) is PcImmediateStrikeProof:window=replace(window,strike_id=proof.request.id)
    return (*stack[:-1],window)


def validate_pc_interceptor_state(state):
    if type(state.interceptions) is not tuple or any(type(row) is not PcInterceptorWindow for row in state.interceptions):
        raise TypeError('Interceptor retains its exact finite nested window stack')
    from towr.domain.pc_interceptor_movement_models import INTERCEPTOR_MOVEMENT_PROOFS
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    stack=()
    class View:
        def __init__(self,stack):self.interceptions=stack
    scene = state.source.battlefield
    changing = scene is not None and any(row.murder_aspect_round is not None for row in scene.changelings)
    decisions: dict[str, PcInterceptorDecisionProof] = {}
    for index, entry in enumerate(state.history):
        proof=_event(entry)
        if type(proof) in (*INTERCEPTOR_PROOFS,*INTERCEPTOR_MOVEMENT_PROOFS):
            if proof.source.interceptions!=stack:raise ValueError('Interceptor replaced its actual preceding stack')
            if changing and (type(proof) is PcInterceptorOpenProof and type(proof.trigger) is DetachmentTrigger
                    or type(proof) is PcInterceptorDecisionProof and stack
                    and type(interceptor_opening(proof.source).trigger) is DetachmentTrigger):
                # Reconstruct even an empty candidate bank: a spirit cannot
                # nominate an ally or borrow the disguise's earlier weapon.
                if (not _same(proof.source.source, state.source)
                        or not _same(proof.source.history, state.history[:index])
                        or not _same(proof, replace(proof))):
                    raise ValueError('Changeling Detachment changed its movement, profile or preceding history')
                if type(proof) is PcInterceptorDecisionProof and proof.grant is not None:
                    decisions[proof.id] = proof
            stack=_stack_after(View(stack),proof)
        elif type(proof) is PcImmediateStrikeProof and type(proof.request.decision) is PcInterceptorDecisionProof:
            if changing and type(proof.request.grant) is DetachmentPermission:
                if (not stack or stack[-1].strike_id is not None or stack[-1].movement_id is None
                        or not _same(decisions.pop(stack[-1].commit_id, None), proof.request.decision)):
                    raise ValueError('Changeling Detachment requires its own unused decision and movement')
            stack=_stack_after(View(stack),proof)
    if stack!=state.interceptions:raise ValueError('Interceptor stack differs from its genuine phase receipts')


def project_pc_interceptor(state,proof):
    from towr.domain.pc_interceptor_movement_models import INTERCEPTOR_MOVEMENT_PROOFS,project_interceptor_movement
    if type(proof) not in (*INTERCEPTOR_PROOFS,*INTERCEPTOR_MOVEMENT_PROOFS):return None
    if not _same(proof.source,_canonical(state)) or not _same(proof,replace(proof)):
        raise ValueError('Interceptor changed its actual complete preceding source')
    updates={}
    if type(proof) is PcInterceptorOpenProof:updates.update(pending=(),pending_actor_id=None)
    elif type(proof) is PcInterceptorEndProof:
        opening=interceptor_opening(state)
        updates.update(pending=opening.source.pending,pending_actor_id=opening.source.pending_actor_id)
    elif type(proof) in INTERCEPTOR_MOVEMENT_PROOFS:
        updates.update(project_interceptor_movement(state,proof))
        from towr.domain.pc_tool_models import reconcile_native_tool_losses
        from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment
        from towr.domain._pc_projection_common import _inventory_conditions
        updates=reconcile_native_tool_losses(state,proof,updates)
        updates=weighted_nets_after_equipment(state,proof,updates)
        updates=_inventory_conditions(state,updates)
    updates['interceptions']=_stack_after(state,proof)
    return updates


def validate_interceptor_clock_order(state,proof):
    if not state.interceptions and new_interceptor_trigger(state) is None:return
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
        raise ValueError('the actual Interceptor window must finish before ordinary combat continues')


INTERCEPTOR_PROOFS=(PcInterceptorOpenProof,PcInterceptorDecisionProof,PcInterceptorAdvanceProof,PcInterceptorEndProof)


def project_interceptor_strike(state,proof):
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    if type(proof) is not PcImmediateStrikeProof or type(proof.request.decision) is not PcInterceptorDecisionProof:return None
    selected=build_pc_interceptor_strike(state)
    if selected is None:raise ValueError('there is no actual unconsumed ready Interceptor strike')
    request=selected[0]
    pc_actor=(request.actor_id if request.actor_id in state.source.pc_activation_order else
        request.target_id if request.target_id in state.source.pc_activation_order else None)
    member=None if pc_actor is None else state.participant(pc_actor)
    from towr.domain._pc_attack_projection import project_pc_attack_step
    def finish(**updates):
        from towr.domain.pc_tool_models import reconcile_native_tool_losses
        from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment
        from towr.domain._pc_projection_common import _inventory_conditions
        from towr.domain.pc_magic_models import consume_magic_modifiers
        updates=reconcile_native_tool_losses(state,proof,updates)
        updates=weighted_nets_after_equipment(state,proof,updates)
        updates=_inventory_conditions(state,updates)
        updates.setdefault('magic_modifiers',consume_magic_modifiers(state.magic_modifiers,proof))
        updates['interceptions']=_stack_after(state,proof)
        if not updates.get('pending',state.pending) and updates.get('pending_wound',state.pending_wound) is None:
            updates['pending_actor_id']=None
        return updates
    return project_pc_attack_step(state,proof,finish,pc_actor=pc_actor,member=member,
        selected_attack_intent=None,immediate_strike=selected,demigryph_strike=None)

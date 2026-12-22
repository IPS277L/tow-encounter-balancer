"""Supporting Action and Detachment, GM1.1 VII100/113."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.npc_support_models import npc_support_source
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.turn_models import CombatRoundState
    from towr.domain.aim_models import AimActionExecutionResult

SUPPORTING_ACTION_RULE_ID = 'BOOK-GM-GUIDE:1.1:p100:state-trooper:supporting-action'
DETACHMENT_RULE_ID = 'BOOK-GM-GUIDE:1.1:p113:free-company-militia:detachment'


@dataclass(frozen=True, slots=True)
class DetachmentTrigger:
    history_index: int
    trooper_id: str
    target_id: str
    previous: PcBattlefieldState
    state: PcBattlefieldState

    def __post_init__(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldState,battlefield_range
        if type(self.history_index) is not int or self.history_index<0:
            raise TypeError('Supporting Action requires an actual movement receipt index')
        if any(type(value) is not str or not value.strip() for value in (self.trooper_id,self.target_id)):
            raise TypeError('Supporting Action requires actual participant IDs')
        if type(self.previous) is not PcBattlefieldState or type(self.state) is not PcBattlefieldState:
            raise TypeError('Supporting Action retains the actual movement field')
        if (self.previous.spatial.placement_for(self.trooper_id).side_id ==
                self.previous.spatial.placement_for(self.target_id).side_id
                or battlefield_range(self.previous,self.trooper_id,self.target_id) is RangedWeaponRange.CLOSE
                or battlefield_range(self.state,self.trooper_id,self.target_id) is not RangedWeaponRange.CLOSE):
            raise ValueError('Supporting Action needs an enemy entering Close')


@dataclass(frozen=True, slots=True)
class DetachmentPermission:
    id: str
    trigger: DetachmentTrigger
    actor_id: str
    source_round: CombatRoundState
    skill: Skill
    charge: bool
    aim: AimActionExecutionResult | None = None

    def __post_init__(self):
        from towr.domain.turn_models import CombatRoundState
        if (type(self.id) is not str or not self.id.strip() or type(self.actor_id) is not str
                or not self.actor_id.strip() or type(self.trigger) is not DetachmentTrigger
                or type(self.source_round) is not CombatRoundState or type(self.charge) is not bool
                or type(self.skill) is not Skill):
            raise TypeError('Detachment retains its actual permission, trigger, actor and clock')
        replace(self.trigger)
        replace(self.source_round)
        if self.trigger.state.spatial.round_number != self.source_round.round_number:
            raise ValueError('Detachment retains its actual movement round')
        if (self.actor_id in (self.trigger.trooper_id,self.trigger.target_id)
                or self.skill not in (Skill.MELEE,Skill.SHOOTING,Skill.THROWING)
                or self.charge != (self.skill is Skill.MELEE)):
            raise ValueError('Detachment grants a distinct allied Charge or ranged attack')
        if self.aim is not None:
            from towr.domain.aim_models import AimActionExecutionResult
            if (self.charge or type(self.aim) is not AimActionExecutionResult
                    or self.aim.bonus.actor_id != self.actor_id or self.aim.bonus.target_id != self.target_id):
                raise ValueError('Detachment aim belongs to its actual aimed enemy and ranged attack')
            replace(self.aim)

    @property
    def target_id(self):return self.trigger.target_id

    @property
    def round_number(self):return self.source_round.round_number


def _support_actors(state, *, entry_index=None):
    """Keep roster order. Returning to a disguise cannot revive an earlier entry."""
    from towr.domain.pc_changeling_models import latest_changeling_transformation
    originals=state.source.npc_sources
    arrivals=tuple(row.source.initial_snapshot for row in state.reinforcements)
    sources = {}
    for row in (*originals,*arrivals):
        actor = row.state.actor_id
        change = latest_changeling_transformation(state, actor)
        support = npc_support_source((row if change is None else change.after).definition)
        if support is None or not (support.supporting_action or support.detachment):
            continue
        if change is not None and entry_index is not None and latest_changeling_transformation(
                state, actor, history=state.history[entry_index + 1:]) is not None:
            continue
        sources[actor] = support
    return sources


def _moving_actor(proof):
    """Only a concrete movement receipt may supply an entry, never a roster change."""
    from towr.domain.pc_gauntlet_models import _movement_before_after
    from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof
    from towr.domain.pc_silver_horn_models import PcSilverHornEffectProof
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
    from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    from towr.domain.pc_carpet_models import PcCarpetMoveProof
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof,field_after_quiet_hiding
    if type(proof) is PcCarpetMoveProof:
        return proof.actor_id,proof.previous_battlefield,proof.battlefield
    if type(proof) is PcShortSizeHidingProof and proof.result.free_movement_result is not None:
        return proof.actor_id,proof.battlefield,field_after_quiet_hiding(proof)
    if type(proof) is PcInterceptorMovementProof:
        return proof.actor_id,proof.source.battlefield,proof.battlefield
    if type(proof) is PcSilverHornEffectProof and proof.segment is not None:
        return proof.actor_id,proof.source.battlefield,proof.battlefield
    if type(proof) is PcFeignedFlightProof and proof.ground is not None:
        return proof.ground.mover_id,proof.source.battlefield,proof.battlefield
    if type(proof) is PcCunningPlanRetreatProof and proof.segment is not None:
        return proof.actor_id,proof.source.battlefield,proof.battlefield
    fields=_movement_before_after(proof)
    if fields is None:return None
    if type(proof) is PcFaithFreeMoveResult:
        actor=proof.request.actor_id
    elif type(proof) is PcPortalMovementProof:
        actor=proof.request.plan.actor_id
    else:
        actor=getattr(proof,'actor_id',None)
    return None if actor is None else (actor,*fields)


def detachment_is_charge_reaction(reaction, charge):
    """Authenticate an immediate strike triggered by this charger's movement."""
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeExecutionResult
    from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof,water_route_original_producer
    from towr.domain.charge_models import ChargeMovementRequest,charge_movement_clock_matches
    if type(reaction) is not PcImmediateStrikeExecutionResult:return False
    decision=reaction.source_request.decision
    if type(decision) is not PcInterceptorDecisionProof or type(decision.grant) is not DetachmentPermission:return False
    grant=decision.grant
    if (grant.target_id!=charge.actor_id or not charge_movement_clock_matches(charge,grant.source_round)
            or grant.trigger.history_index>=len(decision.source.history)):return False
    producer=pc_melee_proof_event(decision.source.history[grant.trigger.history_index])
    if type(producer) is PcWaterRouteContinuationProof:
        producer=water_route_original_producer(decision.source,producer.producer_index)
    if type(producer) is PcBattlefieldChargeProof:
        intent=producer.request
    elif type(producer) is PcPortalManoeuvreProof:
        intent=producer.request.intent
    else:return False
    return (type(intent) is ChargeMovementRequest and intent.id==charge.source_request.id
        and (intent.actor_id,intent.target_id,intent.slot_index)==(charge.actor_id,charge.target_id,charge.slot_index))


def detachment_charge_reaction(state, charge):
    """Most recent direct Detachment result on the actual paid Charge."""
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    for row in reversed(state.history):
        proof=pc_melee_proof_event(row)
        if pc_turn_start_evidence(proof) is not None:break
        if type(proof) is PcImmediateStrikeProof and detachment_is_charge_reaction(proof.execution,charge):
            return proof.execution
    return None


def new_detachment_trigger(state):
    if state.battlefield is None or state.pending_wound is not None or state.magic_pending is not None:
        return None
    sources=_support_actors(state)
    troopers=tuple(actor for actor,support in sources.items() if support.supporting_action)
    if not troopers:return None
    from towr.domain.pc_interceptor_models import PcInterceptorOpenProof,_event
    from towr.domain.pc_changeling_models import ChangelingTransformationProof
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    used={(row.trigger.history_index,row.trigger.trooper_id) for entry in state.history
        if type(row:=_event(entry)) is PcInterceptorOpenProof and type(row.trigger) is DetachmentTrigger}
    active=set(pc_combatant_actor_ids(state))
    for index in range(len(state.history)-1,-1,-1):
        proof=_event(state.history[index])
        if pc_turn_start_evidence(proof) is not None:break
        if type(proof) is ChangelingTransformationProof:
            troopers=tuple(actor for actor in troopers if actor!=proof.actor_id)
            if not troopers:break
            continue
        movement=_moving_actor(proof)
        if movement is None:continue
        mover,before,after=movement
        if mover not in active or before is None or after is None or before.close_pairs==after.close_pairs:continue
        if before.spatial.round_number!=state.round_state.round_number:break
        shared={row.entity_id for row in before.spatial.placements} & {row.entity_id for row in after.spatial.placements}
        if mover not in shared:continue
        for trooper in troopers:
            if ((index,trooper) in used or trooper not in active or trooper not in shared
                    or pc_actor_side(state,trooper) is pc_actor_side(state,mover)
                    or battlefield_range(before,trooper,mover) is RangedWeaponRange.CLOSE
                    or battlefield_range(after,trooper,mover) is not RangedWeaponRange.CLOSE):continue
            # Complete actual terrain/crossing consequences before freezing this reaction.
            from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
            from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
            from towr.domain.pc_water_route_models import pending_pc_water_route
            from towr.domain.water_scene_models import WaterHazardFrequency
            exposure=expected_pc_water_hazard(state)
            if (expected_pc_terrain_traversal(state) is not None or water_hazard_completion(state) is not None
                    or pending_pc_water_route(state) is not None or exposure is not None
                    and exposure.fact.frequency is WaterHazardFrequency.CROSSING):return None
            return DetachmentTrigger(index,trooper,mover,before,after)
    return None


def detachment_plan(state,trigger,actor):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_side,pc_opponent_ids,pc_combatant_actor_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available,battlefield_path_available
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_portal_prayer_models import (PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,
        pc_portal_segment_view,_segment_paths)
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.movement_models import MovementSpeed
    active=set(pc_combatant_actor_ids(state))
    sources=_support_actors(state,entry_index=trigger.history_index)
    if (trigger.trooper_id not in sources or not sources[trigger.trooper_id].supporting_action
            or actor in (trigger.target_id,trigger.trooper_id) or actor not in sources or actor not in active
            or trigger.target_id not in active or trigger.trooper_id not in active
            or pc_actor_side(state,actor) is not pc_actor_side(state,trigger.trooper_id)
            or not _available_body(state,actor)):return None
    field=state.battlefield
    if battlefield_range(field,trigger.trooper_id,trigger.target_id) is not RangedWeaponRange.CLOSE:return None
    origin=field.spatial.placement_for(actor).zone_id
    destination=field.spatial.placement_for(trigger.trooper_id).zone_id
    if not field.spatial.graph.are_adjacent(origin,destination):return None
    if any(battlefield_range(field,actor,enemy) is RangedWeaponRange.CLOSE for enemy in pc_opponent_ids(state,actor)):
        return None
    injury=pc_actor_injury(state,actor)
    burial=pit_burial(state,actor)
    if injury.conditions.has(Condition.BROKEN) or burial is not None and not burial.monstrosity:return None
    use=npc_attack_weapon_use(state,actor,trigger.target_id)
    if use is None or use.primary is None or not oath_allows_attack(state,actor,use.skill,weapon_use=use):return None
    if use.skill in (Skill.SHOOTING,Skill.THROWING):
        if not pc_battlefield_attack_available(state,actor,trigger.target_id):return None
        from towr.domain.weapon_catalog import WeaponKind
        if use.kind is WeaponKind.WEIGHTED_NET:
            from towr.domain.pc_weighted_net_models import weighted_net_for_actor,PcNetLocation
            item=weighted_net_for_actor(state,actor)
            if item is None or item.location is not PcNetLocation.HELD:return None
        if use.skill is Skill.SHOOTING:
            from towr.domain.pc_npc_ranged_models import _held_npc_ranged
            try:_held_npc_ranged(state,actor,loaded=True)
            except ValueError:return None
        return (),use,False
    if use.skill is not Skill.MELEE:return None
    speed=pc_battlefield_actor_speed(state,actor)
    if speed is MovementSpeed.SLOW or any(injury.conditions.has(c) for c in (Condition.BURDENED,Condition.PRONE)):
        return None
    if battlefield_range(field,actor,trigger.target_id) is not RangedWeaponRange.MEDIUM:return None
    path=(destination,)
    if not battlefield_path_available(state,actor,path,close_to_ids=(trigger.target_id,)):return None
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_battlefield_models import with_actor_placement
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    field_after=with_actor_placement(field,actor,destination,close_to_ids=(trigger.target_id,))
    view=MorrPhysicalView(state,{'battlefield':field_after})
    if scene_attack_visibility(view,actor,trigger.target_id,Skill.MELEE).column_blocks_attack:
        return None
    route=PortalMovementPlan(actor,state.round_state,field,injury.conditions,speed,path,(trigger.target_id,),
        PortalMovementBudget.INTERCEPTOR)
    try:_segment_paths(PortalRouteSegmentRequest(state.source.id+':detachment-preview:'+actor,
        pc_portal_segment_view(state),route))
    except ValueError:return None
    return path,use,True


def detachment_candidate(state,trigger,actors):
    plans=tuple((actor,plan) for actor in actors if (plan:=detachment_plan(state,trigger,actor)) is not None)
    ready=next((actor for actor,plan in plans if not plan[2]),None)
    return () if not plans else (ready if ready is not None else plans[0][0],)

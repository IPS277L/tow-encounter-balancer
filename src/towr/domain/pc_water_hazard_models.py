"""Concrete water exposure, actual body Tests and Wound ACKs (C60)."""
from __future__ import annotations
from towr.domain.bilocation_impact_models import BilocationImpactTarget

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import PrayerTestRequest,_same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,WoundDiceModifier,WoundNegationOption
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.resolution_models import HazardExposureRequest,HazardResolutionResult,TargetInjuryPolicy
from towr.domain.test_models import TestRequest,TestResult
from towr.domain.water_scene_models import WaterHazardFact,WaterHazardFrequency,WaterHazardKind,WaterHazardScope
from towr.domain.pc_water_movement_models import water_scene,waterwalk_active,water_physical_subjects,dry_water_edge,dry_water_position

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
    from towr.domain.turn_models import CombatRoundState
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleCompletionResult


def water_manann_protection(state,actor,zone_id,*,context_id=None):
    scene=water_scene(state)
    if scene is None or not any(row.zone_id==zone_id and row.open_water for row in scene.zones):return ()
    from towr.domain.pc_water_rescue_models import bound_manann_water_facts
    return tuple(row.protection for row in bound_manann_water_facts(state,actor,context_id=context_id))


def _end_phase_ready(state):
    if getattr(state,'interceptions',()):return False
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:return False
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return False
    turn=state.round_state.active_turn
    if turn is None or any(not slot.closed for slot in turn.action_slots):return False
    if not turn.action_slots:
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_justice_models import pc_justice_empty_turn
        from towr.domain.pc_bray_magic_models import devolved
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
        from towr.domain.pc_companion_turn_models import expected_companion_wait
        from towr.domain.pc_beast_command_models import pending_beast_departure
        if (not pc_actor_injury(state,turn.actor_id).conditions.has(Condition.DEFENCELESS)
                and not pc_justice_empty_turn(state) and not pc_broken_turn_blocked(state)
                and not devolved(state,turn.actor_id)
                and expected_companion_wait(state) is None
                and pending_beast_departure(state,turn.actor_id) is None):return False
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,turn.actor_id) is None:
        from towr.domain.pc_demigryph_models import build_pc_demigryph_strike
        from towr.domain.pc_aim_models import build_pc_aim_second_action
        from towr.domain.pc_npc_extra_attack_models import build_pc_npc_extra_attack_slot
        from towr.domain.pc_duellist_models import build_pc_duellist_second_action
        from towr.domain.pc_rapid_reload_models import build_pc_rapid_reload_second_action
        from towr.domain.pc_fight_as_one_models import build_pc_fight_as_one_slot
        from towr.domain.pc_quick_throw_models import build_pc_quick_throw_slot
        from towr.domain.pc_monstrosity_attack_models import build_pc_monstrosity_strike
        if any(value is not None for value in (build_pc_monstrosity_strike(state),build_pc_demigryph_strike(state),build_pc_aim_second_action(state),
                build_pc_npc_extra_attack_slot(state),build_pc_duellist_second_action(state),
                build_pc_rapid_reload_second_action(state),build_pc_fight_as_one_slot(state),
                build_pc_quick_throw_slot(state))):return False
    return True


def _movement_segments(proof):
    from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
    if type(proof) is PcVehicleDriveProof:return () if proof.portal is None else (proof.portal,)
    from towr.domain.pc_silver_horn_models import PcSilverHornEffectProof
    if type(proof) is PcSilverHornEffectProof:return () if proof.segment is None else (proof.segment,)
    from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof
    if type(proof) is PcInterceptorMovementProof:return (proof.result,)
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    if type(proof) is PcFeignedFlightProof:return () if proof.segment is None else (proof.segment,)
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
    if type(proof) is PcCunningPlanRetreatProof:return proof.segments
    from towr.domain.pc_giant_models import PcGiantThrowProof
    if type(proof) is PcGiantThrowProof:return proof.segments
    from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof
    if type(proof) is PcWhirlpoolDragProof:return proof.segments
    from towr.domain.pc_water_rescue_models import PcWaterRescueProof
    if type(proof) is PcWaterRescueProof:return (proof.result,)
    from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
    if type(proof) is PcWaterRouteContinuationProof:return () if proof.result is None else (proof.result,)
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    if type(proof) is PcWaterManoeuvreCompletionProof:return () if proof.segment is None else (proof.segment,)
    if type(proof) in (PcPortalMovementProof,PcPortalDismountMovementProof):return (proof.result,)
    if type(proof) in (PcPortalManoeuvreProof,PcPortalForcedMovementProof):return proof.segments
    if type(proof) is PcPortalGiveGroundProof:
        result=getattr(proof,'segment',None)
        return () if result is None else (result,)
    return ()


def _crossings(state):
    """Finite actual crossed prefixes; an attempted/blocked edge is not exposure."""
    scene=water_scene(state)
    if scene is None:return
    water={row.zone_id for row in scene.zones}
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    for index,proof in enumerate(state.history):
        for ordinal,segment in enumerate(_movement_segments(proof)):
            plan=segment.request.plan;first=plan.previous.spatial.placement_for(plan.actor_id).zone_id
            edges=list(zip((first,*segment.completed_zone_ids[:-1]),segment.completed_zone_ids))
            for edge_index,(origin,destination) in enumerate(edges):
                from towr.domain.pc_portal_prayer_models import PortalMovementBudget
                if plan.budget is not PortalMovementBudget.FORCED and dry_water_edge(segment.request.view,origin,destination):continue
                zones=tuple(dict.fromkeys(zone for zone in (origin,destination) if zone in water))
                for subject in water_physical_subjects(segment.request.view,plan.actor_id):
                    from towr.domain.pc_portal_prayer_models import PortalMovementBudget
                    surface=(plan.budget is not PortalMovementBudget.FORCED
                        and waterwalk_active(segment.request.view,subject))
                    body=current_bilocation_target(segment.request.view,subject)
                    for zone in zones:
                        yield index,ordinal,edge_index,subject,zone,surface,body
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    for pet in state.pets:
        for leg,(index,origin,destination) in enumerate(pet.entries):
            if battlefield_is_midair(state.battlefield,origin,zone=True):continue
            if (index,origin,destination) in pet.dry_entries:continue
            for zone in tuple(dict.fromkeys(zone for zone in (origin,destination) if zone in water)):
                yield index,'pet',leg,pet.actor_id,zone,False,None


def _candidates(state):
    scene=water_scene(state)
    if scene is None or state.battlefield is None:return
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_gullet_models import gullet_external_target
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_bilocation_combat import (
        bilocation_body_targets, bilocation_body_view, frozen_bilocation_body_present, surviving_bilocation_target,
    )
    done={row.request.event_id for row in state.history if type(row) is PcWaterHazardProof}
    for index,ordinal,edge,actor,zone,surface,body in _crossings(state):
        if body is not None and not frozen_bilocation_body_present(state,body):continue
        if not gullet_external_target(state,actor,body=body):continue
        view=bilocation_body_view(state,body)
        from towr.domain.pc_trained_pet_models import pc_pet
        from towr.domain.injury_models import injury_is_defeated
        if pc_pet(view,actor) is not None and injury_is_defeated(pc_actor_injury(view,actor)):continue
        if _confirmed_dead(view,actor,pc_actor_injury(view,actor)):continue
        for fact in scene.hazards:
            if fact.frequency is not WaterHazardFrequency.CROSSING or fact.water_zone_id!=zone:continue
            event=f'{state.source.id}:water-cross:{index}:{ordinal}:{edge}:{fact.id}:{actor}'
            if event not in done:yield fact,actor,event,surface,None,body
    if not _end_phase_ready(state):return
    turn=state.round_state.active_turn
    field=state.battlefield
    position={row.entity_id:row.zone_id for row in field.spatial.placements}
    owner=turn.actor_id
    bodies=bilocation_body_targets(state,owner) or {owner:surviving_bilocation_target(state,owner)}
    for placement,body in sorted(bodies.items(),key=lambda row: row[1] is not None and row[1].body_id != owner):
        if not gullet_external_target(state,placement,body=body):continue
        if placement not in position or dry_water_position(state,placement,position[placement]):continue
        body_view=bilocation_body_view(state,body)
        from towr.domain.pc_battlefield_models import battlefield_is_midair
        if battlefield_is_midair(field,placement):continue
        subjects=water_physical_subjects(state,owner) if placement == owner else (owner,)
        for actor in subjects:
            if _confirmed_dead(body_view,actor,pc_actor_injury(body_view,actor)):continue
            zone=position.get(actor,position[placement]) if actor != owner else position[placement]
            body_id=body.body_id if body is not None and actor == owner else actor
            target=body if actor == owner else None
            for fact in scene.hazards:
                if fact.frequency is not WaterHazardFrequency.END_OWN_TURN or fact.water_zone_id!=zone:continue
                event=f'{state.source.id}:r{state.round_state.round_number}:{owner}:water-end:{fact.id}:{body_id}'
                if event not in done:yield fact,actor,event,waterwalk_active(body_view,actor),state.round_state,target
    from towr.domain.pc_trained_pet_models import physically_present_pets,pet_zone
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    for pet in physically_present_pets(state):
        if pet.source.owner_id!=owner:continue
        zone=pet_zone(state,pet)
        if pet.dry_position:continue
        if battlefield_is_midair(field,zone,zone=True):continue
        for fact in scene.hazards:
            if fact.frequency is not WaterHazardFrequency.END_OWN_TURN or fact.water_zone_id!=zone:continue
            event=f'{state.source.id}:r{state.round_state.round_number}:{owner}:water-end:{fact.id}:{pet.actor_id}'
            if event not in done:yield fact,pet.actor_id,event,False,state.round_state,None


@dataclass(frozen=True,slots=True)
class PcWaterHazardRequest:
    source:PcMeleeState
    fact:WaterHazardFact
    actor_id:str
    event_id:str
    surface:bool
    periodic_clock:CombatRoundState|None=None
    id:str=field(init=False)
    exposure:HazardExposureRequest=field(init=False)
    avoidance_test:TestRequest|None=field(init=False)
    previous_injury:CharacterInjuryState|ProfileInjuryState=field(init=False)
    target_injury:CharacterInjuryState|ProfileInjuryState=field(init=False)
    target_policy:TargetInjuryPolicy=field(init=False)
    wound_dice_modifiers:tuple[WoundDiceModifier,...]=field(init=False)
    wound_negation_options:tuple[WoundNegationOption,...]=field(init=False)
    living_profile_harm:MorrProfileHarmPermission|None=field(init=False)
    suppressed:bool=field(init=False)
    bilocation_target:BilocationImpactTarget|None=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,pc_after_test
        from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_after_test
        from towr.domain.pc_falling_models import prepare_hazard_avoidance,validate_concrete_hazard_mortality
        from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
        from towr.domain.pc_oath_models import pc_oath_wound_options,filter_honour_test
        if type(self.source) is not PcMeleeState or type(self.fact) is not WaterHazardFact:
            raise TypeError('water Hazard retains its complete genuine native source and concrete GM fact')
        scene=water_scene(self.source)
        if scene is None or not any(_same(self.fact,row) for row in scene.hazards):
            raise ValueError('water Hazard cannot replace its actual scene source')
        if type(self.surface) is not bool or type(self.event_id) is not str or not self.event_id.strip():
            raise TypeError('water Hazard retains its actual phase exposure identity')
        injury=pc_actor_injury(self.source,self.actor_id)
        from towr.domain.pc_raise_dead_models import raised_skeleton
        from towr.domain.pc_enchanted_drinks_models import whisper_holds_breath
        from towr.domain.pc_undead_minion_models import undead_physiological_immunity
        suppressed=(self.surface and self.fact.scope is WaterHazardScope.IMMERSION or
            self.fact.kind is WaterHazardKind.PURE_DROWNING and (
                raised_skeleton(self.source,self.actor_id) is not None or undead_physiological_immunity(self.source,self.actor_id) or whisper_holds_breath(self.source,self.actor_id) or any(row.prevents_open_water_drowning
                    for row in water_manann_protection(self.source,self.actor_id,self.fact.water_zone_id))))
        identifier=self.event_id+':exposure'
        exposure=HazardExposureRequest(identifier,identifier+':'+self.fact.avoidance_skill.value,
            self.fact.rating,self.fact.avoidance_skill,self.fact.id,self.fact.failure_causes_wound,self.fact.failure_conditions)
        pc=self.actor_id in self.source.source.pc_activation_order
        champion=False if pc else is_npc_champion(self.source,self.actor_id)
        target=(pc_after_test(self.source,self.actor_id) if pc else
            npc_champion_after_test(self.source,self.actor_id) if champion else injury)
        talents=(self.source.source.participant(self.actor_id).talents if pc else
            pc_actor_npc_snapshot(self.source,self.actor_id).definition.talents if champion else ())
        policy=TargetInjuryPolicy.PLAYER if pc else pc_actor_npc_snapshot(self.source,self.actor_id).definition.injury_policy
        permission=None
        if type(injury) is ProfileInjuryState and injury.defeated and not suppressed:
            from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
            ward=next((row for row in self.source.morr_protections if row.target_id==self.actor_id and not row.dead),None)
            if ward is None:raise ValueError('water harm to a living defeated Profile requires its actual mortality permission')
            permission=MorrProfileHarmPermission(ward,identifier+':wound')
        if not suppressed:validate_concrete_hazard_mortality(self.source,self.actor_id,self.fact,self.fact.rating)
        from towr.domain.pc_bilocation_combat import current_bilocation_target
        values=dict(id=identifier,exposure=exposure,
            avoidance_test=None if suppressed else filter_honour_test(prepare_hazard_avoidance(
                self.source,self.actor_id,exposure,environmental=True)),previous_injury=injury,
            target_injury=injury if suppressed else target,target_policy=policy,
            wound_dice_modifiers=actor_wound_dice_modifiers(self.source,self.actor_id,talents),
            wound_negation_options=pc_oath_wound_options(self.source,self.actor_id),living_profile_harm=permission,
            suppressed=bool(suppressed),bilocation_target=current_bilocation_target(self.source,self.actor_id))
        for name,value in values.items():object.__setattr__(self,name,value)


@dataclass(frozen=True,slots=True)
class PcWaterHazardProof:
    request:PcWaterHazardRequest
    test:TestResult|None
    result:HazardResolutionResult|None
    fate_decline:PcFateDecline|None=None
    glorious:FateGloriousSpendResult|None=None
    npc_disposition:NpcDefeatDisposition|None=None

    @property
    def actor_id(self):return self.request.actor_id
    @property
    def id(self):return self.request.id


@dataclass(frozen=True,slots=True)
class PcWaterHazardCompletionProof:
    source:PcMeleeState
    source_id:str
    completion:CharacterWoundLifecycleCompletionResult
    result:HazardResolutionResult

    @property
    def id(self):return self.source_id+':water-ack'


def expected_pc_water_hazard(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    candidate=next(_candidates(state),None)
    if candidate is None:return None
    *source,body=candidate
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    if focus_for_bilocation_target(state,body) is not None:return None
    return PcWaterHazardRequest(state,*source)


def expected_water_bilocation_focus(state):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    candidate=next(_candidates(state),None)
    if candidate is None:return None
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    return focus_for_bilocation_target(state,candidate[-1])


def water_hazard_resolution_request(request,test):
    from towr.domain.resolution_models import HazardResolutionRequest
    return HazardResolutionRequest(request.id,request.actor_id,request.exposure,test,request.target_policy,
        request.target_injury,wound_dice_modifiers=request.wound_dice_modifiers,
        wound_negation_options=request.wound_negation_options,living_profile_harm=request.living_profile_harm,
        bilocation_target=request.bilocation_target)


def water_hazard_disposition(request,result):
    if result is None or result.profile_wound is None:return None
    wound=result.profile_wound
    if not wound.wounds_inflicted or not wound.state.defeated:return None
    if request.fact.profile_defeat_disposition is None:
        raise ValueError('actual water Hazard defeat requires its concrete C50 GM outcome')
    return request.fact.profile_defeat_disposition


def water_hazard_completion(state):
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.rules.hazard_resolution import apply_hazard_character_wound_completion
    done={row.source_id for row in state.history if type(row) is PcWaterHazardCompletionProof}
    for row in state.history:
        if type(row) is not PcWaterHazardProof or row.result is None or row.request.id in done:continue
        if row.result.deferred_character_wound is not None:
            from towr.domain.pc_martyr_hazard_models import pc_martyr_hazard_return
            pc_martyr_hazard_return(state,row)
            continue
        if row.result.pending_character_wound is None:continue
        completion=next((proof.completion for proof in state.history if type(proof) is PcWoundCompletionProof
            and _same(proof.completion.source_request.roll,row.result.pending_character_wound)),None)
        if completion is not None:return PcWaterHazardCompletionProof(state,row.request.id,completion,
            apply_hazard_character_wound_completion(row.result,completion))
    return None


def _put(state,actor,injury):
    from towr.domain.pc_drowned_prayer_models import _put_injury
    updates={};_put_injury(state,updates,actor,injury);return updates


def project_pc_water_hazard(state,proof):
    from towr.domain.pc_falling_models import _canonical_hazard,falling_condition_state
    if type(proof) is PcWaterHazardCompletionProof:
        if proof.source is not state:raise ValueError('water Wound ACK changed its complete preceding source')
        expected=water_hazard_completion(state)
        if not _same(proof,expected):raise ValueError('water Wound ACK is detached, changed or repeated')
        original=next(row for row in state.history if type(row) is PcWaterHazardProof and row.request.id==proof.source_id)
        return _put(state,original.actor_id,falling_condition_state(state,original.actor_id,proof.result))
    if type(proof) is not PcWaterHazardProof:raise TypeError('water Hazard requires its exact concrete phase proof')
    expected=expected_pc_water_hazard(state)
    if expected is None or not _same(proof.request,expected):
        raise ValueError('water Hazard changed its actual exposure order/body/clock/source')
    request=expected
    if request.suppressed:
        if any(value is not None for value in (proof.test,proof.result,proof.fate_decline,proof.glorious,proof.npc_disposition)):
            raise ValueError('protected water exposure cannot invent a Test, Wound or resource spend')
        return {}
    from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate,pc_prayer_test_resource_updates
    from towr.domain.faith_prayer_test_models import PrayerTestResult
    base=PrayerTestRequest(request.actor_id,request.fact.avoidance_skill,request.avoidance_test)
    effective=request.avoidance_test if proof.glorious is None else proof.glorious.test
    receipt=PcPrayerTestFate(base,PrayerTestResult(replace(base,test=effective),proof.test),proof.fate_decline,proof.glorious)
    updates=pc_prayer_test_resource_updates(state,receipt)
    _canonical_hazard(request,proof.test,proof.result)
    from towr.domain.pc_martyr_hazard_models import validate_pc_martyr_hazard_interception
    validate_pc_martyr_hazard_interception(state,proof.result,request.actor_id)
    if proof.npc_disposition is not water_hazard_disposition(request,proof.result):
        raise ValueError('water Hazard cannot invent a different NPC death/knockout or grant NPC Fate')
    injury=falling_condition_state(state,request.actor_id,proof.result)
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    updates.update(_put(MorrPhysicalView(state,updates),request.actor_id,injury))
    updates['pending_wound']=proof.result.pending_character_wound
    if proof.result.pending_character_wound is not None:updates['pending_actor_id']=request.actor_id
    if proof.result.deferred_character_wound is not None:
        updates['pending']=proof.result.follow_ups;updates['pending_actor_id']=request.actor_id
    if type(injury) is ProfileInjuryState and injury.defeated:
        clock=state.round_state;actor=request.actor_id
        if actor in tuple(row.entity_id for row in clock.participants) and actor not in (
                *clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids):
            updates['round_state']=replace(clock,
                active_turn=None if clock.active_turn is not None and clock.active_turn.actor_id==actor else clock.active_turn,
                excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,actor))
    return updates


WATER_HAZARD_PROOFS=(PcWaterHazardProof,PcWaterHazardCompletionProof)

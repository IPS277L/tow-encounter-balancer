"""Actual scheduled toxin exposure and new symptoms, accepted C66.

Tests, Wounds and deferred Stagger prices remain owned by the shared concrete
Hazard machinery. This owner supplies only the real exposure and its timing.
"""
from __future__ import annotations
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import PrayerTestRequest, PrayerTestResult, _same
from towr.domain.ingestion_models import ToxinExposure, ToxinExposurePhase, AilmentExposureResult, IngestionResistanceResult
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.iron_gut_models import iron_gut_prevents_illness, iron_gut_resistance_modifiers
from towr.domain.resolution_models import HazardExposureRequest, HazardResolutionRequest, HazardResolutionResult, TargetInjuryPolicy


def _canonical_frame(state):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    return canonical_pc_bound_frame(state)


def _proofs(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return tuple(pc_melee_proof_event(row) for row in state.history)


def _events(state):
    spec=state.source.battlefield
    return () if spec is None else getattr(spec,'toxin_exposures',())


def _phase_ready(state,fact):
    if state.round_state.round_number!=fact.round_number:return False
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return False
    turn=state.round_state.active_turn
    if fact.phase is ToxinExposurePhase.BEFORE_TURN:
        return (turn is not None and turn.actor_id==fact.anchor_actor_id and not turn.action_slots
            and (state.battlefield is None or fact.anchor_actor_id not in state.battlefield.spatial.free_move_used_entity_ids))
    if turn is not None:return False
    from towr.domain.pc_melee_result_models import PcTurnEndProof
    previous=next((row for row in reversed(_proofs(state)) if type(row) is PcTurnEndProof),None)
    return (previous is not None and previous.result.completed_turn.actor_id==fact.anchor_actor_id
        and previous.result.state.round_number==fact.round_number)


def _candidates(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_miracle_patient_models import miracle_patient_ids, miracle_patient_present
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if getattr(state,'interceptions',()):return
    done={row.request.fact.id for row in _proofs(state) if type(row) is PcIngestionProof}
    for fact in _events(state):
        if fact.id in done or not _phase_ready(state,fact):continue
        from towr.domain.pc_enchanted_drinks_models import tankard_exposure_allowed
        if not tankard_exposure_allowed(state,fact):continue
        for actor in miracle_patient_ids(state,fact.anchor_actor_id,fact):
            try:injury=pc_actor_injury(state,actor)
            except ValueError:continue # An explicitly possible composition slot is absent.
            if _confirmed_dead(state,actor,injury):continue
            if state.battlefield is not None and not miracle_patient_present(state,actor):continue
            yield fact,actor
            break


@dataclass(frozen=True,slots=True)
class PcIngestionRequest:
    source:object
    fact:ToxinExposure
    actor_id:str
    id:str=field(init=False)
    event_id:str=field(init=False)
    exposure:HazardExposureRequest|None=field(init=False)
    avoidance_test:object=field(init=False)
    previous_injury:object=field(init=False)
    target_injury:object=field(init=False)
    target_policy:TargetInjuryPolicy=field(init=False)
    wound_dice_modifiers:tuple=field(init=False)
    wound_negation_options:tuple=field(init=False)
    living_profile_harm:object=field(init=False)
    suppressed:bool=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,pc_after_test
        from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
        from towr.domain.talent_actor_models import actor_acquired_talents
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_after_test
        from towr.domain.pc_falling_models import prepare_hazard_avoidance,prepare_physical_test,validate_concrete_hazard_mortality
        from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
        from towr.domain.pc_oath_models import pc_oath_wound_options,filter_honour_test
        if type(self.source) is not PcMeleeState or type(self.fact) is not ToxinExposure:
            raise TypeError('ingestion retains its actual complete before frame and GM exposure')
        replace(self.fact)
        if not any(_same(self.fact,row) for row in _events(self.source)):
            raise ValueError('ingestion cannot borrow another scene exposure')
        if not any(_same(self.fact,fact) and actor==self.actor_id for fact,actor in _candidates(self.source)):
            raise ValueError('ingestion lost its actual clock, selected body, presence or once use')
        injury=pc_actor_injury(self.source,self.actor_id)
        talents=actor_acquired_talents(self.source,self.actor_id)
        from towr.domain.pc_undead_minion_models import undead_physiological_immunity
        from towr.domain.iron_gut_models import IngestionKind
        suppressed=(iron_gut_prevents_illness(talents,self.fact.kind)
            or undead_physiological_immunity(self.source,self.actor_id) and self.fact.kind in (
                IngestionKind.FOOD_WATER_ILLNESS,IngestionKind.INGESTED_POISON,IngestionKind.ALCOHOL))
        identity=self.source.source.id+':toxin:'+self.fact.id+':'+self.actor_id
        exposure=(HazardExposureRequest(identity,identity+':'+self.fact.avoidance_skill.value,
            self.fact.rating,self.fact.avoidance_skill,self.fact.id,self.fact.failure_causes_wound,
            self.fact.all_failure_conditions) if self.fact.has_physical_hazard else None)
        pc=self.actor_id in self.source.source.pc_activation_order
        champion=not pc and is_npc_champion(self.source,self.actor_id)
        target=(injury if suppressed else pc_after_test(self.source,self.actor_id) if pc else
            npc_champion_after_test(self.source,self.actor_id) if champion else injury)
        policy=TargetInjuryPolicy.PLAYER if pc else pc_actor_npc_snapshot(self.source,self.actor_id).definition.injury_policy
        permission=None
        if type(injury) is ProfileInjuryState and injury.defeated and not suppressed and exposure is not None:
            from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
            ward=next((row for row in self.source.morr_protections if row.target_id==self.actor_id and not row.dead),None)
            if ward is None:raise ValueError('toxin harm to a living defeated Profile needs actual mortality permission')
            permission=MorrProfileHarmPermission(ward,identity+':wound')
        test=None
        if not suppressed:
            if exposure is not None:
                validate_concrete_hazard_mortality(self.source,self.actor_id,
                    replace(self.fact,failure_conditions=self.fact.all_failure_conditions),self.fact.rating)
            if set(self.fact.all_failure_conditions).intersection((Condition.ABLAZE,Condition.CRITICALLY_INJURED)):
                from towr.domain.pc_falling_models import prepare_physical_test
                from towr.domain.test_models import Skill
                prepare_physical_test(self.source,self.actor_id,identity+':mandatory-endurance',Skill.ENDURANCE)
            from towr.domain.pc_ailment_prayer_models import pc_ailment_state
            if self.fact.acquired_ailment is not None and any(row.id==self.fact.acquired_ailment.id
                    for row in pc_ailment_state(self.source,self.actor_id).ailments):
                raise ValueError('a new poison/disease dose needs a distinct concrete GM instance')
            test=(prepare_hazard_avoidance(self.source,self.actor_id,exposure,environmental=self.fact.environmental)
                if exposure is not None else prepare_physical_test(self.source,self.actor_id,
                    identity+':'+self.fact.avoidance_skill.value,self.fact.avoidance_skill,environmental=self.fact.environmental))
            test=filter_honour_test(replace(test,quality_modifiers=(*test.quality_modifiers,
                *iron_gut_resistance_modifiers(talents,self.fact.kind,drained=injury.conditions.has(Condition.DRAINED)))))
        for name,value in dict(id=identity,event_id=identity,exposure=exposure,avoidance_test=test,
                previous_injury=injury,target_injury=target,target_policy=policy,
                wound_dice_modifiers=actor_wound_dice_modifiers(self.source,self.actor_id,talents) if exposure is not None and (pc or champion) else (),
                wound_negation_options=() if suppressed or exposure is None else pc_oath_wound_options(self.source,self.actor_id),
                living_profile_harm=permission,suppressed=suppressed).items():object.__setattr__(self,name,value)


@dataclass(frozen=True,slots=True)
class PcIngestionProof:
    request:PcIngestionRequest
    test:object
    result:HazardResolutionResult|None
    fate_decline:object=None
    glorious:object=None
    npc_disposition:object=None
    resistance:IngestionResistanceResult|None=field(default=None,kw_only=True)

    @property
    def actor_id(self):return self.request.actor_id
    @property
    def id(self):return self.request.id


@dataclass(frozen=True,slots=True)
class PcIngestionCompletionProof:
    source:object
    source_id:str
    completion:object
    result:HazardResolutionResult

    @property
    def id(self):return self.source_id+':toxin-ack'


@dataclass(frozen=True,slots=True)
class PcIngestionAilmentProof:
    source:object
    source_id:str
    result:AilmentExposureResult

    @property
    def id(self):return self.result.id
    @property
    def actor_id(self):return self.result.previous.actor_id


def expected_pc_ingestion(state):
    if _prior_work_pending(state):return None
    candidate=next(_candidates(state),None)
    return None if candidate is None else PcIngestionRequest(_canonical_frame(state),*candidate)


def ingestion_hazard_resolution_request(request,test):
    if request.exposure is None:raise ValueError('acquisition-only resistance is not a physical Hazard')
    return HazardResolutionRequest(request.id,request.actor_id,request.exposure,test,
        request.target_policy,request.target_injury,wound_dice_modifiers=request.wound_dice_modifiers,
        wound_negation_options=request.wound_negation_options,living_profile_harm=request.living_profile_harm)


def ingestion_disposition(request,result):
    wound=None if result is None else result.profile_wound
    if wound is None or not wound.wounds_inflicted or not wound.state.defeated:return None
    if request.fact.profile_defeat_disposition is None:
        raise ValueError('an actual toxin defeat needs its concrete GM death/knockout outcome')
    return request.fact.profile_defeat_disposition


def ingestion_completion(state):
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.rules.hazard_resolution import apply_hazard_character_wound_completion
    done={row.source_id for row in _proofs(state) if type(row) is PcIngestionCompletionProof}
    for row in _proofs(state):
        if type(row) is not PcIngestionProof or row.result is None or row.request.id in done:continue
        if row.result.deferred_character_wound is not None:continue
        if row.result.pending_character_wound is None:continue
        completion=next((proof.completion for proof in _proofs(state) if type(proof) is PcWoundCompletionProof
            and _same(proof.completion.source_request.roll,row.result.pending_character_wound)),None)
        if completion is not None:return PcIngestionCompletionProof(_canonical_frame(state),row.id,completion,
            apply_hazard_character_wound_completion(row.result,completion))
    return None


def ingestion_ailment_completion(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_ailment_prayer_models import pc_ailment_state
    from towr.domain.hazard_condition_phase_models import HazardConditionPhase
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,PcHazardConditionsProof
    proofs=_proofs(state)
    done={row.source_id for row in proofs if type(row) is PcIngestionAilmentProof}
    for row in proofs:
        if type(row) is not PcIngestionProof:continue
        outcome=row.result if row.resistance is None else row.resistance
        if (outcome is None or row.id in done
                or row.request.fact.acquired_ailment is None or outcome.avoided):continue
        result=row.result
        if result is not None and result.deferred_character_wound is not None:
            from towr.domain.pc_martyr_hazard_models import pc_martyr_hazard_return
            returned=pc_martyr_hazard_return(state,row)
            if returned is None:continue
            result=returned.hazard_completion
        elif result is not None and result.pending_character_wound is not None:
            ack=next((proof for proof in proofs if type(proof) is PcIngestionCompletionProof and proof.source_id==row.id),None)
            if ack is None:continue
            result=ack.result
        if result is not None and HazardConditionPhase(result).deferred_conditions:
            price=next((proof for proof in proofs if type(proof) is PcHazardStaggerProof and proof.hazard_id==row.id),None)
            if price is None or not any(type(proof) is PcHazardConditionsProof and proof.stagger_id==price.id for proof in proofs):continue
        if _confirmed_dead(state,row.actor_id,pc_actor_injury(state,row.actor_id)):continue
        previous=pc_ailment_state(state,row.actor_id)
        return PcIngestionAilmentProof(_canonical_frame(state),row.id,AilmentExposureResult(
            row.id+':acquire',state.source.id,row.id,previous,row.request.fact.acquired_ailment))
    return None


def _prior_work_pending(state):
    """One actual Hazard finishes its Wound/Condition/source tail first."""
    from towr.domain.hazard_condition_phase_models import HazardConditionPhase
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,PcHazardConditionsProof
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    proofs=_proofs(state)
    for row in proofs:
        if type(row) is not PcIngestionProof:continue
        outcome=row.result if row.resistance is None else row.resistance
        if outcome is None or outcome.avoided:continue
        result=row.result
        if result is not None and result.deferred_character_wound is not None:
            from towr.domain.pc_martyr_hazard_models import pc_martyr_hazard_return
            returned=pc_martyr_hazard_return(state,row)
            if returned is None:return True
            result=returned.hazard_completion
        elif result is not None and result.pending_character_wound is not None:
            ack=next((proof for proof in proofs if type(proof) is PcIngestionCompletionProof and proof.source_id==row.id),None)
            if ack is None:return True
            result=ack.result
        if result is not None and HazardConditionPhase(result).deferred_conditions and not _confirmed_dead(state,row.actor_id,pc_actor_injury(state,row.actor_id)):
            price=next((proof for proof in proofs if type(proof) is PcHazardStaggerProof and proof.hazard_id==row.id),None)
            if price is None or not any(type(proof) is PcHazardConditionsProof and proof.stagger_id==price.id for proof in proofs):return True
        if (row.request.fact.acquired_ailment is not None
                and not _confirmed_dead(state,row.actor_id,pc_actor_injury(state,row.actor_id))
                and not any(type(proof) is PcIngestionAilmentProof and proof.source_id==row.id for proof in proofs)):return True
    return False


def _put(state,actor,injury):
    from towr.domain.pc_drowned_prayer_models import _put_injury
    updates={};_put_injury(state,updates,actor,injury);return updates


def project_pc_ingestion(state,proof):
    from towr.domain.pc_falling_models import _canonical_hazard,falling_condition_state
    if type(proof) is PcIngestionAilmentProof:
        expected=ingestion_ailment_completion(state)
        if expected is None or not _same(proof,expected):raise ValueError('toxin symptom acquisition changed its actual exposure/body/once')
        return {} # Its completed Hazard already applied each physical Condition exactly once.
    if type(proof) is PcIngestionCompletionProof:
        expected=ingestion_completion(state)
        if expected is None or not _same(proof,expected):raise ValueError('toxin Wound ACK is detached, changed or repeated')
        original=next(row for row in _proofs(state) if type(row) is PcIngestionProof and row.id==proof.source_id)
        return _put(state,original.actor_id,falling_condition_state(state,original.actor_id,proof.result))
    if type(proof) is not PcIngestionProof:raise TypeError('toxin exposure retains its exact native proof')
    request=expected_pc_ingestion(state)
    if request is None or not _same(proof.request,request):raise ValueError('toxin exposure changed its actual source, timing, recipient or once')
    if request.suppressed:
        if any(value is not None for value in (proof.test,proof.result,proof.fate_decline,proof.glorious,proof.npc_disposition,proof.resistance)):
            raise ValueError('Iron Gut immunity cannot invent a Test, Wound or resource payment')
        return {}
    from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate,pc_prayer_test_resource_updates
    base=PrayerTestRequest(request.actor_id,request.fact.avoidance_skill,request.avoidance_test)
    effective=request.avoidance_test if proof.glorious is None else proof.glorious.test
    updates=pc_prayer_test_resource_updates(state,PcPrayerTestFate(base,
        PrayerTestResult(replace(base,test=effective),proof.test),proof.fate_decline,proof.glorious))
    if request.exposure is None:
        if proof.result is not None or proof.npc_disposition is not None:
            raise ValueError('acquisition-only resistance cannot invent a physical Hazard or defeat')
        expected=IngestionResistanceResult(request.id,request.fact,proof.test)
        if type(proof.resistance) is not IngestionResistanceResult or not _same(proof.resistance,expected):
            raise ValueError('resistance changed its actual Test, acquisition threshold or recorded outcome')
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        updates.update(_put(MorrPhysicalView(state,updates),request.actor_id,request.target_injury))
        return updates
    if proof.resistance is not None:raise ValueError('a physical Hazard cannot borrow an acquisition-only receipt')
    _canonical_hazard(request,proof.test,proof.result)
    from towr.domain.pc_martyr_hazard_models import validate_pc_martyr_hazard_interception
    validate_pc_martyr_hazard_interception(state,proof.result,request.actor_id)
    if proof.npc_disposition is not ingestion_disposition(request,proof.result):
        raise ValueError('toxin exposure changed its actual NPC death/knockout or invented NPC Fate')
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    injury=falling_condition_state(state,request.actor_id,proof.result)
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


INGESTION_PROOFS=(PcIngestionProof,PcIngestionCompletionProof,PcIngestionAilmentProof)


def ingestion_condition_application(proof):
    """Literal independent effects of an admitted exposure's physical phase.

    A symptom also listed in the same event belongs to that one ailment source.
    A different raw exposure remains independent until its real removal.
    """
    from towr.domain.pc_hazard_stagger_models import (
        PcHazardStaggerProof,PcHazardConditionsProof,hazard_stagger_origin,_pending_impact,
    )
    from towr.domain.pc_martyr_models import PcMartyrReturnProof
    from towr.domain.hazard_condition_phase_models import HazardConditionPhase
    original=result=None;allowed=None;removed=frozenset()
    if type(proof) is PcIngestionProof:
        original,result=proof,proof.result
    elif type(proof) is PcIngestionCompletionProof:
        original=next(row for row in _proofs(proof.source) if type(row) is PcIngestionProof and row.id==proof.source_id)
        result=proof.result
    elif type(proof) is PcMartyrReturnProof and proof.hazard_completion is not None:
        result=proof.hazard_completion
        original=next((row for row in _proofs(proof.source)
            if type(row) is PcIngestionProof and row.id==result.request_id),None)
    elif type(proof) in (PcHazardStaggerProof,PcHazardConditionsProof):
        impact=proof if type(proof) is PcHazardStaggerProof else _pending_impact(proof.source,proof.stagger_id)
        original,phase=hazard_stagger_origin(proof.source,impact.hazard_id)
        if type(original) is not PcIngestionProof:return None
        if type(proof) is PcHazardStaggerProof:
            stagger=proof.result.stagger
            added=(frozenset((Condition.STAGGERED,)) if stagger is not None and stagger.state.has(Condition.STAGGERED)
                and (original.request.fact.acquired_ailment is None
                    or Condition.STAGGERED not in original.request.fact.acquired_ailment.conditions) else frozenset())
            removed=frozenset((Condition.STAGGERED,)) if (proof.result.profile_wound is not None
                and proof.result.profile_wound.wounds_inflicted) else frozenset()
            return original.actor_id,added,removed
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        if _confirmed_dead(proof.source,original.actor_id,pc_actor_injury(proof.source,original.actor_id)):
            return original.actor_id,frozenset(),frozenset()
        result=phase.result;allowed=frozenset(phase.deferred_conditions[1:])
    if original is None:return None
    if result is None:return original.actor_id,frozenset(),removed
    phase=HazardConditionPhase(result)
    if allowed is None:
        allowed=frozenset(result.failure_conditions[:phase.application_index]
            if phase.application_index is not None else result.failure_conditions)
    symptoms=frozenset() if original.request.fact.acquired_ailment is None else original.request.fact.acquired_ailment.conditions
    actual=frozenset(row.condition for row in result.condition_applications if not row.blocked)
    independent=frozenset(original.request.fact.failure_conditions)-symptoms
    return original.actor_id,actual&allowed&independent,removed


def ingestion_ordinary_preparation(proof):
    """Finite ordinary preparation; mandatory wounded-hand drops are absent."""
    from towr.domain.pc_melee_result_models import PcBackupWeaponDrawProof,PcHandSwapProof
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
    from towr.domain.pc_shield_models import PcShieldReleaseProof,PcShieldApproachProof
    from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof
    from towr.domain.pc_medical_tactics import PcMedicalIntentProof
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    from towr.domain.pc_musician_tactics import PcMusicianIntentProof
    from towr.domain.pc_musician_effect_models import PcMusicianSignalProof
    from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof
    from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof
    from towr.domain.pc_weighted_net_models import PcNetIncidentalPickupProof
    from towr.domain.pc_short_opening_models import PcNpcApproachProof
    from towr.domain.pc_npc_exit_models import PcNpcExitProof
    return type(proof) in (PcBackupWeaponDrawProof,PcHandSwapProof,PcWeaponSwapProof,
        PcNpcWeaponEquipProof,PcShieldReleaseProof,PcShieldApproachProof,
        PcMedicalEquipmentProof,PcMedicalIntentProof,PcMusicianEquipmentProof,
        PcMusicianIntentProof,PcMusicianSignalProof,PcGrimoireEquipmentProof,
        PcBoundWeaponPreparationProof,PcNetIncidentalPickupProof,PcNpcApproachProof,PcNpcExitProof)


def validate_pc_ingestion_order(state,proof):
    """Fence ordinary actions/clock at their owner's dispatch boundary.

    The caller invokes this for ordinary continuation, after pending physical
    reactions. Wound/Martyr/Familiar and active interception keep their owners.
    """
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or getattr(state,'interceptions',())):return
    if type(proof) in INGESTION_PROOFS:return
    if (ingestion_completion(state) is not None or ingestion_ailment_completion(state) is not None
            or expected_pc_ingestion(state) is not None):
        raise ValueError('the actual toxin exposure and completed tail precede ordinary action or clock continuation')

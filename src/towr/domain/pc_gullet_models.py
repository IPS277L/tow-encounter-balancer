"""Actual swallowed-body containment; GM1.1 VII153 and 184."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.gullet_models import (
    GulletImpactSpec,GULLET_INTERNAL_RULE_ID,GULLET_HAZARD_RULE_ID,GULLET_CAPTURE_RULE_IDS,
)
from towr.domain.bilocation_impact_models import BilocationImpactTarget

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True,slots=True)
class PcGulletCaptureProof:
    id: str
    actor_id: str
    captor_id: str
    attack_id: str
    rule_id: str
    body: BilocationImpactTarget|None=None

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id,self.captor_id,self.attack_id))
                or self.id!=self.attack_id+':captured' or self.actor_id==self.captor_id
                or self.rule_id not in GULLET_CAPTURE_RULE_IDS):
            raise ValueError('Swallow Whole capture retains its exact actual successful Attack')
        if self.body is not None and (type(self.body) is not BilocationImpactTarget
                or self.body.effect.caster_id!=self.actor_id):
            raise ValueError('Swallow Whole capture retains the exact actual physical body')

    @property
    def applied_rule_ids(self):return (self.rule_id,)


@dataclass(frozen=True,slots=True)
class PcGulletReleaseProof:
    id: str
    capture_id: str
    actor_id: str
    captor_id: str
    reason: str
    source_id: str

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (
                self.id,self.capture_id,self.actor_id,self.captor_id,self.reason,self.source_id))
                or self.id!=self.capture_id+':released' or self.actor_id==self.captor_id
                or self.reason not in ('accepted_wound','captor_defeated','body_removed')):
            raise ValueError('Gullet release retains its actual accepted price or absent containing body')


def _events(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return (pc_melee_proof_event(value) for value in state.history)


def _active_captures(state):
    active={}
    for proof in _events(state):
        if type(proof) is PcGulletCaptureProof:
            active[proof.id]=proof
        elif type(proof) is PcGulletReleaseProof:
            active.pop(proof.capture_id,None)
    return tuple(active.values())


def _potential_gullet(state):
    """Only original or actually arrived creature profiles can capture a body."""
    definitions = (row.definition for row in state.source.npc_sources)
    if any(any(profile.gullet_impact for profile in definition.attacks) for definition in definitions):
        return True
    return any(any(profile.gullet_impact for profile in row.source.initial_snapshot.definition.attacks)
        for row in state.reinforcements)


def active_captures(state):
    """No untriggered source acquires containment merely from its profile."""
    if state.source.battlefield is None or not _potential_gullet(state):
        return ()
    return _active_captures(state)


def captured_placement(state,capture):
    if capture.body is None:return capture.actor_id
    from towr.domain.pc_bilocation_combat import bilocation_body_targets,frozen_bilocation_body_present
    if not frozen_bilocation_body_present(state,capture.body):return None
    return next((placement for placement,body in bilocation_body_targets(state,capture.actor_id).items()
        if body==capture.body),capture.actor_id)


def gullet_containment(state,actor):
    return next((row for row in active_captures(state) if captured_placement(state,row)==actor),None)


def gullet_external_target(state,placement_id,*,body=None):
    if body is not None:
        from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
        return frozen_bilocation_body_present(state,body) and not any(row.body==body for row in active_captures(state))
    return gullet_containment(state,placement_id) is None


def gullet_area_target_allowed(state,actor,target):
    """A swallowed body shares a host's Zone but is not exposed outside it."""
    own=None if actor is None else gullet_containment(state,actor)
    if own is not None:return target==own.captor_id
    return gullet_external_target(state,target)


def gullet_body_area_target_allowed(state,actor,target,*,body=None):
    own=None if actor is None else gullet_containment(state,actor)
    if own is not None:return target==own.captor_id
    return gullet_external_target(state,target,body=body)


def gullet_target_allowed(state,actor,target):
    return gullet_area_target_allowed(state,actor,target)


def gullet_inward_attack(state,actor,target):
    own=gullet_containment(state,actor)
    return own is not None and own.captor_id==target


def gullet_turn_declaration(state):
    """Captive may cut itself free; fighters with no external enemy wait."""
    from towr.domain.turn_models import CombatActionDeclaration,CombatActionKind
    turn=state.round_state.active_turn
    if turn is None:return None
    actor=turn.actor_id
    from towr.domain.pc_actor_models import pc_opponent_ids,pc_actor_injury
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.condition_models import Condition
    captures=active_captures(state)
    if not captures:return None
    captive=gullet_containment(state,actor)
    if captive is not None:
        injury=pc_actor_injury(state,actor)
        can_attack=(not any(injury.conditions.has(value) for value in (Condition.BROKEN,Condition.DEFENCELESS))
            and pc_battlefield_attack_available(state,actor,captive.captor_id))
        return CombatActionDeclaration(CombatActionKind.ATTACK if can_attack else CombatActionKind.RECOVER)
    if not any(gullet_target_allowed(state,actor,target) for target in pc_opponent_ids(state,actor)):
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    return None


def gullet_attack_quality(state,actor,target,test):
    if not gullet_inward_attack(state,actor,target):return test
    from towr.domain.test_models import QualityModifier,TestQuality
    modifier=QualityModifier(GULLET_INTERNAL_RULE_ID,TestQuality.GRIM)
    return replace(test,quality_modifiers=(*test.quality_modifiers,modifier)) if modifier not in test.quality_modifiers else test


def gullet_ignore_armour(state,actor,target,impact):
    """An attack from beneath armour physically bypasses that equipment."""
    from towr.domain.attack_models import DamageImpactSpec
    if type(impact) is not DamageImpactSpec or not gullet_inward_attack(state,actor,target):return impact
    resilience=replace(impact.resilience,mundane_armour_ward=False)
    return replace(impact,ignores_armour=True,resilience=resilience)


def edible_target(state,captor,target):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_spatial_actor_id
    from towr.domain.pc_monstrosity_models import effective_actor_monstrosity
    from towr.domain.pc_swarm_models import actor_swarm_source
    from towr.domain.pc_battlefield_models import battlefield_is_midair,battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if (state.battlefield is None or captor==target or target not in pc_combatant_actor_ids(state)
            or gullet_containment(state,target) is not None or gullet_containment(state,captor) is not None):return False
    if (effective_actor_monstrosity(state,target) is not None or actor_swarm_source(state,target) is not None
            or battlefield_is_midair(state.battlefield,pc_spatial_actor_id(state,target))):return False
    return battlefield_range(state.battlefield,captor,target) is RangedWeaponRange.CLOSE


def _attack_capture(state):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.attack_models import AttackOutcome
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    used={row.attack_id for row in _events(state) if type(row) is PcGulletCaptureProof}
    for proof in reversed(tuple(_events(state))):
        if pc_turn_start_evidence(proof) is not None:break
        if type(proof) not in pc_kernel_attack_types():continue
        result=pc_kernel_resolution(proof)
        spec=result.attack.impact_spec
        if (type(spec) is GulletImpactSpec and result.attack.outcome is AttackOutcome.HIT
                and proof.request.id not in used and spec.rule_id in result.applied_secondary_rule_ids):
            target=proof.request.target_id
            return PcGulletCaptureProof(proof.request.id+':captured',target,proof.request.actor_id,
                proof.request.id,spec.rule_id,proof.request.kernel_request.bilocation_target)
    return None


def pending_gullet_capture(state):
    if (state.source.battlefield is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or not _potential_gullet(state)):
        return None
    return _attack_capture(state)


def valid_gullet_dismount_source(history,attack_id,target):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.attack_models import AttackOutcome
    events=tuple(pc_melee_proof_event(row) for row in history)
    if any(type(row) is PcGulletCaptureProof and row.attack_id==attack_id for row in events):return False
    return any(type(proof) in pc_kernel_attack_types() and proof.request.id==attack_id and proof.request.target_id==target
        and type((result:=pc_kernel_resolution(proof)).attack.impact_spec) is GulletImpactSpec
        and result.attack.outcome is AttackOutcome.HIT and result.attack.impact_spec.rule_id in result.applied_secondary_rule_ids
        for proof in events)


def _release_source(state,capture):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    if capture.body is not None and not frozen_bilocation_body_present(state,capture.body):
        return 'body_removed',capture.id+':body-revealed'
    active=pc_combatant_actor_ids(state)
    if capture.actor_id not in active:return 'body_removed',capture.id+':absent'
    if capture.captor_id not in active:return 'captor_defeated',capture.id+':captor-absent'
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    events=(tuple(_events(state)) if capture.body is None else
        tuple(proof for _,proof in bilocation_body_history(state,capture.actor_id,body=capture.body)))
    for proof in reversed(events):
        if type(proof) is PcGulletCaptureProof and proof.id==capture.id:break
        if type(proof) not in pc_kernel_attack_types():continue
        if (proof.request.actor_id,proof.request.target_id)!=(capture.actor_id,capture.captor_id):continue
        result=pc_kernel_resolution(proof)
        if result.profile_wound is not None and result.profile_wound.wounds_inflicted>0:
            return 'accepted_wound',proof.request.id
    return None


def expected_gullet_transition(state):
    if state.source.battlefield is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    if not _potential_gullet(state):
        return None
    for capture in active_captures(state):
        result=_release_source(state,capture)
        if result is not None:
            reason,source=result
            return PcGulletReleaseProof(capture.id+':released',capture.id,capture.actor_id,capture.captor_id,reason,source)
    capture=pending_gullet_capture(state)
    if capture is not None:
        from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
        if capture.body is not None and not frozen_bilocation_body_present(state,capture.body):return None
        from towr.domain.pc_mount_models import pc_is_mounted
        if pc_is_mounted(state,capture.actor_id):return None
        from towr.domain.pc_vehicle_source_models import actor_combat_vehicle
        if actor_combat_vehicle(state,capture.actor_id) is not None:return None
        from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
        if expected_pc_mount_retention(state) is not None:return None
    return capture


def project_gullet_transition(state,proof):
    from towr.domain.faith_prayer_test_models import _same
    if not _same(proof,expected_gullet_transition(state)):
        raise ValueError('Gullet transition changed its actual successful capture or release source')
    return {}


def project_gullet_positions(before,proof,updates):
    """Carry the real captive position with its host without spending a move."""
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_battlefield_models import with_actor_placement
    if before.source.battlefield is None or not _potential_gullet(before):return updates
    view=MorrPhysicalView(before,updates)
    captures=active_captures(view)
    field=view.battlefield
    if not captures or field is None:return updates
    placements={row.entity_id for row in field.spatial.placements}
    for capture in captures:
        captive=captured_placement(view,capture)
        captor=capture.captor_id
        if captive not in placements or captor not in placements:continue
        from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
        if capture.body is not None and not frozen_bilocation_body_present(view,capture.body):continue
        zone=field.spatial.placement_for(captor).zone_id
        links=tuple(other for pair in field.close_pairs if captive in pair for other in pair if other!=captive)
        if field.spatial.placement_for(captive).zone_id!=zone or links!=(captor,):
            field=with_actor_placement(field,captive,zone,close_to_ids=(captor,))
    if field!=view.battlefield:updates['battlefield']=field
    return updates


def due_gullet_capture(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots:return None
    captures=tuple(row for row in active_captures(state) if row.actor_id==turn.actor_id
        and captured_placement(state,row) is not None)
    if not captures:return None
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    spent={proof.request.event_id for proof in _events(state) if type(proof) is PcWeaponHazardProof}
    for capture in captures:
        identifier=capture.id+':r'+str(state.round_state.round_number)+':digestion'
        if identifier not in spent:return capture,identifier
    return None


def expected_gullet_focus(state):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    due=due_gullet_capture(state)
    return None if due is None else focus_for_bilocation_target(state,due[0].body)


def gullet_start_phase_history(state,actor):
    """The mandatory digestion receipts leave the active turn at its beginning."""
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    for proof in reversed(tuple(_events(state))):
        if pc_turn_start_evidence(proof) is not None:return False
        if type(proof) is PcWeaponHazardProof and proof.request.actor_id==actor and proof.request.exposure.rule_id==GULLET_HAZARD_RULE_ID:
            return True
    return False


def expected_gullet_hazard(state):
    due=due_gullet_capture(state)
    if due is None:return None
    capture,identifier=due
    if captured_placement(state,capture)!=capture.actor_id:return None
    from towr.domain.pc_weapon_area_models import _hazard_request
    from towr.domain.test_models import Skill
    return _hazard_request(state,capture.actor_id,identifier,4,GULLET_HAZARD_RULE_ID,skill=Skill.ENDURANCE)


def gullet_hazard_disposition(state,request,result):
    from towr.domain.pc_actor_models import pc_companion
    if result.profile_wound is None or not result.profile_wound.state.defeated or pc_companion(state,request.actor_id) is not None:
        return None
    capture=gullet_containment(state,request.actor_id)
    if capture is None:raise ValueError('Gullet Hazard lost its actual swallowing source')
    from towr.domain.pc_summon_defeat_models import summon_attack_pair,_outcome
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    if summon_attack_pair(state,capture.captor_id,capture.actor_id):
        return _outcome(state,capture.captor_id,capture.actor_id)
    return original_unsteady_disposition(state.source,capture.captor_id,capture.actor_id)


def validate_gullet_order(state,proof):
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    if (type(proof) in (CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult,
            PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBattlefieldMoveProof) or pc_proof_executes_action(proof)):
        if expected_gullet_transition(state) is not None or due_gullet_capture(state) is not None:
            raise ValueError('Gullet capture, release and start-own-turn Hazard settle before another ordinary action')

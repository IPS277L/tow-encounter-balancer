"""Riposte uses the actual victorious Defence and the attacker's real price."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import StaggerChoice
from towr.domain.minion_defeat_models import MinionDefeatDecision
from towr.domain.resolution_models import StaggerImpactRequest, StaggerImpactResult, TargetInjuryState
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState

RIPOSTE_RULE_ID = 'RULE-TALENT-002:riposte'


def pending_riposte(state):
    from towr.domain.attack_models import defender_won_attack_opposition
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_actor_models import pc_actor_injury, pc_companion
    from towr.domain.pc_companion_attack_models import kernel_condition_actor
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    from towr.domain.pc_interceptor_models import interceptor_suspends_index
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_prayer_stagger_models import build_pc_prayer_stagger_request
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence

    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    turn = state.round_state.active_turn
    if turn is None:
        return None
    round_number = state.round_state.round_number
    spent = {row.defender_id for row in state.history if type(row) is PcRiposteProof
        and row.round_number == round_number}
    for index in range(len(state.history) - 1, -1, -1):
        attack = state.history[index]
        if pc_turn_start_evidence(attack) is not None:
            break
        if type(attack) not in pc_kernel_attack_types() or interceptor_suspends_index(state, index):
            continue
        defender = attack.request.target_id
        if defender in spent:
            continue
        protection = attack.protection.source_request
        kernel = attack.request.kernel_request
        if protection.attack_skill is not Skill.MELEE or protection.selected_skill is not Skill.DEFENCE:
            continue
        if not defender_won_attack_opposition(kernel.attack, pc_kernel_resolution(attack).attack):
            continue
        owned = next((entry for entry in actor_acquired_talents(state, defender)
            if entry.id is TalentId.RIPOSTE), None)
        if owned is None:
            continue
        attacker = kernel_condition_actor(state, attack)
        if any(actor in state.exited_npc_ids or injury_is_defeated(pc_actor_injury(state, actor))
                for actor in (attacker, defender)):
            continue
        if not _available_body(state, defender):
            continue
        mount = pc_companion(state, attacker)
        # An attached animal owns the natural attack and its injury. Its
        # rider, rather than a separate mount placement, owns movement.
        can_leave = (mount is None or mount.retained_since_round is not None) and (
            pc_give_ground_context(state, attacker, defender).can_leave)
        request = build_pc_prayer_stagger_request(state, attacker, kernel.id + ':riposte',
            can_leave_zone=can_leave, require_choice=True)
        from towr.domain.pc_bilocation_combat import current_bilocation_target
        request = replace(request,bilocation_target=current_bilocation_target(state,attacker))
        from towr.domain.pc_undead_minion_models import pc_undead_minion_source
        undead = pc_undead_minion_source(state, attacker) is not None
        return index, owned, request, undead
    return None


@dataclass(frozen=True, slots=True)
class PcRiposteProof:
    source: PcMeleeState
    attack_index: int
    request: StaggerImpactRequest
    result: StaggerImpactResult

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState, validate_pc_melee_source_types
        from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
        from towr.domain.pc_martyr_models import validate_pc_martyr_interception
        if type(self.source) is not PcMeleeState:
            raise TypeError('Riposte requires its actual preceding frame')
        expected = pending_riposte(self.source)
        if expected is None or (self.attack_index, self.request) != (expected[0], expected[2]):
            raise ValueError('Riposte changed its successful Defence, once limit or current attacker')
        validate_pc_melee_source_types((self.attack_index, self.request), (expected[0], expected[2]))
        canonical_faith_stagger_impact(self.request, self.result)
        if expected[3] and self.result.stagger.selected_choice is not StaggerChoice.SUFFER_WOUND:
            raise ValueError('Undead Minion cannot choose Give Ground or fall Prone')
        validate_pc_martyr_interception(self.source, self.result,self.request.target_id)

    @property
    def id(self):
        return self.request.id

    @property
    def applied_rule_ids(self):
        return (RIPOSTE_RULE_ID, *self.result.applied_rule_ids)

    @property
    def defender_id(self):
        return self.source.history[self.attack_index].request.target_id

    @property
    def round_number(self):
        return self.source.round_state.round_number


class _RiposteDecisions:
    def __init__(self, base, *, automatic, undead):
        self.base = base
        self.automatic = automatic
        self.undead = undead

    def __getattr__(self, name):
        return getattr(self.base, name)

    def choose_repeated_stagger(self, *, request, allowed_choices):
        if self.undead:
            return StaggerChoice.SUFFER_WOUND
        if self.automatic:
            return allowed_choices[0]
        return self.base.choose_repeated_stagger(request=request, allowed_choices=allowed_choices)


def resolve_pc_riposte(state, rng, decisions):
    source = pending_riposte(state)
    if source is None:
        return None
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.pc_give_ground_models import automatic_pc_stagger_reaction
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.rules.stagger_impact_resolution import resolve_stagger_impact
    state = canonical_pc_bound_frame(state)
    index, _, request, undead = source
    decisions = _RiposteDecisions(LadyWoundDecisions(pc_martyr_decisions(state, decisions)),
        automatic=automatic_pc_stagger_reaction(state, request.target_id), undead=undead)
    return PcRiposteProof(state, index, request, resolve_stagger_impact(request, rng, decisions=decisions))


def riposte_pending_impact(state):
    if state.pending_actor_id is None:
        return None
    return next((row for row in reversed(state.history) if type(row) is PcRiposteProof
        and row.request.target_id == state.pending_actor_id
        and (state.pending_wound is not None and row.result.pending_character_wound == state.pending_wound
            or state.pending and state.pending[0] in row.result.follow_ups)), None)


@dataclass(frozen=True, slots=True)
class PcRiposteProfileAck:
    impact_id: str
    target_id: str
    decision: MinionDefeatDecision | None = None

    @property
    def id(self):
        return self.impact_id + ':profile-ack'


def expected_riposte_profile_ack(state):
    impact = riposte_pending_impact(state)
    if (impact is None or state.pending_wound is not None or not state.pending
            or impact.result.profile_wound is None
            or state.pending[0] != impact.result.profile_wound.state_change):
        return None
    return PcRiposteProfileAck(impact.id, impact.request.target_id, riposte_profile_decision(impact))


def riposte_profile_decision(impact):
    wound = impact.result.profile_wound
    if wound is None or not wound.wounds_inflicted or not wound.state.defeated:
        return None
    state, actor, target = impact.source, impact.defender_id, impact.request.target_id
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state, target) is not None:
        return None
    from towr.domain.pc_summon_defeat_models import summon_attack_pair, _outcome
    if summon_attack_pair(state, actor, target):
        return MinionDefeatDecision(actor, target, _outcome(state, actor, target), True)
    if actor in state.source.pc_activation_order:
        return state.source.participant(actor).defeat_decision(target)
    return next((row for row in state.source.npc_defeat_decisions
        if row.attacker_id == actor and row.target_id == target), None)


def riposte_mortality(state, proof, updates):
    """Keep the real condition change or profile wound in the protected body ledger."""
    from towr.domain.faith_morr_death_models import MorrProfileWound, append_morr_mortality
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
    impact = proof if type(proof) is PcRiposteProof else riposte_pending_impact(state)
    target = impact.request.target_id
    bank = list(state.morr_protections)
    for index, ledger in enumerate(bank):
        if ledger.target_id != target:
            continue
        if type(proof) is PcRiposteProof and proof.result.profile_wound is not None:
            wound = profile_wound_request_for_impact(proof.request, proof.request.target_state)
            entry = MorrProfileWound(target, wound, proof.result.profile_wound, riposte_profile_decision(proof))
        else:
            if type(proof) is PcRiposteProof and proof.result.pending_character_wound is not None:
                body = proof.result.pending_character_wound.source_request.wound.state
            else:
                body = pc_actor_injury(MorrPhysicalView(state, updates), target)
            if body == ledger.state:
                continue
            entry = MorrRiposteConditions(state, proof, ledger.state)
        bank[index] = append_morr_mortality(ledger, entry)
    updates['morr_protections'] = tuple(bank)
    return updates


@dataclass(frozen=True, slots=True)
class MorrRiposteConditions:
    source: PcMeleeState
    proof: PcRiposteProof | PcRiposteProfileAck
    previous_state: TargetInjuryState

    def __post_init__(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        if self.previous_state != pc_actor_injury(self.source, self.target_id) or replace(
                self.previous_state, conditions=self.state.conditions) != self.state:
            raise ValueError('Riposte conditions cannot change health')

    @property
    def source_id(self):
        return self.proof.id + ':conditions'

    @property
    def target_id(self):
        return self.proof.request.target_id if type(self.proof) is PcRiposteProof else self.proof.target_id

    @property
    def state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        updates = project_riposte(self.source, self.proof)
        pending = updates.get('pending_wound')
        return (pending.source_request.wound.state if pending is not None
            else pc_actor_injury(MorrPhysicalView(self.source, updates), self.target_id))


def project_riposte(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_drowned_prayer_models import _put_injury
    if type(proof) is PcRiposteProof:
        from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
        _same(proof.source, canonical_pc_bound_frame(state), 'Riposte changed its complete preceding source')
        replace(proof)
        result = proof.result
        updates = dict(pending=result.follow_ups, pending_wound=result.pending_character_wound,
            pending_actor_id=proof.request.target_id if result.follow_ups or result.pending_character_wound else None)
        _put_injury(state, updates, proof.request.target_id, result.state)
        return updates
    if type(proof) is PcRiposteProfileAck:
        _same(proof, expected_riposte_profile_ack(state), 'Riposte profile ACK lost its actual Wound')
        from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_snapshot, pc_companion
        from towr.domain.pc_companion_effect_models import companion_profile_wound_injury
        from towr.domain.pc_npc_wound_models import (
            official_profile_wound_state, elf_merchant_profile_wound_state, pc_npc_drained_profile_wound_state,
            pc_npc_prone_profile_wound_state, pc_creature_stagger_wound_state,
        )
        impact = riposte_pending_impact(state)
        target = proof.target_id
        change = impact.result.profile_wound.state_change
        updates = dict(pending=state.pending[1:], pending_actor_id=target if state.pending[1:] else None)
        if pc_companion(state, target) is not None:
            injury = companion_profile_wound_injury(state, target, change)
        else:
            injury = pc_actor_injury(state, target)
            definition = pc_actor_npc_snapshot(state, target).definition
            for operation in (official_profile_wound_state, elf_merchant_profile_wound_state,
                    pc_npc_drained_profile_wound_state, pc_npc_prone_profile_wound_state):
                injury = operation(definition, injury, change)
            injury = pc_creature_stagger_wound_state(state, target, injury, impact.request, impact.result)
        from towr.domain.pc_npc_distraction_models import apply_nearby_wound_distraction
        injury = apply_nearby_wound_distraction(state,proof,injury,updates)
        _put_injury(state, updates, target, injury)
        return updates
    return None

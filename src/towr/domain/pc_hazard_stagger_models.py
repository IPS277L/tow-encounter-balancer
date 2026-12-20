"""A concrete Hazard's deferred Stagger price and remaining Conditions.

No Attack or substitute inflictor is introduced. The completed Hazard owns
the first Wound; each subsequent price retains that actual physical source.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
from towr.domain.hazard_condition_phase_models import HazardConditionPhase
from towr.domain.injury_models import ProfileStateChangeRequest, MinionStaggerDefeatCause
from towr.domain.resolution_models import StaggerImpactRequest, StaggerImpactResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _uses_hazard_journal(state):
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    return pc_uses_faith_journal(state) or bool(getattr(state.source.battlefield,'toxin_exposures',()))


def hazard_stagger_origin(state, identifier):
    from towr.domain.pc_falling_models import PcFallingProof, PcFallingAcknowledgementProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_disposition
    original = next((p for p in state.history if type(p) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof)
        and p.request.id == identifier), None)
    if original is None or original.result is None:
        raise ValueError('Hazard Stagger price lost its actual source Hazard')
    result = original.result
    if result.deferred_character_wound is not None:
        from towr.domain.pc_martyr_hazard_models import pc_martyr_hazard_return
        returned = pc_martyr_hazard_return(state, original)
        if returned is None:
            raise ValueError('Hazard Stagger price must wait for actual Martyr recipient and return')
        result = returned.hazard_completion
    elif result.pending_character_wound is not None:
        ack = next((p for p in state.history if type(p) in (PcFallingAcknowledgementProof,PcWaterHazardCompletionProof,PcIngestionCompletionProof)
            and p.source_id == identifier), None)
        if ack is None:
            raise ValueError('Hazard Stagger price must wait for its actual Wound completion')
        result = ack.result
    return original, HazardConditionPhase(result)


def pending_pc_hazard_stagger(state):
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_disposition
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if not _uses_hazard_journal(state) or state.pending or state.pending_wound is not None:
        return None
    used = {p.hazard_id for p in state.history if type(p) is PcHazardStaggerProof}
    from towr.domain.pc_interceptor_models import interceptor_suspends_index
    for index,row in enumerate(state.history):
        if interceptor_suspends_index(state,index):continue
        if type(row) not in (PcFallingProof,PcWaterHazardProof,PcIngestionProof) or row.result is None or row.request.id in used:
            continue
        if row.result.deferred_character_wound is not None:
            from towr.domain.pc_martyr_hazard_models import pc_martyr_hazard_return
            if pc_martyr_hazard_return(state, row) is None:
                continue
        # A provisional Character Wound is not a completed physical source.
        from towr.domain.pc_falling_models import PcFallingAcknowledgementProof
        if row.result.pending_character_wound is not None and not any(
                type(p) in (PcFallingAcknowledgementProof,PcWaterHazardCompletionProof,PcIngestionCompletionProof) and p.source_id == row.request.id for p in state.history):
            continue
        original, phase = hazard_stagger_origin(state, row.request.id)
        if phase.deferred_conditions and not _confirmed_dead(state, original.actor_id,
                pc_actor_injury(state, original.actor_id)):
            return original, phase
    return None


def pc_hazard_stagger_request(state):
    source = pending_pc_hazard_stagger(state)
    if source is None:
        return None
    original, phase = source
    target = original.actor_id
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.pc_prayer_stagger_models import build_pc_prayer_stagger_request
    context = pc_give_ground_context(state, target, None, allow_friendly_source=True)
    return build_pc_prayer_stagger_request(state, target,
        original.request.id + ':condition:' + str(phase.application_index) + ':stagger',
        can_leave_zone=context.can_leave)


@dataclass(frozen=True, slots=True)
class PcHazardStaggerProof:
    source: PcMeleeState
    hazard_id: str
    request: StaggerImpactRequest
    result: StaggerImpactResult

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Hazard Stagger retains its exact complete preceding frame')
        pending = pending_pc_hazard_stagger(self.source)
        if pending is None or self.hazard_id != pending[0].request.id or not _same(
                self.request, pc_hazard_stagger_request(self.source)):
            raise ValueError('Hazard Stagger changed its actual pending source, completed body or price')
        canonical_faith_stagger_impact(self.request, self.result)
        from towr.domain.pc_martyr_hazard_models import validate_pc_martyr_hazard_interception
        validate_pc_martyr_hazard_interception(self.source, self.result,self.request.target_id)
        if self.result.profile_wound is not None:
            from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_companion
            from towr.domain.pc_faith_casting_models import validate_faith_magic_profile_aftermath
            if pc_companion(self.source, self.request.target_id) is None:
                validate_faith_magic_profile_aftermath(
                    pc_actor_npc_snapshot(self.source, self.request.target_id).definition, self.result.profile_wound)
            hazard_stagger_disposition(self)

    @property
    def id(self): return self.request.id + ':actual-application'


def hazard_stagger_disposition(proof, result=None):
    from towr.domain.pc_falling_models import falling_profile_disposition
    original, _ = hazard_stagger_origin(proof.source, proof.hazard_id)
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,water_hazard_disposition
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_disposition
    if type(original) is PcWaterHazardProof:
        return water_hazard_disposition(original.request,proof.result if result is None else result)
    if type(original) is PcIngestionProof:
        return ingestion_disposition(original.request,proof.result if result is None else result)
    return falling_profile_disposition(proof.source, proof.request.target_id, proof.result if result is None else result,
        request=original.request)


def pc_hazard_pending_actor(state):
    if not _uses_hazard_journal(state) or state.pending_actor_id is None:
        return None
    for row in reversed(state.history):
        if type(row) is not PcHazardStaggerProof or row.request.target_id != state.pending_actor_id:
            continue
        if state.pending_wound is not None and _same(state.pending_wound, row.result.pending_character_wound):
            return state.pending_actor_id
        if state.pending and any(_same(state.pending, row.result.follow_ups[index:])
                for index in range(len(row.result.follow_ups))):
            return state.pending_actor_id
    return None


def apply_pc_hazard_stagger(before, proof, updates):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    if (type(proof) is not PcHazardStaggerProof or not _same(proof.source, canonical_pc_bound_frame(before))
            or not _same(proof, replace(proof))):
        raise ValueError('Hazard Stagger replaced its complete actual source')
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.faith_morr_hazard_price_models import apply_hazard_price_mortality
    apply_hazard_price_mortality(before, proof, updates)
    _put_injury(before, updates, proof.request.target_id, proof.result.state)
    updates.update(pending=proof.result.follow_ups, pending_wound=proof.result.pending_character_wound,
        pending_actor_id=proof.request.target_id if proof.result.follow_ups or proof.result.pending_character_wound else None)


def resolve_pc_hazard_stagger(state,rng,decisions):
    request=pc_hazard_stagger_request(state)
    if request is None:return None
    from towr.rules.stagger_impact_resolution import resolve_stagger_impact
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.domain.pc_give_ground_models import automatic_pc_stagger_reaction
    from towr.domain.condition_models import StaggerChoice
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    base=pc_martyr_decisions(state,LadyWoundDecisions(decisions))
    class ActualPriceDecisions:
        def __getattr__(self,name):return getattr(base,name)
        def choose_repeated_stagger(self,*,request,allowed_choices):
            if not automatic_pc_stagger_reaction(state,request_target):
                return base.choose_repeated_stagger(request=request,allowed_choices=allowed_choices)
            return next(choice for choice in (StaggerChoice.GIVE_GROUND,StaggerChoice.FALL_PRONE,StaggerChoice.SUFFER_WOUND)
                if choice in allowed_choices)
    request_target=request.target_id
    result=resolve_stagger_impact(request,rng,decisions=ActualPriceDecisions())
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    return PcHazardStaggerProof(canonical_pc_bound_frame(state),
        pending_pc_hazard_stagger(state)[0].request.id,request,result)


def _pending_impact(state, identifier):
    impact = next((p for p in reversed(state.history) if type(p) is PcHazardStaggerProof and p.id == identifier), None)
    if impact is None:
        raise ValueError('Hazard continuation lost its actual Stagger price')
    index = next(i for i, p in enumerate(state.history) if p is impact)
    if not _same(state.history[:index], impact.source.history) or state.source.id != impact.source.source.id:
        raise ValueError('Hazard continuation replaced its actual preceding history')
    return impact


@dataclass(frozen=True, slots=True)
class PcHazardProfileAck:
    source: PcMeleeState
    stagger_id: str
    change: ProfileStateChangeRequest | MinionStaggerDefeatCause

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Hazard price ACK retains its actual complete preceding frame')
        if any(type(p) is PcHazardProfileAck and p.stagger_id==self.stagger_id for p in self.source.history):
            raise ValueError('Hazard profile price was already acknowledged')
        impact = _pending_impact(self.source, self.stagger_id)
        result = impact.result
        expected = result.profile_wound.state_change if result.profile_wound is not None else (
            result.minion_stagger_defeat.cause if result.minion_stagger_defeat is not None else None)
        if (self.source.pending_wound is not None or not self.source.pending
                or not _same(self.change, expected) or not _same(self.source.pending[0], self.change)):
            raise ValueError('Hazard price ACK changed its actual profile consequence')

    @property
    def id(self): return self.stagger_id + ':profile-ack'
    @property
    def target_id(self): return _pending_impact(self.source, self.stagger_id).request.target_id


def expected_pc_hazard_profile_ack(state):
    if not _uses_hazard_journal(state) or state.pending_wound is not None or not state.pending:
        return None
    used={p.stagger_id for p in state.history if type(p) is PcHazardProfileAck}
    for row in reversed(state.history):
        if (type(row) is PcHazardStaggerProof and row.id not in used and row.request.target_id == state.pending_actor_id
                and type(state.pending[0]) in (ProfileStateChangeRequest,MinionStaggerDefeatCause)
                and state.pending[0] in row.result.follow_ups):
            from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
            return PcHazardProfileAck(canonical_pc_bound_frame(state), row.id, state.pending[0])
    return None


def apply_pc_hazard_profile_ack(before, proof, updates):
    if not _same(proof, expected_pc_hazard_profile_ack(before)):
        raise ValueError('Hazard ACK replaced its actual pending source')
    updates['pending'] = before.pending[1:]
    if not updates['pending']: updates['pending_actor_id'] = None
    target = proof.target_id
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update, pc_companion
    if pc_companion(before, target) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile, companion_wound_band_injury
        injury=companion_wound_band_injury(companion_profile(before, target), pc_actor_injury(before, target))
        updates.update(pc_actor_npc_update(before, target,injury=injury))
        from towr.domain.faith_morr_hazard_price_models import MorrHazardProfileAftermath
        from towr.domain.faith_morr_death_models import append_morr_mortality
        bank=list(updates.get('morr_protections',before.morr_protections))
        for index,ledger in enumerate(bank):
            if ledger.target_id==target and not _same(ledger.state,injury):
                bank[index]=append_morr_mortality(ledger,MorrHazardProfileAftermath(proof,ledger.state))
        updates['morr_protections']=tuple(bank)
    clock = updates.get('round_state', before.round_state)
    defeated=isinstance(proof.change,MinionStaggerDefeatCause) or proof.change.defeated
    if (defeated and (clock.active_turn is None or clock.active_turn.actor_id != target)
            and target not in (*clock.completed_turn_entity_ids, *clock.excluded_turn_entity_ids)):
        updates['round_state'] = replace(clock, excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids, target))


def pending_pc_hazard_conditions(state):
    if not _uses_hazard_journal(state) or state.pending or state.pending_wound is not None:
        return None
    used = {p.stagger_id for p in state.history if type(p) is PcHazardConditionsProof}
    from towr.domain.pc_interceptor_models import interceptor_suspends_index
    impact = next((p for index,p in enumerate(state.history) if type(p) is PcHazardStaggerProof and p.id not in used
        and not interceptor_suspends_index(state,index)), None)
    return impact


def expected_pc_hazard_conditions(state):
    impact=pending_pc_hazard_conditions(state)
    if impact is None:
        return None
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    return PcHazardConditionsProof(canonical_pc_bound_frame(state),impact.id)


@dataclass(frozen=True, slots=True)
class PcHazardConditionsProof:
    source: PcMeleeState
    stagger_id: str

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or self.source.pending or self.source.pending_wound is not None:
            raise ValueError('Hazard remaining Conditions must wait for the real Stagger price completion')
        _pending_impact(self.source, self.stagger_id)
        if any(type(p) is PcHazardConditionsProof and p.stagger_id == self.stagger_id for p in self.source.history):
            raise ValueError('Hazard remaining Conditions were already applied')

    @property
    def id(self): return self.stagger_id + ':remaining-conditions'
    @property
    def target_id(self): return _pending_impact(self.source, self.stagger_id).request.target_id


def hazard_tail_state(proof, injury):
    impact = _pending_impact(proof.source, proof.stagger_id)
    original, phase = hazard_stagger_origin(proof.source, impact.hazard_id)
    if Condition.STAGGERED in phase.deferred_conditions[1:]:
        raise ValueError('each further Hazard Staggered requires its own actual price; no flat tail replacement')
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if _confirmed_dead(proof.source,proof.target_id,injury):return injury
    from towr.rules.hazard_resolution import _apply_failure_conditions
    return _apply_failure_conditions(proof.id, injury, phase.deferred_conditions[1:],
        original.request.exposure.repeated_condition_replacements, original.request.exposure.rule_id,
        original.request.exposure.classification)[0]


def apply_pc_hazard_conditions(before, proof, updates):
    if not _same(proof, expected_pc_hazard_conditions(before)):
        raise ValueError('Hazard remaining Conditions replaced the actual completed price')
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.faith_morr_hazard_price_models import MorrHazardTailConditions
    from towr.domain.faith_morr_death_models import append_morr_mortality
    target = proof.target_id
    bank = list(updates.get('morr_protections', before.morr_protections))
    for index, ledger in enumerate(bank):
        if ledger.target_id == target and not ledger.dead:
            bank[index] = append_morr_mortality(ledger, MorrHazardTailConditions(proof, ledger.state))
    updates['morr_protections'] = tuple(bank)
    _put_injury(before, updates, target, hazard_tail_state(proof, pc_actor_injury(before, target)))

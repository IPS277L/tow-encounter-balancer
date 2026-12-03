"""C27 native lifetime view over actual Casting and combat-clock receipts.

No fake turn/action is issued to an absent caster. The former slot is observed
at a real round/turn boundary, including before the next actual actor starts
after a mid-round exclusion. Effects are derived, not mutable actor bonuses.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING

from towr.domain.magic_models import SpellDuration
from towr.domain.ongoing_spell_lifetime_models import OngoingSpellLifetimeOrigin
from towr.domain.turn_models import CombatRoundState, CombatRoundAdvanceRequest, CombatRoundAdvanceResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcTurnEndProof, PcIncapacitatedTurnEndProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_npc_exit_models import PcNpcExitProof
    from towr.domain.turn_models import CombatRoundAdvanceResult, CombatTurnStartResult


@dataclass(frozen=True, slots=True)
class PcSpellRoundAdvanceProof:
    """Retain the actual closing clock as well as the next round's clock."""
    request: CombatRoundAdvanceRequest
    result: CombatRoundAdvanceResult

    def __post_init__(self):
        if type(self.request) is not CombatRoundAdvanceRequest or type(self.result) is not CombatRoundAdvanceResult:
            raise TypeError('live spell clocks require the complete actual round-advance source')
        from towr.rules.turn_resolution import advance_combat_round
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        expected=advance_combat_round(self.request)
        if self.result!=expected:
            raise ValueError('spell round boundary changed its canonical clock transition')
        validate_pc_melee_source_types(self.result,expected)


@dataclass(frozen=True, slots=True)
class PcSpellLifetimeBoundary:
    history_index: int
    proof: PcTurnEndProof | PcIncapacitatedTurnEndProof | PcCompanionWaitProof | PcNpcExitProof | PcSpellRoundAdvanceProof | CombatRoundAdvanceResult | CombatTurnStartResult
    clock: CombatRoundState
    activation_order: tuple[str, ...]
    retained_slot: bool


@dataclass(frozen=True, slots=True)
class PcCastSpellLifetime:
    origin: OngoingSpellLifetimeOrigin
    creation_history_index: int
    boundaries: tuple[PcSpellLifetimeBoundary, ...]

    @property
    def future_turn_ends(self):
        return len(self.boundaries)

    @property
    def active_effects(self):
        count = self.future_turn_ends
        return tuple(effect for effect in self.origin.instance.execution.follow_ups
            if self.origin.instance.duration is not SpellDuration.POTENCY_TURNS or effect.potency > count)

    @property
    def expired_effect_ids(self):
        active = {effect.resolution_id for effect in self.active_effects}
        return tuple(effect.resolution_id for effect in self.origin.instance.execution.follow_ups
            if effect.resolution_id not in active)


def _retained_order(state, retained, clock):
    """C11's committed companion position remains immediately after its rider."""
    known = set(retained) | {actor.entity_id for actor in clock.participants}
    order = []
    for actor in (*state.source.player_activation_order, *state.source.enemy_activation_order):
        if actor in known:
            order.append(actor)
        order.extend(row.snapshot.state.actor_id for row in state.companions
            if row.rider_id == actor and row.snapshot.state.actor_id in known)
    if set(order) != known:
        raise ValueError('a new lifetime participant requires a committed activation position')
    return tuple(order)


def _clock_boundary(proof):
    from dataclasses import replace
    from towr.domain.pc_melee_result_models import PcTurnEndProof, PcIncapacitatedTurnEndProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.turn_models import CombatRoundAdvanceResult, CombatTurnStartResult
    from towr.domain.pc_npc_exit_models import PcNpcExitProof
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    if type(proof) in (PcTurnEndProof, PcIncapacitatedTurnEndProof, PcCompanionWaitProof,PcBeastTurnEndProof):
        return proof.result.state, proof.result.completed_turn.actor_id
    if type(proof) is CombatRoundAdvanceResult:
        return proof.state, None
    if type(proof) is PcNpcExitProof:
        before=proof.request.round_state
        return replace(before,active_turn=None,
            excluded_turn_entity_ids=(*before.excluded_turn_entity_ids,proof.request.actor_id)),proof.request.actor_id
    if type(proof) is CombatTurnStartResult:
        # Its real source clock precedes the new turn. This also bridges an
        # exclusion which happened after the previous actor's end receipt.
        return replace(proof.state, active_turn=None), None
    return None, None


def _clock_events(proof):
    if type(proof) is PcSpellRoundAdvanceProof:
        # An excluded final actor's former slot can lie immediately before this
        # advance, with no following real actor available in the old round.
        return ((proof.request.state,None),(proof.result.state,None))
    clock,actor=_clock_boundary(proof)
    return () if clock is None else ((clock,actor),)


def has_native_spell_lifetimes(state):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    return any(cast.ongoing_origin is not None for cast in completed_casting_proofs(state.history))


def pc_cast_spell_lifetimes(state):
    """Inspect committed sources against actual native clock events in order.

    Canonical admission/replay authenticates these exact journal proofs. This
    view accepts no caller-supplied round counter, expiry flag or ghost action.
    """
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    rows = []
    for index, proof in enumerate(state.history):
        casts=completed_casting_proofs((proof,))
        if not casts or casts[0].ongoing_origin is None:
            continue
        origin = casts[0].ongoing_origin
        if origin.instance.battle_id != state.source.id:
            raise ValueError('live spell lifetime belongs to a foreign battle')
        retained = origin.activation_order
        boundaries = []
        last_round = origin.creation_round
        if not origin.instance.execution.follow_ups:
            rows.append(PcCastSpellLifetime(origin,index,()))
            continue
        timeline=((event_index,state.history[event_index],clock,actor)
            for event_index in range(index+1,len(state.history))
            for clock,actor in _clock_events(state.history[event_index]))
        for event_index,event,clock,ended_actor in timeline:
            if clock.round_number <= last_round:
                continue
            retained = _retained_order(state, retained, clock)
            caster = origin.instance.caster_id
            if ended_actor == caster:
                reached = True
                former = False
            else:
                ids = {participant.entity_id for participant in clock.participants}
                absent = caster not in ids or caster in clock.excluded_turn_entity_ids
                eligible = tuple(actor for actor in retained
                    if actor == caster or actor in ids and actor not in clock.excluded_turn_entity_ids)
                before = eligible[:eligible.index(caster)]
                reached = (absent and caster not in clock.completed_turn_entity_ids
                    and clock.active_turn is None and clock.completed_turn_entity_ids == before)
                former = True
            if not reached:
                continue
            if clock.round_number != last_round + 1:
                raise ValueError('a native lifetime lost an actual intervening caster slot')
            boundaries.append(PcSpellLifetimeBoundary(event_index, event, clock, retained, former))
            last_round = clock.round_number
            if (origin.instance.duration is SpellDuration.POTENCY_TURNS
                    and all(effect.potency <= len(boundaries) for effect in origin.instance.execution.follow_ups)):
                break
        rows.append(PcCastSpellLifetime(origin, index, tuple(boundaries)))
    return tuple(rows)


def active_hammerhand_effect(state, actor_id):
    from towr.domain.pc_magic_source_models import PcSpellId
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    # Keep the common non-buff path cheap; no source or clock work is needed.
    if not any(proof.spell_id is PcSpellId.HAMMERHAND for proof in completed_casting_proofs(state.history)):
        return None
    effects = tuple(effect for row in pc_cast_spell_lifetimes(state)
        if row.origin.instance.preflight.definition.rule_id == 'RULE-SPELL:hammerhand'
        for effect in row.active_effects if effect.target_id == actor_id)
    if len(effects) > 1:
        # The automatic owner never recasts while its previous source is active.
        # This is not a general same-spell stacking interpretation.
        raise ValueError('multiple active Hammerhand sources require an explicit stacking decision')
    return effects[0] if effects else None

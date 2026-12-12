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
    caster_turns: int | None = None
    ended: bool = False
    accessible_actor_ids: tuple[str, ...] = ()
    environment_expired: bool = False

    @property
    def instance(self):
        return self.origin.instance

    @property
    def future_turn_ends(self):
        return len(self.boundaries)

    @property
    def active(self):
        if self.ended or self.environment_expired or self.caster_turns is not None and self.future_turn_ends >= self.caster_turns:
            return False
        if self.instance.duration is SpellDuration.POTENCY_TURNS:
            return any(effect.potency > self.future_turn_ends for effect in self.instance.execution.follow_ups)
        return True

    @property
    def active_effects(self):
        if not self.active:
            return ()
        count = self.future_turn_ends
        return tuple(effect for effect in self.origin.instance.execution.follow_ups
            if self.origin.instance.duration is not SpellDuration.POTENCY_TURNS or effect.potency > count)

    @property
    def expired_effect_ids(self):
        active = {effect.resolution_id for effect in self.active_effects}
        return tuple(effect.resolution_id for effect in self.origin.instance.execution.follow_ups
            if effect.resolution_id not in active)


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
    from towr.domain.pc_actor_models import pc_retained_activation_order
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_improvised_spell_models import PcPettySpell
    from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS
    from towr.domain.pc_ongoing_spell_models import _spell_ended_ids
    ended = _spell_ended_ids(state.source,state.history)
    scene = state.source.battlefield
    formal_access = {} if scene is None else {
        (row.caster_id, row.spell): row.accessible_actor_ids for row in scene.runtime_dispel_access}
    rows = []
    for index, proof in enumerate(state.history):
        casts=completed_casting_proofs((proof,))
        if not casts or casts[0].ongoing_origin is None:
            continue
        origin = casts[0].ongoing_origin
        spell = casts[0].spell_id
        caster_turns = spell.duration.caster_turns if type(spell) is PcPettySpell else None
        access = (spell.duration.accessible_actor_ids if type(spell) is PcPettySpell
            else formal_access.get((origin.instance.caster_id, spell), ()))
        if origin.instance.battle_id != state.source.id:
            raise ValueError('live spell lifetime belongs to a foreign battle')
        if spell in ENVIRONMENT_SPELLS:
            from towr.domain.pc_elemental_weather_models import environment_expired
            expired = environment_expired(state,spell,origin.creation_round)
            rows.append(PcCastSpellLifetime(origin,index,(),None,origin.instance.id in ended,access,
                environment_expired=expired))
            continue
        retained = origin.activation_order
        boundaries = []
        last_round = origin.creation_round
        if (not origin.instance.execution.follow_ups and caster_turns is None or
                origin.instance.duration is SpellDuration.BATTLE):
            rows.append(PcCastSpellLifetime(origin,index,(),caster_turns,origin.instance.id in ended,access))
            continue
        timeline=((event_index,state.history[event_index],clock,actor)
            for event_index in range(index+1,len(state.history))
            for clock,actor in _clock_events(state.history[event_index]))
        for event_index,event,clock,ended_actor in timeline:
            if clock.round_number <= last_round:
                continue
            retained = pc_retained_activation_order(state, clock, retained)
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
                    and all(effect.potency <= len(boundaries) for effect in origin.instance.execution.follow_ups)
                    or caster_turns is not None and len(boundaries) >= caster_turns):
                break
        rows.append(PcCastSpellLifetime(origin,index,tuple(boundaries),caster_turns,origin.instance.id in ended,access))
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


def refresh_petty_spell_conditions(state, updates):
    """Reconcile only Conditions owned by actual timed Petty spell sources."""
    spec = state.source.battlefield
    if spec is None or not any(spell.duration is not None for spell in spec.petty_spells):
        return
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    view = MorrPhysicalView(state,updates)
    timed = tuple(row for row in view.magic_modifiers if row.kind is PcMagicTaskKind.SPELL_CONDITION)
    if not timed:
        return
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_ailment_prayer_models import pc_ailment_independent_conditions
    from towr.domain.pc_prayer_condition_models import _put_receipt, pc_prayer_ongoing_conditions
    from towr.domain.pc_prayer_rally_models import _put_conditions
    from towr.domain.faith_morr_magic_models import MorrPettyConditionChange
    lifetimes = {effect.resolution_id: row for row in pc_cast_spell_lifetimes(view)
        for effect in row.origin.instance.execution.follow_ups}
    for modifier in timed:
        row = lifetimes[modifier.source_id]
        view = MorrPhysicalView(state,updates)
        injury = pc_actor_injury(view,modifier.target_id)
        if modifier.source_id not in row.expired_effect_ids:
            from towr.domain.pc_prayer_rally_models import _confirmed_dead
            if not injury.conditions.has(modifier.condition) and not _confirmed_dead(view,modifier.target_id,injury):
                updates.setdefault('morr_protections',view.morr_protections)
                _put_receipt(state,updates,MorrPettyConditionChange(row,modifier,injury,len(view.history),retaining=True))
            continue
        updates['magic_modifiers'] = tuple(source for source in view.magic_modifiers
            if source.source_id != modifier.source_id)
        retained = pc_ailment_independent_conditions(view,modifier.target_id) | pc_prayer_ongoing_conditions(view,modifier.target_id)
        if modifier.condition in retained or not injury.conditions.has(modifier.condition):
            continue
        if view.morr_protections:
            updates.setdefault('morr_protections',view.morr_protections)
            _put_receipt(state,updates,MorrPettyConditionChange(row,modifier,injury,len(view.history)))
        else:
            _put_conditions(state,updates,modifier.target_id,injury.conditions.without_condition(modifier.condition))

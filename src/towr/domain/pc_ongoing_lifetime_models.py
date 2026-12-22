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
    from towr.domain.pc_ongoing_spell_models import PcInitialOngoingSpell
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


def _caster_turn_boundaries(state, caster, retained, first_index, last_round, turn_limit):
    from towr.domain.pc_actor_models import pc_retained_activation_order

    boundaries = []
    for event_index in range(first_index, len(state.history)):
        event = state.history[event_index]
        for clock, ended_actor in _clock_events(event):
            if clock.round_number <= last_round:
                continue
            retained = pc_retained_activation_order(state, clock, retained)
            former = ended_actor != caster
            if former:
                ids = {participant.entity_id for participant in clock.participants}
                absent = caster not in ids or caster in clock.excluded_turn_entity_ids
                eligible = tuple(actor for actor in retained
                    if actor == caster or actor in ids and actor not in clock.excluded_turn_entity_ids)
                before = eligible[:eligible.index(caster)]
                if (not absent or caster in clock.completed_turn_entity_ids
                        or clock.active_turn is not None or clock.completed_turn_entity_ids != before):
                    continue
            if clock.round_number != last_round + 1:
                raise ValueError('a native lifetime lost an actual intervening caster slot')
            boundaries.append(PcSpellLifetimeBoundary(event_index, event, clock, retained, former))
            last_round = clock.round_number
            if turn_limit is not None and len(boundaries) >= turn_limit:
                return tuple(boundaries)
    return tuple(boundaries)


def active_initial_spell_effects(state, row: PcInitialOngoingSpell, *, ended_ids=None):
    """Use the declared elapsed time and the same own-turn boundaries as live casts."""
    from towr.domain.pc_ongoing_spell_models import _spell_ended_ids

    instance = row.instance
    ended = _spell_ended_ids(state.source,state.history) if ended_ids is None else ended_ids
    effects = instance.execution.follow_ups
    if not effects or instance.id in ended:
        return ()
    from towr.domain.pc_magic_source_models import PcSpellId
    if row.spell_id is PcSpellId.MORRS_APPARITION:
        from towr.domain.pc_apparition_models import apparition_effect_placements
        return tuple(effect for effect in effects if apparition_effect_placements(state,effect,instance.id,initial=row))
    if row.spell_id in (PcSpellId.FRIENDLY_FACE,PcSpellId.GLAMOUR):
        from towr.domain.pc_social_illusion_models import social_illusion_effect_placements
        return tuple(effect for effect in effects if social_illusion_effect_placements(state,row.spell_id,effect,initial=row))
    if row.spell_id is PcSpellId.SPECTRAL_STEED:
        from towr.domain.pc_spectral_steed_models import initial_spectral_expired
        return () if initial_spectral_expired(state,row) else effects
    if instance.duration is SpellDuration.OTHER:
        from towr.domain.pc_elemental_weather_models import environment_expired
        return () if environment_expired(state,row.spell_id,creation_round=0) else effects
    if row.remaining_days is not None:
        elapsed = instance.preflight.source.base_potency - row.remaining_days + elapsed_spell_days(state,0)
        return tuple(effect for effect in effects if effect.potency > elapsed)
    if row.remaining_turns is None:
        return effects
    elapsed_before_battle = instance.preflight.source.base_potency - row.remaining_turns
    turn_limit = max(effect.potency for effect in effects) - elapsed_before_battle
    if turn_limit <= 0:
        return ()
    original_roster = (*state.source.player_activation_order, *state.source.enemy_activation_order)
    boundaries = _caster_turn_boundaries(state, instance.caster_id, original_roster, 0, 0, turn_limit)
    elapsed = elapsed_before_battle + len(boundaries)
    return tuple(effect for effect in effects if effect.potency > elapsed)


def active_initial_spell_sources(state, spell) -> tuple[PcInitialOngoingSpell, ...]:
    from towr.domain.pc_magic_source_models import pc_spell_definition

    rule_id = pc_spell_definition(spell).rule_id
    return tuple(row for row in state.source.ongoing_spells
        if row.instance.preflight.definition.rule_id == rule_id and active_initial_spell_effects(state,row))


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
    return (any(row.remaining_turns is not None or row.remaining_days is not None for row in state.source.ongoing_spells)
        or any(cast.ongoing_origin is not None for cast in completed_casting_proofs(state.history)))


def pc_cast_spell_lifetimes(state):
    """Inspect committed sources against actual native clock events in order.

    Canonical admission/replay authenticates these exact journal proofs. This
    view accepts no caller-supplied round counter, expiry flag or ghost action.
    """
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
    from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS, PcSpellId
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
        caster_turns = spell.duration.caster_turns if type(spell) is PcImprovisedSpell else None
        access = (spell.duration.accessible_actor_ids if type(spell) is PcImprovisedSpell
            else formal_access.get((origin.instance.caster_id, spell), ()))
        from towr.domain.pc_social_illusion_models import FACE, friendly_face_dispel_access
        if spell is FACE:
            access = friendly_face_dispel_access(state,origin.instance.id)
        if spell is PcSpellId.BILOCATION and access:
            from towr.domain.pc_bilocation_combat import PcBilocationRevealProof
            if any(type(event) is PcBilocationRevealProof
                    and event.impact.target.effect.source_cast_id + ':ongoing' == origin.instance.id
                    for event in state.history):
                access = ()
        if origin.instance.battle_id != state.source.id:
            raise ValueError('live spell lifetime belongs to a foreign battle')
        if spell in (PcSpellId.RAISE_THE_DEAD, PcSpellId.INVIGORATING_VITAE):
            days = elapsed_spell_days(state, origin.creation_round)
            expired = all(effect.potency <= days for effect in origin.instance.execution.follow_ups)
            rows.append(PcCastSpellLifetime(origin,index,(),None,origin.instance.id in ended,access,
                environment_expired=expired))
            continue
        if spell is PcSpellId.SPECTRAL_STEED:
            from towr.domain.pc_elemental_weather_models import EnvironmentMoment
            replaced = any(cast.spell_id is spell and cast.actor_id == origin.instance.caster_id
                for cast in completed_casting_proofs(state.history[index+1:]))
            expired = replaced or any(event.moment is EnvironmentMoment.SUNRISE
                and origin.creation_round < event.round_number <= state.round_state.round_number
                for event in scene.environment_boundaries)
            rows.append(PcCastSpellLifetime(origin,index,(),None,origin.instance.id in ended,access,
                environment_expired=expired))
            continue
        if spell is PcSpellId.DEVOLVE:
            from towr.domain.pc_elemental_weather_models import EnvironmentMoment,moon_boundary_reached
            expired=moon_boundary_reached(state,origin.creation_round,EnvironmentMoment.SUNRISE)
            rows.append(PcCastSpellLifetime(origin,index,(),None,origin.instance.id in ended,access,
                environment_expired=expired))
            continue
        if spell in ENVIRONMENT_SPELLS:
            from towr.domain.pc_elemental_weather_models import environment_expired
            expired = environment_expired(state,spell,origin.creation_round)
            rows.append(PcCastSpellLifetime(origin,index,(),None,origin.instance.id in ended,access,
                environment_expired=expired))
            continue
        if spell is PcSpellId.MORRS_APPARITION:
            from towr.domain.pc_apparition_models import apparition_effect_placements
            expired = not any(apparition_effect_placements(state,effect,origin.instance.id,creation_index=index)
                for effect in origin.instance.execution.follow_ups)
            rows.append(PcCastSpellLifetime(origin,index,(),None,origin.instance.id in ended,access,
                environment_expired=expired))
            continue
        if spell in (PcSpellId.FRIENDLY_FACE,PcSpellId.GLAMOUR):
            from towr.domain.pc_social_illusion_models import social_illusion_effect_placements
            expired = not any(social_illusion_effect_placements(state,spell,effect,creation_index=index)
                for effect in origin.instance.execution.follow_ups)
            rows.append(PcCastSpellLifetime(origin,index,(),None,origin.instance.id in ended,access,
                environment_expired=expired))
            continue
        if (not origin.instance.execution.follow_ups and caster_turns is None or
                origin.instance.duration in (SpellDuration.BATTLE,SpellDuration.PERMANENT)):
            rows.append(PcCastSpellLifetime(origin,index,(),caster_turns,origin.instance.id in ended,access))
            continue
        turn_limit = caster_turns
        if origin.instance.duration is SpellDuration.POTENCY_TURNS:
            potency = max((effect.potency for effect in origin.instance.execution.follow_ups), default=1)
            turn_limit = potency if caster_turns is None else min(potency, caster_turns)
        boundaries = _caster_turn_boundaries(state, origin.instance.caster_id, origin.activation_order,
            index + 1, origin.creation_round, turn_limit)
        rows.append(PcCastSpellLifetime(origin,index,boundaries,caster_turns,origin.instance.id in ended,access))
    return tuple(rows)


def active_hammerhand_effect(state, actor_id):
    from towr.domain.pc_formal_buff_models import active_formal_effects
    from towr.domain.pc_magic_source_models import PcSpellId
    return max(active_formal_effects(state,PcSpellId.HAMMERHAND,actor_id),
        key=lambda effect: effect.potency, default=None)


def refresh_petty_spell_conditions(state, updates):
    """Reconcile Conditions owned by actual timed spell sources."""
    if state.source.battlefield is None:
        return
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.condition_models import Condition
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
        row = lifetimes.get(modifier.lifetime_effect_id)
        if row is None:
            raise ValueError('timed magic condition lost its actual spell lifetime')
        view = MorrPhysicalView(state,updates)
        injury = pc_actor_injury(view,modifier.target_id)
        if modifier.lifetime_effect_id not in row.expired_effect_ids:
            from towr.domain.pc_prayer_rally_models import _confirmed_dead
            if not injury.conditions.has(modifier.condition) and not _confirmed_dead(view,modifier.target_id,injury):
                updates.setdefault('morr_protections',view.morr_protections)
                _put_receipt(state,updates,MorrPettyConditionChange(row,modifier,injury,len(view.history),retaining=True))
            continue
        updates['magic_modifiers'] = tuple(source for source in view.magic_modifiers
            if source.source_id != modifier.source_id)
        view = MorrPhysicalView(state,updates)
        from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
        retained = (pc_ailment_independent_conditions(view,modifier.target_id)
            | pc_prayer_ongoing_conditions(view,modifier.target_id)
            | pc_ailment_conditions(view,modifier.target_id))
        if modifier.condition is Condition.DISTRACTED:
            from towr.domain.pc_cooler_heads_models import _persistent_condition
            from towr.domain.pc_distraction_models import active_distract_source
            from towr.domain.pc_troll_stupidity_models import active_stupidity
            if (_persistent_condition(view,modifier.target_id,injury)
                    or active_distract_source(view,modifier.target_id) is not None
                    or any(row.actor_id==modifier.target_id for row in view.npc_distractions)
                    or active_stupidity(view,modifier.target_id)):
                continue
        if modifier.condition in retained or not injury.conditions.has(modifier.condition):
            continue
        if view.morr_protections:
            updates.setdefault('morr_protections',view.morr_protections)
            _put_receipt(state,updates,MorrPettyConditionChange(row,modifier,injury,len(view.history)))
        else:
            _put_conditions(state,updates,modifier.target_id,injury.conditions.without_condition(modifier.condition))


def elapsed_spell_days(state, start_round):
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    return len({row.round_number for row in state.source.battlefield.environment_boundaries
        if start_round < row.round_number <= state.round_state.round_number
        and row.moment in (EnvironmentMoment.DAWN, EnvironmentMoment.SUNRISE)})

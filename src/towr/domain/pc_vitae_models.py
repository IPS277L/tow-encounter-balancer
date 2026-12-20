"""Consume an actual vial of Invigorating Vitae through standard Recover."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.corruption_models import ChaosExposure
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.pc_necromancy_item_models import VITAE, PcLiveNecromancyItem, live_necromancy_items
from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverActionExecutionResult
from towr.domain.turn_models import CombatActionKind
from towr.domain.weapon_inventory_models import WeaponGrip


@dataclass(frozen=True, slots=True)
class PcVitaeProof:
    item: PcLiveNecromancyItem
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    injury: CharacterInjuryState | ProfileInjuryState
    hand: WeaponGrip
    exposure: ChaosExposure | None
    before: CharacterInjuryState | ProfileInjuryState

    @property
    def id(self):
        return self.request.id


def _vial(state, item):
    return next(row for row in state.source.battlefield.blood_vials if row.id == item.item_id)


def _vitae_injury(state, actor, injury):
    from towr.domain.injury_models import WoundConditionEffect
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources, retire_scarab_hit_conditions
    from towr.domain.pc_condition_recover_models import _profile_wound_retains_drained
    from towr.domain.pc_staunch_models import _character_staunch

    independent = _independent_conditions(state, actor, include_hit_sources=False)
    hits = (state.participant(actor).hit_condition_sources if actor in state.source.pc_activation_order
        else active_hit_condition_sources(state, {actor}))
    independent |= frozenset(source.condition for source in retire_scarab_hit_conditions(hits, actor))
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_medical_models import medical_suppressions
        for wound in injury.wounds:
            if not wound.treated and not wound.healed and wound.effect_resolved and wound.table_total < 24:
                injury = _character_staunch(injury, wound.sequence, False, independent)
        independent |= frozenset(effect.condition for effect in injury.active_wound_effects
            if type(effect) is WoundConditionEffect)
        independent |= frozenset(effect.condition for record in medical_suppressions(state).suppressions
            if record.target_id == actor for effect in record.suppressed_effects
            if type(effect) is WoundConditionEffect and not injury.wounds[effect.wound_sequence - 1].healed)
    elif _profile_wound_retains_drained(state, actor, injury):
        independent |= {Condition.DRAINED}
    conditions = injury.conditions
    for condition in (Condition.DRAINED, Condition.BURDENED):
        if condition not in independent:
            conditions = conditions.without_condition(condition)
    return replace(injury, conditions=conditions)


def selected_vitae(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.blood_vials or turn is None or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    if turn.action_slots and (turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_apparition_models import apparition_fleeing
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_magic_actor_models import actor_magic_hand
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    from towr.domain.pc_short_opening_models import pc_has_close_enemy

    actor = turn.actor_id
    if (actor not in pc_active_actor_ids(state) or apparition_fleeing(state, actor)
            or not returned_body_allows_actions(state, actor)):
        return None
    injury = pc_actor_injury(state, actor)
    conditions = injury.conditions
    if conditions.has(Condition.DEFENCELESS):
        return None
    occupied, valour = recover_enemy_zone_source(state, actor, conditions, pc_has_close_enemy(state, actor))
    if conditions.has(Condition.BROKEN) and occupied and valour is None:
        return None
    for item in live_necromancy_items(state, VITAE):
        if item.caster_id != actor:
            continue
        vial = _vial(state, item)
        if vial.caster_species == vial.donor_species and actor_magic_hand(state, actor) is not None:
            if _vitae_injury(state, actor, injury) != injury:
                return item
    return None


def build_vitae(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover, pc_recover_removable
    from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_magic_actor_models import actor_magic_hand, actor_magic_state
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.recover_models import (
        RecoverConditionTarget, RecoverMode, RecoverObjectInteractionFollowUp, RecoverStandardChoice,
    )

    item = selected_vitae(state)
    turn = state.round_state.active_turn
    if item is None or not turn.action_slots:
        raise ValueError('Invigorating Vitae requires its actual unused Recover slot and usable vial')
    actor = item.caster_id
    before = pc_actor_injury(state, actor)
    conditions = before.conditions

    def target(condition):
        if not conditions.has(condition):
            return None
        if type(before) is CharacterInjuryState and not pc_recover_removable(
                pc_actor_character_body(state, actor), condition, state=state):
            return None
        return RecoverConditionTarget(actor, conditions, None)

    identifier = pc_melee_action_id(state, actor) + ':invigorating-vitae'
    choice = RecoverStandardChoice(actor_magic_state(state, actor),
        staggered_target=target(Condition.STAGGERED),
        prone_target=dwellers_prone_target(state, target(Condition.PRONE)),
        object_interaction=RecoverObjectInteractionFollowUp(identifier + ':drink', actor, item.item_id, True))
    occupied, valour = recover_enemy_zone_source(state, actor, conditions, pc_has_close_enemy(state, actor))
    request = RecoverActionExecutionRequest(identifier, state.round_state, actor, conditions, occupied, 1,
        RecoverMode.STANDARD, choice, valour=valour)
    result = expected_pc_standard_recover(request)
    hand = WeaponGrip(actor_magic_hand(state, actor).value)
    recovered = battlefield_recovered_injury(before, result)
    hand_price = pc_injury_after_hand_use(state, actor, CombatActionKind.RECOVER, (hand,))
    if type(before) is CharacterInjuryState:
        from towr.domain.pc_heavy_wound_models import add_critical, restriction_sources
        from towr.domain.injury_models import WoundRestriction
        effects = tuple(effect for effect in hand_price.active_wound_effects if effect not in before.active_wound_effects)
        if effects:
            recovered = replace(recovered, active_wound_effects=(*recovered.active_wound_effects, *effects),
                conditions=recovered.conditions.with_condition(Condition.CRITICALLY_INJURED))
        if choice.prone_target is not None:
            recovered = add_critical(recovered, restriction_sources(before, WoundRestriction.REMOVING_PRONE_CAUSES_CRITICAL))
    injury = _vitae_injury(state, actor, recovered)
    degree = _vial(state, item).corruption_degree
    exposure = None if degree is None else ChaosExposure(identifier, degree)
    return PcVitaeProof(item, request, result, injury, hand, exposure, before)


def project_vitae(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_actor_models import actor_magic_update
    from towr.domain.pc_magic_models import consume_magic_modifiers

    _same(proof, build_vitae(state), 'Invigorating Vitae changed its vial, Recover or injury outcome')
    actor = proof.item.caster_id
    updates = dict(round_state=proof.result.round_state,
        magic_modifiers=consume_magic_modifiers(state.magic_modifiers, proof))
    updates.update(actor_magic_update(state, actor, proof.result.resolution.magic_state, prior_updates=updates))
    _put_injury(state, updates, actor, proof.injury)
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_hit_condition_models import retire_scarab_hit_conditions
        updates['party'] = tuple(replace(member,
            hit_condition_sources=retire_scarab_hit_conditions(member.hit_condition_sources, actor))
            if member.actor_id == actor else member for member in updates['party'])
    return updates


def vitae_exposures(state, actor):
    return tuple(proof.exposure for proof in state.history if type(proof) is PcVitaeProof
        and proof.item.caster_id == actor and proof.exposure is not None)


@dataclass(frozen=True, slots=True)
class MorrVitaeTreatment:
    source: object
    proof: PcVitaeProof

    def __post_init__(self):
        from towr.domain._pc_projection_common import _same
        from towr.domain.pc_melee_result_models import PcMeleeState

        if type(self.source) is not PcMeleeState or type(self.proof) is not PcVitaeProof:
            raise TypeError('protected Vitae treatment requires its actual preceding frame and paid vial')
        _same(self.proof, build_vitae(self.source), 'protected Vitae treatment changed its wound outcome')

    @property
    def target_id(self):
        return self.proof.item.caster_id

    @property
    def battle_id(self):
        return self.source.source.id

    @property
    def source_id(self):
        return self.proof.id

    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source, self.target_id)

    @property
    def state(self):
        return self.proof.injury

    @property
    def wound_sequence(self):
        return None  # Treatment does not heal a wound or clear a fatal cause.

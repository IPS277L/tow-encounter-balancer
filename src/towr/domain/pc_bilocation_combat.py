"""Source-bound Bilocation transitions in the common combat journal."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.bilocation_impact_models import BilocationImpactReveal, BilocationImpactTarget
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_undead_prayer_models import PortalCrossingResult
from towr.domain.magic_models import WizardMagicState
from towr.domain.pc_bilocation_models import (
    BilocationBody, PcBilocationBodies, apply_bilocation_effect, bilocation_declaration,
)

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.pc_magic_models import PcMagicModifier
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.recover_models import RecoverConditionTarget
    from towr.domain.turn_models import CombatActionDeclaration


@dataclass(frozen=True, slots=True)
class PcBilocationAppearance:
    cast_id: str
    before: PcBattlefieldState
    after: PcBattlefieldState
    bodies: PcBilocationBodies
    initial_timed_conditions: tuple[PcMagicModifier, ...] = ()
    falling_body: BilocationImpactTarget | None = None


@dataclass(frozen=True, slots=True)
class PcBilocationFocus:
    cast_id: str
    turn_actor_id: str
    round_number: int
    before: PcBattlefieldState
    after: PcBattlefieldState
    body: BilocationBody
    parked_conditions: ConditionState
    parked_magic: WizardMagicState
    parked_modifiers: tuple[PcMagicModifier, ...]


@dataclass(frozen=True, slots=True)
class PcBilocationRevealProof:
    impact: BilocationImpactReveal
    before: PcBattlefieldState
    after: PcBattlefieldState


@dataclass(frozen=True, slots=True)
class PcBilocationEnd:
    cast_id: str
    before: PcBattlefieldState
    after: PcBattlefieldState
    survivor: BilocationImpactTarget


@dataclass(frozen=True, slots=True)
class PcBilocationChannelStart:
    focus: PcBilocationFocus
    test_available: bool

    @property
    def cast_id(self):
        return self.focus.cast_id


@dataclass(frozen=True, slots=True)
class PcBilocationChannelEnd:
    cast_id: str
    round_number: int
    focus: PcBilocationFocus | None


BILOCATION_PROOFS = (PcBilocationAppearance, PcBilocationFocus, PcBilocationRevealProof, PcBilocationEnd,
    PcBilocationChannelStart, PcBilocationChannelEnd)


def _fact(state, actor):
    return bilocation_declaration(state.source.battlefield, actor)


def bilocation_available(state, actor):
    fact = _fact(state, actor)
    if fact is None or state.battlefield is None:
        return False
    ended = {proof.cast_id for proof in state.history if type(proof) is PcBilocationEnd}
    if any(type(proof) is PcBilocationAppearance and proof.bodies.source.caster_id == actor
            and proof.cast_id not in ended for proof in state.history):
        return False
    first = state.battlefield.spatial.placement_for(actor)
    graph = state.battlefield.spatial.graph
    return first.zone_id == fact.second_zone_id or graph.are_adjacent(first.zone_id, fact.second_zone_id)


def _bilocation_appearance(state, effect):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_actor_models import actor_magic_state

    actor = effect.target_id
    field, bodies = apply_bilocation_effect(state.battlefield, _fact(state, actor), effect,
        pc_actor_injury(state, actor).conditions, actor_magic_state(state, actor))
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    timed = tuple(row for row in state.magic_modifiers
        if row.target_id == actor and row.kind is PcMagicTaskKind.SPELL_CONDITION)
    from towr.domain.pc_carpet_models import bilocation_carpet_falling_body
    falling=bilocation_carpet_falling_body(state,field,bodies)
    return PcBilocationAppearance(effect.source_cast_id, state.battlefield, field, bodies,timed,falling)


def expected_bilocation_appearance(state):
    if state.source.battlefield is None or not state.source.battlefield.bilocations:
        return None
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition

    from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
    from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof
    from towr.domain.pc_npc_grudge_models import PcNpcGrudgeEncounterProof
    if not state.history or type(state.history[-1]) in (PcRanaldLuckPreludeProof, PcBilocationAppearance,
            PcTrollStupidityProof,PcNpcGrudgeEncounterProof):
        opened = {row.cast_id for row in state.history if type(row) is PcBilocationAppearance}
        definition = pc_spell_definition(PcSpellId.BILOCATION)
        for row in state.source.ongoing_spells:
            instance = row.instance
            if instance.preflight.definition == definition and instance.preflight.source.resolution_id not in opened:
                if instance.execution.follow_ups:
                    effect, = instance.execution.follow_ups
                    return _bilocation_appearance(state,effect)
    cast = next(iter(completed_casting_proofs(state.history[-1:])), None)
    if cast is None or cast.spell_id is not PcSpellId.BILOCATION or not cast.targets.follow_ups:
        return None
    effect, = cast.targets.follow_ups
    return _bilocation_appearance(state,effect)


def _live_bilocators(state):
    if state.source.battlefield is None or not state.source.battlefield.bilocations:
        return ()
    appearances = {}
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    for row in state.history:
        if type(row) is PcBilocationAppearance:
            appearances[row.cast_id] = (row, None)
        elif type(row) is PcBilocationFocus:
            if row.cast_id not in appearances:
                raise ValueError('Bilocation focus has no live appearance')
            appearance, _ = appearances[row.cast_id]
            appearances[row.cast_id] = (appearance, row)
        elif type(row) is PcBilocationRevealProof:
            if appearances.pop(row.impact.target.effect.source_cast_id,None) is None:
                raise ValueError('Bilocation revelation must follow one live appearance')
        elif type(row) is PcBilocationEnd:
            if appearances.pop(row.cast_id,None) is None:
                raise ValueError('Bilocation ending must follow one live appearance')
        elif type(row) is PcFascinatingRiftClose and row.parked_bilocation_id is not None:
            cast_id = next(cast for cast, (appearance, _) in appearances.items()
                if appearance.bodies.source.caster_id == row.entrant_id)
            del appearances[cast_id]
        elif type(row) in (PcBilocationChannelStart, PcBilocationChannelEnd) and row.focus is not None:
            appearance, _ = appearances[row.cast_id]
            appearances[row.cast_id] = (appearance, row.focus)
    return tuple(appearances.values())


def _swap_body_positions(field, caster, parked):
    spatial = field.spatial
    def swapped(actor):
        if actor == caster:
            return parked
        if actor == parked:
            return caster
        return actor

    return replace(field, spatial=replace(spatial,
        placements=tuple(replace(row, entity_id=swapped(row.entity_id)) if row.entity_id in (caster, parked)
            else row for row in spatial.placements),
        free_move_used_entity_ids=tuple(map(swapped, spatial.free_move_used_entity_ids)),
        gave_ground_entity_ids=tuple(map(swapped, spatial.gave_ground_entity_ids)),
        difficult_terrain_tested_entity_ids=tuple(map(swapped, spatial.difficult_terrain_tested_entity_ids))),
        close_pairs=tuple((swapped(a), swapped(b)) for a, b in field.close_pairs),
        dry_water_positions=tuple((swapped(actor),zone) for actor,zone in field.dry_water_positions))


def _focused_label(focus):
    return BilocationBody.FIRST if focus is None else focus.body


def _parked_conditions(appearance, focus):
    return appearance.bodies.second.conditions if focus is None else focus.parked_conditions


def _parked_magic(appearance, focus):
    return appearance.bodies.casting.second if focus is None else focus.parked_magic


def _parked_modifiers(appearance, focus):
    return appearance.initial_timed_conditions if focus is None else focus.parked_modifiers


def _parked_condition_sources(state, appearance, focus):
    conditions = _parked_conditions(appearance,focus)
    modifiers = _parked_modifiers(appearance,focus)
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    timed = tuple(row for row in modifiers if row.kind is PcMagicTaskKind.SPELL_CONDITION)
    expired = set()
    if timed:
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        expired = {effect_id for lifetime in pc_cast_spell_lifetimes(state)
            for effect_id in lifetime.expired_effect_ids}
    retired = {row.condition for row in timed if row.source_id in expired}
    caster = appearance.bodies.source.caster_id
    parked = appearance.bodies.second.placement.entity_id
    body = _body_targets(appearance,focus)[parked]
    from towr.domain.pc_initial_material_models import PcInitialCombustion
    from towr.domain.pc_apparition_models import PcInitialApparitionAppearance
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing, ageing_history
    from towr.domain.pc_medical_models import PcMedicalTreatmentApplicationProof, PcMedicalSuppressionProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_staunch_models import PcStaunchWound
    from towr.domain.pc_npc_necromancy_models import PcNecromancyHeal
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_smash_models import PcSmashEffect
    from towr.domain.pc_rust_models import destroyed_rust_object, RustObjectKind
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    initial_conditions = None
    from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect
    for raw in reversed(state.history):
        row=pc_melee_proof_event(raw)
        if row is (appearance if focus is None else focus) or (
                focus is not None and type(row) in (PcBilocationChannelStart,PcBilocationChannelEnd) and row.focus is focus):
            break
        if initial_conditions is None and type(row) is PcInitialCombustion and row.task.bilocation_target == body:
            initial_conditions = row.result.state
        if initial_conditions is None and type(row) is PcInitialAgeing and row.task.bilocation_target == body:
            initial_conditions = row.result.application.state
        if initial_conditions is None and type(row) is PcInitialApparitionAppearance:
            result = next((result for target,result in row.falls if target == body),None)
            if result is not None:
                initial_conditions = result.state
        if initial_conditions is None and type(row) is PcCoolerHeadsActionProof:
            effect=next((effect for effect in row.effects if effect.target.body==body),None)
            if effect is not None:initial_conditions=effect.injury.conditions
        if initial_conditions is None and type(row) is PcTrollStupidityProof and row.body==body:
            initial_conditions=row.result.state.conditions
        if initial_conditions is None and type(row) is PcNpcDistractionExpiredProof and row.body==body:
            initial_conditions=row.injury.conditions
        if type(row) is PcMedicalTreatmentApplicationProof and row.result.target_id == caster:
            retired.update(effect.condition for effect in row.result.removed_effects if type(effect) is WoundConditionEffect)
        if type(row) is PcMedicalSuppressionProof and row.result.suppression is not None:
            suppression = row.result.suppression
            if suppression.target_id == caster:
                retired.update(effect.condition for effect in suppression.suppressed_effects if type(effect) is WoundConditionEffect)
        if type(row) is PcMagicEffectProof and type(row.result) in (PcStaunchWound,PcNecromancyHeal) and row.result.target_id == caster:
            treatment = row.result
            if type(treatment.before) is CharacterInjuryState:
                retired.update(effect.condition for effect in treatment.before.active_wound_effects
                    if type(effect) is WoundConditionEffect and effect not in treatment.state.active_wound_effects)
            elif treatment.profile_drained_before and not treatment.profile_drained_after:
                retired.add(Condition.DRAINED)
        if type(row) is PcVitaeProof and row.item.caster_id == caster and type(row.before) is CharacterInjuryState:
            retired.update(effect.condition for effect in row.before.active_wound_effects
                if type(effect) is WoundConditionEffect and effect not in row.injury.active_wound_effects)
        if type(row) is PcMagicEffectProof and type(row.result) is PcSmashEffect and row.result.target.owner_id == caster:
            retired.add(Condition.BURDENED)
        if (rusted := destroyed_rust_object(state.source,row)) is not None and rusted.owner_id == caster:
            if rusted.kind in (RustObjectKind.WEAPON,RustObjectKind.BODY_ARMOUR):
                retired.add(Condition.BURDENED)
    if initial_conditions is not None:
        conditions = initial_conditions
    if conditions.has(Condition.DRAINED):
        from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
        if any(type(row) is PcOngoingBattleEndProof for row in state.history):
            aged = ageing_history(state,caster,body=body)
            if aged and not aged[-1].permanent:
                retired.add(Condition.DRAINED)
    if state.faith_actors and conditions.has(Condition.DRAINED):
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        body_id = portal_physical_body_id(state,caster,body=body)
        portal = pc_portal_histories(state)
        if (any(event.request.id+':portal-drained' in history.removed_source_ids
                and event.request.physical_actor_id == body_id for history in portal for event in history.events
                if type(event) is PortalCrossingResult)
                and not any(cause.crossing.request.physical_actor_id == body_id
                    for history in portal for cause in history.drained_causes)):
            retired.add(Condition.DRAINED)
    # Strength Enhancement changes the single physical inventory allowance of
    # both bodies, including the body whose ordinary Conditions are parked.
    from towr.domain.pc_potion_models import PcPotionRecoverProof, pc_effective_definition
    from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof, npc_potion_bonus
    pc_owner = caster in state.source.pc_activation_order
    if any((type(row) is PcPotionRecoverProof and row.actor_id == caster
                and 'strength' not in row.before.enhancements and 'strength' in row.after.enhancements)
            or (type(row) is PcNpcPotionRecoverProof and row.actor_id == caster
                and row.item.characteristic == 'strength') for row in state.history):
        from towr.domain.pc_actor_models import pc_actor_inventory
        from towr.domain.pc_armour_models import actor_armour
        from towr.domain.armour_models import armour_burden_sources
        from towr.domain.weapon_inventory_models import carrying_burden_rule_ids
        from towr.domain.talent_actor_models import actor_acquired_talents
        if pc_owner:
            strength = state.source.participant(caster).pc.strength
            active = pc_effective_definition(state,caster).strength > strength
        else:
            from towr.domain.pc_npc_source_registry import pc_npc_creature_source
            from towr.domain.faith_creature_source_models import FullCreatureSource
            source = pc_npc_creature_source(state,caster)
            strength = source.characteristics.strength if type(source) is FullCreatureSource else source.strength
            active = bool(npc_potion_bonus(state,caster,'strength'))
        armour = actor_armour(state,caster)
        inventory = pc_actor_inventory(state,caster)
        talents = actor_acquired_talents(state,caster)
        def burden(value):
            return ((armour is not None and bool(armour_burden_sources(armour,value)))
                or (inventory is not None and bool(carrying_burden_rule_ids(inventory,value,talents=talents))))
        if burden(strength):
            if active and not burden(strength+1):
                retired.add(Condition.BURDENED)
            elif not active:
                conditions = conditions.with_condition(Condition.BURDENED)
    if not retired:
        return conditions,modifiers
    modifiers = tuple(row for row in modifiers if row.source_id not in expired)
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions, pc_ailment_independent_conditions
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_actor_models import pc_actor_injury
    prior = tuple(row for row in state.magic_modifiers if row.target_id != caster)
    changes = {'magic_modifiers':(*prior,*modifiers)}
    injury = pc_actor_injury(state,caster)
    _put_injury(state,changes,caster,replace(injury,conditions=conditions))
    view = MorrPhysicalView(state,changes)
    retained = pc_ailment_independent_conditions(view,caster,body=body) | pc_ailment_conditions(view,caster)
    if type(injury) is CharacterInjuryState:
        retained |= frozenset(effect.condition for effect in injury.active_wound_effects
            if type(effect) is WoundConditionEffect)
    for condition in retired - retained:
        conditions = conditions.without_condition(condition)
    return conditions,modifiers


def _focus_proof(state, appearance, actor, wanted):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    caster = appearance.bodies.source.caster_id
    parked = appearance.bodies.second.placement.entity_id
    field = state.battlefield
    return PcBilocationFocus(appearance.cast_id, actor, state.round_state.round_number, field,
        _swap_body_positions(field, caster, parked), wanted,
        pc_actor_injury(state, caster).conditions,
        replace(actor_magic_state(state, caster), miscast_dice=0),
        tuple(modifier for modifier in state.magic_modifiers
            if modifier.target_id == caster and modifier.kind is not PcMagicTaskKind.FELLOWSHIP_GRIM))


def expected_bilocation_focus(state):
    pairs = _live_bilocators(state)
    if not pairs:
        return None
    turn = state.round_state.active_turn
    if (turn is None or turn.action_slots or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None or not state.history):
        return None
    from towr.domain.turn_models import CombatTurnStartResult
    if type(state.history[-1]) not in (CombatTurnStartResult, PcBilocationFocus):
        return None
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    actor = turn.actor_id
    if active_bilocation_channel(state) is not None:
        return None
    round_number = state.round_state.round_number
    field = state.battlefield
    for appearance, focus in pairs:
        if focus is not None and (focus.turn_actor_id, focus.round_number) == (actor, round_number):
            continue
        caster = appearance.bodies.source.caster_id
        parked = appearance.bodies.second.placement.entity_id
        current = _focused_label(focus)
        if actor == caster:
            wanted = appearance.bodies.source.physical_body_for(round_number)
        elif pc_actor_side(state, actor) is pc_actor_side(state, caster):
            continue
        else:
            from towr.domain.pc_hail_arrow_models import declared_hail_target_body
            declared = declared_hail_target_body(state,actor,caster)
            if declared is not None:
                if declared is not current:
                    return _focus_proof(state,appearance,actor,declared)
                continue
            ranks = tuple(RangedWeaponRange)
            a = ranks.index(battlefield_range(field, actor, caster))
            b = ranks.index(battlefield_range(field, actor, parked))
            alternative = _focus_proof(state,appearance,actor,current.other)
            changes = dict(_focus_updates(state,alternative,appearance,focus),history=(*state.history,alternative))
            _refresh_body_resilience(state,changes,caster,changes['history'])
            alternate_view = MorrPhysicalView(state,changes)
            physical_now = pc_battlefield_attack_available(state,actor,caster)
            physical_other = pc_battlefield_attack_available(alternate_view,actor,caster)
            from towr.domain.pc_short_size_hiding import hidden_from_short_size
            current_rank = (not physical_now,hidden_from_short_size(state,caster,actor),a,current is BilocationBody.SECOND)
            other_rank = (not physical_other,hidden_from_short_size(alternate_view,caster,actor),b,current is BilocationBody.FIRST)
            if other_rank < current_rank:
                return alternative
            wanted = current
        if wanted is not None and wanted is not current:
            return _focus_proof(state,appearance,actor,wanted)
    return None


def bilocation_body_targets(state, actor):
    """Map the current field’s two placements to the immutable body IDs."""
    for appearance, focus in _live_bilocators(state):
        if appearance.bodies.source.caster_id == actor:
            return _body_targets(appearance,focus)
    return {}


def initial_bilocation_target(state, actor, body):
    if body is None:
        return None
    targets = bilocation_body_targets(state,actor)
    return next(target for target in targets.values()
        if (target.body_id == actor) == (body is BilocationBody.FIRST))


def _body_targets(appearance, focus):
    caster = appearance.bodies.source.caster_id
    parked = appearance.bodies.second.placement.entity_id
    first = BilocationImpactTarget(appearance.bodies.effect,caster)
    second = BilocationImpactTarget(appearance.bodies.effect,parked)
    if _focused_label(focus) is BilocationBody.FIRST:
        return {caster:first,parked:second}
    return {caster:second,parked:first}


def parked_bilocation_bodies(state):
    """Physical placements for occupancy queries; the original roster owns turns."""
    return tuple((appearance.bodies.source.caster_id,appearance.bodies.second.placement.entity_id,
        _parked_condition_sources(state,appearance,focus)[0]) for appearance,focus in _live_bilocators(state))


def bilocation_body_owners(state):
    return {appearance.bodies.second.placement.entity_id: appearance.bodies.source.caster_id
        for appearance, _ in _live_bilocators(state)}


def portal_sides_after_bilocation(sides, proof, placements):
    """Keep side facts with physical placements when the roster focus changes."""
    from towr.domain.faith_portal_scene_models import PortalActorSideFact
    if type(proof) is PcBilocationAppearance:
        body = proof.bodies.second.placement
        placements[proof.cast_id] = (proof.bodies.source.caster_id,body.entity_id)
        return (*sides, *(PortalActorSideFact(proof.cast_id+':portal-side:'+row.boundary_id,
            proof.bodies.source.gm_confirmation_id,row.boundary_id,body.entity_id,body.zone_id,row.side)
            for row in proof.bodies.source.second_portal_sides))
    if type(proof) in (PcBilocationChannelStart,PcBilocationChannelEnd):
        proof = proof.focus
    if type(proof) is PcBilocationFocus and proof.before != proof.after:
        caster, parked_body_id = placements[proof.cast_id]
        parked = proof.cast_id+':bilocation-body'
        replacements = {caster:parked,parked:caster}
        placements[proof.cast_id] = (caster,replacements[parked_body_id])
        return tuple(replace(row,actor_id=replacements[row.actor_id]) if row.actor_id in replacements else row
            for row in sides)
    if type(proof) in (PcBilocationRevealProof,PcBilocationEnd):
        target = proof.impact.target if type(proof) is PcBilocationRevealProof else proof.survivor
        caster = target.effect.caster_id
        parked = target.effect.source_cast_id+':bilocation-body'
        _, parked_body_id = placements.pop(target.effect.source_cast_id)
        keep_parked = type(proof) is PcBilocationRevealProof or proof.survivor.body_id == parked_body_id
        lost = caster if keep_parked else parked
        return tuple(replace(row,actor_id=caster) if row.actor_id == parked else row
            for row in sides if row.actor_id != lost)
    return sides


def physical_spell_targets(state, actor_ids, *, origin=None, reachable=False):
    """Keep actual body order; explicit physical targeting respects containment."""
    parked = {owner: body for body, owner in bilocation_body_owners(state).items()}
    placements=tuple(body for actor in actor_ids for body in (
        (actor, parked[actor]) if actor in parked else (actor,)))
    if not reachable:return placements
    from towr.domain.pc_gullet_models import gullet_area_target_allowed
    return tuple(body for body in placements if gullet_area_target_allowed(state,origin,body))


def shared_spell_target_placements(state, caster, owner, ranges):
    """Reach a shared wound or inventory item at an actual body placement."""
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_gullet_models import gullet_area_target_allowed

    return tuple(placement for placement in physical_spell_targets(state,(owner,))
        if (owner==caster or gullet_area_target_allowed(state,caster,placement))
        if state.battlefield is None or battlefield_range(state.battlefield,caster,placement) in ranges)


def bilocation_targets_by_placement(state):
    bodies = {}
    for appearance, focus in _live_bilocators(state):
        bodies.update(_body_targets(appearance,focus))
    return bodies


def current_spell_effect_target(state, effect):
    """Relate a released effect's original placement to the current field."""
    if state.source.battlefield is None or not state.source.battlefield.bilocations:
        return effect.target_id
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    for index, row in enumerate(state.history):
        cast = next(iter(completed_casting_proofs((row,))),None)
        if cast is None or cast.targets is None or effect not in cast.targets.follow_ups:
            continue
        view = MorrPhysicalView(state,{'history':state.history[:index]})
        body = bilocation_targets_by_placement(view).get(effect.target_id)
        if body is None:
            break
        if not frozen_bilocation_body_present(state,body):
            return None
        placements = bilocation_body_targets(state,body.effect.caster_id)
        return next((placement for placement, target in placements.items() if target == body),body.effect.caster_id)
    return effect.target_id


def spell_recipient_owner(state, placement, *, history=None):
    """Resolve the actual roster owner at the recorded release boundary."""
    if not placement.endswith(':bilocation-body'):
        return placement
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    view = state if history is None else MorrPhysicalView(state,{'history':history})
    return bilocation_body_owners(view).get(placement,placement)


def formal_effect_placements(state, effect, *, initial=None, creation_index=None,
        initial_body=None, apparition_id=None):
    """Follow a creature effect through physical copies, swaps and survivors.

    A new copy inherits the existing effect for its remaining original lifetime.
    Initial declarations on an already split creature name the actual body.
    """
    if apparition_id is None and (state.source.battlefield is None or not state.source.battlefield.bilocations):
        return (effect.target_id,)
    from towr.domain.pc_bilocation_models import InitialSpellBody
    from towr.domain.pc_morr_body_models import MorrPhysicalView

    actor = effect.target_id
    if apparition_id is None and _fact(state,actor) is None and not actor.endswith(':bilocation-body'):
        return (actor,)
    targeted = True
    bodies = None
    start = 0
    if initial is not None:
        if initial_body is None:
            initial_body = next((fact.body for fact in initial.recipient_bodies if fact.actor_id == actor), None)
        targeted = initial_body is not InitialSpellBody.SECOND
    elif creation_index is not None:
        prefix = MorrPhysicalView(state,{'history':state.history[:creation_index]})
        target = bilocation_targets_by_placement(prefix).get(actor)
        if target is not None:
            actor = target.effect.caster_id
            bodies = {target}
        start = creation_index + 1
    from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance
    for proof in state.history[start:]:
        if type(proof) is PcBilocationAppearance and proof.bodies.source.caster_id == actor:
            first, second = _body_targets(proof,None).values()
            if initial_body is not None:
                bodies = ({first} if initial_body is InitialSpellBody.FIRST else
                    {second} if initial_body is InitialSpellBody.SECOND else {first,second})
                initial_body = None
            else:
                bodies = {first,second} if targeted else set()
        elif bodies is not None and type(proof) in (PcBilocationRevealProof,PcBilocationEnd):
            survivor = _survivor_after_reveal(proof) if type(proof) is PcBilocationRevealProof else proof.survivor
            if survivor.effect.caster_id == actor:
                targeted = survivor in bodies
                bodies = None
        elif (apparition_id is not None and type(proof) in (PcApparitionDiscovery,PcApparitionReassurance)
                and proof.instance_id == apparition_id and proof.ended):
            if bodies is None:
                targeted = False
            else:
                bodies.discard(proof.body)
    if bodies is None:
        return (actor,) if targeted else ()
    return tuple(placement for placement,target in bilocation_body_targets(state,actor).items() if target in bodies)


def freeze_bilocation_spell_tasks(state, tasks):
    """Freeze each physical recipient before the first task changes the field."""
    if not tasks:
        return tasks
    bodies = bilocation_targets_by_placement(state)
    return tuple(replace(task,target_id=bodies[task.target_id].effect.caster_id,
        bilocation_target=bodies[task.target_id]) if task.target_id in bodies else task for task in tasks)


def frozen_bilocation_body_present(state, target):
    return not any((type(row) is PcBilocationRevealProof and row.impact.target == target)
        or (type(row) is PcBilocationEnd and row.survivor.effect == target.effect and row.survivor != target)
        for row in state.history)


def _survivor_after_reveal(proof):
    lost = proof.impact.target
    caster = lost.effect.caster_id
    body_id = lost.effect.source_cast_id + ':bilocation-body' if lost.body_id == caster else caster
    return BilocationImpactTarget(lost.effect,body_id)


def surviving_bilocation_target(state, actor):
    if _fact(state,actor) is None:
        return None
    for row in reversed(state.history):
        if type(row) is PcBilocationEnd and row.survivor.effect.caster_id == actor:
            return row.survivor
        if type(row) is PcBilocationRevealProof and row.impact.target.effect.caster_id == actor:
            return _survivor_after_reveal(row)
    return None


def declared_bilocation_placement(state, actor, body):
    """Resolve one explicit body or its survivor to the current placement."""
    targets = bilocation_body_targets(state,actor)
    if targets:
        if body is None or body.value == 'both':
            return None
        return next(placement for placement,target in targets.items()
            if (target.body_id == actor) == (body.value == 'first'))
    if body is None:
        return actor
    survivor = surviving_bilocation_target(state,actor)
    if survivor is not None and body.value == ('first' if survivor.body_id == actor else 'second'):
        return actor
    return None


def portal_physical_body_id(state, actor, *, body=None):
    """Keep the original threshold history when a surviving body takes over."""
    if _fact(state,actor) is None:
        return actor
    wanted = body or current_bilocation_target(state,actor)
    for row in reversed(state.history):
        if wanted is not None and type(row) is PcBilocationAppearance and row.cast_id == wanted.effect.source_cast_id:
            if wanted.body_id != actor:
                return wanted.body_id
            wanted = None
        elif wanted is None and type(row) is PcBilocationEnd and row.survivor.effect.caster_id == actor:
            wanted = row.survivor
        elif wanted is None and type(row) is PcBilocationRevealProof and row.impact.target.effect.caster_id == actor:
            wanted = _survivor_after_reveal(row)
    return actor


def bilocation_body_history(state, actor, *, body=None, start=0, since_creation=False):
    """Project roster events onto the actual body and its surviving predecessors."""
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing
    from towr.domain.pc_initial_material_models import PcInitialCombustion
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
    if not hasattr(state,'source') or _fact(state,actor) is None:
        for index, row in enumerate(state.history[start:],start):
            yield index,pc_melee_proof_event(row)
        return
    wanted = body or current_bilocation_target(state,actor) or surviving_bilocation_target(state,actor)
    if wanted is None:
        for index, row in enumerate(state.history[start:],start):
            yield index,pc_melee_proof_event(row)
        return
    bodies = {wanted.effect.source_cast_id:wanted.body_id}
    for row in state.history:
        if type(row) is PcBilocationEnd and row.survivor.effect.caster_id == actor:
            bodies.setdefault(row.cast_id,row.survivor.body_id)
        elif type(row) is PcBilocationRevealProof and row.impact.target.effect.caster_id == actor:
            survivor = _survivor_after_reveal(row)
            bodies.setdefault(survivor.effect.source_cast_id,survivor.body_id)
    if since_creation:
        start = max(start,max((index for index,row in enumerate(state.history)
            if type(row) is PcBilocationAppearance and row.cast_id in bodies
            and bodies[row.cast_id] != actor),default=0))
    appearance = focus = None
    for index, row in enumerate(state.history):
        proof = pc_melee_proof_event(row)
        if type(proof) is PcBilocationAppearance and proof.cast_id in bodies:
            appearance = proof
            focus = None
        elif appearance is not None and type(proof) is PcBilocationFocus and proof.cast_id == appearance.cast_id:
            focus = proof
        elif appearance is not None and type(proof) in (PcBilocationChannelStart,PcBilocationChannelEnd) and (
                proof.cast_id == appearance.cast_id and proof.focus is not None):
            focus = proof.focus
        elif appearance is not None and (
                type(proof) is PcBilocationEnd and proof.cast_id == appearance.cast_id
                or type(proof) is PcBilocationRevealProof and proof.impact.target.effect == appearance.bodies.effect):
            appearance = focus = None
        if index < start:
            continue
        if appearance is not None and type(proof) in (PcInitialAgeing,PcInitialCombustion):
            target = proof.task.bilocation_target
            if target is not None and target.effect.caster_id == actor:
                if target.body_id == bodies[appearance.cast_id]:
                    yield index,proof
                continue
        if appearance is not None and type(proof) is PcCoolerHeadsActionProof:
            affected=tuple(effect.target.body for effect in proof.effects if effect.target.actor_id==actor)
            if affected:
                if any(body is not None and body.body_id==bodies[appearance.cast_id] for body in affected):yield index,proof
                continue
        if (appearance is not None and type(proof) is PcTrollStupidityProof and proof.actor_id==actor
                and proof.body is not None):
            if proof.body.body_id==bodies[appearance.cast_id]:yield index,proof
            continue
        if (appearance is not None and type(proof) is PcNpcDistractionExpiredProof
                and proof.source.actor_id==actor and proof.body is not None):
            if proof.body.body_id==bodies[appearance.cast_id]:yield index,proof
            continue
        if appearance is not None and pc_turn_start_evidence(proof) is None:
            focused_body = actor if _focused_label(focus) is BilocationBody.FIRST else appearance.bodies.second.placement.entity_id
            if focused_body != bodies[appearance.cast_id]:
                continue
        yield index,proof


def aim_body_keys(state):
    """One key per physical body. The survivor keeps its accumulated Aim."""
    origins = {}
    focused = {}

    def update(proof):
        if type(proof) is PcBilocationAppearance:
            actor = proof.bodies.source.caster_id
            origins[proof.cast_id] = (actor,focused.get(actor,actor))
            return
        if type(proof) in (PcBilocationChannelStart,PcBilocationChannelEnd):
            proof = proof.focus
        if type(proof) is PcBilocationFocus:
            actor,first = origins[proof.cast_id]
            focused[actor] = first if proof.body is BilocationBody.FIRST else proof.cast_id+':bilocation-body'
        if type(proof) in (PcBilocationRevealProof,PcBilocationEnd):
            survivor = _survivor_after_reveal(proof) if type(proof) is PcBilocationRevealProof else proof.survivor
            actor,first = origins.pop(survivor.effect.source_cast_id)
            focused[actor] = first if survivor.body_id == actor else survivor.body_id

    scene = state.source.battlefield
    track = update if scene is not None and scene.bilocations else None
    return focused,track


def expected_bilocation_magic_focus(state):
    pending = state.magic_pending
    if pending is None or not pending.tasks or state.pending or state.pending_wound is not None:
        return None
    return focus_for_bilocation_target(state,pending.tasks[0].bilocation_target)


def focus_for_bilocation_target(state, target):
    if target is None:
        return None
    caster = target.effect.caster_id
    body = BilocationBody.FIRST if target.body_id == caster else BilocationBody.SECOND
    for appearance, focus in _live_bilocators(state):
        if appearance.bodies.effect != target.effect or _focused_label(focus) is body:
            continue
        return _focus_proof(state,appearance,caster,body)
    return None


def _refresh_body_resilience(state, updates, actor, history):
    if actor in state.source.pc_activation_order:
        return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_npc_update
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view = MorrPhysicalView(state,dict(updates,history=history))
    enemy = view.enemy(actor)
    resilience = npc_current_resilience(view,actor)
    if resilience != enemy.state.current_resilience:
        updates.update(pc_actor_npc_update(view,actor,
            snapshot=replace(enemy,state=replace(enemy.state,current_resilience=resilience))))


def bilocation_body_view(state, target):
    """Inspect one body without committing a change to the battlefield."""
    proof = focus_for_bilocation_target(state,target)
    if proof is None:
        return state
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    appearance, focus = next(pair for pair in _live_bilocators(state) if pair[0].cast_id == proof.cast_id)
    updates = _focus_updates(state,proof,appearance,focus)
    updates['history'] = (*state.history,proof)
    _refresh_body_resilience(state,updates,target.effect.caster_id,updates['history'])
    return MorrPhysicalView(state,updates)


def _restore_acting_body_after_effects(state):
    from towr.domain.pc_blunderbuss_models import PcBlunderbussEndProof
    from towr.domain.pc_magic_models import PcMagicCleanupProof
    from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof
    turn = state.round_state.active_turn
    if turn is None or type(state.history[-1]) not in (
            PcMagicCleanupProof,PcWeaponAreaEndProof,PcBlunderbussEndProof):
        return None
    channel = active_bilocation_channel(state)
    for appearance, focus in _live_bilocators(state):
        source = appearance.bodies.source
        if source.caster_id != turn.actor_id:
            continue
        wanted = channel.focus.body if channel is not None else source.physical_body_for(state.round_state.round_number)
        if wanted is not None and wanted is not _focused_label(focus):
            return _focus_proof(state,appearance,turn.actor_id,wanted)
    return None


def current_bilocation_target(state, actor):
    for appearance, focus in _live_bilocators(state):
        if appearance.bodies.source.caster_id == actor:
            body_id = (actor if _focused_label(focus) is BilocationBody.FIRST
                else appearance.bodies.second.placement.entity_id)
            return BilocationImpactTarget(appearance.bodies.effect, body_id)
    return None


def bilocation_can_release(state, actor):
    channel = active_bilocation_channel(state)
    if channel is not None and channel.focus.turn_actor_id == actor:
        return False
    for appearance, focus in _live_bilocators(state):
        source = appearance.bodies.source
        if source.caster_id == actor:
            return source.physical_body_for(state.round_state.round_number) is _focused_label(focus)
    return True


def active_bilocation_channel(state):
    scene = state.source.battlefield
    if scene is None or not scene.bilocations:
        return None
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    for row in reversed(state.history):
        if type(row) is PcBilocationChannelStart:
            return row
        if type(row) is PcBilocationChannelEnd or (type(row) is PcFascinatingRiftClose
                and row.parked_bilocation_id is not None):
            return None
    return None


def bilocation_channel_declaration(state: PcMeleeState) -> CombatActionDeclaration | None:
    channel = active_bilocation_channel(state)
    if (channel is None or not state.live_party or not state.live_enemies
            or current_bilocation_target(state,channel.focus.turn_actor_id) is None):
        return None
    from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind, ManoeuvreKind
    actor = channel.focus.turn_actor_id
    from towr.domain.pc_bray_magic_models import devolved
    if devolved(state,actor):return None
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_gullet_models import gullet_containment
    if pit_burial(state,actor) is not None or gullet_containment(state,actor) is not None:
        return None
    from towr.domain.pc_fascinating_rift_models import rift_run_selected
    if rift_run_selected(state):
        return CombatActionDeclaration(CombatActionKind.MANOEUVRE, ManoeuvreKind.RUN)
    from towr.domain.pc_golden_voice_models import _available_body
    if not _available_body(state,actor):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import (
        pc_broken_run_selected, recover_enemy_zone_source, selected_self_broken_recover,
    )
    from towr.domain.pc_extinguish_models import _enemy_in_zone, pc_extinguish_selected
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.pc_condition_recover_models import selected_transient_recover
    conditions = pc_actor_injury(state,actor).conditions
    if pc_broken_run_selected(state):
        return CombatActionDeclaration(CombatActionKind.MANOEUVRE,ManoeuvreKind.RUN)
    from towr.domain.pc_apparition_models import apparition_fleeing
    if apparition_fleeing(state,actor):
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
        return None if pc_broken_turn_blocked(state) else CombatActionDeclaration(CombatActionKind.RECOVER)
    occupied,valour = recover_enemy_zone_source(state,actor,conditions,_enemy_in_zone(state,actor))
    can_recover = not conditions.has(Condition.BROKEN) or not occupied or valour is not None
    if can_recover and (pc_extinguish_selected(state) or selected_self_broken_recover(state)):
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    from towr.domain.pc_enchanted_drinks_models import selected_whisper_use
    if can_recover and selected_whisper_use(state) is not None:
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    from towr.domain.pc_vitae_models import selected_vitae
    if selected_vitae(state) is not None:
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    from towr.domain.pc_medical_tactics import current_medical_choice
    if current_medical_choice(state) is not None:
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    if can_recover and selected_transient_recover(state) is None:
        from towr.domain.pc_potion_models import selected_pc_potion
        from towr.domain.pc_npc_potion_models import selected_npc_potion
        if selected_pc_potion(state) is not None or selected_npc_potion(state) is not None:
            return CombatActionDeclaration(CombatActionKind.RECOVER)
    if channel.test_available:
        preparable = _channel_grimoire_preparation(state,actor) is not None
        if _channel_casting_available(state,actor,preparable=preparable):
            from towr.domain.pc_magic_models import casting_lore_choice
            return CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.SPELL,
                improvise_approach_id=casting_lore_choice(state,actor,preparable=preparable))
    if can_recover and (actor_magic_state(state,actor).miscast_dice or selected_transient_recover(state) is not None
            or any(channel_recover_target(state,actor,condition) is not None
                for condition in (Condition.PRONE,Condition.STAGGERED))):
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    from towr.domain.pc_short_size_hiding import SHORT_SIZE_HIDING, selected_short_size_hiding
    if selected_short_size_hiding(state) is not None:
        return SHORT_SIZE_HIDING
    ranged = _channel_ranged_action(state,actor)
    if ranged is not None:
        return ranged
    from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre
    movement = proposed_pc_battlefield_manoeuvre(state)
    return None if movement is None else CombatActionDeclaration(CombatActionKind.MANOEUVRE,movement.kind)


def _channel_ranged_action(state,actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_weapon_models import actor_inventory
    from towr.domain.reload_models import ReloadableWeaponState
    from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    if pc_actor_injury(state,actor).conditions.has(Condition.BROKEN):
        return None
    inventory = actor_inventory(state,actor)
    item = None if inventory is None else inventory.active
    if item is None or item.location is not WeaponItemLocation.HELD:
        return None
    is_pc = actor in state.source.pc_activation_order
    if type(item.reload) is ReloadableWeaponState and not item.reload.loaded:
        if is_pc:
            from towr.domain.pc_ranged_models import pc_reload_weapon, ranged_reload_declaration
            ready,declare = pc_reload_weapon,ranged_reload_declaration
        else:
            from towr.domain.pc_npc_ranged_models import npc_reload_weapon, npc_ranged_reload_declaration
            ready,declare = npc_reload_weapon,npc_ranged_reload_declaration
        try:
            ready(state,actor)
            return declare(state,actor)
        except ValueError:
            return None
    if is_pc:
        from towr.domain.pc_aim_models import current_pc_aim, pc_aim_target
        from towr.domain.pc_aim_source_models import actor_can_aim
        can_aim, target, aimed = actor_can_aim,pc_aim_target,current_pc_aim
    else:
        from towr.domain.pc_npc_aim_models import current_npc_aim, npc_can_aim, _target
        can_aim, target, aimed = npc_can_aim,_target,current_npc_aim
    if can_aim(state,actor) and aimed(state,actor) is None and target(state,actor) is not None:
        return CombatActionDeclaration(CombatActionKind.AIM)
    return None


def channel_recover_target(state: PcMeleeState, actor: str, condition: Condition) -> RecoverConditionTarget | None:
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prevent_standing
    if condition is Condition.PRONE and dwellers_prevent_standing(state, actor):
        return None
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.recover_models import RecoverConditionTarget
    injury = pc_actor_injury(state,actor)
    if (injury.conditions.has(condition)
            and not (type(injury) is CharacterInjuryState and has_ongoing_condition(injury,condition))
            and condition not in pc_prayer_ongoing_conditions(state,actor) | external_magic_conditions(state,actor)):
        return RecoverConditionTarget(actor,injury.conditions,None)
    return None


def expected_channel_medical_preparation(state):
    from towr.domain.pc_medical_tactics import committed_medical_intent, expected_medical_intent
    from towr.domain.pc_medical_equipment_models import expected_medical_preparation
    turn = state.round_state.active_turn
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_gullet_models import gullet_containment
    if turn is None or turn.action_slots or pit_burial(state,turn.actor_id) is not None or gullet_containment(state,turn.actor_id) is not None:
        return None
    from towr.domain.pc_bray_magic_models import devolved
    if devolved(state,turn.actor_id):return None
    from towr.domain.pc_golden_voice_models import _available_body
    if not _available_body(state,turn.actor_id):
        return None
    from towr.domain.pc_broken_battlefield_models import selected_self_broken_recover
    from towr.domain.pc_extinguish_models import pc_extinguish_selected
    from towr.domain.pc_vitae_models import selected_vitae
    if pc_extinguish_selected(state) or selected_self_broken_recover(state) or selected_vitae(state) is not None:
        return None
    if committed_medical_intent(state, turn.actor_id) is not None:
        return expected_medical_preparation(state)
    return expected_medical_intent(state)


def expected_channel_movement(state):
    channel = active_bilocation_channel(state)
    if channel is None or current_bilocation_target(state,channel.focus.turn_actor_id) is None:
        return None
    from towr.domain.turn_models import ManoeuvreKind
    turn=state.round_state.active_turn
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_gullet_models import gullet_containment
    if (turn is None or turn.action_slots or pit_burial(state,turn.actor_id) is not None
            or gullet_containment(state,turn.actor_id) is not None):
        return None
    from towr.domain.pc_fascinating_rift_models import active_fascinating_rift, expected_rift_free_move
    if (rift := active_fascinating_rift(state, turn.actor_id)) is not None:
        return expected_rift_free_move(state, rift)
    declaration=bilocation_channel_declaration(state)
    if declaration is not None and declaration.manoeuvre in (ManoeuvreKind.MOVE_CAREFULLY,ManoeuvreKind.MOVE_QUIETLY):
        return None
    from towr.domain.pc_battlefield_movement_models import expected_pc_battlefield_move
    return expected_pc_battlefield_move(state)


def expected_channel_grimoire(state):
    channel = active_bilocation_channel(state)
    turn = state.round_state.active_turn
    if channel is None or not channel.test_available or turn is None or turn.action_slots:
        return None
    actor = channel.focus.turn_actor_id
    from towr.domain.turn_models import ImproviseKind
    declaration = bilocation_channel_declaration(state)
    if declaration is None or declaration.improvise_kind is not ImproviseKind.SPELL:
        return None
    return _channel_grimoire_preparation(state,actor)


def _channel_grimoire_preparation(state,actor):
    from towr.domain.pc_grimoire_models import (
        expected_grimoire_preparation, selected_casting_book,
    )
    from towr.domain.pc_magic_actor_models import actor_wizard
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    wizard = actor_wizard(state,actor)
    if wizard is None:
        return None
    item = selected_casting_book(state,actor)
    if item is None or item.location is not WeaponItemLocation.CARRIED:
        return None
    return expected_grimoire_preparation(state,actor,allow_handoff=False)


def _channel_casting_available(state, actor, *, preparable=False):
    from towr.domain.condition_models import Condition
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    from towr.domain.pc_improvised_spell_models import casting_spells
    from towr.domain.pc_magic_actor_models import actor_magic_hand, actor_magic_state
    from towr.domain.pc_magic_source_models import pc_spell_definition
    injury = pc_actor_injury(state,actor)
    if (injury_is_defeated(injury) or actor_bound_to_chivalric_combat(state,actor)
            or any(injury.conditions.has(value) for value in (Condition.DEFENCELESS,Condition.BROKEN))
            or actor_magic_hand(state,actor) is None):
        return False
    lore = actor_magic_state(state,actor).casting_lore_id
    return any(lore is None or pc_spell_definition(spell).lore_id == lore
        for spell in casting_spells(state,actor,preparable=preparable))


def expected_channel_boundary(state, *, check_apparition=True):
    turn = state.round_state.active_turn
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or not state.history):
        return None
    pairs = _live_bilocators(state)
    channel = active_bilocation_channel(state)
    if turn is None:
        return (None if channel is None else PcBilocationChannelEnd(channel.cast_id,
            state.round_state.round_number,None))
    actor = turn.actor_id
    if channel is not None:
        if (channel.focus.turn_actor_id,channel.focus.round_number) != (actor,state.round_state.round_number):
            raise ValueError('Bilocation channel lost its actual wizard turn')
        from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
        from towr.domain.pc_enchanted_drinks_models import expected_enchanted_drink
        from towr.domain.pc_petty_hazard_models import expected_petty_hazard_exposure
        from towr.domain.pc_water_hazard_models import expected_pc_water_hazard, water_hazard_completion
        from towr.domain.pc_water_route_models import pending_pc_water_route
        from towr.domain.pc_water_manoeuvre_models import pending_pc_water_manoeuvre
        from towr.domain.pc_broken_battlefield_models import expected_pc_broken_battlefield_step
        from towr.domain.pc_hazard_stagger_models import pending_pc_hazard_conditions, pending_pc_hazard_stagger
        from towr.domain.pc_medical_models import pending_medical_work
        from towr.domain.pc_aim_models import expected_pc_aim_consumption
        from towr.domain.pc_npc_aim_models import expected_npc_aim_consumption
        if (state.interceptions or expected_enchanted_drink(state) is not None
                or expected_pc_terrain_traversal(state) is not None
                or pending_pc_water_route(state) is not None or water_hazard_completion(state) is not None
                or pending_pc_water_manoeuvre(state) is not None
                or pending_pc_hazard_stagger(state) is not None or pending_pc_hazard_conditions(state) is not None
                or pending_medical_work(state) is not None
                or expected_pc_aim_consumption(state) is not None
                or expected_npc_aim_consumption(state) is not None
                or expected_pc_water_hazard(state) is not None
                or expected_petty_hazard_exposure(state) is not None
                or expected_pc_broken_battlefield_step(state) is not None):
            return None
        if turn.action_slots and not turn.action_slots[-1].closed:
            if current_bilocation_target(state,actor) is not None:
                return None
        from towr.domain.pc_apparition_models import PcApparitionDiscovery
        settled = state.source.battlefield.apparitions and any(type(proof) is PcApparitionDiscovery and proof.actor_id == actor
            and proof.round_number == state.round_state.round_number and proof.body == current_bilocation_target(state,actor)
            for proof in state.history)
        if not settled and not turn.action_slots and (expected_channel_movement(state) is not None
                or bilocation_channel_declaration(state) is not None):
            return None
        from towr.domain.pc_magic_models import expected_magic_interruption
        if expected_magic_interruption(state) is not None:
            return None
        if check_apparition:
            from towr.domain.pc_apparition_models import prepare_apparition_discovery
            if prepare_apparition_discovery(state) is not None:
                return None
        for appearance, focus in pairs:
            if appearance.cast_id == channel.cast_id:
                body = appearance.bodies.source.physical_body_for(state.round_state.round_number)
                focused = (_focus_proof(state,appearance,actor,body)
                    if body is not None and body is not _focused_label(focus) else None)
                return PcBilocationChannelEnd(channel.cast_id,state.round_state.round_number,focused)
        return PcBilocationChannelEnd(channel.cast_id,state.round_state.round_number,None)
    from towr.domain.turn_models import CombatTurnStartResult
    from towr.domain.pc_gullet_models import gullet_start_phase_history
    if turn.action_slots or (type(state.history[-1]) not in (CombatTurnStartResult, PcBilocationFocus)
            and not gullet_start_phase_history(state,actor)):
        return None
    for appearance, focus in pairs:
        source = appearance.bodies.source
        if source.caster_id != actor:
            continue
        if any(type(proof) is PcBilocationChannelEnd and proof.cast_id == appearance.cast_id
                and proof.round_number == state.round_state.round_number for proof in state.history):
            return None
        physical = source.physical_body_for(state.round_state.round_number)
        if physical is None:
            return None
        body = physical.other
        if body is _focused_label(focus):
            conditions,modifiers = _parked_condition_sources(state,appearance,focus)
            opening = PcBilocationFocus(appearance.cast_id,actor,state.round_state.round_number,
                state.battlefield,state.battlefield,body,conditions,
                _parked_magic(appearance,focus),modifiers)
        else:
            opening = _focus_proof(state,appearance,actor,body)
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        updates = _focus_updates(state,opening,appearance,focus)
        updates['history'] = (*state.history,opening)
        _refresh_body_resilience(state,updates,actor,updates['history'])
        view = MorrPhysicalView(state,updates)
        return PcBilocationChannelStart(opening,_channel_casting_available(view,actor,preparable=True))
    return None


def expected_bilocation_reveal(state):
    if not state.history or state.source.battlefield is None or not state.source.battlefield.bilocations:
        return None
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_melee_result_models import PcTurnEndProof, PcIncapacitatedTurnEndProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
    last = state.history[-1]
    if type(last) in pc_kernel_attack_types():
        impact = pc_kernel_resolution(last).bilocation_reveal
    elif type(last) is PcMagicEffectProof:
        result = last.result
        impact = result if type(result) is BilocationImpactReveal else getattr(result, 'bilocation_reveal', None)
    elif type(last) in (PcWeaponHazardProof, PcFallingProof, PcWaterHazardProof, PcRiposteProof,
            PcBlunderbussTargetProof,PcWarpedFormTargetProof):
        impact = None if last.result is None else last.result.bilocation_reveal
    elif type(last) in (PcTurnEndProof, PcIncapacitatedTurnEndProof) and last.critical is not None:
        from towr.domain.bilocation_impact_models import BilocationHarm
        from towr.domain.injury_models import injury_is_defeated
        actor = last.result.completed_turn.actor_id
        target = current_bilocation_target(state,actor)
        impact = (BilocationImpactReveal(last.result.request_id,target,BilocationHarm.DEATH)
            if target is not None and injury_is_defeated(last.critical.result.state) else None)
    else:
        impact = None
    if impact is None:
        return None
    for appearance, focus in _live_bilocators(state):
        caster = appearance.bodies.source.caster_id
        if impact.target != current_bilocation_target(state, caster):
            continue
        from towr.domain.pc_bilocation_models import retain_bilocation_placement
        field = state.battlefield
        after = retain_bilocation_placement(field, caster, appearance.bodies.second.placement.entity_id,
            BilocationBody.FIRST)
        return PcBilocationRevealProof(impact, field, after)
    raise ValueError('Bilocation impact lost its actual live body')


def expected_bilocation_end(state):
    if not state.history:
        return None
    from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, PcOngoingDispelCommitProof
    from towr.domain.pc_bound_object_models import PcBoundSpellCompletionProof
    last = state.history[-1]
    if type(last) not in (PcOngoingBattleEndProof, PcOngoingDispelCommitProof, PcBoundSpellCompletionProof, PcBilocationEnd):
        return None
    from towr.domain.pc_bilocation_models import retain_bilocation_placement
    dispelled = type(last) in (PcOngoingDispelCommitProof,PcBoundSpellCompletionProof)
    if type(last) is PcOngoingDispelCommitProof and last.result.end_request is None:
        return None
    if dispelled:
        ended = (last.result.source.instance.id,)
    else:
        from towr.domain.pc_ongoing_spell_models import _spell_ended_ids
        ended = _spell_ended_ids(state.source,state.history)
    initial = {row.instance.preflight.source.resolution_id:row.instance.id for row in state.source.ongoing_spells}
    for appearance, focus in _live_bilocators(state):
        if initial.get(appearance.cast_id,appearance.cast_id+':ongoing') not in ended:
            continue
        caster = appearance.bodies.source.caster_id
        parked = appearance.bodies.second.placement.entity_id
        field = state.battlefield
        current = _focused_label(focus)
        survivor = (appearance.bodies.source.physical_body_for(state.round_state.round_number)
            if dispelled else current)
        if survivor is None:
            raise ValueError('Bilocation ending requires the round’s declared physical body')
        survivor_placement = caster if survivor is current else parked
        return PcBilocationEnd(appearance.cast_id, field,
            retain_bilocation_placement(field, caster, parked,
                BilocationBody.SECOND if survivor is current else BilocationBody.FIRST),
            _body_targets(appearance,focus)[survivor_placement])
    return None


def expected_bilocation_step(state):
    if state.source.battlefield is None or not state.source.battlefield.bilocations:
        return None
    appearance = expected_bilocation_appearance(state)
    if appearance is not None or not state.history:
        return appearance
    from towr.domain.pc_weapon_area_models import expected_weapon_bilocation_focus
    from towr.domain.pc_blunderbuss_models import expected_blunderbuss_bilocation_focus
    from towr.domain.pc_warped_form_models import expected_warped_form_bilocation_focus
    from towr.domain.pc_water_hazard_models import expected_water_bilocation_focus
    from towr.domain.pc_smash_models import expected_smash_bilocation_focus
    from towr.domain.pc_screaming_skull_models import expected_skull_bilocation_focus
    from towr.domain.pc_carpet_models import pending_bilocation_carpet_fall
    fall=pending_bilocation_carpet_fall(state)
    if fall is not None:
        return focus_for_bilocation_target(state,fall[1].falling_body)
    from towr.domain.pc_silver_horn_models import expected_silver_horn_focus
    from towr.domain.pc_wyvern_stench_models import expected_wyvern_stench_focus
    from towr.domain.pc_charging_bull_models import charging_bull_focus
    from towr.domain.pc_gullet_models import due_gullet_capture,expected_gullet_focus
    from towr.domain.pc_giant_models import expected_giant_jump_focus,expected_giant_throw_focus
    first=expected_bilocation_reveal(state) or expected_bilocation_end(state)
    if first is not None:return first
    if due_gullet_capture(state) is not None:return expected_gullet_focus(state)
    return (expected_weapon_bilocation_focus(state)
        or expected_blunderbuss_bilocation_focus(state) or expected_warped_form_bilocation_focus(state) or expected_bilocation_magic_focus(state)
        or expected_smash_bilocation_focus(state)
        or expected_water_bilocation_focus(state)
        or expected_silver_horn_focus(state)
        or expected_wyvern_stench_focus(state)
        or charging_bull_focus(state)
        or expected_giant_jump_focus(state)
        or expected_giant_throw_focus(state)
        or _restore_acting_body_after_effects(state)
        or expected_channel_boundary(state) or expected_bilocation_focus(state)
        or expected_skull_bilocation_focus(state))


def project_bilocation_step(state, proof):
    from towr.domain._pc_projection_common import _same
    expected = expected_bilocation_step(state)
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof,expected_pc_npc_distraction_expiry
    if type(proof) is PcNpcDistractionExpiredProof and proof==expected_pc_npc_distraction_expiry(state):
        return None
    if type(expected) is PcBilocationAppearance:
        # A pre-existing NPC attention source precedes the new copy. The
        # canonical appearance inherits the already settled body Conditions.
        from towr.domain.pc_npc_grudge_models import PcNpcGrudgeEncounterProof,expected_pc_npc_grudge_encounter
        from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof,expected_troll_stupidity
        if type(proof) is PcNpcGrudgeEncounterProof and proof==expected_pc_npc_grudge_encounter(state):
            return None
        if type(proof) is PcTrollStupidityProof and proof==expected_troll_stupidity(state):
            return None
    if expected is None and type(proof) not in BILOCATION_PROOFS:
        channel = active_bilocation_channel(state)
        if channel is not None:
            from towr.domain.pc_melee_result_models import (
                PcBattlefieldCarefulProof, PcBattlefieldRunProof, PcBrokenRunProof, PcCastingTestProof,
                PcConditionRecoverProof, PcExtinguishProof, PcIncapacitatedTurnEndProof,
                PcNpcChampionRecoverProof, PcNpcMagicRecoverProof, PcPortalManoeuvreProof,
                PcRecoverProof, PcShortSizeHidingProof, PcTurnEndProof, PcAimProof, PcNpcAimProof,
                PcRangedReloadProof, PcNpcRangedReloadProof, pc_proof_executes_action,
            )
            from towr.domain.turn_models import CombatActionSlotResult, CombatTurnStartResult, CombatRoundAdvanceResult
            from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
            from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof, PcGrimoireRecoverProof
            from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof
            from towr.domain.pc_medical_models import PcMedicalTreatmentProof
            from towr.domain.pc_medical_tactics import PcMedicalIntentProof
            from towr.domain.pc_vitae_models import PcVitaeProof
            from towr.domain.pc_enchanted_drinks_models import PcWhisperRecoverProof
            from towr.domain.pc_potion_models import PcPotionRecoverProof
            from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
            if type(proof) is PcGrimoireRecoverProof:
                raise ValueError('Bilocation channel cannot recover a dropped grimoire')
            if type(proof) in (PcGrimoireEquipmentProof,PcMedicalIntentProof,PcMedicalEquipmentProof):
                preparation = (expected_channel_movement(state) or expected_channel_grimoire(state)
                    or expected_channel_medical_preparation(state))
                _same(proof,preparation,'Bilocation channel requires its actual action preparation')
            if type(proof) is CombatActionSlotResult:
                turn=state.round_state.active_turn
                if (turn is None or turn.action_slots or proof.slot.declaration != bilocation_channel_declaration(state)
                        or expected_channel_movement(state) is not None or expected_channel_grimoire(state) is not None
                        or expected_channel_medical_preparation(state) is not None):
                    raise ValueError('Bilocation requires the one available body action after its preparation')
            if pc_proof_executes_action(proof) and type(proof) not in (
                    PcBattlefieldCarefulProof,PcBattlefieldRunProof,PcBrokenRunProof,PcPortalManoeuvreProof,
                    PcCastingTestProof,PcConditionRecoverProof,PcExtinguishProof,PcNpcChampionRecoverProof,
                    PcNpcMagicRecoverProof,PcRecoverProof,PcShortSizeHidingProof,PcMedicalTreatmentProof,
                    PcAimProof,PcNpcAimProof,PcRangedReloadProof,PcNpcRangedReloadProof,PcVitaeProof,PcWhisperRecoverProof,PcPotionRecoverProof,PcNpcPotionRecoverProof):
                raise ValueError('Bilocation channel requires an action for its own body')
            if type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof,CombatTurnStartResult,
                    CombatRoundAdvanceResult,PcSpellRoundAdvanceProof):
                raise ValueError('Bilocation channel must settle its own action phase before advancing the turn')
        return None
    _same(proof, expected, 'settle the actual Bilocation appearance, target, or revelation')
    if type(proof) in (PcBilocationChannelStart, PcBilocationChannelEnd):
        turn = state.round_state.active_turn
        updates = {}
        if proof.focus is not None:
            appearance, focus = next(pair for pair in _live_bilocators(state) if pair[0].cast_id == proof.cast_id)
            updates = _focus_updates(state,proof.focus,appearance,focus)
        if proof.focus is not None:
            _refresh_body_resilience(state,updates,appearance.bodies.source.caster_id,(*state.history,proof))
        if type(proof) is PcBilocationChannelEnd and turn is not None:
            updates['round_state'] = replace(state.round_state,active_turn=replace(turn,action_slots=()))
        return updates
    updates = {'battlefield': expected.after}
    from towr.domain.pc_carpet_models import carpet_mounts_after_bilocation
    mounts=carpet_mounts_after_bilocation(state,state.mounts,proof)
    if mounts!=state.mounts:updates['mounts']=mounts
    if type(proof) is PcBilocationAppearance:
        _refresh_body_resilience(state,updates,proof.bodies.source.caster_id,(*state.history,proof))
        return updates
    cast_id = proof.impact.target.effect.source_cast_id if type(proof) is PcBilocationRevealProof else proof.cast_id
    appearance, focus = next(pair for pair in _live_bilocators(state) if pair[0].cast_id == cast_id)
    if type(proof) is PcBilocationEnd:
        caster = appearance.bodies.source.caster_id
        if proof.survivor == _body_targets(appearance,focus)[caster]:
            _refresh_body_resilience(state,updates,caster,(*state.history,proof))
            return updates
    updates.update(_focus_updates(state,proof,appearance,focus))
    _refresh_body_resilience(state,updates,appearance.bodies.source.caster_id,(*state.history,proof))
    return updates


def _focus_updates(state, proof, appearance, focus):
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    updates = {'battlefield': proof.after}
    caster = appearance.bodies.source.caster_id
    if type(proof) is PcBilocationFocus and proof.before == proof.after:
        return updates
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_actor_models import actor_magic_state, actor_magic_update
    injury = pc_actor_injury(state,caster)
    conditions,incoming = _parked_condition_sources(state,appearance,focus)
    changes = {'conditions': conditions}
    if type(proof) is PcBilocationRevealProof:
        from towr.domain.injury_models import CharacterInjuryState
        if type(injury) is CharacterInjuryState:
            changes['dead'] = False
        else:
            changes.update(defeated=False,defeat_cause=None)
    _put_injury(state,updates,caster,replace(injury,**changes))
    from towr.domain.pc_npc_distraction_models import ordered_npc_distractions,npc_distraction_for_body,_distracts_on_wound,npc_has_grudges
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    if caster not in state.source.pc_activation_order and (
            _distracts_on_wound(definition:=pc_actor_npc_snapshot(state,caster).definition) or npc_has_grudges(definition)):
        body=_body_targets(appearance,focus)[appearance.bodies.second.placement.entity_id]
        cause=npc_distraction_for_body(state,caster,body)
        bank=tuple(row for row in state.npc_distractions if row.actor_id!=caster)
        if cause is not None:bank=(*bank,cause)
        updates['npc_distractions']=ordered_npc_distractions(state.source,bank,state=state)
    if incoming or any(modifier.target_id == caster for modifier in state.magic_modifiers):
        updates['magic_modifiers'] = (*tuple(modifier for modifier in state.magic_modifiers
            if modifier.target_id != caster or modifier.kind is PcMagicTaskKind.FELLOWSHIP_GRIM), *incoming)
    shared = actor_magic_state(state,caster)
    # Ring progress belongs to the single physical item, independently of
    # either body's ordinary Lore progress and the shared Miscast Pool.
    updates.update(actor_magic_update(state,caster,replace(_parked_magic(appearance,focus),
        miscast_dice=shared.miscast_dice,ring_casting_active=shared.ring_casting_active,
        ring_casting_successes=shared.ring_casting_successes,ring_latest_successes=shared.ring_latest_successes),
        prior_updates=updates))
    return updates


def battlefield_after_bilocation(field, proof):
    if type(proof) not in BILOCATION_PROOFS:
        return None
    if type(proof) in (PcBilocationChannelStart,PcBilocationChannelEnd):
        if proof.focus is None:
            return field
        proof = proof.focus
    if proof.before != field:
        raise ValueError('Bilocation changed its actual preceding battlefield')
    return proof.after

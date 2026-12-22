"""Mandatory PC encounter continuations, independent of loop/journal ownership."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState, PcMeleeProof
    from towr.rules.dice import RandomSource
    from towr.rules.test_resolution import TestDecisionProvider

from towr.domain._pc_heavy_wound_projection import clutch_candidates, consequence_sides
from towr.domain.injury_models import (
    MinionStaggerDefeatCause,
    ProfileStateChangeRequest,
    WoundChoice,
    WoundChoiceRequest,
    WoundConsequence,
    WoundConsequenceRequest,
    WoundEnduranceTestRequest,
)
from towr.domain.pc_blunderbuss_models import (
    PcBlunderbussEndProof,
    PcBlunderbussMinionDefeatProof,
    PcBlunderbussNearbyProof,
    PcBlunderbussProfileProof,
    PcBlunderbussTargetProof,
    PcNearbyDecisions,
    build_pc_blunderbuss_nearby,
    current_pc_blunderbuss_wave,
    next_pc_blunderbuss_target,
    pc_blunderbuss_pending_npc_target,
    pc_blunderbuss_profile_decision,
    pc_blunderbuss_profile_source,
)
from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
from towr.domain.pc_flagellant_models import (
    PcFlagellantMissWoundProof,
    build_pc_flagellant_miss_wound,
)
from towr.domain.pc_generated_talents import expected_defensive_stance
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import (
    PcAttackProof,
    PcAttackerStaggerProof,
    PcBodyConsequenceProof,
    PcEnduranceProof,
    PcHandDropProof,
    PcMinionStaggerDefeatProof,
    PcProfileWoundProof,
    PcWoundChoiceProof,
    PcWoundCompletionProof,
    _pc_test,
    build_pc_wound_completion,
    pc_after_test,
)
from towr.domain.pc_warped_form_models import (
    PcWarpedFormMinionDefeatProof,
    PcWarpedFormProfileProof,
    WarpedFormDecisions,
    current_warped_form,
)
from towr.domain.resolution_models import AttackerStaggerRequest, NearbyTargetsStaggerRequest
from towr.domain.test_models import Skill
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.secondary_target_resolution import resolve_nearby_targets_stagger
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.test_resolution import resolve_test
from towr.rules.wound_effect_resolution import resolve_wound_choice, resolve_wound_endurance_test
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
from towr.engine.pc_test_execution import (
    decline_pc_fate as _decline,
    resolve_pc_test as _resolve_pc_test,
)

def resolve_pending_pc_step(
    state: PcMeleeState, rng: RandomSource, decisions: TestDecisionProvider,
) -> PcMeleeProof | None:
    """Return the next mandatory consequence proof, or None; never apply it."""
    scenario = state.source
    if state.pending_wound is not None:
        pending = state.pending_wound
        pc_actor = state.pending_actor_id
        request = build_pc_wound_completion(state)
        decline = _decline(state, pc_actor, pending.request_id, 'wound') if pc_actor in scenario.pc_activation_order and request.near_miss is None else None
        completion = complete_character_wound_lifecycle(request)
        return PcWoundCompletionProof(completion, decline)
    if not state.pending:
        return None
    pending = state.pending[0]
    pc_actor = state.pending_actor_id
    from towr.domain.pc_monstrosity_models import resolve_pc_monstrosity_reaction
    proof = resolve_pc_monstrosity_reaction(state, rng, decisions)
    if proof is not None:
        return proof
    proof = _resolve_wave_consequence(state, pending, pc_actor, rng)
    if proof is not None:
        return proof
    proof = _resolve_wound_consequence(state, pending, pc_actor, rng, decisions)
    if proof is not None:
        return proof
    if isinstance(pending, AttackerStaggerRequest):
        from towr.domain.pc_vehicle_traction_models import pending_vehicle_traction_stagger
        traction=pending_vehicle_traction_stagger(state)
        if traction is not None:return traction
        stance = expected_defensive_stance(state)
        if stance is not None:
            return stance
        replacement = build_pc_flagellant_miss_wound(state)
        if replacement is None:
            return PcAttackerStaggerProof(pending)
        else:
            actor = state.round_state.active_turn.actor_id
            from towr.domain.pc_talisman_protection import pc_talisman_protection_decisions
            return PcFlagellantMissWoundProof(actor, pending, replacement.state, resolve_profile_wound(replacement,rng,
                decisions=pc_talisman_protection_decisions(state,decisions)))
    elif type(pending) is MinionStaggerDefeatCause:
        return PcMinionStaggerDefeatProof(pending)
    elif isinstance(pending, ProfileStateChangeRequest):
        attack = latest_pc_kernel_attack(state)
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        decision = pc_profile_wound_decision(state, attack) if pending.defeated else None
        return PcProfileWoundProof(pending, decision)
    else:
        raise ValueError('unexpected mandatory PC continuation')


def _resolve_wave_consequence(state, pending, pc_actor, rng):
    """Resolve one wave acknowledgement or its next target, preserving priority."""
    scenario = state.source
    from towr.domain.pc_cleaving_blow_models import cleaving_pending_npc_target, current_cleaving_wave, cleaving_profile_decision, PcCleavingProfileProof, PcCleavingMinionDefeatProof
    cleaving_target = cleaving_pending_npc_target(state)
    if cleaving_target is not None:
        wave = current_cleaving_wave(state)
        if type(pending) is MinionStaggerDefeatCause:
            return PcCleavingMinionDefeatProof(wave.wave_id, pc_actor, pending)
        elif type(pending) is ProfileStateChangeRequest:
            return PcCleavingProfileProof(wave.wave_id, pc_actor, pending, cleaving_profile_decision(state, cleaving_target))
        else:
            raise ValueError('unexpected Cleaving Blow NPC continuation')
    blunderbuss = current_pc_blunderbuss_wave(state)
    nearby_target = pc_blunderbuss_pending_npc_target(state)
    if nearby_target is not None:
        if type(pending) is MinionStaggerDefeatCause:
            return PcBlunderbussMinionDefeatProof(blunderbuss.request.kernel_request.id, pc_actor, pending)
        if type(pending) is not ProfileStateChangeRequest:
            raise ValueError('unexpected ordinary nearby Minion continuation')
        decision=pc_blunderbuss_profile_decision(state,nearby_target)
        return PcBlunderbussProfileProof(blunderbuss.request.kernel_request.id, pc_actor, pending, decision,
            defeat_source=pc_blunderbuss_profile_source(state,nearby_target,decision))
    wave = current_warped_form(state)
    from towr.domain.pc_actor_models import pc_companion
    if wave is not None and pc_actor not in scenario.pc_activation_order:
        if type(pending) is MinionStaggerDefeatCause:
            return PcWarpedFormMinionDefeatProof(wave.activation_id, pc_actor)
        elif type(pending) is ProfileStateChangeRequest:
            from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof,warped_form_profile_decision,warped_form_profile_source
            target=next(row for row in reversed(state.history) if type(row) is PcWarpedFormTargetProof
                and row.activation_id==wave.activation_id and row.request.target_id==pc_actor)
            decision=warped_form_profile_decision(state,wave,target)
            return PcWarpedFormProfileProof(wave.activation_id, pc_actor, pending, decision,
                defeat_source=warped_form_profile_source(state,wave,target,decision))
        else:
            raise ValueError('unexpected wave NPC continuation')
    if type(pending) is NearbyTargetsStaggerRequest:
        if blunderbuss is not None:
            target = next_pc_blunderbuss_target(state)
            if target is None:
                return PcBlunderbussEndProof(blunderbuss.request.kernel_request.id)
            else:
                from towr.domain.pc_martyr_models import pc_martyr_decisions
                return PcBlunderbussTargetProof(blunderbuss.request.kernel_request.id, target,
                    resolve_stagger_impact(target,rng,decisions=pc_martyr_decisions(state,WarpedFormDecisions())))
        request = build_pc_blunderbuss_nearby(state)
        result = resolve_nearby_targets_stagger(request, rng, decisions=PcNearbyDecisions())
        attack = next((p for p in reversed(state.history) if type(p) is PcAttackProof and p.request.kernel_request.id == request.source.resolution_id))
        participant = scenario.participant(attack.request.actor_id)
        dispositions = tuple((participant.defeat_decision(target.target_id) for target in result.targets if target.impact.profile_wound is not None and target.impact.profile_wound.state_change.defeated))
        return PcBlunderbussNearbyProof(request, result, dispositions)
    return None

def _resolve_wound_consequence(state, pending, pc_actor, rng, decisions):
    """Resolve one bodily Wound continuation without changing the journal."""
    if isinstance(pending, WoundEnduranceTestRequest):
        from towr.domain.pc_npc_champion_models import is_npc_champion, npc_champion_test, npc_champion_after_test
        if is_npc_champion(state, pc_actor):
            test_request = npc_champion_test(state, pc_actor, pending.test_id, Skill.ENDURANCE)
            test = resolve_test(test_request, rng, decisions=decisions)
            decline = glorious = None
            injury = npc_champion_after_test(state, pc_actor)
        else:
            test_request = _pc_test(state, pc_actor, pending.test_id, Skill.ENDURANCE)
            test, decline, glorious, _ = _resolve_pc_test(state, pc_actor, Skill.ENDURANCE, test_request, rng, decisions)
            injury = pc_after_test(state, pc_actor)
        result = resolve_wound_endurance_test(pending, injury, test)
        return PcEnduranceProof(pending, test_request, test, result, decline, glorious)
    elif isinstance(pending, WoundChoiceRequest):
        from towr.domain.pc_actor_models import pc_actor_character_body
        body = pc_actor_character_body(state, pc_actor)
        choice = WoundChoice.DROP_AND_CLUTCH_STOMACH if clutch_candidates(body) else WoundChoice.BECOME_DEFENCELESS
        return PcWoundChoiceProof(resolve_wound_choice(pending, body.injury, choice))
    elif isinstance(pending, WoundConsequenceRequest):
        from towr.domain.pc_actor_models import pc_actor_character_body
        member = pc_actor_character_body(state, pc_actor)
        if pending.consequence is WoundConsequence.LOSE_D10_TEETH:
            die = rng.randint(1, 10)
            return PcBodyConsequenceProof(pending, die, None, die)
        elif pending.consequence is WoundConsequence.DROP_ONE_HAND_ITEM_AND_CLUTCH_STOMACH:
            candidates = clutch_candidates(member)
            hand = next((side for side in candidates if side is not member.weapon_hand), candidates[0])
            return PcBodyConsequenceProof(pending, None, hand)
        else:
            sides = consequence_sides(member, pending)
            die = rng.randint(1, 10) if len(sides) == 2 else None
            hand = (PcWeaponHand.LEFT if die <= 5 else PcWeaponHand.RIGHT) if die is not None else sides[0] if sides else None
            if pending.consequence is WoundConsequence.DROP_RANDOM_HAND_ITEM and die is not None:
                return PcHandDropProof(pending, die, hand)
            else:
                return PcBodyConsequenceProof(pending, die, hand)
    return None

"""Proof-producing phase; state and journal ownership stays in the runner."""
from __future__ import annotations

from dataclasses import replace
from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
from towr.domain.pc_help_models import pc_attack_help_applications
from towr.domain.pc_npc_help_models import pc_npc_attack_help_applications
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test as _resolve_pc_test
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.kernel import _resolve_kernel_attack_after_test
from towr.rules.protection_preparation import prepare_protection
from towr.rules.test_resolution import resolve_test



def execute_immediate_strike(state, request, protection_request, rng, decisions):
    """A real weapon K1 strike with its own permission and no ordinary slot."""
    return _execute_free_strike(state, request, protection_request, rng, decisions, immediate=True)


def execute_demigryph_strike(state, request, protection_request, rng, decisions):
    return _execute_free_strike(state, request, protection_request, rng, decisions, immediate=False)


def _execute_free_strike(state, request, protection_request, rng, decisions, *, immediate):
    """Resolve a granted K1 strike without executing its parent's action again."""
    from towr.domain.pc_glamourweave_models import strike_glamourweave
    glamour = strike_glamourweave(state,request,immediate=immediate)
    if glamour is not None:
        return glamour
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    weapon_intent = request.weapon_intent if immediate else build_pc_explicit_attack_weapon_intent(state, request.actor_id, request.target_id, request.id, mount_attack=True)
    protection = prepare_protection(protection_request)
    actor = request.actor_id
    pc_actor = actor if actor in state.source.pc_activation_order else request.target_id if request.target_id in state.source.pc_activation_order else None
    attack_request = request.kernel_request.attack
    decline = glorious = None
    if actor == pc_actor:
        from towr.domain.pc_oath_models import attack_has_area_followups
        attacker, decline, glorious, effective = _resolve_pc_test(state, pc_actor, weapon_intent.attack_skill, attack_request.attacker_test, rng, decisions, area_attack=attack_has_area_followups(attack_request))
        defender = None if attack_request.defender_test is None else resolve_test(attack_request.defender_test, rng, decisions=decisions)
        attack_request = replace(attack_request, attacker_test=effective)
    else:
        attacker = resolve_test(attack_request.attacker_test, rng, decisions=decisions)
        if pc_actor is None:
            defender = None if attack_request.defender_test is None else resolve_test(attack_request.defender_test, rng, decisions=decisions)
        elif attack_request.defender_test is None:
            defender = None
        else:
            defender, decline, glorious, effective = _resolve_pc_test(state, pc_actor, protection_request.selected_skill, attack_request.defender_test, rng, decisions)
            attack_request = replace(attack_request, defender_test=effective)
    attack = _resolve_attack_after_tests(attack_request, attacker, defender)
    kernel = replace(request.kernel_request, attack=attack_request)
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    resolution = _resolve_kernel_attack_after_test(kernel, attack, rng, decisions=pc_attack_decisions(state, request, decisions))
    if not immediate:
        return PcDemigryphStrikeProof(request, protection, resolution, decline, glorious, weapon_intent=weapon_intent)
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
    from towr.domain.pc_armour_bane_models import build_armour_bane_application
    proof = PcImmediateStrikeProof(request, protection, resolution, decline, glorious,
        help_applications=pc_attack_help_applications(state,request.kernel_request.attack,
            weapon_intent=weapon_intent,mount_attack=weapon_intent.mount_attack),
        npc_help_applications=(() if weapon_intent.mount_attack else pc_npc_attack_help_applications(state,
            request.kernel_request.attack,actor_id=request.actor_id)))
    from towr.domain.pc_blunderbuss_models import pc_blunderbuss_snapshot
    from towr.domain.pc_throwing_inventory_models import prepare_throwing_inventory
    from towr.domain.pc_weapon_area_models import weapon_area_snapshot
    from towr.domain.pc_weighted_net_models import complete_weighted_net_throw
    from towr.domain.pc_hail_arrow_models import build_hail_arrow_shot
    return replace(proof, magic_weapon=prepare_magic_weapon_attack(state, request, proof.execution, weapon_intent),
        armour_bane=build_armour_bane_application(state, request, proof.execution, weapon_intent.attack_use),
        nearby_snapshot=pc_blunderbuss_snapshot(state, proof),
        throwing_inventory=prepare_throwing_inventory(state,request,proof.execution,weapon_intent.attack_use),
        weapon_area=weapon_area_snapshot(state,request,proof.execution,weapon_intent.attack_use),
        weighted_net_landing=complete_weighted_net_throw(state,request,proof.execution),
        hail_arrow=build_hail_arrow_shot(state,request,proof.execution,weapon_intent.attack_use))

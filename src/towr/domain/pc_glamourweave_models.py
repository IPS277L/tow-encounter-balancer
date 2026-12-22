"""An actual attack commits exposure before its Test (GM1.1 VI86)."""
from __future__ import annotations
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.pc_talisman_models import actor_has_talisman
from towr.domain.talisman_models import TalismanKind


if TYPE_CHECKING:
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent


class GlamourAttackKind(str, Enum):
    ORDINARY = 'ordinary'
    BASH = 'bash'
    INTERCEPTOR = 'interceptor'
    STAND_AND_SHOOT = 'stand_and_shoot'
    DEMIGRYPH = 'demigryph'
    MONSTROSITY = 'monstrosity'


@dataclass(frozen=True, slots=True)
class PcGlamourweaveProof:
    attack_id: str
    round_number: int
    attacker_id: str
    body_id: str
    bearer_id: str
    kind: GlamourAttackKind
    intent: PcAttackWeaponIntent
    before: ConditionState
    after: ConditionState

    @property
    def id(self):
        return self.attack_id + ':glamourweave'

    def __post_init__(self):
        from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Glamourweave requires its actual attack round')
        if type(self.kind) is not GlamourAttackKind or type(self.intent) is not PcAttackWeaponIntent:
            raise TypeError('Glamourweave requires its actual committed attack intent')
        if any(type(value) is not str or not value.strip() for value in (
                self.attack_id,self.attacker_id,self.body_id,self.bearer_id)):
            raise TypeError('Glamourweave retains exact attack and body IDs')
        if (self.intent.action_id != self.attack_id or self.intent.target_id != self.bearer_id
                or type(self.before) is not ConditionState or type(self.after) is not ConditionState
                or self.after != self.before.with_condition(Condition.BLINDED)):
            raise ValueError('Glamourweave changes only the attacker’s actual Blinded condition')


def pending_glamourweave(state, attack_id=None):
    """The immediately committed physical attack, with its original choices."""
    if not state.history:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_waaagh_models import PcWaaaghProof
    from towr.domain.pc_enchanted_drinks_models import PcEnchantedDrinkProof
    for row in reversed(state.history):
        proof = pc_melee_proof_event(row)
        if type(proof) is PcWaaaghProof or type(proof) is PcEnchantedDrinkProof and proof.speech == 'waaagh':
            continue
        if type(proof) is PcGlamourweaveProof and (attack_id is None or attack_id==proof.attack_id):
            return proof
        break
    return None


def committed_glamour_intent(state, actor, target, action_id):
    proof = pending_glamourweave(state, action_id)
    if proof is not None and (proof.intent.actor_id,proof.intent.target_id) == (actor,target):
        return proof.intent
    return None


def committed_glamour_target(state, actor, target):
    proof = pending_glamourweave(state)
    return proof is not None and (proof.intent.actor_id,proof.intent.target_id) == (actor,target)


def attack_glamourweave(state, intent, kind):
    if intent.vehicle_animal is not None:
        from towr.domain.pc_vehicle_traction_models import expected_vehicle_traction_exposure
        return expected_vehicle_traction_exposure(state,intent)
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_side
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    from towr.domain.pc_companion_models import mount_companion_actor_id
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    actor = mount_companion_actor_id(intent.actor_id) if intent.mount_attack else intent.actor_id
    target = intent.target_id
    from towr.domain.pc_platter_models import platter_prevents_violence
    if platter_prevents_violence(state,intent.actor_id,target):
        return None
    if not actor_has_talisman(state,target,TalismanKind.GLAMOURWEAVE):
        return None
    if pc_actor_side(state,actor) is pc_actor_side(state,target):
        return None
    body = portal_physical_body_id(state,actor)
    from towr.domain.pc_ongoing_lifetime_models import elapsed_spell_days
    if any(type(proof := pc_melee_proof_event(row)) is PcGlamourweaveProof
            and (proof.body_id,proof.bearer_id) == (body,target)
            and (state.source.battlefield is None or not elapsed_spell_days(state,proof.round_number))
            for row in state.history):
        return None
    conditions = pc_actor_injury(state,actor).conditions
    return PcGlamourweaveProof(intent.action_id,state.round_state.round_number,actor,body,target,kind,intent,conditions,
        conditions.with_condition(Condition.BLINDED))


def strike_glamourweave(state, request, *, immediate):
    if immediate:
        from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
        from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
        from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant
        from towr.domain.pc_swarm_models import SwarmStrikeGrant
        kind = (GlamourAttackKind.MONSTROSITY if type(request.decision) in (MonstrosityStrikeGrant,SwarmStrikeGrant)
            else GlamourAttackKind.INTERCEPTOR if type(request.decision) is PcInterceptorDecisionProof
            else GlamourAttackKind.STAND_AND_SHOOT if type(request.decision) is StandAndShootGrant
            else GlamourAttackKind.BASH)
        intent = request.weapon_intent
    else:
        from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
        kind = GlamourAttackKind.DEMIGRYPH
        intent = build_pc_explicit_attack_weapon_intent(state,request.actor_id,request.target_id,
            request.id,mount_attack=True)
    return attack_glamourweave(state,intent,kind)


def selected_glamour_strike(state, kind):
    if kind is GlamourAttackKind.ORDINARY:
        from towr.domain.turn_models import CombatActionKind
        from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        turn = state.round_state.active_turn
        if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
                or (turn.action_slots[-1].declaration.kind is not CombatActionKind.ATTACK
                    and current_pc_charge(state,turn.actor_id) is None)):
            return None
        from towr.domain.pc_screaming_skull_models import selected_skull_strike
        from towr.domain.pc_spatial_illusion_models import selected_beast_action
        if selected_skull_strike(state) is not None or selected_beast_action(state,paid=True) is not None:
            return None
        from towr.domain.pc_melee_result_models import build_pc_melee_attack, _ready
        _ready(state)
        intent = build_pc_attack_weapon_intent(state)
        build_pc_melee_attack(state,weapon_intent=intent)
        return attack_glamourweave(state,intent,kind)
    if kind is GlamourAttackKind.BASH:
        from towr.domain.pc_bash_attack_models import build_pc_bash_strike
        selected = build_pc_bash_strike(state)
    elif kind is GlamourAttackKind.MONSTROSITY:
        from towr.domain.pc_monstrosity_attack_models import build_pc_monstrosity_strike
        selected = build_pc_monstrosity_strike(state)
    elif kind is GlamourAttackKind.INTERCEPTOR:
        from towr.domain.pc_interceptor_models import build_pc_interceptor_strike
        selected = build_pc_interceptor_strike(state)
    elif kind is GlamourAttackKind.STAND_AND_SHOOT:
        from towr.domain.pc_stand_and_shoot_models import build_stand_and_shoot
        selected = build_stand_and_shoot(state)
    else:
        from towr.domain.pc_demigryph_models import build_pc_demigryph_strike
        selected = build_pc_demigryph_strike(state)
    return selected


def expected_glamourweave(state, kind):
    selected = selected_glamour_strike(state,kind)
    if kind is GlamourAttackKind.ORDINARY or selected is None:
        return selected
    return strike_glamourweave(state,selected[0],immediate=kind is not GlamourAttackKind.DEMIGRYPH)


def project_glamourweave(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update
    from towr.domain.pc_npc_champion_models import is_npc_champion, npc_champion_updates
    expected = expected_glamourweave(state,proof.kind)
    _same(proof,expected,'Glamourweave requires its exact actual attack, body, wearer and exposure')
    actor = proof.attacker_id
    injury = replace(pc_actor_injury(state,actor),conditions=proof.after)
    if actor in state.source.pc_activation_order:
        return dict(party=tuple(replace(row,injury=injury) if row.actor_id==actor else row for row in state.party))
    if is_npc_champion(state,actor):
        return npc_champion_updates(state,actor,injury=injury)
    return pc_actor_npc_update(state,actor,injury=injury)


def validate_glamourweave_order(state, proof):
    pending = pending_glamourweave(state)
    if pending is None:
        return
    if pending.kind is GlamourAttackKind.ORDINARY:
        from towr.domain.pc_waaagh_models import PcWaaaghProof
        from towr.domain.pc_enchanted_drinks_models import PcEnchantedDrinkProof
        if type(proof) is PcWaaaghProof and proof.attack_intent == pending.intent:
            return
        if (type(proof) is PcEnchantedDrinkProof and proof.speech == 'waaagh'
                and proof.actor_id == pending.intent.actor_id):
            return
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    if (type(proof) not in pc_kernel_attack_types()
            or proof.weapon_intent != pending.intent):
        raise ValueError('Glamourweave exposure must be followed by its actual committed attack')

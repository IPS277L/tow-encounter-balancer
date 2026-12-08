"""Second Melee action from an actual Throwing attack during Charge (PG79)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.injury_models import injury_is_defeated
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.test_models import Skill
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind,
    CombatActionSlotRequest, QUICK_THROW_RULE_ID,
)
from towr.domain.weapon_use_models import WeaponUse

if TYPE_CHECKING:
    from towr.domain.action_execution_models import AttackActionExecutionRequest, AttackActionExecutionResult
    from towr.domain.pc_bash_weapon_models import BashWeaponSelection


@dataclass(frozen=True, slots=True)
class QuickThrowGrant:
    slot_request_id: str
    talent: AcquiredTalent
    throw_request: AttackActionExecutionRequest
    throw_execution: AttackActionExecutionResult
    throwing_weapon: WeaponUse
    target_id: str
    selection: BashWeaponSelection

    def __post_init__(self):
        from towr.domain.action_execution_models import AttackActionExecutionRequest, AttackActionExecutionResult
        from towr.domain.pc_bash_weapon_models import BashWeaponSelection
        if (type(self.slot_request_id) is not str or not self.slot_request_id.strip()
                or type(self.target_id) is not str or not self.target_id.strip()):
            raise TypeError('Quick Throw requires exact reservation and target IDs')
        for value, expected in ((self.talent, AcquiredTalent), (self.throw_request, AttackActionExecutionRequest),
                (self.throw_execution, AttackActionExecutionResult), (self.throwing_weapon, WeaponUse),
                (self.selection, BashWeaponSelection)):
            if type(value) is not expected:
                raise TypeError('Quick Throw requires the actual acquisition, Charge attack and Melee equipment')
            replace(value)
        if (self.talent.id is not TalentId.QUICK_THROW
                or self.throw_request.charge_movement is None or self.throw_request.mount_attacker is not None
                or self.throw_request.slot_index != 1 or self.throw_execution.slot_index != 1
                or self.throw_execution.request_id != self.throw_request.id
                or self.throw_execution.actor_id != self.actor_id
                or self.throw_execution.target_id != self.throw_request.target_id
                or self.throw_execution.resolution.request_id != self.throw_request.kernel_request.id
                or self.throwing_weapon.actor_id != self.actor_id or self.throwing_weapon.skill is not Skill.THROWING
                or self.selection.use.actor_id != self.actor_id or self.target_id == self.actor_id):
            raise ValueError('Quick Throw must follow this actor’s executed Charge Throwing attack')

    @property
    def actor_id(self):
        return self.throw_request.actor_id

    @property
    def round_number(self):
        return self.throw_request.state.round_number

    @property
    def first_execution(self):
        return self.throw_execution.slot.execution


def build_pc_quick_throw_slot(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_bash_weapon_models import select_bash_weapon
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_action_id
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.talent_actor_models import actor_acquired_talents

    turn = state.round_state.active_turn
    if (turn is None or len(turn.action_slots) != 1 or not turn.action_slots[0].executed
            or turn.action_slots[0].declaration.manoeuvre is None
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):
        return None
    actor = turn.actor_id
    talent = next((entry for entry in actor_acquired_talents(state, actor)
        if entry.id is TalentId.QUICK_THROW), None)
    if talent is None:
        return None
    injury = pc_actor_injury(state, actor)
    if injury_is_defeated(injury) or any(injury.conditions.has(value) for value in (
            Condition.DEFENCELESS, Condition.BROKEN)):
        return None
    first = next((row for row in reversed(state.history) if type(row) is PcAttackProof
        and row.execution.slot.execution == turn.action_slots[0].execution), None)
    if (first is None or first.request.charge_movement is None
            or first.weapon_intent.attack_skill is not Skill.THROWING
            or (first.throwing_inventory is None and first.weighted_net_landing is None)):
        return None
    enemies = _enemies(state, actor)
    ordered = tuple(sorted(enemies, key=lambda target: target != first.request.target_id))
    for target in ordered:
        if pc_enemy_range(state, actor, target) is not RangedWeaponRange.CLOSE:
            continue
        selection = select_bash_weapon(state, actor, target)
        if selection is None:
            continue
        identifier = pc_melee_action_id(state, actor) + ':quick-throw:reserve'
        grant = QuickThrowGrant(identifier, talent, first.request, first.execution,
            first.weapon_intent.attack_use, target, selection)
        return CombatActionSlotRequest(identifier, state.round_state, actor,
            CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.ABILITY,
            QUICK_THROW_RULE_ID, quick_throw=grant)
    return None


def pending_quick_throw(state):
    turn = state.round_state.active_turn
    if turn is None or len(turn.action_slots) != 2 or turn.action_slots[-1].closed:
        return None
    return turn.action_slots[-1].quick_throw


def expected_quick_throw_pc_swap(state):
    grant = pending_quick_throw(state)
    if grant is None or grant.actor_id not in state.source.pc_activation_order:
        return None
    actor = grant.actor_id
    inventory = state.participant(actor).weapon_inventory
    selection = grant.selection
    transition = selection.equip
    if transition is None:
        if inventory.active_item_id == selection.use.primary_item_id:
            return None
        after = replace(inventory, active_item_id=selection.use.primary_item_id)
        before = inventory
    else:
        if inventory != transition.before:
            return None
        before, after = transition.before, transition.after
    from towr.domain.pc_tactical_models import PcTacticalChoice
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    choice = PcTacticalChoice(actor, CombatActionKind.ATTACK, grant.target_id, None,
        selection.utility, 'quick_throw', weapon_item_id=after.active_item_id)
    return PcWeaponSwapProof(actor, grant.slot_request_id, before, after, choice,
        round_number=grant.round_number)


def expected_quick_throw_npc_equip(state):
    grant = pending_quick_throw(state)
    if grant is None or grant.actor_id in state.source.pc_activation_order:
        return None
    from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
    from towr.domain.weapon_equip_models import WeaponEquipTransition
    inventory = state.enemy(grant.actor_id).state.weapon_inventory
    selection = grant.selection
    if selection.equip is not None:
        return PcNpcWeaponEquipProof(selection.equip) if inventory == selection.equip.before else None
    if inventory.active_item_id != selection.use.primary_item_id:
        after = replace(inventory, active_item_id=selection.use.primary_item_id)
        return PcNpcWeaponEquipProof(WeaponEquipTransition(grant.actor_id, grant.round_number, inventory, after))
    return None

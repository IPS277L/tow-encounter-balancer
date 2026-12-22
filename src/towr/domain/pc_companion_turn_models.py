"""The chosen passive mount policy uses real turns, never extra attacks (PG124).

Only a source-admitted, retained mount gets these turns. Standard Recover
changes its own Conditions; waiting changes only the actual combat clock.
"""
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_profile_critical_models import PcProfileCriticalProof

from towr.domain.condition_models import Condition
from towr.domain.pc_actor_models import pc_companion, pc_companion_turn_eligible, pc_actor_injury, pc_opponent_ids
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverConditionTarget, RecoverMode, RecoverStandardChoice
from towr.domain.magic_models import WizardMagicState
from towr.domain.turn_models import CombatTurnEndResult


COMPANION_WAIT_RULE_ID = 'RULE-MOUNT-001:gm-wait-policy'


def _active_companion(state):
    turn = state.round_state.active_turn
    if turn is None or pc_companion(state, turn.actor_id) is None:
        return None
    if not pc_companion_turn_eligible(state, turn.actor_id):
        raise ValueError('companion cannot take a turn before its admitted next round')
    return turn.actor_id


def companion_recover_needed(state, actor):
    row = pc_companion(state, actor)
    if row is None or not pc_companion_turn_eligible(state, actor):
        return False
    conditions = row.snapshot.state.injury.conditions
    if conditions.has(Condition.BROKEN):
        from towr.domain.pc_broken_battlefield_models import rally_recover_selected
        if rally_recover_selected(state, actor):
            return True
    return not conditions.has(Condition.DEFENCELESS) and any(conditions.has(condition)
        for condition in (Condition.PRONE, Condition.STAGGERED))


def companion_uses_recovery_turn(state):
    """Use the animal's existing own-body Recover owner, including a real command."""
    actor=_active_companion(state)
    if actor is None:return False
    from towr.domain.pc_fight_as_one_models import pending_mounted_extra
    if pending_mounted_extra(state,actor) is not None:return False
    from towr.domain.pc_beast_command_models import pc_beast_command,pc_beast_selected_action
    from towr.domain.turn_models import CombatActionKind
    if pc_companion(state,actor).snapshot.definition.monstrosity is not None and pc_beast_command(state,actor) is None:
        from towr.domain.pc_monster_breath_models import selected_monster_breath
        if selected_monster_breath(state) is not None:return False
        return (turn.action_slots[-1].declaration.kind is CombatActionKind.RECOVER if (turn:=state.round_state.active_turn).action_slots
            else _monster_recover_selected(state,actor))
    if pc_beast_command(state,actor) is None:return True
    turn=state.round_state.active_turn
    return (turn.action_slots[-1].declaration.kind is CombatActionKind.RECOVER if turn.action_slots
        else pc_beast_selected_action(state) is CombatActionKind.RECOVER)


def _monster_recover_selected(state,actor):
    if pc_companion(state,actor).snapshot.definition.monstrosity is None:return False
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_npc_recover_selected
    return companion_recover_needed(state,actor) or pc_battlefield_npc_recover_selected(state)


def _command_selects_standard_recover(state,actor):
    from towr.domain.pc_beast_command_models import pc_beast_command,pc_beast_selected_action
    from towr.domain.turn_models import CombatActionKind
    return (pc_beast_command(state,actor) is not None
        and not pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS)
        and pc_beast_selected_action(state) is CombatActionKind.RECOVER)


def build_companion_recover(state):
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    actor = _active_companion(state)
    if actor is None or not (companion_recover_needed(state,actor) or _command_selects_standard_recover(state,actor) or _monster_recover_selected(state,actor)):
        raise ValueError('no actual companion standard Recover is selected')
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    conditions = pc_actor_injury(state, actor).conditions
    def target(condition):
        return RecoverConditionTarget(actor, conditions, None) if conditions.has(condition) else None
    close_enemy = any(battlefield_range(state.battlefield, actor, enemy) is RangedWeaponRange.CLOSE
        for enemy in pc_opponent_ids(state, actor))
    return RecoverActionExecutionRequest(pc_melee_action_id(state, actor) + ':companion:recover',
        state.round_state, actor, conditions, close_enemy, 1, RecoverMode.STANDARD,
        RecoverStandardChoice(WizardMagicState(), staggered_target=target(Condition.STAGGERED),
            prone_target=dwellers_prone_target(state, target(Condition.PRONE))))


@dataclass(frozen=True, slots=True)
class PcCompanionWaitProof:
    result: CombatTurnEndResult
    critical: 'PcProfileCriticalProof|None'=None

    def __post_init__(self):
        if type(self.result) is not CombatTurnEndResult:
            raise TypeError('companion wait requires its exact actual turn receipt')
        replace(self.result)


def expected_companion_wait(state):
    actor = _active_companion(state)
    if actor is None or state.round_state.active_turn.action_slots or companion_recover_needed(state, actor):
        return None
    if pc_companion(state,actor).snapshot.definition.monstrosity is not None:return None
    from towr.domain.pc_beast_command_models import pc_beast_command
    from towr.domain.pc_condition_recover_models import selected_transient_recover
    if pc_beast_command(state,actor) is not None or selected_transient_recover(state) is not None:return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    clock = replace(state.round_state, active_turn=None,
        completed_turn_entity_ids=(*state.round_state.completed_turn_entity_ids, actor))
    return PcCompanionWaitProof(CombatTurnEndResult(pc_melee_action_id(state, actor) + ':end', clock,
        state.round_state.active_turn, clock.next_side, clock.round_complete,
        ('RULE-COMBAT-001:rounds-sides-turns', COMPANION_WAIT_RULE_ID)))


def project_companion_turn(state, proof):
    return _project_companion_turn(state,proof,lambda **updates:replace(state,**updates))


def project_companion_turn_updates(state,proof):
    """The same passive policy for a source-bound enclosing native owner."""
    return _project_companion_turn(state,proof,lambda **updates:updates)


def _project_companion_turn(state,proof,materialize):
    """Admit only the agreed passive policy against the complete current clock."""
    from towr.domain.pc_melee_result_models import pc_melee_action_id, validate_pc_melee_source_types
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldRecoverProof, battlefield_recovered_injury
    from towr.domain.pc_actor_models import pc_actor_npc_update
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
    from towr.domain.pc_melee_result_models import PcTurnEndProof
    from towr.domain.turn_models import CombatActionSlotResult, CombatActionSlotRequest, CombatActionDeclaration, CombatActionKind, ActionSlotGrant
    from towr.rules.turn_resolution import reserve_combat_action_slot, end_combat_turn
    from towr.domain.turn_models import CombatTurnEndRequest
    actor = _active_companion(state)
    if actor is None or state.pending or state.pending_wound is not None:
        raise ValueError('companion turn requires its actual actor and closed mandatory work')
    turn = state.round_state.active_turn
    updates = {}
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof, build_condition_recover, project_condition_recover
    if build_condition_recover(state) is not None:
        if type(proof) is not PcConditionRecoverProof:
            raise ValueError('companion must resolve its selected Condition Recover')
        return materialize(history=(*state.history,proof),**project_condition_recover(state,proof))
    if type(proof) is PcCompanionWaitProof:
        expected = expected_companion_wait(state)
        if expected is not None:
            from towr.domain.pc_profile_critical_models import project_pc_profile_critical
            after=project_pc_profile_critical(state,proof.critical)
            updates=pc_actor_npc_update(state,actor,injury=after)
            expected=replace(expected,critical=proof.critical)
        clock = proof.result.state
    elif type(proof) is CombatActionSlotResult:
        from towr.domain.pc_condition_recover_models import selected_transient_recover
        if turn.action_slots or not (companion_recover_needed(state,actor)
                or _command_selects_standard_recover(state,actor) or _monster_recover_selected(state,actor)
                or selected_transient_recover(state) is not None):
            raise ValueError('passive companion may reserve only one necessary Recover')
        expected = reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state, actor)+':reserve',
            state.round_state, actor, CombatActionDeclaration(CombatActionKind.RECOVER), ActionSlotGrant.STANDARD))
        clock = expected.state
    elif type(proof) is PcBattlefieldRecoverProof:
        request = build_companion_recover(state)
        result = expected_pc_standard_recover(request)
        before = pc_actor_injury(state, actor)
        after = battlefield_recovered_injury(before, result)
        expected = PcBattlefieldRecoverProof(request, result, before, after)
        clock = result.round_state
        updates = pc_actor_npc_update(state, actor, injury=after)
    elif type(proof) is PcTurnEndProof:
        if not turn.action_slots or any(not slot.executed for slot in turn.action_slots):
            raise ValueError('companion end must finish its one real Recover')
        result = end_combat_turn(CombatTurnEndRequest(pc_melee_action_id(state, actor)+':end', state.round_state, actor))
        from towr.domain.pc_profile_critical_models import project_pc_profile_critical
        after=project_pc_profile_critical(state,proof.critical)
        updates=pc_actor_npc_update(state,actor,injury=after)
        expected = PcTurnEndProof(result, None, proof.critical)
        clock = result.state
    else:
        raise ValueError('passive companion may only wait or perform self Recover')
    if expected is None or type(proof) is not type(expected) or proof != expected:
        raise ValueError('companion turn receipt changed its actual policy, source, benefit or clock')
    validate_pc_melee_source_types(proof, expected)
    return materialize(history=(*state.history, proof), round_state=clock, **updates)

"""Natural White Wolf Tests and conservative own-turn choices, GM1.1 VII136.

Actual movement and Recover use their ordinary owners. This module does not
borrow a summoner's equipment, Skills, Fate, mount or source-only NPC policy.
"""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.magic_models import WizardMagicState
from towr.domain.pc_summoned_attack_models import pc_wolf_current_body,pc_wolf_turn_eligible
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverConditionTarget, RecoverMode, RecoverStandardChoice,
)
from towr.domain.test_models import DiceModifier, InlineProfile, QualityModifier, Skill, TestQuality, TestRequest
from towr.domain.turn_models import CombatActionKind


def summon_test_request(state, actor: str, test_id: str, skill: Skill, *, attack: bool=False,
        oppose_attack: bool=False, attacker_id: str | None=None, incoming_attack_skill: Skill | None=None,
        dice_modifiers: tuple[DiceModifier, ...]=()) -> TestRequest:
    if type(test_id) is not str or not test_id.strip() or type(skill) is not Skill:
        raise TypeError('summoned Test requires its exact identifier and Skill')
    if type(attack) is not bool or type(oppose_attack) is not bool:
        raise TypeError('summoned Test context requires exact actual bool facts')
    if attack and oppose_attack:
        raise ValueError('one summoned Test cannot be both the attack and its Protection')
    if (type(dice_modifiers) is not tuple
            or any(type(modifier) is not DiceModifier for modifier in dice_modifiers)):
        raise TypeError('summoned Test retains its actual immutable additional modifiers')
    for modifier in dice_modifiers:
        replace(modifier)
    if incoming_attack_skill is not None and type(incoming_attack_skill) is not Skill:
        raise TypeError('summoned Protection requires the actual incoming typed Skill')
    row = pc_wolf_current_body(state, actor)
    if row is None:
        raise ValueError('summoned Test requires its actual present creature source')
    profile = row.source.profile
    characteristic = profile.characteristic_for_skill(skill)
    if characteristic < 1:
        raise ValueError('this creature has no usable Characteristic for the requested Test')
    from towr.domain.pc_magic_models import PcMagicModifier
    if type(state.magic_modifiers) is not tuple or any(type(modifier) is not PcMagicModifier
            for modifier in state.magic_modifiers):
        raise TypeError('summoned Tests require their actual typed magic modifier bank')
    for modifier in state.magic_modifiers:
        replace(modifier)
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    dice, qualities = pc_ongoing_test_modifiers(state, actor, skill)
    modifiers = (*dice_modifiers, *dice)
    if attacker_id is not None:
        from towr.domain.pc_actor_models import pc_actor_side
        pc_actor_side(state, attacker_id)
        if not oppose_attack or incoming_attack_skill is None:
            raise ValueError('Deep Formation context belongs to a concrete opposing Attack')
        from towr.domain.pc_deep_formation_models import deep_formation_modifiers
        modifiers = (*modifiers, *deep_formation_modifiers(state, actor, attacker_id, incoming_attack_skill))
    conditions = row.snapshot.state.injury.conditions
    if conditions.has(Condition.DRAINED):
        modifiers = tuple(modifier for modifier in modifiers if modifier.amount <= 0)
        qualities = tuple(modifier for modifier in qualities if modifier.quality is not TestQuality.GLORIOUS)
    if conditions.has(Condition.BLINDED) and skill not in (Skill.ENDURANCE, Skill.WILLPOWER):
        qualities = (*qualities, QualityModifier('RULE-HEALTH-008:blinded', TestQuality.GRIM))
    return TestRequest(test_id, InlineProfile(characteristic, profile.skill_rating(skill)),
        modifiers, qualities)


def _active_summon(state):
    turn = state.round_state.active_turn
    row = None if turn is None else pc_wolf_current_body(state, turn.actor_id)
    if row is None:
        return None
    if (not pc_wolf_turn_eligible(state, turn.actor_id)
            or state.round_state.participant_for(turn.actor_id).side is not row.snapshot.state.side
            or turn.side is not row.snapshot.state.side):
        raise ValueError('summoned action requires this actual living creature own admitted turn')
    return row


def _restraint_recover_selected(state):
    from towr.domain.pc_melee_result_models import pc_melee_briarroot_recovery,pc_melee_net_recovery
    if pc_melee_briarroot_recovery(state) is not None:
        return True
    recovery=pc_melee_net_recovery(state) if state.weighted_nets else None
    return recovery is not None and not recovery.requires_approach


def pc_summon_selected_action(state) -> CombatActionKind | None:
    row = _active_summon(state)
    if row is None:
        return None
    actor = row.source.actor_id
    from towr.domain.pc_battlefield_manoeuvre_models import (
        current_pc_charge, proposed_pc_battlefield_manoeuvre,
    )
    if current_pc_charge(state, actor) is not None:
        return CombatActionKind.ATTACK
    turn = state.round_state.active_turn
    if turn.action_slots and not turn.action_slots[-1].closed:
        return turn.action_slots[-1].declaration.kind
    if _restraint_recover_selected(state):
        return CombatActionKind.RECOVER
    conditions = row.snapshot.state.injury.conditions
    if any(conditions.has(condition) for condition in (Condition.PRONE, Condition.STAGGERED)):
        return CombatActionKind.RECOVER
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected, pc_broken_standard_recover_selected
    if pc_broken_run_selected(state):
        return CombatActionKind.MANOEUVRE
    if pc_broken_standard_recover_selected(state):
        return CombatActionKind.RECOVER
    from towr.domain.pc_condition_recover_models import selected_transient_recover
    if selected_transient_recover(state) is not None:
        return CombatActionKind.RECOVER
    if proposed_pc_battlefield_manoeuvre(state) is not None:
        return CombatActionKind.MANOEUVRE
    from towr.domain.pc_battlefield_movement_models import _enemies, pc_battlefield_attack_available
    if not conditions.has(Condition.BROKEN) and any(
            pc_battlefield_attack_available(state, actor, target) for target in _enemies(state, actor)):
        return CombatActionKind.ATTACK
    return CombatActionKind.RECOVER


def build_pc_summon_recover(state) -> RecoverActionExecutionRequest:
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    row = _active_summon(state)
    if row is None or pc_summon_selected_action(state) is not CombatActionKind.RECOVER:
        raise ValueError('no actual summoned self Recover is selected')
    if _restraint_recover_selected(state):
        raise ValueError('selected summoned restraint Recover requires its actual Brawn release proof')
    actor = row.source.actor_id
    conditions = row.snapshot.state.injury.conditions
    if conditions.has(Condition.DEFENCELESS):
        raise ValueError('a Defenceless summoned creature cannot perform a voluntary Recover')
    from towr.domain.pc_actor_models import pc_opponent_ids
    opponents = pc_opponent_ids(state, actor)
    spatial = None if state.battlefield is None else state.battlefield.spatial
    enemy_in_zone = bool(opponents) if spatial is None else any(
        spatial.placement_for(target).zone_id == spatial.placement_for(actor).zone_id for target in opponents)
    def target(condition):
        return RecoverConditionTarget(actor, conditions, None) if conditions.has(condition) else None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return RecoverActionExecutionRequest(pc_melee_action_id(state, actor)+':summon:recover',
        state.round_state, actor, conditions, enemy_in_zone, 1, RecoverMode.STANDARD,
        RecoverStandardChoice(WizardMagicState(), staggered_target=target(Condition.STAGGERED),
            prone_target=dwellers_prone_target(state, target(Condition.PRONE))))

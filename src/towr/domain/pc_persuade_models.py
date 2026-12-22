"""Declared social persuasion in battle (PG1.4 V129, GM1.1 VII98)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.skill_improvise_models import SkillImproviseActionExecutionRequest, SkillImproviseActionExecutionResult, SkillImproviseApproach
from towr.domain.test_models import DiceModifier, OpposedSide, OpposedTestRequest, Skill
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.pc_social_expectation_models import PcSocialStanding

PERSUADE_RULE_ID = 'RULE-SOCIAL-003:persuade'


class PersuadeOutcome(str, Enum):
    AGREEMENT = 'agreement'
    WITHDRAW = 'withdraw'


@dataclass(frozen=True, slots=True)
class PcPersuadeOpportunity:
    id: str
    actor_id: str
    target_id: str
    round_number: int
    gm_confirmation_id: str
    reason: str
    skill: Skill
    outcome: PersuadeOutcome = PersuadeOutcome.AGREEMENT
    opposed: bool = True
    dice_modifier: int = 0
    bribe_confirmed: bool = False

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.id, self.actor_id, self.target_id, self.gm_confirmation_id, self.reason)) or self.actor_id == self.target_id:
            raise ValueError('Persuade needs an actual speaker, NPC, reason and GM permission')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Persuade needs its actual round')
        if type(self.skill) is not Skill or self.skill not in (Skill.CHARM, Skill.LEADERSHIP):
            raise ValueError('Persuade uses Charm or Leadership')
        if type(self.outcome) is not PersuadeOutcome or type(self.opposed) is not bool or type(self.bribe_confirmed) is not bool or type(self.dice_modifier) is not int:
            raise TypeError('Persuade requires exact GM outcome, opposition, bribe and difficulty facts')


def validate_persuade_scene(scene, pc_ids, npc_ids, max_rounds, *, profiles, definitions):
    if scene is None:
        return
    from towr.domain.pc_distraction_models import distract_skill_profile
    rows = scene.persuade_opportunities
    if type(rows) is not tuple or any(type(row) is not PcPersuadeOpportunity for row in rows):
        raise TypeError('Persuade requires exact immutable declarations')
    if len({row.id for row in rows}) != len(rows):
        raise ValueError('Persuade opportunity IDs must be distinct')
    for row in rows:
        replace(row)
        if row.actor_id not in (*pc_ids, *npc_ids) or row.target_id not in npc_ids or row.round_number > max_rounds:
            raise ValueError('Persuade may target only an actual NPC in the confirmed round')
        for actor, skill in ((row.actor_id, row.skill), (row.target_id, Skill.WILLPOWER if row.opposed else None)):
            if actor in profiles and skill is not None:
                distract_skill_profile(profiles[actor], skill, definition=definitions.get(actor))


def persuade_declaration(offer):
    return CombatActionDeclaration(CombatActionKind.IMPROVISE, improvise_kind=ImproviseKind.SKILL,
        improvise_approach_id=PERSUADE_RULE_ID + ':' + offer.id)


def selected_persuade(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.persuade_opportunities or turn is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None or state.ongoing_dispel_window is not None
            or state.interceptions):
        return None
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.pc_hold_line_models import _can_command, _heard
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_bilocation_combat import active_bilocation_channel, bilocation_body_targets
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_apparition_models import apparition_fleeing
    from towr.domain.pc_gullet_models import gullet_containment
    from towr.domain.pc_pit_of_despair_models import pit_burial
    actor = turn.actor_id
    if (active_bilocation_channel(state) is not None or not _can_command(state, actor) or apparition_fleeing(state, actor)
            or gullet_containment(state, actor) is not None or pit_burial(state, actor) is not None):
        return None
    active = pc_combatant_actor_ids(state)
    used = {event.offer.id for row in state.history if type(event := pc_melee_proof_event(row)) is PcPersuadeProof}
    for offer in scene.persuade_opportunities:
        if (offer.id in used or offer.actor_id != actor or offer.round_number != state.round_state.round_number
                or offer.target_id not in active or not _available_body(state, offer.target_id)
                or not _heard(state, actor, offer.target_id)):
            continue
        if turn.action_slots and (turn.action_slots[-1].closed or turn.action_slots[-1].declaration != persuade_declaration(offer)):
            continue
        # A living withdrawal must be a whole ordinary independent participant.
        if offer.outcome is PersuadeOutcome.WITHDRAW:
            from towr.domain.pc_mount_models import pc_is_mounted
            from towr.domain.pc_vehicle_models import actor_combat_vehicle
            if (bilocation_body_targets(state, offer.target_id) or pc_is_mounted(state, offer.target_id)
                    or actor_combat_vehicle(state, offer.target_id) is not None
                    or gullet_containment(state, offer.target_id) is not None or pit_burial(state, offer.target_id) is not None
                    or any(row.source.owner_id == offer.target_id for row in state.pets)):
                continue
        return offer
    return None


def prepare_persuade(state, offer):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test, _scrutiny_tie_break
    from towr.domain.pc_social_expectation_models import pc_social_standing, social_expectation_test
    from towr.domain.pc_social_illusion_models import modify_social_illusion_test
    from towr.domain.pc_npc_psychology_models import heard_it_all_before_test
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    actor, target = offer.actor_id, offer.target_id
    identifier = pc_melee_action_id(state, actor) + ':persuade:' + offer.id
    standing = pc_social_standing(state, actor, target, offer.id, offer.skill)
    test = _social_test(state, actor, identifier + ':test', offer.skill, target, sight_required=False)
    test = social_expectation_test(test, standing)
    test = modify_social_illusion_test(state, actor, target, offer.id, offer.skill, test)
    test = heard_it_all_before_test(state, test, ((target, offer.bribe_confirmed),))
    if offer.dice_modifier:
        from towr.domain.condition_models import Condition
        if offer.dice_modifier < 0 or not pc_actor_injury(state, actor).conditions.has(Condition.DRAINED):
            test = replace(test, dice_modifiers=(*test.dice_modifiers, DiceModifier(PERSUADE_RULE_ID, offer.dice_modifier)))
    test = prepare_luckstone_test(state, actor, test)
    if offer.opposed:
        opposition = _social_test(state, target, identifier + ':opposition', Skill.WILLPOWER, actor, sight_required=False)
        opposition = prepare_luckstone_test(state, target, opposition)
        test = OpposedTestRequest(identifier + ':opposed', test, opposition,
            _scrutiny_tie_break(state, actor, target, initiator_skill=offer.skill, opponent_skill=Skill.WILLPOWER))
    return SkillImproviseActionExecutionRequest(identifier, state.round_state, actor,
        pc_actor_injury(state, actor).conditions, len(state.round_state.active_turn.action_slots),
        SkillImproviseApproach(persuade_declaration(offer).improvise_approach_id, offer.skill), test), standing


@dataclass(frozen=True, slots=True)
class PcPersuadeProof:
    offer: PcPersuadeOpportunity
    execution: SkillImproviseActionExecutionResult
    social_standing: PcSocialStanding | None
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def id(self): return self.execution.request_id

    @property
    def actor_id(self): return self.offer.actor_id

    @property
    def successful(self):
        result = self.execution.test_result
        return result.winner is OpposedSide.INITIATOR if self.offer.opposed else result.succeeded

    @property
    def withdrew(self): return self.successful and self.offer.outcome is PersuadeOutcome.WITHDRAW

    @property
    def tests(self):
        test, result = self.execution.source_request.test, self.execution.test_result
        if self.offer.opposed:
            return ((self.actor_id, test.initiator, result.initiator), (self.offer.target_id, test.opponent, result.opponent))
        return ((self.actor_id, test, result),)


def persuaded_withdrawals(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return tuple(event.offer.target_id for row in state.history if type(event := pc_melee_proof_event(row)) is PcPersuadeProof and event.withdrew)


def project_persuade(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.rules.skill_improvise_resolution import prepare_skill_improvise, complete_skill_improvise
    from towr.rules.opposed_test import complete_opposed_test
    offer = selected_persuade(state)
    if offer is None or offer != proof.offer:
        raise ValueError('Persuade needs its actual unused declaration')
    request, standing = prepare_persuade(state, offer)
    slot = prepare_skill_improvise(request)
    updates = {}
    result = proof.execution.test_result
    if offer.opposed:
        test = request.test
        left = project_distract_test(state, updates, offer.actor_id, offer.skill, test.initiator, result.initiator,
            proof.decline, proof.glorious, action=CombatActionKind.IMPROVISE)
        right = project_distract_test(state, updates, offer.target_id, Skill.WILLPOWER, test.opponent, result.opponent, None, None)
        test = replace(test, initiator=left, opponent=right)
        result = complete_opposed_test(test, result.initiator, result.opponent)
    else:
        test = project_distract_test(state, updates, offer.actor_id, offer.skill, request.test, result,
            proof.decline, proof.glorious, action=CombatActionKind.IMPROVISE)
    execution = complete_skill_improvise(replace(request, test=test), result, slot)
    _same(proof, PcPersuadeProof(offer, execution, standing, proof.decline, proof.glorious),
        'Persuade changed its actual Test, cost or agreement')
    updates['round_state'] = execution.round_state
    if proof.withdrew:
        from towr.domain._pc_warped_form_projection import _exclude
        from towr.domain.pc_summon_models import summon_expired_battlefield
        updates['round_state'] = _exclude(execution.round_state, offer.target_id)
        updates['battlefield'] = summon_expired_battlefield(state.battlefield, (offer.target_id,))
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers, proof)
    return updates

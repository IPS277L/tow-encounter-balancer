"""One actual verbal group Test and its target-specific distraction sources."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import (
    Condition, ConditionApplicationRequest, ConditionApplicationResult, EffectClassification,
)
from towr.domain.distraction_models import DISTRACT_RULE_ID, DistractOpportunity, GroupDistractOpportunity
from towr.domain.skill_improvise_models import (
    SkillImproviseActionExecutionRequest, SkillImproviseActionExecutionResult, SkillImproviseApproach,
)
from towr.domain.test_models import DiceModifier
from towr.domain.turn_models import CombatActionKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline


@dataclass(frozen=True, slots=True)
class PcGroupDistractEffect:
    offer: DistractOpportunity
    application: ConditionApplicationResult
    focus_initially_visible: bool

    @property
    def id(self):
        return self.application.request_id

    @property
    def actor_id(self):
        return self.offer.actor_id

    @property
    def target_id(self):
        return self.offer.target_id


@dataclass(frozen=True, slots=True)
class PcGroupDistractProof:
    offer: GroupDistractOpportunity
    execution: SkillImproviseActionExecutionResult
    effects: tuple[PcGroupDistractEffect, ...]
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def id(self):
        return self.execution.request_id

    @property
    def actor_id(self):
        return self.offer.actor_id

    @property
    def tests(self):
        return ((self.actor_id,self.execution.source_request.test,self.execution.test_result),)


def heard_distract_audience(state, offer, available):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_hold_line_models import _heard
    return tuple(member for member in offer.audience if member.target_id in available
        and not pc_actor_injury(state,member.target_id).conditions.has(Condition.DEFENCELESS)
        and _heard(state,offer.actor_id,member.target_id))


def prepare_group_distract(state, offer):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import distract_declaration
    from towr.domain.pc_distract_help_models import distract_test_id
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    actor = offer.actor_id
    identifier = pc_melee_action_id(state,actor)+':distract:'+offer.id
    test = _social_test(state,actor,distract_test_id(state,offer),offer.skill,None,
        sight_required=False,assisted=True)
    if offer.difficulty:
        test = replace(test,dice_modifiers=(*test.dice_modifiers,
            DiceModifier(DISTRACT_RULE_ID+':gm-difficulty',offer.difficulty)))
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_npc_psychology_models import heard_it_all_before_test
    available = set(pc_active_actor_ids(state)) & {row.entity_id for row in state.round_state.participants}
    test = heard_it_all_before_test(state,test,tuple((member.target_id,member.bribe_confirmed)
        for member in heard_distract_audience(state,offer,available)))
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    test = prepare_luckstone_test(state,actor,test)
    return SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,
        pc_actor_injury(state,actor).conditions,len(state.round_state.active_turn.action_slots),
        SkillImproviseApproach(distract_declaration(offer).improvise_approach_id,offer.skill),test)


def group_distract_effects(state, offer, execution):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_distraction_models import distract_focus_visible
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    from towr.rules.condition_effect_resolution import resolve_condition_application
    available = set(pc_active_actor_ids(state)) & {row.entity_id for row in state.round_state.participants}
    effects = []
    for member in heard_distract_audience(state,offer,available):
        if execution.test_result.effective_successes < member.minimum_successes:
            continue
        target = member.target_id
        focus = DistractOpportunity(offer.id,offer.actor_id,target,offer.skill,offer.round_number,
            bribe_confirmed=member.bribe_confirmed)
        application = resolve_condition_application(ConditionApplicationRequest(
            f'{execution.request_id}:condition:{len(target)}:{target}',pc_actor_injury(state,target).conditions,
            Condition.DISTRACTED,DISTRACT_RULE_ID,EffectClassification.PSYCHOLOGICAL,
            pc_undead_psychological_immunities(state,target)))
        effects.append(PcGroupDistractEffect(focus,application,distract_focus_visible(state,focus)))
    return tuple(effects)


def project_group_distract(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test, selected_pc_distract
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise
    offer = selected_pc_distract(state)
    if type(offer) is not GroupDistractOpportunity:
        raise ValueError('group Distract needs its actual unused scene opportunity')
    _same(proof.offer,offer,'group Distract changed its confirmed audience or thresholds')
    request = prepare_group_distract(state,offer)
    slot = prepare_skill_improvise(request)
    roll = proof.execution.test_result
    updates = {}
    effective = project_distract_test(state,updates,offer.actor_id,offer.skill,request.test,roll,
        proof.decline,proof.glorious,action=CombatActionKind.IMPROVISE)
    canonical = complete_skill_improvise(replace(request,test=effective),roll,slot)
    _same(proof.execution,canonical,'group Distract changed its actual Test or action cost')
    effects = group_distract_effects(MorrPhysicalView(state,updates),offer,canonical)
    _same(proof.effects,effects,'group Distract changed its actual outcomes')
    affected = set()
    for effect in effects:
        if effect.application.blocked:
            continue
        target = effect.target_id
        injury = pc_actor_injury(MorrPhysicalView(state,updates),target)
        _put_injury(state,updates,target,replace(injury,conditions=effect.application.state))
        affected.add(target)
    if affected:
        updates['npc_distractions'] = tuple(row for row in state.npc_distractions if row.actor_id not in affected)
    updates['round_state'] = canonical.round_state
    return updates

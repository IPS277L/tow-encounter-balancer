"""Ordinary Help for one announced, rolled Insight."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.pc_investigation_models import (
    InvestigationKind, PcInvestigationOpportunity, attainable_investigation, investigation_test_id,
)
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldSpec
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True, slots=True)
class PcInsightHelp:
    helper_id: str
    opportunity_id: str
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.opportunity_id, self.gm_confirmation_id)):
            raise TypeError('Insight Help requires the helper, opportunity and GM confirmation')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Insight Help requires a supported Skill without weapon use')


def validate_insight_help_scene(scene: PcBattlefieldSpec) -> tuple[tuple[str, int], ...]:
    rows = scene.insight_help
    if type(rows) is not tuple or any(type(row) is not PcInsightHelp for row in rows):
        raise TypeError('Insight Help requires immutable typed GM announcements')
    if not rows:
        return ()
    rolled_insights = {offer.id: offer for offer in scene.investigation_opportunities
        if offer.kind is InvestigationKind.INSIGHT and offer.skill is not None}
    turns = []
    for row in rows:
        replace(row)
        offer = rolled_insights.get(row.opportunity_id)
        if offer is None or row.helper_id == offer.actor_id:
            raise ValueError('Insight Help requires a rolled Insight for another actor')
        turns.append((row.helper_id, offer.round_number))
    return tuple(turns)


def validate_insight_help_actors(scene: PcBattlefieldSpec, ids, player_ids, descriptions) -> None:
    from towr.domain.pc_distraction_models import distract_skill_profile
    opportunities = {offer.id: offer for offer in scene.investigation_opportunities}
    for row in scene.insight_help:
        recipient = opportunities[row.opportunity_id].actor_id
        if row.helper_id not in ids or (row.helper_id in player_ids) != (recipient in player_ids):
            raise ValueError('Insight Help requires an actual allied helper')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id], row.skill)


def selected_insight_help(state: PcMeleeState) -> tuple[PcInsightHelp, PcInvestigationOpportunity] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.insight_help or turn is None:
        return None
    for row in scene.insight_help:
        if row.helper_id != turn.actor_id:
            continue
        offer = next(offer for offer in scene.investigation_opportunities if offer.id == row.opportunity_id)
        if offer.round_number != state.round_state.round_number or not scene_help_available(
                state, row.helper_id, offer.actor_id, row.skill):
            continue
        if attainable_investigation(state, offer.actor_id, incidental=False) == offer:
            return row, offer
    return None


def build_insight_help_action(state, selection):
    row, offer = selection
    return build_scene_help_action(state, row.helper_id, offer.actor_id, row.skill,
        offer.skill, investigation_test_id(state, offer))

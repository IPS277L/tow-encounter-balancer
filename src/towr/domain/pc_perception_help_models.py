"""Ordinary Help for one paid observation."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.perception_models import PerceptionCost, PerceptionOpportunity
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True, slots=True)
class PcPerceptionHelp:
    helper_id: str
    observer_id: str
    opportunity_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.observer_id, self.opportunity_id, self.gm_confirmation_id)):
            raise TypeError('Perception Help requires actors, an opportunity and GM confirmation')
        if self.helper_id == self.observer_id:
            raise ValueError('Perception Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Perception Help requires a positive round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Perception Help requires a supported Skill without weapon use')


def validate_perception_help_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcPerceptionHelp for row in rows):
        raise TypeError('Perception Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def validate_perception_help_actors(rows, ids, player_ids, descriptions, max_rounds):
    from towr.domain.pc_distraction_models import distract_skill_profile
    for row in rows:
        if row.round_number > max_rounds or row.helper_id not in ids or row.observer_id not in ids:
            raise ValueError('Perception Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.observer_id in player_ids):
            raise ValueError('Perception Help requires an actual ally')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id], row.skill)


def perception_help_matches(row: PcPerceptionHelp, offer: PerceptionOpportunity) -> bool:
    return (offer.id == row.opportunity_id and offer.round_number == row.round_number
        and offer.cost is PerceptionCost.IMPROVISE and offer.test_required)


def validate_perception_help_opportunity(row, sources):
    if not any(perception_help_matches(row, offer)
            for source in sources if source is not None for offer in source.opportunities):
        raise ValueError('Perception Help requires an admissible paid observation Test for that actor and round')


def selected_perception_help(state: PcMeleeState) -> tuple[PcPerceptionHelp, PerceptionOpportunity] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.perception_help or turn is None:
        return None
    row = next((row for row in scene.perception_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number), None)
    if row is None or not scene_help_available(state, row.helper_id, row.observer_id, row.skill):
        return None
    from towr.domain.pc_perception_models import attainable_perception
    offer = attainable_perception(state, row.observer_id, cost=PerceptionCost.IMPROVISE)
    if offer is not None and perception_help_matches(row, offer):
        return row, offer
    return None


def perception_test_id(state: PcMeleeState, observer: str, offer: PerceptionOpportunity) -> str:
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return (f'{pc_melee_action_id(state,observer)}:perception:{len(offer.id)}:{offer.id}'
        f':target:{len(offer.target_id)}:{offer.target_id}:awareness')


def build_perception_help_action(state, selection):
    row, offer = selection
    return build_scene_help_action(state, row.helper_id, row.observer_id, row.skill,
        Skill.AWARENESS, perception_test_id(state, row.observer_id, offer))

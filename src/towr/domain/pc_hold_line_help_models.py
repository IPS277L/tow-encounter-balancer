"""Ordinary Help for the Leadership Test of an upcoming Hold the Line."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True, slots=True)
class PcHoldLineHelp:
    helper_id: str
    commander_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.commander_id, self.gm_confirmation_id)):
            raise TypeError('Hold the Line Help requires actors and GM confirmation')
        if self.helper_id == self.commander_id:
            raise ValueError('Hold the Line Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Hold the Line Help requires a positive round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Hold the Line Help requires a supported Skill without weapon use')


def validate_hold_line_help_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcHoldLineHelp for row in rows):
        raise TypeError('Hold the Line Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def validate_hold_line_help_actors(rows, ids, player_ids, descriptions, fixed_talents, max_rounds):
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.talent_catalog import TalentId
    for row in rows:
        if row.round_number > max_rounds or row.helper_id not in ids or row.commander_id not in ids:
            raise ValueError('Hold the Line Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.commander_id in player_ids):
            raise ValueError('Hold the Line Help requires an actual ally')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id], row.skill)
        if row.commander_id in fixed_talents and not any(
                talent.id is TalentId.HOLD_THE_LINE for talent in fixed_talents[row.commander_id]):
            raise ValueError('Hold the Line Help requires the fixed commander to have the Talent')


def selected_hold_line_help(state: PcMeleeState) -> PcHoldLineHelp | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.hold_line_help or turn is None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    row = next((row for row in scene.hold_line_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number), None)
    if row is None or not scene_help_available(state, row.helper_id, row.commander_id, row.skill):
        return None
    from towr.domain.pc_hold_line_models import hold_line_candidates
    return row if hold_line_candidates(state, row.commander_id) else None


def hold_line_test_id(state: PcMeleeState, actor: str, slot: int) -> str:
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return f'{pc_melee_action_id(state, actor)}:hold-line:slot:{slot}:leadership'


def build_hold_line_help_action(state, row):
    return build_scene_help_action(state, row.helper_id, row.commander_id, row.skill,
        Skill.LEADERSHIP, hold_line_test_id(state, row.commander_id, 1))

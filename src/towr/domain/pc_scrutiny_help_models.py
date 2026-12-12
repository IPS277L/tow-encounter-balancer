"""One paid Help action for an announced Scrutinise Test."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.scrutiny_models import ScrutinyOpportunity


@dataclass(frozen=True, slots=True)
class PcScrutinyHelp:
    helper_id: str
    scrutiniser_id: str
    opportunity_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id,self.scrutiniser_id,self.opportunity_id,self.gm_confirmation_id)):
            raise TypeError('Scrutinise Help requires actual actors, opportunity and GM confirmation')
        if self.helper_id == self.scrutiniser_id:
            raise ValueError('Scrutinise Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Scrutinise Help requires a positive round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Scrutinise Help requires a supported Skill without weapon use')


def validate_scrutiny_help_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcScrutinyHelp for row in rows):
        raise TypeError('Scrutinise Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def validate_scrutiny_help_actors(rows, ids, player_ids, descriptions, max_rounds):
    from towr.domain.pc_distraction_models import distract_skill_profile
    for row in rows:
        if row.round_number > max_rounds or row.helper_id not in ids or row.scrutiniser_id not in ids:
            raise ValueError('Scrutinise Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.scrutiniser_id in player_ids):
            raise ValueError('Scrutinise Help requires an actual ally')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id],row.skill)


def selected_scrutiny_help(state: PcMeleeState) -> tuple[PcScrutinyHelp, ScrutinyOpportunity] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.scrutiny_help or turn is None:
        return None
    row = next((row for row in scene.scrutiny_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number),None)
    if row is None or not scene_help_available(state,row.helper_id,row.scrutiniser_id,row.skill):
        return None
    from towr.domain.pc_scrutiny_models import attainable_scrutiny
    offer = attainable_scrutiny(state,row.scrutiniser_id)
    return (row,offer) if offer is not None and offer.id == row.opportunity_id else None


def scrutiny_test_id(state: PcMeleeState, actor: str, offer: ScrutinyOpportunity) -> str:
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return (f'{pc_melee_action_id(state,actor)}:scrutinise:{len(offer.id)}:{offer.id}'
        f':target:{len(offer.target_id)}:{offer.target_id}:actor')


def build_scrutiny_help_action(state, selection):
    row, offer = selection
    return build_scene_help_action(state,row.helper_id,row.scrutiniser_id,row.skill,
        offer.skill,scrutiny_test_id(state,row.scrutiniser_id,offer))

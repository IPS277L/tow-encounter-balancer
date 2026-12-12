"""Paid Help for one declared Distract opportunity."""
from dataclasses import dataclass, replace

from towr.domain.distraction_models import DistractOpportunity, GroupDistractOpportunity
from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.test_models import Skill


@dataclass(frozen=True, slots=True)
class PcDistractHelp:
    helper_id: str
    opportunity_id: str
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id,self.opportunity_id,self.gm_confirmation_id)):
            raise TypeError('Distract Help requires an actual helper, opportunity and GM confirmation')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Distract Help requires a supported Skill without weapon use')


def validate_distract_help_scene(rows, opportunities):
    if type(rows) is not tuple or any(type(row) is not PcDistractHelp for row in rows):
        raise TypeError('Distract Help requires immutable typed GM announcements')
    by_id = {offer.id: offer for offer in opportunities}
    for row in rows:
        replace(row)
        if row.opportunity_id not in by_id or row.helper_id == by_id[row.opportunity_id].actor_id:
            raise ValueError('Distract Help requires an existing opportunity for another actor')
    return tuple((row.helper_id,by_id[row.opportunity_id].round_number) for row in rows)


def validate_distract_help_actors(scene, ids, player_ids, descriptions):
    from towr.domain.pc_distraction_models import distract_skill_profile
    opportunities = {offer.id: offer for offer in scene.distract_opportunities}
    for row in scene.distract_help:
        actor = opportunities[row.opportunity_id].actor_id
        if row.helper_id not in ids or (row.helper_id in player_ids) != (actor in player_ids):
            raise ValueError('Distract Help requires an actual allied helper')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id],row.skill)


def selected_distract_help(state) -> tuple[PcDistractHelp, DistractOpportunity | GroupDistractOpportunity] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.distract_help or turn is None:
        return None
    from towr.domain.pc_distraction_models import attainable_distract
    for row in scene.distract_help:
        if row.helper_id != turn.actor_id:
            continue
        offer = next(offer for offer in scene.distract_opportunities if offer.id == row.opportunity_id)
        if offer.round_number != state.round_state.round_number or not scene_help_available(
                state,row.helper_id,offer.actor_id,row.skill):
            continue
        actual = attainable_distract(state,offer.actor_id)
        if actual is not None and actual.id == row.opportunity_id:
            return row,actual
    return None


def distract_test_id(state, offer):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action_id = f'{pc_melee_action_id(state,offer.actor_id)}:distract:{len(offer.id)}:{offer.id}'
    if type(offer) is GroupDistractOpportunity:
        return action_id + ':actor'
    return f'{action_id}:target:{len(offer.target_id)}:{offer.target_id}:actor'


def build_distract_help_action(state, selection):
    row, offer = selection
    return build_scene_help_action(state,row.helper_id,offer.actor_id,row.skill,
        offer.skill,distract_test_id(state,offer))



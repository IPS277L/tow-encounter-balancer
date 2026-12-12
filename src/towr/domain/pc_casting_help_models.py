"""A GM-confirmed standard Help action for one upcoming Casting Test."""
from dataclasses import dataclass, replace

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.test_models import Skill


@dataclass(frozen=True, slots=True)
class PcCastingHelp:
    helper_id: str
    caster_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.caster_id, self.gm_confirmation_id)):
            raise TypeError('Casting Help requires actual actors and GM confirmation')
        if self.helper_id == self.caster_id:
            raise ValueError('Casting Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Casting Help requires an actual positive combat round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Casting Help requires a supported Skill without weapon use')


def validate_casting_help_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcCastingHelp for row in rows):
        raise TypeError('Casting Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def validate_casting_help_actors(scene, ids, player_ids, descriptions, max_rounds):
    if scene is None:
        return
    from towr.domain.pc_distraction_models import distract_skill_profile
    for row in scene.casting_help:
        if row.helper_id not in ids or row.caster_id not in ids or row.round_number > max_rounds:
            raise ValueError('Casting Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.caster_id in player_ids):
            raise ValueError('Casting Help requires actors on the same side')
        for actor, skill in ((row.helper_id, row.skill), (row.caster_id, Skill.WILLPOWER)):
            if actor in descriptions:
                distract_skill_profile(descriptions[actor], skill)


def selected_casting_help(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.casting_help or turn is None:
        return None
    clock = state.round_state
    row = next((row for row in scene.casting_help
        if row.helper_id == turn.actor_id and row.round_number == clock.round_number), None)
    if row is None:
        return None
    if not scene_help_available(state, row.helper_id, row.caster_id, row.skill):
        return None
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    from towr.domain.pc_improvised_spell_models import casting_spells
    from towr.domain.pc_magic_actor_models import actor_magic_hand
    caster = row.caster_id
    if (not casting_spells(state, caster, preparable=True) or actor_magic_hand(state, caster) is None
            or actor_bound_to_chivalric_combat(state, caster)):
        return None
    return row


def build_casting_help_action(state, row):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    target = pc_melee_action_id(state, row.caster_id)+':willpower'
    return build_scene_help_action(state, row.helper_id, row.caster_id, row.skill, Skill.WILLPOWER, target)


def apply_casting_help(state, caster, test):
    scene = state.source.battlefield
    if scene is None or not scene.casting_help:
        return test
    from towr.domain.pc_help_models import build_pc_test_help
    return build_pc_test_help(state, caster, Skill.WILLPOWER, test)[0]

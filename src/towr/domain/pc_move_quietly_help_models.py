"""Ordinary Help for one upcoming Move Quietly Test."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_vanguard_models import CoveredHiding
    from towr.domain.short_size_models import ShortSizeHidingPermission
    from towr.domain.pc_skulking_models import SkulkingMenacePermission


@dataclass(frozen=True, slots=True)
class PcMoveQuietlyHelp:
    helper_id: str
    mover_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.mover_id, self.gm_confirmation_id)):
            raise TypeError('Move Quietly Help requires actors and GM confirmation')
        if self.helper_id == self.mover_id:
            raise ValueError('Move Quietly Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Move Quietly Help requires a positive round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Move Quietly Help requires a supported Skill without weapon use')


def validate_move_quietly_help_scene(scene):
    rows = scene.move_quietly_help
    if type(rows) is not tuple or any(type(row) is not PcMoveQuietlyHelp for row in rows):
        raise TypeError('Move Quietly Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def supported_hiding_talents(scene):
    return frozenset(talent for talent, available in (
        (TalentId.SHORT_SIZE, bool(scene.short_size_hiding)),
        (TalentId.VANGUARD, any(zone.cover or zone.concealment for zone in scene.zone_features))) if available)


def validate_move_quietly_help_actors(scene, ids, player_ids, descriptions, fixed_talents, max_rounds,
                                     *, generated_skulking=False):
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.pc_perception_models import declared_perception_stealth_profile
    supported = supported_hiding_talents(scene)
    for row in scene.move_quietly_help:
        if row.round_number > max_rounds or row.helper_id not in ids or row.mover_id not in ids:
            raise ValueError('Move Quietly Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.mover_id in player_ids):
            raise ValueError('Move Quietly Help requires an actual ally')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id], row.skill)
        if row.mover_id in fixed_talents:
            support=getattr(descriptions[row.mover_id],'support',None)
            if not (any(talent.id in supported for talent in fixed_talents[row.mover_id])
                    or support is not None and support.skulking_menace):
                raise ValueError('Move Quietly Help requires a fixed mover with an applicable hiding source')
            declared_perception_stealth_profile(descriptions[row.mover_id])
        elif not supported and not generated_skulking and not getattr(
                getattr(descriptions.get(row.mover_id),'support',None),'skulking_menace',False):
            raise ValueError('Move Quietly Help requires an applicable hiding source')


def selected_move_quietly_help(state: PcMeleeState) -> tuple[PcMoveQuietlyHelp, str] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.move_quietly_help or turn is None:
        return None
    row = next((row for row in scene.move_quietly_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number), None)
    if row is None or not scene_help_available(state, row.helper_id, row.mover_id, row.skill):
        return None
    from towr.domain.pc_short_size_hiding import attainable_short_size_hiding, move_quietly_opposition
    permission = attainable_short_size_hiding(state, row.mover_id)
    if permission is None:
        return None
    observer, _, _ = move_quietly_opposition(state, permission)
    return row, move_quietly_help_test_id(state, permission, observer)


def move_quietly_help_test_id(state: PcMeleeState, permission: ShortSizeHidingPermission | CoveredHiding | SkulkingMenacePermission,
                              observer: str) -> str:
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_vanguard_models import CoveredHiding
    actor = permission.actor_id
    origin = state.battlefield.spatial.placement_for(actor).zone_id
    route = permission.route if type(permission) is CoveredHiding else ()
    fields = (permission.position_id, observer, origin, *route)
    binding = ':'.join(f'{len(value)}:{value}' for value in fields)
    return f'{pc_melee_action_id(state, actor)}:quiet:{binding}:stealth'


def build_move_quietly_help_action(state, selection):
    row, test_id = selection
    return build_scene_help_action(state, row.helper_id, row.mover_id, row.skill, Skill.STEALTH, test_id)

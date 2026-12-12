"""Ordinary Help for one announced Awareness Test about spirits or magic."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.pc_arcane_observation_models import ArcaneObservationKind, PcArcaneObservation
from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldSpec
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True, slots=True)
class PcArcaneObservationHelp:
    helper_id: str
    opportunity_id: str
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.opportunity_id, self.gm_confirmation_id)):
            raise TypeError('Arcane observation Help requires a helper, opportunity and GM confirmation')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Arcane observation Help requires a supported Skill without weapon use')


def validate_arcane_observation_help_scene(scene: PcBattlefieldSpec) -> tuple[tuple[str, int], ...]:
    rows = scene.arcane_observation_help
    if type(rows) is not tuple or any(type(row) is not PcArcaneObservationHelp for row in rows):
        raise TypeError('Arcane observation Help requires immutable typed GM announcements')
    if not rows:
        return ()
    concealed = {spite.id for spite in scene.spites if spite.illusory_concealment}
    observations = {offer.id: offer for offer in scene.arcane_observations
        if (offer.kind is ArcaneObservationKind.SPITE and offer.target_id in concealed)
        or (offer.kind is ArcaneObservationKind.SPELL and not offer.observe_casting)}
    turns = []
    for row in rows:
        replace(row)
        offer = observations.get(row.opportunity_id)
        if offer is None or row.helper_id == offer.actor_id:
            raise ValueError('Arcane observation Help requires a paid Awareness observation for another actor')
        turns.append((row.helper_id, offer.round_number))
    return tuple(turns)


def validate_arcane_observation_help_actors(scene: PcBattlefieldSpec, ids, player_ids, descriptions) -> None:
    from towr.domain.pc_distraction_models import distract_skill_profile
    observations = {offer.id: offer for offer in scene.arcane_observations}
    for row in scene.arcane_observation_help:
        recipient = observations[row.opportunity_id].actor_id
        if row.helper_id not in ids or (row.helper_id in player_ids) != (recipient in player_ids):
            raise ValueError('Arcane observation Help requires an actual allied helper')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id], row.skill)


def selected_arcane_observation_help(state: PcMeleeState) -> tuple[PcArcaneObservationHelp, PcArcaneObservation] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.arcane_observation_help or turn is None:
        return None
    from towr.domain.pc_investigation_models import attainable_investigation
    for row in scene.arcane_observation_help:
        if row.helper_id != turn.actor_id:
            continue
        offer = next(offer for offer in scene.arcane_observations if offer.id == row.opportunity_id)
        if offer.round_number != state.round_state.round_number or not scene_help_available(
                state, row.helper_id, offer.actor_id, row.skill):
            continue
        if attainable_investigation(state, offer.actor_id, incidental=False) == offer:
            return row, offer
    return None


def arcane_observation_test_id(state: PcMeleeState, offer: PcArcaneObservation) -> str:
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action_id = pc_melee_action_id(state, offer.actor_id, round_number=offer.round_number)
    return (f'{action_id}:observe:{len(offer.id)}:{offer.id}:{offer.kind.value}'
        f':target:{len(offer.target_id)}:{offer.target_id}:awareness')


def build_arcane_observation_help_action(state, selection):
    row, offer = selection
    return build_scene_help_action(state, row.helper_id, offer.actor_id, row.skill,
        Skill.AWARENESS, arcane_observation_test_id(state, offer))

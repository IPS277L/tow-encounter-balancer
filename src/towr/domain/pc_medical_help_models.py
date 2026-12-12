"""One declared Help action for an exact medical Test."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.test_models import Skill


class MedicalHelpTest(str, Enum):
    TREATMENT = 'treatment'
    SUPPRESSION = 'suppression'
    SURGERY = 'surgery'

    @property
    def skill(self) -> Skill:
        return Skill.DEXTERITY if self is MedicalHelpTest.SURGERY else Skill.RECALL


@dataclass(frozen=True, slots=True)
class PcMedicalHelp:
    helper_id: str
    practitioner_id: str
    patient_id: str
    wound_sequence: int
    round_number: int
    skill: Skill
    test: MedicalHelpTest
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.practitioner_id, self.patient_id, self.gm_confirmation_id)):
            raise TypeError('medical Help requires actual actors and GM confirmation')
        if self.helper_id == self.practitioner_id:
            raise ValueError('medical Help requires another practitioner')
        if any(type(value) is not int or value < 1 for value in (self.wound_sequence, self.round_number)):
            raise ValueError('medical Help requires a positive round and Wound sequence')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS or type(self.test) is not MedicalHelpTest:
            raise ValueError('medical Help requires a supported Skill and a specific medical Test')


def validate_medical_help_scene(medical):
    if type(medical) is not tuple or any(type(row) is not PcMedicalHelp for row in medical):
        raise TypeError('medical Help requires immutable typed GM announcements')
    for row in medical:
        replace(row)


def validate_medical_help_actors(scene, ids, player_ids, descriptions, max_rounds):
    from towr.domain.pc_distraction_models import distract_skill_profile
    for row in scene.medical_help:
        actors = (row.helper_id, row.practitioner_id, row.patient_id)
        if row.round_number > max_rounds or any(actor not in ids for actor in actors):
            raise ValueError('medical Help requires actual source actors and round')
        if len({actor in player_ids for actor in actors}) != 1:
            raise ValueError('medical Help requires actors on the same side')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id], row.skill)


def selected_medical_help(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.medical_help or turn is None:
        return None
    row = next((row for row in scene.medical_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number), None)
    if row is None or not scene_help_available(state, row.helper_id, row.practitioner_id, row.skill):
        return None
    from towr.domain.injury_models import WoundEffectDuration
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_medical_models import medical_facts
    from towr.domain.pc_medical_tactics import MedicalActionKind, announced_surgery_choice, medical_actions
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    practitioner = row.practitioner_id
    if row.patient_id not in pc_active_actor_ids(state):
        return None
    if row.test is MedicalHelpTest.SURGERY:
        choice = announced_surgery_choice(state, practitioner)
        return row if choice is not None and (choice.target_id, choice.wound_sequence) == (
            row.patient_id, row.wound_sequence) else None
    if not any(choice.kind is MedicalActionKind.TREATMENT and not choice.pickup_tool
            and choice.target_id == row.patient_id and choice.wound_sequence == row.wound_sequence
            for choice in medical_actions(state, practitioner)):
        return None
    if row.test is MedicalHelpTest.TREATMENT:
        return row if not medical_facts(state, practitioner).anatomy_lore else None
    injury = pc_actor_injury(state, row.patient_id)
    return row if actor_has_talent(state, practitioner, TalentId.COMBAT_SURGEON) and any(
        effect.wound_sequence == row.wound_sequence and effect.duration is WoundEffectDuration.UNTIL_HEALED
        for effect in injury.active_wound_effects) else None


def medical_help_test_id(state, practitioner, patient, sequence, test):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action_id = pc_melee_action_id(state, practitioner)
    return f'{action_id}:medical:{test.value}:{len(patient)}:{patient}:w{sequence}:{test.skill.value}'


def build_medical_help_action(state, row):
    identifier = medical_help_test_id(state, row.practitioner_id, row.patient_id, row.wound_sequence, row.test)
    return build_scene_help_action(state, row.helper_id, row.practitioner_id, row.skill, row.test.skill, identifier)


def apply_medical_help(state, practitioner, skill, request):
    scene = state.source.battlefield
    if scene is None or not scene.medical_help:
        return request
    from towr.domain.condition_models import Condition
    from towr.domain.pc_help_models import build_pc_test_help
    from towr.domain.pc_medical_models import effective_medical_injury
    drained = effective_medical_injury(state, practitioner).conditions.has(Condition.DRAINED)
    return build_pc_test_help(state, practitioner, skill, request, drained=drained)[0]

"""Semantic Hatred groups and the unambiguous Melee bonus, PG1.4 III76.

Group membership is an actual GM fact, independent of NPC names or numeric
statblocks. It grants no Origin prerequisite or group membership to an actor.
The lifecycle of Distracted is owned by the native encounter, not this source.
"""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, HatredGroupChoice
from towr.domain.test_models import DiceModifier, Skill


HATRED_MELEE_RULE_ID = 'RULE-TALENT-002:hatred-melee'
HATRED_DISTRACTION_RULE_ID = 'RULE-TALENT-002:hatred-distracted'


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('group sources retain exact nonempty identifiers')


class HatredGroupKind(str, Enum):
    ORIGIN = 'origin'
    FACTION = 'faction'
    REGION = 'region'


@dataclass(frozen=True, slots=True)
class GroupMembership:
    group_id: str
    kind: HatredGroupKind
    gm_confirmation_id: str

    def __post_init__(self):
        _id(self.group_id)
        _id(self.gm_confirmation_id)
        if type(self.kind) is not HatredGroupKind:
            raise TypeError('group membership retains its actual typed category')


def validate_group_memberships(groups):
    if type(groups) is not tuple or any(type(row) is not GroupMembership for row in groups):
        raise TypeError('group membership requires its exact immutable complete source bank')
    for row in groups:
        replace(row)
    if len({row.group_id for row in groups}) != len(groups):
        raise ValueError('one actor cannot repeat or contradict the same group identity')



def validate_group_catalog(banks):
    """The same semantic ID has one category across independently supplied bodies."""
    kinds={}
    for groups in banks:
        validate_group_memberships(groups)
        for row in groups:
            if row.group_id in kinds and kinds[row.group_id] is not row.kind:
                raise ValueError('one semantic group cannot change category across actors')
            kinds[row.group_id]=row.kind


def hatred_group_id(talent):
    if type(talent) is not AcquiredTalent:
        raise TypeError('Hatred retains its actual complete acquisition')
    replace(talent)
    if talent.id is not TalentId.HATRED:
        raise ValueError('another Talent cannot supply Hatred')
    choice = talent.acquisitions[0].choice
    if type(choice) is not HatredGroupChoice:
        raise TypeError('Hatred retains its actual acquired group choice')
    return choice.group_id


def hatred_matches(talent, groups):
    selected = hatred_group_id(talent)
    validate_group_memberships(groups)
    return any(row.group_id == selected for row in groups)


def hatred_melee_modifiers(talent, groups, skill, *, actual_opponent_id, drained=False):
    """Help without an actual opposing creature cannot manufacture a bonus."""
    matched = hatred_matches(talent, groups)
    if type(skill) is not Skill or type(drained) is not bool:
        raise TypeError('Hatred retains the actual Skill and Drained fact')
    if actual_opponent_id is not None:
        _id(actual_opponent_id)
    if skill is Skill.MELEE and actual_opponent_id is not None and matched and not drained:
        return (DiceModifier(HATRED_MELEE_RULE_ID, 1),)
    return ()

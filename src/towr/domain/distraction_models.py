"""Explicit opportunities to Distract (PG1.4 V117, V129)."""
from dataclasses import dataclass, field, replace

from towr.domain.faith_miracle_patient_models import MiraclePatientSource

from towr.domain.test_models import Skill
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent

DISTRACT_SKILLS = (Skill.CHARM, Skill.LEADERSHIP, Skill.BRAWN, Skill.ATHLETICS, Skill.DEXTERITY)
VERBAL_DISTRACT_SKILLS = (Skill.CHARM, Skill.LEADERSHIP)
DISTRACT_RULE_ID = 'RULE-COMBAT-004:distract'
SNAKE_CHARMER_RULE_ID = 'RULE-TALENT-002:snake-charmer'
TAUNTER_RULE_ID = 'RULE-TALENT-002:taunter'


@dataclass(frozen=True, slots=True)
class DistractOpportunity:
    id: str
    actor_id: str
    target_id: str | None
    skill: Skill
    round_number: int
    target_source: MiraclePatientSource | None = field(default=None, kw_only=True)
    bribe_confirmed: bool = field(default=False, kw_only=True)

    def __post_init__(self):
        if type(self.bribe_confirmed) is not bool:
            raise TypeError('Distract bribe requires its actual confirmed fact')
        ids = (self.id,self.actor_id) if self.target_id is None else (self.id,self.actor_id,self.target_id)
        if any(type(value) is not str or not value.strip() for value in ids):
            raise TypeError('Distract needs a confirmed opportunity and exact actor IDs')
        if (self.target_source is None) == (self.target_id is None):
            raise ValueError('Distract requires one actor ID or one declared arrival source')
        if self.target_source is not None:
            if type(self.target_source) is not MiraclePatientSource:
                raise TypeError('Distract target retains its actual typed arrival source')
            replace(self.target_source)
        if self.actor_id == self.target_id:
            raise ValueError('Distract targets another actual creature')
        if type(self.skill) is not Skill or self.skill not in DISTRACT_SKILLS:
            raise ValueError('the selected Skill cannot Distract a creature')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Distract needs a positive GM-confirmed round')


@dataclass(frozen=True, slots=True)
class DistractAudienceMember:
    target_id: str
    minimum_successes: int
    bribe_confirmed: bool = field(default=False, kw_only=True)

    def __post_init__(self):
        if type(self.bribe_confirmed) is not bool:
            raise TypeError('group Distract bribe requires its actual confirmed fact')
        if type(self.target_id) is not str or not self.target_id.strip():
            raise TypeError('Distract audience requires actual target IDs')
        if type(self.minimum_successes) is not int or self.minimum_successes < 1:
            raise ValueError('Distract audience requires positive success thresholds')


@dataclass(frozen=True, slots=True)
class GroupDistractOpportunity:
    id: str
    actor_id: str
    skill: Skill
    round_number: int
    gm_confirmation_id: str
    audience: tuple[DistractAudienceMember, ...]
    difficulty: int = 0

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.id, self.actor_id, self.gm_confirmation_id)):
            raise TypeError('group Distract requires its actual actor and GM confirmation')
        if type(self.skill) is not Skill or self.skill not in VERBAL_DISTRACT_SKILLS:
            raise ValueError('group Distract requires Charm or Leadership')
        if type(self.round_number) is not int or self.round_number < 1 or type(self.difficulty) is not int or self.difficulty > 0:
            raise ValueError('group Distract requires a positive round and a nonpositive difficulty modifier')
        if type(self.audience) is not tuple or len(self.audience) < 2 or any(
                type(member) is not DistractAudienceMember for member in self.audience):
            raise ValueError('group Distract requires an immutable audience of at least two members')
        for member in self.audience:
            replace(member)
        ids = tuple(member.target_id for member in self.audience)
        if self.actor_id in ids or len(ids) != len(set(ids)):
            raise ValueError('group Distract requires distinct other targets')


@dataclass(frozen=True, slots=True)
class SnakeCharmerProtection:
    talent: AcquiredTalent
    opportunity: DistractOpportunity

    def __post_init__(self):
        if type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.SNAKE_CHARMER:
            raise ValueError('special Protection requires the actual Snake Charmer Talent')
        if type(self.opportunity) is not DistractOpportunity:
            raise TypeError('Snake Charmer retains the actual distracting Skill')

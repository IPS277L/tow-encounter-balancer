"""PG1.4 III75, V122–123: actual hearing access, not universal Grim immunity."""
from dataclasses import replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent,has_talent
from towr.domain.test_models import Skill,TestRequest


EXCEPTIONAL_HEARING_RULE_ID='RULE-TALENT-002:exceptional-hearing'


def _source(talents,conditions):
    if type(talents) is not tuple or any(type(entry) is not AcquiredTalent for entry in talents):
        raise TypeError('Exceptional Hearing requires the actual typed acquisition source')
    for entry in talents:replace(entry)
    if type(conditions) is not ConditionState:
        raise TypeError('Exceptional Hearing requires the actual typed Conditions')
    replace(conditions)


def exceptional_hearing_available(talents:tuple[AcquiredTalent,...],conditions:ConditionState)->bool:
    """Permission for unusually faint auditory Awareness, without a bonus.

    What sound exists and when an Awareness Test is called remain GM context;
    the Talent does not make every Aim/visual Awareness Test easier.
    """
    _source(talents,conditions)
    return has_talent(talents,TalentId.EXCEPTIONAL_HEARING) and not conditions.has(Condition.DEAFENED)


def exceptional_hearing_ignores_blinded(talents:tuple[AcquiredTalent,...],conditions:ConditionState,
        *,skill:Skill,attack:bool=False,oppose_attack:bool=False)->bool:
    if type(skill) is not Skill or type(attack) is not bool or type(oppose_attack) is not bool:
        raise TypeError('hearing exemption requires the exact actual Skill and attack/opposition context')
    return exceptional_hearing_available(talents,conditions) and (
        oppose_attack or attack and skill is Skill.MELEE)


def prepare_exceptional_hearing_awareness(talents:tuple[AcquiredTalent,...],conditions:ConditionState,
        test:TestRequest)->TestRequest:
    """Admit the GM's faint-sound Awareness Test, retaining its complete pool."""
    if type(test) is not TestRequest:
        raise TypeError('auditory Awareness requires its real prepared Test, not invented successes')
    replace(test)
    if not exceptional_hearing_available(talents,conditions):
        raise ValueError('faint auditory Awareness requires Exceptional Hearing and usable hearing')
    return test

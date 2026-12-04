"""PG1.4 III78: exceptional sight and known-language lip reading.

This grants permission, not an Awareness bonus, language knowledge or facts
about a scene. Actual opportunities and truthful information remain GM inputs.
"""
from dataclasses import replace

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, has_talent
from towr.domain.test_models import TestRequest


KEEN_EYED_RULE_ID = 'RULE-TALENT-002:keen-eyed'


def keen_eyed_available(talents: tuple[AcquiredTalent, ...], conditions: ConditionState) -> bool:
    if type(talents) is not tuple or any(type(row) is not AcquiredTalent for row in talents):
        raise TypeError('Keen Eyed requires its actual immutable acquisition sources')
    for row in talents:
        replace(row)
    if type(conditions) is not ConditionState:
        raise TypeError('Keen Eyed requires the actual typed Conditions')
    replace(conditions)
    return has_talent(talents, TalentId.KEEN_EYED) and not conditions.has(Condition.BLINDED)


def prepare_keen_eyed_awareness(talents, conditions, test: TestRequest) -> TestRequest:
    if type(test) is not TestRequest:
        raise TypeError('visual Awareness retains its real prepared Test')
    if replace(test) != test:
        raise ValueError('visual Awareness lost its canonical prepared source')
    if not keen_eyed_available(talents, conditions):
        raise ValueError('exceptional visual Awareness needs Keen Eyed and usable sight')
    return test


def keen_eyed_can_read_lips(talents, conditions, *, spoken_language: str,
        known_languages: tuple[str, ...], lips_visible: bool) -> bool:
    available = keen_eyed_available(talents, conditions)
    if type(spoken_language) is not str or not spoken_language.strip():
        raise TypeError('lip reading requires the actual spoken language ID')
    if (type(known_languages) is not tuple
            or any(type(value) is not str or not value.strip() for value in known_languages)):
        raise TypeError('known languages retain their exact immutable IDs')
    if len(set(known_languages)) != len(known_languages):
        raise ValueError('known language sources cannot repeat an identity')
    if type(lips_visible) is not bool:
        raise TypeError('lip reading retains actual visible lips, not a guessed opportunity')
    return available and lips_visible and spoken_language in known_languages

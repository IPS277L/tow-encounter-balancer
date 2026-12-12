"""Finite daily Exposure to Chaos and the next corruption stage (GM1.1 V72–73)."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier, QualityModifier, QualityModifierSource, TestQuality


EXPOSURE_TO_CHAOS_RULE_ID = 'RULE-CORRUPTION-001'
RESISTANCE_TO_CORRUPTION_RULE_ID = 'RULE-TALENT-002:resistance-to-corruption'


class ChaosExposureDegree(str, Enum):
    SUBTLE = 'subtle'
    PROFANE = 'profane'
    RUINOUS = 'ruinous'
    SOUL_SEARING = 'soul_searing'


class CorruptionStage(str, Enum):
    UNAFFECTED = 'unaffected'
    VULNERABLE = 'vulnerable'
    TARNISHED = 'tarnished'
    TAINTED = 'tainted'
    DAMNED = 'damned'


@dataclass(frozen=True, slots=True)
class ChaosExposure:
    id: str
    degree: ChaosExposureDegree

    def __post_init__(self):
        if type(self.id) is not str or not self.id.strip() or type(self.degree) is not ChaosExposureDegree:
            raise ValueError('Chaos exposure needs its source identity and printed degree')


@dataclass(frozen=True, slots=True)
class DailyChaosExposure:
    exposures: tuple[ChaosExposure, ...]
    failure_condition: Condition
    additional_penalty: int = 0
    previous_stage: CorruptionStage = CorruptionStage.UNAFFECTED

    def __post_init__(self):
        if type(self.exposures) is not tuple or not self.exposures:
            raise ValueError('a Corruption Test needs at least one actual exposure')
        for row in self.exposures:
            if type(row) is not ChaosExposure:
                raise TypeError('daily exposure retains exact source rows')
            replace(row)
        if len({row.id for row in self.exposures}) != len(self.exposures):
            raise ValueError('daily exposure cannot count a source twice')
        if type(self.failure_condition) is not Condition:
            raise TypeError('corruption requires one actual GM-chosen condition')
        if type(self.previous_stage) is not CorruptionStage:
            raise TypeError('corruption stage is separate from physical conditions')
        if type(self.additional_penalty) is not int or self.additional_penalty < 0:
            raise ValueError('additional exposure penalty must be a nonnegative dice count')
        if self.additional_penalty and len(self.exposures) == 1:
            raise ValueError('additional exposure penalty requires multiple actual exposures')

    @property
    def worst_degree(self) -> ChaosExposureDegree:
        order = tuple(ChaosExposureDegree)
        return max((row.degree for row in self.exposures), key=order.index)

    @property
    def automatic_failure(self) -> bool:
        return self.worst_degree is ChaosExposureDegree.SOUL_SEARING

    @property
    def dice_penalty(self) -> int:
        return tuple(ChaosExposureDegree).index(self.worst_degree) + self.additional_penalty

    def stage_after(self, failed: bool) -> CorruptionStage:
        if failed and self.previous_stage is CorruptionStage.UNAFFECTED:
            return CorruptionStage.VULNERABLE
        return self.previous_stage


def prepare_chaos_exposure_test(test, fact, talents, *, drained):
    dice = test.dice_modifiers
    if fact.dice_penalty:
        dice = (*dice, DiceModifier(EXPOSURE_TO_CHAOS_RULE_ID, -fact.dice_penalty))
    qualities = test.quality_modifiers
    if drained:
        dice = tuple(row for row in dice if row.amount < 0)
        qualities = tuple(row for row in qualities if row.quality is not TestQuality.GLORIOUS)
    elif any(talent.id is TalentId.RESISTANCE_TO_CORRUPTION for talent in talents):
        qualities = (*qualities, QualityModifier(RESISTANCE_TO_CORRUPTION_RULE_ID,
            TestQuality.GLORIOUS, QualityModifierSource.TALENT, TalentId.RESISTANCE_TO_CORRUPTION.value))
    return replace(test, dice_modifiers=dice, quality_modifiers=qualities)

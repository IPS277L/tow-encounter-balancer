"""Iron Gut exposure classification, PG1.4 III77 and V123.

The caller supplies an actual exposure's category. Ownership does not turn
every poison, Endurance Test or pre-existing illness into ingested poison.
Initial acquisition requirements remain bound by the common actor owner.
"""
from enum import Enum

from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, has_talent
from towr.domain.test_models import QualityModifier, TestQuality


IRON_GUT_RULE_ID = 'RULE-TALENT-002:iron-gut'


class IngestionKind(str, Enum):
    FOOD_WATER_ILLNESS = 'food_water_illness'
    INGESTED_POISON = 'ingested_poison'
    ALCOHOL = 'alcohol'
    OTHER_POISON = 'other_poison'
    OTHER_ILLNESS = 'other_illness'


def _owned(talents, kind):
    if type(kind) is not IngestionKind:
        raise TypeError('Iron Gut requires the actual typed exposure category')
    # The common query readmits every exact acquisition and rejects duplicate
    # identities. In particular, a forged nested acquisition cannot be hidden
    # behind a matching Talent identifier.
    return has_talent(talents, TalentId.IRON_GUT)


def iron_gut_prevents_illness(talents: tuple[AcquiredTalent, ...], kind: IngestionKind) -> bool:
    """Prevent a new food/water illness, without curing an existing source."""
    return _owned(talents, kind) and kind is IngestionKind.FOOD_WATER_ILLNESS


def iron_gut_resistance_modifiers(talents: tuple[AcquiredTalent, ...], kind: IngestionKind,
        *, drained: bool = False) -> tuple[QualityModifier, ...]:
    """Prepare only a real ingested-poison resistance Test, including alcohol.

    PG123 explicitly forbids non-Fate Glorious while Drained. This function
    never supplies a Fate marker or changes the actual Test's other sources.
    """
    if type(drained) is not bool:
        raise TypeError('Iron Gut retains the actual exact Drained fact')
    owned = _owned(talents, kind)
    if owned and not drained and kind in (IngestionKind.INGESTED_POISON, IngestionKind.ALCOHOL):
        return (QualityModifier(IRON_GUT_RULE_ID, TestQuality.GLORIOUS),)
    return ()

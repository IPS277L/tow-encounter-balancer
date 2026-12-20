"""One active magical talisman (GM1.1 VI86–87)."""
from dataclasses import dataclass
from enum import Enum

from towr.domain.magic_models import SpellPotencyModifier
from towr.domain.test_models import LuckstoneTiming, LuckstoneUse, QualityModifier, TestQuality


class TalismanKind(str, Enum):
    GLAMOURWEAVE = 'glamourweave'
    LUCKSTONE = 'luckstone'
    OBSIDIAN_LODESTONE = 'obsidian_lodestone'
    RUNIC_PASSKEY = 'runic_passkey'
    PROTECTION = 'talisman_of_protection'


@dataclass(frozen=True, slots=True)
class LuckstoneDeclaration:
    test_id: str
    count: int
    timing: LuckstoneTiming
    dawn_id: str | None = None

    def __post_init__(self):
        if type(self.test_id) is not str or not self.test_id.strip():
            raise TypeError('Luckstone use requires an actual nonempty Test identity')
        if self.dawn_id is not None and (type(self.dawn_id) is not str or not self.dawn_id.strip()):
            raise TypeError('Luckstone refresh requires an actual dawn identity')
        LuckstoneUse(self.count, self.timing)


@dataclass(frozen=True, slots=True)
class TalismanSource:
    kind: TalismanKind
    initial_lucky_dice: int = 0
    uses: tuple[LuckstoneDeclaration, ...] = ()

    def __post_init__(self):
        if type(self.kind) is not TalismanKind:
            raise TypeError('talisman requires its exact item kind')
        if type(self.initial_lucky_dice) is not int or not 0 <= self.initial_lucky_dice <= 3:
            raise ValueError('Luckstone requires an actual remaining daily supply of 0..3 dice')
        if self.kind is not TalismanKind.LUCKSTONE and (self.initial_lucky_dice or self.uses):
            raise ValueError('lucky dice belong only to a Luckstone')
        if type(self.uses) is not tuple or any(type(row) is not LuckstoneDeclaration for row in self.uses):
            raise TypeError('Luckstone retains immutable typed Test declarations')
        for row in self.uses:
            row.__post_init__()
        if len({row.test_id for row in self.uses}) != len(self.uses):
            raise ValueError('Luckstone declarations require distinct Test identities')
        for dawn in {row.dawn_id for row in self.uses}:
            budget = self.initial_lucky_dice if dawn is None else 3
            if sum(row.count for row in self.uses if row.dawn_id == dawn) > budget:
                raise ValueError('Luckstone declarations exceed the remaining daily dice')


def validate_talisman(source: TalismanSource | None):
    if source is not None:
        if type(source) is not TalismanSource:
            raise TypeError('one active talisman requires its exact typed source')
        source.__post_init__()


GLAMOURWEAVE_RULE_ID = 'RULE-MAGIC-ITEM-005:glamourweave'
LODESTONE_RULE_ID = 'RULE-MAGIC-ITEM-005:obsidian-lodestone'
PASSKEY_RULE_ID = 'RULE-MAGIC-ITEM-005:runic-passkey'


def talisman_potency_modifiers(source):
    validate_talisman(source)
    if source is not None and source.kind is TalismanKind.OBSIDIAN_LODESTONE:
        return (SpellPotencyModifier(LODESTONE_RULE_ID, -1),)
    return ()


def passkey_obstacle_quality(source, *, drained):
    validate_talisman(source)
    if source is not None and source.kind is TalismanKind.RUNIC_PASSKEY and not drained:
        return (QualityModifier(PASSKEY_RULE_ID, TestQuality.GLORIOUS),)
    return ()

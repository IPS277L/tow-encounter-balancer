"""A Wound or destruction reveals one Bilocation body, PG1.4 VIII168."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.magic_models import SpellEffectApplicationRequest


BILOCATION_RULE_ID = 'RULE-SPELL-004:bilocation'


class BilocationHarm(str, Enum):
    WOUND = 'wound'
    DEATH = 'death'


@dataclass(frozen=True, slots=True)
class BilocationImpactTarget:
    effect: SpellEffectApplicationRequest
    body_id: str

    def __post_init__(self):
        if type(self.effect) is not SpellEffectApplicationRequest:
            raise TypeError('Bilocation impact requires the exact source spell effect')
        replace(self.effect)
        if (self.effect.spell_rule_id != BILOCATION_RULE_ID or self.effect.lore_id != 'illusion'
                or self.effect.target_id != self.effect.caster_id):
            raise ValueError('Bilocation impact requires a self-targeted Bilocation')
        if type(self.body_id) is not str or self.body_id not in (
                self.effect.caster_id, self.effect.source_cast_id + ':bilocation-body'):
            raise ValueError('Bilocation impact requires one of the source spell’s two bodies')


@dataclass(frozen=True, slots=True)
class BilocationImpactReveal:
    impact_id: str
    target: BilocationImpactTarget
    harm: BilocationHarm

    def __post_init__(self):
        if type(self.impact_id) is not str or not self.impact_id.strip():
            raise ValueError('Bilocation revelation requires its actual impact ID')
        if type(self.target) is not BilocationImpactTarget or type(self.harm) is not BilocationHarm:
            raise TypeError('Bilocation revelation requires its actual body and harm')
        replace(self.target)

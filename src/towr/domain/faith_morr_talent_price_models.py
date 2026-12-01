"""A real voluntary Talent body price is neither Wound nor death."""
from dataclasses import dataclass,replace

from towr.domain.faith_prayer_test_models import _same
from towr.domain.pc_generated_talents import WildAttackBodyPrice


@dataclass(frozen=True,slots=True)
class MorrWildAttackPrice:
    price:WildAttackBodyPrice

    def __post_init__(self):
        if type(self.price) is not WildAttackBodyPrice or not _same(self.price,replace(self.price)):
            raise TypeError('Morr retains the exact actual committed Wild Attack body price')

    @property
    def target_id(self):return self.price.target_id
    @property
    def previous_state(self):return self.price.previous_state
    @property
    def state(self):return self.price.state
    @property
    def source_id(self):return self.price.source_id

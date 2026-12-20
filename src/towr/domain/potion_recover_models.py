"""Typed supply and injury evidence for GM90's Defenceless Recover exception."""
from dataclasses import dataclass, replace

from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.potion_models import ConsumableItem, ConsumableKind, heal_potion_wound


@dataclass(frozen=True, slots=True)
class HealingPotionRecoverSource:
    actor_id: str
    item: ConsumableItem
    injury: CharacterInjuryState | ProfileInjuryState
    wound_sequence: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise ValueError('Healing Potion needs its consuming actor')
        if type(self.item) is not ConsumableItem or self.item.kind is not ConsumableKind.HEALING:
            raise TypeError('Healing Recover requires actual typed Healing Potion supply')
        replace(self.item)
        # Validate eligibility; the native owner supplies independent Condition
        # causes when it applies the actual healing after standard benefits.
        if type(self.injury) is ProfileInjuryState:
            replace(self.injury)
            if type(self.wound_sequence) is not int or self.wound_sequence != 0 or self.injury.defeated or not self.injury.wounds:
                raise ValueError('profile Healing Potion requires an actual accepted living profile Wound')
        else:
            heal_potion_wound(self.injury, self.wound_sequence)

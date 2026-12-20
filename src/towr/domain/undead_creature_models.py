"""Confirmed undead identity facts, independent of the combat clock."""
from dataclasses import dataclass, field
from enum import Enum

from towr.domain.faith_undead_prayer_models import UndeadMind
from towr.domain.movement_models import MovementSpeed


class UndeadForm(str, Enum):
    SKELETON = 'skeleton'
    ZOMBIE = 'zombie'


@dataclass(frozen=True, slots=True)
class UndeadCreature:
    actor_id: str
    gm_confirmation_id: str
    mind: UndeadMind
    form: UndeadForm | None = field(default=None, kw_only=True)
    speed: MovementSpeed | None = field(default=None, kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip()
                for value in (self.actor_id, self.gm_confirmation_id)):
            raise ValueError('undeath requires an actual actor and GM confirmation')
        if type(self.mind) is not UndeadMind:
            raise TypeError('undeath requires the exact confirmed mind')
        if self.form is not None and type(self.form) is not UndeadForm:
            raise TypeError('undeath requires an exact confirmed Skeleton or Zombie form')
        if self.speed is not None and type(self.speed) is not MovementSpeed:
            raise TypeError('undead base Speed must be a canonical Speed')

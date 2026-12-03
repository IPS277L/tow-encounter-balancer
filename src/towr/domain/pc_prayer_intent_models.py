"""Finite decisions frozen before a native Prayer pays or rolls any dice."""
from dataclasses import dataclass, field

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_world_prayer_models import WindsMode
from towr.domain.weapon_inventory_models import WeaponGrip


def _identifier(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True, slots=True)
class PcFaithPrayerChoice:
    actor_id: str
    prayer_id: PrayerId
    target_ids: tuple[str, ...]
    subject_id: str | None = None
    wound_sequence: int | None = None
    optional_test: bool = field(default=False, kw_only=True)
    winds_mode: WindsMode = field(default=WindsMode.FAIR, kw_only=True)
    additional_ally_ids: tuple[str, ...] = field(default=(), kw_only=True)
    touch_hand: WeaponGrip | None = field(default=None, kw_only=True)
    ailment_ids: tuple[str, ...] | None = field(default=None, kw_only=True)
    bitter_treatment_id: str | None = field(default=None, kw_only=True)

    def __post_init__(self):
        _identifier(self.actor_id, 'Prayer actor')
        if type(self.prayer_id) is not PrayerId:
            raise TypeError('Prayer choice requires its actual typed Prayer')
        if self.prayer_id is PrayerId.RANALDS_LUCK:
            raise ValueError('Ranald\u2019s Luck belongs to the session-start prelude')
        for values, label in ((self.target_ids, 'Prayer targets'),
                (self.additional_ally_ids, 'Prayer ally priority')):
            if type(values) is not tuple:
                raise TypeError(label+' retain an exact immutable order')
            for value in values: _identifier(value, label)
            if len(set(values)) != len(values):
                raise ValueError(label+' cannot repeat')
        if not self.target_ids:
            raise ValueError('Prayer choice requires an actual target')
        for value, label in ((self.subject_id, 'Prayer subject'),
                (self.bitter_treatment_id, 'Bitter treatment')):
            if value is not None: _identifier(value, label)
        if self.wound_sequence is not None and (type(self.wound_sequence) is not int or self.wound_sequence < 1):
            raise ValueError('Prayer wound sequence is a positive actual sequence')
        if type(self.optional_test) is not bool or type(self.winds_mode) is not WindsMode:
            raise TypeError('Prayer choice retains exact Test and Winds decisions')
        if self.touch_hand is not None and (type(self.touch_hand) is not WeaponGrip
                or self.touch_hand is WeaponGrip.BOTH):
            raise TypeError('Prayer touch uses one actual hand')
        if self.ailment_ids is not None:
            if type(self.ailment_ids) is not tuple or not self.ailment_ids:
                raise TypeError('Bitter choice retains selected actual ailments')
            for value in self.ailment_ids: _identifier(value, 'Bitter ailment')
            if len(set(self.ailment_ids)) != len(self.ailment_ids):
                raise ValueError('Bitter ailments cannot repeat')

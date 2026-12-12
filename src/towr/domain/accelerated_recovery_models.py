"""One optional Night's Respite Wound accelerated between declared Downtimes."""
from dataclasses import dataclass, replace

from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent


ACCELERATED_RECOVERY_RULE_ID = 'RULE-TALENT-002:accelerated-recovery'


def _identifier(value: str) -> None:
    if type(value) is not str or not value.strip():
        raise ValueError('recovery requires a nonempty source identifier')


@dataclass(frozen=True, slots=True)
class AcceleratedRecoveryState:
    actor_id: str
    downtime_id: str | None = None
    used_opportunity_id: str | None = None
    previous_downtime_ids: tuple[str, ...] = ()

    def __post_init__(self):
        _identifier(self.actor_id)
        for value in (self.downtime_id, self.used_opportunity_id):
            if value is not None:
                _identifier(value)
        if type(self.previous_downtime_ids) is not tuple:
            raise TypeError('previous Downtimes must be an immutable tuple')
        for value in self.previous_downtime_ids:
            _identifier(value)
        if (len(set(self.previous_downtime_ids)) != len(self.previous_downtime_ids)
                or self.downtime_id in self.previous_downtime_ids
                or self.previous_downtime_ids and self.downtime_id is None):
            raise ValueError('an earlier Downtime cannot refresh Accelerated Recovery again')


@dataclass(frozen=True, slots=True)
class AcceleratedRecoveryDowntime:
    id: str
    actor_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.id, self.actor_id, self.gm_confirmation_id):
            _identifier(value)


def refresh_accelerated_recovery(
    state: AcceleratedRecoveryState, downtime: AcceleratedRecoveryDowntime,
) -> AcceleratedRecoveryState:
    if type(state) is not AcceleratedRecoveryState or type(downtime) is not AcceleratedRecoveryDowntime:
        raise TypeError('recovery refresh requires its exact state and declared Downtime')
    replace(state)
    replace(downtime)
    if state.actor_id != downtime.actor_id or state.downtime_id == downtime.id:
        raise ValueError('recovery refresh requires a new Downtime for the same actor')
    history = state.previous_downtime_ids
    if state.downtime_id is not None:
        history += (state.downtime_id,)
    return AcceleratedRecoveryState(state.actor_id, downtime.id, previous_downtime_ids=history)


@dataclass(frozen=True, slots=True)
class AcceleratedRecoveryChoice:
    wound_sequence: int
    talent: AcquiredTalent
    state: AcceleratedRecoveryState

    def __post_init__(self):
        if type(self.wound_sequence) is not int or self.wound_sequence < 1:
            raise ValueError('Accelerated Recovery selects one positive Wound sequence')
        if type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.ACCELERATED_RECOVERY:
            raise ValueError('Accelerated Recovery requires its actual acquisition')
        replace(self.talent)
        if type(self.state) is not AcceleratedRecoveryState:
            raise TypeError('Accelerated Recovery requires its actual resource state')
        replace(self.state)
        if self.state.used_opportunity_id is not None:
            raise ValueError('Accelerated Recovery has already been used since Downtime')

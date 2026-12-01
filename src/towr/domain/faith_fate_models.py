"""Actual Ranald session-game grant, bound to a PC's spend-only Fate ledger."""
from dataclasses import dataclass, field, replace

from towr.domain.fate_models import FateSessionState, FateTemporaryCredit
from towr.domain.faith_world_models import world_source
from towr.domain.faith_world_prayer_models import RanaldLuckResult


@dataclass(frozen=True, slots=True)
class RanaldFateGrantResult:
    luck: RanaldLuckResult
    previous_state: FateSessionState
    credit: FateTemporaryCredit = field(init=False)
    state: FateSessionState = field(init=False)

    def __post_init__(self) -> None:
        world_source(self.luck, RanaldLuckResult)
        if type(self.previous_state) is not FateSessionState:
            raise TypeError("Ranald's grant requires the actual PC Fate session")
        if self.previous_state != replace(self.previous_state):
            raise ValueError("Ranald's grant cannot use a corrupted Fate session")
        grant = self.luck.grant
        if grant is None:
            raise ValueError("a lost or drawn game grants no temporary Fate")
        if (self.previous_state.session_id, self.previous_state.actor_id) != (
                grant.session.session_id, grant.game.actor_id):
            raise ValueError("Ranald's grant belongs to this actual PC and current session")
        credit = FateTemporaryCredit(grant.game.id, grant.session.session_id, grant.game.actor_id)
        state = replace(self.previous_state,
            temporary_credits=(*self.previous_state.temporary_credits, credit))
        object.__setattr__(self, 'credit', credit)
        object.__setattr__(self, 'state', state)


def validate_ranald_fate_grant(result: RanaldFateGrantResult) -> None:
    """Re-admit full game/observance and derived state at a consuming boundary."""
    world_source(result, RanaldFateGrantResult)

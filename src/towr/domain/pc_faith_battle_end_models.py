"""One actual battle boundary for paid END_OF_BATTLE Prayer sources.

Conditional, own-turn, dawn and session effects keep their separate clocks.
Already caused fire, wounds and ordinary Conditions are not undone here.
"""
from __future__ import annotations

from dataclasses import dataclass,field
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerDuration
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeOutcome
    from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource


def _expired_ids(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,pc_prayer_effect_source
    return tuple(pc_prayer_effect_source(row.effect).activation.instance_id for row in state.history
        if type(row) is PcPrayerEffectProof
        and pc_prayer_effect_source(row.effect).activation.duration is PrayerDuration.END_OF_BATTLE)


def _actual_outcome(state):
    from towr.domain.pc_reinforcement_end_models import _outcome
    return _outcome(state)


def _ending(state):
    found=None
    for index,row in enumerate(state.history):
        if type(row) is not PcFaithBattleEndProof:continue
        if found is not None:raise ValueError('one battle cannot expire its Prayer sources twice')
        from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeOutcome
        if type(row.source) is not PcMeleeState or not _same(row.source.history,state.history[:index]):
            raise ValueError('Faith battle end lost its complete genuine preceding source')
        if (type(row.outcome) is not PcMeleeOutcome or row.outcome is not _actual_outcome(row.source)
                or row.id!=row.source.source.id+':faith-prayers:battle-end'
                or type(row.expired_instance_ids) is not tuple
                or not _same(row.expired_instance_ids,_expired_ids(row.source)) or not row.expired_instance_ids):
            raise ValueError('Faith battle end changed its true outcome or actual paid duration sources')
        found=row
    return found


def pc_faith_battle_ended(state):return _ending(state) is not None


def pc_faith_battle_outcome(state):
    ending=_ending(state)
    return None if ending is None else ending.outcome


def pc_faith_prayer_source_current(state,source:PaidPrayerEffectSource):
    """The paid invocation stays immutable; its actual battle clock expires."""
    if source.activation.duration is not PrayerDuration.END_OF_BATTLE:return True
    ending=_ending(state)
    return ending is None or source.activation.instance_id not in ending.expired_instance_ids


@dataclass(frozen=True,slots=True)
class PcFaithBattleEndProof:
    source:PcMeleeState
    outcome:PcMeleeOutcome
    id:str=field(init=False)
    expired_instance_ids:tuple[str,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import (
            PcMeleeState,PcMeleeOutcome,validate_pc_melee_state_source,validate_pc_melee_terminal,
        )
        if type(self.source) is not PcMeleeState:raise TypeError('Faith expiry retains its complete genuine native before-frame')
        validate_pc_melee_state_source(self.source)
        if type(self.outcome) is not PcMeleeOutcome or self.outcome not in (
                PcMeleeOutcome.OBJECTIVE_ACHIEVED,PcMeleeOutcome.PARTY_DEFEATED):
            raise ValueError('round limits and unsupported paths do not expire END_OF_BATTLE Prayers')
        if self.outcome is not _actual_outcome(self.source) or _ending(self.source) is not None:
            raise ValueError('Faith expiry requires the first actual completed combat outcome')
        identifiers=_expired_ids(self.source)
        if not identifiers:raise ValueError('Faith expiry cannot invent a paid END_OF_BATTLE invocation')
        validate_pc_melee_terminal(self.source,self.outcome,None,_settling_prayers=True,
            _settling_summons=True,_settling_miracles=True,_settling_reinforcements=True)
        object.__setattr__(self,'id',self.source.source.id+':faith-prayers:battle-end')
        object.__setattr__(self,'expired_instance_ids',identifiers)


def expected_pc_faith_battle_end(state,outcome=None):
    from towr.domain.pc_unsteady_models import current_unsteady_fall
    if current_unsteady_fall(state) is not None:return None
    if _ending(state) is not None or not _expired_ids(state):return None
    from towr.domain.pc_melee_result_models import pc_melee_unsupported
    if pc_melee_unsupported(state) is not None:return None
    actual=_actual_outcome(state)
    if actual is None:return None
    if outcome is not None and outcome is not actual:
        raise ValueError('Faith expiry cannot replace the actual terminal outcome')
    return PcFaithBattleEndProof(state,actual)

"""Literal Last Rites health and its actual Profile aftermath, PG145.

Destruction is a direct fatal cause rather than a Wound. Whether an existing
Morr contact defers it belongs to its explicitly agreed mortality owner.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_undead_prayer_models import LastRitesMinionDestruction
from towr.domain.injury_models import ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_last_rites_models import PcLastRitesProfileAck


@dataclass(frozen=True,slots=True)
class MorrLastRitesDestruction:
    destruction:LastRitesMinionDestruction

    def __post_init__(self):
        from towr.domain.wound_expiry_models import _readmit_children
        if type(self.destruction) is not LastRitesMinionDestruction:
            raise TypeError('Morr retains the actual complete paid Last Rites destruction')
        _readmit_children(self.destruction)
        if not _same(self.destruction,replace(self.destruction)):
            raise ValueError('Last Rites direct fatal cause changed its actual source')

    @property
    def target_id(self):return self.destruction.creature.actor_id
    @property
    def battle_id(self):return self.destruction.source.activation.battle_id
    @property
    def source_id(self):return self.destruction.state.defeat_cause.source_id
    @property
    def previous_state(self):return self.destruction.previous_state
    @property
    def state(self):return self.destruction.state
    @property
    def cause_key(self):return ('last-rites',self.source_id)
    @property
    def fatal(self):return True


@dataclass(frozen=True,slots=True)
class MorrLastRitesProfileAftermath:
    proof:PcLastRitesProfileAck
    state:ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_last_rites_models import PcLastRitesProfileAck,pc_last_rites_profile_aftermath,_canonical
        _canonical(self.proof,PcLastRitesProfileAck)
        after=pc_last_rites_profile_aftermath(self.proof.source,self.proof)
        if not _same(replace(after,conditions=self.previous_state.conditions),self.previous_state):
            raise ValueError('Last Rites aftermath cannot alter actual health or a death source')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.proof.target_id
    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def source_id(self):return self.proof.id+':body'
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.proof.source,self.target_id)

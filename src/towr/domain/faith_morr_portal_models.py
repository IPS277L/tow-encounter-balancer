"""Portal-only Condition transitions with actual independent-source retention.

These receipts preserve health and anatomy. Their enclosing native movement
or the shared actual calendar admits the proposed source and ordered event.
They grant neither movement nor a Test, action, wound, or resurrection.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_portal_condition_models import PortalDrainedGroupApplication,PortalDrainedCleanup
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_portal_prayer_models import PortalPhysicalView


@dataclass(frozen=True,slots=True)
class MorrPortalConditionChange:
    source_id:str
    target_id:str
    source:PortalPhysicalView
    after_histories:tuple
    applications:tuple[PortalDrainedGroupApplication,...]=()
    cleanups:tuple[PortalDrainedCleanup,...]=()
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_portal_prayer_models import PortalPhysicalView,_portal_independent_drained
        from towr.domain.faith_undead_prayer_models import PortalThresholdHistory
        from towr.domain.pc_actor_models import pc_actor_injury
        if (type(self.source_id) is not str or not self.source_id.strip()
                or type(self.target_id) is not str or not self.target_id.strip()
                or type(self.source) is not PortalPhysicalView):
            raise TypeError('Portal body receipt retains its exact event, target and actual proposed source')
        for values,kind in ((self.after_histories,PortalThresholdHistory),
                (self.applications,PortalDrainedGroupApplication),(self.cleanups,PortalDrainedCleanup)):
            if type(values) is not tuple or any(type(row) is not kind for row in values):
                raise TypeError('Portal body receipt retains finite exact immutable source events')
            for row in values:
                if not _same(row,replace(row)):raise ValueError('Portal body receipt changed an actual source event')
        if not self.applications and not self.cleanups:raise ValueError('Portal body receipt requires actual delivered or removed causes')
        before={row.threshold.id:row for row in self.source.histories}
        after={row.threshold.id:row for row in self.after_histories}
        if len(before)!=len(self.source.histories) or len(after)!=len(self.after_histories) or before.keys()!=after.keys():
            raise ValueError('Portal condition transition cannot create/drop unrelated invocations')
        touched=set()
        injury=pc_actor_injury(self.source,self.target_id)
        conditions=injury.conditions
        for application in self.applications:
            if application.actor_id!=self.target_id or not _same(application.previous_conditions,conditions):
                raise ValueError('Portal condition application changed its actual target or preceding Conditions')
            for history in application.histories:
                previous=before[history.threshold.id]
                if not _same(previous,PortalThresholdHistory(history.threshold,history.events[:-1])) or not _same(after[history.threshold.id],history):
                    raise ValueError('Portal body application lost its real next crossing/history')
                if history.threshold.id in touched:raise ValueError('one Portal body transition cannot consume a source twice')
                touched.add(history.threshold.id)
            conditions=application.result.state
        for cleanup in self.cleanups:
            if (not _same(before.get(cleanup.before.threshold.id),cleanup.before)
                    or not _same(after.get(cleanup.after.threshold.id),cleanup.after)
                    or not any(cause.actor_id==self.target_id for cause in cleanup.removed_causes)):
                raise ValueError('Portal body cleanup lost its actual previous/next history or affected creature')
            if cleanup.after.threshold.id in touched:raise ValueError('one Portal source cannot be applied and removed together')
            touched.add(cleanup.after.threshold.id)
        # Other sources may change only by the same enclosing physical event
        # (e.g. a following dawn expires a line with no cause for this target).
        for identifier,history in before.items():
            following=after[identifier]
            if (history.threshold!=following.threshold or following.events[:len(history.events)]!=history.events
                    or len(following.events)-len(history.events)>1):
                raise ValueError('Portal body source rewrote or skipped another invocation event')
        current=PortalPhysicalView(self.source.previous,self.after_histories,self.source.sides)
        if self.cleanups and not _portal_independent_drained(current,self.target_id):
            conditions=conditions.without_condition(Condition.DRAINED)
        object.__setattr__(self,'previous_state',injury)
        object.__setattr__(self,'state',replace(injury,conditions=conditions))

    @property
    def battle_id(self):return self.source.source.id

    @property
    def application_key(self):return (self.battle_id,self.source_id,self.target_id)

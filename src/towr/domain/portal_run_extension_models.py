"""An actual Portal base phase followed by its planned ordinary extension.

The embedded K1 Run result is an allowance witness. Its full geometry must
have been achieved by the actual segment; its clock is never substituted for
the native paid Portal action clock.
"""
from dataclasses import dataclass,replace

from towr.domain.faith_prayer_test_models import _same
from towr.domain.movement_models import RunAthleticsExtensionRequest
from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult,PortalPhysicalView
from towr.domain.pc_morr_body_models import MorrPhysicalView


@dataclass(frozen=True,slots=True)
class PortalRunExtensionAthleticsSource:
    actual_base_segment:PortalRouteSegmentResult
    allowance_request:RunAthleticsExtensionRequest

    def __post_init__(self):
        if type(self.actual_base_segment) is not PortalRouteSegmentResult or type(self.allowance_request) is not RunAthleticsExtensionRequest:
            raise TypeError('Run extension binds its actual Portal base and exact planned K1 allowance')
        segment=self.actual_base_segment;allowance=self.allowance_request
        canonical=replace(segment)
        if not _same(segment,canonical) or not _same(allowance,replace(allowance)):
            raise ValueError('Run extension changed its canonical actual base or planned source')
        if (type(segment.updates) is not dict or segment.updates.keys()!=canonical.updates.keys()
                or any(not _same(segment.updates[key],canonical.updates[key]) for key in canonical.updates)):
            raise ValueError('Run extension changed its actual cached base body/field result')
        if (segment.blocked or segment.request.plan.actor_id!=allowance.base_run.actor_id
                or not _same(segment.battlefield.spatial,allowance.base_run.spatial_state)
                or not _same(segment.request.plan.previous.spatial,allowance.base_run.previous_spatial_state)
                or not segment.completed_zone_ids
                or segment.completed_zone_ids[-1]!=allowance.base_run.destination_zone_id):
            raise ValueError('extra-Zone Athletics requires its fully completed real base segment')
        clock=segment.request.plan.source_round;turn=clock.active_turn
        if (turn is None or not turn.action_slots or not turn.action_slots[-1].executed
                or turn.actor_id!=self.actor_id or turn.action_slots[-1].index!=allowance.base_run.slot_index):
            raise ValueError('Run extension retains its actual already paid Portal action budget')
        last=replace(turn.action_slots[-1],execution=None)
        before=replace(clock,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],last)))
        if not _same(before,allowance.base_run.previous_round_state):
            raise ValueError('Run allowance changed its actual original actor/slot/round/declaration')
        current=PortalPhysicalView(MorrPhysicalView(segment.request.view,segment.updates),segment.histories,segment.sides)
        from towr.domain.pc_actor_models import pc_actor_injury
        if not _same(allowance.actor_conditions,pc_actor_injury(current,self.actor_id).conditions):
            raise ValueError('Run extension must prepare its Test from the actual after-base Conditions')

    @property
    def actor_id(self):return self.allowance_request.base_run.actor_id
    @property
    def id(self):return self.allowance_request.id
    @property
    def actor_conditions(self):return self.allowance_request.actor_conditions
    @property
    def athletics_test(self):return self.allowance_request.athletics_test

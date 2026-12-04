"""PG76/C1: a real optional retreat after successfully Opposing an attack."""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING
from towr.domain.attack_models import AttackOutcome,ConditionAfterGiveGroundSpec
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import injury_is_defeated
from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
from towr.domain.pc_give_ground_models import pc_give_ground_context,_enemies
from towr.domain.pc_portal_prayer_models import (
    PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,PortalRouteSegmentResult,
    pc_portal_segment_view,execute_pc_portal_segment,
)
from towr.domain.resolution_models import (
    GiveGroundRequest,GiveGroundResolutionRequest,GiveGroundResolutionResult,
    ConditionAfterGiveGroundRequest,ConditionAfterGiveGroundResult,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import has_talent
from towr.rules.spatial_resolution import resolve_give_ground

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_battlefield_models import PcBattlefieldState


FEIGNED_FLIGHT_RULE_ID='RULE-TALENT-002:feigned-flight'


def validate_feigned_flight_order(state,proof):
    """The same actual reaction window precedes ordinary and Faith actions."""
    if type(proof) is PcFeignedFlightProof:return
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof
    if (type(proof) in (CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult,
            PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof,
            *pc_kernel_attack_types()) or pc_proof_executes_action(proof)):
        if feigned_flight_trigger(state) is not None:
            raise ValueError('the actual Feigned Flight decision must precede a new attack, action or turn')


def feigned_flight_trigger(state):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):return None
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatRoundAdvanceResult
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_actor_models import pc_actor_injury
    for index in range(len(state.history)-1,-1,-1):
        proof=state.history[index]
        if type(proof) in (CombatTurnStartResult,CombatRoundAdvanceResult,PcTurnEndProof,PcIncapacitatedTurnEndProof):return None
        if type(proof) in pc_kernel_attack_types():
            if any(type(row) is PcFeignedFlightProof and row.attack_index==index for row in state.history[index+1:]):return None
            result=pc_kernel_resolution(proof).attack
            if (result.outcome is not AttackOutcome.MISS or result.defender_test is None
                    or not result.defender_test.succeeded):return None
            actor=proof.request.target_id
            if not has_talent(actor_acquired_talents(state,actor),TalentId.FEIGNED_FLIGHT):return None
            if injury_is_defeated(pc_actor_injury(state,actor)):return None
            return index,proof
        if pc_proof_executes_action(proof):return None
    return None


def _ground(state,index,attack):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_acrobatic_models import actor_acrobatic_source
    from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
    actor=attack.request.target_id
    context=pc_give_ground_context(state,actor,attack.request.actor_id)
    if not context.can_leave:return None
    return GiveGroundResolutionRequest(GiveGroundRequest(attack.request.kernel_request.id+':feigned-flight'),
        state.battlefield.spatial,actor,context.destination_zone_id,pc_actor_injury(state,actor).conditions,
        away_from_entity_id=attack.request.actor_id,enemy_entity_ids=_enemies(state,actor),
        acrobatic=actor_acrobatic_source(state,actor),path_entity_ids=pc_enemy_path_blockers(state,actor,(context.destination_zone_id,)))


def _segment_request(state,index,attack):
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    ground=_ground(state,index,attack)
    if ground is None:return None
    plan=PortalMovementPlan(ground.mover_id,state.round_state,state.battlefield,ground.mover_conditions,
        pc_battlefield_actor_speed(state,ground.mover_id),(ground.destination_zone_id,),(),PortalMovementBudget.GIVE_GROUND)
    return PortalRouteSegmentRequest(ground.source.resolution_id+':route',pc_portal_segment_view(state),plan)


def automatic_feigned_flight(state):
    trigger=feigned_flight_trigger(state)
    if trigger is None:return False
    index,attack=trigger
    from towr.domain.pc_give_ground_models import automatic_pc_stagger_reaction
    if not automatic_pc_stagger_reaction(state,attack.request.target_id):return False
    ground=_ground(state,index,attack)
    if ground is None:return False
    following=resolve_give_ground(ground)
    # Optional repositioning is worthwhile when it removes a present Close
    # threat without entering another enemy's Zone. No speculative dice.
    if following.entered_enemy_zone:return False
    from towr.domain.pc_battlefield_models import battlefield_range,with_actor_placement
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    actor=ground.mover_id
    after=replace(with_actor_placement(state.battlefield,actor,ground.destination_zone_id),spatial=following.state)
    opponents=_enemies(state,actor)
    before_count=sum(battlefield_range(state.battlefield,actor,enemy) is RangedWeaponRange.CLOSE for enemy in opponents)
    after_count=sum(battlefield_range(after,actor,enemy) is RangedWeaponRange.CLOSE for enemy in opponents)
    return after_count<before_count


@dataclass(frozen=True,slots=True)
class PcFeignedFlightProof:
    source:PcMeleeState
    attack_index:int
    retreat:bool
    segment:PortalRouteSegmentResult|None=None
    ground:GiveGroundResolutionResult|None=field(init=False)
    battlefield:PcBattlefieldState|None=field(init=False)
    after_give_ground_results:tuple[ConditionAfterGiveGroundResult,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.attack_index) is not int or type(self.retreat) is not bool:
            raise TypeError('Feigned Flight retains its actual before frame, attack index and explicit choice')
        trigger=feigned_flight_trigger(self.source)
        if trigger is None or trigger[0]!=self.attack_index:
            raise ValueError('Feigned Flight needs its actual successful enemy opposition, once in its reaction window')
        attack=trigger[1]
        ground=_ground(self.source,self.attack_index,attack)
        actual=None;field_value=self.source.battlefield;after=[]
        if not self.retreat:
            if self.segment is not None:raise ValueError('declining Feigned Flight cannot move or roll a Portal Test')
        else:
            expected=_segment_request(self.source,self.attack_index,attack)
            if expected is None:raise ValueError('Feigned Flight has no actual legal Give Ground route')
            if (type(self.segment) is not PortalRouteSegmentResult or not _same(self.segment,replace(self.segment))
                    or not _same(self.segment.request,expected)):
                raise ValueError('Feigned Flight changed its actual physical route or Portal/water evidence')
            field_value=self.segment.battlefield
            if field_value.spatial.placement_for(self.actor_id).zone_id==ground.destination_zone_id:
                from towr.domain.pc_morr_body_models import MorrPhysicalView
                from towr.domain.pc_actor_models import pc_actor_injury
                view=MorrPhysicalView(self.source,self.segment.updates)
                injury=pc_actor_injury(view,self.actor_id)
                actual=resolve_give_ground(ground if self.target_dead else replace(ground,mover_conditions=injury.conditions))
                field_value=replace(field_value,spatial=replace(field_value.spatial,
                    gave_ground_entity_ids=actual.state.gave_ground_entity_ids))
                if not _same(field_value.spatial,actual.state):
                    raise ValueError('Feigned Flight changed another physical movement resource')
                if not self.target_dead:
                    from towr.rules.condition_effect_resolution import resolve_condition_after_give_ground
                    injury=replace(injury,conditions=actual.conditions)
                    kernel=attack.request.kernel_request
                    for effect in kernel.attack.secondary_effects:
                        if type(effect) is not ConditionAfterGiveGroundSpec:continue
                        request=ConditionAfterGiveGroundRequest(kernel.id,effect.condition,effect.rule_id,
                            effect.classification,kernel.target_effect_immunities)
                        result=resolve_condition_after_give_ground(request,injury)
                        after.append(result);injury=result.state
        object.__setattr__(self,'ground',actual)
        object.__setattr__(self,'battlefield',field_value)
        object.__setattr__(self,'after_give_ground_results',tuple(after))

    @property
    def attack(self):return self.source.history[self.attack_index]
    @property
    def actor_id(self):return self.attack.request.target_id
    @property
    def id(self):return self.attack.request.kernel_request.id+':feigned-flight'
    @property
    def give_ground_result(self):return self.ground
    @property
    def segments(self):return () if self.segment is None else (self.segment,)
    @property
    def target_dead(self):
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        view=MorrPhysicalView(self.source,{} if self.segment is None else self.segment.updates)
        return _confirmed_dead(view,self.actor_id,pc_actor_injury(view,self.actor_id))
    @property
    def portal_histories(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        return pc_portal_histories(self.source) if self.segment is None else self.segment.histories
    @property
    def portal_sides(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_sides
        return pc_portal_sides(self.source) if self.segment is None else self.segment.sides
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return () if self.segment is None else pc_portal_test_spends(self.segment.ordered_test_fates)


def execute_pc_feigned_flight(state,rng,decisions=None,*,retreat=None):
    trigger=feigned_flight_trigger(state)
    if trigger is None:return None
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    state=canonical_pc_bound_frame(state)
    index,attack=trigger
    chosen=automatic_feigned_flight(state) if retreat is None else retreat
    if type(chosen) is not bool:raise TypeError('Feigned Flight choice requires an exact bool')
    segment=None
    if chosen:
        request=_segment_request(state,index,attack)
        if request is None:raise ValueError('Feigned Flight cannot invent a legal retreat')
        segment=execute_pc_portal_segment(request,rng,decisions)
    return PcFeignedFlightProof(state,index,chosen,segment)


def project_pc_feigned_flight(state,proof):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    before=canonical_pc_bound_frame(state)
    if type(proof) is not PcFeignedFlightProof or not _same(proof.source,before) or not _same(proof,replace(proof)):
        raise ValueError('Feigned Flight lost its complete actual source or changed its physical outcome')
    changes={} if proof.segment is None else dict(proof.segment.updates)
    if proof.segment is not None:changes['battlefield']=proof.battlefield
    from towr.domain.faith_morr_portal_give_ground_models import append_feigned_flight_mortality
    append_feigned_flight_mortality(proof,changes)
    if proof.ground is not None and not proof.target_dead:
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_drowned_prayer_models import _put_injury
        view=MorrPhysicalView(state,changes)
        injury=replace(pc_actor_injury(view,proof.actor_id),conditions=proof.ground.conditions)
        for result in proof.after_give_ground_results:injury=result.state
        _put_injury(view,changes,proof.actor_id,injury)
    return changes

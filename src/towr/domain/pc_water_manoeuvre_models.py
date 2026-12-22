"""Finish the original paid manoeuvre after its actual water consequences.

The saved Charge/Run allowance is never executed again. Its source, completed
physical prefixes, remaining action budget and optional Test stay distinct.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.charge_models import ChargeMovementRequest,ChargeMovementResult
from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.movement_models import RunActionExecutionRequest,RunAthleticsExtensionRequest
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof,PortalManoeuvreAthletics
from towr.domain.pc_portal_prayer_models import PortalRouteSegmentRequest,PortalRouteSegmentResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def pending_pc_water_manoeuvre(state):
    from towr.domain.pc_water_route_models import pending_pc_water_route
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
    from towr.domain.pc_hazard_stagger_models import pending_pc_hazard_stagger,pending_pc_hazard_conditions
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or pending_pc_water_route(state) is not None or expected_pc_water_hazard(state) is not None
            or water_hazard_completion(state) is not None or pending_pc_hazard_stagger(state) is not None
            or pending_pc_hazard_conditions(state) is not None):return None
    done={row.producer_index for row in state.history if type(row) is PcWaterManoeuvreCompletionProof}
    for index,row in enumerate(state.history):
        if (type(row) is PcPortalManoeuvreProof and index not in done
                and any(segment.paused_water or segment.paused_stand_and_shoot for segment in row.segments)):
            return index,row
    return None


def _able(state,actor):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_injury
    if actor not in pc_combatant_actor_ids(state):return False
    from towr.domain.pc_water_route_models import water_mounted_body_can_continue
    if not water_mounted_body_can_continue(state,actor):return False
    if any(pc_actor_injury(state,actor).conditions.has(condition)
            for condition in (Condition.PRONE,Condition.DEFENCELESS)):return False
    turn=state.round_state.active_turn
    return turn is not None and turn.actor_id==actor


def _charge(original):
    from towr.rules.charge_action_execution import _complete_charge_movement_after_test
    intent=original.request.intent
    test=None
    if intent.athletics_test is not None:
        receipt=original.athletics_fates[0]
        intent=replace(intent,athletics_test=receipt.base if receipt.glorious is None else receipt.glorious.test)
        test=receipt.result
    return _complete_charge_movement_after_test(intent,test)


def _extension(state,original):
    from towr.domain.pc_broken_battlefield_models import PcBrokenRunProof
    from towr.rules.run_action_execution import execute_run_action
    from towr.domain.pc_battlefield_manoeuvre_models import build_pc_battlefield_run_extension
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_portal_manoeuvre_models import _broken_extension
    intent=original.request.intent;actor=original.actor_id
    if not _able(state,actor):return None
    if type(intent) is PcBrokenRunProof:
        base=execute_run_action(intent.request)
        if state.battlefield.spatial.placements!=base.spatial_state.placements:return None
        return _broken_extension(state,base,terrain=intent.request.crosses_difficult_terrain)
    if type(intent) is not RunActionExecutionRequest:return None
    from towr.domain.pc_beast_command_models import pc_beast_command
    if pc_beast_command(state,actor) is not None:return None
    base=execute_run_action(intent)
    # Only the actual completed base position can earn the optional Test.
    # A legitimate Hazard displacement cannot become an extra movement grant.
    if state.battlefield.spatial.placements!=base.spatial_state.placements:return None
    from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre
    from towr.domain.pc_fascinating_rift_models import active_fascinating_rift
    proposal=proposed_pc_battlefield_manoeuvre(original.source)
    if proposal is None or (proposal.target_id not in _enemies(state,actor)
            and active_fascinating_rift(state, actor, proposal.target_id) is None):
        return None
    return build_pc_battlefield_run_extension(state,base,proposal.target_id,
        base_battlefield=original.source.battlefield)


@dataclass(frozen=True,slots=True)
class WaterRunExtensionAthleticsSource:
    source:PcMeleeState
    producer_index:int
    allowance_request:RunAthleticsExtensionRequest
    athletics:PortalManoeuvreAthletics

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.producer_index) is not int:
            raise TypeError('water Run continuation retains its actual full native before-frame')
        pending=pending_pc_water_manoeuvre(self.source)
        if pending is None or pending[0]!=self.producer_index or not _same(
                self.allowance_request,_extension(self.source,pending[1])):
            raise ValueError('extra-Zone Athletics lost its actual paid and completed water Run')
        if type(self.athletics) is not PortalManoeuvreAthletics or not _same(self.athletics.base,self.allowance_request.athletics_test):
            raise ValueError('water extension price changed its actual Test before-source')
        from towr.domain.pc_portal_manoeuvre_models import _completed_athletics
        _completed_athletics(self.source,{},self.actor_id,self.athletics)

    @property
    def actor_id(self):return self.allowance_request.base_run.actor_id
    @property
    def id(self):return self.allowance_request.id
    @property
    def actor_conditions(self):return self.allowance_request.actor_conditions
    @property
    def athletics_test(self):return self.athletics.base if self.athletics.glorious is None else self.athletics.glorious.test


def _calculate(source,index,athletics,segment):
    from towr.domain.pc_portal_manoeuvre_models import _completed_athletics,_close
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_portal_prayer_models import PortalMovementPlan,PortalMovementBudget,pc_portal_segment_view
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed,_ranges
    from towr.domain.faith_morr_portal_manoeuvre_models import MorrPortalAthletics
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_portal_prayer_models import _put_portal_injury
    pending=pending_pc_water_manoeuvre(source)
    if pending is None or type(index) is not int or pending[0]!=index:
        raise ValueError('water manoeuvre completion is detached, premature or already consumed')
    original=pending[1];actor=original.actor_id;intent=original.request.intent
    changes={};charge=None;prepared=None
    if type(intent) is ChargeMovementRequest:
        allowance=_charge(original)
        if (_able(source,actor) and not pc_actor_injury(source,actor).conditions.has(Condition.BROKEN)
                and not pc_actor_injury(source,actor).conditions.has(Condition.BURDENED)
                and allowance.attack_allowed and allowance.target_id in _enemies(source,actor)
                and battlefield_range(source.battlefield,actor,allowance.target_id) is RangedWeaponRange.CLOSE):
            charge=allowance
        elif source.round_state.active_turn is not None and source.round_state.active_turn.actor_id==actor:
            slot=source.round_state.active_turn.action_slots[-1]
            if not slot.closed:changes['round_state']=_close(source.round_state,original.id+':water-ended',actor)
        if athletics is not None or segment is not None:
            raise ValueError('Charge cannot borrow an optional Run extension')
    else:
        extension=_extension(source,original)
        if extension is None:
            if athletics is not None or segment is not None:raise ValueError('no actual optional Run extension is available')
        else:
            if type(athletics) is not PortalManoeuvreAthletics or not _same(athletics.base,extension.athletics_test):
                raise ValueError('water Run extension must retain its actual prepared Athletics Test')
            effective=_completed_athletics(source,changes,actor,athletics)
            current=MorrPhysicalView(source,changes)
            if athletics.result.succeeded:
                from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre
                proposal=proposed_pc_battlefield_manoeuvre(original.source)
                target=None if proposal is None else proposal.target_id
                if target not in _enemies(current,actor):target=None
                if target is not None and current.battlefield.spatial.placement_for(target).zone_id!=extension.destination_zone_id:
                    target=None
                _,high,_,_=_ranges(current,actor)
                plan=PortalMovementPlan(actor,current.round_state,current.battlefield,
                    pc_actor_injury(current,actor).conditions,pc_battlefield_actor_speed(current,actor),
                    (extension.destination_zone_id,),
                    (target,) if target is not None and high is RangedWeaponRange.CLOSE else (),
                    PortalMovementBudget.WATER_CONTINUATION)
                prepared=PortalRouteSegmentRequest(extension.id+':water-route',pc_portal_segment_view(current),plan)
                if segment is not None:
                    if type(segment) is not PortalRouteSegmentResult or not _same(segment.request,prepared):
                        raise ValueError('water Run extension changed its actual physical route or preceding Test prices')
                    canonical=replace(segment)
                    if not _same(canonical,segment) or canonical.updates.keys()!=segment.updates.keys() or any(
                            not _same(canonical.updates[key],segment.updates[key]) for key in canonical.updates):
                        raise ValueError('water Run extension changed its canonical physical result')
                    changes.update(canonical.updates)
            else:
                if segment is not None:raise ValueError('a failed Run Athletics cannot move')
                witness=WaterRunExtensionAthleticsSource(source,index,extension,athletics)
                old=pc_actor_injury(current,actor)
                changes['morr_protections']=tuple(append_morr_mortality(ledger,
                    MorrPortalAthletics(actor,ledger.state,witness,athletics.result))
                    if ledger.target_id==actor else ledger for ledger in current.morr_protections)
                _put_portal_injury(source,changes,actor,replace(old,
                    conditions=old.conditions.with_condition(Condition.STAGGERED)))
    return changes,charge,prepared


@dataclass(frozen=True,slots=True)
class PcWaterManoeuvreCompletionProof:
    source:PcMeleeState
    producer_index:int
    athletics:PortalManoeuvreAthletics|None=None
    segment:PortalRouteSegmentResult|None=None
    updates:dict=field(init=False,repr=False,compare=False)
    charge_movement:ChargeMovementResult|None=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('water manoeuvre retains its actual native source')
        changes,charge,prepared=_calculate(self.source,self.producer_index,self.athletics,self.segment)
        if prepared is not None and self.segment is None:raise ValueError('successful Run Athletics omitted its actual route')
        object.__setattr__(self,'updates',changes);object.__setattr__(self,'charge_movement',charge)

    @property
    def actor_id(self):return self.source.history[self.producer_index].actor_id
    @property
    def id(self):return self.source.source.id+':water-manoeuvre:'+str(self.producer_index)

    @property
    def segments(self):return () if self.segment is None else (self.segment,)
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        spends=()
        if self.athletics is not None:
            spends=tuple(value for value in (self.athletics.glorious,
                None if self.athletics.result.honour_bound is None else self.athletics.result.honour_bound.activation)
                if value is not None)
        return (*spends,*(spend for segment in self.segments
            for spend in pc_portal_test_spends(segment.ordered_test_fates)))
    @property
    def portal_histories(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        return pc_portal_histories(self.source) if self.segment is None else self.segment.histories
    @property
    def portal_sides(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_sides
        return pc_portal_sides(self.source) if self.segment is None else self.segment.sides
    @property
    def battlefield(self):return self.updates.get('battlefield',self.source.battlefield)


def execute_pc_water_manoeuvre(source,rng,decisions):
    pending=pending_pc_water_manoeuvre(source)
    if pending is None:return None
    index,original=pending;extension=_extension(source,original);athletics=segment=None
    if extension is not None:
        actor=original.actor_id
        from towr.domain.test_models import Skill
        if actor in source.source.pc_activation_order:
            from towr.rules.pc_test_resolution import resolve_pc_test
            test,decline,glorious,_=resolve_pc_test(source,actor,Skill.ATHLETICS,extension.athletics_test,rng,decisions)
        else:
            from towr.rules.test_resolution import resolve_test
            test=resolve_test(extension.athletics_test,rng,decisions=decisions);decline=glorious=None
        athletics=PortalManoeuvreAthletics(extension.athletics_test,test,decline,glorious)
        _,_,prepared=_calculate(source,index,athletics,None)
        if prepared is not None:
            from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
            segment=execute_pc_portal_segment(prepared,rng,decisions)
    return PcWaterManoeuvreCompletionProof(source,index,athletics,segment)


def apply_pc_water_manoeuvre(before,proof,updates):
    if type(proof) is not PcWaterManoeuvreCompletionProof or proof.source is not before:
        raise ValueError('water manoeuvre completion changed its full native before-frame')
    canonical=replace(proof)
    if (not _same(canonical,proof) or canonical.updates.keys()!=proof.updates.keys()
            or any(not _same(canonical.updates[key],proof.updates[key]) for key in canonical.updates)):
        raise ValueError('water manoeuvre completion changed its canonical action or Test outcome')
    updates.update(canonical.updates)

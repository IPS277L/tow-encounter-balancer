"""C48: paid manoeuvre phases traverse real Portal prefixes, PG117/145.

A stopped route is an attempted phase with an actual paid budget, never a
fabricated full K1 movement result. Ordinary Athletics retains its own source
and precedes Long Charge movement; optional Run Athletics follows its base.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.charge_models import ChargeMovementRequest,ChargeMovementResult
from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,WoundRestriction,WoundRestrictionEffect
from towr.domain.movement_models import RunActionExecutionRequest,MoveCarefullyActionExecutionRequest,RunAthleticsExtensionRequest
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.faith_portal_scene_models import PortalActorSideFact
from towr.domain.faith_undead_prayer_models import PortalThresholdHistory
from towr.domain.pc_portal_prayer_models import (
    PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,PortalRouteSegmentResult,
    PortalPhysicalView,pc_portal_segment_view,pc_portal_touches_route,pc_portal_physical_subjects,
)
from towr.domain.test_models import Skill,TestRequest,TestResult
from towr.domain.turn_models import CombatActionKind,ManoeuvreKind,ActionExecutionReceipt
from towr.domain.ranged_weapon_profiles import RangedWeaponRange

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.honour_bound_models import HonourBoundUnmitigatedResult
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof


PORTAL_MANOEUVRE_RULE_ID='RULE-FAITH-003:portal-manoeuvre-attempt'


def _mandatory_before_manoeuvre(before):
    from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
    from towr.domain.pc_mount_models import expected_pc_dismount
    from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
    from towr.domain.pc_falling_models import expected_pc_falling_request,falling_acknowledgement_source
    from towr.domain.pc_companion_landing_models import expected_companion_landing
    from towr.domain.pc_monster_landing_models import expected_monster_landing
    if (expected_pc_terrain_traversal(before) is not None or expected_pc_dismount(before) is not None
            or expected_pc_mount_retention(before) is not None or expected_pc_falling_request(before) is not None
            or falling_acknowledgement_source(before) is not None or expected_companion_landing(before) is not None or expected_monster_landing(before) is not None):
        raise ValueError('actual terrain, dismount, retained body, fall or compulsory landing precedes this manoeuvre')


def _canonical_intent(before,intent=None):
    from towr.domain.pc_broken_battlefield_models import (
        _actor,expected_pc_broken_battlefield_step,PcBrokenMoveProof,PcBrokenRunProof,
    )
    from towr.domain.pc_battlefield_manoeuvre_models import (
        proposed_pc_battlefield_manoeuvre,build_pc_battlefield_charge,
        build_pc_battlefield_run,build_pc_battlefield_careful,
    )
    turn=before.round_state.active_turn
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    if turn is None or turn.actor_id not in pc_combatant_actor_ids(before):
        raise ValueError('Portal manoeuvre requires its actual living undefeated active combatant')
    if _actor(before,include_apparition=True) is not None:
        expected=expected_pc_broken_battlefield_step(before)
        if type(expected) not in (PcBrokenMoveProof,PcBrokenRunProof):
            raise ValueError('Portal Broken movement needs its actual mandatory free or Run phase')
    else:
        from towr.domain.pc_actor_models import pc_companion
        from towr.domain.pc_beast_command_models import beast_charge_proposal
        charge=beast_charge_proposal(before)
        companion=pc_companion(before,turn.actor_id)
        if companion is not None and charge is None:
            raise ValueError('the chosen passive companion policy does not grant a voluntary Portal manoeuvre')
        from towr.domain.pc_faith_models import actor_faith
        owner=actor_faith(before,turn.actor_id)
        if owner is not None and owner.current_consciousness is not None and not owner.current_consciousness.conscious:
            raise ValueError('actual unconsciousness prohibits a voluntary Portal manoeuvre')
        from towr.domain.pc_beast_command_models import pc_beast_command,pc_beast_selected_action
        if (pc_beast_command(before,turn.actor_id) is not None and charge is None
                and pc_beast_selected_action(before) is CombatActionKind.MANOEUVRE):
            from towr.domain.pc_beast_movement_models import build_beast_movement
            goal=build_beast_movement(before,run=True)
            if goal is None:raise ValueError('Portal beast Run needs its actual goal route')
            expected=goal.request
        else:
            proposal=proposed_pc_battlefield_manoeuvre(before)
            if proposal is None:raise ValueError('Portal manoeuvre needs its actual selected positioning proposal')
            builder={ManoeuvreKind.CHARGE:build_pc_battlefield_charge,
                ManoeuvreKind.RUN:build_pc_battlefield_run,ManoeuvreKind.MOVE_CAREFULLY:build_pc_battlefield_careful}[proposal.kind]
            expected=builder(before,proposal.target_id)
    if intent is not None and (type(intent) is not type(expected) or not _same(intent,expected)):
        raise ValueError('Portal manoeuvre changed its complete current selected source')
    return expected


def _parts(intent):
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    if type(intent) in (PcBrokenMoveProof,PcBrokenRunProof):
        raw=intent.request
        path=raw.traversed_zone_ids if type(intent) is PcBrokenMoveProof else (raw.destination_zone_id,)
        return intent.actor_id,None,path,type(intent) is PcBrokenMoveProof
    if type(intent) is MoveCarefullyActionExecutionRequest:
        return intent.free_movement.actor_id,None,intent.free_movement.traversed_zone_ids,False
    if type(intent) is RunActionExecutionRequest:return intent.actor_id,None,(intent.destination_zone_id,),False
    if type(intent) is ChargeMovementRequest:
        destination=intent.spatial_state.placement_for(intent.target_id).zone_id
        path=(() if intent.target_range is RangedWeaponRange.SHORT else
            (destination,) if intent.target_range is RangedWeaponRange.MEDIUM else (intent.intermediate_zone_id,destination))
        return intent.actor_id,intent.target_id,path,False
    raise TypeError('Portal manoeuvre accepts only its finite actual phase family')


def _prospective_route(before,intent):
    actor,_,path,_=_parts(intent)
    if type(intent) is RunActionExecutionRequest:
        from towr.domain.pc_beast_command_models import pc_beast_command
        if pc_beast_command(before,actor) is not None:return path
        from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre,build_pc_battlefield_run_extension
        from towr.rules.run_action_execution import execute_run_action
        proposal=proposed_pc_battlefield_manoeuvre(before)
        extension=build_pc_battlefield_run_extension(before,execute_run_action(intent),proposal.target_id)
        return path if extension is None else (*path,extension.destination_zone_id)
    from towr.domain.pc_broken_battlefield_models import PcBrokenRunProof
    if type(intent) is PcBrokenRunProof:
        from towr.rules.run_action_execution import execute_run_action
        from towr.domain.pc_battlefield_models import with_actor_placement
        allowance=execute_run_action(intent.request)
        proposed=replace(with_actor_placement(before.battlefield,actor,allowance.destination_zone_id),spatial=allowance.spatial_state)
        extension=_broken_extension(MorrPhysicalView(before,{'battlefield':proposed}),allowance,
            terrain=intent.request.crosses_difficult_terrain)
        return path if extension is None else (*path,extension.destination_zone_id)
    return path


def _touches(before,intent):
    if type(intent) is ChargeMovementRequest:
        from towr.domain.pc_stand_and_shoot_models import stand_and_shoot_aim
        if stand_and_shoot_aim(before, intent.target_id, intent.actor_id) is not None:
            return True
    return pc_portal_touches_route(before,_parts(intent)[0],_prospective_route(before,intent))


def _preflight_geometry(before,intent):
    """All potentially used GM paths exist before the first actual Test."""
    from towr.domain.pc_portal_prayer_models import _segment_paths
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    from towr.domain.pc_actor_models import pc_actor_injury
    actor,target,_,free=_parts(intent)
    if type(intent) in (PcBrokenMoveProof,PcBrokenRunProof):speed=intent.request.speed
    elif type(intent) is MoveCarefullyActionExecutionRequest:speed=intent.free_movement.speed
    else:speed=intent.speed
    route=_prospective_route(before,intent)
    view=pc_portal_segment_view(before)
    plan=PortalMovementPlan(actor,before.round_state,before.battlefield,
        pc_actor_injury(before,actor).conditions,
        speed,route,(target,) if target is not None else (),PortalMovementBudget.FREE if free else PortalMovementBudget.MANOEUVRE)
    _segment_paths(PortalRouteSegmentRequest('portal:route-preflight',view,plan))


def _broken_extension(current,base,*,terrain=False):
    from towr.domain.pc_broken_battlefield_models import pc_broken_has_enemy_in_zone,_route
    from towr.domain.pc_battlefield_manoeuvre_models import _has_athletics_source,_athletics
    from towr.domain.pc_terrain_models import terrain_test_required_for_route
    from towr.domain.pc_acrobatic_models import actor_acrobatic_source
    from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
    from towr.domain.pc_actor_models import pc_actor_injury
    actor=base.actor_id
    if not pc_broken_has_enemy_in_zone(current,actor) or not _has_athletics_source(current,actor):return None
    if (actor in current.battlefield.spatial.difficult_terrain_tested_entity_ids
            or terrain):return None
    route=_route(current,actor,1)
    if route is None:return None
    path,_=route
    if terrain_test_required_for_route(current,actor,path):return None
    return RunAthleticsExtensionRequest(base.request_id+':extension',base,
        _athletics(current,actor,base.request_id+':extension:athletics'),pc_actor_injury(current,actor).conditions,
        path[0],acrobatic=actor_acrobatic_source(current,actor),
        path_entity_ids=pc_enemy_path_blockers(current,actor,path))


@dataclass(frozen=True,slots=True)
class PcPortalManoeuvreRequest:
    source:PcMeleeState
    intent:ChargeMovementRequest|RunActionExecutionRequest|MoveCarefullyActionExecutionRequest|PcBrokenMoveProof|PcBrokenRunProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Portal manoeuvre retains its complete actual native before frame')
        _mandatory_before_manoeuvre(self.source)
        _canonical_intent(self.source,self.intent)
        if not _touches(self.source,self.intent):
            raise ValueError('ordinary manoeuvres use their existing owner when no Portal route is involved')
        _preflight_geometry(self.source,self.intent)

    @property
    def actor_id(self):return _parts(self.intent)[0]
    @property
    def id(self):
        return getattr(self.intent,'id',None) or self.intent.request.id


def build_pc_portal_manoeuvre(before,intent=None):
    return PcPortalManoeuvreRequest(before,_canonical_intent(before,intent))


@dataclass(frozen=True,slots=True)
class PortalManoeuvreAthletics:
    base:TestRequest
    result:TestResult
    decline:PcFateDecline|None=None
    glorious:FateGloriousSpendResult|None=None

    def __post_init__(self):
        from towr.domain.talent_test_source import validate_completed_talent_test
        from towr.domain.pc_melee_result_models import PcFateDecline
        from towr.domain.fate_models import FateGloriousSpendResult
        if type(self.base) is not TestRequest or type(self.result) is not TestResult:
            raise TypeError('Portal Athletics retains its actual ordinary Test and result')
        if ((self.decline is not None and type(self.decline) is not PcFateDecline)
                or (self.glorious is not None and type(self.glorious) is not FateGloriousSpendResult)):
            raise TypeError('Portal Athletics retains its actual typed PC Fate choice')
        validate_completed_talent_test(self.base if self.glorious is None else self.glorious.test,self.result)


def _close(clock,identifier,actor):
    turn=clock.active_turn
    if turn is None or turn.actor_id!=actor or not turn.action_slots or turn.action_slots[-1].closed:
        raise ValueError('a committed Portal manoeuvre requires its actual unused action budget')
    slot=turn.action_slots[-1]
    receipt=ActionExecutionReceipt(identifier,PORTAL_MANOEUVRE_RULE_ID,identifier,identifier,
        actor,clock.round_number,slot.index,slot.declaration)
    return replace(clock,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],replace(slot,execution=receipt))))


def _manoeuvre_price(before,changes,actor,identifier):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_portal_prayer_models import _put_portal_injury
    view=MorrPhysicalView(before,dict(changes));previous=pc_actor_injury(view,actor)
    after=pc_injury_after_hand_use(view,actor,CombatActionKind.MANOEUVRE,())
    if _same(after,previous):return
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.faith_morr_death_models import append_morr_mortality
    protections=list(view.morr_protections)
    for index,ledger in enumerate(protections):
        if ledger.target_id!=actor:continue
        body=pc_actor_character_body(view,actor)
        receipt=MorrBodyUse(identifier+':body-use',actor,previous,MorrBodyUseKind.MANOEUVRE,(),body.body_facts)
        if not _same(receipt.state,after):raise ValueError('Portal manoeuvre must retain its actual medical/body price')
        protections[index]=append_morr_mortality(ledger,receipt)
    changes['morr_protections']=tuple(protections)
    _put_portal_injury(before,changes,actor,after)


def _completed_athletics(before,changes,actor,receipt):
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_portal_prayer_models import _put_portal_injury
    from towr.domain.talent_test_source import validate_completed_talent_test
    current=MorrPhysicalView(before,dict(changes))
    if actor in before.source.pc_activation_order:
        effective,fate=validate_pc_test_fate(current,actor,Skill.ATHLETICS,receipt.base,receipt.result,receipt.decline,receipt.glorious)
        changes['party']=tuple(replace(row,fate=fate) if row.actor_id==actor else row for row in current.party)
    else:
        if receipt.decline is not None or receipt.glorious is not None:raise ValueError('ordinary NPC Athletics never acquires PC Fate')
        effective=receipt.base;validate_completed_talent_test(effective,receipt.result)
    from towr.domain.pc_oath_models import advance_oath_test_resources
    resources=advance_oath_test_resources(current,actor,effective,receipt.result)
    if 'oaths' in resources:changes['oaths']=resources['oaths']
    if 'party' in resources:changes['party']=resources['party']
    current=MorrPhysicalView(before,dict(changes));injury=pc_actor_injury(current,actor)
    if type(injury) is CharacterInjuryState:
        after=replace(injury,active_wound_effects=tuple(row for row in injury.active_wound_effects
            if not isinstance(row,WoundRestrictionEffect) or row.restriction is not WoundRestriction.NEXT_TEST_IS_GRIM))
        if not _same(after,injury):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            from towr.domain.faith_morr_death_models import append_morr_mortality
            changes['morr_protections']=tuple(append_morr_mortality(ledger,MorrTestConsumption(actor,
                ledger.state,effective,receipt.result)) if ledger.target_id==actor else ledger for ledger in current.morr_protections)
            _put_portal_injury(before,changes,actor,after)
    return effective


def _calculate(request,segments,athletics_fates,*,roll_segment=None,roll_athletics=None):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import with_actor_placement
    from towr.domain.pc_battlefield_manoeuvre_models import (
        _ranges,build_pc_battlefield_run_extension,proposed_pc_battlefield_manoeuvre,
    )
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    from towr.rules.run_action_execution import execute_run_action
    from towr.rules.charge_action_execution import _complete_charge_movement_after_test
    before=request.source;intent=request.intent;actor,target,path,free=_parts(intent)
    if type(segments) is not tuple or type(athletics_fates) is not tuple:
        raise TypeError('Portal phases retain immutable ordered segment and Athletics receipts')
    if any(type(row) is not PortalRouteSegmentResult for row in segments) or any(type(row) is not PortalManoeuvreAthletics for row in athletics_fates):
        raise TypeError('Portal manoeuvre cannot replace its exact concrete phase sources')
    changes={'round_state':before.round_state,'battlefield':before.battlefield,'morr_protections':before.morr_protections}
    histories=pc_portal_segment_view(before).histories;sides=pc_portal_segment_view(before).sides
    actualsegments=[];actualathletics=[];spends=[];segmentindex=0;testindex=0;charge=None
    careful=type(intent) is MoveCarefullyActionExecutionRequest
    if not free:_manoeuvre_price(before,changes,actor,request.id)
    def view():return PortalPhysicalView(MorrPhysicalView(before,dict(changes)),histories,sides)
    def can_continue():
        from towr.domain.pc_actor_models import pc_combatant_actor_ids
        return actor in pc_combatant_actor_ids(view()) and not pc_actor_injury(view(),actor).conditions.has(Condition.DEFENCELESS)
    def target_available():
        from towr.domain.pc_battlefield_movement_models import _enemies
        return target is not None and target in _enemies(view(),actor)
    def athletics(base):
        nonlocal testindex
        if roll_athletics is None:
            if testindex>=len(athletics_fates):raise ValueError('Portal manoeuvre omitted its actual Athletics Test')
            receipt=athletics_fates[testindex]
        else:receipt=roll_athletics(view(),actor,base)
        if not _same(receipt.base,base):raise ValueError('Portal Athletics changed its actual current Skill/body/Fate source')
        effective=_completed_athletics(before,changes,actor,receipt)
        actualathletics.append(receipt);testindex+=1
        if receipt.glorious is not None:spends.append(receipt.glorious)
        if receipt.result.honour_bound is not None:spends.append(receipt.result.honour_bound.activation)
        return receipt,effective
    def one_segment(route,close=(),*,budget=PortalMovementBudget.MANOEUVRE,shooting_stop=None):
        nonlocal histories,sides,segmentindex
        current=view()
        plan=PortalMovementPlan(actor,current.round_state,current.battlefield,
            pc_actor_injury(current,actor).conditions,
            intent.free_movement.speed if careful else intent.request.speed if type(intent) in (PcBrokenMoveProof,PcBrokenRunProof) else intent.speed,
            route,close,budget,stand_and_shoot_stop=shooting_stop)
        prepared=PortalRouteSegmentRequest(request.id+':portal-phase:'+str(segmentindex),current,plan)
        if roll_segment is None:
            if segmentindex>=len(segments):raise ValueError('Portal manoeuvre omitted its actual route phase')
            result=segments[segmentindex]
        else:result=roll_segment(prepared)
        if not _same(result.request,prepared) or not _same(replace(result),result):
            raise ValueError('Portal manoeuvre changed its actual preceding route phase')
        checked=replace(result)
        if result.updates.keys()!=checked.updates.keys() or any(not _same(result.updates[key],checked.updates[key]) for key in checked.updates):
            raise ValueError('Portal manoeuvre changed a cached physical update')
        changes.update(checked.updates);histories=result.histories;sides=result.sides
        actualsegments.append(result);segmentindex+=1
        for receipt in result.ordered_test_fates:
            if receipt.glorious is not None:spends.append(receipt.glorious)
            if receipt.result.test.honour_bound is not None:spends.append(receipt.result.test.honour_bound.activation)
        return result
    def segment(route,close=(),*,budget=PortalMovementBudget.MANOEUVRE):
        # The source retains its literal full route. The segment owner settles
        # each physical prefix and may pause for a real water Hazard before a
        # later edge; continuation owns the same already-paid intent.
        return one_segment(route,close,budget=budget)
    def stagger(source,test):
        old=pc_actor_injury(view(),actor)
        after=replace(old,conditions=old.conditions.with_condition(Condition.STAGGERED))
        from towr.domain.pc_portal_prayer_models import _put_portal_injury
        from towr.domain.faith_morr_portal_manoeuvre_models import MorrPortalAthletics
        from towr.domain.faith_morr_death_models import append_morr_mortality
        receipt=MorrPortalAthletics(actor,old,source,test)
        changes['morr_protections']=tuple(append_morr_mortality(ledger,receipt)
            if ledger.target_id==actor else ledger for ledger in view().morr_protections)
        # The enclosing source retains the ordinary K1 failed-Athletics
        # application. A WP refusal never enters this branch.
        _put_portal_injury(before,changes,actor,after)
    def extension_phase(extension,base_segment,close=()):
        if extension is None or not can_continue():return
        from towr.domain.portal_run_extension_models import PortalRunExtensionAthleticsSource
        planned=PortalRunExtensionAthleticsSource(base_segment,extension)
        receipt,effective=athletics(planned.athletics_test)
        if receipt.result.succeeded:
            segment((extension.destination_zone_id,),close)
        else:
            stagger(replace(planned,allowance_request=replace(extension,athletics_test=effective)),receipt.result)
    if type(intent) is ChargeMovementRequest:
        effective=intent;test=None
        if intent.athletics_test is not None:
            receipt,base=athletics(intent.athletics_test);test=receipt.result
            effective=replace(intent,athletics_test=base)
        allowance=_complete_charge_movement_after_test(effective,test)
        if not allowance.attack_allowed:
            stagger(effective,test)
            path=(intent.intermediate_zone_id,)
        from towr.domain.pc_stand_and_shoot_models import stand_and_shoot_stop
        stop = stand_and_shoot_stop(view(), intent, path, reaches_close=allowance.attack_allowed)
        result=one_segment(path,(target,) if allowance.attack_allowed else (),shooting_stop=stop)
        if result.paused_water or result.paused_stand_and_shoot:
            pass  # The same Attack slot stays open until the retained route settles.
        elif allowance.attack_allowed and not result.blocked and can_continue() and target_available():
            if not _same(result.battlefield.spatial,allowance.spatial_state):
                raise ValueError('a full Charge witness requires the exact actually achieved complete spatial route')
            charge=allowance
        else:changes['round_state']=_close(changes['round_state'],request.id+':attempt',actor)
    elif type(intent) in (PcBrokenMoveProof,PcBrokenRunProof):
        if not free:changes['round_state']=_close(before.round_state,request.id+':attempt',actor)
        result=segment(path,budget=PortalMovementBudget.FREE if free else PortalMovementBudget.MANOEUVRE)
        if not free and not result.blocked and not result.paused_water and can_continue():
            allowance=execute_run_action(intent.request)
            if not _same(result.battlefield.spatial,allowance.spatial_state):
                raise ValueError('Broken extra-Zone Athletics requires its fully completed real base Run')
            extension=_broken_extension(view(),allowance,terrain=intent.request.crosses_difficult_terrain)
            extension_phase(extension,result)
    elif careful:
        changes['round_state']=_close(before.round_state,request.id+':attempt',actor)
        proposal=proposed_pc_battlefield_manoeuvre(before);target=proposal.target_id
        _,high,_,_=_ranges(before,actor)
        targetzone=before.battlefield.spatial.placement_for(target).zone_id
        result=segment(path,(target,) if path[-1]==targetzone and high is RangedWeaponRange.CLOSE else ())
        field=result.battlefield
        moved=(field.spatial.placement_for(actor)!=before.battlefield.spatial.placement_for(actor)
            or not _same(result.sides,result.request.view.sides)
            or field.close_pairs!=before.battlefield.close_pairs)
        if moved:
            used=field.spatial.free_move_used_entity_ids
            changes['battlefield']=replace(field,spatial=replace(field.spatial,free_move_used_entity_ids=tuple(dict.fromkeys((*used,actor)))))
    else:
        allowance=execute_run_action(intent)
        changes['round_state']=_close(before.round_state,request.id+':attempt',actor)
        from towr.domain.pc_beast_command_models import pc_beast_command
        if pc_beast_command(before,actor) is not None:
            from towr.domain.pc_beast_movement_models import build_beast_movement
            goal=build_beast_movement(before,run=True)
            result=segment(path,goal.close_to_ids)
        else:
            proposal=proposed_pc_battlefield_manoeuvre(before);target=proposal.target_id
            _,high,_,_=_ranges(before,actor)
            from towr.domain.pc_fascinating_rift_models import active_fascinating_rift
            rift = active_fascinating_rift(before, actor, target)
            targetzone = rift.zone_id if rift is not None else before.battlefield.spatial.placement_for(target).zone_id
            result=segment(path,(target,) if rift is None and path[-1]==targetzone and high is RangedWeaponRange.CLOSE else ())
            if not result.blocked and not result.paused_water and can_continue() and (rift is not None or target_available()):
                if not _same(result.battlefield.spatial,allowance.spatial_state):
                    raise ValueError('optional Run extension requires its fully completed real base Run')
                extension=build_pc_battlefield_run_extension(view(),allowance,target,
                    base_battlefield=result.request.plan.previous)
                if extension is not None:
                    close=(target,) if rift is None and extension.destination_zone_id==targetzone and high is RangedWeaponRange.CLOSE else ()
                    extension_phase(extension,result,close)
    if roll_segment is None and (segmentindex!=len(segments) or testindex!=len(athletics_fates)):
        raise ValueError('Portal manoeuvre retains no unused or repeated phase/Test receipts')
    values=dict(segments=tuple(actualsegments),athletics_fates=tuple(actualathletics),battlefield=changes['battlefield'],
        portal_histories=histories,portal_sides=sides,fate_spends=tuple(spends),updates=changes,
        charge_movement=charge,terrain_is_careful=careful)
    return values


@dataclass(frozen=True,slots=True)
class PcPortalManoeuvreProof:
    request:PcPortalManoeuvreRequest
    segments:tuple[PortalRouteSegmentResult,...]
    athletics_fates:tuple[PortalManoeuvreAthletics,...]=()
    battlefield:PcBattlefieldState=field(init=False)
    portal_histories:tuple[PortalThresholdHistory,...]=field(init=False)
    portal_sides:tuple[PortalActorSideFact,...]=field(init=False)
    fate_spends:tuple[FateGloriousSpendResult|HonourBoundUnmitigatedResult,...]=field(init=False)
    charge_movement:ChargeMovementResult|None=field(init=False)
    terrain_is_careful:bool=field(init=False)
    updates:dict=field(init=False,repr=False,compare=False)

    def __post_init__(self):
        if type(self.request) is not PcPortalManoeuvreRequest:raise TypeError('Portal manoeuvre proof requires its exact full prepared source')
        replace(self.request)
        for name,value in _calculate(self.request,self.segments,self.athletics_fates).items():object.__setattr__(self,name,value)
    @property
    def source(self):return self.request.source
    @property
    def actor_id(self):return self.request.actor_id
    @property
    def id(self):return self.request.id+':portal-manoeuvre'
    @property
    def traversed_zone_ids(self):return tuple(zone for segment in self.segments for zone in segment.completed_zone_ids)


def execute_pc_portal_manoeuvre(request,rng,decisions=None):
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    from towr.rules.pc_test_resolution import resolve_pc_test
    from towr.rules.test_resolution import resolve_test
    def athletics(view,actor,base):
        if actor in view.source.pc_activation_order:
            result,decline,glorious,_=resolve_pc_test(view,actor,Skill.ATHLETICS,base,rng,decisions)
            return PortalManoeuvreAthletics(base,result,decline,glorious)
        return PortalManoeuvreAthletics(base,resolve_test(base,rng,decisions=decisions))
    values=_calculate(request,(),(),roll_segment=lambda prepared:execute_pc_portal_segment(prepared,rng,decisions),roll_athletics=athletics)
    return PcPortalManoeuvreProof(request,values['segments'],values['athletics_fates'])


def apply_pc_portal_manoeuvre(before,proof,updates):
    if type(proof) is not PcPortalManoeuvreProof or proof.source is not before:
        raise ValueError('Portal manoeuvre must extend its exact admitted native before frame')
    canonical=replace(proof)
    if not _same(proof,canonical) or proof.updates.keys()!=canonical.updates.keys() or any(
            not _same(proof.updates[key],canonical.updates[key]) for key in canonical.updates):
        raise ValueError('Portal manoeuvre changed its complete canonical physical result')
    updates.update(canonical.updates)


def pc_portal_manoeuvre_pending(state):
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    if not pc_uses_faith_journal(state) or state.battlefield is None:return False
    try:
        _mandatory_before_manoeuvre(state)
        intent=_canonical_intent(state)
    except ValueError:return False
    return _touches(state,intent)


def pc_portal_current_charge(state,actor):
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor or not turn.action_slots or turn.action_slots[-1].closed:return None
    from towr.domain.pc_actor_models import pc_actor_injury
    if any(pc_actor_injury(state,actor).conditions.has(condition) for condition in (Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN,Condition.BURDENED)):
        return None
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    proof=next((row for row in reversed(state.history) if type(row) in (PcPortalManoeuvreProof,PcWaterManoeuvreCompletionProof) and row.actor_id==actor),None)
    if proof is None or proof.charge_movement is None:return None
    movement=proof.charge_movement
    from towr.domain.pc_battlefield_models import battlefield_range
    if battlefield_range(state.battlefield,actor,movement.target_id) is not RangedWeaponRange.CLOSE:return None
    from towr.domain.charge_models import charge_movement_clock_matches
    return movement if charge_movement_clock_matches(movement,state.round_state) else None


def finish_pc_portal_charge_terrain(before,proof,updates):
    """An actual terrain fall closes that Charge, without an invented attack."""
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_actor_models import pc_actor_injury
    if type(proof) is not PcTerrainTraversalProof:return
    movement=before.history[proof.request.movement_index]
    if type(movement) is not PcPortalManoeuvreProof or movement.charge_movement is None:return
    actor=movement.actor_id
    current=MorrPhysicalView(before,updates)
    if not pc_actor_injury(current,actor).conditions.has(Condition.PRONE):return
    updates['round_state']=_close(before.round_state,proof.request.id+':portal-charge-ended',actor)

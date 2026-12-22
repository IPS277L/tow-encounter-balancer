"""Actual paid Giant Attack row and separately resolved Stomp (GM VII184–185)."""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.giant_models import (
    GiantAttackRow,giant_attack_row,giant_table_profiles,GIANT_ATTACK_RULE_ID,GIANT_JUMP_RULE_ID,
    GIANT_HEADBUTT_RULE_ID,GIANT_THROW_RULE_ID,GIANT_STOMP_RULE_ID,GIANT_CLUB_RULE_ID,GiantThrowDeclaration,
)

if TYPE_CHECKING:
    from towr.domain.turn_models import CombatRoundState, ActionExecutionReceipt
    from towr.domain.bilocation_impact_models import BilocationImpactTarget
    from towr.domain.pc_melee_result_models import PcMeleeState


def actor_giant(state,actor):
    if actor in state.source.pc_activation_order:return False
    from towr.domain.pc_monstrosity_models import actor_monstrosity
    source=actor_monstrosity(state,actor)
    return source is not None and source.giant_attacks


def _events(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return (pc_melee_proof_event(proof) for proof in state.history)


def _potential_giant(state):
    def declared(definition):
        source=definition.monstrosity
        return source is not None and source.giant_attacks
    return (any(declared(row.definition) for row in state.source.npc_sources)
        or any(declared(row.source.initial_snapshot.definition) for row in state.reinforcements))


@dataclass(frozen=True,slots=True)
class PcGiantRollProof:
    id:str
    actor_id:str
    round_number:int
    slot_index:int
    target_id:str
    die:int

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id,self.target_id))
                or self.actor_id==self.target_id or type(self.round_number) is not int or self.round_number<1
                or type(self.slot_index) is not int or self.slot_index<1):
            raise ValueError('Giant Attack table retains one actual paid slot and target')
        giant_attack_row(self.die)

    @property
    def row(self):return giant_attack_row(self.die)
    @property
    def applied_rule_ids(self):return (GIANT_ATTACK_RULE_ID,)


def current_giant_roll(state,actor=None):
    turn=state.round_state.active_turn
    if (turn is None or not turn.action_slots or actor is not None and actor!=turn.actor_id
            or not actor_giant(state,turn.actor_id)):return None
    clock=(turn.actor_id,state.round_state.round_number,turn.action_slots[-1].index)
    return next((row for row in _events(state) if type(row) is PcGiantRollProof and (
        row.actor_id,row.round_number,row.slot_index)==clock),None)


def _roll_parameters(state):
    turn=state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].closed or not actor_giant(state,turn.actor_id)
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or current_giant_roll(state) is not None):return None
    from towr.domain.turn_models import CombatActionKind,ManoeuvreKind
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    slot=turn.action_slots[-1]
    charge=current_pc_charge(state,turn.actor_id) if slot.declaration.manoeuvre is ManoeuvreKind.CHARGE else None
    if slot.declaration.kind is not CombatActionKind.ATTACK and charge is None:return None
    from towr.domain.pc_battlefield_movement_models import _enemies,pc_battlefield_attack_available
    actor=turn.actor_id
    target=charge.target_id if charge is not None else next((enemy for enemy in _enemies(state,actor)
        if pc_battlefield_attack_available(state,actor,enemy)),None)
    if target is None:return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier=pc_melee_action_id(state,actor)+':giant-roll:'+str(slot.index)
    return identifier,actor,state.round_state.round_number,slot.index,target


def expected_giant_roll(state):
    return _roll_parameters(state)


def execute_giant_roll(state,rng):
    parameters=_roll_parameters(state)
    return None if parameters is None else PcGiantRollProof(*parameters,rng.randint(1,10))


def project_giant_roll(state,proof):
    from towr.domain.faith_prayer_test_models import _same
    parameters=_roll_parameters(state)
    if parameters is None or not _same(proof,PcGiantRollProof(*parameters,proof.die)):
        raise ValueError('Giant table roll replaced its actual slot, target or committed d10 row')
    return {}


def giant_selected_profile(state,actor):
    if not actor_giant(state,actor):return None
    rolled=current_giant_roll(state,actor)
    profiles=giant_table_profiles()
    if rolled is None:return profiles[0]  # A range/Skill preview, never a paid roll substitute.
    return {GiantAttackRow.HEADBUTT:profiles[0],GiantAttackRow.DEVOUR:profiles[1],
        GiantAttackRow.GET_LOST:profiles[2],GiantAttackRow.CLUB_SWING:profiles[3],
        GiantAttackRow.JUMP_UP_DOWN:profiles[4]}[rolled.row]


def giant_selected_target(state,actor):
    roll=current_giant_roll(state,actor)
    if roll is None:return None
    if roll.row is GiantAttackRow.DEVOUR:
        return _devour_target(state,roll) or roll.target_id
    return roll.target_id


def _devour_target(state,roll):
    from towr.domain.pc_gullet_models import edible_target
    if edible_target(state,roll.actor_id,roll.target_id):return roll.target_id
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    if current_pc_charge(state,roll.actor_id) is not None:return None
    return next((target for target in _close_targets(state,roll.actor_id)
        if edible_target(state,roll.actor_id,target)),None)


def giant_headbutt_modifiers(profile):
    from towr.domain.injury_models import WoundDiceModifier
    return (WoundDiceModifier(GIANT_HEADBUTT_RULE_ID,1),) if profile.source_rule_id==GIANT_HEADBUTT_RULE_ID else ()


def giant_profile_enabled(state,actor,profile):
    if profile.source_rule_id!=GIANT_STOMP_RULE_ID:return True
    from towr.domain.pc_actor_models import pc_actor_injury
    return pc_actor_injury(state,actor).wounds<3


def _close_targets(state,actor):
    from towr.domain.pc_actor_models import pc_attack_target_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_platter_models import platter_violent_targets
    from towr.domain.pc_gullet_models import gullet_target_allowed
    from towr.domain.pc_actor_models import pc_spatial_actor_id
    return platter_violent_targets(state,actor,tuple(target for target in pc_attack_target_ids(state,actor)
        if gullet_target_allowed(state,actor,target) and battlefield_range(state.battlefield,actor,
            pc_spatial_actor_id(state,target)) is RangedWeaponRange.CLOSE))


@dataclass(frozen=True,slots=True)
class PcGiantJumpProof:
    id:str
    roll:PcGiantRollProof
    targets:tuple[tuple[str,BilocationImpactTarget|None],...]
    round_state:CombatRoundState
    receipt:ActionExecutionReceipt

    @property
    def actor_id(self):return self.roll.actor_id
    @property
    def applied_rule_ids(self):return (GIANT_JUMP_RULE_ID,)


def expected_giant_jump(state):
    roll=current_giant_roll(state)
    if (roll is None or roll.row is not GiantAttackRow.JUMP_UP_DOWN or state.pending
            or state.pending_wound is not None or state.magic_pending is not None):return None
    turn=state.round_state.active_turn
    slot=turn.action_slots[-1]
    if slot.closed:return None
    from towr.domain.pc_bilocation_combat import physical_spell_targets,bilocation_targets_by_placement
    from towr.domain.pc_actor_models import pc_attack_target_ids,pc_opponent_ids,pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_platter_models import platter_violent_targets
    from towr.domain.turn_models import ActionExecutionReceipt
    identifier=roll.id+':jump'
    bodies=bilocation_targets_by_placement(state)
    opponents=pc_opponent_ids(state,roll.actor_id)
    attached=tuple(target for target in pc_attack_target_ids(state,roll.actor_id) if target not in opponents)
    placements=(*physical_spell_targets(state,opponents,origin=roll.actor_id,reachable=True),*attached)
    targets=tuple((placement,bodies.get(placement)) for placement in platter_violent_targets(state,roll.actor_id,placements)
        if battlefield_range(state.battlefield,roll.actor_id,pc_spatial_actor_id(state,placement)) is RangedWeaponRange.CLOSE)
    receipt=ActionExecutionReceipt(identifier+':execute',GIANT_JUMP_RULE_ID,identifier,identifier,
        roll.actor_id,roll.round_number,roll.slot_index,slot.declaration)
    clock=replace(state.round_state,active_turn=replace(turn,action_slots=(
        *turn.action_slots[:-1],replace(slot,execution=receipt))))
    return PcGiantJumpProof(identifier,roll,targets,clock,receipt)


def project_giant_jump(state,proof):
    from towr.domain.faith_prayer_test_models import _same
    expected=expected_giant_jump(state)
    if not _same(expected,proof):raise ValueError('Giant Jump changed its paid action or actual Close enemies')
    return dict(round_state=proof.round_state)


@dataclass(frozen=True,slots=True)
class PcGiantUnavailableProof:
    id:str
    roll:PcGiantRollProof
    reason:str
    round_state:CombatRoundState
    receipt:ActionExecutionReceipt

    @property
    def actor_id(self):return self.roll.actor_id

    @property
    def applied_rule_ids(self):return (GIANT_ATTACK_RULE_ID,)


def expected_giant_unavailable(state):
    roll=current_giant_roll(state)
    if (roll is None or roll.row is not GiantAttackRow.DEVOUR or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or _devour_target(state,roll) is not None):return None
    turn=state.round_state.active_turn
    slot=turn.action_slots[-1]
    if slot.closed:return None
    from towr.domain.turn_models import ActionExecutionReceipt
    identifier=roll.id+':unavailable'
    receipt=ActionExecutionReceipt(identifier+':execute',GIANT_ATTACK_RULE_ID,identifier,identifier,
        roll.actor_id,roll.round_number,roll.slot_index,slot.declaration)
    clock=replace(state.round_state,active_turn=replace(turn,action_slots=(
        *turn.action_slots[:-1],replace(slot,execution=receipt))))
    return PcGiantUnavailableProof(identifier,roll,'inedible_target',clock,receipt)


def project_giant_unavailable(state,proof):
    from towr.domain.faith_prayer_test_models import _same
    expected=expected_giant_unavailable(state)
    if not _same(proof,expected):
        raise ValueError('Giant unavailable row requires the actual inedible targets and paid slot')
    return dict(round_state=proof.round_state)


def current_giant_jump(state):
    if not _potential_giant(state):return None
    from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof
    used={row.action_id for row in _events(state) if type(row) is PcWeaponAreaEndProof}
    return next((row for row in _events(state) if type(row) is PcGiantJumpProof and row.id not in used),None)


def expected_giant_hazard(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    jump=current_giant_jump(state)
    if jump is None:return None
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponAreaEndProof,_hazard_request
    from towr.domain.test_models import Skill
    target=next_giant_jump_target(state,jump)
    if target is None:return PcWeaponAreaEndProof(jump.id)
    placement,actor,body=target
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    focused=current_bilocation_target(state,actor)
    if body is not None and focused is not None and focused!=body:return None
    return _hazard_request(state,actor,jump.id,3,GIANT_JUMP_RULE_ID,
        skill=Skill.ENDURANCE,placement_id=placement if body is not None else None)


def next_giant_jump_target(state,jump=None):
    jump=current_giant_jump(state) if jump is None else jump
    if jump is None:return None
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_attached_monstrosity,pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    used={row.request.placement_id or row.request.actor_id for row in _events(state)
        if type(row) is PcWeaponHazardProof and row.request.event_id==jump.id}
    live=pc_active_actor_ids(state)
    for placement,body in jump.targets:
        actor=placement if body is None else body.effect.caster_id
        present=actor in live or (pc_attached_monstrosity(state,actor) is not None
            and not injury_is_defeated(pc_actor_injury(state,actor)))
        if placement not in used and present and (body is None or frozen_bilocation_body_present(state,body)):
            return placement,actor,body
    return None


def expected_giant_jump_focus(state):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    target=next_giant_jump_target(state)
    return None if target is None else focus_for_bilocation_target(state,target[2])


def giant_hazard_disposition(state,request,result):
    if result.profile_wound is None or not result.profile_wound.state.defeated:return None
    jump=current_giant_jump(state)
    if jump is None or request.event_id!=jump.id:raise ValueError('Giant Jump Hazard lost its paid parent action')
    from towr.domain.pc_summon_defeat_models import summon_attack_pair,_outcome
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    if summon_attack_pair(state,jump.actor_id,request.actor_id):return _outcome(state,jump.actor_id,request.actor_id)
    return original_unsteady_disposition(state.source,jump.actor_id,request.actor_id)


def build_giant_strike(state,receipt):
    """One follow-up Club hit or independent Stomp in the same actual action."""
    from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant,natural_target_available
    from towr.domain.pc_melee_result_models import PcAttackProof,prepare_pc_weapon_kernel
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof,PcImmediateStrikeRequest
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_injury
    from towr.domain.condition_models import Condition
    from towr.domain.turn_models import CombatActionKind,ManoeuvreKind
    actor=receipt.actor_id
    from towr.domain.pc_warped_form_models import current_warped_form
    if pending_giant_throw(state) is not None or current_warped_form(state) is not None or expected_giant_landing(state) is not None:
        return None
    roll=current_giant_roll(state,actor)
    if roll is None or actor not in pc_combatant_actor_ids(state) or not state.live_party or not state.live_enemies:return None
    if any(pc_actor_injury(state,actor).conditions.has(value) for value in (Condition.DEFENCELESS,Condition.BROKEN)):
        return None
    primary=next((row for row in _events(state) if type(row) is PcAttackProof and row.execution.slot.execution==receipt),None)
    jump=next((row for row in _events(state) if type(row) in (PcGiantJumpProof,PcGiantUnavailableProof)
        and row.receipt==receipt),None)
    if primary is None and jump is None or current_giant_jump(state) is not None:return None
    previous=tuple(row for row in _events(state) if type(row) is PcImmediateStrikeProof
        and type(row.request.decision) is MonstrosityStrikeGrant and row.request.grant.source_execution==receipt)
    if any(row.weapon_intent.natural_attack.source_rule_id==GIANT_STOMP_RULE_ID for row in previous):return None
    club=giant_table_profiles()[3];stomp=giant_table_profiles()[4]
    targets=_close_targets(state,actor)
    used={row.request.target_id for row in previous if row.weapon_intent.natural_attack==club}
    if primary is not None:used.add(primary.request.target_id)
    legal=tuple(target for target in targets if target not in used and natural_target_available(state,actor,target,club))
    if roll.row is GiantAttackRow.CLUB_SWING and legal:
        profile,target=club,legal[0]
    else:
        if not giant_profile_enabled(state,actor,stomp):return None
        legal=tuple(target for target in targets if natural_target_available(state,actor,target,stomp))
        if not legal:return None
        fresh=tuple(target for target in legal if target not in used)
        profile,target=stomp,(fresh or legal)[0]
    grant=MonstrosityStrikeGrant(receipt.source_request_id+':natural:'+str(len(previous)+1),receipt,target,profile)
    intent=build_pc_explicit_attack_weapon_intent(state,actor,target,grant.id,natural_attack=profile)
    charge=primary.request.charge_movement if primary is not None else None
    kernel,protection=prepare_pc_weapon_kernel(state,intent,grant.id,series_charge=charge)
    return PcImmediateStrikeRequest(grant,state.round_state,kernel,intent),protection


def _throw_attack(state):
    if not _potential_throw(state):return None
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.giant_models import GiantThrowImpactSpec
    from towr.domain.attack_models import AttackOutcome
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    used={row.attack_id for row in _events(state) if type(row) is PcGiantThrowProof}
    for proof in reversed(tuple(_events(state))):
        if pc_turn_start_evidence(proof) is not None:break
        if type(proof) not in pc_kernel_attack_types() or proof.request.id in used:continue
        attack=pc_kernel_resolution(proof).attack
        if type(attack.impact_spec) is GiantThrowImpactSpec and attack.outcome is AttackOutcome.HIT:
            return proof
    return None


def _potential_throw(state):
    from towr.domain.ogre_models import ogre_source
    return (_potential_giant(state) or any(ogre_source(row.definition) for row in state.source.npc_sources)
        or any(ogre_source(row.source.initial_snapshot.definition) for row in state.reinforcements))


def _path(graph,origin,destination):
    if origin==destination:return ()
    for first in graph.adjacent_zone_ids(origin):
        if first==destination:return (first,)
        if graph.are_adjacent(first,destination):return (first,destination)
    return None


def _throw_route(state,attack):
    """Choose one actual declared landing, otherwise farthest lawful ground."""
    from towr.domain.pc_battlefield_models import _zone_distance,battlefield_is_midair
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present,current_bilocation_target
    from towr.domain.pc_portal_prayer_models import (
        PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,pc_portal_segment_view,_segment_paths,
    )
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_movement_block_models import pc_physical_path_blockers
    from towr.domain.pc_mount_models import pc_is_mounted
    actor=attack.request.actor_id;target=attack.request.target_id
    body=attack.request.kernel_request.bilocation_target
    focused=current_bilocation_target(state,target)
    if body is not None and (not frozen_bilocation_body_present(state,body)
            or focused is not None and focused!=body):return None,None
    field=state.battlefield
    placements={row.entity_id for row in field.spatial.placements}
    if target not in placements or actor not in placements or pc_is_mounted(state,target):return None,None
    spatial=field.spatial
    origin=spatial.placement_for(target).zone_id
    giant=spatial.placement_for(actor).zone_id
    from towr.domain.ogre_models import OGRE_THROW_RULE_ID
    from towr.domain.pc_demigryph_models import pc_kernel_resolution
    impact=pc_kernel_resolution(attack).attack.impact_spec
    ogre=impact.rule_id==OGRE_THROW_RULE_ID
    declaration=next((row for row in getattr(state.source.battlefield,'ogre_throws' if ogre else 'giant_throws',()) if (
        row.actor_id,row.round_number)==(actor,state.round_state.round_number)),None)
    candidates=tuple(zone for zone in spatial.graph.zone_ids
        if not battlefield_is_midair(field,zone,zone=True) and _zone_distance(spatial.graph,giant,zone)<=2
        and _path(spatial.graph,origin,zone) is not None)
    if declaration is not None:
        candidates=(declaration.zone_id,) if declaration.zone_id in candidates else ()
    else:
        candidates=tuple(sorted(candidates,key=lambda zone:(-_zone_distance(spatial.graph,giant,zone),zone)))
    for zone in candidates:
        path=_path(spatial.graph,origin,zone)
        if pc_physical_path_blockers(state,target,path):continue
        from towr.domain.pc_gullet_models import gullet_containment
        if gullet_containment(state,target) is not None:continue
        plan=PortalMovementPlan(target,state.round_state,field,pc_actor_injury(state,target).conditions,
            pc_battlefield_actor_speed(state,target),path,(),PortalMovementBudget.FORCED)
        request=PortalRouteSegmentRequest(attack.request.id+(':mighty-throw:route' if ogre else ':giant-throw:route'),pc_portal_segment_view(state),plan)
        try:_segment_paths(request)
        except ValueError:continue
        return declaration,request
    return declaration,None


@dataclass(frozen=True,slots=True)
class PcGiantThrowProof:
    source:PcMeleeState
    attack_id:str
    actor_id:str
    target_id:str
    segment:'PortalRouteSegmentResult|None'=None
    declaration:GiantThrowDeclaration|OgreThrowDeclaration|None=field(init=False)
    on_top_actor_id:str|None=field(init=False)
    landing_body:BilocationImpactTarget|None=field(init=False)
    rule_id:str=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
        from towr.domain.faith_prayer_test_models import _same
        if type(self.source) is not PcMeleeState:raise TypeError('Get Lost requires its actual native source')
        attack=_throw_attack(self.source)
        if attack is None or (self.attack_id,self.actor_id,self.target_id)!=(
                attack.request.id,attack.request.actor_id,attack.request.target_id):
            raise ValueError('Get Lost physical follow-up changed the actual successful attack')
        declaration,expected=_throw_route(self.source,attack)
        from towr.domain.pc_demigryph_models import pc_kernel_resolution
        rule=pc_kernel_resolution(attack).attack.impact_spec.rule_id
        if expected is None:
            if self.segment is not None:raise ValueError('Get Lost cannot invent a physical destination')
        elif (type(self.segment) is not PortalRouteSegmentResult or not _same(self.segment.request,expected)
                or not _same(self.segment,replace(self.segment))):raise ValueError('Get Lost changed its actual physical route and Tests')
        chosen=None
        landing_body=None
        if self.segment is not None and declaration is not None and getattr(declaration,'on_top_actor_id',None) is not None:
            spatial=self.segment.battlefield.spatial
            landed=spatial.placement_for(self.target_id).zone_id
            occupant=declaration.on_top_actor_id
            from towr.domain.pc_bilocation_combat import (
                declared_bilocation_placement,bilocation_body_targets,surviving_bilocation_target,
            )
            from towr.domain.pc_gullet_models import gullet_external_target
            body=getattr(declaration,'on_top_body',None)
            placement=declared_bilocation_placement(self.source,occupant,body)
            if placement is not None and body is not None:
                landing_body=bilocation_body_targets(self.source,occupant).get(placement)
                if landing_body is None:
                    landing_body=surviving_bilocation_target(self.source,occupant)
            if (not self.segment.blocked and not self.segment.interrupted and not self.segment.paused_water
                    and landed==declaration.zone_id and occupant!=self.target_id
                    and placement in tuple(row.entity_id for row in spatial.placements)
                    and spatial.placement_for(placement).zone_id==landed
                    and gullet_external_target(self.source,placement)):
                chosen=occupant
        object.__setattr__(self,'declaration',declaration)
        object.__setattr__(self,'on_top_actor_id',chosen)
        object.__setattr__(self,'landing_body',landing_body)
        object.__setattr__(self,'rule_id',rule)

    @property
    def id(self):return self.attack_id+':giant-throw'
    @property
    def applied_rule_ids(self):return (self.rule_id,)
    @property
    def segments(self):return () if self.segment is None else (self.segment,)
    @property
    def battlefield(self):
        if self.segment is None:return self.source.battlefield
        # A same-Zone throw separates this enemy from its former Close pair.
        from towr.domain.pc_battlefield_models import with_actor_placement
        field=self.segment.battlefield
        return with_actor_placement(field,self.target_id,field.spatial.placement_for(self.target_id).zone_id)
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


def pending_giant_throw(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    return _throw_attack(state)


def expected_giant_throw_focus(state):
    attack=pending_giant_throw(state)
    if attack is None:return None
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target,frozen_bilocation_body_present
    body=attack.request.kernel_request.bilocation_target
    if body is None or not frozen_bilocation_body_present(state,body):return None
    return focus_for_bilocation_target(state,body)


def execute_giant_throw(state,rng,decisions=None):
    attack=pending_giant_throw(state)
    if attack is None or expected_giant_throw_focus(state) is not None:return None
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    before=canonical_pc_bound_frame(state)
    _,request=_throw_route(before,attack)
    segment=None if request is None else execute_pc_portal_segment(request,rng,decisions)
    return PcGiantThrowProof(before,attack.request.id,attack.request.actor_id,attack.request.target_id,segment)


def project_giant_throw(state,proof):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.faith_prayer_test_models import _same
    if not _same(proof.source,canonical_pc_bound_frame(state)) or not _same(proof,replace(proof)):
        raise ValueError('Get Lost physical follow-up lost its actual paid source')
    updates={} if proof.segment is None else dict(proof.segment.updates)
    if proof.segment is not None:
        updates['battlefield']=proof.battlefield
    return updates


@dataclass(frozen=True,slots=True)
class PcGiantLandingProof:
    activation_id:str
    actor_id:str
    target_ids:tuple[str,...]
    body_targets:tuple[tuple[str,BilocationImpactTarget],...]=()

    def __post_init__(self):
        from towr.domain.pc_warped_form_models import validate_stagger_wave_targets
        validate_stagger_wave_targets(self.actor_id,self.target_ids,self.body_targets)
        if type(self.activation_id) is not str or len(self.target_ids)!=1:
            raise ValueError('Get Lost requires one confirmed actual landing occupant')

    @property
    def id(self):return self.activation_id
    @property
    def applied_rule_ids(self):return (GIANT_THROW_RULE_ID,)


def expected_giant_landing(state):
    if (not _potential_giant(state) or state.pending or state.pending_wound is not None
            or state.magic_pending is not None):return None
    from towr.domain.pc_warped_form_models import current_warped_form
    if current_warped_form(state) is not None:return None
    from towr.domain.pc_water_route_models import pending_pc_water_route
    if pending_pc_water_route(state) is not None:return None
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
    from towr.domain.water_scene_models import WaterHazardFrequency
    hazard=expected_pc_water_hazard(state)
    if water_hazard_completion(state) is not None or hazard is not None and hazard.fact.frequency is WaterHazardFrequency.CROSSING:return None
    used={row.activation_id for row in _events(state) if type(row) is PcGiantLandingProof}
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.pc_bilocation_combat import bilocation_body_targets,frozen_bilocation_body_present
    from towr.domain.pc_gullet_models import gullet_external_target
    from towr.domain.pc_platter_models import platter_prevents_violence
    live=pc_combatant_actor_ids(state)
    for proof in reversed(tuple(_events(state))):
        if type(proof) is not PcGiantThrowProof or proof.id+':landing' in used:continue
        occupant=proof.on_top_actor_id
        if occupant is None and getattr(proof.declaration,'on_top_actor_id',None) is not None and proof.segment is not None and proof.segment.paused_water:
            declaration=proof.declaration
            body=proof.landing_body
            placement=(declaration.on_top_actor_id if body is None else next((identifier for identifier,target in
                bilocation_body_targets(state,declaration.on_top_actor_id).items() if target==body),declaration.on_top_actor_id))
            if getattr(declaration,'on_top_body',None) is not None and body is None:continue
            if (state.battlefield.spatial.placement_for(proof.target_id).zone_id==declaration.zone_id
                    and declaration.on_top_actor_id in live
                    and state.battlefield.spatial.placement_for(placement).zone_id==declaration.zone_id
                    and gullet_external_target(state,placement)):
                occupant=declaration.on_top_actor_id
        if occupant not in live or platter_prevents_violence(state,proof.actor_id,occupant):continue
        body=proof.landing_body
        if body is not None and not frozen_bilocation_body_present(state,body):continue
        return PcGiantLandingProof(proof.id+':landing',proof.actor_id,(occupant,),
            () if body is None else ((occupant,body),))
    return None


def validate_giant_order(state,proof):
    if not _potential_throw(state):return
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof,PcAttackProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    if type(proof) is PcGiantRollProof:return
    if type(proof) in (PcAttackProof,PcGiantJumpProof,PcGiantUnavailableProof) and expected_giant_roll(state) is not None:
        raise ValueError('Giant Attack must retain the actual d10 before choosing its row')
    if type(proof) is PcAttackProof and (expected_giant_jump(state) is not None or expected_giant_unavailable(state) is not None):
        raise ValueError('Giant Jump or unavailable row resolves without an ordinary attack')
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,
            PcTurnEndProof,PcIncapacitatedTurnEndProof,PcImmediateStrikeProof) or pc_proof_executes_action(proof):
        if (pending_giant_throw(state) is not None or expected_giant_landing(state) is not None
                or current_giant_jump(state) is not None):
            raise ValueError('Giant Attack must settle its actual throw, landing and Hazards before ordinary continuation')

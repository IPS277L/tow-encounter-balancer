"""Actual reactive Give Ground, PG1.4 V119/123 and ADR-0140.

PG119 separately forbids moving through enemies, obstacles and areas the
creature treats as Difficult Terrain. That prohibition applies to reactive
Give Ground too; PG115's own-turn Athletics timing does not waive it.
This owner spends neither a combat action nor the once-per-turn free move.
"""
from __future__ import annotations
from towr.domain.pc_acrobatic_models import actor_acrobatic_source
from towr.domain.pc_movement_block_models import pc_enemy_path_blockers, pc_physical_path_blockers

from towr.domain.pc_demigryph_models import pc_kernel_attack_types

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition,ConditionState,StaggerChoice
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,WoundRestriction
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement,battlefield_is_midair
from towr.domain.resolution_models import (
    GiveGroundRequest,GiveGroundResolutionRequest,GiveGroundResolutionResult,
    ConditionAfterGiveGroundRequest,ConditionAfterGiveGroundResult,GiveGroundDestinationPreference,
)
from towr.rules.spatial_resolution import resolve_give_ground
from towr.rules.condition_effect_resolution import resolve_condition_after_give_ground

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Give Ground requires exact actual actor identifiers')


def _injury(state,actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    return pc_actor_injury(state, actor)


def _known_pair(state,actor,attacker,*,allow_friendly_source=False):
    _id(actor)
    if attacker is not None:_id(attacker)
    if type(allow_friendly_source) is not bool:
        raise TypeError('friendly Give Ground source permission must be an exact bool')
    if attacker is None and not allow_friendly_source:
        raise ValueError('an Attack retreat requires its actual opposing attacker')
    if actor==attacker and not allow_friendly_source:
        raise ValueError('an actor cannot Give Ground away from itself')
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    actors=(*state.source.pc_activation_order,*pc_npc_actor_ids(state),
        *(row.snapshot.state.actor_id for row in state.companions
          if row.retained_since_round is not None or row.snapshot.definition.monstrosity is not None
            and any(mount.actor_id==row.rider_id and mount.mounted for mount in state.mounts)),
        *(row.source.actor_id for row in getattr(state,'summons',()) if not row.vanished))
    if actor not in actors or attacker is not None and attacker not in actors:
        raise ValueError('Give Ground requires two actual source participants')
    if not allow_friendly_source and pc_actor_side(state, actor) is pc_actor_side(state, attacker):
        from towr.domain.pc_beast_command_models import pc_beast_attack_command
        if pc_beast_attack_command(state,attacker,actor) is None:
            raise ValueError('Give Ground requires an opposing or actually commanded attacker')


def _enemies(state,actor):
    from towr.domain.pc_actor_models import pc_opponent_ids
    return pc_opponent_ids(state, actor)


def give_ground_allies_in_zone(state, actor, zone):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids, pc_actor_side
    spatial = state.battlefield.spatial
    return tuple(other for other in pc_combatant_actor_ids(state, pc_actor_side(state, actor))
        if other != actor and spatial.placement_for(other).zone_id == zone)


def give_ground_request(state, source, actor, attacker, destination, *, away_from_zone_id=None):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_spatial_actor_id
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_catalog import TalentId
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    injury_actor=actor
    actor=pc_spatial_actor_id(state,actor)
    attacker=None if attacker is None else pc_spatial_actor_id(state,attacker)
    talents = {row.id: row for row in actor_acquired_talents(state, injury_actor)}
    resolute = talents.get(TalentId.RESOLUTE)
    valour = talents.get(TalentId.VALOUR_OF_AGES)
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    path = () if destination == origin else (destination,)
    close = tuple(other for other in pc_combatant_actor_ids(state)
        if other != actor and battlefield_range(state.battlefield, actor, other)
        is RangedWeaponRange.CLOSE) if resolute is not None and not path else ()
    from towr.domain.pc_monstrosity_models import effective_actor_monstrosity
    enemies = _enemies(state,actor)
    monsters = (tuple(other for other in enemies if effective_actor_monstrosity(state,other) is not None)
        if effective_actor_monstrosity(state,actor) is not None else None)
    return GiveGroundResolutionRequest(source, spatial, actor, destination, _injury(state, injury_actor).conditions,
        away_from_entity_id=None if actor == attacker else attacker,
        away_from_zone_id=away_from_zone_id,
        enemy_entity_ids=enemies, monstrosity_enemy_ids=monsters, acrobatic=actor_acrobatic_source(state, actor),
        crosses_obstacle=bool(pc_physical_path_blockers(state, actor, path)),
        path_entity_ids=pc_enemy_path_blockers(state, actor, path), resolute=resolute, valour=valour,
        close_before=close, ally_entity_ids=give_ground_allies_in_zone(state, actor, destination)
        if valour is not None else (),
        has_given_ground_this_turn=given_ground_this_turn(state,actor)
        if source.destination_preference is GiveGroundDestinationPreference.VERTICAL_MIDAIR_IF_ABLE else None)


def given_ground_this_turn(state, actor):
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_interceptor_models import _ground
    for entry in reversed(state.history):
        proof = pc_melee_proof_event(entry)
        if pc_turn_start_evidence(proof) is not None:
            break
        ground = _ground(proof)
        if ground is not None and ground.mover_id == actor:
            return True
    return False


def give_ground_path(request):
    return () if request.within_zone else (request.destination_zone_id,)


@dataclass(frozen=True,slots=True)
class PcGiveGroundContext:
    actor_id: str
    attacker_id: str | None
    can_leave: bool
    given_this_round: bool
    destination_zone_id: str | None

    def __post_init__(self):
        _id(self.actor_id)
        if self.attacker_id is not None:_id(self.attacker_id)
        if type(self.can_leave) is not bool or type(self.given_this_round) is not bool:
            raise TypeError('Give Ground context retains exact boolean facts')
        if self.destination_zone_id is not None:_id(self.destination_zone_id)
        if self.can_leave!=(self.destination_zone_id is not None):
            raise ValueError('Give Ground requires its actual available destination')


def pc_give_ground_context(state,actor,attacker,*,allow_friendly_source=False, away_from_zone_id=None,
        destination_preference=GiveGroundDestinationPreference.ANY_VALID_ADJACENT):
    """Choose a real destination, preferring to avoid entering enemy Zones.

    The secondary-impact owner may retain a friendly/self source. A self
    impact has no distinct actor to move away from; it invents no substitute.
    Primary Attack callers keep the strict opposing-participant guard.
    """
    _known_pair(state,actor,attacker,allow_friendly_source=allow_friendly_source)
    from towr.domain.pc_actor_models import pc_spatial_actor_id
    mover=pc_spatial_actor_id(state,actor)
    before=state.battlefield
    given=before is not None and mover in before.spatial.gave_ground_entity_ids
    monstrous = destination_preference is GiveGroundDestinationPreference.VERTICAL_MIDAIR_IF_ABLE
    if monstrous:
        from towr.domain.pc_monstrosity_models import effective_actor_monstrosity
        from towr.domain.monstrosity_models import MonstrosityReactionKind
        monster=effective_actor_monstrosity(state,actor)
        if monster is None or monster.reaction is not MonstrosityReactionKind.FLIGHT:
            raise ValueError('Monstrous Flight retreat requires its actual creature source')
        given = given_ground_this_turn(state,mover)
    blocked=PcGiveGroundContext(actor,attacker,False,given,None)
    from towr.domain.pc_npc_wound_models import brute_must_choose_wound
    if brute_must_choose_wound(state,actor):
        return blocked
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_gullet_models import gullet_containment
    if pit_burial(state,actor) is not None or gullet_containment(state,actor) is not None:
        return blocked
    from towr.domain.pc_drowned_prayer_models import pc_drowned_give_ground_prohibited
    if pc_drowned_give_ground_prohibited(state,actor):return blocked
    if before is None or state.source.battlefield is None or given:
        return blocked
    injury=_injury(state,actor)
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    if pc_undead_minion_source(state, actor) is not None:
        return blocked
    if (getattr(injury,'dead',False) or getattr(injury,'defeated',False)
            or actor in state.exited_npc_ids
            or any(injury.conditions.has(condition) for condition in (Condition.PRONE,Condition.DEFENCELESS))):
        return blocked
    from towr.domain.pc_briarroot_models import briarroot_allows_give_ground
    if not briarroot_allows_give_ground(state,actor):
        return blocked
    # This personal injury makes every displacement Difficult Terrain (PG190),
    # so it cannot be laundered through a merely open destination Zone.
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_heavy_wound_models import restriction_sources
        from towr.domain.pc_talisman_models import actor_has_talisman
        from towr.domain.talisman_models import TalismanKind
        if (restriction_sources(injury,WoundRestriction.MOVEMENT_IS_DIFFICULT_TERRAIN)
                and not actor_has_talisman(state, actor, TalismanKind.RUNIC_PASSKEY)):
            return blocked
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available,movement_keeps_briarroot_close
    from towr.domain.pc_scene_feature_models import difficult_terrain_crossed
    origin=before.spatial.placement_for(actor).zone_id
    source=GiveGroundRequest(state.source.id+':give-ground-query:'+actor+':'+(attacker or 'environment'),
        destination_preference=destination_preference)
    candidates=[]
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    adjacent = before.spatial.graph.adjacent_zone_ids(origin)
    destinations = ((*adjacent, origin) if away_from_zone_id is None and actor_has_talent(state, actor, TalentId.RESOLUTE)
        else adjacent)
    for destination in destinations:
        path = () if destination == origin else (destination,)
        if not battlefield_path_available(state,mover,path,monstrous_retreat=monstrous):
            continue
        from towr.domain.pc_portal_give_ground_models import portal_give_ground_route_unavailable
        if portal_give_ground_route_unavailable(state,mover,destination):
            continue
        flying=any(battlefield_is_midair(before,zone,zone=True) for zone in (origin,destination))
        if difficult_terrain_crossed(state,actor,before,path,moved=True,flying=flying):
            continue
        try:
            request=give_ground_request(state,source,actor,attacker,destination,away_from_zone_id=away_from_zone_id)
            actual=resolve_give_ground(request)
        except ValueError:
            continue
        following=with_actor_placement(before,mover,destination)
        following=replace(following,spatial=actual.state)
        if not movement_keeps_briarroot_close(state,mover,following):
            continue
        candidates.append((actual.entered_enemy_zone,destination))
    if not candidates:
        return blocked
    if monstrous:
        vertical = tuple(air for air, ground in before.air_to_ground if ground == origin)
        destination = min(candidates,key=lambda row:(row[1] not in vertical,row[0],row[1]))[1]
        return PcGiveGroundContext(actor,attacker,True,given,destination)
    from towr.domain.pc_fight_as_one_models import pc_crown_give_ground_destination
    selected=pc_crown_give_ground_destination(state,actor,attacker,candidates)
    destination = min(candidates, key=lambda row: (row[0], row[1] != origin, row[1]))[1] if selected is None else selected
    return PcGiveGroundContext(actor,attacker,True,given,destination)


def automatic_pc_stagger_reaction(state, target):
    """The existing role policy, shared by continuations of the same price."""
    if target in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        return state.source.participant(target).policy is PcMeleePolicy.AUTOMATIC_COMBAT
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    return (pc_companion(state, target) is not None
        or pc_summon(state,target) is not None
        or pc_actor_npc_snapshot(state, target).definition.generated_components is not None)


class _AttackDecisions:
    def __init__(self,state,request,base):
        self.state=state
        self.request=request
        self.base=base

    def __getattr__(self,name):
        return getattr(self.base,name)

    def choose_monstrosity_impact(self, *, request, owner, choices):
        from towr.domain.pc_monstrosity_models import monstrosity_impact_choice
        return monstrosity_impact_choice(self.state, request, self.request.target_id)

    def choose_repeated_stagger(self,*,request,allowed_choices):
        if request.id!=self.request.kernel_request.id+':stagger':
            return self.base.choose_repeated_stagger(request=request,allowed_choices=allowed_choices)
        target=self.request.target_id
        automatic=automatic_pc_stagger_reaction(self.state,target)
        if not automatic:
            return self.base.choose_repeated_stagger(request=request,allowed_choices=allowed_choices)
        context=pc_give_ground_context(self.state,target,self.request.actor_id)
        for choice in (StaggerChoice.GIVE_GROUND,StaggerChoice.FALL_PRONE,StaggerChoice.SUFFER_WOUND):
            if choice in allowed_choices and (choice is not StaggerChoice.GIVE_GROUND or context.can_leave):
                return choice
        raise ValueError('the actual repeated-Stagger source has no legal reaction')


def pc_attack_decisions(state,request,base):
    """Adapt only this actual primary K1 Stagger; every other decision is delegated."""
    from towr.domain.action_execution_models import AttackActionExecutionRequest
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeRequest
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeRequest
    if type(request) not in (AttackActionExecutionRequest,PcDemigryphStrikeRequest,PcImmediateStrikeRequest):
        raise TypeError('Give Ground decisions require an exact actual Attack or Demigryph strike source')
    replace(request)
    _known_pair(state,request.target_id,request.actor_id)
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    return _AttackDecisions(state,request,LadyWoundDecisions(pc_martyr_decisions(state,base)))


def _source_attack(state,resolution_id):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof,pc_kernel_resolution
    for index in range(len(state.history)-1,-1,-1):
        proof=state.history[index]
        if type(proof) in pc_kernel_attack_types() and proof.request.kernel_request.id==resolution_id:
            return index,proof,pc_kernel_resolution(proof)
    raise ValueError('Give Ground continuation lacks its actual journaled K1 Attack')


def _check_attack(attack,source):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof,pc_kernel_resolution
    if type(attack) not in pc_kernel_attack_types():
        raise TypeError('Give Ground retains its exact actual K1 strike family')
    replace(attack.request)
    if (attack.request.kernel_request.id!=source.resolution_id
            or source not in pc_kernel_resolution(attack).follow_ups):
        raise ValueError('Give Ground lost the actual K1 strike that requested it')


@dataclass(frozen=True,slots=True)
class PcGiveGroundProof:
    attack_index: int
    attack: PcAttackProof | PcDemigryphStrikeProof
    request: GiveGroundResolutionRequest
    result: GiveGroundResolutionResult
    previous: PcBattlefieldState
    state: PcBattlefieldState

    @property
    def actor_id(self):return self.request.mover_id

    def __post_init__(self):
        if type(self.attack_index) is not int or self.attack_index<0:
            raise TypeError('Give Ground needs its exact Attack journal index')
        if type(self.request) is not GiveGroundResolutionRequest or type(self.result) is not GiveGroundResolutionResult:
            raise TypeError('Give Ground requires its exact K1 source and movement result')
        if type(self.previous) is not PcBattlefieldState or type(self.state) is not PcBattlefieldState:
            raise TypeError('Give Ground requires the full exact before/after battlefield')
        for record in (self.request,self.result,self.previous,self.state):replace(record)
        _check_attack(self.attack,self.request.source)
        if (self.request.mover_id!=self.attack.request.target_id
                or self.request.away_from_entity_id!=self.attack.request.actor_id):
            raise ValueError('Give Ground changed its actual source attacker or moving target')
        if self.request.state!=self.previous.spatial or self.result!=resolve_give_ground(self.request):
            raise ValueError('Give Ground changed its actual K1 spatial source or result')
        after=with_actor_placement(self.previous,self.request.mover_id,self.request.destination_zone_id)
        after=replace(after,spatial=self.result.state)
        if self.state!=after:
            raise ValueError('Give Ground changed another actor, Close relation or movement resource')


@dataclass(frozen=True,slots=True)
class PcAfterGiveGroundProof:
    attack_index: int
    attack: PcAttackProof | PcDemigryphStrikeProof
    request: ConditionAfterGiveGroundRequest
    previous: CharacterInjuryState | ProfileInjuryState
    result: ConditionAfterGiveGroundResult

    @property
    def actor_id(self):return self.attack.request.target_id

    def __post_init__(self):
        if type(self.attack_index) is not int or self.attack_index<0:
            raise TypeError('post-Give-Ground Condition needs its exact Attack journal index')
        if type(self.request) is not ConditionAfterGiveGroundRequest or type(self.result) is not ConditionAfterGiveGroundResult:
            raise TypeError('post-Give-Ground Condition requires its exact K1 source/result')
        if type(self.previous) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('post-Give-Ground Condition needs the actual typed injury state')
        replace(self.request);replace(self.previous)
        _check_attack(self.attack,self.request)
        if self.result!=resolve_condition_after_give_ground(self.request,self.previous):
            raise ValueError('post-Give-Ground Condition changed its source or real effect')


def expected_pc_give_ground(state):
    if not state.pending or state.pending_wound is not None:
        return None
    source=state.pending[0]
    if type(source) not in (GiveGroundRequest,ConditionAfterGiveGroundRequest):
        return None
    replace(source)
    index,attack,result=_source_attack(state,source.resolution_id)
    if source not in result.follow_ups:
        raise ValueError('Give Ground pending source is absent from its actual K1 Attack result')
    actor,attacker=attack.request.target_id,attack.request.actor_id
    if type(source) is ConditionAfterGiveGroundRequest:
        if not any(type(proof) is PcGiveGroundProof and proof.attack_index==index for proof in state.history[index+1:]):
            raise ValueError('post-Give-Ground Condition must follow its actual completed movement')
        injury=_injury(state,actor)
        return PcAfterGiveGroundProof(index,attack,source,injury,resolve_condition_after_give_ground(source,injury))
    context=pc_give_ground_context(state,actor,attacker)
    if not context.can_leave:
        raise ValueError('the chosen Give Ground has no actual legal route')
    request=give_ground_request(state,source,actor,attacker,context.destination_zone_id)
    actual=resolve_give_ground(request)
    following=with_actor_placement(state.battlefield,actor,request.destination_zone_id)
    following=replace(following,spatial=actual.state)
    return PcGiveGroundProof(index,attack,request,actual,state.battlefield,following)


def pc_give_ground_pending_actor(state):
    """Only an actual K1 continuation may extend the pending queue to an NPC."""
    if not state.pending or state.pending_wound is not None:
        return None
    source=state.pending[0]
    if type(source) not in (GiveGroundRequest,ConditionAfterGiveGroundRequest):
        return None
    replace(source)
    if type(source) is GiveGroundRequest and state.magic_pending is not None:
        from towr.domain.pc_portal_give_ground_models import pending_pc_portal_give_ground
        actual=pending_pc_portal_give_ground(state)
        if actual is not None:
            return actual.actor_id
    index,attack,result=_source_attack(state,source.resolution_id)
    if source not in result.follow_ups:
        raise ValueError('Give Ground pending actor lost its actual K1 follow-up source')
    if type(source) is ConditionAfterGiveGroundRequest and not any(
            type(proof) is PcGiveGroundProof and proof.attack_index==index for proof in state.history[index+1:]):
        raise ValueError('post-Give-Ground pending actor lacks its actual movement')
    return attack.request.target_id


def project_pc_give_ground(state,proof):
    expected=expected_pc_give_ground(state)
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types,_party_update,_enemy_update
    if expected is None or proof!=expected:
        raise ValueError('Give Ground proof is replayed, detached or changed its actual mandatory source')
    validate_pc_melee_source_types(proof,expected)
    injury=(replace(_injury(state,proof.actor_id),conditions=proof.result.conditions)
        if type(proof) is PcGiveGroundProof else proof.result.state)
    updates=dict(pending=state.pending[1:],pending_actor_id=proof.actor_id if state.pending[1:] else None)
    from towr.domain.resolution_models import NearbyTargetsStaggerRequest
    if (updates['pending'] and type(updates['pending'][0]) is NearbyTargetsStaggerRequest
            and proof.actor_id not in state.source.pc_activation_order
            and proof.attack.request.actor_id in state.source.pc_activation_order):
        # The target's actual retreat has settled. The remaining nearby wave
        # belongs to the original PC attack, not the NPC movement recipient.
        updates['pending_actor_id'] = proof.attack.request.actor_id
    if type(proof) is PcGiveGroundProof:updates['battlefield']=proof.state
    if proof.actor_id in state.source.pc_activation_order:
        updates['party']=_party_update(state,proof.actor_id,injury=injury)
    else:
        from towr.domain.pc_actor_models import pc_actor_npc_update
        updates.update(pc_actor_npc_update(state,proof.actor_id,injury=injury))
    if type(proof) is PcGiveGroundProof:
        from towr.domain.pc_movement_body_models import apply_pc_movement_body_price
        apply_pc_movement_body_price(state,updates,proof.actor_id,proof.request.source.resolution_id+':give-ground-body-use')
    return updates


GIVE_GROUND_PROOFS=(PcGiveGroundProof,PcAfterGiveGroundProof)

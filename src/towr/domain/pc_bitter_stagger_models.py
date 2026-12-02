"""One real C45 Staggered application from a simultaneous symptom transfer.

This is the unfinished physical consequence of its paid Prayer, not another
action or Attack. Its actual Wound continues through the ordinary Fate and
daily registration owners; a self-caused NPC defeat has its explicit GM fact.
"""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
from towr.domain.injury_models import ProfileStateChangeRequest
from towr.domain.resolution_models import StaggerImpactRequest,StaggerImpactResult,GiveGroundRequest,GiveGroundResolutionRequest,GiveGroundResolutionResult
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def bitter_transfers_stagger(result):
    return result.complication.occurs and any(Condition.STAGGERED in row.ailment.conditions
        for row in result.after_priest.transferred[len(result.priest.transferred):])


def pc_pending_bitter_stagger(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_ailment_prayer_models import PcBitterPrayerEffect
    if not getattr(state,'faith_actors',()):return None
    used={row.effect_id for row in state.history if type(row) is PcBitterStaggerProof}
    return next((row for row in state.history if type(row) is PcPrayerEffectProof
        and type(row.effect) is PcBitterPrayerEffect and bitter_transfers_stagger(row.effect.result)
        and row.id not in used),None)


def pc_bitter_stagger_request(state)->StaggerImpactRequest|None:
    paid=pc_pending_bitter_stagger(state)
    if paid is None:return None
    target=paid.effect.result.priest.actor_id
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.pc_prayer_stagger_models import build_pc_prayer_stagger_request
    context=pc_give_ground_context(state,target,target,allow_friendly_source=True)
    return build_pc_prayer_stagger_request(state,target,paid.effect.source.activation.instance_id+':bitter',
        can_leave_zone=context.can_leave)


@dataclass(frozen=True,slots=True)
class PcBitterStaggerProof:
    source:PcMeleeState
    effect_id:str
    request:StaggerImpactRequest
    result:StaggerImpactResult

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Bitter physical price retains its complete actual preceding frame')
        paid=pc_pending_bitter_stagger(self.source)
        if (paid is None or self.effect_id!=paid.id or paid.effect.source.activation.battle_id!=self.source.source.id
                or not _same(self.request,pc_bitter_stagger_request(self.source))):
            raise ValueError('Bitter physical price replaced its actual pending paid transfer or priest body')
        canonical_faith_stagger_impact(self.request,self.result)
        from towr.domain.pc_martyr_models import validate_pc_martyr_interception
        validate_pc_martyr_interception(self.source,self.result)
        if self.result.minion_stagger_defeat is not None:
            raise ValueError('Bitter non-Wound authored Minion defeat needs its actual source-specific equipment owner')
        if self.result.profile_wound is not None:
            from towr.domain.pc_actor_models import pc_actor_npc_snapshot
            from towr.domain.pc_faith_casting_models import validate_faith_magic_profile_aftermath
            validate_faith_magic_profile_aftermath(pc_actor_npc_snapshot(self.source,self.request.target_id).definition,
                self.result.profile_wound)

    @property
    def id(self):return self.request.id+':actual-application'


def resolve_pc_bitter_stagger(state,rng,decisions):
    if state.pending or state.pending_wound is not None:return None
    request=pc_bitter_stagger_request(state)
    if request is None:return None
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.domain.pc_warped_form_models import WarpedFormDecisions
    from towr.rules.stagger_impact_resolution import resolve_stagger_impact
    result=resolve_stagger_impact(request,rng,decisions=pc_martyr_decisions(state,
        LadyWoundDecisions(decisions if decisions is not None else WarpedFormDecisions())))
    return PcBitterStaggerProof(state,pc_pending_bitter_stagger(state).id,request,result)


def _paid_for_impact(state,impact):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    return next((row for row in state.history if type(row) is PcPrayerEffectProof and row.id==impact.effect_id),None)


def pc_bitter_stagger_wound_source(state,roll):
    return next((row for row in reversed(state.history) if type(row) is PcBitterStaggerProof
        and row.result.pending_character_wound is not None and _same(row.result.pending_character_wound,roll)),None)


def pc_bitter_pending_actor(state):
    if state.pending_actor_id is None:return None
    for row in reversed(state.history):
        if type(row) is not PcBitterStaggerProof or row.request.target_id!=state.pending_actor_id:continue
        if state.pending_wound is not None:
            if _same(state.pending_wound,row.result.pending_character_wound):return state.pending_actor_id
        elif state.pending and any(_same(state.pending,row.result.follow_ups[index:])
                for index in range(len(row.result.follow_ups))):return state.pending_actor_id
    return None


def apply_pc_bitter_stagger(before,proof,updates):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.faith_morr_bitter_models import MorrBitterStaggerConditions,MorrBitterProfileWound
    from towr.domain.faith_morr_death_models import append_morr_mortality
    if type(proof) is not PcBitterStaggerProof or not _same(proof.source,before) or not _same(proof,replace(proof)):
        raise ValueError('Bitter Staggered application changed its actual preceding physical source')
    target=proof.request.target_id
    bank=list(updates.get('morr_protections',before.morr_protections))
    for index,ledger in enumerate(bank):
        if ledger.target_id!=target:continue
        receipt=MorrBitterStaggerConditions(proof,ledger.state)
        # A zero-delta pre-Wound marker would otherwise rebase the already
        # prepared living-profile permission. There is no new body delta.
        if not _same(receipt.state,ledger.state):ledger=append_morr_mortality(ledger,receipt)
        if proof.result.profile_wound is not None:
            ledger=append_morr_mortality(ledger,MorrBitterProfileWound(proof))
        bank[index]=ledger
    updates['morr_protections']=tuple(bank)
    _put_injury(before,updates,target,proof.result.state)
    updates.update(pending=proof.result.follow_ups,pending_wound=proof.result.pending_character_wound,
        pending_actor_id=target if proof.result.follow_ups or proof.result.pending_character_wound is not None else None)


def _pending_impact(state,identifier):
    impact=next((row for row in reversed(state.history) if type(row) is PcBitterStaggerProof and row.id==identifier),None)
    if (impact is None or state.pending_actor_id!=impact.request.target_id or state.pending_wound is not None
            or not state.pending):raise ValueError('Bitter continuation lost its actual paid physical price')
    position=next(index for index,row in enumerate(state.history) if row is impact)
    if (state.source.id!=impact.source.source.id or not _same(state.history[:position],impact.source.history)):
        raise ValueError('Bitter continuation replaced the actual battle or application history prefix')
    return impact


@dataclass(frozen=True,slots=True)
class PcBitterProfileAck:
    source:PcMeleeState
    stagger_id:str
    change:ProfileStateChangeRequest

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Bitter health ACK retains its actual complete preceding frame')
        impact=_pending_impact(self.source,self.stagger_id)
        if impact.result.profile_wound is None or not _same(self.change,impact.result.profile_wound.state_change) or not _same(self.source.pending[0],self.change):
            raise ValueError('Bitter health ACK replaced its actual profile change')

    @property
    def id(self):return self.stagger_id+':profile-ack'
    @property
    def target_id(self):return _pending_impact(self.source,self.stagger_id).request.target_id


def expected_pc_bitter_profile_ack(state):
    if state.pending_wound is not None or not state.pending:return None
    for row in reversed(state.history):
        if (type(row) is PcBitterStaggerProof and row.result.profile_wound is not None
                and row.request.target_id==state.pending_actor_id
                and _same(state.pending[0],row.result.profile_wound.state_change)):
            return PcBitterProfileAck(state,row.id,row.result.profile_wound.state_change)
    return None


def apply_pc_bitter_profile_ack(before,proof,updates):
    if type(proof) is not PcBitterProfileAck or not _same(proof.source,before) or not _same(proof,expected_pc_bitter_profile_ack(before)):
        raise ValueError('Bitter health ACK replaced its actual complete pending source')
    # Every supported generated profile aftermath is already its literal K1
    # health result. Authored aftermath is refused by the application owner.
    updates['pending']=before.pending[1:]
    if not updates['pending']:updates['pending_actor_id']=None
    target=before.pending_actor_id;clock=updates.get('round_state',before.round_state)
    if (proof.change.defeated and (clock.active_turn is None or clock.active_turn.actor_id!=target)
            and target not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)):
        updates['round_state']=replace(clock,excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,target))


def _bitter_give_ground_values(state,stagger_id):
    from towr.domain.pc_give_ground_models import pc_give_ground_context,_enemies
    from towr.domain.pc_acrobatic_models import actor_acrobatic_source
    from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.rules.spatial_resolution import resolve_give_ground
    impact=_pending_impact(state,stagger_id);actor=impact.request.target_id
    pending=state.pending[0]
    if type(pending) is not GiveGroundRequest or pending not in impact.result.follow_ups:
        raise ValueError('Bitter Give Ground lacks its actual selected K1 price')
    context=pc_give_ground_context(state,actor,actor,allow_friendly_source=True)
    if not context.can_leave:raise ValueError('Bitter Give Ground needs an actual legal route')
    request=GiveGroundResolutionRequest(pending,state.battlefield.spatial,actor,context.destination_zone_id,
        pc_actor_injury(state,actor).conditions,away_from_entity_id=None,enemy_entity_ids=_enemies(state,actor),
        acrobatic=actor_acrobatic_source(state,actor),path_entity_ids=pc_enemy_path_blockers(state,actor,(context.destination_zone_id,)))
    result=resolve_give_ground(request)
    after=replace(with_actor_placement(state.battlefield,actor,request.destination_zone_id),spatial=result.state)
    return request,result,after


@dataclass(frozen=True,slots=True)
class PcBitterGiveGroundProof:
    source:PcMeleeState
    stagger_id:str
    request:GiveGroundResolutionRequest
    result:GiveGroundResolutionResult
    battlefield:PcBattlefieldState

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Bitter Give Ground retains its complete actual preceding frame')
        if not _same((self.request,self.result,self.battlefield),_bitter_give_ground_values(self.source,self.stagger_id)):
            raise ValueError('Bitter Give Ground changed its actual route, movement price or independent positions')

    @property
    def id(self):return self.stagger_id+':give-ground'


def expected_pc_bitter_give_ground(state):
    if state.pending_wound is not None or not state.pending or type(state.pending[0]) is not GiveGroundRequest:return None
    impact=next((row for row in reversed(state.history) if type(row) is PcBitterStaggerProof
        and state.pending[0] in row.result.follow_ups and row.request.target_id==state.pending_actor_id),None)
    if impact is None:return None
    return PcBitterGiveGroundProof(state,impact.id,*_bitter_give_ground_values(state,impact.id))


def apply_pc_bitter_give_ground(before,proof,updates):
    if type(proof) is not PcBitterGiveGroundProof or not _same(proof.source,before) or not _same(proof,replace(proof)):
        raise ValueError('Bitter Give Ground replaced its actual source')
    updates['battlefield']=proof.battlefield;updates['pending']=before.pending[1:]
    if not updates['pending']:updates['pending_actor_id']=None
    from towr.domain.faith_morr_give_ground_models import MorrBitterGiveGroundConditions
    from towr.domain.faith_morr_death_models import append_morr_mortality
    receipt=MorrBitterGiveGroundConditions(before,proof)
    if not _same(receipt.previous_state,receipt.state):
        bank=list(updates.get('morr_protections',before.morr_protections))
        for index,ledger in enumerate(bank):
            if ledger.target_id==receipt.target_id:
                bank[index]=append_morr_mortality(ledger,receipt)
        updates['morr_protections']=tuple(bank)
        from towr.domain.pc_drowned_prayer_models import _put_injury
        _put_injury(before,updates,receipt.target_id,receipt.state)
    from towr.domain.pc_movement_body_models import apply_pc_movement_body_price
    apply_pc_movement_body_price(before,updates,proof.request.mover_id,proof.id+':movement-body-use')

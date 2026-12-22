"""One actual unrolled obligation, its paid route and own-body recipient.

The original producer retains its Tests, on-hit effects and continuation.
Only the Wound is transferred; ordinary recipient completion owns Fate,
daily tracking, anatomy and mandatory follow-ups.
"""
from __future__ import annotations

from towr.domain.talisman_protection_models import TalismanProtectionRoll, roll_talisman_protection, validate_talisman_protection

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_martyr_models import (
    MartyrProfileRecipient,MartyrTransferRequest,MartyrTransferResult,route_martyr_wound,
)
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,CharacterWoundType,
    ProfileInjuryState,ProfileNpcType,ProfileWoundRequest,ProfileWoundResult,
)
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_martyr_prayer_models import pc_active_martyr_sources
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleRollResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.resolution_models import HazardResolutionResult


class PcMartyrDecisions:
    def __init__(self,state,base):self.state,self.base=state,base
    def __getattr__(self,name):return getattr(self.base,name)
    def defer_character_wound(self,*,request):
        return any(row.activation.target_ids==(request.target_id,)
            for row in pc_active_martyr_sources(self.state))


def pc_martyr_decisions(state,base):
    from towr.domain.pc_familiar_wound_models import pc_familiar_wound_decisions
    from towr.domain.pc_talisman_protection import pc_talisman_protection_decisions
    base=pc_talisman_protection_decisions(state,pc_familiar_wound_decisions(state,base))
    if not getattr(state,'faith_actors',()):return base
    if type(base) is PcMartyrDecisions and base.state is state:return base
    return PcMartyrDecisions(state,base)


def validate_pc_martyr_interception(state,result,target=None):
    """Admit only an actually paid interception at a native producer boundary."""
    from towr.domain.pc_familiar_wound_models import familiar_wound_receipts
    from towr.domain.talisman_protection_models import protection_receipt
    from towr.domain.pc_talisman_protection import validate_native_protection
    receipt=protection_receipt(result)
    source=result.pending_character_wound or result.deferred_character_wound
    if target is None and (receipt is not None or source is not None):
        target=receipt.target_id if receipt is not None else source.source_request.target_id
    if target is not None:validate_native_protection(state,result,target)
    if familiar_wound_receipts(result):return
    marker=result.deferred_character_wound
    pending=result.pending_character_wound
    preparation=(marker.source_request if marker is not None else
        pending.source_request if pending is not None else None)
    if preparation is None or preparation.wound.fixed_entry is not None:return
    expected=PcMartyrDecisions(state,None).defer_character_wound(request=preparation)
    if expected!=(marker is not None):
        raise ValueError('native Wound interception must match its actual active paid Martyr')


def _own_preparation(state,actor,original):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_injury_models import HARDY_RULE_ID
    from towr.domain.pc_nehekharan_models import NEHEKHARAN_IMMORTAL_RULE_ID,actor_wound_dice_modifiers
    body=pc_actor_injury(state,actor)
    identifier=original.id+':martyr:'+actor
    options=pc_oath_wound_options(state,actor)
    if type(body) is CharacterInjuryState:
        # Source effects (e.g. a weapon's Wounds Table bonus) remain the
        # original cause. Hardy and negations belong to this recipient.
        modifiers=tuple(row for row in original.wound.dice_modifiers if row.rule_id not in (
            HARDY_RULE_ID,NEHEKHARAN_IMMORTAL_RULE_ID))
        modifiers=(*modifiers,*actor_wound_dice_modifiers(state,actor,actor_acquired_talents(state,actor)))
        return CharacterWoundLifecycleRollRequest(identifier,actor,CharacterWoundRequest(
            identifier+':wound',body,CharacterWoundType.PLAYER if actor in state.source.pc_activation_order
                else CharacterWoundType.CHAMPION,modifiers,options,base_dice=original.wound.base_dice))
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    snapshot=pc_actor_npc_snapshot(state,actor)
    return MartyrProfileRecipient(actor,ProfileWoundRequest(identifier+':wound',
        ProfileNpcType(snapshot.definition.injury_policy.value),body,negation_options=options,target_id=actor))


def prepare_pc_martyr_route(state,obligation):
    if type(obligation) is not DeferredCharacterWound or not _same(obligation,replace(obligation)):
        raise TypeError('Martyr requires its actual immutable unrolled obligation')
    if state.pending_wound is not None or not state.pending or not _same(state.pending[0],obligation):
        raise ValueError('Martyr must consume the exact next unrolled Wound once')
    original=obligation.source_request
    paid=pc_active_martyr_sources(state)
    if not any(row.activation.target_ids==(original.target_id,) for row in paid):
        raise ValueError('deferred Wound has no effective paid Martyr protecting its actual target')
    actors=tuple(dict.fromkeys(row.activation.actor_id for row in paid))
    bank=(original,*(_own_preparation(state,actor,original) for actor in actors if actor!=original.target_id))
    request=MartyrTransferRequest(obligation.id,state.source.id,original,
        tuple(row.activation for row in paid),bank)
    route=route_martyr_wound(request)
    if type(route.preparation) is MartyrProfileRecipient:
        body=route.preparation.wound.state
        if body.wound_limit-body.wounds<=1 and _profile_outcome(state) is None:
            raise ValueError('possibly defeating Martyr Wound needs its actual scene GM outcome before RNG')
    return route


def _profile_outcome(state):
    return state.source.battlefield.faith_context.martyr_defeat_disposition


@dataclass(frozen=True,slots=True)
class PcMartyrReturnRequest:
    transfer_id:str
    def __post_init__(self):
        if type(self.transfer_id) is not str or not self.transfer_id.strip():
            raise TypeError('Martyr continuation requires its exact actual transfer identity')


@dataclass(frozen=True,slots=True)
class PcMartyrWoundProof:
    source:PcMeleeState
    obligation:DeferredCharacterWound
    route:MartyrTransferResult
    result:CharacterWoundLifecycleRollResult|ProfileWoundResult|FamiliarDestructionResult|None
    talisman_protection:TalismanProtectionRoll|None=field(default=None,kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Martyr receipt retains its complete actual native preceding frame')
        expected=prepare_pc_martyr_route(self.source,self.obligation)
        if not _same(self.route,expected):raise ValueError('Martyr replaced its actual paid source order or recipient')
        from towr.domain.pc_talisman_models import actor_has_talisman
        from towr.domain.talisman_models import TalismanKind
        active=expected.target_id!=self.obligation.target_id and actor_has_talisman(self.source,expected.target_id,TalismanKind.PROTECTION)
        if active!=(self.talisman_protection is not None or getattr(self.result,'talisman_protection',None) is not None):
            raise ValueError('Martyr must retain the actual final recipient protection')
        if self.talisman_protection is not None:
            validate_talisman_protection(self.talisman_protection,expected.preparation.wound.id,expected.target_id,1)
            if self.talisman_protection.prevented:
                if self.result is not None:raise ValueError('prevented Martyr Wound cannot have effects')
                return
        if type(expected.preparation) is MartyrProfileRecipient:
            from towr.domain.injury_models import validate_profile_wound_result_provenance
            if type(self.result) is not ProfileWoundResult:raise TypeError('profile Martyr requires its own profile Wound')
            validate_profile_wound_result_provenance(expected.preparation.wound,self.result)
        else:
            if type(self.result) is FamiliarDestructionResult:
                if not _same(self.result.source.wound,expected.preparation):
                    raise ValueError('Combatant changed the actual Martyr recipient preparation')
                return
            if type(self.result) is not CharacterWoundLifecycleRollResult:
                raise TypeError('Character Martyr requires its own actual table roll')
            if not _same(self.result.source_request,expected.preparation) or not _same(self.result,replace(self.result)):
                raise ValueError('Martyr replaced its real recipient roll, modifiers or Wound result')

    @property
    def id(self):return self.obligation.id+':resolve'
    @property
    def target_id(self):return self.route.target_id
    @property
    def profile_disposition(self):
        if (type(self.result) is ProfileWoundResult and self.result.wounds_inflicted
                and self.result.state.defeated):return _profile_outcome(self.source)
        return None


def execute_pc_martyr_wound(state,rng,decisions):
    obligation=state.pending[0]
    route=prepare_pc_martyr_route(state,obligation)
    # Routing already used each paid instance once. Do not start a second
    # interception when rolling the final recipient's own preparation.
    from towr.domain.pc_oath_models import LadyWoundDecisions
    base=decisions.base if type(decisions) is PcMartyrDecisions else decisions
    base=LadyWoundDecisions(base)
    from towr.domain.pc_familiar_wound_models import pc_familiar_wound_decisions
    from towr.domain.pc_talisman_protection import pc_talisman_protection_decisions
    base=pc_talisman_protection_decisions(state,pc_familiar_wound_decisions(state,base))
    protection=None
    if type(route.preparation) is MartyrProfileRecipient:
        from towr.rules.injury_resolution import resolve_profile_wound
        result=resolve_profile_wound(route.preparation.wound,rng,decisions=base)
    else:
        from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle
        if route.target_id!=obligation.target_id:
            protection=roll_talisman_protection(route.preparation.wound.id,route.target_id,1,rng,base)
        result=None if protection is not None and protection.prevented else roll_character_wound_lifecycle(route.preparation,rng,decisions=_FinalRecipientDecisions(base))
    return PcMartyrWoundProof(state,obligation,route,result,talisman_protection=protection)


class _FinalRecipientDecisions:
    def __init__(self,base):self.base=base
    def __getattr__(self,name):return getattr(self.base,name)
    def defer_character_wound(self,*,request):return False


def _transfer(state,identifier):
    row=next((proof for proof in reversed(state.history)
        if type(proof) is PcMartyrWoundProof and proof.id==identifier),None)
    if row is None:raise ValueError('Martyr continuation lost its actual paid routing receipt')
    return row


@dataclass(frozen=True,slots=True)
class PcMartyrProfileAck:
    source:PcMeleeState
    transfer_id:str
    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Martyr ACK retains its actual native frame')
        transfer=_transfer(self.source,self.transfer_id)
        if (type(transfer.result) is not ProfileWoundResult or not transfer.result.wounds_inflicted
                or self.source.pending_wound is not None or not self.source.pending
                or not _same(self.source.pending[0],transfer.result.state_change)
                or self.source.pending_actor_id!=transfer.target_id):
            raise ValueError('Martyr profile ACK changed its exact own Wound or pending recipient')
    @property
    def id(self):return self.transfer_id+':profile-ack'


@dataclass(frozen=True,slots=True)
class PcMartyrNegationAck:
    source:PcMeleeState
    transfer_id:str
    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_oath_models import expected_oath_negation_ack
        if type(self.source) is not PcMeleeState:raise TypeError('Martyr negation ACK keeps its native frame')
        transfer=_transfer(self.source,self.transfer_id)
        result=transfer.result.wound_result if type(transfer.result) is CharacterWoundLifecycleRollResult else transfer.result
        actual=expected_oath_negation_ack(self.source)
        if (actual is None or actual.source.rule_id!=result.negated_by_rule_id
                or actual.source.resolution_id!=transfer.route.preparation.wound.id
                or self.source.pending_actor_id!=transfer.target_id):
            raise ValueError('Martyr negation ACK changed its actual recipient resource or pending source')
    @property
    def id(self):return self.transfer_id+':negation-ack'


@dataclass(frozen=True,slots=True)
class PcMartyrReturnProof:
    source:PcMeleeState
    transfer_id:str
    hazard_completion:HazardResolutionResult|None=field(init=False,repr=False)
    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Martyr return retains its actual native frame')
        transfer=_transfer(self.source,self.transfer_id)
        if (self.source.pending_wound is not None or not self.source.pending
                or self.source.pending[0]!=PcMartyrReturnRequest(self.transfer_id)
                or self.source.pending_actor_id!=transfer.target_id):
            raise ValueError('Martyr continuation must wait for actual recipient completion and aftermath')
        from towr.domain.pc_martyr_hazard_models import prepare_pc_martyr_hazard_tail
        object.__setattr__(self,'hazard_completion',prepare_pc_martyr_hazard_tail(self.source,transfer))
    @property
    def id(self):return self.transfer_id+':return'


def expected_pc_martyr_step(state,rng,decisions):
    if not state.pending:return None
    from towr.domain.resolution_models import ConsumeWoundNegationRequest
    pending=state.pending[0]
    if type(pending) is ConsumeWoundNegationRequest and type(state.pending[-1]) is PcMartyrReturnRequest:
        return PcMartyrNegationAck(state,state.pending[-1].transfer_id)
    if state.pending_wound is not None:return None
    if type(pending) is DeferredCharacterWound:return execute_pc_martyr_wound(state,rng,decisions)
    if type(pending) is PcMartyrReturnRequest:return PcMartyrReturnProof(state,pending.transfer_id)
    for row in reversed(state.history):
        if (type(row) is PcMartyrWoundProof and type(row.result) is ProfileWoundResult
                and _same(pending,row.result.state_change)
                and state.pending_actor_id==row.target_id):return PcMartyrProfileAck(state,row.id)
    return None


def apply_pc_martyr_wound(before,proof,updates):
    from towr.domain.resolution_models import ConsumeWoundNegationRequest
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_actor_models import pc_actor_injury
    if proof.source is not before or not _same(proof,replace(proof)):
        raise ValueError('Martyr receipt changed its actual complete preceding source')
    if type(proof) is PcMartyrWoundProof:
        result=proof.result
        if result is None or type(result) is FamiliarDestructionResult:
            negated=None
        elif type(result) is CharacterWoundLifecycleRollResult:
            old=pc_actor_injury(before,proof.target_id)
            source=proof.route.preparation.wound.state
            extra=old.conditions.conditions-source.conditions.conditions
            injury=replace(result.wound_result.state,conditions=replace(result.wound_result.state.conditions,
                conditions=result.wound_result.state.conditions.conditions|extra))
            _put_injury(before,updates,proof.target_id,injury)
            updates['pending_wound']=result
            negated=result.wound_result.negated_by_rule_id
        else:
            _put_injury(before,updates,proof.target_id,result.state)
            negated=result.negated_by_rule_id
        updates['pending_actor_id']=proof.target_id
        updates['pending']=(*((ConsumeWoundNegationRequest(proof.route.preparation.wound.id,negated),)
            if negated is not None else ()),
            *((result.state_change,) if type(result) is ProfileWoundResult and result.wounds_inflicted else ()),
            PcMartyrReturnRequest(proof.id))
        if before.oaths:
            from towr.domain.pc_oath_history_models import fold_native_oaths
            updates['oaths']=fold_native_oaths(before.source,(*before.history,proof))
    elif type(proof) is PcMartyrNegationAck:
        updates['pending']=before.pending[1:]
    elif type(proof) is PcMartyrProfileAck:
        transfer=_transfer(before,proof.transfer_id)
        from towr.domain.pc_npc_wound_models import (
            official_profile_wound_state,elf_merchant_profile_wound_state,
            pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state,
        )
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        definition=pc_actor_npc_snapshot(before,transfer.target_id).definition
        injury=pc_actor_injury(before,transfer.target_id)
        for owner in (official_profile_wound_state,elf_merchant_profile_wound_state,
                pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state):
            injury=owner(definition,injury,transfer.result.state_change)
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        from towr.domain.pc_summon_registry_models import pc_summon
        creature=pc_reinforcement(before,transfer.target_id) or pc_summon(before,transfer.target_id)
        if creature is not None:
            from towr.domain.pc_npc_wound_models import pc_creature_profile_wound_state
            injury=pc_creature_profile_wound_state(creature.source,injury,
                transfer.route.preparation.wound,transfer.result)
        _put_injury(before,updates,transfer.target_id,injury)
        updates['pending']=before.pending[1:]
        clock=before.round_state;actor=transfer.target_id
        if (injury.defeated and actor in tuple(row.entity_id for row in clock.participants)
                and (clock.active_turn is None or clock.active_turn.actor_id!=actor)
                and actor not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)):
            updates['round_state']=replace(clock,excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,actor))
    elif type(proof) is PcMartyrReturnProof:
        transfer=_transfer(before,proof.transfer_id)
        updates['pending']=transfer.source.pending[1:]
        updates['pending_actor_id']=transfer.obligation.target_id if updates['pending'] else None
        if proof.hazard_completion is not None:
            from towr.domain.hazard_condition_phase_models import HazardConditionPhase
            _put_injury(before,updates,transfer.obligation.target_id,HazardConditionPhase(proof.hazard_completion).state)
    else:raise TypeError('unknown concrete Martyr transition')


MARTYR_NATIVE_PROOFS=(PcMartyrWoundProof,PcMartyrProfileAck,PcMartyrReturnProof,PcMartyrNegationAck)


def pc_martyr_pending_actor(state):
    if not getattr(state,'faith_actors',()):return None
    if state.pending_wound is not None:
        for proof in reversed(state.history):
            if (type(proof) is PcMartyrWoundProof and type(proof.result) is CharacterWoundLifecycleRollResult
                    and _same(proof.result,state.pending_wound)):return proof.target_id
    if state.pending and type(state.pending[-1]) is PcMartyrReturnRequest:
        proof=_transfer(state,state.pending[-1].transfer_id)
        return proof.target_id
    return None


def pc_martyr_wound_evidence(state,obligation):
    """The actual accepted/negated own recipient result for this one cause."""
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    transfer=next((row for row in state.history if type(row) is PcMartyrWoundProof
        and _same(row.obligation,obligation)),None)
    if transfer is None:return None
    if transfer.result is None:return transfer.talisman_protection,None
    if type(transfer.result) is FamiliarDestructionResult:return transfer.result,None
    if type(transfer.result) is ProfileWoundResult:
        if transfer.result.wounds_inflicted and not any(type(row) is PcMartyrProfileAck
                and row.transfer_id==transfer.id for row in state.history):return None
        return transfer.result,transfer.route.preparation.wound
    completed=next((row.completion for row in state.history if type(row) is PcWoundCompletionProof
        and _same(row.completion.source_request.roll,transfer.result)),None)
    return None if completed is None else (completed,None)


def pc_martyr_profile_outcome_at(history,index,actor):
    proof=history[index]
    if type(proof) is not PcMartyrProfileAck:return None
    transfer=_transfer(proof.source,proof.transfer_id)
    if transfer.target_id!=actor:return None
    if not _same(proof.source.history,history[:index]) or not _same(proof,replace(proof)):
        raise ValueError('Martyr defeat lost its exact actual transfer and ACK history')
    disposition=transfer.profile_disposition
    return None if disposition is None else (disposition,proof.id+':defeat')


class _NoNewDice:
    def randint(self,*args):raise ValueError('deferred Wound replay cannot roll a new die')


def canonical_pc_deferred_kernel(kernel,result,*,state=None,action_request=None):
    """Re-derive the actual impact and its unrolled obligation, never Tests."""
    from towr.rules.kernel import _resolve_kernel_attack_after_test,_RecordedProfileImpactChoices
    marker=result.deferred_character_wound
    if type(marker) is not DeferredCharacterWound:raise TypeError('deferred Attack requires its exact obligation')
    class Recorded(_RecordedProfileImpactChoices):
        def defer_character_wound(self,*,request):
            if not _same(request,marker.source_request):
                raise ValueError('deferred Attack changed its original actual Wound preparation')
            return True
    decisions=Recorded(result)
    if state is not None:
        if not PcMartyrDecisions(state,decisions).defer_character_wound(request=marker.source_request):
            raise ValueError('deferred Attack lacks its actual active paid Martyr')
        if action_request is not None:
            from towr.domain.pc_give_ground_models import pc_attack_decisions
            decisions=pc_attack_decisions(state,action_request,decisions)
    expected=_resolve_kernel_attack_after_test(kernel,result.attack,_NoNewDice(),decisions=decisions)
    if not _same(expected,result):raise ValueError('deferred Attack changed its canonical original impact or tail')
    return expected

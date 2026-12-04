"""Immediate, source-bound Knightly Vow continuations; PG76/79, C64."""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition
from towr.domain.fate_models import (
    FateSpendKind, FateSpendRecord, _fate_spend_funding, _fate_spend_credit_id,
)
from towr.domain.talent_vow_models import GRAIL_NEAR_MISS_RULE_ID, QUESTING_RECOVERY_RULE_ID


def grail_paid_wound_rule(actor):
    return GRAIL_NEAR_MISS_RULE_ID + ':' + str(len(actor)) + ':' + actor


def can_pay_vow_fate(state, actor):
    from towr.domain.pc_melee_models import PcFatePolicy
    return (actor in state.source.pc_activation_order
        and state.source.participant(actor).fate_policy is PcFatePolicy.CONFIGURED
        and state.participant(actor).fate.can_spend)


def _spend(fate, identifier, kind, subject, rule):
    if not fate.can_spend:
        raise ValueError('Vow requires an actual remaining Fate spend')
    spend = FateSpendRecord(identifier, fate.session_id, fate.actor_id, kind, subject, rule,
        _fate_spend_funding(fate), _fate_spend_credit_id(fate))
    return replace(fate, spends=(*fate.spends, spend)), spend


def pending_questing_gain(state):
    from towr.domain.pc_oath_history_models import _broken_gains
    owners = {row.actor_id: row for row in state.oaths if row.questing_source is not None}
    if not owners:return None
    done = {(use.actor_id, use.gain_index) for row in owners.values() for use in row.vow_uses
        if type(use) is PcQuestingRecoveryProof}
    for index, proof in enumerate(state.history):
        for actor, _, _ in _broken_gains(proof):
            if actor in owners and (actor,index) not in done:
                return actor,index
    return None


@dataclass(frozen=True, slots=True)
class PcQuestingRecoveryProof:
    source: object
    actor_id: str
    gain_index: int
    mode: str = field(init=False)
    honour: object = field(init=False)
    fate_state: object = field(init=False)
    spend: object = field(init=False)

    @property
    def id(self):
        return 'questing-recovery:' + str(len(self.actor_id)) + ':' + self.actor_id + ':' + str(self.gain_index)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Questing recovery retains its complete canonical native before frame')
        from towr.domain.pc_oath_models import actor_oath
        from towr.domain.pc_actor_models import pc_actor_injury
        if type(self.actor_id) is not str or type(self.gain_index) is not int:
            raise TypeError('Questing recovery retains its actual actor and gain prefix')
        if pending_questing_gain(self.source) != (self.actor_id,self.gain_index):
            raise ValueError('Questing recovery must settle the first actual unconsumed Broken gain')
        row = actor_oath(self.source,self.actor_id)
        honour, fate, spend, mode = row.honour, None, None, 'none'
        if pc_actor_injury(self.source,self.actor_id).conditions.has(Condition.BROKEN):
            if honour is not None and honour.available:
                mode, honour = 'honour', replace(honour, activation_id=self.id)
            elif can_pay_vow_fate(self.source,self.actor_id):
                mode = 'fate'
                fate, spend = _spend(self.source.participant(self.actor_id).fate,self.id+':spend',
                    FateSpendKind.QUESTING_RECOVERY,self.id,QUESTING_RECOVERY_RULE_ID)
        for name,value in (('mode',mode),('honour',honour),('fate_state',fate),('spend',spend)):
            object.__setattr__(self,name,value)


@dataclass(frozen=True, slots=True)
class PcGrailNearMissProof:
    source: object
    actor_id: str
    fate_state: object = field(init=False)
    spend: object = field(init=False)

    @property
    def id(self):
        return self.source.pending[0].resolution_id + ':grail-fate-spend'

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Grail cancellation retains its complete canonical native before frame')
        from towr.domain.pc_oath_models import actor_oath, oath_step_evidence
        from towr.domain.injury_models import CharacterWoundResult,ProfileWoundResult
        from towr.domain.resolution_models import ConsumeWoundNegationRequest
        if not self.source.pending or type(self.source.pending[0]) is not ConsumeWoundNegationRequest:
            raise ValueError('paid Grail cancellation requires the actual pending Wound consumption')
        pending = self.source.pending[0]
        row = actor_oath(self.source,self.actor_id)
        if (row is None or row.lady is None or not row.lady.permanent_available
                or row.lady.negated_wound_id is None or not can_pay_vow_fate(self.source,self.actor_id)
                or pending.rule_id != grail_paid_wound_rule(self.actor_id)):
            raise ValueError('paid Grail cancellation requires its own permanent blessing, prior free use and PC Fate')
        found = next((result for proof in reversed(self.source.history) for result in oath_step_evidence(proof)
            if type(result) in (CharacterWoundResult,ProfileWoundResult)
            and result.negated_by_rule_id == pending.rule_id and result.request_id.startswith(pending.resolution_id)),None)
        if found is None:
            raise ValueError('paid Grail cancellation lost the actual cancelled Wound receipt')
        fate, spend = _spend(self.source.participant(self.actor_id).fate,self.id+':spend',
            FateSpendKind.GRAIL_NEAR_MISS,found.request_id,GRAIL_NEAR_MISS_RULE_ID)
        object.__setattr__(self,'fate_state',fate)
        object.__setattr__(self,'spend',spend)


VOW_NATIVE_PROOFS = (PcQuestingRecoveryProof,PcGrailNearMissProof)


def expected_questing_recovery(state):
    pending = pending_questing_gain(state)
    if pending is None:return None
    return PcQuestingRecoveryProof(_canonical_vow_frame(state),*pending)


def project_vow_updates(state, proof):
    from towr.domain.pc_oath_models import actor_oath
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    from towr.domain.faith_prayer_test_models import _same
    expected = (expected_questing_recovery(state) if type(proof) is PcQuestingRecoveryProof
        else expected_paid_grail_ack(state,proof.actor_id))
    if not _same(proof,expected):
        raise ValueError('Vow continuation changed its complete current source, gain or payment')
    row=actor_oath(state,proof.actor_id)
    updates={'history':(*state.history,proof)}
    if type(proof) is PcQuestingRecoveryProof:
        lady=row.lady
        if proof.mode=='none' and lady is not None:
            from towr.domain.lady_blessing_models import LadyBlessingLoss
            lady=replace(lady,loss=LadyBlessingLoss.BROKEN) if lady.prayers or lady.grail_source else lady
        changed=replace(row,honour=proof.honour,lady=lady,vow_uses=(*row.vow_uses,proof))
        if proof.mode!='none':
            injury=pc_actor_injury(state,proof.actor_id)
            injury=replace(injury,conditions=injury.conditions.without_condition(Condition.BROKEN))
            if proof.actor_id in state.source.pc_activation_order:
                updates['party']=tuple(replace(member,injury=injury) if member.actor_id==proof.actor_id else member
                    for member in state.party)
            else:updates.update(pc_actor_npc_update(state,proof.actor_id,injury=injury))
    else:
        changed=replace(row,vow_uses=(*row.vow_uses,proof))
        pending=state.pending[1:]
        updates.update(pending=pending,pending_actor_id=state.pending_actor_id if pending or state.pending_wound else None)
    updates['oaths']=tuple(changed if old.actor_id==proof.actor_id else old for old in state.oaths)
    if proof.fate_state is not None:
        updates['party']=tuple(replace(member,fate=proof.fate_state) if member.actor_id==proof.actor_id else member
            for member in updates.get('party',state.party))
    return updates


def vow_fate_after_proof(actor,fate,proof):
    if type(proof) not in VOW_NATIVE_PROOFS or proof.actor_id!=actor or proof.fate_state is None:return fate
    if proof.source.participant(actor).fate!=fate:
        raise ValueError('Vow Fate spend must extend the actual PC session prefix')
    return proof.fate_state


def expected_paid_grail_ack(state, actor):
    return PcGrailNearMissProof(_canonical_vow_frame(state),actor)


def _canonical_vow_frame(state):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    if type(state) is MorrPhysicalView:
        from dataclasses import fields
        from towr.domain.pc_melee_result_models import PcMeleeState
        return PcMeleeState(**{row.name:getattr(state,row.name) for row in fields(PcMeleeState)})
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    return canonical_pc_bound_frame(state)

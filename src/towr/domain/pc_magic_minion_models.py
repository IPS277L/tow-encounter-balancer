"""Equipment ACK for actual non-Wound Minion defeat from a Magic effect."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_weighted_net_models import PcNetDrop


def magic_minion_effects(history):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.resolution_models import StaggerImpactResult
    return tuple(proof for proof in history if type(proof) is PcMagicEffectProof
        and type(proof.result) is StaggerImpactResult and proof.result.minion_stagger_defeat is not None)


def _confirmed(state,effect):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import ProfileInjuryState,MinionStaggerDefeatOutcome
    injury=pc_actor_injury(state,effect.task.target_id)
    if type(injury) is not ProfileInjuryState or not injury.defeated:return False
    if effect.result.minion_stagger_defeat.cause.outcome is MinionStaggerDefeatOutcome.FLED:
        return injury.defeat_cause==effect.result.minion_stagger_defeat.cause
    ward=next((row for row in state.morr_protections if row.target_id==effect.task.target_id),None)
    if ward is not None:
        if not ward.dead:return False
        from towr.domain.faith_morr_magic_models import MorrMagicMinionDefeat
        return any(type(cause) is MorrMagicMinionDefeat and cause.proof.task.id==effect.task.id
            for cause in ward.pending_causes)
    return injury.defeat_cause==effect.result.minion_stagger_defeat.cause


@dataclass(frozen=True,slots=True)
class PcMagicMinionDefeatAck:
    effect:PcMagicEffectProof
    weighted_net_drops:tuple[PcNetDrop,...]=field(default=(),kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_weighted_net_models import PcNetDrop
        if type(self.effect) is not PcMagicEffectProof or not magic_minion_effects((self.effect,)):
            raise TypeError('Magic Minion ACK retains its actual concrete non-Wound effect')
        if not _same(self.effect,replace(self.effect)) or type(self.weighted_net_drops) is not tuple:
            raise ValueError('Magic Minion ACK changed its exact immutable physical source')
        if any(type(row) is not PcNetDrop for row in self.weighted_net_drops):
            raise TypeError('Magic Minion ACK keeps its actual typed item drops')

    @property
    def id(self):return self.effect_id+':minion-defeat-ack'
    @property
    def effect_id(self):return self.effect.task.id
    @property
    def target_id(self):return self.effect.task.target_id
    @property
    def cause(self):return self.effect.result.minion_stagger_defeat.cause


def expected_magic_minion_ack(state):
    if state.pending or state.pending_wound is not None:return None
    used={row.effect_id for row in state.history if type(row) is PcMagicMinionDefeatAck}
    for effect in magic_minion_effects(state.history):
        if effect.task.id not in used and _confirmed(state,effect):
            from towr.domain.pc_weighted_net_models import complete_weighted_net_equipment_proof
            return complete_weighted_net_equipment_proof(state,PcMagicMinionDefeatAck(effect))
    return None


def magic_minion_cleared_actor_ids(state):
    return tuple(row.target_id for row in state.history if type(row) is PcMagicMinionDefeatAck)


def project_magic_minion_ack(state,proof):
    from towr.domain.faith_prayer_test_models import _same
    if type(proof) is not PcMagicMinionDefeatAck:return None
    if not _same(proof,replace(proof)) or not _same(proof,expected_magic_minion_ack(state)):
        raise ValueError('Magic Minion ACK cannot skip its actual chronological equipment source')
    from towr.domain.pc_minion_defeat_models import _stagger_defeat_spec
    from towr.domain.injury_models import MinionStaggerDefeatCause
    spec=_stagger_defeat_spec(state,proof.target_id)
    expected=MinionStaggerDefeatCause(proof.effect_id+':minion-stagger-defeat',proof.target_id,spec.rule_id,outcome=spec.outcome)
    if not _same(proof.cause,expected):raise ValueError('Magic Minion ACK changed its actual intrinsic defeat package')
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update
    from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment
    enemy=pc_actor_npc_snapshot(state,proof.target_id)
    from towr.domain.pc_minion_defeat_models import minion_defeat_equipment_snapshot
    dropped=minion_defeat_equipment_snapshot(enemy)
    return weighted_nets_after_equipment(state,proof,pc_actor_npc_update(state,proof.target_id,snapshot=dropped))

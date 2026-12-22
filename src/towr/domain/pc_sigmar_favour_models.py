"""One actual free Sigmar Staggered recovery in its owner's turn, PG143."""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_favour_models import SigmarStaggerRecovery
from towr.domain.talent_models import DeityId

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _ongoing(state,actor):
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.injury_models import CharacterInjuryState
    injury=pc_actor_injury(state,actor)
    wound=frozenset((Condition.STAGGERED,)) if (type(injury) is CharacterInjuryState
        and has_ongoing_condition(injury,Condition.STAGGERED)) else frozenset()
    return (pc_ailment_conditions(state,actor)|pc_prayer_ongoing_conditions(state,actor)
        |external_magic_conditions(state,actor)|wound)


def _eligible(state,actor):
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids,pc_justice_pending_effect
    from towr.domain.pc_innate_priest_models import PcInnateSigmarProof
    owner=actor_faith(state,actor)
    turn=state.round_state.active_turn
    return (owner is not None and owner.observance.benefits_active
        and owner.observance.source.access.deity is DeityId.SIGMAR
        and turn is not None and turn.actor_id==actor
        and not state.pending and state.pending_wound is None
        and actor not in pc_justice_defeated_actor_ids(state)
        and pc_justice_pending_effect(state) is None
        and not _confirmed_dead(state,actor,pc_actor_injury(state,actor))
        and not any(type(row) in (PcSigmarRecoveryProof,PcInnateSigmarProof) and row.actor_id==actor for row in state.history)
        and pc_actor_injury(state,actor).conditions.has(Condition.STAGGERED)
        and Condition.STAGGERED not in _ongoing(state,actor))


@dataclass(frozen=True,slots=True)
class PcSigmarRecoveryProof:
    source:PcMeleeState
    actor_id:str
    recovery:SigmarStaggerRecovery

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_faith_models import actor_faith
        if type(self.source) is not PcMeleeState:raise TypeError('Sigmar recovery retains its full actual native before-frame')
        # Native application/cold replay binds the complete preceding frame.
        # Reconstructing it again here recursively repeats its receipt graph.
        if not _eligible(self.source,self.actor_id):
            raise ValueError('Sigmar recovery requires an unused actual own-turn opportunity without an ongoing Staggered cause')
        expected=SigmarStaggerRecovery(actor_faith(self.source,self.actor_id).observance.effective_favour_source,
            self.source.round_state,pc_actor_injury(self.source,self.actor_id).conditions)
        if type(self.recovery) is not SigmarStaggerRecovery or replace(self.recovery)!=expected:
            raise ValueError('Sigmar recovery changed its actual Conditions, clock or current Faith source')

    @property
    def id(self):return self.source.source.id+':sigmar-stagger-recovery:'+self.actor_id


def expected_pc_sigmar_recovery(state,actor):
    if not _eligible(state,actor):return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_faith_models import actor_faith
    return PcSigmarRecoveryProof(state,actor,SigmarStaggerRecovery(
        actor_faith(state,actor).observance.effective_favour_source,
        state.round_state,pc_actor_injury(state,actor).conditions))


def apply_pc_sigmar_recovery(before,proof,updates):
    if type(proof) is not PcSigmarRecoveryProof or proof.source!=before or replace(proof)!=proof:
        raise ValueError('Sigmar recovery lost its exact actual preceding source')
    from towr.domain.pc_prayer_rally_models import _put_conditions
    _put_conditions(before,updates,proof.actor_id,proof.recovery.conditions)
    from towr.domain.faith_morr_sigmar_models import MorrSigmarRecovery
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_actor_models import pc_actor_injury
    updates['morr_protections']=tuple(append_morr_mortality(row,MorrSigmarRecovery(
        proof.recovery,pc_actor_injury(before,proof.actor_id))) if row.target_id==proof.actor_id else row
        for row in updates['morr_protections'])

"""C55: source-owned help ends at the actual battle end, without more harm.

One terminal receipt closes every arrived body's help. REMAIN keeps the body;
LEAVE_AT_BATTLE_END removes only creatures still alive after Morr contacts end.
The outcome belongs to the battle before those contacts or bodies disappear.
"""
from __future__ import annotations

from dataclasses import dataclass,field
from typing import TYPE_CHECKING

from towr.domain._pc_faith_admission import faith_admission_operation
from towr.domain.faith_miracle_healing_models import _id
from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival, MiracleReinforcementDisposition
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeOutcome


def _outcome(source):
    from towr.domain.pc_melee_result_models import PcMeleeOutcome
    from towr.domain.pc_miracle_end_models import pc_miracle_battle_outcome
    recorded=pc_miracle_battle_outcome(source)
    if recorded is not None:return recorded
    if not source.live_party:return PcMeleeOutcome.PARTY_DEFEATED
    if not source.live_enemies:return PcMeleeOutcome.OBJECTIVE_ACHIEVED
    return None


def _dead_after_contacts_end(source,actor):
    # The canonical mortality ledger contains only unresolved accepted fatal
    # causes in pending_causes. Closing every actual contact confirms them;
    # it cannot create a new Wound or a new cause. Replaying a native ending
    # inside its own constructor would recursively construct that ending.
    protection=next((row for row in source.morr_protections if row.target_id==actor),None)
    if protection is not None:return protection.dead or bool(protection.pending_causes)
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    return _confirmed_dead(source,actor,pc_actor_injury(source,actor))


def _departure_ids(source):
    from towr.domain.pc_reinforcement_models import pc_reinforcement_bank
    return tuple(row.source.actor_id for row in pc_reinforcement_bank(source)
        if _leaves_battle(row)
        and not _dead_after_contacts_end(source,row.source.actor_id))


def _miracle_bodies(source):
    from towr.domain.pc_reinforcement_models import pc_reinforcement_bank
    return tuple(row for row in pc_reinforcement_bank(source)
        if type(row.source.arrival) is MiracleReinforcementArrival)


def _leaves_battle(row):
    arrival=row.source.arrival
    return (type(arrival) is MiracleReinforcementArrival
        and arrival.spec.disposition is MiracleReinforcementDisposition.LEAVE_AT_BATTLE_END)


def _header(proof):
    """Authenticate a recorded header; full native admission is journal-owned."""
    from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeOutcome
    if type(proof) is not PcReinforcementBattleEndProof or type(proof.source) is not PcMeleeState:
        raise TypeError('reinforcement ending retains its exact native before source')
    rows=_miracle_bodies(proof.source)
    ids=tuple(row.source.actor_id for row in rows)
    outcome=_outcome(proof.source)
    if (not ids or outcome is None or type(proof.outcome) is not PcMeleeOutcome
            or proof.outcome is not outcome or type(proof.id) is not str
            or proof.id!=proof.source.source.id+':reinforcements:battle-end'
            or type(proof.actor_ids) is not tuple or not _same(proof.actor_ids,ids)
            or type(proof.departed_actor_ids) is not tuple
            or not _same(proof.departed_actor_ids,_departure_ids(proof.source))):
        raise ValueError('reinforcement ending replaced its actual outcome, identities or departure sources')


def _ending(history):
    if type(history) is not tuple:
        raise TypeError('reinforcement endings retain their immutable actual history')
    found=None
    for index,proof in enumerate(history):
        if type(proof) is not PcReinforcementBattleEndProof:continue
        if found is not None:raise ValueError('one battle cannot end the same reinforcement help twice')
        if not _same(proof.source.history,history[:index]):
            raise ValueError('reinforcement ending lost its complete preceding native history')
        _header(proof)
        found=proof
    return found


def pc_reinforcement_battle_outcome(state):
    proof=_ending(state.history)
    return None if proof is None else proof.outcome


@dataclass(frozen=True,slots=True)
class PcReinforcementBattleEndProof:
    source:PcMeleeState
    id:str=field(init=False)
    outcome:PcMeleeOutcome=field(init=False)
    actor_ids:tuple[str,...]=field(init=False)
    departed_actor_ids:tuple[str,...]=field(init=False)

    @faith_admission_operation
    def __post_init__(self):
        from towr.domain.pc_melee_result_models import (
            PcMeleeState,validate_pc_melee_state_source,validate_pc_melee_terminal,
        )
        if type(self.source) is not PcMeleeState:
            raise TypeError('reinforcement ending requires its actual complete native before frame')
        validate_pc_melee_state_source(self.source)
        if _ending(self.source.history) is not None:
            raise ValueError('the actual battle already ended its reinforcement help')
        rows=_miracle_bodies(self.source)
        if not rows:raise ValueError('reinforcement ending cannot invent an arrival')
        if any(row.battle_end is not None for row in rows):
            raise ValueError('reinforcement ending cannot repeat a body receipt')
        if self.source.pending or self.source.pending_wound is not None or self.source.magic_pending is not None:
            raise ValueError('reinforcement ending waits for actual mandatory health work')
        outcome=_outcome(self.source)
        if outcome is None:raise ValueError('a round budget is not the actual end of the battle')
        validate_pc_melee_terminal(self.source,outcome,None,_settling_reinforcements=True)
        object.__setattr__(self,'id',self.source.source.id+':reinforcements:battle-end')
        object.__setattr__(self,'outcome',outcome)
        object.__setattr__(self,'actor_ids',tuple(row.source.actor_id for row in rows))
        object.__setattr__(self,'departed_actor_ids',_departure_ids(self.source))


@dataclass(frozen=True,slots=True)
class PcReinforcementEndReceipt:
    proof:PcReinforcementBattleEndProof
    actor_id:str

    def __post_init__(self):
        _id(self.actor_id,'reinforcement ending actor')
        _header(self.proof)
        if self.actor_id not in self.proof.actor_ids:
            raise ValueError('reinforcement ending cannot borrow another actor body')

    @property
    def departed(self):return self.actor_id in self.proof.departed_actor_ids

    @property
    def source(self):
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        return pc_reinforcement(self.proof.source,self.actor_id).source


def expected_pc_reinforcement_battle_end(state):
    from towr.domain.pc_unsteady_models import current_unsteady_fall
    if current_unsteady_fall(state) is not None:return None
    if not getattr(state,'reinforcements',()) or not _miracle_bodies(state):return None
    if _ending(state.history) is not None:return None
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    if _outcome(state) is None:return None
    return PcReinforcementBattleEndProof(state)


@faith_admission_operation
def apply_pc_reinforcement_battle_end(before,proof,updates):
    from dataclasses import replace
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_morr_combat_models import settle_morr_contacts
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_summon_models import summon_expired_battlefield
    if (type(proof) is not PcReinforcementBattleEndProof or proof.source is not before
            or not _same(proof,expected_pc_reinforcement_battle_end(before))):
        raise ValueError('reinforcement ending changed its actual complete terminal before source')
    # All bodies retain their last real positions until contact loss has
    # confirmed every already accepted mortal cause, including dependencies.
    settle_morr_contacts(before,proof,updates)
    view=MorrPhysicalView(before,updates)
    rows=view.reinforcements
    actual=tuple(row.source.actor_id for row in rows
        if _leaves_battle(row)
        and not _confirmed_dead(view,row.source.actor_id,pc_actor_injury(view,row.source.actor_id)))
    if actual!=proof.departed_actor_ids:
        raise ValueError('reinforcement departure changed its actual post-contact living bodies')
    updates['reinforcements']=tuple(replace(row,
        battle_end=PcReinforcementEndReceipt(proof,row.source.actor_id))
        if row.source.actor_id in proof.actor_ids else row for row in rows)
    if actual:
        updates['battlefield']=summon_expired_battlefield(view.battlefield,actual)

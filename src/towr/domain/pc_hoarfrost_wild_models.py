"""C46 compulsory Broken interrupts only the unperformed Wild commitment.

No Attack/Help, Recover benefit or refund is manufactured. The paid Glorious
source survives for the real next Melee Test; an immediate Bash grant can
be abandoned without creating or replacing an ordinary action slot.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.turn_models import (
    ActionSlotGrant,CombatActionAbandonment,CombatActionDeclaration,CombatActionKind,
    CombatRoundState,ManoeuvreKind,
)

if TYPE_CHECKING:
    from towr.domain.pc_generated_talents import PcWildAttackProof
    from towr.domain.pc_hoarfrost_models import PcHoarfrostReactionProof
    from towr.domain.pc_melee_result_models import PcMeleeState


class HoarfrostWildInterruption(str,Enum):
    RUN='compulsory_run'
    SLOT='abandoned_slot'
    BASH='abandoned_bash_grant'


def _pending(state):
    from towr.domain.pc_hoarfrost_models import PcHoarfrostReactionProof
    from towr.domain.faith_chill_prayer_models import HoarfrostWildStagger
    from towr.domain.pc_actor_models import pc_actor_injury
    turn=state.round_state.active_turn
    if turn is None or state.pending or state.pending_wound is not None:return None
    consumed={proof.reaction.id for proof in state.history if type(proof) is PcHoarfrostWildInterruptionProof}
    reaction=next((proof for proof in reversed(state.history)
        if type(proof) is PcHoarfrostReactionProof and type(proof.trigger.effect) is HoarfrostWildStagger
        and proof.actor_id==turn.actor_id and proof.id not in consumed
        and proof.result.broken_result is not None and not proof.result.broken_result.blocked),None)
    if reaction is None or not pc_actor_injury(state,turn.actor_id).conditions.has(Condition.BROKEN):return None
    price=reaction.trigger.effect.price.proof
    from towr.domain.pc_generated_talents import pending_wild_attack
    if pending_wild_attack(state) is not price:
        actual=pending_wild_attack(state)
        if actual is None or not _same(actual,price):return None
    change=_clock_change(state,price,reaction.id)
    return None if change is None else (reaction,price,*change)


def _clock_change(state,price,reaction_id):
    """Pure current-budget consequence, after the native trigger is authenticated."""
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=price.actor_id:
        raise ValueError('Wild interruption cannot borrow another actor’s current action budget')
    from towr.domain.pc_actor_models import pc_actor_injury
    if not pc_actor_injury(state,price.actor_id).conditions.has(Condition.BROKEN):
        raise ValueError('only actual Broken permits compulsory Wild interruption')
    from towr.domain.pc_broken_battlefield_models import expected_pc_broken_battlefield_step,PcBrokenMoveProof
    required=expected_pc_broken_battlefield_step(state)
    if type(required) is PcBrokenMoveProof:return None
    from towr.domain.pc_bash_attack_models import pending_bash_decision
    bash=pending_bash_decision(state)
    if bash is not None and price.action_id==bash.grant.id:
        return HoarfrostWildInterruption.BASH,state.round_state,None
    if not turn.action_slots or turn.action_slots[-1].closed:
        raise ValueError('Hoarfrost interruption lost its actual unperformed Wild action')
    slot=turn.action_slots[-1]
    if slot.declaration.kind not in (CombatActionKind.ATTACK,CombatActionKind.HELP):
        raise ValueError('Hoarfrost cannot interrupt a different voluntary declaration')
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_broken_battlefield_models import PcBrokenRunProof
    if slot.grant in (ActionSlotGrant.STANDARD,ActionSlotGrant.FATE) and not any(
            previous.declaration.kind is CombatActionKind.MANOEUVRE for previous in turn.action_slots[:-1]):
        running=replace(slot,declaration=CombatActionDeclaration(CombatActionKind.MANOEUVRE,ManoeuvreKind.RUN))
        clock=replace(state.round_state,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],running)))
        required=expected_pc_broken_battlefield_step(MorrPhysicalView(state,{'round_state':clock}))
        if type(required) is PcBrokenRunProof:
            return HoarfrostWildInterruption.RUN,clock,None
    receipt=CombatActionAbandonment(price.action_id+':hoarfrost-abandoned',reaction_id,turn.actor_id,
        state.round_state.round_number,slot.index,slot.declaration)
    abandoned=replace(slot,abandonment=receipt)
    clock=replace(state.round_state,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],abandoned)))
    return HoarfrostWildInterruption.SLOT,clock,receipt


@dataclass(frozen=True,slots=True)
class PcHoarfrostWildInterruptionProof:
    source:PcMeleeState
    reaction:PcHoarfrostReactionProof=field(init=False)
    price:PcWildAttackProof=field(init=False)
    kind:HoarfrostWildInterruption=field(init=False)
    round_state:CombatRoundState=field(init=False)
    abandonment:CombatActionAbandonment|None=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Hoarfrost interruption retains its actual preceding native frame')
        actual=_pending(self.source)
        if actual is None:raise ValueError('no actual self-inflicted Hoarfrost Broken interrupts this commitment')
        for name,value in zip(('reaction','price','kind','round_state','abandonment'),actual):
            object.__setattr__(self,name,value)

    @property
    def id(self):return self.price.action_id+':hoarfrost-wild-interruption'
    @property
    def actor_id(self):return self.price.actor_id


def pc_hoarfrost_wild_interruption_pending(state):return _pending(state) is not None


def expected_pc_hoarfrost_wild_interruption(state):
    return PcHoarfrostWildInterruptionProof(state) if _pending(state) is not None else None


def pc_hoarfrost_abandoned_bash_grants(state):
    return frozenset(proof.price.action_id for proof in state.history
        if type(proof) is PcHoarfrostWildInterruptionProof and proof.kind is HoarfrostWildInterruption.BASH)


def apply_pc_hoarfrost_wild_interruption(before,proof,updates):
    if type(proof) is not PcHoarfrostWildInterruptionProof or proof.source is not before:
        raise ValueError('Hoarfrost interruption changed its actual preceding body/clock source')
    canonical=replace(proof)
    if (canonical.kind is not proof.kind or not _same(canonical.round_state,proof.round_state)
            or canonical.price.action_id!=proof.price.action_id or canonical.reaction.id!=proof.reaction.id):
        raise ValueError('Hoarfrost interruption changed its actual paid source or compulsory continuation')
    updates['round_state']=proof.round_state

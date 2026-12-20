"""Actual Faith calendar observations and due, source-bound Tears healing.

A completed GM boundary is neither a combat action nor a promise of future
time. It changes no Fate, daily injury records, combat clock or inventory.
Only the separate due-healing receipt actually heals its one accepted injury.
"""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_healing_prayer_models import (
    FaithHealingBoundary,FaithHealingMoment,ShallyaTearsAttempt,ShallyaTearsOutcome,
    ShallyaDeferredHealing,ShallyaHealingHistory,
)
from towr.domain.faith_terminal_wound_models import MorrTerminalPrayerRestoration
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _records(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcTearsPrayerEffect
    rows=[]
    for proof in state.history:
        if type(proof) is PcPrayerEffectProof and type(proof.effect) is PcTearsPrayerEffect:rows.append(proof.effect.healing)
        elif type(proof) is PcFaithHealingBoundaryProof:rows.append(proof.boundary)
        elif type(proof) is PcDeferredTearsProof:rows.append(proof.healing)
    return tuple(rows)


def pc_native_healing_history(state,*,extra=())->ShallyaHealingHistory:
    if type(extra) is not tuple:raise TypeError('healing history extensions retain exact actual receipts')
    return ShallyaHealingHistory((*_records(state),*extra))


def pc_prayer_current_period(state)->str:
    period=state.source.day_id
    for proof in state.history:
        if type(proof) is not PcFaithHealingBoundaryProof:continue
        boundary=proof.boundary
        if boundary.before_period_id!=period:raise ValueError('native healing calendar rewrote its actual period prefix')
        period=boundary.after_period_id
    return period


def _no_pending_transition(state):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        raise ValueError('finish actual mandatory Wound/magic consequences before a calendar or due-healing observation')
    if state.round_state.active_turn is not None:
        raise ValueError('a real completed rest/calendar boundary cannot replace an unfinished combat turn')


def _scene(state):
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    if context is None:raise ValueError('native healing observation needs its actual owning GM scene')
    return context


@dataclass(frozen=True,slots=True)
class PcFaithHealingBoundaryProof:
    source:PcMeleeState
    boundary:FaithHealingBoundary
    gm_scene_confirmation_id:str

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('calendar observation retains its actual complete preceding frame')
        if type(self.boundary) is not FaithHealingBoundary or not _same(self.boundary,replace(self.boundary)):
            raise TypeError('calendar observation retains its exact actually completed GM boundary')
        if self.gm_scene_confirmation_id!=_scene(self.source).gm_confirmation_id:
            raise ValueError('calendar observation belongs to another owning GM scene')
        _no_pending_transition(self.source)
        if self.boundary.before_period_id!=pc_prayer_current_period(self.source):
            raise ValueError('calendar observation cannot rewind or borrow the current period')
        if pc_deferred_tears_due(self.source):
            raise ValueError('complete healing due at the actual current boundary before advancing again')
        pc_native_healing_history(self.source,extra=(self.boundary,))
        from towr.domain.pc_ailment_prayer_models import pc_ailment_history
        pc_ailment_history(self.source,extra=(self.boundary,))

    @property
    def id(self):return self.boundary.id


def _pending_attempts(state):
    history=pc_native_healing_history(state)
    complete={row.attempt.source.activation.instance_id for row in history.events if type(row) is ShallyaDeferredHealing}
    return tuple(row for row in history.events if type(row) is ShallyaTearsAttempt
        and row.outcome in (ShallyaTearsOutcome.NEXT_DOWNTIME,ShallyaTearsOutcome.AFTER_ONE_NIGHT)
        and row.source.activation.instance_id not in complete)


def pc_deferred_tears_due(state)->tuple[ShallyaTearsAttempt,...]:
    events=_records(state)
    boundary=next((row for row in reversed(events) if type(row) is FaithHealingBoundary),None)
    if boundary is None:return ()
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    rows=[]
    for attempt in _pending_attempts(state):
        expected=(FaithHealingMoment.DOWNTIME if attempt.outcome is ShallyaTearsOutcome.NEXT_DOWNTIME else FaithHealingMoment.NIGHT)
        if boundary.moment is not expected or events.index(boundary)<=events.index(attempt):continue
        body=pc_actor_character_body(state,attempt.target_id)
        if _confirmed_dead(state,attempt.target_id,body.injury):continue
        if len(body.injury.wounds)<attempt.wound_sequence:raise ValueError('a deferred cure lost its actual accepted injury')
        if body.injury.wounds[attempt.wound_sequence-1].healed:continue
        rows.append(attempt)
    return tuple(rows)


def prepare_pc_deferred_tears(state,invocation_id:str)->ShallyaDeferredHealing:
    attempts=pc_deferred_tears_due(state)
    attempt=next((row for row in attempts if row.source.activation.instance_id==invocation_id),None)
    if attempt is None:raise ValueError('this Prayer has no actual unfulfilled healing due at the current boundary')
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    events=_records(state)
    boundary=next(row for row in reversed(events) if type(row) is FaithHealingBoundary)
    prefix=tuple(row for row in events[events.index(attempt)+1:events.index(boundary)] if type(row) is FaithHealingBoundary)
    independent=_independent_conditions(state,attempt.target_id)
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    independent|=pc_ailment_conditions(state,attempt.target_id)
    healing=ShallyaDeferredHealing(attempt,boundary,pc_actor_character_body(state,attempt.target_id).injury,
        independent,prior_boundaries=prefix)
    pc_native_healing_history(state,extra=(healing,))
    return healing


def _restoration(state,healing):
    from towr.domain.pc_actor_models import pc_actor_character_body
    body=pc_actor_character_body(state,healing.attempt.target_id)
    from towr.domain.pc_terminal_body_models import mortal_wound_applications
    application=next((row for row in mortal_wound_applications(body) if row.wound_sequence==healing.attempt.wound_sequence),None)
    if application is None:return None
    outcome=next((row for row in _scene(state).terminal_restorations
        if row.target_id==healing.attempt.target_id and row.entry_id is application.facts.entry_id),None)
    if outcome is None:raise ValueError('actual terminal deferred healing needs its declared C41 GM restoration outcome')
    return MorrTerminalPrayerRestoration(application.facts,healing,outcome)


@dataclass(frozen=True,slots=True)
class PcDeferredTearsProof:
    source:PcMeleeState
    healing:ShallyaDeferredHealing
    restoration:MorrTerminalPrayerRestoration|None=None

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('deferred healing retains its actual complete preceding frame')
        _no_pending_transition(self.source)
        if type(self.healing) is not ShallyaDeferredHealing:
            raise TypeError('deferred healing requires its actual completed physical cure')
        expected=prepare_pc_deferred_tears(self.source,self.healing.attempt.source.activation.instance_id)
        if not _same(self.healing,expected):raise ValueError('deferred healing changed its actual current body, injury, boundary or cause sources')
        if not _same(self.restoration,_restoration(self.source,self.healing)):
            raise ValueError('deferred healing changed its actual C41 body-restoration source')

    @property
    def id(self):return self.healing.attempt.source.activation.instance_id+':deferred:'+self.healing.boundary.id


def expected_pc_deferred_tears(state)->PcDeferredTearsProof|None:
    due=pc_deferred_tears_due(state)
    if not due:return None
    healing=prepare_pc_deferred_tears(state,due[0].source.activation.instance_id)
    return PcDeferredTearsProof(state,healing,_restoration(state,healing))


def validate_pc_healing_lifecycle(before,proof)->None:
    if type(proof) not in (PcFaithHealingBoundaryProof,PcDeferredTearsProof) or not _same(proof.source,before):
        raise ValueError('healing lifecycle replaced its actual preceding native source')
    if not _same(proof,replace(proof)):raise ValueError('healing lifecycle changed its canonical complete receipt')


def apply_pc_healing_lifecycle(before,proof,updates)->None:
    validate_pc_healing_lifecycle(before,proof)
    if type(proof) is PcFaithHealingBoundaryProof:
        from towr.domain.faith_healing_prayer_models import FaithHealingMoment
        if proof.boundary.moment is FaithHealingMoment.DOWNTIME:
            from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
            updates['magic_notes'] = tuple(note for note in before.magic_notes
                if note.kind not in (PcMagicTaskKind.SUNLIGHT_BLINDNESS,PcMagicTaskKind.TRUTHBOUND))
        from towr.domain.pc_ailment_prayer_models import apply_pc_ailment_boundary
        apply_pc_ailment_boundary(before,proof.boundary,updates)
        from towr.domain.pc_portal_prayer_models import apply_pc_portal_boundary
        apply_pc_portal_boundary(before,proof.boundary,updates)
        return
    from towr.domain.pc_prayer_projection import put_pc_prayer_healed_body
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_prayer_healing_models import MorrPrayerHealing
    healing=proof.healing;target=healing.attempt.target_id
    body=pc_actor_character_body(before,target)
    injury=healing.after;terminal=body.terminal_body
    bank=list(updates.get('morr_protections',before.morr_protections))
    for index,ledger in enumerate(bank):
        if ledger.target_id!=target:continue
        ledger=append_morr_mortality(ledger,MorrPrayerHealing(healing,
            pc_native_healing_history(before,extra=(healing,)),restoration=proof.restoration))
        bank[index]=ledger;injury=ledger.state;terminal=ledger.terminal_wounds
    updates['morr_protections']=tuple(bank)
    put_pc_prayer_healed_body(before,updates,target,injury,terminal)

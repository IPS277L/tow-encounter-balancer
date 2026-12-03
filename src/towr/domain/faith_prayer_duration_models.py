"""C40: next-own-turn Prayer deadlines over actual K1 clock transitions.

The payment fixes the original queue. Departed actors retain only a place in
that queue; observing it never creates a turn, action or execution receipt.
The native owner must bind actual roster exclusions to its death/exit proofs.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof

from towr.domain.faith_catalog import PrayerDuration
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source
from towr.domain.faith_prayer_test_models import _same
from towr.domain.turn_models import (CombatRoundState,CombatSide,CombatTurnParticipant,CombatTurnState,
    CombatActionSlot,CombatTurnEndRequest,CombatTurnEndResult,CombatTurnStartRequest,CombatTurnStartResult,
    CombatRoundAdvanceRequest,CombatRoundAdvanceResult)
from towr.rules.turn_resolution import end_combat_turn,start_combat_turn,advance_combat_round


def _id(value):
    if type(value) is not str or not value.strip():raise TypeError('Prayer clock requires exact nonempty source IDs')


def _clock(clock):
    if type(clock) is not CombatRoundState or not _same(clock,replace(clock)):
        raise TypeError('Prayer deadline requires its exact immutable canonical combat clock')
    if type(clock.round_number) is not int or type(clock.participants) is not tuple:
        raise TypeError('Prayer deadline retains exact round and participant source types')
    for participant in clock.participants:
        if type(participant) is not CombatTurnParticipant or type(participant.side) is not CombatSide:
            raise TypeError('Prayer deadline retains exact typed participants and sides')
        if not _same(participant,replace(participant)):raise ValueError('Prayer clock changed a participant')
    if clock.active_turn is not None:
        if type(clock.active_turn) is not CombatTurnState or not _same(clock.active_turn,replace(clock.active_turn)):
            raise TypeError('Prayer deadline retains its actual active turn')
        for slot in clock.active_turn.action_slots:
            if type(slot) is not CombatActionSlot or not _same(slot,replace(slot)):
                raise TypeError('Prayer deadline retains actual immutable action slots')


def _order(clock):
    return tuple(row.entity_id for side in clock.side_order for row in clock.participants if row.side is side)


def _queue(clock,original):
    _clock(clock)
    current=_order(clock)
    if current!=tuple(actor for actor in original if actor in current):
        raise ValueError('Prayer clock must preserve the actual original participant order')
    eligible=tuple(actor for actor in current if actor not in clock.excluded_turn_entity_ids)
    completed=clock.completed_turn_entity_ids
    if eligible[:len(completed)]!=completed:
        raise ValueError('Prayer clock changed the actual queued completed-turn prefix')
    if clock.active_turn is not None and (len(completed)>=len(eligible)
            or clock.active_turn.actor_id!=eligible[len(completed)]):
        raise ValueError('Prayer clock changed the actual next queued actor')


@dataclass(frozen=True,slots=True)
class PrayerTurnEndEvidence:
    battle_id:str
    request:CombatTurnEndRequest
    result:CombatTurnEndResult

    def __post_init__(self):
        _id(self.battle_id)
        if type(self.request) is not CombatTurnEndRequest or type(self.result) is not CombatTurnEndResult:
            raise TypeError('Prayer turn end retains its actual K1 request and result')
        _clock(self.request.state)
        if not _same(self.result,end_combat_turn(self.request)):
            raise ValueError('Prayer turn end changed its canonical K1 transition')


@dataclass(frozen=True,slots=True)
class PrayerTurnStartEvidence:
    battle_id:str
    request:CombatTurnStartRequest
    result:CombatTurnStartResult

    def __post_init__(self):
        _id(self.battle_id)
        if type(self.request) is not CombatTurnStartRequest or type(self.result) is not CombatTurnStartResult:
            raise TypeError('Prayer turn start retains its actual K1 request and result')
        _clock(self.request.state)
        if not _same(self.result,start_combat_turn(self.request)):
            raise ValueError('Prayer turn start changed its canonical K1 transition')


@dataclass(frozen=True,slots=True)
class PrayerIncapacitatedTurnEndEvidence:
    """Actual empty native turn completion, never permission to skip an action.

    The native adapter must bind this source to its admitted incapacitated
    TurnEnd proof and preceding body. Only its exact clock fold belongs here.
    """
    battle_id:str
    request:CombatTurnEndRequest
    result:CombatTurnEndResult

    def __post_init__(self):
        _id(self.battle_id)
        if type(self.request) is not CombatTurnEndRequest or type(self.result) is not CombatTurnEndResult:
            raise TypeError('incapacitated Prayer boundary retains its actual typed clock and completion')
        before=self.request.state
        _clock(before)
        turn=before.active_turn
        if turn is None or turn.actor_id!=self.request.actor_id or turn.action_slots:
            raise ValueError('incapacitated Prayer boundary requires its real active empty turn')
        rules=self.result.applied_rule_ids
        if (type(rules) is not tuple or len(rules)!=2 or rules[0]!='RULE-COMBAT-001:rounds-sides-turns'
                or rules[1] not in ('RULE-HEALTH-008:defenceless-turn','RULE-HEALTH-008:broken-blocked-turn',
                    'RULE-FAITH-003:terminal-incapacity-turn')):
            raise ValueError('incapacitated Prayer boundary requires its actual native incapacity rule')
        after=replace(before,active_turn=None,
            completed_turn_entity_ids=(*before.completed_turn_entity_ids,self.request.actor_id))
        expected=CombatTurnEndResult(self.request.id,after,turn,after.next_side,after.round_complete,rules)
        if not _same(self.result,expected):
            raise ValueError('incapacitated Prayer boundary replaced its actual empty-turn clock fold')


@dataclass(frozen=True,slots=True)
class PrayerRoundAdvanceEvidence:
    battle_id:str
    request:CombatRoundAdvanceRequest
    result:CombatRoundAdvanceResult

    def __post_init__(self):
        _id(self.battle_id)
        if type(self.request) is not CombatRoundAdvanceRequest or type(self.result) is not CombatRoundAdvanceResult:
            raise TypeError('Prayer round boundary retains its actual K1 request and result')
        _clock(self.request.state)
        if type(self.request.next_round_participants) is not tuple:
            raise TypeError('Prayer round boundary retains its immutable actual next roster')
        if not _same(self.result,advance_combat_round(self.request)):
            raise ValueError('Prayer round boundary changed its canonical K1 transition')


@dataclass(frozen=True,slots=True)
class PrayerCommandTurnEndEvidence:
    """The concrete C57 voluntary end, retaining its full body/goal authority."""
    battle_id:str
    proof:PcBeastTurnEndProof

    def __post_init__(self):
        from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        from towr.domain.pc_npc_champion_models import is_npc_champion,project_npc_champion_step_updates
        from towr.domain.pc_heavy_turn_projection import project_heavy_turn_end
        _id(self.battle_id)
        if type(self.proof) is not PcBeastTurnEndProof or not _same(self.proof,replace(self.proof)):
            raise TypeError('Prayer command boundary retains its complete actual C57 turn end')
        state=self.proof.source
        if state.source.id!=self.battle_id:raise ValueError('Prayer command boundary belongs to another actual battle')
        validate_pc_melee_state_source(state)
        actor=state.round_state.active_turn.actor_id
        if is_npc_champion(state,actor):project_npc_champion_step_updates(state,self.proof)
        else:project_heavy_turn_end(state,self.proof,lambda **updates:updates)

    @property
    def request(self):
        # A reference to the real clock only. The dedicated evidence above
        # authenticates C57; it never claims K1's paid-action end permission.
        return CombatTurnEndRequest(self.proof.result.request_id,self.proof.source.round_state,
            self.proof.result.completed_turn.actor_id)

    @property
    def result(self):return self.proof.result


PrayerTurnBoundary=PrayerTurnEndEvidence|PrayerTurnStartEvidence|PrayerRoundAdvanceEvidence|PrayerIncapacitatedTurnEndEvidence|PrayerCommandTurnEndEvidence


def _continues(previous,current):
    """Real actions may extend the active turn; a native exclusion may end it."""
    if (current.round_number!=previous.round_number or current.participants!=previous.participants
            or current.side_order!=previous.side_order
            or current.completed_turn_entity_ids!=previous.completed_turn_entity_ids
            or current.excluded_turn_entity_ids[:len(previous.excluded_turn_entity_ids)]!=previous.excluded_turn_entity_ids):
        raise ValueError('Prayer boundary lost its actual preceding round/queue source')
    before,after=previous.active_turn,current.active_turn
    if before is None:
        if after is not None:raise ValueError('Prayer deadline requires the actual intervening TurnStart')
    elif after is None:
        if before.actor_id not in current.excluded_turn_entity_ids:
            raise ValueError('an active Prayer clock cannot lose its turn without an actual exclusion')
    elif (before.actor_id!=after.actor_id or before.side is not after.side
            or after.action_slots[:len(before.action_slots)]!=before.action_slots):
        raise ValueError('Prayer boundary rewrote its actual preceding paid/action prefix')


def _ghost_reached(clock,subject,order,due_round):
    if clock.round_number!=due_round:return False
    ids={row.entity_id for row in clock.participants}
    absent=subject not in ids or subject in clock.excluded_turn_entity_ids
    if not absent or clock.active_turn is not None or subject in clock.completed_turn_entity_ids:return False
    retained=tuple(actor for actor in order if actor==subject or actor in ids and actor not in clock.excluded_turn_entity_ids)
    before=retained[:retained.index(subject)]
    return clock.completed_turn_entity_ids==before


@dataclass(frozen=True,slots=True)
class PrayerTurnDeadline:
    source:PaidPrayerEffectSource
    subject_id:str
    boundaries:tuple[PrayerTurnBoundary,...]=()
    activation_order:tuple[str,...]=field(init=False)
    due_round:int=field(init=False)
    expired:bool=field(init=False)
    expiration_boundary_index:int|None=field(init=False)
    current_clock:CombatRoundState=field(init=False)

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        _id(self.subject_id)
        activation=self.source.activation
        duration=activation.duration
        if duration is PrayerDuration.END_OF_CASTER_NEXT_TURN:
            expected=activation.actor_id
        elif duration is PrayerDuration.END_OF_TARGET_NEXT_TURN and len(activation.target_ids)==1:
            expected=activation.target_ids[0]
        else:raise ValueError('this Prayer has no next-own-turn deadline')
        if self.subject_id!=expected:raise ValueError('Prayer deadline changed its actual caster/target subject')
        origin=self.source.payment.round_state
        _clock(origin)
        order=_order(origin)
        _queue(origin,order)
        if self.subject_id not in order:
            raise ValueError('Prayer deadline starts from an actual present participant')
        current_actor=origin.active_turn.actor_id
        due=origin.round_number+int(order.index(self.subject_id)<=order.index(current_actor))
        if type(self.boundaries) is not tuple:
            raise TypeError('Prayer deadline retains its exact immutable clock history')
        clock=origin
        expired=False
        expired_index=None
        used={self.source.payment.source_request.id,activation.activation_turn_id,activation.instance_id}
        original_sides={row.entity_id:row.side for row in origin.participants}
        for index,boundary in enumerate(self.boundaries):
            if expired:raise ValueError('an expired Prayer deadline cannot consume another boundary')
            if type(boundary) not in (PrayerTurnEndEvidence,PrayerTurnStartEvidence,PrayerRoundAdvanceEvidence,PrayerIncapacitatedTurnEndEvidence,PrayerCommandTurnEndEvidence):
                raise TypeError('Prayer deadline advances only through actual typed K1 clock evidence')
            if not _same(boundary,replace(boundary)):raise ValueError('Prayer boundary changed its complete source')
            if boundary.battle_id!=activation.battle_id:raise ValueError('Prayer boundary belongs to another battle')
            identifier=boundary.request.id
            if identifier in used:raise ValueError('Prayer clock receipt cannot be repeated or aliased')
            used.add(identifier)
            before=boundary.request.state
            after=boundary.result.state
            for observed in (before,after):
                _queue(observed,order)
                if observed.side_order!=origin.side_order or any(original_sides[row.entity_id] is not row.side for row in observed.participants):
                    raise ValueError('Prayer deadline cannot change its original actual sides')
            _continues(clock,before)
            ghost_before=_ghost_reached(before,self.subject_id,order,due)
            actual_end=(type(boundary) in (PrayerTurnEndEvidence,PrayerIncapacitatedTurnEndEvidence,PrayerCommandTurnEndEvidence) and boundary.request.actor_id==self.subject_id
                and before.round_number==due)
            ghost_after=_ghost_reached(after,self.subject_id,order,due)
            expired=actual_end or ghost_before or ghost_after
            if after.round_number>due and not expired:
                raise ValueError('Prayer deadline skipped its actual queued subject turn')
            clock=after
            if expired:expired_index=index
        object.__setattr__(self,'activation_order',order)
        object.__setattr__(self,'due_round',due)
        object.__setattr__(self,'expired',expired)
        object.__setattr__(self,'expiration_boundary_index',expired_index)
        object.__setattr__(self,'current_clock',clock)


def validate_prayer_turn_deadline(deadline):
    if type(deadline) is not PrayerTurnDeadline or not _same(deadline,replace(deadline)):
        raise ValueError('Prayer expiry requires its complete canonical paid-source clock history')


def advance_prayer_deadline(deadline:PrayerTurnDeadline,boundary:PrayerTurnBoundary)->PrayerTurnDeadline:
    validate_prayer_turn_deadline(deadline)
    return replace(deadline,boundaries=(*deadline.boundaries,boundary))

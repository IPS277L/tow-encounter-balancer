"""Recorded ongoing spells and action-paid Dispeller attempts (PG74/110/155).

Lifetime snapshots are supplied by the native owner. This module chooses no
expiration clock or caster-death policy. Bound finalization requires both the
complete paid dispel result and actual physical inventory destruction evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionResult
    from towr.domain.pc_bound_object_models import PcBoundMagicDestruction

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.exacting_test_models import (
    ExactingTestProgress, ExactingTestContributionResult, ExactingOpposedTestContributionResult,
)
from towr.domain.magic_models import (
    SpellCastExecutionResult, SpellDuration, SpellTargetPreflightRequest,
)
from towr.domain.magic_willpower_models import (
    MagicWillpowerPurpose, MagicWillpowerTestResult,
)
from towr.domain.test_models import OpposedSide, TieBreak
from towr.domain.turn_models import (
    ActionExecutionReceipt, CombatActionKind, CombatRoundState, ImproviseKind,
)


DISPELLER_RULE_ID = 'RULE-TALENT-002:dispeller'


class OngoingSpellStatus(str, Enum):
    ACTIVE = 'active'
    EXPIRED = 'expired'
    ENDED = 'ended'


@dataclass(frozen=True, slots=True)
class BoundSpellObjectReference:
    """Reference only: neither an inventory mutation nor destruction evidence."""
    item_id: str
    physical_source_id: str

    def __post_init__(self):
        _id(self.item_id)
        _id(self.physical_source_id)


@dataclass(frozen=True, slots=True)
class OngoingSpellInstance:
    id: str
    battle_id: str
    preflight: SpellTargetPreflightRequest
    execution: SpellCastExecutionResult
    bound_object: BoundSpellObjectReference | None = None

    def __post_init__(self):
        _validate_instance(self)

    @property
    def casting_value(self):
        return self.preflight.definition.casting_value

    @property
    def caster_id(self):
        return self.preflight.source.caster_id

    @property
    def lore_id(self):
        return self.preflight.definition.lore_id

    @property
    def duration(self):
        return self.preflight.definition.duration

    @property
    def effect_ids(self):
        return tuple(effect.resolution_id for effect in self.execution.follow_ups)


@dataclass(frozen=True, slots=True)
class OngoingSpellLifetimeSnapshot:
    id: str
    instance_id: str
    battle_id: str
    status: OngoingSpellStatus
    ended_reason_id: str | None = None

    def __post_init__(self):
        for value in (self.id, self.instance_id, self.battle_id):
            _id(value)
        if type(self.status) is not OngoingSpellStatus:
            raise TypeError('ongoing lifetime requires its exact explicit status')
        if self.status is OngoingSpellStatus.ACTIVE:
            if self.ended_reason_id is not None:
                raise ValueError('an active spell cannot have an ending reason')
        else:
            _id(self.ended_reason_id)


@dataclass(frozen=True, slots=True)
class OngoingDispelRequest:
    id: str
    instance: OngoingSpellInstance
    lifetime: OngoingSpellLifetimeSnapshot
    round_state: CombatRoundState
    slot_index: int
    actor_conditions: ConditionState
    dispelling: MagicWillpowerTestResult
    caster_in_long_range: bool
    tie_break: TieBreak
    maintaining: MagicWillpowerTestResult | None = None
    previous_attempts: tuple[OngoingDispelResult, ...] = ()

    def __post_init__(self):
        _validate_request(self)


@dataclass(frozen=True, slots=True)
class OngoingSpellDispelEndRequest:
    """Native cleanup must remove precisely this instance's actual effects."""
    id: str
    instance: OngoingSpellInstance
    final_dispel_action_id: str
    effect_ids: tuple[str, ...]
    reason: str = 'dispelled'
    bound_completion: OngoingBoundSpellCompletionRequest | None = field(default=None, kw_only=True)

    def __post_init__(self):
        for value in (self.id, self.final_dispel_action_id):
            _id(value)
        if type(self.instance) is not OngoingSpellInstance:
            raise TypeError('spell cleanup requires its full typed instance')
        _validate_instance(self.instance)
        if self.instance.bound_object is not None:
            if type(self.bound_completion) is not OngoingBoundSpellCompletionRequest:
                raise ValueError('bound spell cleanup requires its complete dispel/destruction witness')
            _validate_bound_completion(self.bound_completion)
            if (not _same(self.bound_completion.instance,self.instance)
                    or self.final_dispel_action_id != self.bound_completion.dispel.source.id
                    or self.id != self.bound_completion.end_request_id):
                raise ValueError('bound spell cleanup changed its actual completion source')
        elif self.bound_completion is not None:
            raise ValueError('an unbound spell cannot acquire a bound-object completion')
        if type(self.effect_ids) is not tuple or self.effect_ids != self.instance.effect_ids or self.reason != 'dispelled':
            raise ValueError('spell cleanup changed its effect source or ending reason')


@dataclass(frozen=True, slots=True)
class OngoingDispelResult:
    source: OngoingDispelRequest
    exacting: ExactingTestContributionResult | ExactingOpposedTestContributionResult = field(init=False)
    progress: ExactingTestProgress = field(init=False)
    action: ActionExecutionReceipt = field(init=False)
    round_state: CombatRoundState = field(init=False)
    end_request: OngoingSpellDispelEndRequest | None = field(init=False)
    awaiting_object_destruction: bool = field(init=False)

    def __post_init__(self):
        _validate_request(self.source)
        for name, value in _derive(self.source).items():
            object.__setattr__(self, name, value)

    @property
    def ended(self):
        return self.end_request is not None

    @property
    def magical_receipts(self):
        return (self.source.dispelling,) + ((self.source.maintaining,) if self.source.maintaining is not None else ())

    @property
    def pending_miscasts(self):
        return tuple(receipt.roll_request for receipt in self.magical_receipts if receipt.roll_request is not None)


@dataclass(frozen=True, slots=True)
class OngoingBoundSpellCompletionRequest:
    """Independent paid dispelling and physical destruction, in either order.

    The native owner binds lifetime and both action/inventory histories to its
    current state. This pure completion neither destroys another item nor
    silently executes outstanding Miscasts.
    """
    id: str
    dispel: OngoingDispelResult
    destruction: BoundSpellObjectDestructionResult|PcBoundMagicDestruction
    lifetime: OngoingSpellLifetimeSnapshot

    def __post_init__(self):
        _validate_bound_completion(self)

    @property
    def instance(self): return self.dispel.source.instance

    @property
    def end_request_id(self):
        # Diagnostic request aliases cannot create a new cleanup entitlement.
        from towr.domain.pc_bound_object_models import PcBoundMagicDestruction
        destruction_id=(self.destruction.id if type(self.destruction) is PcBoundMagicDestruction else self.destruction.action.id)
        parts=(self.instance.id,self.dispel.action.id,destruction_id)
        return 'bound-spell-end:'+':'.join(str(len(value))+':'+value for value in parts)


@dataclass(frozen=True, slots=True)
class OngoingBoundSpellCompletionResult:
    source: OngoingBoundSpellCompletionRequest
    end_request: OngoingSpellDispelEndRequest = field(init=False)

    def __post_init__(self):
        _validate_bound_completion(self.source)
        object.__setattr__(self,'end_request',OngoingSpellDispelEndRequest(
            self.source.end_request_id,self.source.instance,self.source.dispel.source.id,
            self.source.instance.effect_ids,bound_completion=self.source))

    @property
    def pending_miscasts(self): return self.source.dispel.pending_miscasts


def _validate_bound_completion(source):
    from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionResult
    from towr.domain.pc_bound_object_models import PcBoundMagicDestruction
    if type(source) is not OngoingBoundSpellCompletionRequest:
        raise TypeError('bound completion requires its exact complete typed source')
    _id(source.id)
    if type(source.dispel) is not OngoingDispelResult or not _same(source.dispel,replace(source.dispel)):
        raise ValueError('bound completion requires canonical paid dispelling')
    if (not source.dispel.progress.completed or not source.dispel.awaiting_object_destruction
            or source.dispel.source.instance.bound_object is None):
        raise ValueError('bound completion requires completed Exacting dispelling of this bound spell')
    if (type(source.destruction) not in (BoundSpellObjectDestructionResult,PcBoundMagicDestruction)
            or not _same(source.destruction,replace(source.destruction))):
        raise ValueError('bound completion requires canonical physical destruction evidence')
    if type(source.destruction) is BoundSpellObjectDestructionResult and (
            not source.destruction.destroyed or source.destruction.destroyed_object is None):
        raise ValueError('an unsuccessful attempt does not destroy the bound object')
    instance=source.instance
    if (source.destruction.battle_id != instance.battle_id
            or not _same(source.destruction.reference,instance.bound_object)):
        raise ValueError('bound completion destroyed a foreign object or belongs to another battle')
    if type(source.lifetime) is not OngoingSpellLifetimeSnapshot:
        raise TypeError('bound completion requires the actual current lifetime snapshot')
    replace(source.lifetime)
    if (source.lifetime.instance_id != instance.id or source.lifetime.battle_id != instance.battle_id
            or source.lifetime.status is not OngoingSpellStatus.ACTIVE):
        raise ValueError('an ended, expired or foreign spell cannot be completed again')
    dispel_action=source.dispel.action
    destruction_action=source.destruction.action
    if destruction_action is not None and ((dispel_action.actor_id,dispel_action.round_number,dispel_action.slot_index)
            == (destruction_action.actor_id,destruction_action.round_number,destruction_action.slot_index)
            or dispel_action.id == destruction_action.id):
        raise ValueError('physical destruction and dispelling cannot reuse the same action slot')


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('ongoing spell sources require exact nonempty identifiers')


def _same(actual, expected):
    if type(actual) is not type(expected):
        return False
    if type(expected) is tuple:
        return len(actual) == len(expected) and all(_same(a, b) for a, b in zip(actual, expected))
    if is_dataclass(expected):
        return all(_same(getattr(actual, item.name), getattr(expected, item.name)) for item in fields(expected))
    return actual == expected


def _validate_instance(instance):
    if type(instance) is not OngoingSpellInstance:
        raise TypeError('ongoing spell requires its exact typed instance')
    _id(instance.id)
    _id(instance.battle_id)
    if type(instance.preflight) is not SpellTargetPreflightRequest or type(instance.execution) is not SpellCastExecutionResult:
        raise TypeError('ongoing spell requires its full actual preflight and cast execution')
    source = instance.preflight
    if not _same(source, replace(source)):
        raise ValueError('ongoing spell preflight must retain canonical source tuples')
    replace(source.source)
    replace(source.definition)
    if type(source.definition.duration) is not SpellDuration or source.definition.duration is SpellDuration.INSTANT:
        raise ValueError('only a non-Instant spell can create an ongoing instance')
    for target in source.affected_targets:
        if not _same(target, replace(target)):
            raise ValueError('ongoing spell target changed its source')
        for modifier in target.potency_modifiers:
            replace(modifier)
    from towr.rules.spell_target_preflight import resolve_spell_target_preflight
    from towr.rules.spell_cast_execution import resolve_spell_cast_targets
    prepared = resolve_spell_target_preflight(source)
    if prepared.execution_request is None:
        raise ValueError('an unavailable spell cannot create an ongoing instance')
    if not _same(resolve_spell_cast_targets(prepared.execution_request), instance.execution):
        raise ValueError('ongoing spell cast execution is not canonical for its complete source')
    if instance.bound_object is not None:
        if type(instance.bound_object) is not BoundSpellObjectReference:
            raise TypeError('bound spells require a typed physical object reference')
        replace(instance.bound_object)


def _validate_magic(receipt, purpose):
    if type(receipt) is not MagicWillpowerTestResult:
        raise TypeError('dispelling requires actual magical Willpower receipts')
    if not _same(receipt, replace(receipt)) or receipt.source.purpose is not purpose:
        raise ValueError('dispelling changed a magical receipt or its actual purpose')


def _attempt_ids(source):
    ids = [source.id, source.dispelling.source.id, source.dispelling.source.test.id]
    if source.maintaining is not None:
        ids.extend((source.maintaining.source.id, source.maintaining.source.test.id))
    return tuple(ids)


def _validate_request(source, *, history=True):
    if type(source) is not OngoingDispelRequest:
        raise TypeError('ongoing dispel requires its complete typed source')
    _id(source.id)
    _validate_instance(source.instance)
    if type(source.lifetime) is not OngoingSpellLifetimeSnapshot:
        raise TypeError('ongoing dispel requires an explicit lifetime snapshot')
    replace(source.lifetime)
    if (source.lifetime.instance_id != source.instance.id or source.lifetime.battle_id != source.instance.battle_id
            or source.lifetime.status is not OngoingSpellStatus.ACTIVE):
        raise ValueError('an expired, ended or foreign spell cannot receive dispel attempts')
    _validate_magic(source.dispelling, MagicWillpowerPurpose.DISPELLING)
    if type(source.caster_in_long_range) is not bool:
        raise TypeError('maintenance range requires an exact boolean')
    if type(source.tie_break) is not TieBreak or type(source.tie_break.winner) is not OpposedSide:
        raise TypeError('ongoing opposition requires its explicit book tie-break')
    replace(source.tie_break)
    if source.maintaining is not None:
        _validate_magic(source.maintaining, MagicWillpowerPurpose.MAINTAINING)
        if not source.caster_in_long_range or source.maintaining.source.actor_id != source.instance.caster_id:
            raise ValueError('only the original caster in Long Range can maintain this spell')
        if source.maintaining.source.actor_id == source.dispelling.source.actor_id:
            raise ValueError('a character cannot oppose their own dispel attempt')
    if type(source.round_state) is not CombatRoundState:
        raise TypeError('ongoing dispel requires its actual reserved action clock')
    replace(source.round_state)
    turn = source.round_state.active_turn
    if turn is None or turn.actor_id != source.dispelling.source.actor_id:
        raise ValueError('ongoing dispel requires the contributor\'s actual active turn')
    replace(turn)
    if type(source.slot_index) is not int or not 1 <= source.slot_index <= len(turn.action_slots):
        raise ValueError('ongoing dispel requires a reserved action slot')
    if type(source.actor_conditions) is not ConditionState:
        raise TypeError('ongoing dispel requires actual actor Conditions')
    replace(source.actor_conditions)
    if source.actor_conditions.has(Condition.DEFENCELESS):
        raise ValueError('Defenceless characters cannot perform dispel actions')
    for slot in turn.action_slots:
        replace(slot)
        replace(slot.declaration)
    slot = turn.action_slots[source.slot_index - 1]
    declaration = slot.declaration
    if (declaration.kind is not CombatActionKind.IMPROVISE
            or declaration.improvise_kind is not ImproviseKind.ABILITY
            or declaration.improvise_approach_id != DISPELLER_RULE_ID
            or declaration.improvise_produces_attack):
        raise ValueError('dispelling requires its actual non-attack Ability Improvise action')
    if slot.closed or any(not earlier.closed for earlier in turn.action_slots[:source.slot_index - 1]):
        raise ValueError('dispel action is already executed or skips an earlier reserved action')
    if type(source.previous_attempts) is not tuple:
        raise TypeError('dispel history must remain a canonical tuple')
    if len(set(_attempt_ids(source))) != len(_attempt_ids(source)):
        raise ValueError('dispel source and Test identifiers must be unique')
    if not history:
        return
    ids = set(_attempt_ids(source))
    used_slots = set()
    for index, previous in enumerate(source.previous_attempts):
        if type(previous) is not OngoingDispelResult or type(previous.source) is not OngoingDispelRequest:
            raise TypeError('dispel history requires complete typed results')
        old = previous.source
        if old.previous_attempts != source.previous_attempts[:index] or old.instance != source.instance:
            raise ValueError('dispel history changed its complete prefix or spell instance')
        _validate_request(old, history=False)
        if any(not _same(getattr(previous, name), value) for name, value in _derive(old).items()):
            raise ValueError('dispel history contains a forged result')
        if previous.progress.completed:
            raise ValueError('completed dispelling cannot receive additional actions')
        if old.round_state.round_number > source.round_state.round_number:
            raise ValueError('dispel history contains a future action')
        if index and old.round_state.round_number < source.previous_attempts[index - 1].source.round_state.round_number:
            raise ValueError('dispel history is not chronological')
        old_ids = _attempt_ids(old)
        if ids.intersection(old_ids):
            raise ValueError('dispel action or Test was already consumed')
        ids.update(old_ids)
        old_slot = (old.dispelling.source.actor_id, old.round_state.round_number, old.slot_index)
        if old_slot in used_slots:
            raise ValueError('dispel history reused an action slot')
        used_slots.add(old_slot)
    current_slot = (source.dispelling.source.actor_id, source.round_state.round_number, source.slot_index)
    if current_slot in used_slots:
        raise ValueError('this dispel action slot was already consumed')


def _derive(source):
    from towr.domain.exacting_test_models import (
        ExactingTestContributionRequest, ExactingOpposedTestContributionRequest,
    )
    from towr.domain.magic_willpower_models import guarded_magic_willpower_test
    from towr.domain.test_models import OpposedTestRequest
    from towr.rules.exacting_test_resolution import (
        complete_exacting_test_contribution, apply_exacting_opposed_test_contribution,
    )
    from towr.rules.opposed_test import complete_opposed_test
    progress = (source.previous_attempts[-1].progress if source.previous_attempts else
        ExactingTestProgress(source.instance.id + ':dispel-progress', source.instance.casting_value))
    guarded = guarded_magic_willpower_test(source.dispelling.source)
    if source.maintaining is None:
        exacting = complete_exacting_test_contribution(ExactingTestContributionRequest(
            source.id + ':contribution', progress, source.dispelling.source.actor_id, guarded),
            source.dispelling.test)
    else:
        opposed = OpposedTestRequest(source.id + ':opposed', guarded,
            guarded_magic_willpower_test(source.maintaining.source), source.tie_break)
        actual = complete_opposed_test(opposed, source.dispelling.test, source.maintaining.test)
        exacting = apply_exacting_opposed_test_contribution(ExactingOpposedTestContributionRequest(
            source.id + ':contribution', progress, source.dispelling.source.actor_id,
            OpposedSide.INITIATOR, opposed, actual))
    turn = source.round_state.active_turn
    slot = turn.action_slots[source.slot_index - 1]
    action = ActionExecutionReceipt(source.id, DISPELLER_RULE_ID, source.id,
        exacting.request_id, turn.actor_id, source.round_state.round_number, slot.index, slot.declaration)
    slots = tuple(replace(item, execution=action) if item.index == source.slot_index else item
        for item in turn.action_slots)
    updated_round = replace(source.round_state, active_turn=replace(turn, action_slots=slots))
    awaiting = exacting.progress.completed and source.instance.bound_object is not None
    end_request = None
    if exacting.progress.completed and not awaiting:
        end_request = OngoingSpellDispelEndRequest(source.id + ':spell-end', source.instance,
            source.id, source.instance.effect_ids)
    return dict(exacting=exacting, progress=exacting.progress, action=action,
        round_state=updated_round, end_request=end_request, awaiting_object_destruction=awaiting)

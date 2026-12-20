"""C27 lifetime receipts: future own-turn ends and retained departed slots.

Actual turn/round boundaries retain both their source and canonical K1 result.
The native owner supplies its declared activation order and explicit battle-end
fact. No action or turn is fabricated for an absent/excluded caster.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass, replace

from towr.domain.action_execution_models import (
    CastingActionPostTestResult, CastingActionMiscastPreparationResult,
)
from towr.domain.magic_models import CastingAbandonmentResult, SpellCastRequest, SpellDuration
from towr.domain.miscast_effect_models import MiscastSpellRecastApplicationRequest
from towr.domain.ongoing_spell_models import (
    OngoingSpellInstance, OngoingSpellLifetimeSnapshot, OngoingSpellStatus,
)
from towr.domain.turn_models import (
    CombatRoundState, CombatTurnEndRequest, CombatTurnEndResult,
    CombatRoundAdvanceRequest, CombatRoundAdvanceResult,
)


@dataclass(frozen=True, slots=True)
class MiscastSpellLifetimeSource:
    application: MiscastSpellRecastApplicationRequest
    clock: CombatRoundState

    def __post_init__(self):
        if type(self.application) is not MiscastSpellRecastApplicationRequest:
            raise TypeError('a repeat lifetime requires the actual Spell Recast application')
        replace(self.application)
        _validate_clock(self.clock)

    def spell_source(self, definition):
        source = self.application
        return SpellCastRequest(source.resolution_id, source.caster_id, source.spell_rule_id,
            definition.lore_id, definition.casting_value, source.potency, source.rule_id)


@dataclass(frozen=True, slots=True)
class AbandonedCastingLifetimeSource:
    abandonment: CastingAbandonmentResult
    clock: CombatRoundState

    def __post_init__(self):
        if type(self.abandonment) is not CastingAbandonmentResult or self.abandonment.preparation is None:
            raise TypeError('abandonment lifetime requires its actual prepared Miscast')
        replace(self.abandonment)
        _validate_clock(self.clock)
        if self.clock.active_turn is None or self.clock.active_turn.actor_id != self.abandonment.caster_id:
            raise ValueError('abandonment lifetime requires its actual active caster')


@dataclass(frozen=True, slots=True)
class OngoingSpellLifetimeOrigin:
    instance: OngoingSpellInstance
    casting_action: CastingActionPostTestResult | CastingActionMiscastPreparationResult | MiscastSpellLifetimeSource | AbandonedCastingLifetimeSource
    activation_order: tuple[str, ...]

    def __post_init__(self):
        _validate_origin(self)

    @property
    def execution(self):
        if type(self.casting_action) in (MiscastSpellLifetimeSource, AbandonedCastingLifetimeSource):
            return None
        return (self.casting_action.execution if type(self.casting_action) is CastingActionPostTestResult
            else self.casting_action.post_test.execution)

    @property
    def creation_clock(self):
        if type(self.casting_action) in (MiscastSpellLifetimeSource, AbandonedCastingLifetimeSource):
            return self.casting_action.clock
        return self.execution.state

    @property
    def creation_round(self):
        return self.creation_clock.round_number


@dataclass(frozen=True, slots=True)
class OngoingSpellTurnEndEvidence:
    id: str
    battle_id: str
    source: CombatTurnEndRequest
    result: CombatTurnEndResult
    activation_order: tuple[str, ...]

    def __post_init__(self):
        _validate_turn_end(self)


@dataclass(frozen=True, slots=True)
class OngoingSpellRoundAdvanceEvidence:
    id: str
    battle_id: str
    source: CombatRoundAdvanceRequest
    result: CombatRoundAdvanceResult

    def __post_init__(self):
        _validate_round_advance(self)


@dataclass(frozen=True, slots=True)
class OngoingSpellFormerSlotEvidence:
    """The retained slot was reached through an actual other boundary."""
    id: str
    battle_id: str
    boundary: OngoingSpellTurnEndEvidence | OngoingSpellRoundAdvanceEvidence

    def __post_init__(self):
        _id(self.id)
        _id(self.battle_id)
        if type(self.boundary) not in (OngoingSpellTurnEndEvidence, OngoingSpellRoundAdvanceEvidence):
            raise TypeError('former slots require an actual typed turn-end or round-advance boundary')
        replace(self.boundary)
        if self.boundary.battle_id != self.battle_id:
            raise ValueError('former slot boundary belongs to another battle')


@dataclass(frozen=True, slots=True)
class OngoingSpellBattleEndEvidence:
    """An explicit native/GM terminal declaration, not inferred from round end.

    The native owner authenticates source_result_id and reason_id against its
    terminal result; there is no universal battle-result owner in pure K1.
    """
    id: str
    battle_id: str
    source_result_id: str
    reason_id: str
    round_state: CombatRoundState

    def __post_init__(self):
        for value in (self.id, self.battle_id, self.source_result_id, self.reason_id):
            _id(value)
        _validate_clock(self.round_state)


OngoingSpellLifetimeEvent = OngoingSpellTurnEndEvidence | OngoingSpellFormerSlotEvidence | OngoingSpellBattleEndEvidence


@dataclass(frozen=True, slots=True)
class OngoingSpellLifetimeRequest:
    id: str
    origin: OngoingSpellLifetimeOrigin
    events: tuple[OngoingSpellLifetimeEvent, ...] = ()

    def __post_init__(self):
        _validate_request(self)


@dataclass(frozen=True, slots=True)
class OngoingSpellExpirationRequest:
    """One canonical full-history boundary's previously unexpired effects."""
    source: OngoingSpellLifetimeRequest
    boundary_index: int
    ended_reason_id: str = field(init=False)
    effect_ids: tuple[str, ...] = field(init=False)

    def __post_init__(self):
        _validate_request(self.source)
        if type(self.boundary_index) is not int or not 0 <= self.boundary_index < len(self.source.events):
            raise ValueError('expiration requires an exact boundary index in its complete source history')
        _, specs = _lifetime_projection(self.source)
        matching = tuple((reason, ids) for index, reason, ids in specs if index == self.boundary_index)
        if len(matching) != 1:
            raise ValueError('this lifetime boundary does not newly expire any actual effects')
        reason, ids = matching[0]
        object.__setattr__(self, 'effect_ids', ids)
        object.__setattr__(self, 'ended_reason_id', reason)

    @property
    def origin(self):
        return self.source.origin

    @property
    def boundary(self):
        return self.source.events[self.boundary_index]

    @property
    def lifetime_source_id(self):
        return self.source.id

    @property
    def id(self):
        boundary = self.boundary
        if type(boundary) is OngoingSpellBattleEndEvidence:
            actual_source_id = boundary.source_result_id
        elif type(boundary) is OngoingSpellFormerSlotEvidence:
            actual_source_id = boundary.boundary.source.id
        else:
            actual_source_id = boundary.source.id
        return self.instance.id + ':expiration:' + actual_source_id

    @property
    def instance(self):
        return self.origin.instance


@dataclass(frozen=True, slots=True)
class OngoingSpellLifetimeResult:
    source: OngoingSpellLifetimeRequest
    future_turn_ends: int = field(init=False)
    last_slot_round: int = field(init=False)
    retained_activation_order: tuple[str, ...] = field(init=False)
    snapshot: OngoingSpellLifetimeSnapshot = field(init=False)
    effect_deadlines: tuple[tuple[str, int], ...] = field(init=False)
    active_effect_ids: tuple[str, ...] = field(init=False)
    expired_effect_ids: tuple[str, ...] = field(init=False)
    effect_expirations: tuple[OngoingSpellExpirationRequest, ...] = field(init=False)
    expiration: OngoingSpellExpirationRequest | None = field(init=False)

    def __post_init__(self):
        _validate_request(self.source)
        for name, value in _derive(self.source).items():
            object.__setattr__(self, name, value)


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('lifetime evidence requires exact nonempty identifiers')


def _same(actual, expected):
    if type(actual) is not type(expected):
        return False
    if type(expected) is tuple:
        return len(actual) == len(expected) and all(_same(a, b) for a, b in zip(actual, expected))
    if is_dataclass(expected):
        return all(_same(getattr(actual, item.name), getattr(expected, item.name)) for item in fields(expected))
    return actual == expected


def _validate_clock(clock):
    if type(clock) is not CombatRoundState or not _same(clock, replace(clock)):
        raise TypeError('lifetime needs its exact canonical combat clock')
    if clock.active_turn is not None:
        if not _same(clock.active_turn, replace(clock.active_turn)):
            raise ValueError('lifetime changed its actual active turn')
        for slot in clock.active_turn.action_slots:
            if not _same(slot, replace(slot)):
                raise ValueError('lifetime changed an actual action slot')


def _validate_order(order, clock):
    if type(order) is not tuple or any(type(actor) is not str or not actor.strip() for actor in order):
        raise TypeError('lifetime requires an explicit canonical activation order')
    if len(set(order)) != len(order) or set(order) != {actor.entity_id for actor in clock.participants}:
        raise ValueError('activation order must include every actual participant exactly once')
    priority = frozenset(clock.opening_priority_entity_ids)
    ordered = tuple(actor for opening in (True,False) for side in clock.side_order for actor in order
        if (actor in priority) is opening and clock.participant_for(actor).side is side)
    if ordered != order:
        raise ValueError('activation order must preserve the actual side order')
    eligible = tuple(actor for actor in order if actor not in clock.excluded_turn_entity_ids)
    completed = clock.completed_turn_entity_ids
    if eligible[:len(completed)] != completed:
        raise ValueError('activation order disagrees with the actual completed-turn prefix')
    if clock.active_turn is not None and (len(completed) == len(eligible)
            or eligible[len(completed)] != clock.active_turn.actor_id):
        raise ValueError('activation order disagrees with the actual active turn')


def _validate_origin(origin):
    if type(origin) is not OngoingSpellLifetimeOrigin or type(origin.instance) is not OngoingSpellInstance:
        raise TypeError('lifetime requires its full typed spell origin')
    replace(origin.instance)
    action = origin.casting_action
    if type(action) is MiscastSpellLifetimeSource:
        replace(action)
        preflight = origin.instance.preflight
        if not _same(action.spell_source(preflight.definition), preflight.source):
            raise ValueError('ongoing lifetime lost its actual Spell Recast application')
        _validate_order(origin.activation_order, action.clock)
        return
    if type(action) is AbandonedCastingLifetimeSource:
        replace(action)
        casts = tuple(row for row in action.abandonment.preparation.follow_ups if type(row) is SpellCastRequest)
        if len(casts) != 1 or not _same(casts[0], origin.instance.preflight.source):
            raise ValueError('ongoing lifetime lost its actual pre-Miscast release')
        _validate_order(origin.activation_order, action.clock)
        return
    if type(action) is CastingActionPostTestResult:
        replace(action)
        casts = () if action.decision is None else action.decision.follow_ups
    elif type(action) is CastingActionMiscastPreparationResult:
        replace(action)
        casts = action.preparation.follow_ups
    else:
        raise TypeError('lifetime origin requires its actual casting action outcome')
    matching = tuple(cast for cast in casts if type(cast) is SpellCastRequest
        and cast.resolution_id == origin.instance.preflight.source.resolution_id)
    if len(matching) != 1 or not _same(matching[0], origin.instance.preflight.source):
        raise ValueError('ongoing lifetime instance was not created by this actual Casting action')
    execution = origin.execution
    replace(execution)
    _validate_clock(execution.state)
    if execution.actor_id != origin.instance.caster_id or execution.state.active_turn is None:
        raise ValueError('lifetime origin must preserve the actual caster turn')
    _validate_order(origin.activation_order, execution.state)


def _validate_turn_end(evidence):
    _id(evidence.id)
    _id(evidence.battle_id)
    if type(evidence.source) is not CombatTurnEndRequest or type(evidence.result) is not CombatTurnEndResult:
        raise TypeError('turn-end lifetime evidence requires its full actual source and result')
    replace(evidence.source)
    _validate_clock(evidence.source.state)
    _validate_order(evidence.activation_order, evidence.source.state)
    from towr.rules.turn_resolution import end_combat_turn
    if not _same(end_combat_turn(evidence.source), evidence.result):
        raise ValueError('turn-end lifetime evidence changed its canonical source or result')


def _validate_round_advance(evidence):
    _id(evidence.id)
    _id(evidence.battle_id)
    if type(evidence.source) is not CombatRoundAdvanceRequest or type(evidence.result) is not CombatRoundAdvanceResult:
        raise TypeError('round boundary requires its full actual source and result')
    replace(evidence.source)
    _validate_clock(evidence.source.state)
    from towr.rules.turn_resolution import advance_combat_round
    if not _same(advance_combat_round(evidence.source), evidence.result):
        raise ValueError('round boundary changed its canonical source or result')


def _validate_request(source):
    if type(source) is not OngoingSpellLifetimeRequest:
        raise TypeError('lifetime requires its complete typed request')
    _id(source.id)
    _validate_origin(source.origin)
    if type(source.events) is not tuple:
        raise TypeError('lifetime history must remain a canonical tuple')
    used = set()
    for event in source.events:
        if type(event) not in (OngoingSpellTurnEndEvidence, OngoingSpellFormerSlotEvidence, OngoingSpellBattleEndEvidence):
            raise TypeError('lifetime cannot advance from booleans or untyped pseudo-evidence')
        replace(event)
        if event.battle_id != source.origin.instance.battle_id:
            raise ValueError('lifetime evidence belongs to another battle')
        identifiers = [event.id]
        if type(event) is OngoingSpellTurnEndEvidence:
            identifiers.append(event.source.id)
        elif type(event) is OngoingSpellFormerSlotEvidence:
            identifiers.extend((event.boundary.id, event.boundary.source.id))
        else:
            identifiers.append(event.source_result_id)
        if len(set(identifiers)) != len(identifiers) or used.intersection(identifiers):
            raise ValueError('lifetime boundary or source receipt was already consumed')
        used.update(identifiers)


def _former_slot_clock(event, caster, retained_order):
    boundary = event.boundary
    clock = boundary.result.state
    _validate_clock(clock)
    ids = {participant.entity_id for participant in clock.participants}
    if caster in ids and caster not in clock.excluded_turn_entity_ids:
        raise ValueError('a living available caster must use an actual own-turn end')
    if not ids <= set(retained_order):
        raise ValueError('new combat participants require a separately committed retained-slot order')
    if clock.active_turn is not None or caster in clock.completed_turn_entity_ids:
        raise ValueError('former slots cannot fabricate or replace an actual caster turn')
    eligible = tuple(actor for actor in retained_order
        if actor == caster or actor in ids and actor not in clock.excluded_turn_entity_ids)
    before = eligible[:eligible.index(caster)]
    after = eligible[eligible.index(caster) + 1:]
    if tuple(clock.completed_turn_entity_ids) != before or any(actor in clock.completed_turn_entity_ids for actor in after):
        raise ValueError('actual clock has not reached precisely the retained caster slot')
    if type(boundary) is OngoingSpellTurnEndEvidence:
        if not before or boundary.source.actor_id != before[-1]:
            raise ValueError('former slot must immediately follow its actual predecessor turn')
    elif before:
        raise ValueError('round-start former slot is only valid before any remaining predecessor')
    return clock


def _lifetime_projection(source):
    """Validate chronology and derive cleanup specs without creating receipts."""
    origin = source.origin
    instance = origin.instance
    count = 0
    last_round = origin.creation_round
    retained = origin.activation_order
    seen_rounds = set()
    expired_reason = None
    battle_ended = False
    deadlines = (tuple((effect.resolution_id, effect.potency) for effect in instance.execution.follow_ups)
        if instance.duration is SpellDuration.POTENCY_TURNS else ())
    expired_ids = set()
    specs = []
    if instance.duration is SpellDuration.POTENCY_TURNS and not deadlines:
        expired_reason = source.id + ':no-active-timed-effects'
    for event_index, event in enumerate(source.events):
        if expired_reason is not None or battle_ended:
            raise ValueError('an expired spell or ended battle cannot receive later lifetime events')
        if type(event) is OngoingSpellBattleEndEvidence:
            if event.round_state.round_number < last_round:
                raise ValueError('battle end cannot precede the latest lifetime slot')
            if instance.duration is SpellDuration.BATTLE:
                expired_reason = event.id + ':battle-ended'
                expired_ids.update(instance.effect_ids)
                if instance.effect_ids:
                    specs.append((event_index, expired_reason, instance.effect_ids))
            battle_ended = True
            continue
        if type(event) is OngoingSpellTurnEndEvidence:
            if event.source.actor_id != instance.caster_id:
                raise ValueError('only an actual own-turn end advances a present caster lifetime')
            clock = event.result.state
            retained = event.activation_order
        else:
            clock = _former_slot_clock(event, instance.caster_id, retained)
        number = clock.round_number
        if number == origin.creation_round:
            if type(event) is OngoingSpellFormerSlotEvidence:
                raise ValueError('the creation-round former slot is not a future lifetime turn')
            before_turn = event.source.state.active_turn
            creation_clock = origin.creation_clock
            creation_turn = creation_clock.active_turn
            if type(origin.casting_action) is MiscastSpellLifetimeSource:
                if not set(creation_clock.completed_turn_entity_ids).issubset(event.source.state.completed_turn_entity_ids):
                    raise ValueError('creation-turn ending cannot precede the actual Spell Recast')
            if creation_turn is not None and creation_turn.actor_id == before_turn.actor_id and (
                    event.source.state.completed_turn_entity_ids != creation_clock.completed_turn_entity_ids
                    or before_turn.action_slots[:len(creation_turn.action_slots)] != creation_turn.action_slots):
                raise ValueError('creation-turn ending must preserve its actual spell action prefix')
        if number in seen_rounds or number < origin.creation_round or number > last_round + 1 or number < last_round:
            raise ValueError('lifetime slots must be unique, chronological and consecutive by round')
        seen_rounds.add(number)
        if number > origin.creation_round:
            count += 1
        last_round = number
        if instance.duration is SpellDuration.POTENCY_TURNS:
            newly_expired = tuple(effect_id for effect_id, deadline in deadlines
                if deadline <= count and effect_id not in expired_ids)
            if newly_expired:
                specs.append((event_index, event.id + ':future-own-turns-elapsed', newly_expired))
                expired_ids.update(newly_expired)
            if len(expired_ids) == len(deadlines):
                expired_reason = event.id + ':future-own-turns-elapsed'
    snapshot = OngoingSpellLifetimeSnapshot(source.id + ':snapshot', instance.id, instance.battle_id,
        OngoingSpellStatus.EXPIRED if expired_reason is not None else OngoingSpellStatus.ACTIVE, expired_reason)
    projection = dict(future_turn_ends=count, last_slot_round=last_round, retained_activation_order=retained,
        snapshot=snapshot, effect_deadlines=deadlines,
        active_effect_ids=tuple(effect_id for effect_id in instance.effect_ids if effect_id not in expired_ids),
        expired_effect_ids=tuple(effect_id for effect_id in instance.effect_ids if effect_id in expired_ids))
    return projection, tuple(specs)


def _derive(source):
    projection, specs = _lifetime_projection(source)
    expirations = tuple(OngoingSpellExpirationRequest(source, index) for index, _, _ in specs)
    # Alias the final cleanup receipt instead of issuing a second all-effects
    # cleanup that could repeat the earlier target expirations.
    expiration = (expirations[-1] if projection['snapshot'].status is OngoingSpellStatus.EXPIRED
        and expirations else None)
    return dict(**projection, effect_expirations=expirations, expiration=expiration)

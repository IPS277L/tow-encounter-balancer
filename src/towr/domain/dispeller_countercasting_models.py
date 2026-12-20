"""Source-bound countercasting arithmetic (PG74/109–110; ADR-0141 C26/C28).

The native owner authorizes abilities and supplies its complete earlier-window
journal. This pure receipt neither rolls dice nor applies Miscast effects. A
reaction prefix can be extended without rerolling the original Casting Test;
the owner applies only new steps and must finish mandatory Miscasts before the
next reactor. C28 includes initial raw-nine overflow in the first opposed
exchange before emitting its one final caster Miscast request.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass, replace

from towr.domain.magic_models import (
    CastingTestRequest, CastingTestResult, MiscastPoolIncreaseRequest,
    MiscastPoolIncreaseSourceKind, MiscastPoolResolutionRequest,
    MiscastPoolResolutionResult, WizardMagicState,
)
from towr.domain.magic_willpower_models import (
    MagicWillpowerPurpose, MagicWillpowerTestResult,
)
from towr.domain.test_models import OpposedSide, TieBreak


DISPELLER_RULE_ID = 'RULE-TALENT-002:dispeller'


@dataclass(frozen=True, slots=True)
class DispellerCountercastingReaction:
    id: str
    willpower: MagicWillpowerTestResult
    caster_in_long_range: bool
    enemy_confirmed: bool
    tie_break: TieBreak

    def __post_init__(self):
        _validate_reaction(self)


@dataclass(frozen=True, slots=True)
class DispellerCountercastingRequest:
    id: str
    battle_id: str
    round_number: int
    casting_source: CastingTestRequest
    casting_result: CastingTestResult
    caster_wizard_level: int
    reactions: tuple[DispellerCountercastingReaction, ...] = ()
    previous_windows: tuple[DispellerCountercastingResult, ...] = ()

    def __post_init__(self):
        _validate_request(self)


@dataclass(frozen=True, slots=True)
class DispellerCountercastingStep:
    """Derived comparison; the Casting Test always remains the initiator."""
    reaction: DispellerCountercastingReaction
    previous_contribution: int
    reactor_successes: int
    contribution: int
    tie_break_applied: bool
    caster_increase: MiscastPoolIncreaseRequest | None
    caster_pool_resolution: MiscastPoolResolutionResult | None


@dataclass(frozen=True, slots=True)
class DispellerCountercastingResult:
    source: DispellerCountercastingRequest
    steps: tuple[DispellerCountercastingStep, ...] = field(init=False)
    contribution: int = field(init=False)
    state: WizardMagicState = field(init=False)
    # Raw-nine threshold observation; C28 can extend this first exchange's
    # caster pool before its one final mandatory Miscast is dispatched.
    casting_pool_resolution: MiscastPoolResolutionResult | None = field(init=False)
    caster_follow_ups: tuple[MiscastPoolIncreaseRequest, ...] = field(init=False)
    reactor_receipts: tuple[MagicWillpowerTestResult, ...] = field(init=False)
    used_actor_rounds: tuple[tuple[str, int], ...] = field(init=False)

    def __post_init__(self):
        if type(self.source) is not DispellerCountercastingRequest:
            raise TypeError('countercasting requires its exact source')
        _validate_request(self.source)
        for name, value in _derive(self.source).items():
            object.__setattr__(self, name, value)

    @property
    def raw_potency(self) -> int:
        return self.source.casting_result.latest_roll_successes

    @property
    def pending_miscasts(self):
        """Final caster request, then reactor requests, without effect/cleanup.

        Intermediate raw-nine and comparison receipts can both observe the
        same overflow. They describe one Miscast of the complete final pool,
        never two separate table rolls for that caster in the same exchange.
        """
        pending = []
        caster_pool = self.casting_pool_resolution
        for step in self.steps:
            if step.caster_pool_resolution is not None:
                caster_pool = step.caster_pool_resolution
        if caster_pool is not None and caster_pool.roll_request is not None:
            pending.append(caster_pool.roll_request)
        for step in self.steps:
            if step.reaction.willpower.roll_request is not None:
                pending.append(step.reaction.willpower.roll_request)
        return tuple(pending)

    @property
    def applied_rule_ids(self):
        return tuple(dict.fromkeys((DISPELLER_RULE_ID,
            *self.source.casting_result.applied_rule_ids,
            *(rule for step in self.steps for rule in step.reaction.willpower.applied_rule_ids),
            *(step.reaction.tie_break.rule_id for step in self.steps if step.tie_break_applied))))


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('countercasting requires exact nonempty identifiers')


def _same(actual, expected):
    """Canonical cache equality must not accept bool counters as integers."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, tuple):
        return len(actual) == len(expected) and all(_same(a, b) for a, b in zip(actual, expected))
    if is_dataclass(expected):
        return all(_same(getattr(actual, item.name), getattr(expected, item.name))
            for item in fields(expected))
    return actual == expected


def _validate_reaction(reaction):
    if type(reaction) is not DispellerCountercastingReaction:
        raise TypeError('countercasting requires typed reactions')
    _identifier(reaction.id)
    if type(reaction.caster_in_long_range) is not bool or type(reaction.enemy_confirmed) is not bool:
        raise TypeError('countercasting gates require exact booleans')
    if not reaction.caster_in_long_range or not reaction.enemy_confirmed:
        raise ValueError('an unavailable reaction cannot contain an already performed Test')
    if type(reaction.tie_break) is not TieBreak or type(reaction.tie_break.winner) is not OpposedSide:
        raise TypeError('countercasting requires its explicit book tie-break')
    replace(reaction.tie_break)
    if type(reaction.willpower) is not MagicWillpowerTestResult:
        raise TypeError('countercasting requires an actual magical Willpower receipt')
    if not _same(replace(reaction.willpower), reaction.willpower):
        raise ValueError('countercasting changed its recorded magical Willpower receipt')
    if reaction.willpower.source.purpose is not MagicWillpowerPurpose.COUNTERCASTING:
        raise ValueError('countercasting cannot reuse a different magical Willpower purpose')


def _validate_casting(source):
    if type(source.casting_source) is not CastingTestRequest or type(source.casting_result) is not CastingTestResult:
        raise TypeError('countercasting requires the full actual Casting source and result')
    request, result = source.casting_source, source.casting_result
    for value in (request.id, request.caster_id, request.lore_id, request.rule_id):
        _identifier(value)
    replace(request)
    if type(request.state) is not WizardMagicState:
        raise TypeError('Casting requires its exact initial magic state')
    replace(request.state)
    if any(type(getattr(result, name)) is not int for name in
            ('previous_casting_successes', 'latest_roll_successes', 'miscast_dice_added', 'mixing_winds_dice', 'wyrdstone_successes')):
        raise TypeError('Casting result counters must remain exact integers')
    if type(result.follow_ups) is not tuple or type(result.applied_rule_ids) is not tuple:
        raise TypeError('Casting result sources must remain canonical tuples')
    if type(result.state) is not WizardMagicState:
        raise TypeError('Casting result requires its exact magic state')
    replace(result.state)
    if type(source.caster_wizard_level) is not int or not 0 <= source.caster_wizard_level <= 4:
        raise ValueError('countercasting requires an exact Wizard Level from zero to four')
    if request.state.miscast_dice > source.caster_wizard_level:
        raise ValueError('Casting cannot begin with an unresolved Miscast')
    from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
    from towr.domain.talent_test_source import validate_completed_talent_test
    from towr.rules.casting_test_resolution import _complete_casting_test
    guarded = replace(request.test, reroll_locks=(*request.test.reroll_locks, rule_of_nine_reroll_lock()))
    validate_completed_talent_test(guarded, result.test)
    if not _same(_complete_casting_test(request, result.test), result):
        raise ValueError('countercasting changed its actual Casting result or source')


def _window_ids(source):
    ids = [source.id, source.casting_source.id, source.casting_source.test.id]
    for reaction in source.reactions:
        ids.extend((reaction.id, reaction.willpower.source.id, reaction.willpower.source.test.id))
    return tuple(ids)


def _validate_request(source, *, history=True):
    if type(source) is not DispellerCountercastingRequest:
        raise TypeError('countercasting requires its typed source')
    for value in (source.id, source.battle_id):
        _identifier(value)
    if type(source.round_number) is not int or source.round_number < 1:
        raise ValueError('countercasting requires a positive exact round number')
    if type(source.reactions) is not tuple or type(source.previous_windows) is not tuple:
        raise TypeError('countercasting histories and reactions must remain canonical tuples')
    _validate_casting(source)
    actors = set()
    for reaction in source.reactions:
        _validate_reaction(reaction)
        actor = reaction.willpower.source.actor_id
        if actor == source.casting_source.caster_id:
            raise ValueError('a caster cannot countercast their own Casting Test')
        if actor in actors:
            raise ValueError('a reactor can countercast only once per round')
        actors.add(actor)
    if len(set(_window_ids(source))) != len(_window_ids(source)):
        raise ValueError('countercasting source identifiers must be unique')
    if not history:
        return
    ids = set(_window_ids(source))
    used = set()
    for index, previous in enumerate(source.previous_windows):
        if type(previous) is not DispellerCountercastingResult or type(previous.source) is not DispellerCountercastingRequest:
            raise TypeError('earlier windows require complete typed results')
        old = previous.source
        if old.previous_windows != source.previous_windows[:index]:
            raise ValueError('earlier countercasting windows must preserve their full exact prefix')
        if old.battle_id != source.battle_id or old.round_number > source.round_number:
            raise ValueError('countercasting cannot reuse a foreign or future window')
        if index and old.round_number < source.previous_windows[index - 1].source.round_number:
            raise ValueError('countercasting history is not chronological')
        _validate_request(old, history=False)
        expected = _derive(old)
        if any(not _same(getattr(previous, name), value) for name, value in expected.items()):
            raise ValueError('earlier countercasting result was forged')
        old_ids = _window_ids(old)
        if ids.intersection(old_ids):
            raise ValueError('countercasting cannot replay a source or Casting window')
        ids.update(old_ids)
        for actor, round_number in previous.used_actor_rounds:
            if (actor, round_number) in used:
                raise ValueError('earlier windows reused a countercaster in the same round')
            used.add((actor, round_number))
            if round_number == source.round_number and actor in actors:
                raise ValueError('a reactor already countercast during this round')


@dataclass(frozen=True, slots=True)
class DispellerCountercastingProjection(DispellerCountercastingResult):
    """Arithmetic only; the native owner authenticates reactor Miscast cleanup.

    Unlike the batch result this does not assert that reactions may be rolled
    consecutively. Original reactor receipts (including overflow) stay intact.
    A caster overflow still ends this Casting attempt before another reaction.
    """

    def __post_init__(self):
        if type(self.source) is not DispellerCountercastingRequest:
            raise TypeError('countercasting projection requires its full source')
        _validate_request(self.source)
        for name, value in _derive(self.source, native_arithmetic=True).items():
            object.__setattr__(self, name, value)


def _derive(source, *, native_arithmetic=False):
    from towr.rules.miscast_pool_resolution import resolve_miscast_pool_increase
    casting = source.casting_result
    state = casting.state
    caster_follow_ups = list(casting.follow_ups)
    casting_pool = None
    if casting.follow_ups:
        casting_pool = resolve_miscast_pool_increase(MiscastPoolResolutionRequest(
            source.id + ':casting-pool', casting.follow_ups[0], state, source.caster_wizard_level))
        state = casting_pool.state
    pending = casting_pool is not None and casting_pool.roll_request is not None
    remaining = casting.latest_roll_successes
    steps = []
    for index, reaction in enumerate(source.reactions):
        # C28 completes the first actual opposed exchange before dispatching
        # an overflow from that Casting roll. Later reactors still require a
        # real completed Miscast continuation, which this pure receipt lacks.
        if pending and index > 0:
            raise ValueError('a mandatory Miscast must finish before another countercaster rolls')
        before = remaining
        successes = reaction.willpower.test.effective_successes
        tied = before == successes and before > 0
        if tied:
            remaining = 1 if reaction.tie_break.winner is OpposedSide.INITIATOR else 0
        else:
            remaining = max(0, before - successes)
        increase = pool = None
        if successes > before:
            increase = MiscastPoolIncreaseRequest(reaction.id + ':overwhelmed',
                source.casting_source.caster_id, 1, MiscastPoolIncreaseSourceKind.TEST,
                reaction.willpower.source.test.id, DISPELLER_RULE_ID)
            if index == 0 and casting_pool is not None and casting_pool.roll_request is not None:
                # Complete the one C28 exchange atomically from its safe input.
                # Its full source retains the raw-nine and comparison increases
                # separately; this aggregate names that actual opposed exchange
                # rather than pretending the first pending Miscast was cleared.
                exchange_id = source.id + ':first-opposed-exchange'
                aggregate = MiscastPoolIncreaseRequest(exchange_id + ':increase',
                    source.casting_source.caster_id,
                    casting.follow_ups[0].amount + increase.amount,
                    MiscastPoolIncreaseSourceKind.TEST, exchange_id, DISPELLER_RULE_ID)
                pool_source, pool_state = aggregate, casting.state
            else:
                pool_source, pool_state = increase, state
            pool = resolve_miscast_pool_increase(MiscastPoolResolutionRequest(
                reaction.id + ':caster-pool', pool_source, pool_state, source.caster_wizard_level))
            state = pool.state
            caster_follow_ups.append(increase)
        pending = (state.miscast_dice > source.caster_wizard_level
            or (not native_arithmetic and reaction.willpower.roll_request is not None))
        steps.append(DispellerCountercastingStep(reaction, before, successes, remaining, tied, increase, pool))
    state = replace(state, casting_successes=source.casting_source.state.casting_successes + remaining,
        latest_casting_roll_successes=casting.latest_roll_successes)
    return dict(steps=tuple(steps), contribution=remaining, state=state,
        casting_pool_resolution=casting_pool, caster_follow_ups=tuple(caster_follow_ups),
        reactor_receipts=tuple(reaction.willpower for reaction in source.reactions),
        used_actor_rounds=tuple((reaction.willpower.source.actor_id, source.round_number)
            for reaction in source.reactions))

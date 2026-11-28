"""An actual timed Wound-effect expiry does not heal a mortal cause."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING
from towr.domain.condition_models import Condition
from towr.domain.critical_injury_models import CriticalInjuryTestResult
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.turn_models import CombatTurnEndRequest,CombatTurnEndResult,CombatRoundState,CombatTurnState
from towr.domain.wound_expiry_models import (
    WoundEffectExpiryResult,resolve_wound_effect_expiry,_exact,_readmit_children,
    TimedWoundCondition,expired_wound_body,
)

if TYPE_CHECKING:
    from towr.domain.faith_morr_death_models import MorrTerminalWoundApplication


@dataclass(frozen=True,slots=True)
class MorrWoundEffectExpiry:
    result:WoundEffectExpiryResult

    def __post_init__(self):
        if type(self.result) is not WoundEffectExpiryResult:
            raise TypeError('Morr expiry requires its complete typed ordinary turn-end expiry result')
        canonical=resolve_wound_effect_expiry(self.result.source)
        if replace(self.result)!=self.result or canonical!=self.result:
            raise ValueError('Morr expiry changed its canonical body transition')
        _exact(self.result,canonical)
        if not self.result.expired_sources:
            raise ValueError('Morr expiry requires an actual due Wound effect')

    @property
    def target_id(self):return self.result.source.target_id

    @property
    def previous_state(self):return self.result.source.injury

    @property
    def state(self):return self.result.state

    @property
    def source_id(self):return self.result.source.id


@dataclass(frozen=True,slots=True)
class _TerminalExpiryBody:
    actor_id:str
    injury:CharacterInjuryState
    terminal_body:tuple[MorrTerminalWoundApplication,...]


@dataclass(frozen=True,slots=True)
class MorrActionlessWoundExpiry:
    """Due Wound effects at a genuinely actionless incapacity turn end.

    The accepted anatomy authorizes an empty turn, not an invented ordinary
    action or Defenceless Condition. Mortality and native owners bind the
    complete sources to their chronological prefixes.
    """
    target_id:str
    previous_state:CharacterInjuryState
    terminal_wounds:tuple[MorrTerminalWoundApplication,...]
    timed_sources:tuple[TimedWoundCondition,...]
    closing_turn:CombatTurnEndRequest
    turn_end:CombatTurnEndResult
    independent_conditions:frozenset[Condition]=frozenset()
    critical_result:CriticalInjuryTestResult|None=field(default=None,kw_only=True)
    state:CharacterInjuryState=field(init=False)
    expired_sources:tuple[TimedWoundCondition,...]=field(init=False)
    remaining_sources:tuple[TimedWoundCondition,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury,MorrCriticalTest
        from towr.domain.pc_terminal_body_models import validate_terminal_body,terminal_body_allows_actions
        if type(self.target_id) is not str or not self.target_id.strip():
            raise TypeError('terminal expiry retains its actual nonempty target identifier')
        if type(self.previous_state) is not CharacterInjuryState:
            raise TypeError('terminal expiry requires its actual Character body')
        _injury(self.previous_state)
        _readmit_children(self.previous_state)
        if type(self.previous_state.dead) is not bool:
            raise TypeError('terminal expiry retains its exact current mortality flag')
        reason_body=self.previous_state
        if self.critical_result is not None:
            if type(self.critical_result) is not CriticalInjuryTestResult:
                raise TypeError('terminal expiry requires its exact intervening Critical Endurance result')
            _readmit_children(self.critical_result)
            actual=MorrCriticalTest(self.critical_result)
            expected_body=(replace(actual.state,dead=False)
                if actual.state.dead and self.previous_state.dead is False else actual.state)
            if actual.target_id!=self.target_id or self.previous_state!=expected_body:
                raise ValueError('terminal expiry lost its actual preceding Critical Endurance body')
            _exact(self.previous_state,expected_body)
            # Incapacity selected the empty turn before its mandatory Critical
            # Test. A first failed Test can add Defenceless during end phase;
            # this does not rewrite the already witnessed reason for no action.
            reason_body=actual.previous_state
        if type(self.terminal_wounds) is not tuple:
            raise TypeError('actionless expiry requires its actual immutable terminal application bank')
        body=_TerminalExpiryBody(self.target_id,self.previous_state,self.terminal_wounds)
        validate_terminal_body(body)
        _readmit_children(self.terminal_wounds)
        if (not reason_body.conditions.has(Condition.DEFENCELESS)
                and (not self.terminal_wounds or terminal_body_allows_actions(body))):
            raise ValueError('actionless expiry requires actual Defenceless or prohibiting terminal anatomy')
        if type(self.closing_turn) is not CombatTurnEndRequest or type(self.turn_end) is not CombatTurnEndResult:
            raise TypeError('terminal expiry retains its actual closing request and actionless result')
        _readmit_children(self.closing_turn)
        _readmit_children(self.turn_end)
        clock=self.closing_turn.state
        if type(clock) is not CombatRoundState or type(clock.active_turn) is not CombatTurnState:
            raise TypeError('terminal expiry requires its actual active typed combat clock')
        _exact(clock,replace(clock))
        turn=clock.active_turn
        if self.closing_turn.actor_id!=self.target_id or turn.actor_id!=self.target_id or turn.action_slots:
            raise ValueError('terminal expiry closes only its actual owner actionless turn')
        after=replace(clock,active_turn=None,completed_turn_entity_ids=(*clock.completed_turn_entity_ids,self.target_id))
        reason=('RULE-HEALTH-008:defenceless-turn' if reason_body.conditions.has(Condition.DEFENCELESS)
            else 'RULE-FAITH-003:terminal-incapacity-turn')
        expected=CombatTurnEndResult(self.closing_turn.id,after,turn,after.next_side,after.round_complete,
            ('RULE-COMBAT-001:rounds-sides-turns',reason))
        if self.turn_end!=expected:
            raise ValueError('terminal expiry changed its actual empty turn, clock or incapacity source')
        _exact(self.turn_end,expected)
        if type(self.timed_sources) is not tuple or any(type(row) is not TimedWoundCondition for row in self.timed_sources):
            raise TypeError('terminal expiry retains its complete immutable timed source bank')
        effects=[]
        for row in self.timed_sources:
            _readmit_children(row)
            if row.effect not in self.previous_state.active_wound_effects or row.effect in effects:
                raise ValueError('terminal expiry lost or duplicated an actual current Wound source')
            effects.append(row.effect)
            if row.deadline_round<clock.round_number:
                raise ValueError('terminal expiry cannot skip an earlier actual deadline')
        if (type(self.independent_conditions) is not frozenset
                or any(type(value) is not Condition for value in self.independent_conditions)):
            raise TypeError('terminal expiry retains exact independent Condition facts')
        due=tuple(row for row in self.timed_sources if row.deadline_round==clock.round_number)
        if not due:
            raise ValueError('terminal expiry requires an actual due Wound effect')
        object.__setattr__(self,'expired_sources',due)
        object.__setattr__(self,'remaining_sources',tuple(row for row in self.timed_sources if row not in due))
        object.__setattr__(self,'state',expired_wound_body(self.previous_state,
            tuple(row.effect for row in due),self.independent_conditions))

    @property
    def source_id(self):return self.closing_turn.id+':wound-expiry'

"""A real Shallya healing in the existing protected mortality chronology.

No death flag is undone. The complete successful-use history belongs to the
healing owner, while the mortality owner matches this actual previous body.
C38 physical restoration needs its separate accepted C41 GM recovery outcome.
"""
from dataclasses import dataclass,field,replace
from towr.domain.condition_models import Condition
from towr.domain.injury_models import WoundConditionEffect
from towr.domain.faith_terminal_wound_models import MorrTerminalPrayerRestoration

from towr.domain.faith_healing_prayer_models import (
    ShallyaTearsAttempt,ShallyaDeferredHealing,ShallyaHealingHistory,ShallyaTearsOutcome,
)


@dataclass(frozen=True,slots=True)
class MorrPrayerHealing:
    healing:ShallyaTearsAttempt|ShallyaDeferredHealing
    history:ShallyaHealingHistory
    restoration:MorrTerminalPrayerRestoration|None=field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.healing) not in (ShallyaTearsAttempt,ShallyaDeferredHealing) or replace(self.healing)!=self.healing:
            raise TypeError('protected Prayer healing retains its exact actual complete healing result')
        if type(self.history) is not ShallyaHealingHistory or replace(self.history)!=self.history:
            raise TypeError('protected Prayer healing retains its actual shared successful-use history')
        if not self.history.events or self.history.events[-1]!=self.healing:
            raise ValueError('protected healing must be the actual latest successful Prayer transition')
        if type(self.healing) is ShallyaTearsAttempt and self.healing.outcome is not ShallyaTearsOutcome.IMMEDIATE:
            raise ValueError('a promise of future healing has not yet healed a mortal cause')
        terminal=self.previous_state.wounds[self.wound_sequence-1].table_total>=24
        if terminal:
            if type(self.restoration) is not MorrTerminalPrayerRestoration or replace(self.restoration)!=self.restoration:
                raise TypeError('terminal Prayer healing requires its actual C38 restoration outcome')
            if self.restoration.healing!=self.healing:
                raise ValueError('restoration belongs to another actually completed healing')
        elif self.restoration is not None:
            raise ValueError('ordinary healing cannot invent a terminal restoration source')

    @property
    def attempt(self):return self.healing if type(self.healing) is ShallyaTearsAttempt else self.healing.attempt
    @property
    def target_id(self):return self.attempt.target_id
    @property
    def previous_state(self):return self.healing.before if type(self.healing) is ShallyaTearsAttempt else self.healing.current
    @property
    def state(self):
        body=self.healing.after
        if (self.restoration is not None and self.restoration.conscious
                and not self.restoration.original_facts.conscious
                and Condition.DEFENCELESS not in self.healing.independent_conditions
                and not any(type(row) is WoundConditionEffect and row.condition is Condition.DEFENCELESS
                    for row in body.active_wound_effects)):
            return replace(body,conditions=body.conditions.without_condition(Condition.DEFENCELESS))
        return body
    @property
    def wound_sequence(self):return self.attempt.wound_sequence
    @property
    def source_id(self):return self.attempt.source.activation.activation_action_id
    @property
    def battle_id(self):return self.attempt.source.activation.battle_id

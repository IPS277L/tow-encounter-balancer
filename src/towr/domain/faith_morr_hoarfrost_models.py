"""A real Hoarfrost Broken application changes Conditions, not mortality."""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition
from towr.domain.faith_chill_prayer_models import HoarfrostReaction
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState


@dataclass(frozen=True,slots=True)
class MorrHoarfrostCondition:
    reaction:HoarfrostReaction
    previous_state:CharacterInjuryState|ProfileInjuryState
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        if type(self.reaction) is not HoarfrostReaction or not _same(replace(self.reaction),self.reaction):
            raise TypeError('Hoarfrost Condition retains its actual inflicting Prayer, impact and target Test')
        if type(self.previous_state) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('Hoarfrost Condition retains its actual complete preceding body')
        replace(self.previous_state)
        if not self.reaction.source.conditions.conditions<=self.previous_state.conditions.conditions:
            raise ValueError('Hoarfrost Condition cannot erase actual preceding impact Conditions')
        application=self.reaction.broken_result
        conditions=self.previous_state.conditions
        if application is not None and not application.blocked:
            conditions=conditions.with_condition(Condition.BROKEN)
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))

    @property
    def target_id(self):return self.reaction.source.target_id
    @property
    def battle_id(self):return self.reaction.source.source.activation.battle_id
    @property
    def source_id(self):return self.reaction.source.impact_id+':hoarfrost-body'

"""Morr's protection retains an actual Enhancement Potion sunset transition."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.turn_models import CombatRoundAdvanceResult
    from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof


@dataclass(frozen=True, slots=True)
class MorrPotionSunset:
    source: PcMeleeState
    proof: CombatRoundAdvanceResult | PcSpellRoundAdvanceProof
    target_id: str
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState, validate_pc_melee_state_source
        from towr.domain.turn_models import CombatRoundAdvanceResult
        from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
        from towr.domain.pc_elemental_weather_models import EnvironmentMoment
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState or type(self.proof) not in (
                CombatRoundAdvanceResult, PcSpellRoundAdvanceProof):
            raise TypeError('Morr potion expiry requires its actual round advancement')
        validate_pc_melee_state_source(self.source)
        updates = _project_pc_step_updates(self.source, self.proof)
        scene = self.source.source.battlefield
        if scene is None or not any(row.moment is EnvironmentMoment.SUNSET
                and self.source.round_state.round_number < row.round_number <= updates['round_state'].round_number
                for row in scene.environment_boundaries):
            raise ValueError('Morr potion expiry requires an actual sunset')
        after = pc_actor_injury(MorrPhysicalView(self.source, updates), self.target_id)
        before = self.previous_state
        expected = replace(before, conditions=before.conditions.with_condition(Condition.BURDENED))
        if before == after or after != expected:
            raise ValueError('Morr potion expiry must restore an actual Burdened source')
        object.__setattr__(self, 'state', after)

    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source, self.target_id)

    @property
    def battle_id(self):
        return self.source.source.id

    @property
    def source_id(self):
        return f'{self.battle_id}:r{self.source.round_state.round_number}:potion-sunset:{self.target_id}'


"""Actual miraculous healing in Morr's chronological mortality ledger.

A Miracle can restore limbs where Shallya's Tears cannot. Its distinct
source never fabricates a Prayer, Wounds Table roll or resurrection.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.faith_terminal_wound_models import MorrTerminalWoundFacts,MorrTorsoOutcome,MorrTerminalPrayerRestoration

if TYPE_CHECKING:
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.faith_miracle_healing_models import MiracleHealingTransition


@dataclass(frozen=True,slots=True)
class MorrTerminalMiracleRestoration:
    original_facts:MorrTerminalWoundFacts
    healing:MiracleHealingTransition
    wound_sequence:int
    previous_restoration:MorrTerminalPrayerRestoration|MorrTerminalMiracleRestoration|None=field(default=None,kw_only=True)

    def __post_init__(self):
        from towr.domain.faith_miracle_healing_models import MiracleHealingTransition
        if (type(self.original_facts) is not MorrTerminalWoundFacts
                or not _same(self.original_facts,replace(self.original_facts))
                or type(self.healing) is not MiracleHealingTransition or not _same(self.healing,replace(self.healing))):
            raise TypeError('Miracle restoration retains actual anatomy and its complete canonical healing')
        if (type(self.wound_sequence) is not int or self.wound_sequence not in self.healing.spec.wound_sequences
                or self.healing.spec.target_id!=self.original_facts.target_id
                or not self.original_facts.matches_wound(self.healing.before.wounds[self.wound_sequence-1])
                or not self.healing.after.wounds[self.wound_sequence-1].healed
                or self.healing.spec.body_function is None):
            raise ValueError('Miracle restoration changed its actual terminal Wound or GM body function')
        if self.previous_restoration is not None:
            from towr.domain.faith_terminal_wound_models import MorrTerminalPrayerRestoration
            previous=self.previous_restoration
            if (type(previous) not in (MorrTerminalPrayerRestoration,MorrTerminalMiracleRestoration)
                    or not _same(previous,replace(previous)) or previous.original_facts!=self.original_facts
                    or previous.wound_sequence!=self.wound_sequence):
                raise ValueError('Miracle restoration changed the preceding actual anatomical recovery')
        source=self.original_facts if self.previous_restoration is None else self.previous_restoration
        actual={limb for sequence,limb in self.healing.limb_sources if sequence==self.wound_sequence}
        if actual!=set(source.severed_limbs):
            raise ValueError('terminal Miracle limb mapping differs from the actual preceding physical facts')

    @property
    def target_id(self):return self.original_facts.target_id
    @property
    def entry_id(self):return self.original_facts.entry_id
    @property
    def id(self):return self.healing.spec.id+':body:'+str(self.wound_sequence)
    @property
    def conscious(self):return self.healing.spec.body_function.conscious
    @property
    def usable_hands(self):return self.healing.spec.body_function.usable_hands
    @property
    def voluntary_actions_allowed(self):return self.healing.spec.body_function.voluntary_actions_allowed
    @property
    def voluntary_movement_allowed(self):return self.healing.spec.body_function.voluntary_movement_allowed
    @property
    def severed_limbs(self):return tuple(limb for limb in (
        self.original_facts if self.previous_restoration is None else self.previous_restoration).severed_limbs
        if limb not in self.healing.spec.regrown_limbs)
    @property
    def crushed_limbs(self):return ()
    @property
    def torso(self):return MorrTorsoOutcome.NONE
    @property
    def body_destroyed(self):return False
    @property
    def head_severed(self):return False


@dataclass(frozen=True,slots=True)
class MorrMiracleHealing:
    proof:PcMiracleProof
    recovery_index:int

    def __post_init__(self):
        from towr.domain.pc_miracle_models import PcMiracleProof
        if type(self.proof) is not PcMiracleProof or not _same(self.proof,replace(self.proof)):
            raise TypeError('Morr miraculous healing retains the exact accepted intervention')
        if type(self.recovery_index) is not int or not 0<=self.recovery_index<len(self.proof.recoveries):
            raise ValueError('Morr miraculous healing needs the actual result position')
    @property
    def healing(self):return self.proof.recoveries[self.recovery_index]
    @property
    def target_id(self):return self.healing.spec.target_id
    @property
    def previous_state(self):return self.healing.before
    @property
    def state(self):
        from towr.domain.pc_miracle_models import miracle_recovered_injury
        return miracle_recovered_injury(self.healing)
    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def source_id(self):return self.proof.id+':healing:'+str(self.recovery_index)
    @property
    def consciousness_fact(self):
        if self.healing.spec.body_function is None:return None
        from towr.domain.pc_miracle_models import PcMiracleConsciousnessSource
        return PcMiracleConsciousnessSource(self.proof,self.target_id).fact
    @property
    def independent_conditions(self):return self.healing.independent_conditions

    def clears(self,cause):
        from towr.domain.faith_morr_death_models import MorrCharacterWound,MorrFixedCharacterWound,MorrCriticalTest
        from towr.domain.condition_models import Condition
        if type(cause) in (MorrCharacterWound,MorrFixedCharacterWound):
            sequence=cause.wound_sequence
            return sequence in self.healing.spec.wound_sequences and self.state.wounds[sequence-1].healed
        if type(cause) is MorrCriticalTest:
            return not self.state.conditions.has(Condition.CRITICALLY_INJURED)
        # A healed Profile point can remove an actual Wound-based fatal
        # deficit. Direct destruction and unrelated death are not healing.
        from towr.domain.injury_models import ProfileWoundResult,ProfileInjuryState
        return (type(self.state) is ProfileInjuryState and not self.state.defeated
            and type(getattr(cause,'result',None)) is ProfileWoundResult)

    def restore_terminal(self,application):
        if application.wound_sequence not in self.healing.spec.wound_sequences:return application
        restoration=MorrTerminalMiracleRestoration(application.facts,self.healing,application.wound_sequence,
            previous_restoration=application.restoration)
        return replace(application,restoration=restoration)

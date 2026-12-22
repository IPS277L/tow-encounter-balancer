"""Literal physical consequences of a real deferred Hazard Stagger price."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, MinionStaggerDefeatOutcome

if TYPE_CHECKING:
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof, PcHazardConditionsProof, PcHazardProfileAck


def _actual(proof):
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
    if type(proof) is not PcHazardStaggerProof or not _same(proof, replace(proof)):
        raise ValueError('Hazard physical price retains its complete actual source and canonical impact')


@dataclass(frozen=True, slots=True)
class MorrHazardStaggerConditions:
    proof: PcHazardStaggerProof
    previous_state: CharacterInjuryState | ProfileInjuryState
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        _actual(self.proof)
        if not _same(self.previous_state, self.proof.request.target_state):
            raise ValueError('Hazard Stagger Conditions changed the actual preceding body')
        result = self.proof.result
        if result.pending_character_wound is not None:
            after = result.pending_character_wound.source_request.wound.state
        elif result.profile_wound is not None:
            after = price_profile_request(self.proof).state
        else:
            after = replace(self.previous_state, conditions=result.state.conditions)
        if not _same(replace(after, conditions=self.previous_state.conditions), self.previous_state):
            raise ValueError('Hazard Stagger Condition receipt cannot apply health or mortality')
        object.__setattr__(self, 'state', after)

    @property
    def target_id(self): return self.proof.request.target_id
    @property
    def battle_id(self): return self.proof.source.source.id
    @property
    def source_id(self): return self.proof.id + ':body-conditions'


def price_profile_request(proof):
    from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
    return profile_wound_request_for_impact(proof.request,
        replace(proof.request.target_state, conditions=proof.result.stagger.state))


@dataclass(frozen=True, slots=True)
class MorrHazardPriceWound:
    proof: PcHazardStaggerProof

    def __post_init__(self):
        _actual(self.proof)
        from towr.domain.injury_models import validate_profile_wound_result_provenance
        if self.result is None:
            raise ValueError('Hazard price mortality requires its actual Profile Wound')
        validate_profile_wound_result_provenance(self.request, self.result)
        if self.result.wounds_inflicted and self.result.state.defeated and self.disposition is None:
            raise ValueError('Hazard price defeat requires its actual concrete GM outcome')

    @property
    def request(self): return price_profile_request(self.proof)
    @property
    def result(self): return self.proof.result.profile_wound
    @property
    def previous_state(self):
        permission = self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state
    @property
    def state(self): return self.result.state
    @property
    def target_id(self): return self.proof.request.target_id
    @property
    def battle_id(self): return self.proof.source.source.id
    @property
    def source_id(self): return self.request.id
    @property
    def cause_key(self): return ('profile', self.source_id)
    @property
    def disposition(self):
        from towr.domain.pc_hazard_stagger_models import hazard_stagger_disposition
        return hazard_stagger_disposition(self.proof)
    @property
    def fatal(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        return self.result.wounds_inflicted > 0 and self.disposition is NpcDefeatDisposition.KILLED


@dataclass(frozen=True, slots=True)
class MorrHazardMinionDefeat:
    proof: PcHazardStaggerProof

    def __post_init__(self):
        _actual(self.proof)
        if self.proof.result.minion_stagger_defeat is None:
            raise ValueError('Hazard Minion mortality requires its actual printed defeat cause')

    @property
    def previous_state(self): return self.proof.request.target_state
    @property
    def state(self): return self.proof.result.minion_stagger_defeat.state
    @property
    def target_id(self): return self.proof.request.target_id
    @property
    def battle_id(self): return self.proof.source.source.id
    @property
    def source_id(self): return self.proof.result.minion_stagger_defeat.request_id
    @property
    def cause_key(self): return ('hazard-minion', self.source_id)
    @property
    def fatal(self): return self.proof.result.minion_stagger_defeat.cause.outcome is MinionStaggerDefeatOutcome.DESTROYED


@dataclass(frozen=True, slots=True)
class MorrHazardTailConditions:
    proof: PcHazardConditionsProof
    previous_state: CharacterInjuryState | ProfileInjuryState
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_hazard_stagger_models import PcHazardConditionsProof, hazard_tail_state
        from towr.domain.pc_actor_models import pc_actor_injury
        if type(self.proof) is not PcHazardConditionsProof or not _same(self.proof, replace(self.proof)):
            raise TypeError('remaining Hazard Conditions retain the actual completed price source')
        if not _same(self.previous_state, pc_actor_injury(self.proof.source, self.target_id)):
            raise ValueError('remaining Hazard Conditions changed the actual completed body')
        object.__setattr__(self, 'state', hazard_tail_state(self.proof, self.previous_state))

    @property
    def target_id(self): return self.proof.target_id
    @property
    def battle_id(self): return self.proof.source.source.id
    @property
    def source_id(self): return self.proof.id + ':morr-conditions'


@dataclass(frozen=True, slots=True)
class MorrHazardProfileAftermath:
    proof: PcHazardProfileAck
    previous_state: ProfileInjuryState
    state: ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_hazard_stagger_models import PcHazardProfileAck
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
        if type(self.proof) is not PcHazardProfileAck or not _same(self.proof,replace(self.proof)):
            raise TypeError('Hazard profile aftermath retains the actual accepted price ACK')
        before=pc_actor_injury(self.proof.source,self.target_id)
        if not _same(before,self.previous_state):
            raise ValueError('Hazard profile aftermath changed its actual preceding body')
        from towr.domain.pc_actor_models import pc_companion
        if pc_companion(self.proof.source,self.target_id) is not None:
            after=companion_wound_band_injury(companion_profile(self.proof.source,self.target_id),before)
        else:
            from towr.domain.pc_npc_wound_models import actor_brute_profile_bands
            after=actor_brute_profile_bands(self.proof.source,self.target_id,before,self.proof.change)
        if not _same(replace(after,conditions=before.conditions),before):
            raise ValueError('Hazard profile aftermath cannot invent additional harm or healing')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.proof.target_id
    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def source_id(self):return self.proof.id+':body-aftermath'


def apply_hazard_price_mortality(before, proof, updates):
    from towr.domain.faith_morr_death_models import append_morr_mortality
    bank = list(updates.get('morr_protections', before.morr_protections))
    for index, ledger in enumerate(bank):
        if ledger.target_id != proof.request.target_id: continue
        conditions = MorrHazardStaggerConditions(proof, ledger.state)
        if not _same(conditions.state, ledger.state):
            ledger = append_morr_mortality(ledger, conditions)
        if proof.result.profile_wound is not None:
            ledger = append_morr_mortality(ledger, MorrHazardPriceWound(proof))
        if proof.result.minion_stagger_defeat is not None:
            ledger = append_morr_mortality(ledger, MorrHazardMinionDefeat(proof))
        bank[index] = ledger
    updates['morr_protections'] = tuple(bank)

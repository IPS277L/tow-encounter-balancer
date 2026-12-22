"""Literal Conditions of physical retreats and interrupted retreat prices."""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.condition_models import ConditionApplicationResult

if TYPE_CHECKING:
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof, PcPortalGiveGroundProfileAck
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleCompletionResult


def _actual(proof):
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    if type(proof) is not PcPortalGiveGroundProof or not _same(proof, replace(proof)):
        raise TypeError('Portal price body receipt requires its complete actual source and outcome')


def actual_give_ground_condition_updates(proof):
    """The actual post-Test body prefix, before its retreat Conditions only."""
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof, portal_give_ground_phase_updates
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
    if type(proof) not in (PcPortalGiveGroundProof, PcFeignedFlightProof,PcCunningPlanRetreatProof) or not _same(proof, replace(proof)):
        raise TypeError('Give Ground Conditions require their complete actual retreat source and outcome')
    if type(proof) is PcPortalGiveGroundProof:
        return portal_give_ground_phase_updates(proof.request, proof.segment)
    if proof.segment is None or proof.give_ground_result is None:
        raise ValueError('Optional Give Ground Conditions require an actual completed physical retreat')
    return proof.segment.updates


@dataclass(frozen=True, slots=True)
class MorrPortalGiveGroundConditions:
    proof: PcPortalGiveGroundProof | PcFeignedFlightProof | PcCunningPlanRetreatProof
    previous_state: CharacterInjuryState | ProfileInjuryState
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
        from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
        updates = actual_give_ground_condition_updates(self.proof)
        expected = pc_actor_injury(MorrPhysicalView(self.proof.source, updates), self.target_id)
        if not _same(self.previous_state, expected):
            raise ValueError('Portal price Conditions changed their actual post-Test body')
        if self.proof.target_dead:
            after = self.previous_state
        elif type(self.proof) in (PcFeignedFlightProof,PcCunningPlanRetreatProof) or self.proof.fallback_result is None:
            after = replace(self.previous_state, conditions=self.proof.give_ground_result.conditions)
            for result in self.proof.after_give_ground_results: after = result.state
        else:
            result = self.proof.fallback_result
            if result.pending_character_wound is not None:
                after = result.pending_character_wound.source_request.wound.state
            elif result.profile_wound is not None:
                # The actual Wound owner removes Staggered; this marker must
                # not apply that health/adrenaline transition in advance.
                after = replace(self.previous_state, conditions=result.stagger.state)
            else: after = result.state
        if not _same(replace(after, conditions=self.previous_state.conditions), self.previous_state):
            raise ValueError('Portal Condition receipt cannot apply health or death')
        object.__setattr__(self, 'state', after)

    @property
    def target_id(self): return self.proof.actor_id
    @property
    def battle_id(self): return self.proof.source.source.id
    @property
    def source_id(self): return self.proof.id + ':body-conditions'


@dataclass(frozen=True, slots=True)
class MorrPortalGiveGroundProfileWound:
    proof: PcPortalGiveGroundProof

    def __post_init__(self):
        from towr.domain.injury_models import validate_profile_wound_result_provenance
        _actual(self.proof)
        if self.proof.fallback_result is None or self.proof.fallback_result.profile_wound is None:
            raise ValueError('Portal health receipt requires its actual replacement Profile Wound')
        validate_profile_wound_result_provenance(self.request, self.result)

    @property
    def target_id(self): return self.proof.actor_id
    @property
    def battle_id(self): return self.proof.source.source.id
    @property
    def request(self):
        from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
        impact = self.proof.fallback_request
        return profile_wound_request_for_impact(impact,
            replace(impact.target_state, conditions=self.proof.fallback_result.stagger.state))
    @property
    def result(self): return self.proof.fallback_result.profile_wound
    @property
    def previous_state(self):
        permission = self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state
    @property
    def state(self): return self.result.state
    @property
    def source_id(self): return self.request.id
    @property
    def cause_key(self): return ('profile', self.source_id)
    @property
    def disposition(self):
        from towr.domain.pc_portal_give_ground_models import pc_portal_give_ground_profile_disposition
        return pc_portal_give_ground_profile_disposition(self.proof)
    @property
    def fatal(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        return self.result.wounds_inflicted > 0 and self.disposition is NpcDefeatDisposition.KILLED


def append_portal_give_ground_mortality(proof, updates):
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    bank = list(updates.get('morr_protections', proof.source.morr_protections))
    for index, ledger in enumerate(bank):
        if ledger.target_id != proof.actor_id: continue
        if proof.reaction_price is not None:
            from towr.domain.pc_portal_give_ground_models import _refused_monstrosity_request,pc_portal_give_ground_profile_decision
            from towr.rules.monstrosity_reaction_resolution import reaction_wound_request
            from towr.domain.faith_morr_death_models import MorrProfileWound
            bank[index]=append_morr_mortality(ledger,MorrProfileWound(proof.actor_id,
                reaction_wound_request(_refused_monstrosity_request(proof.request,proof.segment)),
                proof.reaction_price.profile_wound,pc_portal_give_ground_profile_decision(proof)))
            continue
        if proof.target_dead or proof.give_ground_result is None and proof.fallback_result is None: continue
        receipt = MorrPortalGiveGroundConditions(proof, ledger.state)
        if not _same(receipt.state, ledger.state): ledger = append_morr_mortality(ledger, receipt)
        if proof.fallback_result is not None and proof.fallback_result.profile_wound is not None:
            ledger = append_morr_mortality(ledger, MorrPortalGiveGroundProfileWound(proof))
            outcome = MorrPortalGiveGroundCompletion(proof, ledger.state)
            if not _same(outcome.state, ledger.state): ledger = append_morr_mortality(ledger, outcome)
        bank[index] = ledger
    updates['morr_protections'] = tuple(bank)


def append_feigned_flight_mortality(proof, updates):
    """Retain real retreat Conditions without a fictitious Staggered price."""
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    if type(proof) is not PcFeignedFlightProof:
        raise TypeError('Feigned Flight mortality requires its actual complete native proof')
    append_optional_give_ground_mortality(proof,updates)


def append_optional_give_ground_mortality(proof,updates):
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanRetreatProof
    from towr.domain.faith_morr_death_models import append_morr_mortality
    if type(proof) not in (PcFeignedFlightProof,PcCunningPlanRetreatProof) or not _same(proof,replace(proof)):
        raise TypeError('Optional Give Ground mortality requires its actual complete native proof')
    if proof.give_ground_result is None or proof.target_dead:
        return
    bank = list(updates.get('morr_protections', proof.source.morr_protections))
    for index, ledger in enumerate(bank):
        if ledger.target_id != proof.actor_id:
            continue
        receipt = MorrPortalGiveGroundConditions(proof, ledger.state)
        if not _same(receipt.state, ledger.state):
            bank[index] = append_morr_mortality(ledger, receipt)
    updates['morr_protections'] = tuple(bank)


def portal_price_outcome_conditions(proof, previous, completion=None):
    """Apply literal on-Wound effects after this actual accepted price only."""
    from towr.domain.condition_models import ConditionApplicationRequest
    from towr.rules.condition_effect_resolution import resolve_condition_application
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
    if proof.fallback_result is None: raise ValueError('only a refused retreat has replacement-Wound effects')
    if completion is None:
        wound = proof.fallback_result.profile_wound
        accepted = wound is not None and wound.wounds_inflicted > 0
    else:
        if (proof.fallback_result.pending_character_wound is None
                or not _same(completion.source_request.roll, proof.fallback_result.pending_character_wound)):
            raise ValueError('Portal price completion replaced its actual pending Wound')
        replace(completion)
        accepted = completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED
    current, applications = previous, []
    for effect in proof.fallback_request.give_ground_or_wound_effects if accepted else ():
        request = ConditionApplicationRequest(proof.id + ':' + effect.rule_id + ':actual-wound-condition',
            current.conditions, effect.condition, effect.rule_id, classification=effect.classification,
            immunities=proof.fallback_request.target_effect_immunities)
        result = resolve_condition_application(request)
        applications.append(result)
        current = replace(current, conditions=result.state)
    return current, tuple(applications)


@dataclass(frozen=True, slots=True)
class MorrPortalGiveGroundCompletion:
    """Only post-Wound Conditions; existing mortality owners own HP and Fate."""
    proof: PcPortalGiveGroundProof
    previous_state: CharacterInjuryState | ProfileInjuryState
    completion: CharacterWoundLifecycleCompletionResult | None = None
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    applications: tuple[ConditionApplicationResult, ...] = field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleCompletionResult
        _actual(self.proof); _injury(self.previous_state)
        impact = self.proof.fallback_result
        if impact is None or (impact.pending_character_wound is None and impact.profile_wound is None):
            raise ValueError('Portal post-Wound Conditions require their actual price Wound')
        if self.completion is not None and type(self.completion) is not CharacterWoundLifecycleCompletionResult:
            raise TypeError('Portal post-Wound Conditions retain their exact actual completion')
        if impact.pending_character_wound is not None and self.completion is None:
            raise ValueError('Portal Character post-Wound Conditions require their actual completion')
        after, applications = portal_price_outcome_conditions(self.proof, self.previous_state, self.completion)
        object.__setattr__(self, 'state', after)
        object.__setattr__(self, 'applications', applications)

    @property
    def target_id(self): return self.proof.actor_id
    @property
    def battle_id(self): return self.proof.source.source.id
    @property
    def source_id(self): return self.proof.id + ':accepted-wound-conditions'


@dataclass(frozen=True, slots=True)
class MorrPortalGiveGroundProfileAftermath:
    ack: PcPortalGiveGroundProfileAck
    previous_state: ProfileInjuryState
    state: ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_portal_give_ground_models import (
            PcPortalGiveGroundProfileAck, pc_portal_give_ground_profile_aftermath,
        )
        from towr.domain.pc_actor_models import pc_actor_injury
        if type(self.ack) is not PcPortalGiveGroundProfileAck or not _same(self.ack, replace(self.ack)):
            raise TypeError('Portal profile aftermath retains its actual accepted ACK source')
        actual = pc_actor_injury(self.ack.source, self.target_id)
        if not _same(actual, self.previous_state):
            raise ValueError('Portal profile aftermath changed its actual preceding body')
        after, _ = pc_portal_give_ground_profile_aftermath(self.ack.source, self.ack)
        if not _same(replace(after, conditions=self.previous_state.conditions), self.previous_state):
            raise ValueError('Portal profile aftermath cannot change HP or defeat')
        object.__setattr__(self, 'state', after)

    @property
    def target_id(self): return self.ack.target_id
    @property
    def battle_id(self): return self.ack.source.source.id
    @property
    def source_id(self): return self.ack.id + ':body-aftermath'

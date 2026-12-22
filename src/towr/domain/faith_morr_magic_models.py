"""Literal existing Stagger/Condition sources in a protected magical body.

The native Casting journal binds the task to the actual spell/Miscast bank.
This receipt replays its existing physical owner; it grants no Casting action,
new damage, arbitrary body delta, healing or target-selection permission.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import ConditionApplicationRequest,ConditionApplicationResult,Condition,EffectClassification
from towr.domain.test_models import TestRequest, TestResult
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
from towr.domain.pc_staunch_models import PcStaunchWound
from towr.domain.resolution_models import StaggerImpactRequest,StaggerImpactResult
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
from towr.rules.condition_effect_resolution import resolve_condition_application

if TYPE_CHECKING:
    from towr.domain.pc_magic_models import PcMagicEffectProof, PcMagicModifier
    from towr.domain.pc_ongoing_lifetime_models import PcCastSpellLifetime
    from towr.domain.injury_models import ProfileWoundRequest,ProfileWoundResult


@dataclass(frozen=True, slots=True)
class MorrStaunchWound:
    battle_id: str
    task: PcMagicTask
    treatment: PcStaunchWound

    def __post_init__(self):
        if (type(self.battle_id) is not str or not self.battle_id.strip()
                or type(self.task) is not PcMagicTask or self.task.kind is not PcMagicTaskKind.STAUNCH
                or type(self.treatment) is not PcStaunchWound
                or self.task.target_id != self.treatment.target_id or self.task.value != self.treatment.potency
                or not _same(self.treatment, replace(self.treatment))
                or _same(self.treatment.before, self.treatment.state)):
            raise ValueError('Morr Staunch requires the actual canonical magical wound change')

    @property
    def target_id(self): return self.task.target_id
    @property
    def source_id(self): return self.task.id
    @property
    def previous_state(self): return self.treatment.before
    @property
    def state(self): return self.treatment.state
    @property
    def wound_sequence(self): return self.treatment.sequence


@dataclass(frozen=True, slots=True)
class MorrNecromancyHeal:
    battle_id: str
    task: PcMagicTask
    healing: object

    def __post_init__(self):
        from towr.domain.pc_npc_necromancy_models import PcNecromancyHeal
        if (type(self.battle_id) is not str or not self.battle_id.strip()
                or type(self.task) is not PcMagicTask or self.task.kind is not PcMagicTaskKind.NPC_NECROMANCY_HEAL
                or type(self.healing) is not PcNecromancyHeal or self.healing.revived
                or self.task.target_id != self.healing.target_id or self.task.value != self.healing.potency
                or not _same(self.healing,replace(self.healing)) or _same(self.healing.before,self.healing.state)):
            raise ValueError('Morr necromantic healing requires its actual living body change')

    @property
    def target_id(self): return self.task.target_id
    @property
    def source_id(self): return self.task.id
    @property
    def previous_state(self): return self.healing.before
    @property
    def state(self): return self.healing.state
    @property
    def wound_sequence(self): return self.healing.sequence


@dataclass(frozen=True,slots=True)
class MorrBigSmartz:
    source:PcMeleeState
    proof:PcMagicEffectProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_troll_hag_models import big_smartz_result,PcBigSmartz
        if (type(self.source) is not PcMeleeState or type(self.proof) is not PcMagicEffectProof
                or self.proof.task.kind is not PcMagicTaskKind.BIG_SMARTZ or type(self.proof.result) is not PcBigSmartz
                or self.source.magic_pending is None or not self.source.magic_pending.tasks
                or self.source.magic_pending.tasks[0]!=self.proof.task
                or not _same(self.proof.result,big_smartz_result(self.source,self.proof.task))):
            raise ValueError('Morr Big Smartz retains its actual pending magic and canonical condition removal')

    @property
    def target_id(self):return self.proof.task.target_id
    @property
    def source_id(self):return self.proof.task.id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def previous_state(self):return self.proof.result.before
    @property
    def state(self):return self.proof.result.after


@dataclass(frozen=True,slots=True)
class MorrMagicMinionDefeat:
    """Actual intrinsic Minion defeat; only destruction is a mortal cause."""
    battle_id:str
    request:StaggerImpactRequest
    proof:PcMagicEffectProof

    def __post_init__(self):
        from towr.domain.pc_magic_models import PcMagicEffectProof
        if (type(self.battle_id) is not str or not self.battle_id or type(self.proof) is not PcMagicEffectProof
                or type(self.request) is not StaggerImpactRequest or type(self.proof.result) is not StaggerImpactResult):
            raise TypeError('Magic Minion mortality retains the actual prepared impact and effect')
        result=canonical_faith_stagger_impact(self.request,self.proof.result)
        defeat=result.minion_stagger_defeat
        if (defeat is None
                or self.request.id!=self.proof.task.id or self.request.target_id!=self.proof.task.target_id
                or self.proof.task.kind not in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.STAGGER)
                or self.proof.previous_injury is not None
                    and not _same(self.request.target_state,self.proof.previous_injury)):
            raise ValueError('Magic Minion death lost its actual non-Wound destroyed source')

    @property
    def target_id(self):return self.request.target_id
    @property
    def previous_state(self):return self.request.target_state
    @property
    def state(self):return self.proof.result.minion_stagger_defeat.state
    @property
    def source_id(self):return self.proof.result.minion_stagger_defeat.cause.source_id
    @property
    def cause_key(self):return ('magic-minion',self.source_id)
    @property
    def fatal(self):
        from towr.domain.injury_models import MinionStaggerDefeatOutcome
        return self.proof.result.minion_stagger_defeat.cause.outcome is MinionStaggerDefeatOutcome.DESTROYED


@dataclass(frozen=True,slots=True)
class MorrMagicProfileWound:
    """An actual magical Profile Wound; environmental GM facts add no attacker."""
    battle_id:str
    proof:PcMagicEffectProof
    request:ProfileWoundRequest
    result:ProfileWoundResult
    source:PcMeleeState | None = field(default=None,kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.injury_models import ProfileWoundRequest,ProfileWoundResult,validate_profile_wound_result_provenance
        from towr.domain.minion_defeat_models import NpcDefeatDisposition,MinionDefeatDecision
        if type(self.battle_id) is not str or not self.battle_id.strip():raise TypeError('magical Wound retains its actual battle')
        if type(self.proof) is not PcMagicEffectProof or type(self.request) is not ProfileWoundRequest or type(self.result) is not ProfileWoundResult:
            raise TypeError('magical Profile Wound retains its actual complete typed physical source')
        from towr.domain.wound_expiry_models import _readmit_children
        _readmit_children(self.request);_readmit_children(self.result)
        replace(self.proof);replace(self.request);replace(self.result)
        actual=self.proof.result
        if type(actual) is StaggerImpactResult:
            if self.proof.task.kind not in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.STAGGER):
                raise ValueError('magical Stagger Wound requires its actual damage/Stagger task')
            actual=actual.profile_wound
        elif self.proof.task.kind not in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.RANDOM_WOUND,
                PcMagicTaskKind.FIXED_EARS,PcMagicTaskKind.SPELL_HAZARD_WOUND):
            raise ValueError('magical Profile Wound requires its actual direct health task')
        if (self.request.id!=self.proof.task.id+':wound' or not _same(actual,self.result)):
            raise ValueError('magical Profile Wound changed its actual effect/task')
        validate_profile_wound_result_provenance(self.request,self.result)
        if self.source is not None:
            from towr.domain.pc_melee_result_models import PcMeleeState
            if (type(self.source) is not PcMeleeState or self.source.source.id != self.battle_id
                    or self.source.magic_pending is None or not self.source.magic_pending.tasks
                    or not _same(self.source.magic_pending.tasks[0],self.proof.task)):
                raise ValueError('magic Brute aftermath requires the actual pending spell task')
        disposition=self.proof.gm_disposition
        decision=self.proof.decision
        if self.result.state.defeated and self.result.wounds_inflicted:
            if type(disposition) is not NpcDefeatDisposition:
                raise ValueError('magical Profile defeat requires the actual explicit GM disposition')
            if decision is not None and (type(decision) is not MinionDefeatDecision
                    or decision.target_id!=self.target_id or decision.gm_approved is not True
                    or decision.disposition is not disposition):
                raise ValueError('magical Wound cannot rewrite its actual causer-approved GM disposition')
        elif decision is not None or disposition is not None:
            raise ValueError('a negated/undefeated magical Wound cannot invent a death decision')

    @property
    def target_id(self):return self.proof.task.target_id
    @property
    def previous_state(self):
        permission=self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state
    @property
    def state(self):
        if self.source is None:
            return self.result.state
        from towr.domain.pc_npc_wound_models import actor_brute_profile_bands
        injury = actor_brute_profile_bands(self.source,self.target_id,self.result.state,self.result.state_change)
        from towr.domain.pc_npc_distraction_models import apply_nearby_wound_distraction
        return apply_nearby_wound_distraction(self.source,self.proof,injury,{})
    @property
    def cause_key(self):return ('profile',self.request.id)
    @property
    def source_id(self):return self.request.id
    @property
    def fatal(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        return self.result.wounds_inflicted>0 and self.proof.gm_disposition is NpcDefeatDisposition.KILLED


class MorrMagicConditionPhase(str,Enum):
    BEFORE_WOUND='before_wound'
    WITHOUT_WOUND='without_wound'


@dataclass(frozen=True,slots=True)
class MorrPettyConditionChange:
    lifetime: PcCastSpellLifetime
    modifier: PcMagicModifier
    previous_state: CharacterInjuryState | ProfileInjuryState
    step_count: int
    retaining: bool = False
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_ongoing_lifetime_models import PcCastSpellLifetime
        from towr.domain.pc_magic_models import PcMagicModifier
        if (type(self.lifetime) is not PcCastSpellLifetime or type(self.modifier) is not PcMagicModifier
                or self.modifier.kind is not PcMagicTaskKind.SPELL_CONDITION
                or type(self.retaining) is not bool or type(self.step_count) is not int or self.step_count < 1
                or (self.modifier.lifetime_effect_id in self.lifetime.expired_effect_ids) is self.retaining
                or not any(effect.target_id == (self.modifier.effect_placement_id or self.modifier.target_id)
                    and effect.resolution_id == self.modifier.lifetime_effect_id
                    for effect in self.lifetime.origin.instance.execution.follow_ups)):
            raise ValueError('Petty Condition expiry requires its actual completed lifetime and target')
        from towr.domain.faith_morr_death_models import _injury
        _injury(self.previous_state)
        conditions = self.previous_state.conditions
        conditions = (conditions.with_condition(self.modifier.condition) if self.retaining
            else conditions.without_condition(self.modifier.condition))
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))

    @property
    def target_id(self): return self.modifier.target_id

    @property
    def battle_id(self): return self.lifetime.origin.instance.battle_id

    @property
    def source_id(self): return f'{self.modifier.source_id}:condition-clock:{self.step_count}'


@dataclass(frozen=True,slots=True)
class MorrMagicConditions:
    battle_id:str
    task:PcMagicTask
    previous_state:CharacterInjuryState|ProfileInjuryState
    request:StaggerImpactRequest|ConditionApplicationRequest|TestRequest
    result:StaggerImpactResult|ConditionApplicationResult|TestResult
    phase:MorrMagicConditionPhase
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if type(self.battle_id) is not str or not self.battle_id.strip():
            raise TypeError('magical Conditions retain their actual battle')
        if type(self.task) is not PcMagicTask or not _same(self.task,replace(self.task)):
            raise TypeError('magical Conditions retain their actual committed task')
        _injury(self.previous_state)
        from towr.domain.wound_expiry_models import _readmit_children
        _readmit_children(self.request);_readmit_children(self.result)
        if type(self.phase) is not MorrMagicConditionPhase:
            raise TypeError('magical Conditions retain their actual ordered physical phase')
        if type(self.request) is StaggerImpactRequest:
            if (type(self.result) is not StaggerImpactResult or self.request.id!=self.task.id
                    or self.task.kind not in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.STAGGER)
                    or self.request.target_id!=self.task.target_id
                    or not _same(self.request.target_state,self.previous_state)):
                raise ValueError('magical Staggered changed its actual task/target/body')
            canonical_faith_stagger_impact(self.request,self.result)
            result=self.result
            if self.phase is MorrMagicConditionPhase.BEFORE_WOUND:
                if result.pending_character_wound is not None:
                    after=result.pending_character_wound.source_request.wound.state
                elif result.profile_wound is not None:
                    from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
                    after=profile_wound_request_for_impact(self.request,
                        replace(self.previous_state,conditions=result.stagger.state)).state
                else:raise ValueError('magical pre-Wound Conditions require their real health source')
            else:
                if (result.character_wound is not None or result.profile_wound is not None
                        or result.minion_stagger_defeat is not None):
                    raise ValueError('magical condition-only receipt cannot consume health or defeat')
                after=result.state
        elif type(self.request) is ConditionApplicationRequest:
            if (type(self.result) is not ConditionApplicationResult
                    or self.phase is not MorrMagicConditionPhase.WITHOUT_WOUND
                    or self.task.applied_condition is None
                    or self.request.id!=self.task.id
                    or self.request.condition is not self.task.applied_condition
                    or self.request.source_rule_id!=self.task.condition_rule_id
                    or self.request.fire_hazard_rating!=self.task.fire_hazard_rating
                    or not _same(self.request.state,self.previous_state.conditions)
                    or not _same(resolve_condition_application(self.request),self.result)):
                raise ValueError('magical Conditions changed their actual literal application')
            after=replace(self.previous_state,conditions=self.result.state)
        elif type(self.request) is TestRequest:
            from towr.domain.pc_broken_battlefield_models import recovered_broken_injury
            from towr.domain.talent_bash_attack_models import _completed_test
            pit = self.task.kind is PcMagicTaskKind.PIT_RESISTANCE
            suffix = ':athletics' if pit else ':willpower'
            if (self.task.kind not in (PcMagicTaskKind.RALLY, PcMagicTaskKind.CURSE_RESISTANCE,
                        PcMagicTaskKind.PIT_RESISTANCE,PcMagicTaskKind.MIND_RAZOR_RESISTANCE)
                    or self.phase is not MorrMagicConditionPhase.WITHOUT_WOUND
                    or self.request.id!=self.task.id+suffix or type(self.result) is not TestResult
                    or self.result.honour_bound is not None):
                raise ValueError('magical resistance or recovery requires its actual recipient Test')
            _completed_test(self.request,self.result)
            if pit:
                if self.result.effective_successes < self.task.value:
                    raise ValueError('only a successful Pit Test applies Prone')
                after = replace(self.previous_state,conditions=self.previous_state.conditions.with_condition(Condition.PRONE))
            elif self.task.kind is PcMagicTaskKind.RALLY:
                if (self.result.effective_successes < self.previous_state.conditions.broken_recovery_threshold
                        or not self.previous_state.conditions.has(Condition.BROKEN)):
                    raise ValueError('Rally condition removal requires actual successful recipient Willpower')
                after = recovered_broken_injury(self.previous_state)
            else:
                from towr.domain.pc_cowardly_flight_models import CURSE_RULE_ID
                from towr.domain.pc_illusion_spell_models import RAZOR_RULE_ID
                razor = self.task.kind is PcMagicTaskKind.MIND_RAZOR_RESISTANCE
                resisted = self.result.succeeded if razor else self.result.effective_successes >= self.task.value
                if resisted:
                    raise ValueError('a resisted psychological spell leaves the body unchanged')
                application = resolve_condition_application(ConditionApplicationRequest(
                    self.request.id+':broken', self.previous_state.conditions,
                    Condition.BROKEN, RAZOR_RULE_ID if razor else CURSE_RULE_ID, EffectClassification.PSYCHOLOGICAL))
                after = replace(self.previous_state, conditions=application.state)
        else:raise TypeError('magical Conditions require an existing typed physical owner')
        body = replace(after,conditions=self.previous_state.conditions)
        if (self.task.kind is PcMagicTaskKind.RALLY and type(body) is CharacterInjuryState):
            body = replace(body, active_wound_effects=self.previous_state.active_wound_effects)
        if not _same(body,self.previous_state):
            raise ValueError('magical Condition receipt cannot alter health, death or anatomy')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.task.target_id
    @property
    def source_id(self):return self.task.id+':morr-conditions:'+self.phase.value

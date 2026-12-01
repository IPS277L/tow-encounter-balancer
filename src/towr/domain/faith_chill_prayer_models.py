"""Hoarfrost's Chill from any actual owned Stagger impact, PG1.4 VII140.

The native owner authenticates the explicit inflictor against its real source,
including non-Attack waves and weapon effects. No Attack is manufactured here.
PG140/122 do not explicitly classify this Broken effect as psychological;
the request therefore retains the unclassified source instead of inventing it.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition,ConditionApplicationRequest,ConditionApplicationResult
from towr.domain.faith_catalog import PrayerId,prayer_definition
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source
from towr.domain.faith_prayer_test_models import PrayerTestResult,_same
from towr.domain.resolution_models import StaggerImpactRequest,StaggerImpactResult,KernelAttackRequest,ResolutionResult
from towr.domain.test_models import Skill
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact as _canonical_impact

if TYPE_CHECKING:
    from towr.domain.pc_generated_talents import WildAttackBodyPrice


@dataclass(frozen=True,slots=True)
class HoarfrostOwnedStagger:
    source:PaidPrayerEffectSource
    inflictor_actor_id:str
    impact_request:StaggerImpactRequest
    impact_result:StaggerImpactResult
    triggered:bool=field(init=False)

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        activation=self.source.activation
        if activation.prayer_id is not PrayerId.HOARFROSTS_CHILL or activation.target_ids!=(activation.actor_id,):
            raise ValueError('Hoarfrost requires its own actually paid owner-anchored Prayer')
        if type(self.inflictor_actor_id) is not str or self.inflictor_actor_id!=activation.actor_id:
            raise ValueError('Hoarfrost cannot borrow another actual Stagger inflictor')
        _canonical_impact(self.impact_request,self.impact_result)
        newly=(not self.impact_request.target_state.conditions.has(Condition.STAGGERED)
            and self.impact_result.state.conditions.has(Condition.STAGGERED))
        object.__setattr__(self,'triggered',self.source.active and newly)

    @property
    def impact_id(self):return self.impact_request.id
    @property
    def target_id(self):return self.impact_request.target_id
    @property
    def conditions(self):return self.impact_result.state.conditions
    @property
    def immunities(self):return self.impact_request.target_effect_immunities


@dataclass(frozen=True,slots=True)
class HoarfrostKernelStagger:
    """The actual K1 Attack, without manufacturing a second Stagger impact.

    Native admission binds the explicit inflictor to the real Attack actor.
    The complete Kernel and recorded result prove the new Condition and all
    preceding weapon replacements, immunity and actual resolution choices.
    """
    source:PaidPrayerEffectSource
    inflictor_actor_id:str
    request:KernelAttackRequest
    result:ResolutionResult
    triggered:bool=field(init=False)

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        activation=self.source.activation
        if (activation.prayer_id is not PrayerId.HOARFROSTS_CHILL
                or activation.target_ids!=(activation.actor_id,)
                or type(self.inflictor_actor_id) is not str
                or self.inflictor_actor_id!=activation.actor_id):
            raise ValueError('Hoarfrost Kernel Stagger requires its actual paid inflicting owner')
        if type(self.request) is not KernelAttackRequest or type(self.result) is not ResolutionResult:
            raise TypeError('Hoarfrost Kernel Stagger retains its exact complete actual Attack and result')
        from towr.domain.faith_morr_attack_conditions_models import _wound_source
        _wound_source(self.request,self.result)
        from towr.domain.condition_models import StaggerOutcome
        stagger=self.result.stagger
        newly=(stagger is not None and stagger.outcome is StaggerOutcome.CONDITION_ADDED
            and not self.request.target_state.conditions.has(Condition.STAGGERED)
            and stagger.state.has(Condition.STAGGERED))
        object.__setattr__(self,'triggered',self.source.active and newly)

    @property
    def impact_id(self):return self.request.id
    @property
    def target_id(self):return self.request.target_id
    @property
    def conditions(self):
        return (self.request.target_state.conditions if self.result.stagger is None
            else self.result.stagger.state)
    @property
    def immunities(self):return self.request.target_effect_immunities


@dataclass(frozen=True,slots=True)
class HoarfrostWildStagger:
    """C46: the priest really inflicts the voluntary Wild Attack price on self."""
    source:PaidPrayerEffectSource
    price:WildAttackBodyPrice
    triggered:bool=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_generated_talents import WildAttackBodyPrice
        validate_paid_prayer_effect_source(self.source)
        activation=self.source.activation
        if (activation.prayer_id is not PrayerId.HOARFROSTS_CHILL
                or activation.target_ids!=(activation.actor_id,)):
            raise ValueError('Hoarfrost self-price retains its actual paid self-anchored Prayer')
        if type(self.price) is not WildAttackBodyPrice or not _same(self.price,replace(self.price)):
            raise TypeError('Hoarfrost self-price retains its actual complete Wild Attack body result')
        if self.price.target_id!=activation.actor_id:
            raise ValueError('Hoarfrost cannot borrow another actor’s voluntary price')
        object.__setattr__(self,'triggered',self.source.active)

    @property
    def inflictor_actor_id(self):return self.price.target_id
    @property
    def impact_id(self):return self.price.source_id
    @property
    def target_id(self):return self.price.target_id
    @property
    def conditions(self):return self.price.state.conditions
    @property
    def immunities(self):return ()


@dataclass(frozen=True,slots=True)
class HoarfrostReaction:
    source:HoarfrostOwnedStagger|HoarfrostKernelStagger|HoarfrostWildStagger
    willpower:PrayerTestResult
    broken_request:ConditionApplicationRequest|None=field(init=False)
    broken_result:ConditionApplicationResult|None=field(init=False)

    def __post_init__(self):
        if type(self.source) not in (HoarfrostOwnedStagger,HoarfrostKernelStagger,HoarfrostWildStagger) or not _same(self.source,replace(self.source)):
            raise TypeError('Hoarfrost reaction retains its actual owned Stagger source')
        if not self.source.triggered:raise ValueError('Hoarfrost reacts only to a real new Staggered application')
        if type(self.willpower) is not PrayerTestResult or not _same(self.willpower,replace(self.willpower)):
            raise TypeError('Hoarfrost retains its actual immediate target Willpower result')
        prepared=self.willpower.source
        if (prepared.actor_id!=self.source.target_id or prepared.skill is not Skill.WILLPOWER
                or prepared.test.id!=self.source.impact_id+':hoarfrost-willpower'):
            raise ValueError('Hoarfrost cannot replace its immediate actual target Willpower Test')
        application=result=None
        if self.willpower.test.effective_successes==0:
            application=ConditionApplicationRequest(self.source.impact_id+':hoarfrost-broken',self.source.conditions,
                Condition.BROKEN,prayer_definition(PrayerId.HOARFROSTS_CHILL).rule_id,
                immunities=self.source.immunities)
            result=resolve_condition_application(application)
        object.__setattr__(self,'broken_request',application)
        object.__setattr__(self,'broken_result',result)

    @property
    def conditions(self):
        return self.source.conditions if self.broken_result is None else self.broken_result.state


@dataclass(frozen=True,slots=True)
class HoarfrostReactionHistory:
    events:tuple[HoarfrostReaction,...]=()

    def __post_init__(self):
        if type(self.events) is not tuple:raise TypeError('Hoarfrost reactions retain an exact ordered actual receipt tuple')
        seen=set();tests=set()
        for event in self.events:
            if type(event) is not HoarfrostReaction or not _same(event,replace(event)):
                raise TypeError('Hoarfrost history retains canonical actual reactions')
            impact=event.source
            identity=(impact.source.activation.battle_id,impact.inflictor_actor_id,impact.impact_id)
            if identity in seen or event.willpower.source.test.id in tests:
                raise ValueError('one actual owned Stagger impact cannot trigger repeated or aliased Hoarfrost Tests')
            seen.add(identity);tests.add(event.willpower.source.test.id)

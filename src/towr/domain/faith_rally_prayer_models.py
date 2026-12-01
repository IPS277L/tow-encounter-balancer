"""Beacon of Righteous Virtue, PG1.4 VII143; actual removal before Willpower.

The native owner authenticates ongoing Condition sources and the actor's
prepared profile. This owner proves the ordered Broken/Test/Staggered fold;
it does not grant permission for a Broken actor to pay an ordinary action.
"""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source,paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult,_same
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill


@dataclass(frozen=True,slots=True)
class BeaconConditionTarget:
    actor_id:str
    conditions:ConditionState
    ongoing_conditions:frozenset[Condition]=frozenset()

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():raise TypeError('Beacon requires exact actual actor IDs')
        if (type(self.conditions) is not ConditionState or type(self.conditions.conditions) is not frozenset
                or any(type(row) is not Condition for row in self.conditions.conditions)):
            raise TypeError('Beacon retains actual immutable Conditions')
        if (type(self.ongoing_conditions) is not frozenset or any(type(row) is not Condition for row in self.ongoing_conditions)
                or not self.ongoing_conditions<=self.conditions.conditions):
            raise TypeError('Beacon retains exact currently present ongoing Condition causes')


@dataclass(frozen=True,slots=True)
class BeaconPreparation:
    source:PaidPrayerEffectSource
    targets:tuple[BeaconConditionTarget,...]
    # The native owner derives this exact bank from confirmed current death
    # evidence. The DTO itself is no independent declaration of death.
    excluded_dead_actor_ids:tuple[str,...]=field(default=(),kw_only=True)
    after_broken:tuple[BeaconConditionTarget,...]=field(init=False)

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        activation=self.source.activation
        actor=activation.actor_id
        if activation.prayer_id is not PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE or not self.source.active:
            raise ValueError('Beacon requires its actual currently effective paid Prayer')
        if activation.target_ids!=(actor,):raise ValueError('Beacon anchors its actual praying owner')
        field=self.source.activation_battlefield
        owner=field.spatial.placement_for(actor)
        roster={row.entity_id for row in self.source.payment.round_state.participants}
        excluded=self.excluded_dead_actor_ids
        placed={row.entity_id for row in field.spatial.placements}
        if (type(excluded) is not tuple or any(type(value) is not str or not value.strip() for value in excluded)
                or len(set(excluded))!=len(excluded) or not set(excluded)<=roster&placed or actor in excluded):
            raise ValueError('Beacon dead exclusions require distinct actual placed participants other than its living owner')
        expected=tuple(row.entity_id for row in field.spatial.placements if row.entity_id in roster
            and row.entity_id not in excluded
            and row.side_id==owner.side_id and battlefield_range(field,actor,row.entity_id) in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT))
        if type(self.targets) is not tuple or any(type(row) is not BeaconConditionTarget or not _same(row,replace(row)) for row in self.targets):
            raise TypeError('Beacon retains every actual immutable allied Condition source')
        if tuple(row.actor_id for row in self.targets)!=expected:
            raise ValueError('Beacon requires its owner and every actual current ally within Short')
        owner_conditions=next(row.conditions for row in self.targets if row.actor_id==actor)
        if not _same(owner_conditions,self.source.payment.source_request.actor_conditions):
            raise ValueError('Beacon cannot replace its actual paid owner Conditions')
        after=tuple(replace(row,conditions=row.conditions.without_condition(Condition.BROKEN))
            if Condition.BROKEN not in row.ongoing_conditions else row for row in self.targets)
        object.__setattr__(self,'after_broken',after)

    @property
    def owner_conditions_after_broken(self):
        return next(row.conditions for row in self.after_broken if row.actor_id==self.source.activation.actor_id)


@dataclass(frozen=True,slots=True)
class BeaconWillpowerSource:
    preparation:BeaconPreparation
    test:PrayerTestRequest
    actor_conditions:ConditionState

    def __post_init__(self):
        if type(self.preparation) is not BeaconPreparation or not _same(self.preparation,replace(self.preparation)):
            raise TypeError('Beacon Test retains its actual prior Broken removal')
        if type(self.test) is not PrayerTestRequest or not _same(self.test,replace(self.test)):
            raise TypeError('Beacon retains its actual prepared Willpower Test')
        activation=self.preparation.source.activation
        if (self.test.actor_id!=activation.actor_id or self.test.skill is not Skill.WILLPOWER
                or self.test.test.id!=activation.activation_action_id+':willpower'):
            raise ValueError('Beacon Test belongs to another actual actor, Skill or Prayer')
        if not _same(self.actor_conditions,self.preparation.owner_conditions_after_broken):
            raise ValueError('Beacon Willpower must follow its actual Broken removal')


@dataclass(frozen=True,slots=True)
class BeaconRallyResult:
    source:BeaconWillpowerSource
    test:PrayerTestResult
    selected_staggered_ids:tuple[str,...]
    after:tuple[BeaconConditionTarget,...]=field(init=False)

    def __post_init__(self):
        if type(self.source) is not BeaconWillpowerSource or not _same(self.source,replace(self.source)):
            raise TypeError('Beacon completion retains its ordered actual preparation')
        if type(self.test) is not PrayerTestResult or not _same(self.test,replace(self.test)) or self.test.source!=self.source.test:
            raise ValueError('Beacon completion changed its actual Willpower dice')
        ids=self.selected_staggered_ids
        if type(ids) is not tuple or any(type(actor) is not str or not actor.strip() for actor in ids):
            raise TypeError('Beacon selects actual distinct immutable allied target IDs')
        if len(set(ids))!=len(ids) or len(ids)>self.test.test.effective_successes:
            raise ValueError('Beacon cannot repeat a target or exceed actual Willpower successes')
        by_id={row.actor_id:row for row in self.source.preparation.after_broken}
        for actor in ids:
            if (actor not in by_id or not by_id[actor].conditions.has(Condition.STAGGERED)
                    or Condition.STAGGERED in by_id[actor].ongoing_conditions):
                raise ValueError('Beacon can remove only a selected actual removable allied Staggered')
        object.__setattr__(self,'after',tuple(replace(row,conditions=row.conditions.without_condition(Condition.STAGGERED))
            if row.actor_id in ids else row for row in self.source.preparation.after_broken))


@dataclass(frozen=True,slots=True)
class BeaconRallyHistory:
    events:tuple[BeaconRallyResult,...]=()

    def __post_init__(self):
        if type(self.events) is not tuple:raise TypeError('Beacon history retains exact actual results')
        slots=set();instances=set();tests=set()
        for event in self.events:
            if type(event) is not BeaconRallyResult or not _same(event,replace(event)):
                raise TypeError('Beacon history retains canonical actual applications')
            source=event.source.preparation.source
            slot=paid_prayer_slot_key(source)
            if slot in slots or source.activation.instance_id in instances or event.test.source.test.id in tests:
                raise ValueError('a Beacon actual paid slot, invocation or Test cannot repeat under aliases')
            slots.add(slot);instances.add(source.activation.instance_id);tests.add(event.test.source.test.id)

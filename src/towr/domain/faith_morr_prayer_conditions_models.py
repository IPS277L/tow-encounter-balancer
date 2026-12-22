"""Source-bound Prayer Conditions, without healing or replacing mortality."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_effect_source_models import paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_rally_prayer_models import BeaconRallyResult
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,WoundRestrictionEffect,WoundRestriction
from towr.domain.faith_timed_condition_models import AppliedBlazing
from towr.domain.faith_prayer_duration_models import PrayerTurnDeadline,validate_prayer_turn_deadline
from towr.domain.faith_prayer_condition_models import _same_deadline_origin

if TYPE_CHECKING:
    from towr.domain.pc_magic_models import PcMagicModifier
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
    from towr.domain.pc_melee_result_models import PcAttackProof,PcAttackerStaggerProof
    from towr.domain.npc_roster_models import NpcDefinition
    from towr.domain.pc_mount_companion_sources import MountCompanionProfile


class MorrBeaconPhase(str,Enum):
    BEFORE_TEST='before_test'
    AFTER_TEST='after_test'


@dataclass(frozen=True,slots=True)
class MorrBeaconConditionChange:
    result:BeaconRallyResult
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    phase:MorrBeaconPhase
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if type(self.result) is not BeaconRallyResult or not _same(replace(self.result),self.result):
            raise TypeError('Beacon recovery retains its complete paid preparation and actual Test')
        if type(self.target_id) is not str or not self.target_id.strip() or type(self.phase) is not MorrBeaconPhase:
            raise TypeError('Beacon recovery retains its exact target and ordered phase')
        _injury(self.previous_state)
        preparation=self.result.source.preparation
        rows=preparation.targets if self.phase is MorrBeaconPhase.BEFORE_TEST else preparation.after_broken
        row=next((row for row in rows if row.actor_id==self.target_id),None)
        if row is None:raise ValueError('Beacon recovery cannot borrow a target outside its actual allied area')
        actual=self.previous_state.conditions.conditions
        expected=row.conditions.conditions
        # The real non-Recover price can add Critically Injured to the praying
        # owner after payment preparation. No Condition recovery undoes it.
        extra=actual-expected
        if expected-actual or extra and (self.target_id!=preparation.source.activation.actor_id
                or extra!=frozenset((Condition.CRITICALLY_INJURED,))):
            raise ValueError('Beacon recovery changed its actual preceding Condition source')
        if (self.phase is MorrBeaconPhase.AFTER_TEST and self.target_id==preparation.source.activation.actor_id
                and type(self.previous_state) is CharacterInjuryState
                and any(type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                    for effect in self.previous_state.active_wound_effects)):
            raise ValueError('Beacon completion cannot skip the actual Willpower next-Test price')
        after=next(row for row in (preparation.after_broken if self.phase is MorrBeaconPhase.BEFORE_TEST
            else self.result.after) if row.actor_id==self.target_id)
        removed=expected-after.conditions.conditions
        allowed=Condition.BROKEN if self.phase is MorrBeaconPhase.BEFORE_TEST else Condition.STAGGERED
        if not removed<=frozenset((allowed,)):
            raise ValueError('Beacon recovery can remove only its current declared Condition')
        conditions=self.previous_state.conditions
        for condition in removed:conditions=conditions.without_condition(condition)
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))

    @property
    def battle_id(self):return self.result.source.preparation.source.activation.battle_id
    @property
    def application_key(self):return (*paid_prayer_slot_key(self.result.source.preparation.source),self.target_id)
    @property
    def source_id(self):
        return self.result.source.preparation.source.activation.activation_action_id+':beacon:'+self.target_id+':'+self.phase.value


def _blazing(application,target,previous):
    from towr.domain.faith_morr_death_models import _injury
    if type(application) is not AppliedBlazing or not _same(application,replace(application)):
        raise TypeError('Blazing Sun body change retains its complete canonical actual application')
    if type(target) is not str or not target.strip() or (target,Condition.BLINDED) not in application.cause_targets:
        raise ValueError('Blazing Sun body change requires its actual successfully affected creature')
    _injury(previous)


@dataclass(frozen=True,slots=True)
class MorrBlazingApplication:
    application:AppliedBlazing
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        _blazing(self.application,self.target_id,self.previous_state)
        before=dict(self.application.before_targets)[self.target_id]
        if not _same(before,self.previous_state.conditions):
            raise ValueError('Blazing Sun body application changed its actual preceding Conditions')
        after=dict(self.application.after_targets)[self.target_id]
        object.__setattr__(self,'state',replace(self.previous_state,conditions=after))

    @property
    def battle_id(self):return self.application.source.activation.battle_id
    @property
    def application_key(self):return (*paid_prayer_slot_key(self.application.source),self.target_id)
    @property
    def source_id(self):return self.application.source.activation.instance_id+':body:'+self.target_id


@dataclass(frozen=True,slots=True)
class MorrBlazingExpiry:
    application:AppliedBlazing
    deadline:PrayerTurnDeadline
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    magic_sources:tuple[PcMagicModifier,...]=()
    other_suns:tuple[tuple[AppliedBlazing,PrayerTurnDeadline],...]=()
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.injury_models import WoundConditionEffect
        from towr.domain.pc_magic_models import PcMagicModifier
        _blazing(self.application,self.target_id,self.previous_state)
        validate_prayer_turn_deadline(self.deadline)
        _same_deadline_origin(self.application.deadline,self.deadline)
        if not self.deadline.expired:raise ValueError('Blazing Sun cannot expire before its actual caster deadline')
        if type(self.magic_sources) is not tuple or type(self.other_suns) is not tuple:
            raise TypeError('Blazing expiry retains immutable independent source proofs')
        ids=set()
        for source in self.magic_sources:
            if (type(source) is not PcMagicModifier or not _same(source,replace(source))
                    or source.target_id!=self.target_id or source.condition is not Condition.BLINDED):
                raise ValueError('Blazing expiry cannot borrow an unrelated magic Condition source')
            if source.source_id in ids:raise ValueError('Blazing expiry cannot repeat an independent magic source')
            ids.add(source.source_id)
        slots={paid_prayer_slot_key(self.application.source)}
        for pair in self.other_suns:
            if type(pair) is not tuple or len(pair)!=2:raise TypeError('Blazing expiry retains actual other application/deadline pairs')
            other,deadline=pair
            _blazing(other,self.target_id,self.previous_state)
            validate_prayer_turn_deadline(deadline)
            _same_deadline_origin(other.deadline,deadline)
            if deadline.expired or other.source.activation.battle_id!=self.battle_id:
                raise ValueError('Blazing expiry cannot preserve an expired or foreign flash')
            slot=paid_prayer_slot_key(other.source)
            if slot in slots:raise ValueError('Blazing expiry cannot preserve its own or an aliased flash')
            slots.add(slot)
        wounds=(type(self.previous_state) is CharacterInjuryState and any(
            type(effect) is WoundConditionEffect and effect.condition is Condition.BLINDED
            for effect in self.previous_state.active_wound_effects))
        keep=bool(wounds or self.magic_sources or self.other_suns)
        conditions=(self.previous_state.conditions.with_condition(Condition.BLINDED) if keep
            else self.previous_state.conditions.without_condition(Condition.BLINDED))
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))

    @property
    def battle_id(self):return self.application.source.activation.battle_id
    @property
    def application_key(self):return (*paid_prayer_slot_key(self.application.source),self.target_id)
    @property
    def source_id(self):return self.application.source.activation.instance_id+':expiry:'+self.target_id


@dataclass(frozen=True,slots=True)
class DrownedOrdinaryStaggerSource:
    """A real separate Attack application; repeated price is not a new cause."""
    attack:PcAttackProof
    target_id:str
    miss_ack:PcAttackerStaggerProof|None=None

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcAttackProof,PcAttackerStaggerProof
        from towr.domain.condition_models import StaggerOutcome
        from towr.domain.faith_morr_attack_conditions_models import _wound_source
        if type(self.attack) is not PcAttackProof or not _same(self.attack,replace(self.attack)):
            raise TypeError('independent Staggered retains its actual admitted Attack evidence')
        kernel=self.attack.request.kernel_request;result=self.attack.execution.resolution
        _wound_source(kernel,result)
        if self.miss_ack is None:
            if (self.target_id!=kernel.target_id or result.stagger is None
                    or result.stagger.outcome is not StaggerOutcome.CONDITION_ADDED):
                raise ValueError('independent Staggered requires a real new ordinary target application')
        elif (type(self.miss_ack) is not PcAttackerStaggerProof or not _same(self.miss_ack,replace(self.miss_ack))
                or self.target_id!=self.attack.request.actor_id or kernel.attack.attacker_is_staggered
                or self.miss_ack.source not in result.follow_ups):
            raise ValueError('independent miss Staggered requires its actual first application and acknowledgement')

    @property
    def source_id(self):return self.attack.request.id+(':miss-staggered' if self.miss_ack is not None else ':target-staggered')


def _drowned(effect,previous):
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
    from towr.domain.faith_morr_death_models import _injury
    if type(effect) is not PcDrownedPrayerEffect or not _same(effect,replace(effect)) or not effect.result.successful:
        raise TypeError('Drowned body source retains its actual successful paid Opposed/impact effect')
    _injury(previous)


def _drowned_deadline(effect,deadline):
    validate_prayer_turn_deadline(deadline)
    _same_deadline_origin(effect.result.deadline,deadline)


class MorrDrownedPhase(str,Enum):
    BEFORE_WOUND='before_wound'
    BEFORE_DEFEAT='before_defeat'
    WITHOUT_WOUND='without_wound'


@dataclass(frozen=True,slots=True)
class MorrDrownedConditions:
    effect:PcDrownedPrayerEffect
    previous_state:CharacterInjuryState|ProfileInjuryState
    phase:MorrDrownedPhase
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        _drowned(self.effect,self.previous_state)
        if type(self.phase) is not MorrDrownedPhase:raise TypeError('Drowned body source retains its ordered impact phase')
        request=self.effect.impact_request;impact=self.effect.impact
        before=request.target_state
        if self.phase is MorrDrownedPhase.BEFORE_WOUND:
            if impact.pending_character_wound is not None:after=impact.pending_character_wound.source_request.wound.state
            elif impact.profile_wound is not None:
                from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
                after=profile_wound_request_for_impact(request,
                    replace(request.target_state,conditions=impact.stagger.state)).state
            else:raise ValueError('Drowned pre-Wound phase requires its real pending health source')
        elif self.phase is MorrDrownedPhase.BEFORE_DEFEAT:
            if impact.minion_stagger_defeat is None:
                raise ValueError('Drowned pre-defeat phase requires its actual printed Minion cause')
            after=before if impact.stagger is None else replace(before,conditions=impact.stagger.state)
        else:
            if impact.character_wound is not None or impact.profile_wound is not None or impact.minion_stagger_defeat is not None:
                raise ValueError('Drowned condition-only phase cannot consume a health/defeat source')
            after=impact.state
        if not _same(before,self.previous_state):raise ValueError('Drowned Conditions changed their actual after-Test body prefix')
        if not _same(replace(after,conditions=before.conditions),before):
            raise ValueError('Drowned condition receipt cannot apply a Wound, death or heal')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.effect.result.source.target_id
    @property
    def battle_id(self):return self.effect.source.activation.battle_id
    @property
    def source_id(self):return self.effect.source.activation.instance_id+':conditions:'+self.phase.value


@dataclass(frozen=True,slots=True)
class MorrDrownedProfileAftermath:
    effect:PcDrownedPrayerEffect
    definition:NpcDefinition
    previous_state:ProfileInjuryState
    companion_profile:MountCompanionProfile|None=None
    state:ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.npc_roster_models import NpcDefinition
        _drowned(self.effect,self.previous_state)
        impact=self.effect.impact
        if impact.profile_wound is None:
            raise ValueError('Drowned profile aftermath requires its actual already applied health result')
        expected=impact.profile_wound.state
        if self.effect.owns_staggered:
            expected=replace(expected,conditions=expected.conditions.with_condition(Condition.STAGGERED))
        if not _same(self.previous_state,expected):
            raise ValueError('Drowned profile aftermath changed its health result or retained ongoing cause')
        if type(self.definition) is not NpcDefinition or not _same(self.definition,replace(self.definition)):
            raise TypeError('Drowned profile aftermath retains its complete actual NPC definition')
        if self.companion_profile is not None:
            from towr.domain.pc_mount_companion_sources import MountCompanionProfile
            from towr.domain.pc_companion_effect_models import companion_wound_band_injury
            if (type(self.companion_profile) is not MountCompanionProfile
                    or not _same(self.companion_profile.definition,self.definition)):
                raise ValueError('Drowned companion aftermath changed its actual source profile')
            after=companion_wound_band_injury(self.companion_profile,self.previous_state)
        else:
            from towr.domain.pc_npc_wound_models import (
                official_profile_wound_state,elf_merchant_profile_wound_state,
                pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state,
            )
            after=self.previous_state
            for apply in (official_profile_wound_state,elf_merchant_profile_wound_state,
                    pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state):
                after=apply(self.definition,after,impact.profile_wound.state_change)
            from towr.domain.pc_npc_distraction_models import BREWGUARD_DEFINITION_ID
            from towr.domain.pc_npc_wound_models import _first_wound
            if self.definition.id==BREWGUARD_DEFINITION_ID and _first_wound(impact.profile_wound.state_change):
                from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
                validate_pc_book_npc_definition(self.definition)
                after=replace(after,conditions=after.conditions.with_condition(Condition.DISTRACTED))
        if not _same(replace(after,conditions=self.previous_state.conditions),self.previous_state):
            raise ValueError('Drowned profile aftermath cannot change its actual Wounds or death')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.effect.result.source.target_id
    @property
    def battle_id(self):return self.effect.source.activation.battle_id
    @property
    def source_id(self):return self.effect.source.activation.instance_id+':profile-aftermath:'+self.target_id


@dataclass(frozen=True,slots=True)
class MorrDrownedDistractionExpiry:
    """The real confirmed focus death removes only its owned Distracted cause."""
    source: 'PcMeleeState'
    proof: 'PcNpcDistractionExpiredProof'

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        from towr.domain.pc_npc_distraction_models import (
            PcNpcDistractionExpiredProof,PcNpcDrownedDistractionSource,expected_pc_npc_distraction_expiry,
        )
        if type(self.source) is not PcMeleeState or type(self.proof) is not PcNpcDistractionExpiredProof:
            raise TypeError('Drowned distraction expiry retains its actual before-frame and typed proof')
        validate_pc_melee_state_source(self.source)
        if (type(self.proof.source) is not PcNpcDrownedDistractionSource
                or not _same(self.proof,expected_pc_npc_distraction_expiry(self.source))):
            raise ValueError('Drowned distraction expiry lost its actual paid source or confirmed focus death')

    @property
    def target_id(self):return self.proof.source.actor_id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
    @property
    def state(self):
        if self.proof.injury is not None:return self.proof.injury
        return replace(self.previous_state,
            conditions=self.previous_state.conditions.without_condition(Condition.DISTRACTED))
    @property
    def source_id(self):
        return self.proof.source.source_id+':distraction-expiry:'+self.proof.death_source_id


@dataclass(frozen=True,slots=True)
class MorrDrownedMinionDefeat:
    effect:PcDrownedPrayerEffect
    previous_state:ProfileInjuryState

    def __post_init__(self):
        from towr.domain.injury_models import ProfileInjuryState
        _drowned(self.effect,self.previous_state)
        if self.effect.impact.minion_stagger_defeat is None or type(self.previous_state) is not ProfileInjuryState:
            raise ValueError('Drowned non-Wound defeat requires its actual printed Profile cause')
        expected=self.effect.impact_request.target_state
        if self.effect.impact.stagger is not None:
            expected=replace(expected,conditions=self.effect.impact.stagger.state)
        if not _same(expected,self.previous_state):
            raise ValueError('Drowned non-Wound defeat changed its actual preceding Conditions/health')

    @property
    def target_id(self):return self.effect.result.source.target_id
    @property
    def battle_id(self):return self.effect.source.activation.battle_id
    @property
    def state(self):return self.effect.impact.minion_stagger_defeat.state
    @property
    def source_id(self):return self.effect.impact.minion_stagger_defeat.request_id
    @property
    def cause_key(self):return ('drowned-minion',self.source_id)
    @property
    def fatal(self):
        from towr.domain.injury_models import MinionStaggerDefeatOutcome
        return self.effect.impact.minion_stagger_defeat.cause.outcome is MinionStaggerDefeatOutcome.DESTROYED


@dataclass(frozen=True,slots=True)
class MorrDrownedOngoing:
    """Retain an existing active cause through another rule's body update."""
    effect:PcDrownedPrayerEffect
    deadline:PrayerTurnDeadline
    previous_state:CharacterInjuryState|ProfileInjuryState
    observation_id:str
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        _drowned(self.effect,self.previous_state);_drowned_deadline(self.effect,self.deadline)
        if not self.effect.owns_staggered or self.deadline.expired:
            raise ValueError('Drowned retention requires its actual still ongoing Staggered cause')
        if type(self.observation_id) is not str or not self.observation_id.strip():
            raise TypeError('Drowned retention needs its actual native observation identity')
        object.__setattr__(self,'state',replace(self.previous_state,
            conditions=self.previous_state.conditions.with_condition(Condition.STAGGERED)))

    @property
    def target_id(self):return self.effect.result.source.target_id
    @property
    def battle_id(self):return self.effect.source.activation.battle_id
    @property
    def source_id(self):return self.observation_id


@dataclass(frozen=True,slots=True)
class MorrDrownedExpiry:
    effect:PcDrownedPrayerEffect
    deadline:PrayerTurnDeadline
    previous_state:CharacterInjuryState|ProfileInjuryState
    ordinary_sources:tuple[DrownedOrdinaryStaggerSource,...]=()
    other_prayers:tuple[tuple[PcDrownedPrayerEffect,PrayerTurnDeadline],...]=()
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.injury_models import WoundConditionEffect
        _drowned(self.effect,self.previous_state);_drowned_deadline(self.effect,self.deadline)
        if not self.deadline.expired:raise ValueError('Drowned expiry requires its real queued target deadline')
        if type(self.ordinary_sources) is not tuple or type(self.other_prayers) is not tuple:
            raise TypeError('Drowned expiry retains immutable independent cause proofs')
        ids=set()
        for source in self.ordinary_sources:
            if (type(source) is not DrownedOrdinaryStaggerSource or not _same(source,replace(source))
                    or source.target_id!=self.target_id or source.source_id in ids):
                raise ValueError('Drowned expiry changed or repeated an independent actual Stagger source')
            ids.add(source.source_id)
        slots={paid_prayer_slot_key(self.effect.source)}
        for pair in self.other_prayers:
            if type(pair) is not tuple or len(pair)!=2:raise TypeError('Drowned expiry retains other effect/deadline pairs')
            other,deadline=pair
            _drowned(other,self.previous_state);_drowned_deadline(other,deadline)
            slot=paid_prayer_slot_key(other.source)
            if (deadline.expired or not other.owns_staggered or other.result.source.target_id!=self.target_id
                    or other.source.activation.battle_id!=self.battle_id or slot in slots):
                raise ValueError('Drowned expiry cannot preserve a foreign, expired or aliased condition cause')
            slots.add(slot)
        wounds=(type(self.previous_state) is CharacterInjuryState and any(type(effect) is WoundConditionEffect
            and effect.condition is Condition.STAGGERED for effect in self.previous_state.active_wound_effects))
        keep=bool(wounds or self.ordinary_sources or self.other_prayers)
        if not self.effect.owns_staggered:conditions=self.previous_state.conditions
        else:conditions=(self.previous_state.conditions.with_condition(Condition.STAGGERED) if keep
            else self.previous_state.conditions.without_condition(Condition.STAGGERED))
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))

    @property
    def target_id(self):return self.effect.result.source.target_id
    @property
    def battle_id(self):return self.effect.source.activation.battle_id
    @property
    def source_id(self):return self.effect.source.activation.instance_id+':expiry:'+self.target_id

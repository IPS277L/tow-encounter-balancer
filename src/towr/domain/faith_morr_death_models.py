"""C36A: actual mortal causes under Stay Morr's Hand, PG1.4 VII145.

Canonical injury results remain intact. This separate chronological owner
projects living injury while contact protects it, then executes any unhealed
mortal cause on release. It neither rolls again nor heals/resurrects a target.
These explicit source families do not claim every possible death/healing path.
"""
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING
from towr.domain.resolution_models import KernelAttackRequest, ResolutionResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.critical_injury_models import CriticalInjuryTestResult
from towr.domain.faith_morr_profile_critical_models import MorrProfileCriticalTest
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_contact_models import MorrContactLedger,observe_morr_contact
from towr.domain.faith_morr_protection_models import MorrProtectionGrant
from towr.domain.faith_morr_medical_models import MorrWoundTreatment,MorrMedicalSuppression
from towr.domain.faith_morr_tool_recover_models import MorrToolRecover
from towr.domain.faith_morr_inventory_recover_models import MorrInventoryRecover
from towr.domain.faith_morr_potion_models import MorrPotionSunset
from towr.domain.faith_morr_ranged_action_models import MorrRangedAction
from towr.domain.faith_morr_inventory_preparation_models import MorrInventoryPreparation
from towr.domain.faith_morr_prayer_healing_models import MorrPrayerHealing
from towr.domain.faith_morr_miracle_models import MorrMiracleHealing,MorrTerminalMiracleRestoration
from towr.domain.pc_miracle_end_models import MorrMiracleLifeEnd
from towr.domain.faith_morr_miscast_models import MorrCatastrophicMiscast
from towr.domain.pc_pit_of_despair_models import MorrPitDeath
from towr.domain.pc_necromancy_models import MorrNecromanticDestruction
from towr.domain.pc_curse_of_years_models import MorrAgeingExpiry
from towr.domain.pc_vitae_models import MorrVitaeTreatment
from towr.domain.pc_vampire_models import MorrVampireFeeding
from towr.domain.faith_morr_magic_models import MorrMagicConditions,MorrMagicProfileWound,MorrMagicMinionDefeat,MorrPettyConditionChange,MorrStaunchWound,MorrNecromancyHeal,MorrBigSmartz
from towr.domain.faith_morr_distraction_models import MorrNpcDistractionExpiry
from towr.domain.faith_morr_last_rites_models import MorrLastRitesDestruction,MorrLastRitesProfileAftermath
from towr.domain.faith_morr_justice_models import MorrJusticeDefenceless
from towr.domain.faith_morr_hoarfrost_models import MorrHoarfrostCondition
from towr.domain.faith_morr_talent_price_models import MorrWildAttackPrice
from towr.domain.faith_morr_cleaving_models import MorrCleavingConditions,MorrCleavingMinionDefeat
from towr.domain.faith_morr_npc_effect_models import (
    MorrNpcTraitBody,MorrNpcWaveConditions,MorrNpcWaveMinionDefeat,MorrNpcWaveProfileWound,
    MORR_NPC_EFFECT_CONDITIONS,MORR_NPC_EFFECT_INJURIES,validate_npc_effect_prefix,
)
from towr.domain.faith_morr_ailment_models import MorrAilmentConditions,MorrAilmentRetention
from towr.domain.faith_morr_bitter_models import MorrBitterStaggerConditions,MorrBitterProfileWound,BitterNpcDefeatSource
from towr.domain.faith_morr_hatred_models import MorrHatredConditions
from towr.domain.faith_morr_glamourweave_models import MorrGlamourweaveCondition
from towr.domain.pc_enchanted_drinks_models import MorrEnchantedDrink
from towr.domain.pc_silver_horn_models import MorrSilverHorn
from towr.domain.pc_riposte_models import MorrRiposteConditions
from towr.domain.faith_morr_sigmar_models import MorrSigmarRecovery
from towr.domain.faith_morr_steer_clear_models import MorrSteerClear
from towr.domain.faith_morr_hold_line_models import MorrHoldLineRecovery
from towr.domain.faith_morr_interceptor_models import MorrInterceptorTerrain
from towr.domain.faith_morr_vow_models import MorrQuestingRecovery,MorrGiveGroundConditions,MorrConditionRecovery
from towr.domain.faith_morr_terrain_models import MorrTerrainTraversal
from towr.domain.faith_morr_battlefield_models import MorrBattlefieldAction
from towr.domain.faith_morr_portal_models import MorrPortalConditionChange
from towr.domain.faith_morr_portal_manoeuvre_models import MorrPortalAthletics
from towr.domain.faith_morr_portal_give_ground_models import (MorrPortalGiveGroundConditions,MorrPortalGiveGroundProfileWound,
    MorrPortalGiveGroundCompletion,MorrPortalGiveGroundProfileAftermath)
from towr.domain.faith_morr_falling_models import MorrFallingConditions
from towr.domain.faith_morr_hazard_models import MorrHazardProfileWound,HazardNpcDefeatSource
from towr.domain.faith_morr_hazard_price_models import (
    MorrHazardStaggerConditions,MorrHazardPriceWound,MorrHazardMinionDefeat,MorrHazardTailConditions,MorrHazardProfileAftermath,
)
MORR_HAZARD_INJURIES=(MorrHazardProfileWound,MorrHazardPriceWound,MorrHazardMinionDefeat)
MORR_HAZARD_CONDITIONS=(MorrHazardStaggerConditions,MorrHazardTailConditions,MorrHazardProfileAftermath)
from towr.domain.faith_morr_martyr_models import (
    MorrMartyrProfileWound,MorrMartyrOriginalConditions,MorrMartyrProfileAftermath,
)
MORR_MARTYR_CONDITIONS=(MorrMartyrOriginalConditions,MorrMartyrProfileAftermath)

from towr.domain.faith_morr_give_ground_models import MorrBitterGiveGroundConditions
from towr.domain.faith_morr_surgery_models import MorrSurgeryRisk
from towr.domain.faith_morr_recover_models import MorrStandardRecover
from towr.domain.faith_morr_fire_models import MorrFireRecovery
from towr.domain.faith_morr_miss_models import MorrMissStagger
from towr.domain.faith_morr_expiry_models import MorrWoundEffectExpiry,MorrActionlessWoundExpiry
from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
from towr.domain.faith_morr_test_models import MorrTestConsumption
from towr.domain.faith_morr_distraction_models import MorrDistraction
from towr.domain.faith_morr_help_models import MorrAlliesInArms
from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind,MorrNpcShieldRecovery
from towr.domain.faith_morr_attack_conditions_models import MorrAttackConditions
from towr.domain.faith_morr_profile_ack_models import MorrProfileAcknowledgement
from towr.domain.faith_morr_prayer_conditions_models import (
    MorrBeaconConditionChange,MorrBeaconPhase,MorrBlazingApplication,MorrBlazingExpiry,
    MorrDrownedConditions,MorrDrownedOngoing,MorrDrownedExpiry,MorrDrownedProfileAftermath,MorrDrownedMinionDefeat,MorrDrownedDistractionExpiry,
)
from towr.domain.faith_morr_consciousness_models import MorrConsciousnessChange
from towr.domain.faith_morr_wound_follow_up_models import (
    MorrWoundEndurance,MorrWoundChoice,MorrBodyConsequence,MorrTerminalClutch,MORR_WOUND_FOLLOW_UPS,
)
from towr.domain.faith_terminal_wound_models import MorrTerminalWoundFacts,MorrTerminalPrayerRestoration
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind
from towr.domain.faith_prayer_action_models import FaithPrayerActionResult
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,ProfileWoundRequest,ProfileWoundResult,LastRitesMinionDestructionCause,
    validate_character_wound_result_provenance,validate_profile_wound_result_provenance,
    validate_fixed_character_wound_result_provenance,
)
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.potion_models import heal_potion_wound
from towr.domain.recover_models import (
    RecoverActionExecutionResult,RecoverMode,RecoverStandardResult,_expected_recover_execution,
)
from towr.domain.surgery_failure_resolution_models import SurgeryDisfigurement
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionResult,CharacterWoundLifecycleOutcome,
    FixedCharacterWoundLifecycleCompletionResult,
)
from towr.rules.wound_lifecycle_resolution import (
    complete_character_wound_lifecycle,complete_fixed_character_wound_lifecycle,
)


MORR_DEFERRED_DEATH_RULE_ID='RULE-FAITH-003:stay-morrs-hand-deferred-death'


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty identifier')


def _mortal_applications(bank,returned):
    from towr.domain.pc_miracle_life_models import MorrReturnedBodyApplication,current_morr_return
    from towr.domain.faith_prayer_test_models import _same
    for application in bank:
        if type(application) is not MorrReturnedBodyApplication:continue
        actual=None if returned is None else current_morr_return(returned.source.history,returned.target_id)
        if actual is None or not _same(application.proof,actual[0]) or application.return_index!=actual[1]:
            raise ValueError('mortality cannot borrow the body of another returned life')
    return tuple(row for row in bank if type(row) is MorrTerminalWoundApplication)


def _injury(state):
    if type(state) not in (CharacterInjuryState,ProfileInjuryState):
        raise TypeError('Morr mortality retains its actual typed injury source')
    if type(state.conditions) is not ConditionState or type(state.conditions.conditions) is not frozenset:
        raise TypeError('Morr mortality retains exact immutable Conditions')
    replace(state.conditions)
    if type(state) is CharacterInjuryState:
        if type(state.wounds) is not tuple or type(state.active_wound_effects) is not tuple:
            raise TypeError('Morr mortality retains immutable Wounds and effects')
        for row in (*state.wounds,*state.active_wound_effects):replace(row)
    if replace(state)!=state:raise ValueError('Morr injury source differs from its canonical facts')


@dataclass(frozen=True,slots=True)
class MorrCharacterWound:
    completion:CharacterWoundLifecycleCompletionResult
    attack_source:tuple[KernelAttackRequest,ResolutionResult]|None=field(default=None,kw_only=True)
    blast_source:'tuple[PcMeleeState,PcWeaponHazardProof]|None'=field(default=None,kw_only=True,repr=False)
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        if type(self.completion) is not CharacterWoundLifecycleCompletionResult:
            raise TypeError('Morr table death requires its actual completed Wound lifecycle')
        source=self.completion.source_request
        replace(source.roll.source_request.wound)
        replace(source.roll.source_request)
        replace(source.roll)
        validate_character_wound_result_provenance(source.roll.source_request.wound,source.roll.wound_result)
        replace(source)
        if replace(self.completion)!=self.completion or complete_character_wound_lifecycle(source)!=self.completion:
            raise ValueError('Morr mortal Wound changed its actual canonical lifecycle')
        after=self.completion.state
        if self.attack_source is not None and self.blast_source is not None:
            raise ValueError('Morr Wound retains only its actual direct or blast source')
        if self.attack_source is not None:
            if (type(self.attack_source) is not tuple or len(self.attack_source)!=2
                    or type(self.attack_source[0]) is not KernelAttackRequest
                    or type(self.attack_source[1]) is not ResolutionResult):
                raise TypeError('Morr Wound retains its exact Attack source and result')
            kernel,result=self.attack_source
            direct=result.pending_character_wound==source.roll
            deferred=result.deferred_character_wound
            retained=(deferred is not None and deferred.source_request==source.roll.source_request)
            if kernel.target_id!=self.target_id or not (direct or retained):
                raise ValueError('Morr Wound conditions belong to another actual Attack')
            if direct:
                from towr.domain.faith_morr_attack_conditions_models import _wound_source
                _wound_source(kernel,result)
            else:
                from towr.domain.pc_martyr_models import canonical_pc_deferred_kernel
                canonical_pc_deferred_kernel(kernel,result)
            from towr.domain.pc_hit_condition_models import expected_pc_attack_wound_conditions
            if self.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED:
                after=expected_pc_attack_wound_conditions(kernel,after)[0]
        if self.blast_source is not None:
            before,proof=self.blast_source
            from towr.domain.pc_melee_result_models import PcMeleeState
            from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, weapon_hazard_attack_wound_source
            from towr.domain.pc_hit_condition_models import pc_blast_wound_source, expected_pc_attack_wound_conditions
            if type(before) is not PcMeleeState or type(proof) is not PcWeaponHazardProof:
                raise ValueError('Morr blast Wound needs its actual preceding Hazard proof')
            kernel=weapon_hazard_attack_wound_source(before,proof)
            actual=pc_blast_wound_source(before,source.roll)
            if kernel is None or actual is None or actual[0]!=proof:
                raise ValueError('Morr blast Wound changed its actual primary attack and roll')
            if self.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED:
                after=expected_pc_attack_wound_conditions(kernel,after)[0]
        object.__setattr__(self,'state',after)
        _injury(self.previous_state);_injury(self.state)
        if self.previous_state.dead:
            raise ValueError('Morr requires the actual Wound transition of a previously living target')

    @property
    def target_id(self):return self.completion.source_request.roll.source_request.target_id
    @property
    def previous_state(self):return self.completion.source_request.roll.source_request.wound.state
    @property
    def cause_key(self):return ('wound',self.completion.source_request.roll.source_request.wound.id)
    @property
    def source_id(self):return self.completion.request_id
    @property
    def wound_sequence(self):
        return (self.completion.wound_result.state.wounds[-1].sequence
            if self.completion.wound_result.wound_accepted else None)
    @property
    def fatal(self):return self.state.dead


@dataclass(frozen=True,slots=True)
class MorrFixedCharacterWound:
    """Canonical named-entry lifecycle, retaining its actual source without dice.

    This legacy lifecycle has no Fate stage. Fixed-entry Wounds with an actual
    Near Miss use the ordinary lifecycle and MorrCharacterWound instead.
    """
    completion:FixedCharacterWoundLifecycleCompletionResult

    def __post_init__(self):
        if type(self.completion) is not FixedCharacterWoundLifecycleCompletionResult:
            raise TypeError('Morr fixed Wound requires its actual completed fixed lifecycle')
        source=self.completion.source_request
        replace(source.pending.source_request.wound)
        replace(source.pending.source_request)
        validate_fixed_character_wound_result_provenance(
            source.pending.source_request.wound,source.pending.wound_result)
        replace(source.pending);replace(source)
        if (replace(self.completion)!=self.completion
                or complete_fixed_character_wound_lifecycle(source)!=self.completion):
            raise ValueError('Morr fixed Wound changed its actual canonical lifecycle')
        _injury(self.previous_state);_injury(self.state)
        if self.previous_state.dead:
            raise ValueError('Morr fixed Wound requires a previously living target')

    @property
    def target_id(self):return self.completion.source_request.pending.source_request.target_id
    @property
    def previous_state(self):return self.completion.source_request.pending.source_request.wound.state
    @property
    def state(self):return self.completion.state
    @property
    def cause_key(self):return ('wound',self.completion.source_request.pending.source_request.wound.id)
    @property
    def source_id(self):return self.completion.request_id
    @property
    def wound_sequence(self):return self.completion.wound_result.state.wounds[-1].sequence
    @property
    def fatal(self):return self.state.dead


@dataclass(frozen=True,slots=True)
class MorrCriticalTest:
    result:CriticalInjuryTestResult

    def __post_init__(self):
        if type(self.result) is not CriticalInjuryTestResult:
            raise TypeError('Morr critical death requires its actual critical Endurance result')
        replace(self.result.source_request);replace(self.result.test)
        if replace(self.result)!=self.result:raise ValueError('Morr critical result changed its canonical transition')
        _injury(self.previous_state);_injury(self.state)
        if self.previous_state.dead:
            raise ValueError('Morr critical source must belong to a previously living target')

    @property
    def target_id(self):return self.result.source_request.actor_id
    @property
    def previous_state(self):return self.result.source_request.state
    @property
    def state(self):return self.result.state
    @property
    def cause_key(self):return ('critical',self.result.source_request.test_id)
    @property
    def source_id(self):return self.result.source_request.id
    @property
    def fatal(self):return self.state.dead


@dataclass(frozen=True,slots=True)
class MorrProfileWound:
    target_id:str
    request:ProfileWoundRequest
    result:ProfileWoundResult
    decision:MinionDefeatDecision|None=None
    blast_source:'tuple[PcMeleeState,PcWeaponHazardProof]|None'=field(default=None,kw_only=True,repr=False)
    state:ProfileInjuryState=field(init=False)

    def __post_init__(self):
        _id(self.target_id,'Morr Profile Wound target')
        if type(self.request) is not ProfileWoundRequest or type(self.result) is not ProfileWoundResult:
            raise TypeError('Morr Profile Wound requires its actual full source/result')
        replace(self.request);replace(self.result)
        validate_profile_wound_result_provenance(self.request,self.result)
        if (self.result.state.defeated and self.result.wounds_inflicted==0
                and self.request.living_profile_harm is not None):
            if self.decision is not None:
                raise ValueError('a negated further Profile Wound cannot invent a new defeat disposition')
        elif self.result.state.defeated:
            if self.decision is None:raise ValueError('actual profile defeat requires its own GM disposition')
            _decision(self.decision)
            if self.decision.target_id!=self.target_id:
                raise ValueError('profile disposition belongs to another actual target')
            if self.decision.disposition is NpcDefeatDisposition.KILLED and self.result.wounds_inflicted<1:
                raise ValueError('a negated Profile Wound cannot invent a killing event')
            if self.request.decapitation_cause is not None and (
                    self.request.decapitation_cause.target_id!=self.target_id
                    or self.decision.disposition is not NpcDefeatDisposition.KILLED):
                raise ValueError('actual profile Decapitation cannot change its target or become a nonlethal defeat')
        elif self.decision is not None:
            raise ValueError('an undefeated profile cannot carry an invented defeat disposition')
        after=self.result.state
        if self.blast_source is not None:
            before,proof=self.blast_source
            from towr.domain.pc_melee_result_models import PcMeleeState
            from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, weapon_hazard_attack_wound_source
            from towr.domain.pc_hit_condition_models import expected_pc_attack_wound_conditions
            if (type(before) is not PcMeleeState or type(proof) is not PcWeaponHazardProof
                    or proof.request.actor_id!=self.target_id
                    or proof.result.profile_wound!=self.result or self.result.request_id!=proof.request.id+':wound'):
                raise ValueError('Morr blast Wound must retain its actual primary Hazard result')
            kernel=weapon_hazard_attack_wound_source(before,proof)
            if kernel is None or not self.result.wounds_inflicted:
                raise ValueError('Morr blast effect needs an accepted primary Wound')
            after=expected_pc_attack_wound_conditions(kernel,after)[0]
        object.__setattr__(self,'state',after)

    @property
    def previous_state(self):
        permission=self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state
    @property
    def cause_key(self):return ('profile',self.request.id)
    @property
    def source_id(self):return self.request.id
    @property
    def fatal(self):
        return (self.result.wounds_inflicted>0 and self.decision is not None
            and self.decision.disposition is NpcDefeatDisposition.KILLED)


def _decision(value):
    if type(value) is not MinionDefeatDecision or type(value.gm_approved) is not bool:
        raise TypeError('Morr profile disposition retains its exact GM decision')
    replace(value)
    if not value.gm_approved:raise ValueError('Morr cannot infer death without actual GM approval')


@dataclass(frozen=True,slots=True)
class MorrPotionHealing:
    """One actual paid GM90 Recover; no arbitrary IDs declare a cause cured.

    The existing potion owner supports resolved rows1–23. This is an execution
    boundary, not a universal book prohibition on supernatural healing of
    grievous injuries kept alive by Morr. Other heal owners remain to connect.
    """
    recover:RecoverActionExecutionResult
    other_condition_sources:frozenset[Condition]=frozenset()
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        if type(self.recover) is not RecoverActionExecutionResult:
            raise TypeError('Morr healing requires an actual paid Healing Potion Recover')
        replace(self.recover)
        request=self.recover.source_request
        if request.healing_potion is None or request.mode is not RecoverMode.STANDARD:
            raise ValueError('Morr healing cannot replace a real Potion source with a generic Recover')
        replace(request.healing_potion)
        if type(self.recover.resolution) is not RecoverStandardResult:
            raise TypeError('Morr Potion healing retains its actual standard Recover result')
        if _expected_recover_execution(request,self.recover.resolution)!=self.recover:
            raise ValueError('Morr Potion source changed its actual action expenditure')
        if type(self.other_condition_sources) is not frozenset or any(type(c) is not Condition for c in self.other_condition_sources):
            raise TypeError('Morr healing retains explicit independent Condition sources')
        body=request.healing_potion.injury
        for change in self.recover.resolution.condition_changes:
            if change.entity_id==request.actor_id:
                if change.previous_conditions!=body.conditions:
                    raise ValueError('Morr Potion Recover changed its actual pre-healing Conditions')
                body=replace(body,conditions=change.conditions)
        object.__setattr__(self,'state',heal_potion_wound(body,request.healing_potion.wound_sequence,
            self.other_condition_sources))

    @property
    def target_id(self):return self.recover.source_request.actor_id
    @property
    def previous_state(self):return self.recover.source_request.healing_potion.injury
    @property
    def source_id(self):return self.recover.request_id
    @property
    def wound_sequence(self):return self.recover.source_request.healing_potion.wound_sequence
    @property
    def remaining_item(self):
        item=self.recover.source_request.healing_potion.item
        return replace(item,quantity=item.quantity-1) if item.quantity>1 else None


MorrInjuryReceipt=(MorrNpcWaveMinionDefeat|MorrNpcWaveProfileWound|MorrCharacterWound|MorrFixedCharacterWound|MorrCriticalTest|MorrProfileCriticalTest|MorrProfileWound|MorrMagicProfileWound|MorrMagicMinionDefeat|MorrLastRitesDestruction
    |MorrSurgeryRisk|MorrCatastrophicMiscast|MorrPitDeath|MorrNecromanticDestruction|MorrBitterProfileWound|MorrCleavingMinionDefeat|MorrDrownedMinionDefeat|MorrPortalGiveGroundProfileWound|MorrHazardProfileWound|MorrHazardPriceWound|MorrHazardMinionDefeat|MorrMartyrProfileWound)


@dataclass(frozen=True,slots=True)
class MorrTerminalWoundApplication:
    """Actual terminal Wound plus the scene's explicit C38 physical outcome."""
    source:MorrCharacterWound|MorrFixedCharacterWound
    facts:MorrTerminalWoundFacts
    restoration:MorrTerminalPrayerRestoration|MorrTerminalMiracleRestoration|None=field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.source) not in (MorrCharacterWound,MorrFixedCharacterWound):
            raise TypeError('terminal anatomy retains its complete actual Character Wound source')
        if replace(self.source)!=self.source or not self.source.fatal:
            raise ValueError('terminal anatomy requires its actual accepted fatal Wound')
        if type(self.facts) is not MorrTerminalWoundFacts or replace(self.facts)!=self.facts:
            raise TypeError('terminal anatomy requires its full explicit GM facts')
        if (self.facts.target_id!=self.source.target_id or self.source.wound_sequence is None
                or not self.facts.matches_wound(self.source.state.wounds[self.source.wound_sequence-1])):
            raise ValueError('terminal anatomy differs from its actual target or Wounds Table entry')
        if self.restoration is not None:
            if type(self.restoration) not in (MorrTerminalPrayerRestoration,MorrTerminalMiracleRestoration) or replace(self.restoration)!=self.restoration:
                raise TypeError('terminal anatomy retains its actual complete Prayer or Miracle restoration')
            if self.restoration.original_facts!=self.facts or self.restoration.wound_sequence!=self.wound_sequence:
                raise ValueError('restoration cannot replace a different terminal application')

    @property
    def wound_sequence(self):return self.source.wound_sequence

    @property
    def current_facts(self):return self.facts if self.restoration is None else self.restoration


def _cleared(cause,healing):
    if type(cause) in (MorrCharacterWound,MorrFixedCharacterWound):
        sequence=cause.wound_sequence
        return (sequence==healing.wound_sequence and healing.state.wounds[sequence-1].healed)
    if type(healing) is MorrNecromancyHeal and type(cause) in (MorrProfileWound,MorrMagicProfileWound,
            MorrHazardProfileWound,MorrMartyrProfileWound,MorrNpcWaveProfileWound):
        return type(healing.state) is ProfileInjuryState and not healing.state.defeated
    if type(cause) in (MorrCriticalTest,MorrProfileCriticalTest):
        # This owner can prove removal of the actual critical morbidity, not
        # a narrative cure or a mere treatment of an unrelated injury.
        return not healing.state.conditions.has(Condition.CRITICALLY_INJURED)
    return False


def _bind_support_prefix(ledger,index,entry):
    """Bind tool Recover/suppression to the actual preceding native ward."""
    from towr.domain.faith_prayer_test_models import _same
    bound=next((row for row in entry.source.morr_protections if row.target_id==ledger.target_id),None)
    if bound is None or entry.battle_id!=ledger.battle_id:
        raise ValueError('protected support transition lost its actual preceding ward')
    size=len(bound.entries)
    actual=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
        bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
    expected=(ledger.target_id,ledger.battle_id,ledger.initial_state,ledger.prayer,ledger.contact,
        ledger.entries[:size],ledger.initial_profile_decision,ledger.terminal_wound_facts,ledger.initial_returned_life)
    if size>index or not _same(actual,expected):
        raise ValueError('protected support transition changed its complete preceding mortality prefix')
    tail=ledger.entries[size:index]
    if tail:
        if (type(entry) is not MorrMedicalSuppression or len(tail)!=1
                or type(tail[0]) is not MorrTestConsumption
                or entry.proof.request.surgeon_id!=ledger.target_id
                or tail[0].target_id!=ledger.target_id
                or tail[0].request.id!=entry.proof.request.recall_test.id
                or not _same(tail[0].result,entry.proof.result.recall_test_result)):
            raise ValueError('protected support transition detached from its own immediate Test consumption')


@dataclass(frozen=True,slots=True)
class MorrMortalityLedger:
    target_id:str
    battle_id:str
    initial_state:CharacterInjuryState|ProfileInjuryState
    prayer:FaithPrayerActionResult
    contact:MorrContactLedger
    entries:tuple[MorrNpcTraitBody|MorrNpcWaveConditions|MorrInventoryPreparation|MorrRangedAction|MorrInventoryRecover|MorrPotionSunset|MorrToolRecover|MorrMedicalSuppression|MorrInjuryReceipt|MorrMiracleLifeEnd|MorrMartyrOriginalConditions|MorrMartyrProfileAftermath|MorrHazardProfileAftermath|MorrPotionHealing|MorrWoundTreatment|MorrPrayerHealing|MorrStaunchWound|MorrNecromancyHeal|MorrVampireFeeding|MorrVitaeTreatment|MorrMiracleHealing|MorrContactLedger
        |MorrStandardRecover|MorrFireRecovery|MorrMissStagger|MorrWildAttackPrice|MorrWoundEffectExpiry|MorrActionlessWoundExpiry|MorrTerminalCarrying|MorrTestConsumption|MorrBodyUse|MorrAlliesInArms|MorrHoarfrostCondition|MorrCleavingConditions|MorrPortalAthletics|MorrPortalGiveGroundConditions|MorrFallingConditions|MorrBitterGiveGroundConditions|MorrPortalGiveGroundCompletion|MorrPortalGiveGroundProfileAftermath
        |MorrWoundEndurance|MorrWoundChoice|MorrBodyConsequence|MorrTerminalClutch|MorrProtectionGrant|MorrConsciousnessChange|MorrAttackConditions|MorrProfileAcknowledgement|MorrBeaconConditionChange|MorrBlazingApplication|MorrBlazingExpiry|MorrDrownedConditions|MorrDrownedOngoing|MorrDrownedExpiry|MorrDrownedProfileAftermath|MorrDrownedDistractionExpiry|MorrLastRitesProfileAftermath|MorrNpcDistractionExpiry|MorrMagicConditions|MorrBigSmartz|MorrAgeingExpiry|MorrPettyConditionChange|MorrAilmentConditions|MorrAilmentRetention|MorrNpcShieldRecovery|MorrJusticeDefenceless|MorrSigmarRecovery|MorrHoldLineRecovery|MorrSteerClear|MorrInterceptorTerrain|MorrQuestingRecovery|MorrConditionRecovery|MorrHatredConditions|MorrGlamourweaveCondition|MorrEnchantedDrink|MorrSilverHorn|MorrDistraction|MorrGiveGroundConditions|MorrTerrainTraversal|MorrBattlefieldAction|MorrBitterStaggerConditions|MorrPortalConditionChange|MorrHazardStaggerConditions|MorrHazardTailConditions,...]=()
    initial_profile_decision:MinionDefeatDecision|BitterNpcDefeatSource|HazardNpcDefeatSource|None=field(default=None,kw_only=True)
    terminal_wound_facts:tuple[MorrTerminalWoundFacts,...]=field(default=(),kw_only=True)
    initial_returned_life:object|None=field(default=None,kw_only=True)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    dead:bool=field(init=False)
    pending_causes:tuple[MorrInjuryReceipt,...]=field(init=False)
    current_contact:MorrContactLedger=field(init=False)
    current_contacts:tuple[MorrContactLedger,...]=field(init=False)
    daily_wounds:DailyWoundState|None=field(init=False)
    disfigurements:tuple[SurgeryDisfigurement,...]=field(init=False)
    body_destroyed:bool=field(init=False)
    reanimation_forbidden:bool=field(init=False)
    terminal_wounds:tuple[MorrTerminalWoundApplication,...]=field(init=False)

    def __post_init__(self):
        _id(self.target_id,'Morr target');_id(self.battle_id,'Morr battle')
        _injury(self.initial_state)
        returned=self.initial_returned_life
        if returned is not None:
            from towr.domain.pc_miracle_life_models import MorrReturnedLifeSource
            from towr.domain.faith_prayer_test_models import _same
            if (type(returned) is not MorrReturnedLifeSource or not _same(returned,replace(returned))
                    or returned.target_id!=self.target_id or returned.battle_id!=self.battle_id
                    or not _same(returned.state,self.initial_state)
                    or not _same(returned.prayer.prayer,self.prayer)):
                raise ValueError('Morr ward needs its actual living returned-body source')
        if type(self.initial_state) is CharacterInjuryState:
            if self.initial_state.dead:raise ValueError('Stay Morr\'s Hand cannot resurrect an already dead character')
            if returned is None and any(wound.table_total>=24 and not wound.healed for wound in self.initial_state.wounds):
                raise ValueError('living terminal Wounds require their preceding actual protection history')
            if self.initial_profile_decision is not None:raise ValueError('Character mortality cannot borrow a profile disposition')
        elif self.initial_state.defeated and returned is None:
            from towr.domain.injury_models import ProfileCriticalDeathCause
            if type(self.initial_state.defeat_cause) in (LastRitesMinionDestructionCause,ProfileCriticalDeathCause):
                raise ValueError('Morr cannot protect an already destroyed undead Minion as a living surrendered target')
            if self.initial_profile_decision is None:
                raise ValueError('an already defeated profile requires its actual nonlethal disposition, not assumed life')
            if type(self.initial_profile_decision) in (BitterNpcDefeatSource,HazardNpcDefeatSource):
                from towr.domain.faith_prayer_test_models import _same
                actual=self.initial_profile_decision
                if (not _same(actual,replace(actual)) or actual.battle_id!=self.battle_id
                        or not _same(replace(self.initial_state,conditions=actual.state.conditions),actual.state)):
                    raise ValueError('Morr initial Bitter defeat changed its actual accepted source, battle or health')
            else:_decision(self.initial_profile_decision)
            if self.initial_profile_decision.target_id!=self.target_id or self.initial_profile_decision.disposition is NpcDefeatDisposition.KILLED:
                raise ValueError('Morr cannot resurrect or borrow another defeated profile')
        elif self.initial_profile_decision is not None:
            raise ValueError('an undefeated profile cannot carry an invented prior defeat disposition')
        if type(self.prayer) is not FaithPrayerActionResult or replace(self.prayer)!=self.prayer:
            raise TypeError('Morr mortality requires the complete actual paid Prayer result')
        if type(self.contact) is not MorrContactLedger or replace(self.contact)!=self.contact:
            raise TypeError('Morr mortality requires the actual complete contact ledger')
        activation=self.prayer.source_request.activation
        if (activation.prayer_id is not PrayerId.STAY_MORRS_HAND or self.contact.activation!=activation
                or self.prayer.source_request.morr_contact!=self.contact.initial
                or activation.target_ids!=(self.target_id,) or activation.battle_id!=self.battle_id
                or not self.contact.active or self.contact.observations):
            raise ValueError('Morr mortality detached from its actual paid activation and initial lawful contact')
        if type(self.entries) is not tuple:raise TypeError('Morr mortality retains a chronological immutable receipt tuple')
        if type(self.terminal_wound_facts) is not tuple:
            raise TypeError('terminal Wound GM facts require an immutable explicit bank')
        if type(self.initial_state) is ProfileInjuryState and self.terminal_wound_facts:
            raise ValueError('profile Wounds cannot acquire Character terminal anatomy')
        fact_ids=set();fact_entries=set()
        for facts in self.terminal_wound_facts:
            if type(facts) is not MorrTerminalWoundFacts or replace(facts)!=facts:
                raise TypeError('terminal Wound facts retain their complete typed GM source')
            if facts.target_id!=self.target_id:
                raise ValueError('terminal Wound facts cannot borrow another actual target')
            if facts.id in fact_ids or facts.entry_id in fact_entries:
                raise ValueError('terminal Wound GM fact identity and selected outcome cannot repeat')
            fact_ids.add(facts.id);fact_entries.add(facts.entry_id)
        current=self.initial_state;dead=False;pending=[];ids=set();causes=set();potion_stock={};daily=None;fixed_consumed=None
        prayer_healing_history=None
        ailment_history=None
        beacon_phases={}
        blazing_applications={};blazing_expired=set()
        drowned_applications={};drowned_expired=set()
        contacts={activation.instance_id:self.contact}
        grant_source_ids={self.prayer.source_request.id}
        disfigurements=[];surgery_consumed=None;body_destroyed=False;reanimation_forbidden=False;terminal_wounds=[]
        carrying_inventory=None
        consciousness_fact=None
        consciousness_step_count=-1
        wound_follow_ups=[]
        for entry_index,entry in enumerate(self.entries):
            if type(entry) is MorrProtectionGrant:
                if replace(entry)!=entry:raise ValueError('additional Morr protection changed its canonical source')
                if dead:raise ValueError('Morr protection cannot resurrect a confirmed dead target')
                if entry.target_id!=self.target_id or entry.contact.initial.battle_id!=self.battle_id:
                    raise ValueError('additional Morr protection belongs to another actual body or battle')
                if entry.previous_state!=current:
                    raise ValueError('additional Morr protection changed its actual current body')
                from towr.domain.wound_expiry_models import _exact
                _exact(entry.previous_state,current)
                identifier=entry.contact.activation.instance_id
                if identifier in contacts or entry.source_id in grant_source_ids or entry.source_id in ids:
                    raise ValueError('one paid Morr protection cannot be repeated or aliased')
                grant_source_ids.add(entry.source_id);ids.add(entry.source_id)
                contacts[identifier]=entry.contact
                continue
            if type(entry) is MorrContactLedger:
                if replace(entry)!=entry:raise ValueError('Morr contact changed cached current facts')
                identifier=entry.activation.instance_id
                contact=contacts.get(identifier)
                if (contact is None or entry.activation!=contact.activation or entry.initial!=contact.initial
                        or len(entry.observations)<=len(contact.observations)
                        or entry.observations[:len(contact.observations)]!=contact.observations):
                    raise ValueError('Morr contact cannot rewind or replace its actual observation prefix')
                # An aggregated observation cannot hide an earlier loss of
                # protection behind later amends. Execute the mortal cause at
                # its first actual interruption, even if physical contact and
                # Faith are restored by the end of this supplied prefix.
                previous=contact.latest
                for snapshot in entry.observations[len(contact.observations):]:
                    changes=snapshot.observance.entries[len(previous.observance.entries):]
                    interrupted=(not snapshot.protection_active or any(
                            type(change) is FaithObservanceEvent
                            and change.kind in (FaithObservanceKind.BREACH,FaithObservanceKind.PERMANENT_LOSS)
                            for change in changes))
                    if pending and interrupted and not any(other.active for key,other in contacts.items() if key!=identifier):
                        dead=True
                    contact=observe_morr_contact(contact,snapshot)
                    contacts[identifier]=contact
                    if pending and not any(row.active for row in contacts.values()):dead=True
                    previous=snapshot
                if dead and type(current) is CharacterInjuryState:current=replace(current,dead=True)
                continue
            if type(entry) not in (MorrInventoryPreparation,MorrRangedAction,MorrInventoryRecover,MorrPotionSunset,MorrToolRecover,MorrMedicalSuppression,MorrCharacterWound,MorrFixedCharacterWound,MorrCriticalTest,MorrProfileCriticalTest,MorrProfileWound,MorrMagicProfileWound,MorrMagicMinionDefeat,MorrLastRitesDestruction,MorrLastRitesProfileAftermath,MorrNpcDistractionExpiry,MorrMagicConditions,MorrBigSmartz,MorrAgeingExpiry,MorrPettyConditionChange,MorrAilmentConditions,MorrAilmentRetention,MorrSigmarRecovery,MorrHoldLineRecovery,MorrSteerClear,MorrInterceptorTerrain,MorrQuestingRecovery,MorrConditionRecovery,MorrHatredConditions,MorrGlamourweaveCondition,MorrEnchantedDrink,MorrSilverHorn,MorrDistraction,MorrGiveGroundConditions,MorrTerrainTraversal,MorrBattlefieldAction,MorrPortalConditionChange,MorrNpcShieldRecovery,
                    MorrPotionHealing,MorrWoundTreatment,MorrPrayerHealing,MorrStaunchWound,MorrNecromancyHeal,MorrVampireFeeding,MorrVitaeTreatment,MorrMiracleHealing,MorrMiracleLifeEnd,MorrSurgeryRisk,MorrCatastrophicMiscast,MorrPitDeath,MorrNecromanticDestruction,
                    MorrStandardRecover,MorrFireRecovery,MorrMissStagger,MorrWildAttackPrice,MorrWoundEffectExpiry,MorrActionlessWoundExpiry,MorrTerminalCarrying,MorrTestConsumption,MorrBodyUse,MorrAlliesInArms,
                    MorrPortalAthletics,MorrPortalGiveGroundConditions,MorrPortalGiveGroundProfileWound,MorrFallingConditions,MorrBitterGiveGroundConditions,
                    MorrPortalGiveGroundCompletion,MorrPortalGiveGroundProfileAftermath,
                    MorrTerminalClutch,MorrConsciousnessChange,MorrAttackConditions,MorrProfileAcknowledgement,MorrBeaconConditionChange,MorrJusticeDefenceless,MorrHoarfrostCondition,MorrCleavingConditions,MorrCleavingMinionDefeat,
                    MorrBlazingApplication,MorrBlazingExpiry,MorrDrownedConditions,MorrDrownedOngoing,MorrDrownedExpiry,MorrDrownedProfileAftermath,MorrDrownedMinionDefeat,MorrDrownedDistractionExpiry,MorrBitterStaggerConditions,MorrBitterProfileWound,MorrMartyrProfileWound,MorrRiposteConditions,*MORR_WOUND_FOLLOW_UPS,*MORR_HAZARD_INJURIES,*MORR_HAZARD_CONDITIONS,*MORR_MARTYR_CONDITIONS,*MORR_NPC_EFFECT_INJURIES,*MORR_NPC_EFFECT_CONDITIONS):
                raise TypeError('Morr mortality accepts only connected canonical mortal/healing sources')
            if type(entry) in (*MORR_NPC_EFFECT_INJURIES,*MORR_NPC_EFFECT_CONDITIONS):
                validate_npc_effect_prefix(self,entry_index,entry)
            canonical_entry=replace(entry)
            if canonical_entry!=entry:raise ValueError('Morr mortality receipt changed its canonical derived state')
            if type(entry) in (MorrInventoryPreparation,MorrInventoryRecover,MorrRangedAction,MorrNpcDistractionExpiry,MorrPotionSunset):_bind_support_prefix(self,entry_index,entry)
            if type(entry) is MorrMiracleLifeEnd:
                from towr.domain.faith_prayer_test_models import _same
                bound=next((row for row in entry.proof.source.morr_protections if row.target_id==self.target_id),None)
                if bound is None or entry.battle_id!=self.battle_id:
                    raise ValueError('returned-life expiry lost its actual preceding ward')
                expected=replace(self,entries=self.entries[:entry_index])
                if not _same(bound,expected):
                    raise ValueError('returned-life expiry replaced its complete actual mortality prefix')
            if type(entry) in (MorrMagicProfileWound,MorrMagicMinionDefeat,MorrLastRitesDestruction,MorrLastRitesProfileAftermath,MorrCleavingMinionDefeat,MorrDrownedMinionDefeat,MorrDrownedDistractionExpiry,MorrNecromanticDestruction) and entry.battle_id!=self.battle_id:
                raise ValueError('magical Profile Wound belongs to another actual battle')
            if type(entry) is MorrNpcShieldRecovery and entry.battle_id!=self.battle_id:
                raise ValueError('NPC Shield Recover belongs to another actual battle')
            if type(entry) in (MorrMartyrProfileWound,*MORR_MARTYR_CONDITIONS):
                from towr.domain.faith_prayer_test_models import _same
                if entry.battle_id!=self.battle_id or not _same(entry,canonical_entry):
                    raise ValueError('Martyr consequence changed its actual complete source or battle')
                bound=next((row for row in entry.proof.source.morr_protections
                    if row.target_id==self.target_id),None)
                if bound is None:raise ValueError('Martyr consequence lost its actual preceding Morr protection')
                actual=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
                    bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
                expected=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                    self.entries[:entry_index],self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                if not _same(actual,expected):
                    raise ValueError('Martyr consequence replaced its actual complete mortality prefix')
            if type(entry) in (*MORR_HAZARD_INJURIES,*MORR_HAZARD_CONDITIONS):
                from towr.domain.faith_prayer_test_models import _same
                if entry.battle_id!=self.battle_id or not _same(entry,canonical_entry):
                    raise ValueError('Hazard consequence changed its actual complete source or battle')
                before=entry.source if type(entry) is MorrHazardProfileWound else entry.proof.source
                bound=next((row for row in before.morr_protections if row.target_id==self.target_id),None)
                if bound is None:raise ValueError('Hazard consequence lost its actual preceding Morr protection')
                actual=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
                    bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
                expected=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                    self.entries[:len(bound.entries)],self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                tail=self.entries[len(bound.entries):entry_index]
                if (not _same(actual,expected) or len(bound.entries)>entry_index
                        or any(type(row) is not MorrHazardStaggerConditions
                            or not _same(row.proof,entry.proof) for row in tail)):
                    raise ValueError('Hazard consequence replaced its actual complete mortality prefix')
            if type(entry) in (MorrBitterStaggerConditions,MorrBitterProfileWound):
                from towr.domain.faith_prayer_test_models import _same
                from towr.domain.faith_ailment_prayer_models import BitterCarthasisResult
                from towr.domain.pc_bitter_stagger_models import _paid_for_impact
                if entry.battle_id!=self.battle_id or not _same(entry,replace(entry)):
                    raise ValueError('Bitter physical price changed its actual full source or battle')
                paid=_paid_for_impact(entry.proof.source,entry.proof)
                if not any(type(row) is MorrAilmentConditions
                        and row.target_id==self.target_id
                        and type(row.history.events[-1]) is BitterCarthasisResult
                        and _same(row.history.events[-1],paid.effect.result)
                        for row in self.entries[:entry_index]):
                    raise ValueError('Bitter physical price needs its actual preceding paid symptom transfer')
            from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
            ailment_cleanup=(type(entry) is MorrAilmentConditions
                and type(entry.history.events[-1]) is FaithHealingBoundary
                and entry.history.events[-1].moment is FaithHealingMoment.DAWN)
            from towr.domain.faith_undead_prayer_models import PortalDawnBoundary
            portal_cleanup=(type(entry) is MorrPortalConditionChange and not entry.applications
                and bool(entry.cleanups)
                and all(type(row.after.events[-1]) is PortalDawnBoundary for row in entry.cleanups)
                and entry.state.conditions.conditions<=entry.previous_state.conditions.conditions
                and entry.state==replace(entry.previous_state,conditions=entry.state.conditions))
            if (dead and type(entry) not in (MorrBlazingExpiry,MorrDrownedExpiry,MorrAgeingExpiry,MorrPettyConditionChange,MorrPotionSunset)
                    and not ailment_cleanup and not portal_cleanup):
                raise ValueError('Morr mortality cannot heal or rewrite a confirmed dead target')
            if entry.target_id!=self.target_id or entry.previous_state!=current:
                raise ValueError('Morr mortality receipt belongs to another target or stale injury state')
            if type(entry) in (MorrAilmentConditions,MorrAilmentRetention):
                if entry.battle_id!=self.battle_id:raise ValueError('ailment source belongs to another actual battle')
                if ailment_history is not None:
                    from towr.domain.wound_expiry_models import _exact
                    previous_events=ailment_history.events
                    if (entry.history.initial!=ailment_history.initial
                            or entry.history.events[:len(previous_events)]!=previous_events):
                        raise ValueError('ailment source cannot rewind or replace its actual retained history')
                    _exact(entry.history.initial,ailment_history.initial)
                    _exact(entry.history.events[:len(previous_events)],previous_events)
                    if type(entry) is MorrAilmentConditions and len(entry.history.events)<=len(previous_events):
                        raise ValueError('an actual cure or Dawn cannot be applied twice')
                ailment_history=entry.history
            if type(entry) is MorrDrownedMinionDefeat:
                from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedPhase
                from towr.domain.faith_prayer_test_models import _same
                admission=self.entries[entry_index-1] if entry_index else None
                if (type(admission) is not MorrDrownedConditions
                        or admission.phase is not MorrDrownedPhase.BEFORE_DEFEAT
                        or not _same(admission.effect,entry.effect)):
                    raise ValueError('Drowned non-Wound defeat must follow its actual paid Conditions admission')
            if type(entry) is MorrDrownedDistractionExpiry:
                from towr.domain.faith_prayer_test_models import _same
                bound=next((row for row in entry.source.morr_protections if row.target_id==self.target_id),None)
                if bound is None or not _same(bound,replace(self,entries=self.entries[:entry_index])):
                    raise ValueError('Drowned distraction expiry replaced its complete actual mortality prefix')
            permission=(entry.destruction.living_profile_harm if type(entry) is MorrLastRitesDestruction else
                entry.request.living_profile_harm if type(entry) in (MorrProfileCriticalTest,MorrProfileWound,MorrMagicProfileWound,MorrBitterProfileWound,MorrPortalGiveGroundProfileWound,MorrHazardProfileWound,MorrHazardPriceWound,MorrMartyrProfileWound,MorrNpcWaveProfileWound) else None)
            if permission is not None:
                source=permission.ledger
                actual=(source.target_id,source.battle_id,source.initial_state,source.prayer,source.contact,
                    source.entries,source.initial_profile_decision,source.terminal_wound_facts,source.initial_returned_life)
                prefix=self.entries[:entry_index]
                # Drowned records admission of its existing condition cause
                # before the same actual profile Wound. For an already
                # defeated living profile this single receipt changes no
                # body data; it cannot hide a Test, earlier harm or healing.
                if type(entry) in (MorrProfileWound,MorrMagicProfileWound) and prefix and type(prefix[-1]) is MorrDrownedConditions:
                    admission=prefix[-1]
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedPhase
                    from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
                    effect=admission.effect
                    if (admission.phase is MorrDrownedPhase.BEFORE_WOUND
                            and _same(admission.previous_state,admission.state)
                            and _same(effect.impact_request.living_profile_harm,permission)
                            and effect.impact.profile_wound is not None
                            and _same(profile_wound_request_for_impact(effect.impact_request,
                                replace(effect.impact_request.target_state,conditions=effect.impact.stagger.state)),entry.request)
                            and _same(effect.impact.profile_wound,entry.result)):
                        prefix=prefix[:-1]
                expected=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                    prefix,self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                if actual!=expected:
                    raise ValueError('further Profile harm changed its actual complete mortality prefix')
                from towr.domain.wound_expiry_models import _exact
                _exact(actual,expected)
            if entry.source_id in ids or entry.source_id in grant_source_ids:
                raise ValueError('Morr mortality source identity cannot be repeated or aliased')
            ids.add(entry.source_id)
            acting=(entry.recover.source_request.actor_id if type(entry) in (MorrPotionHealing,MorrWoundTreatment,MorrStandardRecover,MorrFireRecovery)
                else entry.actor_id if type(entry) in (MorrInventoryRecover,MorrRangedAction)
                or type(entry) is MorrInventoryPreparation and entry.voluntary
                else entry.surgery.source_request.surgeon_id if type(entry) is MorrSurgeryRisk
                else entry.target_id if type(entry) in (MorrToolRecover, MorrVitaeTreatment)
                else entry.proof.actor_id if type(entry) is MorrConditionRecovery
                else entry.proof.request.surgeon_id if type(entry) is MorrMedicalSuppression
                else entry.target_id if type(entry) is MorrBodyUse and entry.kind not in (MorrBodyUseKind.PROTECTION,MorrBodyUseKind.MOVEMENT)
                or type(entry) is MorrNpcShieldRecovery else None)
            if acting==self.target_id and any(not wound.current_facts.voluntary_actions_allowed for wound in terminal_wounds):
                raise ValueError('the actual terminal Wound facts prohibit this voluntary action')
            if acting==self.target_id and consciousness_fact is not None and not consciousness_fact.conscious:
                raise ValueError('an actual unconscious body cannot perform a voluntary action')
            if type(entry) is MorrBodyUse and entry.kind is MorrBodyUseKind.MOVEMENT:
                if any(not wound.current_facts.voluntary_movement_allowed for wound in terminal_wounds):
                    raise ValueError('the actual terminal Wound facts prohibit this voluntary movement')
                if consciousness_fact is not None and not consciousness_fact.conscious:
                    raise ValueError('an actual unconscious body cannot perform voluntary movement')
            if (type(entry) is MorrBodyUse and entry.kind is MorrBodyUseKind.PROTECTION
                    and consciousness_fact is not None and not consciousness_fact.conscious):
                raise ValueError('an actual unconscious body cannot make an opposing Protection Test')
            if type(entry) is MorrConsciousnessChange:
                from towr.domain.wound_expiry_models import _exact
                if entry.terminal_wounds!=tuple(terminal_wounds):
                    raise ValueError('Morr consciousness must retain the actual complete terminal application prefix')
                _exact(entry.terminal_wounds,tuple(terminal_wounds))
                if consciousness_fact is not None:
                    if entry.previous_fact!=consciousness_fact:
                        raise ValueError('Morr consciousness cannot rewind its actual observed previous fact')
                    _exact(entry.previous_fact,consciousness_fact)
                if entry.proof.after_step_count<=consciousness_step_count:
                    raise ValueError('Morr consciousness cannot rewind its actual observation prefix')
                consciousness_fact=entry.fact
                consciousness_step_count=entry.proof.after_step_count
                current=entry.state
            elif type(entry) is MorrTerminalClutch:
                from towr.domain.wound_expiry_models import _exact
                from towr.domain.pc_terminal_body_models import mortal_wound_applications
                if _mortal_applications(entry.body.terminal_body,returned)!=tuple(terminal_wounds):
                    raise ValueError('terminal clutch must retain its actual complete terminal application bank')
                _exact(mortal_wound_applications(entry.body),tuple(terminal_wounds))
                if carrying_inventory is not None and entry.body.weapon_inventory!=carrying_inventory:
                    raise ValueError('terminal clutch cannot replace the observed actual inventory')
                carrying_inventory=entry.after.weapon_inventory
                current=entry.state
            elif type(entry) in MORR_WOUND_FOLLOW_UPS:
                from towr.domain.wound_expiry_models import _exact
                if type(entry) is MorrBodyConsequence:
                    from towr.domain.pc_terminal_body_models import mortal_wound_applications
                    if _mortal_applications(entry.body.terminal_body,returned)!=tuple(terminal_wounds):
                        raise ValueError('Morr anatomy must retain its actual terminal Wound application bank')
                    _exact(mortal_wound_applications(entry.body),tuple(terminal_wounds))
                    if carrying_inventory is not None and entry.body.weapon_inventory!=carrying_inventory:
                        raise ValueError('Morr anatomy cannot replace the observed actual inventory')
                    carrying_inventory=entry.after.weapon_inventory
                if not wound_follow_ups:
                    raise ValueError('Morr Wound response has no actual pending accepted-Wound source')
                if entry.request!=wound_follow_ups[0]:
                    raise ValueError('Morr Wound response changed its actual next accepted-Wound request')
                _exact(entry.request,wound_follow_ups[0])
                wound_follow_ups[:1]=entry.follow_ups
                current=entry.state
            elif type(entry) is MorrHoarfrostCondition:
                from towr.domain.faith_prayer_test_models import _same
                from towr.domain.wound_expiry_models import _exact
                canonical=replace(entry)
                if entry.battle_id!=self.battle_id or not _same(canonical.state,entry.state):
                    raise ValueError('Hoarfrost Condition changed its actual battle or recorded Stagger/Willpower source')
                _exact(entry.previous_state,current)
                current=entry.state
            elif type(entry) is MorrTerminalCarrying:
                if _mortal_applications(entry.terminal_wounds,returned)!=tuple(terminal_wounds):
                    raise ValueError('terminal Carrying must retain this actual mortality application prefix')
                if carrying_inventory is not None and entry.previous_inventory!=carrying_inventory:
                    raise ValueError('terminal Carrying cannot refill or replace its observed physical inventory')
                carrying_inventory=entry.inventory
                current=entry.state
            elif type(entry) in (MorrToolRecover,MorrMedicalSuppression,MorrStandardRecover,MorrFireRecovery,MorrMissStagger,MorrWildAttackPrice,MorrWoundEffectExpiry,MorrActionlessWoundExpiry,MorrTestConsumption,MorrBodyUse,MorrAlliesInArms,MorrNpcShieldRecovery,MorrAttackConditions,MorrProfileAcknowledgement,MorrBeaconConditionChange,MorrBlazingApplication,MorrBlazingExpiry,MorrDrownedConditions,MorrDrownedOngoing,MorrDrownedExpiry,MorrDrownedProfileAftermath,MorrDrownedDistractionExpiry,MorrLastRitesProfileAftermath,MorrNpcDistractionExpiry,MorrMagicConditions,MorrBigSmartz,MorrAgeingExpiry,MorrPettyConditionChange,MorrAilmentConditions,MorrAilmentRetention,MorrJusticeDefenceless,MorrSigmarRecovery,MorrHoldLineRecovery,MorrSteerClear,MorrInterceptorTerrain,MorrQuestingRecovery,MorrConditionRecovery,MorrHatredConditions,MorrGlamourweaveCondition,MorrEnchantedDrink,MorrSilverHorn,MorrDistraction,MorrGiveGroundConditions,MorrTerrainTraversal,MorrBattlefieldAction,MorrBitterStaggerConditions,MorrPortalConditionChange,MorrCleavingConditions,MorrPortalAthletics,MorrPortalGiveGroundConditions,MorrFallingConditions,MorrBitterGiveGroundConditions,MorrPortalGiveGroundCompletion,MorrPortalGiveGroundProfileAftermath,MorrRiposteConditions,*MORR_HAZARD_CONDITIONS,*MORR_MARTYR_CONDITIONS,*MORR_NPC_EFFECT_CONDITIONS):
                # These real condition/expiry benefits update the body source;
                # neither is treatment or healing of a mortal cause.
                if type(entry) is MorrFallingConditions:
                    from towr.domain.faith_prayer_test_models import _same
                    bound=entry.ledger
                    actual_prefix=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                        self.entries[:entry_index],self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                    bound_prefix=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
                        bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
                    if not _same(bound_prefix,actual_prefix):
                        raise ValueError('falling Conditions must extend their actual complete current mortality prefix')
                if type(entry) in (MorrHoldLineRecovery,MorrSteerClear,MorrInterceptorTerrain,MorrQuestingRecovery,MorrConditionRecovery,MorrHatredConditions,MorrGlamourweaveCondition,MorrEnchantedDrink,MorrSilverHorn,MorrDistraction,MorrGiveGroundConditions,MorrTerrainTraversal,MorrBattlefieldAction,MorrPortalConditionChange,
                        MorrBitterGiveGroundConditions,MorrPortalGiveGroundConditions,MorrPortalGiveGroundProfileAftermath):
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.wound_expiry_models import _exact
                    expected=replace(entry)
                    if (entry.battle_id!=self.battle_id or not _same(entry.state,expected.state)
                            or not _same(entry.previous_state,expected.previous_state)):
                        raise ValueError('Condition consequence changed its actual canonical source or body')
                    _exact(entry.previous_state,current)
                    if type(entry) is MorrBitterGiveGroundConditions:
                        bank=entry.before.morr_protections
                    elif type(entry) is MorrPortalGiveGroundProfileAftermath:
                        bank=entry.ack.source.morr_protections
                    elif type(entry) is MorrPortalGiveGroundConditions:
                        from towr.domain.faith_morr_portal_give_ground_models import actual_give_ground_condition_updates
                        bank=actual_give_ground_condition_updates(entry.proof).get(
                            'morr_protections',entry.proof.source.morr_protections)
                    else:bank=entry.source.morr_protections
                    bound=next((row for row in bank if row.target_id==self.target_id),None)
                    if bound is None:
                        raise ValueError('Condition consequence lost its actual preceding Morr protection')
                    actual=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
                        bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
                    expected=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                        self.entries[:entry_index],self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                    if not _same(actual,expected):
                        raise ValueError('Condition consequence changed its actual preceding mortality prefix')
                    _exact(actual,expected)
                if type(entry) is MorrPortalGiveGroundCompletion:
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.wound_expiry_models import _exact
                    from towr.domain.pc_portal_give_ground_models import portal_give_ground_phase_updates
                    if entry.battle_id!=self.battle_id or not _same(replace(entry),entry):
                        raise ValueError('Portal post-Wound Conditions changed their actual battle or source')
                    _exact(entry.previous_state,current)
                    bank=portal_give_ground_phase_updates(entry.proof.request,entry.proof.segment).get(
                        'morr_protections',entry.proof.source.morr_protections)
                    bound=next((row for row in bank if row.target_id==self.target_id),None)
                    if bound is None:raise ValueError('Portal post-Wound Conditions lost their actual protection')
                    actual=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
                        bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
                    expected=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                        self.entries[:len(bound.entries)],self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                    if len(bound.entries)>entry_index or not _same(actual,expected):
                        raise ValueError('Portal post-Wound Conditions changed the actual preceding mortality prefix')
                    if not any((type(old) is MorrCharacterWound and entry.completion is not None
                            and _same(old.completion,entry.completion)) or (
                            type(old) is MorrPortalGiveGroundProfileWound and entry.completion is None
                            and _same(old.proof,entry.proof)) for old in self.entries[len(bound.entries):entry_index]):
                        raise ValueError('Portal post-Wound Conditions require their actual earlier Wound receipt')
                if type(entry) is MorrSigmarRecovery:
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.wound_expiry_models import _exact
                    if entry.battle_id!=self.battle_id or not _same(replace(entry),entry):
                        raise ValueError('Sigmar recovery changed its actual battle or canonical source')
                    if any(type(old) is MorrSigmarRecovery for old in self.entries[:entry_index]):
                        raise ValueError('Sigmar permits only one actual free recovery per battle')
                    _exact(entry.previous_state,current)
                if type(entry) is MorrJusticeDefenceless:
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.wound_expiry_models import _exact
                    canonical=replace(entry)
                    if entry.battle_id!=self.battle_id or not _same(canonical.state,entry.state):
                        raise ValueError('Justice Condition changed its actual battle or canonical accepted sword Wound')
                    _exact(entry.previous_state,current)
                if type(entry) in (MorrMagicConditions,MorrBigSmartz,MorrAgeingExpiry,MorrPettyConditionChange,MorrNpcDistractionExpiry,MorrCleavingConditions) and entry.battle_id!=self.battle_id:
                    raise ValueError('magical Conditions belong to another actual battle')
                if type(entry) is MorrBigSmartz:
                    from towr.domain.faith_prayer_test_models import _same
                    if not _same(entry,replace(entry)) or not _same(current,entry.previous_state):
                        raise ValueError('Big Smartz changed its actual condition-removal receipt')
                if type(entry) in (MorrDrownedConditions,MorrDrownedOngoing,MorrDrownedExpiry,MorrDrownedProfileAftermath):
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.wound_expiry_models import _exact
                    if not _same(replace(entry),entry) or entry.battle_id!=self.battle_id:
                        raise ValueError('Drowned Condition receipt changed its actual typed source or battle')
                    _exact(entry.previous_state,current)
                    identity=entry.effect.source.activation.instance_id
                    if type(entry) is MorrDrownedConditions:
                        if identity in drowned_applications:
                            raise ValueError('an actual Drowned application cannot repeat or change impact phase')
                        drowned_applications[identity]=entry.effect
                    else:
                        if identity not in drowned_applications or identity in drowned_expired:
                            raise ValueError('Drowned continuation cannot borrow or repeat an actual application')
                        if not _same(drowned_applications[identity],entry.effect):
                            raise ValueError('Drowned continuation replaced its actual applied Prayer')
                        if type(entry) is MorrDrownedExpiry:drowned_expired.add(identity)
                if type(entry) in (MorrBlazingApplication,MorrBlazingExpiry):
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.wound_expiry_models import _exact
                    if not _same(replace(entry),entry):
                        raise ValueError('Blazing Condition receipt changed its canonical typed body cache')
                    _exact(entry.previous_state,current)
                    if entry.battle_id!=self.battle_id:
                        raise ValueError('Blazing Condition receipt belongs to another actual battle')
                    key=entry.application_key
                    if type(entry) is MorrBlazingApplication:
                        if key in blazing_applications:
                            raise ValueError('an actual Blazing application cannot repeat under aliases')
                        blazing_applications[key]=entry.application
                    else:
                        if key not in blazing_applications or key in blazing_expired:
                            raise ValueError('Blazing expiry cannot borrow or repeat an actual application')
                        if not _same(blazing_applications[key],entry.application):
                            raise ValueError('Blazing expiry replaced its actual applied flash')
                        blazing_expired.add(key)
                if type(entry) is MorrBeaconConditionChange:
                    from towr.domain.faith_prayer_test_models import _same
                    from towr.domain.wound_expiry_models import _exact
                    if not _same(replace(entry),entry):
                        raise ValueError('Beacon Condition recovery changed its canonical typed body cache')
                    _exact(entry.previous_state,current)
                    if entry.battle_id!=self.battle_id:
                        raise ValueError('Beacon Condition recovery belongs to another actual battle')
                    previous=beacon_phases.get(entry.application_key)
                    if (entry.phase is MorrBeaconPhase.BEFORE_TEST and previous is not None
                            or entry.phase is MorrBeaconPhase.AFTER_TEST
                            and (previous is None or previous.phase is not MorrBeaconPhase.BEFORE_TEST)):
                        raise ValueError('Beacon Condition phases cannot repeat, alias or skip their actual preparation')
                    if previous is not None:
                        if not _same(previous.result,entry.result):
                            raise ValueError('Beacon phases changed their actual paid source or completed Test')
                    beacon_phases[entry.application_key]=entry
                if type(entry) is MorrProfileAcknowledgement:
                    if entry.source.source.id!=self.battle_id:
                        raise ValueError('Morr profile acknowledgement belongs to another actual battle')
                    source=entry.preceding_protection
                    if source is not None:
                        actual=(source.target_id,source.battle_id,source.initial_state,source.prayer,source.contact,
                            source.entries,source.initial_profile_decision,source.terminal_wound_facts,source.initial_returned_life)
                        expected=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                            self.entries[:entry_index],self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                        if actual!=expected:raise ValueError('Morr profile acknowledgement changed its actual mortality prefix')
                        from towr.domain.wound_expiry_models import _exact
                        _exact(actual,expected)
                if type(entry) in (MorrMedicalSuppression,MorrToolRecover):
                    _bind_support_prefix(self,entry_index,entry)
                    from towr.domain.wound_expiry_models import _exact
                    _exact(entry.previous_state,current)
                if type(entry) is MorrStandardRecover:
                    if entry.target_id==entry.recover.source_request.actor_id and any(
                            hand not in self._terminal_hands(terminal_wounds) for hand in entry.used_hands):
                        raise ValueError('Recover cannot use a hand lost in its actual terminal Wound')
                    if entry.inventory_before is not None:
                        if carrying_inventory is not None and entry.inventory_before!=carrying_inventory:
                            raise ValueError('Recover cannot replace the observed actual physical inventory')
                        carrying_inventory=entry.inventory_after
                if type(entry) in (MorrBodyUse,MorrNpcShieldRecovery) and any(
                        hand not in self._terminal_hands(terminal_wounds) for hand in entry.used_hands):
                    raise ValueError('body use cannot borrow a hand lost in its actual terminal Wound')
                if type(entry) is MorrToolRecover:
                    if any(hand not in self._terminal_hands(terminal_wounds) for hand in entry.used_hands):
                        raise ValueError('tool Recover cannot use a hand lost in its actual terminal Wound')
                    # Its bound native before-frame authenticates all intervening
                    # gear arrangements, including held/carried positions. This
                    # complete source supersedes the older partial observation.
                    carrying_inventory=entry.inventory_after
                if type(entry) is MorrActionlessWoundExpiry:
                    if _mortal_applications(entry.terminal_wounds,returned)!=tuple(terminal_wounds):
                        raise ValueError('actionless expiry must retain this actual mortality application prefix')
                    preceding=self.entries[entry_index-1] if entry_index else None
                    critical=preceding.result if type(preceding) is MorrCriticalTest else None
                    if entry.critical_result!=critical:
                        raise ValueError('actionless expiry must retain its actual immediately preceding Critical result')
                current=entry.state
            elif type(entry) is MorrMiracleHealing:
                from towr.domain.faith_prayer_test_models import _same
                bound=next((row for row in entry.proof.source.morr_protections if row.target_id==self.target_id),None)
                if bound is None or entry.battle_id!=self.battle_id:
                    raise ValueError('Miracle healing lost its actual protected before-source')
                prefix=(self.target_id,self.battle_id,self.initial_state,self.prayer,self.contact,
                    self.entries[:len(bound.entries)],self.initial_profile_decision,self.terminal_wound_facts,self.initial_returned_life)
                actual=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
                    bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
                tail=self.entries[len(bound.entries):entry_index]
                if (not _same(prefix,actual) or len(tail)>1 or any(type(row) is not MorrBodyUse
                        or row.source_id!=entry.proof.id+':body-use' for row in tail)):
                    raise ValueError('Miracle healing changed its complete preceding mortality prefix')
                current=entry.state
                terminal_wounds=[entry.restore_terminal(application) for application in terminal_wounds]
                pending=[cause for cause in pending if not entry.clears(cause)]
                if entry.consciousness_fact is not None:consciousness_fact=entry.consciousness_fact
            elif type(entry) in (MorrRangedAction,MorrInventoryPreparation):
                current=entry.state
            elif type(entry) is MorrPotionSunset:
                current=entry.state
            elif type(entry) is MorrInventoryRecover:
                current=entry.state
                if entry.wound_sequence is not None:
                    pending=[cause for cause in pending if not _cleared(cause,entry)]
                elif entry.heals_profile_wound and not current.defeated:
                    pending=[cause for cause in pending if type(cause) not in (
                        MorrProfileWound,MorrMagicProfileWound,MorrHazardProfileWound,MorrMartyrProfileWound,MorrNpcWaveProfileWound)
                        and not (type(cause) is MorrProfileCriticalTest
                            and not current.conditions.has(Condition.CRITICALLY_INJURED))]
            elif type(entry) in (MorrPotionHealing,MorrWoundTreatment,MorrPrayerHealing,MorrStaunchWound,MorrNecromancyHeal,MorrVampireFeeding,MorrVitaeTreatment):
                # The native owner binds the first actual item inventory. Once
                # observed here, that same finite source cannot refill between
                # independently paid Recover actions under new request IDs.
                if type(entry) is MorrPotionHealing:
                    item=entry.recover.source_request.healing_potion.item
                    if item.id in potion_stock and potion_stock[item.id]!=item.quantity:
                        raise ValueError('Morr healing cannot refill an already observed finite Potion source')
                    potion_stock[item.id]=item.quantity-1
                elif type(entry) is MorrPrayerHealing:
                    if entry.battle_id!=self.battle_id:
                        raise ValueError('Prayer healing belongs to another actual protected battle')
                    events=entry.history.events
                    if prayer_healing_history is not None and events[:len(prayer_healing_history)]!=prayer_healing_history:
                        raise ValueError('Prayer healing cannot reset the actual shared injury-use history')
                    prayer_healing_history=events
                    if entry.restoration is not None:
                        index=next((index for index,application in enumerate(terminal_wounds)
                            if application.wound_sequence==entry.wound_sequence),None)
                        if index is None or terminal_wounds[index].restoration is not None:
                            raise ValueError('terminal healing requires its actual unhealed C38 application')
                        terminal_wounds[index]=replace(terminal_wounds[index],restoration=entry.restoration)
                if type(entry) is MorrVitaeTreatment:
                    _bind_support_prefix(self,entry_index,entry)
                if type(entry) in (MorrStaunchWound, MorrNecromancyHeal, MorrVampireFeeding, MorrVitaeTreatment) and entry.battle_id != self.battle_id:
                    raise ValueError('magical treatment belongs to another actual protected battle')
                current=entry.state
                pending=[cause for cause in pending if not _cleared(cause,entry)]
            else:
                keys=(entry.cause_key,)
                if type(entry) is MorrCharacterWound:
                    keys=(*keys,('lifecycle-roll',entry.completion.source_request.roll.request_id))
                elif type(entry) is MorrFixedCharacterWound:
                    keys=(*keys,('fixed-lifecycle-pending',entry.completion.source_request.pending.request_id))
                if any(key in causes for key in keys):
                    raise ValueError('one injury source cannot recur under another receipt ID')
                causes.update(keys)
                if type(entry) in (MorrCharacterWound,MorrFixedCharacterWound):
                    if daily is not None and entry.completion.previous_daily_wounds!=daily:
                        raise ValueError('Morr cannot rewind the actual daily Wound registration source')
                    daily=entry.completion.daily_wounds
                    if entry.completion.wound_effect is not None:
                        wound_follow_ups.extend(entry.completion.wound_effect.follow_ups)
                    if entry.fatal and any(row.active for row in contacts.values()):
                        facts=next((facts for facts in self.terminal_wound_facts
                            if facts.matches_wound(entry.state.wounds[entry.wound_sequence-1])),None)
                        if facts is None:
                            raise ValueError('survival of a terminal Wound requires its explicit GM physical facts')
                        terminal_wounds.append(MorrTerminalWoundApplication(entry,facts))
                        for identifier,contact in tuple(contacts.items()):
                            if self.target_id!=contact.initial.actor_id:continue
                            # Every self-owned invocation sees the same real
                            # harm; another priest may still preserve life.
                            contacts[identifier]=observe_morr_contact(contact,replace(contact.latest,
                                observation_id=entry.source_id+':morr-caster-injury:'+identifier,
                                caster_conscious=contact.latest.caster_conscious and facts.conscious,
                                consciousness_source_id=facts.id,
                                usable_hands=tuple(hand for hand in contact.latest.usable_hands
                                    if hand in facts.usable_hands),contact_source_id=entry.source_id))
                        if facts.body_destroyed:
                            for identifier,contact in tuple(contacts.items()):
                                contacts[identifier]=observe_morr_contact(contact,replace(contact.latest,
                                    observation_id=entry.source_id+':morr-body-destroyed:'+identifier,
                                    touching_confirmed=False,contact_source_id=entry.source_id))
                            body_destroyed=True
                if type(entry) is MorrFixedCharacterWound:
                    if fixed_consumed is not None and entry.completion.previous_consumed_pending_ids!=fixed_consumed:
                        raise ValueError('Morr cannot rewind consumed fixed Wound lifecycle sources')
                    fixed_consumed=entry.completion.consumed_pending_ids
                if type(entry) is MorrSurgeryRisk:
                    if entry.battle_id!=self.battle_id:
                        raise ValueError('Morr Surgery must belong to this actual battle')
                    if (surgery_consumed is not None
                            and entry.result.source_request.consumed_risk_ids!=surgery_consumed):
                        raise ValueError('Morr cannot rewind consumed Surgery risk sources')
                    surgery_consumed=entry.result.consumed_risk_ids
                    if entry.disfigurement is not None:disfigurements.append(entry.disfigurement)
                if type(entry) is MorrCatastrophicMiscast:
                    # Accepted C37: PG159's real destruction is further harm,
                    # not merely a death flag which the ward can defer. It
                    # physically ends PG145's required continuous contact.
                    for identifier,contact in tuple(contacts.items()):
                        contacts[identifier]=observe_morr_contact(contact,replace(contact.latest,
                            observation_id=entry.source_id+':morr-contact-destroyed:'+identifier,
                            touching_confirmed=False,contact_source_id=entry.source_id))
                    body_destroyed=entry.body_destroyed
                    reanimation_forbidden=not entry.can_be_reanimated
                if entry.fatal:pending.append(entry)
                current=(replace(entry.state,dead=False) if entry.fatal
                    and type(entry.state) is CharacterInjuryState and any(row.active for row in contacts.values()) else entry.state)
                if entry.fatal and not any(row.active for row in contacts.values()):dead=True
            # PG123/191: unconsciousness entails Defenceless, whereas a
            # conscious subject forbidden voluntary actions need not be
            # Defenceless. The actual C38 bank owns this continuing cause;
            # do not invent another numbered Wound or an effect duration.
            if type(current) is CharacterInjuryState and (any(not wound.current_facts.conscious for wound in terminal_wounds)
                    or consciousness_fact is not None and not consciousness_fact.conscious):
                current=replace(current,conditions=current.conditions.with_condition(Condition.DEFENCELESS))
            if consciousness_fact is not None and not consciousness_fact.conscious:
                current=replace(current,conditions=current.conditions.with_condition(Condition.DEFENCELESS))
        object.__setattr__(self,'state',current)
        object.__setattr__(self,'dead',dead)
        object.__setattr__(self,'pending_causes',tuple(pending))
        object.__setattr__(self,'current_contact',next(iter(contacts.values())))
        object.__setattr__(self,'current_contacts',tuple(contacts.values()))
        object.__setattr__(self,'daily_wounds',daily)
        object.__setattr__(self,'disfigurements',tuple(disfigurements))
        object.__setattr__(self,'body_destroyed',body_destroyed)
        object.__setattr__(self,'reanimation_forbidden',reanimation_forbidden)
        object.__setattr__(self,'terminal_wounds',tuple(terminal_wounds))

    @property
    def protected(self):
        return not self.dead and any(contact.active for contact in self.current_contacts)

    @property
    def consciousness_fact(self):
        for entry in reversed(self.entries):
            if type(entry) is MorrConsciousnessChange:return entry.fact
            if type(entry) is MorrMiracleHealing and entry.consciousness_fact is not None:
                return entry.consciousness_fact
        return None

    @property
    def consciousness_independent_conditions(self):
        return next((entry.independent_conditions for entry in reversed(self.entries)
            if type(entry) is MorrConsciousnessChange or type(entry) is MorrMiracleHealing
                and entry.consciousness_fact is not None),frozenset())

    def contact_for(self,instance_id):
        _id(instance_id,'Morr contact instance')
        contact=next((row for row in self.current_contacts if row.activation.instance_id==instance_id),None)
        if contact is None:raise ValueError('Morr contact is not an actual granted invocation of this body')
        return contact

    @property
    def terminal_usable_hands(self):
        return self._terminal_hands(self.terminal_wounds)

    @staticmethod
    def _terminal_hands(wounds):
        from towr.domain.weapon_inventory_models import WeaponGrip
        return tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT)
            if all(hand in wound.current_facts.usable_hands for wound in wounds))

    @property
    def terminal_allows_consciousness(self):
        return all(wound.current_facts.conscious for wound in self.terminal_wounds)

    @property
    def terminal_allows_voluntary_actions(self):
        return all(wound.current_facts.voluntary_actions_allowed for wound in self.terminal_wounds)

    @property
    def terminal_allows_voluntary_movement(self):
        return all(wound.current_facts.voluntary_movement_allowed for wound in self.terminal_wounds)


def append_morr_mortality(ledger:MorrMortalityLedger,entry)->MorrMortalityLedger:
    if type(ledger) is not MorrMortalityLedger or replace(ledger)!=ledger:
        raise TypeError('Morr mortality update requires its actual complete preceding ledger')
    return replace(ledger,entries=(*ledger.entries,entry))

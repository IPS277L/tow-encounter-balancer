"""Source-bound journal for the bounded PC melee encounter (ADR-0065)."""
from __future__ import annotations
from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_source_snapshots

from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
from towr.domain.pc_combat_equipment_models import validate_pc_weapon_inventory
from towr.domain.weapon_inventory_models import WeaponInventoryState, WeaponItemLocation, WeaponGrip
from towr.domain.tool_inventory_models import ToolInventoryState, ToolInventoryTransition, initial_tool_inventory
from towr.domain.pc_musician_effect_models import PcMusicianActionProof, PcMusicianSignalProof
from towr.domain.pc_musician_tactics import PcMusicianIntentProof
from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
from towr.domain.pc_oath_models import (
    PcOathActor, PcLadyPrayerProof, PcOathNegationAckProof, initial_pc_oaths, lady_prayer_selected,
)
from towr.domain.pc_vow_models import PcQuestingRecoveryProof, PcGrailNearMissProof
from towr.domain.pc_hatred_models import PcHatredState, PcHatredProof
from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof
from towr.domain.pc_quickening_storm_models import (PcQuickeningStormActivationProof, PcQuickeningStormCleanupProof,
    PcQuickeningStormChargeAbandonedProof, expected_quickening_storm_activation,
    expected_quickening_storm_cleanup, expected_quickening_storm_charge_abandonment)
from towr.domain.pc_drunken_rampage_models import PcDrunkenRampageProof,PcDrunkenRampageAbandonedProof,expected_drunken_rampage,expected_drunken_abandonment
from towr.domain.pc_hail_arrow_models import PcReactionChargeAbandonedProof,expected_reaction_charge_abandonment
from towr.domain.pc_charging_bull_models import PcChargingBullProof
from towr.domain.pc_interceptor_models import (PcInterceptorWindow,PcInterceptorOpenProof,PcInterceptorDecisionProof,PcInterceptorAdvanceProof,PcInterceptorEndProof)
from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof,PcInterceptorTerrainProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.pc_weapon_inventory import PcWeaponSwapProof,initial_pc_weapon_inventory
from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent, build_pc_attack_weapon_intent, weapon_use_hand
from towr.domain.weapon_use_models import WeaponUse, WeaponProtectionUse
from towr.domain.talent_armour_bane_models import ArmourBaneApplication
from towr.domain.talent_allies_in_arms_models import AlliesInArmsApplication
from towr.domain.pc_immediate_attack_models import PcBashDecisionProof,PcImmediateStrikeProof

from towr.domain.potion_models import ConsumableItem, ConsumableKind
from towr.domain.potion_recover_models import HealingPotionRecoverSource
from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof, selected_npc_potion
from towr.domain.pc_carpet_models import PcCarpetMoveProof
from towr.domain.pc_gauntlet_models import PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof
from towr.domain.pc_hail_arrow_models import PcHailArrowShot
from towr.domain.pc_silver_horn_models import (PcSilverHornActionProof,PcSilverHornEffectProof,
    PcSilverHornTerrainProof,PcSilverHornEndProof)
from towr.domain.pc_enchanted_drinks_models import PcWhisperRecoverProof, PcEnchantedDrinkProof, selected_whisper_use
from towr.domain.pc_potion_models import (PcPotionRecoverProof, ENHANCEMENT_CHARACTERISTICS,
    pc_effective_definition, selected_pc_potion)
from towr.domain.pc_magic_models import (PcMagicPending,PcMagicModifier,PcMagicTask,
    PcCastingProof,PcMagicInterruptionProof,PcMiscastRollProof,PcMagicEffectProof,PcMagicCleanupProof,PcNpcMagicRecoverProof,PcPettyHazardExposure,
    PcMagicUnsupported,pc_magic_unsupported,expected_magic_interruption)
from towr.domain.pc_smash_models import PcSmashOpposition
from towr.domain.pc_pit_of_despair_models import PcPitDeadline, PcPitRelease, PcInitialPitBurial
from towr.domain.pc_curse_of_years_models import PcInitialAgeing
from towr.domain.pc_seance_models import PcInitialVoiceLoss
from towr.domain.pc_initial_material_models import PcInitialCombustion, PcInitialRustDestruction, PcInitialSmash
from towr.domain.pc_countercasting_models import (PcCastingTestProof,PcCastingCommitProof,
    PcCountercastingProof,PcCountercastingMiscastProof,expected_countercasting_miscast,
    PcCastingWindow,validate_casting_window)
from towr.domain.pc_ongoing_spell_models import (PcOngoingDispelWindow,PcOngoingDispelTestProof,
    PcOngoingMaintenanceProof,PcOngoingDispelCommitProof,PcOngoingMiscastProof,
    PcOngoingBattleEndProof,validate_ongoing_state,expected_ongoing_miscast,expected_ongoing_battle_end)
from towr.domain.pc_generated_talents import (PcWildAttackProof,PcDefensiveStanceProof,
    expected_wild_attack,pending_wild_attack,generated_attack_quality)

from dataclasses import dataclass, field, fields, is_dataclass, replace
from towr.domain.pc_companion_models import PcMountCompanionState
from towr.domain.faith_summon_models import SummonedNpcState
from towr.domain.pc_mount_retention_models import PcMountRetentionProof
from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
from towr.domain.pc_companion_landing_models import PcCompanionLandingProof
from towr.domain.pc_monster_landing_models import PcMonsterFlightLoss, PcMonsterLandingProof, monster_flight_losses_after
from towr.domain.pc_back_in_saddle_models import PcBackInSaddleMoveProof,PcBackInSaddleRecoverProof
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_aftermath_models import PcAftermathResult
    from towr.domain.pc_familiar_models import PcFamiliarState
    from towr.domain.pc_faith_models import PcFaithActor
    from towr.domain.pc_reinforcement_models import PcReinforcementState
    from towr.domain.faith_morr_death_models import MorrMortalityLedger,MorrTerminalWoundApplication
    from towr.domain.pc_weighted_net_models import PcNetDrop,PcNetThrowLanding

from towr.domain.action_execution_models import AttackActionExecutionRequest, AttackActionExecutionResult
from towr.domain.attack_models import AttackRequest, AttackOutcome, DamageImpactSpec, ImpactOutcome, MissConsequence, NearbyTargetsStaggerSpec
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.pc_weapon_models import (pc_weapon_damage, pc_weapon_test_modifiers,
    pc_weapon_attack_modifiers, pc_weapon_damage_modifiers,pc_weapon_requires_two_hands)
from towr.domain.pc_npc_ability_models import (pc_npc_outnumbering_modifier,pc_npc_allows_give_ground,
    pc_npc_allows_enemy_higher_ground,
    pc_npc_attack_modifiers,pc_npc_damage_modifiers,pc_npc_stagger_defeat_spec,
    pc_npc_wound_dice_modifiers)
from towr.domain.pc_npc_wound_models import PcNpcBrokenTurnUnsupported, PcNpcBrokenWaveTurnUnsupported, pc_npc_broken_turn_unsupported
from towr.domain.pc_npc_exit_models import PcNpcExitProof
from towr.domain.pc_minion_defeat_models import validate_pc_minion_defeat_equipment
from towr.domain.pc_npc_distraction_models import (PcNpcDistractionSource,PcNpcWaveDistractionSource,PcNpcCleavingDistractionSource,PcNpcPortalPriceDistractionSource,PcNpcDrownedDistractionSource,PcNpcDistractionExpiredProof,
    validate_pc_npc_distractions,expected_pc_npc_distraction_expiry,pc_npc_distraction_test_modifiers)
from towr.domain.pc_npc_grudge_models import (PcNpcGrudgeDistractionSource,PcNpcGrudgeEncounterProof,
    pc_npc_grudge_melee_modifiers,expected_pc_npc_grudge_encounter)
from towr.domain.pc_bestigor_models import (PcNpcBloodRageProof, PcBestigorGloriousSource, PcBestigorWaveGloriousSource,PcBestigorDrownedGloriousSource,
    expected_pc_npc_blood_rage, pc_bestigor_attack_quality)
from towr.domain.pc_warped_form_models import (PcWarpedFormActivationProof, PcWarpedFormTargetProof,
    PcWarpedFormProfileProof, PcWarpedFormMinionDefeatProof, PcWarpedFormEndProof,
    current_warped_form, expected_pc_warped_form_activation)
from towr.domain.pc_flagellant_models import (PcNpcRecoverProof, PcFlagellantMissWoundProof,
    validate_pc_flagellant_conditions, flagellant_conditions, pc_flagellant_recover_selected,
    pc_flagellant_first_stagger_spec)
from towr.domain.pc_ranged_models import (PcRangedShotProof,PcRangedReloadProof,PcRangedHelpUseProof,initial_pc_ranged,
    pc_ranged_unsupported,ranged_reload_declaration,prepare_pc_ranged_shot,pc_repeater_attack_modifiers,
    pc_ranged_profile_modifiers, pc_conditioned_ranged_attack)
from towr.domain.reload_models import FreeReloadWeaponState, ReloadableWeaponState
from towr.domain.pc_short_opening_models import (PcNpcApproachProof, PcRangedCloseUnsupported,
    pc_enemy_range, pc_has_close_enemy, expected_pc_npc_approach, validate_pc_approaches)
from towr.domain.pc_battlefield_models import PcBattlefieldState, build_pc_initial_battlefield
from towr.domain.pc_mount_models import (PcMountedState,PcDismountProof,initial_pc_mounts,
    validate_pc_mounts,expected_pc_dismount,pc_is_mounted,pc_mounted_attack_effects)
from towr.domain.pc_npc_shield_models import (PcNpcShieldState,PcNpcShieldDropProof,PcNpcShieldRecoverProof,
    initial_npc_shields,validate_npc_shields,build_npc_shield_pickup)
from towr.domain.pc_briarroot_models import (PcBriarrootBinding,PcBriarrootProof,PcBriarrootReleaseProof,
    validate_briarroot_bindings)
from towr.domain.pc_demigryph_models import PcDemigryphIntentProof,PcDemigryphStrikeProof
from towr.domain.pc_falling_models import (PcFallingProof,PcFallingAcknowledgementProof,
    expected_pc_falling_request,falling_acknowledgement_source)
from towr.domain.pc_throwing_inventory_models import PcThrowingInventoryReceipt
from towr.domain.pc_weapon_area_models import (
    PcWeaponAreaSnapshot,PcWeaponAreaConditionProof,PcWeaponAreaEndProof,
    PcWeaponHazardProof,PcWeaponHazardCompletionProof,current_weapon_area,
    expected_ablaze_hazard,weapon_hazard_completion)
from towr.domain.pc_monster_breath_models import PcMonsterBreathProof, current_monster_breath
from towr.domain.pc_wyvern_stench_models import PcWyvernStenchEntry, PcWyvernStenchProof, expected_wyvern_stench, expected_wyvern_stench_focus, wyvern_stench_entries_after, validate_wyvern_stench_entries
from towr.domain.pc_unsteady_models import PcUnsteadyFall, expected_unsteady_hazard, unsteady_falls_after, validate_unsteady_falls
from towr.domain.pc_necropolis_curse_models import PcNecropolisCurse,necropolis_curses_after,validate_necropolis_curses,expected_necropolis_curse
from towr.domain.pc_monster_regeneration_models import PcRegenerationState, PcTrollRegenerationProof, PcMonstrousRegenerationProof, regeneration_after, validate_regeneration_bank
from towr.domain.pc_extinguish_models import PcExtinguishProof,pc_extinguish_selected
from towr.domain.pc_magic_weapon_models import PcMagicWeaponAttackReceipt,PcScarabChargeProof
from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
from towr.domain.pc_terrain_models import PcTerrainTraversalProof,expected_pc_terrain_traversal
from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof
from towr.domain.pc_give_ground_models import PcGiveGroundProof,PcAfterGiveGroundProof
from towr.domain.pc_necromancy_battlefield_models import PcDwellersBurial
from towr.domain.pc_brawn_displacement_models import PcBrawnShoveProof
from towr.domain.brawn_impact_models import BrawnDisplacementRequest
from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
from towr.domain.pc_broken_battlefield_models import (PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof,
    expected_pc_broken_battlefield_step)
from towr.domain.pc_mount_attack_models import (PcMountedAttackIntent,pc_uses_mount_attack,
    build_pc_mounted_attack_intent,prepare_pc_mounted_attack)
from towr.domain.pc_briarroot_weapon_models import (PcBriarrootDroppedWeapon,
    PcBriarrootWeaponDropProof,PcBriarrootWeaponPickupProof,PcBriarrootWeaponApproachProof,
    PcBriarrootWeaponPickup,validate_briarroot_dropped_weapons,
    briarroot_weapon_on_ground,can_pickup_briarroot_weapon,build_briarroot_weapon_drop)
from towr.domain.pc_weighted_net_models import (PcWeightedNetState,PcNetThrowLanding,PcNetDrop,
    PcNetReleaseProof,PcNetPickupProof,PcNetApproachProof,PcNetIncidentalPickupProof,
    initial_weighted_nets,validate_weighted_net_bank,weighted_net_condition_sources,
    weighted_net_recovery_options,selected_weighted_net_recovery)
from towr.domain.pc_battlefield_manoeuvre_models import (PcBattlefieldChargeProof,PcBattlefieldRunProof,PcBattlefieldCarefulProof,
    current_pc_charge,pc_charge_attack_modifiers,proposed_pc_battlefield_manoeuvre)
from towr.domain.pc_battlefield_movement_models import (
    PcBattlefieldMoveProof, PcBattlefieldRecoverProof, validate_pc_battlefield_history,
    pc_battlefield_attack_available, pc_battlefield_npc_recover_selected,
    pc_battlefield_allows_outnumbering,
)
from towr.domain.pc_npc_ranged_models import (
    PcNpcRangedShotProof, PcNpcRangedReloadProof, initial_pc_npc_weapon_inventories,
    validate_pc_npc_ranged_weapons, pc_npc_ranged_weapon, npc_ranged_reload_declaration,
    prepare_pc_npc_ranged_shot,
)
from towr.domain.pc_shield_models import (PcShieldState, PcShieldLocation, PcShieldReleaseProof,
    initial_pc_shield, pc_has_working_shield, pc_shield_recover_hand, pc_shield_recover_needed,
    pc_shield_resilience, expected_pc_shield_release,
    PcShieldDropProof, PcShieldApproachProof, PcShieldPickup, validate_pc_shields)
from towr.domain.ranged_weapon_attack_preparation_models import BLUNDERBUSS_NEARBY_STAGGER_RULE_ID
from towr.domain.pc_aim_models import (PcAimProof, PcAimSecondActionProof, PcAimConsumptionProof,
    validate_pc_aim_history, expected_pc_aim_consumption, pc_hochland_needs_aim, pc_aim_attack_modifiers)
from towr.domain.pc_npc_aim_models import (PcNpcAimProof,PcNpcAimConsumptionProof,
    validate_pc_npc_aim_history,expected_npc_aim_consumption,npc_needs_aim)
from towr.domain.pc_blunderbuss_models import (PcBlunderbussNearbyProof, PcBlunderbussSnapshot,
    PcBlunderbussTargetProof,PcBlunderbussProfileProof,PcBlunderbussEndProof,PcBlunderbussMinionDefeatProof,
    current_pc_blunderbuss_wave,pc_blunderbuss_pending_npc_target,validate_pc_blunderbuss_history)
from towr.domain.pc_net_models import (PcNetConditionSource, PcNpcNetDrawProof,
    net_condition_sources_from_attack, selected_pc_npc_net_attack, expected_pc_npc_net_draw)
from towr.domain.pc_hit_condition_models import (PcHitConditionSource,active_hit_condition_sources,
    retain_pc_hit_conditions)
from towr.domain.pc_backup_weapon_models import (pc_active_weapon, pc_preferred_weapon_hand,
    pc_active_weapon_item_id)
from towr.domain.crushed_rib_test_models import CRUSHED_RIB_TEST_RULE_ID
from towr.domain.fate_models import FateSessionState, FateNearMissBurnRequest, FateGloriousSpendResult, FATE_NEAR_MISS_RULE_ID
from towr.domain.infection_models import DailyWoundState
from towr.domain.help_models import HelpActionExecutionRequest, HelpActionExecutionResult, HelpBonusApplicationResult
from towr.domain.automatic_help_models import (AutomaticHelpActionRequest,AutomaticHelpActionResult,
    AutomaticHelpBonusApplicationResult)
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundType, ProfileInjuryState, ProfileNpcType,
    ProfileStateChangeRequest, WoundConditionEffect, WoundConsequence, WoundConsequenceRequest,
    WoundEffectDuration, WoundEnduranceFailure, WoundEnduranceTestRequest, WoundEnduranceTestResult,
    WoundRestriction, WoundRestrictionEffect, WoundChoiceRequest, WoundChoiceResult, WoundChoice, WoundEntryId,
    MinionStaggerDefeatCause, LastRitesMinionDestructionCause,
)
from towr.domain.pc_heavy_wound_models import (PcBodyFact, PcBodyFactKind, available_sides, usable_hands, injured_hands, usable_weapon_hand, has_ongoing_condition, critical_for_hand)
from towr.domain.critical_injury_models import CriticalInjuryTestResult
from towr.domain.pc_profile_critical_models import PcProfileCriticalProof,PcMountedProfileCriticalProof
from towr.domain.magic_models import WizardMagicState
from towr.domain.pc_magic_actor_models import (PcNpcMagicState,initial_npc_magic,
    validate_npc_magic,source_actor_magic_capable)
from towr.domain.minion_defeat_models import MinionDefeatDecision
from towr.domain.npc_roster_models import NpcParticipantSnapshot
from towr.domain.pc_melee_models import (
    PcMeleeWeapon,PcMeleePolicy,
    PcFatePolicy, PcMeleeScenario, PcWeaponHand, PcTwoHandedGrip, validate_pc_melee_scenario_admission,
)
from towr.domain.protection_models import (
    ProtectionPreparationRequest, ProtectionPreparationResult, ProtectionTestOption,
)
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverActionExecutionResult, RecoverConditionTarget,
    RecoverMode, RecoverObjectInteractionFollowUp, RecoverStandardChoice,
)
from towr.domain.resolution_models import (AttackerStaggerRequest, KernelAttackRequest, TargetInjuryPolicy,
    ConsumeWoundNegationRequest, NearbyTargetsStaggerRequest,HazardExposureRequest,
    GiveGroundRequest,ConditionAfterGiveGroundRequest,MonstrosityReactionRequest)
from towr.domain.pc_cleaving_blow_models import (
    PcCleavingStartProof,PcCleavingTargetProof,PcCleavingProfileProof,
    PcCleavingMinionDefeatProof,PcCleavingEndProof,validate_cleaving_history,
    current_cleaving_wave,expected_cleaving_start,cleaving_pending_npc_target,
)
from towr.domain.pc_npc_champion_models import (NpcChampionMetadata,NpcChampionShieldDrop,PcNpcChampionRecoverProof,
    initial_npc_champions,validate_npc_champions,npc_champion_pending_owner,is_npc_champion)
from towr.domain.injury_models import injury_is_defeated
from towr.domain.test_models import (
    DiceModifier, QualityModifier, RerollTrace, RollTrace, Skill, TestQuality, TestRequest, TestResult,
    _expected_initial_roll_parameters,
)
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatRoundAdvanceResult,
    CombatRoundState, CombatSide, CombatTurnEndResult, CombatTurnParticipant, CombatTurnStartResult,
    CombatTurnState, CombatActionSlotResult, CombatActionSlot,ManoeuvreKind,
)
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionRequest, CharacterWoundLifecycleCompletionResult,
    CharacterWoundLifecycleRollResult,
)


class PcMeleeOutcome(str, Enum):
    OBJECTIVE_ACHIEVED = "objective_achieved"
    PARTY_DEFEATED = "party_defeated"
    ROUND_LIMIT = "round_limit"
    UNSUPPORTED_PATH = "unsupported_path"


# Keep the declared bank aligned with the continuations admitted below by
# validate_pc_melee_state_source; the prepared owner also enforces this type.
PcMeleePending = (
    WoundEnduranceTestRequest | WoundConsequenceRequest | WoundChoiceRequest
    | AttackerStaggerRequest | ProfileStateChangeRequest | HazardExposureRequest
    | GiveGroundRequest | ConditionAfterGiveGroundRequest | BrawnDisplacementRequest | MonstrosityReactionRequest
    | MinionStaggerDefeatCause | LastRitesMinionDestructionCause | ConsumeWoundNegationRequest | NearbyTargetsStaggerRequest
)


@dataclass(frozen=True, slots=True)
class PcMeleeUnsupported:
    actor_id: str
    source_id: str
    reason: str
    wound_sequence: int
    table_total: int

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise ValueError('unsupported PC result requires its owner')
        if (type(self.reason) is not str or self.reason not in ('unavailable_anatomical_target','two_handed_grip_unavailable',
                'ranged_grip_unavailable','ranged_reload_hands_unavailable')
                or type(self.source_id) is not str or not self.source_id):
            raise ValueError('unsupported PC result requires an exact Wound source')
        for value in (self.wound_sequence, self.table_total):
            if type(value) is not int or value < 1:
                raise ValueError('unsupported Wound values must be positive integers')
        if not 11 <= self.table_total <= 23:
            raise ValueError('anatomical stop requires a heavy Wound source')
        if self.reason in ('two_handed_grip_unavailable','ranged_grip_unavailable',
                'ranged_reload_hands_unavailable') and self.table_total not in (16,18,20):
            raise ValueError('two-handed grip stop requires its actual arm/clutch Wound')


from towr.domain.wound_expiry_models import TimedWoundCondition as PcTimedWound


@dataclass(frozen=True, slots=True)
class PcFateDecline:
    actor_id: str
    source_id: str
    window: str
    policy: PcFatePolicy

    def __post_init__(self):
        if type(self.window) is not str or self.window not in ('test', 'wound', 'action'):
            raise ValueError('unknown PC Fate decision window')
        if type(self.policy) is not PcFatePolicy:
            raise TypeError('PC Fate decision requires its typed strategy')
        if any(type(v) is not str or not v for v in (self.actor_id, self.source_id)):
            raise ValueError('PC Fate decline requires actor and source')


@dataclass(frozen=True, slots=True)
class PcMeleeParticipantState:
    actor_id: str
    injury: CharacterInjuryState
    weapon_inventory: WeaponInventoryState
    fate: FateSessionState
    daily_wounds: DailyWoundState
    timed_wounds: tuple[PcTimedWound, ...] = ()
    body_facts: tuple[PcBodyFact, ...] = ()
    hit_condition_sources: tuple[PcHitConditionSource,...] = ()
    net_condition_sources: tuple[PcNetConditionSource,...] = ()
    shield: PcShieldState | None = field(default=None,kw_only=True)
    potions: tuple[ConsumableItem, ...] = field(default=(), kw_only=True)
    enhancements: tuple[str, ...] = field(default=(), kw_only=True)
    magic: WizardMagicState | None = field(default=None, kw_only=True)
    tool_inventory: ToolInventoryState = field(default_factory=ToolInventoryState, kw_only=True)
    terminal_body: tuple[MorrTerminalWoundApplication, ...] = field(default=(), kw_only=True)

    def __post_init__(self):
        if type(self.tool_inventory) is not ToolInventoryState:
            raise TypeError('PC tools require their actual typed physical inventory')
        replace(self.tool_inventory)
        if self.magic is not None:
            if type(self.magic) is not WizardMagicState:
                raise TypeError('PC magic must retain its typed runtime')
            replace(self.magic)
        if type(self.weapon_inventory) is not WeaponInventoryState:
            raise TypeError('PC weapon inventory requires its exact shared runtime state')
        replace(self.weapon_inventory)
        if type(self.potions) is not tuple or any(type(item) is not ConsumableItem for item in self.potions):
            raise TypeError('PC potion state requires typed supplies')
        for item in self.potions:
            replace(item)
        if len({item.id for item in self.potions}) != len(self.potions):
            raise ValueError('PC potion supplies must have unique instance IDs')
        if (type(self.enhancements) is not tuple or len(set(self.enhancements)) != len(self.enhancements)
                or any(name not in ENHANCEMENT_CHARACTERISTICS for name in self.enhancements)):
            raise ValueError('PC enhancements require unique supported Characteristics')
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('PC state requires its actor ID')
        if not isinstance(self.injury, CharacterInjuryState) or not isinstance(self.fate, FateSessionState):
            raise TypeError('PC state requires PLAYER injury and actual Fate session')
        if not isinstance(self.daily_wounds, DailyWoundState):
            raise TypeError('PC state requires typed daily Wound history')
        if self.fate.actor_id != self.actor_id or self.daily_wounds.target_id != self.actor_id:
            raise ValueError('PC Fate/daily histories belong to another actor')
        if self.shield is not None:
            if type(self.shield) is not PcShieldState:
                raise TypeError('PC shield must retain its exact runtime state')
            replace(self.shield)
        if type(self.hit_condition_sources) is not tuple:
            raise TypeError('hit Condition sources must be a canonical tuple')
        for source in self.hit_condition_sources:
            if type(source) is not PcHitConditionSource:
                raise TypeError('hit Condition bank requires exact typed sources')
            replace(source)
            if source.target_id!=self.actor_id:
                raise ValueError('hit Condition source belongs to another target')
        if len({s.application_id for s in self.hit_condition_sources})!=len(self.hit_condition_sources):
            raise ValueError('a successful hit may register its Condition source only once')
        if self.hit_condition_sources and not self.injury.conditions.has(Condition.DRAINED):
            raise ValueError('active hit Condition source cannot lose its Drained flag')
        if type(self.net_condition_sources) is not tuple:
            raise TypeError('Net causes must retain their canonical tuple')
        for source in self.net_condition_sources:
            if type(source) is not PcNetConditionSource:
                raise TypeError('Net bank requires its exact typed causes')
            replace(source)
            if source.target_id!=self.actor_id:
                raise ValueError('Net cause belongs to another PC')
        if len({s.application_id for s in self.net_condition_sources})!=len(self.net_condition_sources):
            raise ValueError('Net cause cannot be registered twice')
        if self.net_condition_sources and not self.injury.conditions.has(Condition.BURDENED):
            raise ValueError('Net cause cannot lose its Burdened flag')
        if not isinstance(self.timed_wounds, (tuple, list)):
            raise TypeError('PC expiry sources must be ordered')
        object.__setattr__(self, 'timed_wounds', tuple(self.timed_wounds))
        if any(not isinstance(e, PcTimedWound) or e.effect not in self.injury.active_wound_effects for e in self.timed_wounds):
            raise ValueError('PC expiry must refer to a current actual effect')
        if len({e.effect for e in self.timed_wounds}) != len(self.timed_wounds):
            raise ValueError('PC expiry sources must not repeat')
        if type(self.body_facts) is not tuple:
            raise TypeError('body facts require a canonical ordered tuple')
        for fact in self.body_facts:
            if type(fact) is not PcBodyFact:
                raise TypeError('body facts must be typed')
            replace(fact)
            if fact.wound_sequence > len(self.injury.wounds):
                raise ValueError('body fact lacks its actual Wound')
            rows = {PcBodyFactKind.INJURED_HAND:(12,),PcBodyFactKind.UNUSABLE_ARM:(16,),
                PcBodyFactKind.LOST_ARM:(20,),PcBodyFactKind.LOST_LEG:(21,),PcBodyFactKind.LOST_EYE:(19,),
                PcBodyFactKind.LOST_FINGER:(12,),PcBodyFactKind.LOST_TEETH:(11,),PcBodyFactKind.CLUTCH_STOMACH:(18,)}
            if self.injury.wounds[fact.wound_sequence-1].table_total not in rows[fact.kind]:
                raise ValueError('body fact differs from its actual Wounds Table source')
        if len(set(self.body_facts)) != len(self.body_facts):
            raise ValueError('body fact cannot be applied twice')
        from towr.domain.pc_terminal_body_models import validate_terminal_body
        validate_terminal_body(self)


    @property
    def weapon_hand(self):
        from towr.domain.pc_weapon_inventory import pc_hand
        item=self.weapon_inventory.active
        return pc_hand(item.grip) if item is not None and item.location is WeaponItemLocation.HELD else None

    @property
    def using_backup_weapon(self):
        # Read-only strategy view. It cannot change the selected physical unit.
        inventory=self.weapon_inventory
        primary=next((item for item in inventory.items
            if item.source.initial_location is WeaponItemLocation.HELD),None)
        return primary is not None and inventory.active_item_id is not None and inventory.active_item_id!=primary.id

    @property
    def ranged(self):
        from towr.domain.pc_weapon_inventory import pc_member_ranged
        return pc_member_ranged(self)


from towr.domain.pc_trained_pet_models import PcPetState

@dataclass(frozen=True, slots=True)
class _PcMeleeFrame:
    source: PcMeleeScenario
    round_state: CombatRoundState
    party: tuple[PcMeleeParticipantState, ...]
    enemies: tuple[NpcParticipantSnapshot, ...]
    pending: tuple[PcMeleePending, ...] = ()
    pending_wound: CharacterWoundLifecycleRollResult | None = None
    pending_actor_id: str | None = None
    history: tuple[PcMeleeProof, ...] = field(default=(), repr=False)
    reinforcements: tuple[PcReinforcementState,...] = field(default=(),kw_only=True)
    oaths: tuple[PcOathActor, ...] = field(default=(), kw_only=True)
    magic_pending: PcMagicPending | None = field(default=None,kw_only=True)
    casting_window: PcCastingWindow | None = field(default=None,kw_only=True)
    ongoing_dispel_window: PcOngoingDispelWindow | None = field(default=None,kw_only=True)
    magic_modifiers: tuple[PcMagicModifier, ...] = field(default=(),kw_only=True)
    magic_notes: tuple[PcMagicTask, ...] = field(default=(),kw_only=True)
    npc_magic: tuple[PcNpcMagicState,...] = field(default=(),kw_only=True)
    npc_distractions: tuple[PcNpcDistractionSource | PcNpcGrudgeDistractionSource | PcNpcWaveDistractionSource | PcNpcCleavingDistractionSource | PcNpcPortalPriceDistractionSource | PcNpcDrownedDistractionSource, ...] = ()
    hatred: tuple[PcHatredState, ...] = field(default=(), kw_only=True)
    interceptions: tuple[PcInterceptorWindow,...] = field(default=(),kw_only=True)
    approached_npc_ids: tuple[str, ...] = field(default=(),kw_only=True)
    battlefield: PcBattlefieldState | None = field(default=None,kw_only=True)
    mounts: tuple[PcMountedState, ...] = field(default=(),kw_only=True)
    companions: tuple[PcMountCompanionState, ...] = field(default=(),kw_only=True)
    pets: tuple[PcPetState,...] = field(default=(),kw_only=True)
    summons: tuple[SummonedNpcState, ...] = field(default=(),kw_only=True)
    weighted_nets: tuple[PcWeightedNetState, ...] = field(default=(),kw_only=True)
    npc_shields: tuple[PcNpcShieldState, ...] = field(default=(),kw_only=True)
    briarroot_bindings: tuple[PcBriarrootBinding, ...] = field(default=(),kw_only=True)
    briarroot_dropped_weapons: tuple[PcBriarrootDroppedWeapon, ...] = field(default=(),kw_only=True)
    npc_champions: tuple[NpcChampionMetadata,...] = field(default=(),kw_only=True)
    faith_actors: tuple[PcFaithActor,...] = field(default=(),kw_only=True)
    familiars: tuple[PcFamiliarState,...] = field(default=(),kw_only=True)
    familiar_destructions: tuple[PcFamiliarDestructionProof,...] = field(default=(),kw_only=True)
    morr_protections: tuple[MorrMortalityLedger,...] = field(default=(),kw_only=True)
    monster_flight_losses: tuple[PcMonsterFlightLoss, ...] = field(default=(), kw_only=True)
    regeneration: tuple[PcRegenerationState, ...] = field(default=(), kw_only=True)
    unsteady_falls: tuple[PcUnsteadyFall, ...] = field(default=(), kw_only=True)
    necropolis_curses: tuple[PcNecropolisCurse,...] = field(default=(),kw_only=True)
    wyvern_stench_entries: tuple[PcWyvernStenchEntry, ...] = field(default=(), kw_only=True)
    faith_combat_steps: tuple[PcFaithCombatProof,...] = field(default=(),kw_only=True,repr=False)

    def _validate_full_state(self):
        if not isinstance(self.source, PcMeleeScenario) or not isinstance(self.round_state, CombatRoundState):
            raise TypeError('PC owner requires source scenario and combat clock')
        if type(self.oaths) is not tuple or any(type(row) is not PcOathActor for row in self.oaths):
            raise TypeError('native oath owners require their exact immutable actor bank')
        for row in self.oaths:
            replace(row)
        if len({row.actor_id for row in self.oaths}) != len(self.oaths):
            raise ValueError('native oath actor cannot repeat its resource bank')
        if self.magic_pending is not None:
            if type(self.magic_pending) is not PcMagicPending:
                raise TypeError('PC pending magic must be typed')
            replace(self.magic_pending)
            from towr.domain.pc_magic_actor_models import actor_magic_capable
            exposure = any(type(proof) is PcPettyHazardExposure and proof.id == self.magic_pending.source_id
                and proof.owner_id == self.magic_pending.caster_id for proof in self.history)
            from towr.domain.pc_hail_arrow_models import is_hail_pending
            if not exposure and not is_hail_pending(self) and not actor_magic_capable(self,self.magic_pending.caster_id):
                raise ValueError('pending magic must belong to an actual source Wizard')
        validate_npc_magic(self)
        validate_casting_window(self)
        if self.casting_window is not None and self.ongoing_dispel_window is not None:
            raise ValueError('Casting and Dispelling cannot occupy the same native continuation')
        validate_ongoing_state(self)
        for bank,cls in ((self.magic_modifiers,PcMagicModifier),(self.magic_notes,PcMagicTask)):
            if type(bank) is not tuple or any(type(value) is not cls for value in bank):
                raise TypeError('PC magic banks require exact ordered tuples')
            for value in bank:
                replace(value)
        for name in ('party', 'enemies', 'pending', 'history'):
            if not isinstance(getattr(self, name), (tuple, list)):
                raise TypeError('PC owner collections must be ordered')
            object.__setattr__(self, name, tuple(getattr(self, name)))
        from towr.domain.pc_faith_models import validate_native_faith
        from towr.domain.pc_faith_journal_models import validate_native_faith_journal
        validate_native_faith(self)
        from towr.domain.pc_familiar_models import validate_pc_familiars
        validate_pc_familiars(self)
        validate_native_faith_journal(self)
        validate_pc_approaches(self)
        validate_pc_battlefield_history(self)
        from towr.domain.pc_swarm_models import validate_native_swarm_progress
        validate_native_swarm_progress(self)
        validate_pc_mounts(self)
        from towr.domain.pc_mount_companion_owner import validate_pc_companions
        validate_pc_companions(self)
        from towr.domain.pc_trained_pet_models import validate_pc_pets
        validate_pc_pets(self)
        from towr.domain.pc_summon_models import validate_pc_summons
        validate_pc_summons(self)
        from towr.domain.pc_reinforcement_models import validate_pc_reinforcements
        validate_pc_reinforcements(self)
        validate_weighted_net_bank(self)
        validate_npc_shields(self)
        validate_pc_shields(self)
        validate_npc_champions(self)
        from towr.domain.pc_tool_models import validate_native_tools
        validate_native_tools(self)
        from towr.domain.pc_thieving_blighter_models import validate_native_physical_theft
        validate_native_physical_theft(self)
        validate_briarroot_bindings(self)
        validate_briarroot_dropped_weapons(self)
        exits = tuple(proof for proof in self.history if type(proof) is PcNpcExitProof)
        actors = tuple(proof.request.actor_id for proof in exits)
        if (len(set(actors))!=len(actors) or any(actor not in pc_npc_actor_ids(self) for actor in actors)
                or exits and self.source.npc_broken_exit_policy is None):
            raise ValueError('NPC exits must preserve their one actual source-bound movement each')
        for proof in exits:
            replace(proof)
        if (not all(isinstance(m, PcMeleeParticipantState) for m in self.party)
                or tuple(m.actor_id for m in self.party) != tuple(m.actor_id for m in self.source.party)):
            raise ValueError('PC owner must preserve its complete ordered party')
        has_hit_effects = any(attack.secondary_effects for enemy in pc_npc_source_snapshots(self)
            for attack in enemy.definition.attacks)
        if not has_hit_effects:
            from towr.domain.weapon_catalog import WeaponKind
            has_hit_effects=any(enemy.definition.generated_components is not None
                and any(item.kind is WeaponKind.SCARAB_KNIFE
                    for item in enemy.definition.generated_components.weapons) for enemy in pc_npc_source_snapshots(self))
        if not has_hit_effects and self.reinforcements:
            from towr.domain.weapon_catalog import WeaponKind
            has_hit_effects = any(item.kind is WeaponKind.SCARAB_KNIFE for arrival in self.reinforcements
                for item in arrival.source.npc.weapons)
        hit_causes = (active_hit_condition_sources(self,self.source.pc_activation_order)
            if has_hit_effects or any(member.hit_condition_sources for member in self.party) else ())
        for member, source in zip(self.party, self.source.party):
            replace(member)
            from towr.domain.pc_armour_models import external_armour_conditions
            if not external_armour_conditions(self,member.actor_id) <= member.injury.conditions.conditions:
                raise ValueError('PC Conditions must retain the independent current armour burden')
            if (member.shield is None)!=(source.shield is None):
                raise ValueError('PC shield runtime must preserve its source loadout membership')
            if (member.magic is not None)!=source_actor_magic_capable(self.source,member.actor_id):
                raise ValueError('PC magic runtime must retain its Wizard source membership')
            from towr.domain.pc_thieving_blighter_models import weapon_custody_membership,has_physical_weapon_theft
            has_ranged=source.pc.ranged is not None
            if has_physical_weapon_theft(self.source):
                expected_inventory=weapon_custody_membership(self,member.actor_id,initial_pc_weapon_inventory(source))
                from towr.domain.weapon_catalog import WeaponGroup,weapon_profile
                has_ranged=any(weapon_profile(item.kind).group is WeaponGroup.SHOOTING for item in expected_inventory.items)
            if (member.ranged is not None)!=has_ranged:
                raise ValueError('Shooting resources must match the actual current custody membership')
            from towr.domain.pc_inventory_conditions import external_inventory_conditions
            if not external_inventory_conditions(self,member.actor_id)<=member.injury.conditions.conditions:
                raise ValueError('PC Conditions lost an independent carrying source')
            expected_hit_sources = tuple(cause for cause in hit_causes if cause.target_id==member.actor_id)
            if member.hit_condition_sources!=expected_hit_sources:
                raise ValueError('hit Condition bank must preserve its actual successful Attack history')
            validate_pc_melee_source_types(member.hit_condition_sources,expected_hit_sources)
            expected_net_sources = weighted_net_condition_sources(self,member.actor_id)
            if member.net_condition_sources!=expected_net_sources:
                raise ValueError('Net bank differs from actual successful throws')
            validate_pc_melee_source_types(member.net_condition_sources,expected_net_sources)
            draws = tuple(p for p in self.history if isinstance(p,PcBackupWeaponDrawProof) and p.actor_id==member.actor_id)
            from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
            bash_swaps=tuple(p for p in self.history if type(p) is PcWeaponSwapProof
                and p.actor_id==member.actor_id and p.intent.reason=='bash_immediate')
            # A granted strike can genuinely draw another physical weapon even
            # under a fixed ordinary policy. Its typed equip receipt owns that
            # transition; the legacy single-backup path still requires its draw.
            if not bash_swaps and (source.combat_equipment is None or source.policy is not PcMeleePolicy.AUTOMATIC_COMBAT) and (len(draws)>1 or member.using_backup_weapon != bool(draws)
                    or member.using_backup_weapon and source.backup_weapon_policy is None):
                raise ValueError('backup activation must preserve its single actual draw receipt')
            active_weapon = pc_active_weapon(self,member.actor_id)
            allowed_grips = ((PcWeaponHand,PcTwoHandedGrip) if active_weapon in
                (PcMeleeWeapon.FOOT_SPEAR,PcMeleeWeapon.POLEARM) else
                (PcTwoHandedGrip,) if pc_weapon_requires_two_hands(active_weapon) else (PcWeaponHand,))
            if member.weapon_hand is not None and type(member.weapon_hand) not in allowed_grips:
                raise ValueError('held weapon grip must preserve its one/two-handed source')
            expected_fate = source.fate
            for proof in self.history:
                from towr.domain.pc_ranald_luck_models import pc_ranald_fate_after_proof
                expected_fate=pc_ranald_fate_after_proof(member.actor_id,expected_fate,proof)
                from towr.domain.pc_group_retreat_models import group_retreat_fate_after_proof
                expected_fate=group_retreat_fate_after_proof(member.actor_id,expected_fate,proof)
                if type(proof) in (PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleTractionControlProof):
                    spends=(proof.glorious,) if type(proof) is not PcVehicleFaultProof else tuple(glorious for _,glorious in proof.fates)
                    for spend in spends:
                        if spend is not None and spend.previous_state.actor_id==member.actor_id:
                            if spend.previous_state!=expected_fate:raise ValueError('vehicle Test changed its actual Fate source')
                            expected_fate=spend.state
                    if (type(proof) is PcVehicleDriveProof and proof.portal is not None and proof.result is not None
                            and proof.result.honour_bound is not None):
                        activation=proof.result.honour_bound.activation
                        if activation.state.actor_id==member.actor_id:
                            if activation.source_request.fate_state!=expected_fate:
                                raise ValueError('vehicle Honour Bound must extend its actual driving Fate prefix')
                            expected_fate=activation.fate_state
                if type(proof) in (PcPrebattlePeopleProof,PcPersuadeProof):
                    for spend in (proof.glorious,getattr(proof,'opposition_glorious',None)):
                        if spend is not None and spend.previous_state.actor_id==member.actor_id:
                            if spend.previous_state!=expected_fate:raise ValueError('prebattle Test changed its actual Fate source')
                            expected_fate=spend.state
                if type(proof) is PcThievingBlighterTheftProof and proof.owner_glorious is not None and proof.attempt.owner_id==member.actor_id:
                    if proof.owner_glorious.previous_state!=expected_fate:raise ValueError('theft Awareness changed its actual Fate source')
                    expected_fate=proof.owner_glorious.state
                glorious = (proof.glorious if isinstance(proof,(PcMedicalTreatmentProof,PcMedicalSuppressionProof,PcMedicalSurgeryProof,PcMusicianActionProof,PcSilverHornActionProof,PcSilverHornTerrainProof,PcHoldLineProof,PcIngestionProof,PcInterceptorTerrainProof,PcAttackProof,PcDemigryphStrikeProof,PcImmediateStrikeProof,PcFallingProof,PcWeaponHazardProof,PcWaterHazardProof,PcExtinguishProof,PcConditionRecoverProof,PcTerrainTraversalProof,PcHammerRetrievalProof,PcEnduranceProof,PcHelpProof,PcRangedReloadProof,PcAimProof,PcCastingProof,PcCastingTestProof,PcCountercastingProof,PcSmashOpposition,PcPitRelease,PcOngoingDispelTestProof,PcOngoingMaintenanceProof,PcBattlefieldChargeProof,PcBattlefieldRunProof,PcNetReleaseProof,PcBriarrootReleaseProof)) else
                    proof.glorious if isinstance(proof,(PcHoarfrostReactionProof,PcMagicEffectProof)) else
                    proof.critical.glorious if isinstance(proof,(PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBeastTurnEndProof))
                    and proof.critical is not None else None)
                if glorious is not None and glorious.previous_state.actor_id == member.actor_id:
                    if glorious.previous_state != expected_fate:
                        raise ValueError('PC Fate spends must extend the actual resource history')
                    expected_fate = glorious.state
                defender_glorious=proof.defender_glorious if type(proof) in (PcAttackProof, PcSkullAttackProof) else None
                if defender_glorious is not None and defender_glorious.previous_state.actor_id==member.actor_id:
                    if defender_glorious.previous_state!=expected_fate:
                        raise ValueError('defender Fate spend must extend its own actual resource history')
                    expected_fate=defender_glorious.state
                if type(proof) in (PcCrystalBallProof,PcScrutinyProof,PcPerceptionProof,PcShortSizeHidingProof,PcDistractProof,PcGroupDistractProof,PcDistractRecovery,PcChariotControlProof,PcQuickChangeProof,PcInvestigationProof,PcEarthSpiritOrderProof,PcShimmeringBeastProof,PcSkullBreakProof,PcSocialIllusionInspectionProof,ChangelingObservationProof,PcApparitionDiscovery,PcApparitionReassurance):
                    for spend in (proof.glorious,getattr(proof,'opposition_glorious',None)):
                        if spend is not None and spend.previous_state.actor_id==member.actor_id:
                            if spend.previous_state!=expected_fate:
                                raise ValueError('Scrutinise Fate must extend its actual Test owner resource history')
                            expected_fate=spend.state
                second=(proof.result if type(proof) is PcAimSecondActionProof else
                    proof.source_request.second_action if type(proof) in (PcMorrPrayerResult,PcPrayerEffectProof) else None)
                if second is not None and second.previous_state.actor_id == member.actor_id:
                    if second.previous_state != expected_fate:
                        raise ValueError('second action must extend its actual PC Fate resource history')
                    expected_fate = second.state
                from towr.domain.pc_prayer_test_fate_models import pc_prayer_fate_after_proof
                expected_fate=pc_prayer_fate_after_proof(member.actor_id,expected_fate,proof)
                from towr.domain.pc_portal_prayer_models import pc_portal_fate_after_proof
                expected_fate=pc_portal_fate_after_proof(member.actor_id,expected_fate,proof)
                if isinstance(proof, PcWoundCompletionProof) and proof.completion.fate_burn is not None:
                    burn = proof.completion.fate_burn
                    if burn.previous_state.actor_id == member.actor_id:
                        if burn.previous_state != expected_fate:
                            raise ValueError('PC Fate burns must extend the actual resource history')
                        expected_fate = burn.state
                if self.oaths:
                    from towr.domain.pc_oath_models import honour_fate_after_proof
                    expected_fate = honour_fate_after_proof(self, member.actor_id, expected_fate, proof)
            if member.fate != expected_fate or member.daily_wounds.day_id != self.source.day_id:
                raise ValueError('PC owner cannot replace Fate or daily source')
        from towr.domain.pc_changeling_models import validate_native_changeling
        from towr.domain.pc_npc_source_registry import pc_npc_current_source
        validate_native_changeling(self)
        if (not all(isinstance(e, NpcParticipantSnapshot) for e in self.enemies)
                or tuple(e.state.actor_id for e in self.enemies) != tuple(e.state.actor_id for e in self.source.npc_sources)
                or any(e.definition != pc_npc_current_source(self,e.state.actor_id).definition for e in self.enemies)):
            raise ValueError('PC owner must preserve its exact ordered Minion definitions')
        validate_pc_minion_defeat_equipment(self)
        if self.pending_wound is not None and not isinstance(self.pending_wound, CharacterWoundLifecycleRollResult):
            raise TypeError('pending PC Wound must retain its lifecycle roll')
        has_pending = bool(self.pending) or self.pending_wound is not None
        if has_pending:
            if type(self.pending_actor_id) is not str:
                raise ValueError('mandatory queue must retain its exact target owner')
            if self.pending_actor_id not in self.source.pc_activation_order:
                wave = current_warped_form(self)
                target = next((p for p in reversed(self.history) if type(p) is PcWarpedFormTargetProof), None)
                from towr.domain.pc_actor_models import pc_companion
                warped = not (wave is None or target is None or target.activation_id != wave.activation_id
                        or target.request.target_id != self.pending_actor_id
                        or (self.pending_actor_id not in pc_npc_actor_ids(self)
                            and pc_companion(self,self.pending_actor_id) is None)
                        or self.pending_wound is not None
                        or self.pending != target.result.follow_ups)
                from towr.domain.pc_companion_attack_models import companion_attack_pending_owner
                if (not warped and npc_champion_pending_owner(self) is None and pc_blunderbuss_pending_npc_target(self) is None
                        and cleaving_pending_npc_target(self) is None
                        and companion_attack_pending_owner(self) != self.pending_actor_id):
                    from towr.domain.pc_give_ground_models import pc_give_ground_pending_actor
                    from towr.domain.pc_brawn_displacement_models import brawn_displacement_pending_actor
                    from towr.domain.pc_drowned_prayer_models import pc_drowned_pending_actor
                    from towr.domain.pc_last_rites_models import pc_last_rites_pending_actor
                    from towr.domain.pc_bitter_stagger_models import pc_bitter_pending_actor
                    from towr.domain.pc_hazard_stagger_models import pc_hazard_pending_actor
                    from towr.domain.pc_portal_give_ground_models import pc_portal_give_ground_pending_actor
                    from towr.domain.pc_martyr_models import pc_martyr_pending_actor
                    from towr.domain.pc_riposte_models import riposte_pending_impact
                    from towr.domain.pc_monstrosity_models import monstrosity_pending_actor
                    if (monstrosity_pending_actor(self)!=self.pending_actor_id
                            and riposte_pending_impact(self) is None
                            and pc_hazard_pending_actor(self)!=self.pending_actor_id
                            and pc_bitter_pending_actor(self)!=self.pending_actor_id
                            and pc_portal_give_ground_pending_actor(self)!=self.pending_actor_id
                            and pc_give_ground_pending_actor(self)!=self.pending_actor_id
                            and brawn_displacement_pending_actor(self)!=self.pending_actor_id
                            and pc_drowned_pending_actor(self)!=self.pending_actor_id
                            and pc_last_rites_pending_actor(self)!=self.pending_actor_id
                            and pc_martyr_pending_actor(self)!=self.pending_actor_id):
                        raise ValueError('NPC pending owner requires its actual wave or Give Ground queue')
            if self.pending_wound is not None and self.pending_wound.source_request.target_id != self.pending_actor_id:
                raise ValueError('pending Wound belongs to another PC')
        elif self.pending_actor_id is not None:
            raise ValueError('a completed queue cannot retain a pending PC owner')
        validate_unsteady_falls(self)
        validate_necropolis_curses(self)
        validate_wyvern_stench_entries(self)
        validate_regeneration_bank(self)
        validate_pc_npc_distractions(self)
        from towr.domain.pc_hatred_models import validate_native_hatred
        validate_native_hatred(self)
        from towr.domain.pc_interceptor_models import validate_pc_interceptor_state
        validate_pc_interceptor_state(self)
        validate_pc_flagellant_conditions(self)
        validate_pc_npc_ranged_weapons(self)
        from towr.domain.pc_npc_ranged_models import validate_pc_transferred_weapon_resources
        validate_pc_transferred_weapon_resources(self)
        validate_pc_blunderbuss_history(self)
        validate_pc_aim_history(self)
        validate_pc_npc_aim_history(self)
        validate_cleaving_history(self)
        for member in self.party:
            validate_pc_weapon_inventory(member,self.source.participant(member.actor_id),state=self)
        from towr.domain.talent_vow_models import validate_native_vow_immunities
        validate_native_vow_immunities(self)

    def participant(self, actor_id: str) -> PcMeleeParticipantState:
        for member in self.party:
            if member.actor_id == actor_id:
                return member
        raise ValueError('unknown PC melee participant')

    def enemy(self, actor_id: str) -> NpcParticipantSnapshot:
        original=next((e for e in self.enemies if e.state.actor_id == actor_id),None)
        if original is not None:return original
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        reinforcement=pc_reinforcement(self,actor_id)
        if reinforcement is not None:return reinforcement.snapshot
        from towr.domain.pc_summon_registry_models import pc_summon
        row=pc_summon(self,actor_id)
        if row is not None:return row.snapshot
        raise ValueError('unknown actual NPC actor')

    @property
    def live_party(self) -> tuple[PcMeleeParticipantState, ...]:
        from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
        defeated=frozenset(pc_justice_defeated_actor_ids(self))
        from towr.domain.pc_beast_command_models import pc_beast_departed_actor_ids
        from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
        from towr.domain.pc_group_retreat_models import retreat_departed_pc_ids
        departed=(*pc_beast_departed_actor_ids(self), *rift_departed_actor_ids(self),*retreat_departed_pc_ids(self))
        return tuple(m for m in self.party if not m.injury.dead and m.actor_id not in (*defeated,*departed))

    @property
    def live_enemies(self) -> tuple[NpcParticipantSnapshot, ...]:
        exited = self.exited_npc_ids
        from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
        defeated=frozenset(pc_justice_defeated_actor_ids(self))
        return tuple(e for e in (*self.enemies,*(row.snapshot for row in self.summons if not row.vanished),
            *(row.snapshot for row in self.companions if row.retained_since_round is not None
                and row.snapshot.definition.monstrosity is not None),
            *(row.snapshot for row in self.reinforcements if not row.departed)) if e.state.side is CombatSide.OPPOSITION
            and not injury_is_defeated(e.state.injury) and e.state.actor_id not in (*exited,*defeated))

    @property
    def exited_npc_ids(self) -> tuple[str, ...]:
        from towr.domain.pc_beast_command_models import pc_beast_departed_actor_ids
        from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
        from towr.domain.pc_persuade_models import persuaded_withdrawals
        commanded=(*pc_beast_departed_actor_ids(self), *rift_departed_actor_ids(self),*persuaded_withdrawals(self))
        observed = {proof.request.actor_id for proof in self.history if type(proof) is PcNpcExitProof}
        return tuple(enemy.state.actor_id for enemy in pc_npc_source_snapshots(self)
            if enemy.state.actor_id in (*observed,*commanded))


@dataclass(frozen=True, slots=True)
class PcMeleeState(_PcMeleeFrame):
    """Public cold-admitted frame; internal runtime shares only its data schema."""

    def __post_init__(self):
        from towr.domain._pc_faith_admission import faith_admission_scope
        with faith_admission_scope(self):self._validate_full_state()


def pc_melee_round_participants(state: PcMeleeState) -> tuple[CombatTurnParticipant, ...]:
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    return tuple(CombatTurnParticipant(actor, pc_actor_side(state, actor))
        for actor in pc_active_actor_ids(state))


def initial_pc_melee_state(source: PcMeleeScenario) -> PcMeleeState:
    """Enter executable combat only after the complete effect admission."""
    validate_pc_melee_scenario_admission(source)
    return _prepared_pc_melee_state(source)


def prepare_pc_melee_state(source: PcMeleeScenario) -> PcMeleeState:
    """Prepare real initial bodies/items/clocks without executing battle effects.

    A legal description may include unfinished Talents. This zero-action view
    supports source-bound preparation; it does not authorise a journal step,
    simulation, tactical action or result for such a description.
    """
    from towr.domain.pc_melee_models import validate_pc_melee_scenario_source
    validate_pc_melee_scenario_source(source)
    return _prepared_pc_melee_state(source)


def _prepared_pc_melee_state(source: PcMeleeScenario) -> PcMeleeState:
    """Construct the shared zero-action view after the caller's admission."""
    from towr.domain.pc_mount_companion_owner import initial_pc_companions
    from towr.domain.pc_faith_models import initial_pc_faith
    participants = (*(CombatTurnParticipant(actor, CombatSide.PLAYERS_AND_ALLIES) for actor in source.player_activation_order),
        *(CombatTurnParticipant(actor, CombatSide.OPPOSITION) for actor in source.enemy_activation_order))
    from towr.domain.pc_armour_models import initial_pc_armour_injury
    from towr.domain.pc_inventory_conditions import initial_pc_inventory_injury
    party = tuple(PcMeleeParticipantState(member.actor_id, initial_pc_inventory_injury(member,initial_pc_weapon_inventory(member),
        initial_pc_armour_injury(member)), initial_pc_weapon_inventory(member),
        member.fate, DailyWoundState(source.day_id, member.actor_id),shield=initial_pc_shield(member.shield),
        potions=member.consumables, tool_inventory=initial_tool_inventory(member.actor_id,member.pc.tools),
        magic=WizardMagicState() if source_actor_magic_capable(source,member.actor_id) else None) for member in source.party)
    from towr.domain.pc_ongoing_spell_models import initial_ongoing_npc_snapshots
    from towr.domain.pc_opening_models import initial_pc_combat_round
    values=dict(source=source,round_state=initial_pc_combat_round(source, participants),party=party,
        enemies=initial_ongoing_npc_snapshots(source,initial_pc_npc_weapon_inventories(source)),
        faith_actors=initial_pc_faith(source),
        oaths=initial_pc_oaths(source),
        mounts=initial_pc_mounts(source),
        companions=initial_pc_companions(source),
        weighted_nets=initial_weighted_nets(source),
        npc_shields=initial_npc_shields(source),
        npc_champions=initial_npc_champions(source),
        npc_magic=initial_npc_magic(source),
        battlefield=build_pc_initial_battlefield(source) if source.battlefield is not None else None)
    from towr.domain.pc_ailment_prayer_models import apply_initial_pc_ailments,validate_pc_initial_ailments
    validate_pc_initial_ailments(source)
    apply_initial_pc_ailments(source,values)
    from towr.domain.pc_trained_pet_models import initial_pc_pets
    values['pets']=initial_pc_pets(source,values['battlefield'])
    from towr.domain.pc_familiar_models import initial_pc_familiars
    values['familiars']=initial_pc_familiars(source,values['battlefield'])
    from towr.domain.pc_familiar_resilience_models import initial_familiar_resilience_snapshots
    values['enemies']=initial_familiar_resilience_snapshots(source,values['enemies'],values['familiars'])
    from towr.domain.talent_vow_models import initial_vow_conditions
    from towr.domain.talent_actor_models import npc_definition_acquired_talents
    values['enemies']=tuple(replace(row,state=replace(row.state,injury=replace(row.state.injury,
        conditions=initial_vow_conditions(row.state.injury.conditions,npc_definition_acquired_talents(row.definition),row.definition))))
        for row in values['enemies'])
    from towr.domain.pc_rust_models import initial_rusted_npc_resilience
    initial_rusted_npc_resilience(source,values)
    return PcMeleeState(**values)


@dataclass(frozen=True, slots=True)
class PcAttackProof:
    request: AttackActionExecutionRequest
    protection: ProtectionPreparationResult
    execution: AttackActionExecutionResult
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None = None
    help_applications: tuple[HelpBonusApplicationResult, ...] = ()
    npc_help_applications: tuple[AutomaticHelpBonusApplicationResult, ...] = ()
    npc_glorious_source: PcBestigorGloriousSource | PcBestigorWaveGloriousSource | PcBestigorDrownedGloriousSource | None = None
    ranged_shot: PcRangedShotProof | None = field(default=None,kw_only=True)
    npc_ranged_shot: PcNpcRangedShotProof | None = field(default=None,kw_only=True)
    weighted_net_landing: PcNetThrowLanding | None = field(default=None,kw_only=True)
    nearby_snapshot: PcBlunderbussSnapshot | None = field(default=None,kw_only=True)
    mount_attack: PcMountedAttackIntent | None = field(default=None,kw_only=True)
    weapon_intent: PcAttackWeaponIntent = field(kw_only=True)
    throwing_inventory: PcThrowingInventoryReceipt | None = field(default=None,kw_only=True)
    weapon_area: PcWeaponAreaSnapshot | None = field(default=None,kw_only=True)
    hail_arrow: PcHailArrowShot | None = field(default=None,kw_only=True)
    magic_weapon: PcMagicWeaponAttackReceipt | None = field(default=None,kw_only=True)
    armour_bane: ArmourBaneApplication | None = field(default=None,kw_only=True)
    defender_fate_decline: PcFateDecline | None = field(default=None,kw_only=True)
    defender_glorious: FateGloriousSpendResult | None = field(default=None,kw_only=True)


@dataclass(frozen=True, slots=True)
class PcNpcHelpProof:
    request: AutomaticHelpActionRequest
    execution: AutomaticHelpActionResult


@dataclass(frozen=True, slots=True)
class PcHelpProof:
    request: HelpActionExecutionRequest
    execution: HelpActionExecutionResult
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None = None
    beneficiary_weapon_item_id: str | None = field(default=None,kw_only=True)
    ranged_use: PcRangedHelpUseProof | None = field(default=None,kw_only=True)
    weapon_use: WeaponUse | WeaponProtectionUse | None = field(kw_only=True)
    allies_in_arms: AlliesInArmsApplication | None = field(default=None,kw_only=True)


@dataclass(frozen=True, slots=True)
class PcWoundCompletionProof:
    completion: CharacterWoundLifecycleCompletionResult
    fate_decline: PcFateDecline | None


@dataclass(frozen=True, slots=True)
class PcEnduranceProof:
    request: WoundEnduranceTestRequest
    test_request: TestRequest
    test: TestResult
    result: WoundEnduranceTestResult
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None = None


@dataclass(frozen=True, slots=True)
class PcHandDropProof:
    source: WoundConsequenceRequest
    die: int
    hand: PcWeaponHand
    weighted_net_drops: tuple[PcNetDrop, ...] = field(default=(),kw_only=True)
    tool_drops: tuple[ToolInventoryTransition, ...] = field(default=(),kw_only=True)
    npc_shield_drop: NpcChampionShieldDrop | None = field(default=None,kw_only=True)


@dataclass(frozen=True, slots=True)
class PcBodyConsequenceProof:
    source: WoundConsequenceRequest
    die: int | None
    side: PcWeaponHand | None
    count: int = 1
    weighted_net_drops: tuple[PcNetDrop, ...] = field(default=(),kw_only=True)
    tool_drops: tuple[ToolInventoryTransition, ...] = field(default=(),kw_only=True)
    npc_shield_drop: NpcChampionShieldDrop | None = field(default=None,kw_only=True)


@dataclass(frozen=True, slots=True)
class PcWoundChoiceProof:
    result: WoundChoiceResult


@dataclass(frozen=True, slots=True)
class PcHandSwapProof:
    previous_hand: PcWeaponHand | PcTwoHandedGrip
    hand: PcWeaponHand | PcTwoHandedGrip


@dataclass(frozen=True, slots=True)
class PcBackupWeaponDrawProof:
    actor_id: str
    previous_hand: PcWeaponHand | PcTwoHandedGrip | None
    hand: PcWeaponHand

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('backup draw requires its actual actor ID')
        if self.previous_hand is not None and type(self.previous_hand) not in (PcTwoHandedGrip,PcWeaponHand):
            raise TypeError('backup draw must abandon its actual primary grip')
        if type(self.hand) is not PcWeaponHand:
            raise TypeError('backup draw requires one actual typed hand')


@dataclass(frozen=True, slots=True)
class PcCriticalProof:
    test_request: TestRequest
    result: CriticalInjuryTestResult
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None = None


@dataclass(frozen=True, slots=True)
class PcIncapacitatedTurnEndProof:
    result: CombatTurnEndResult
    critical: PcCriticalProof | PcProfileCriticalProof | None


@dataclass(frozen=True, slots=True)
class PcAttackerStaggerProof:
    source: AttackerStaggerRequest


@dataclass(frozen=True, slots=True)
class PcProfileWoundProof:
    source: ProfileStateChangeRequest
    decision: MinionDefeatDecision | None


@dataclass(frozen=True, slots=True)
class PcMinionStaggerDefeatProof:
    source: MinionStaggerDefeatCause
    weighted_net_drops: tuple[PcNetDrop, ...] = field(default=(),kw_only=True)


@dataclass(frozen=True, slots=True)
class PcRecoverProof:
    result: RecoverActionExecutionResult
    briarroot_weapon_pickup: PcBriarrootWeaponPickup | None = field(default=None,kw_only=True)
    pc_shield_pickup: PcShieldPickup | None = field(default=None,kw_only=True)


@dataclass(frozen=True, slots=True)
class PcTurnEndProof:
    result: CombatTurnEndResult
    fate_decline: PcFateDecline | None
    critical: PcCriticalProof | PcProfileCriticalProof | None = None


from towr.domain.pc_medical_models import (PcMedicalTreatmentProof,PcMedicalTreatmentApplicationProof,
    PcMedicalSuppressionProof,PcMedicalSurgeryProof,PcMedicalRiskProof,pending_medical_work)
from towr.domain.pc_medical_tactics import PcMedicalIntentProof
from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof,PcMedicalToolRecoverProof
from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,PcGrimoireRecoverProof
from towr.domain.pc_bound_object_models import (PcBoundWeaponPreparationProof,
    PcBoundWeaponDestructionProof,PcBoundSpellCompletionProof)
from towr.domain.pc_initial_morr_prayer_models import PcInitialMorrPrayerResult
from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_summon_models import PcSummonBattleEndProof
from towr.domain.pc_miracle_end_models import PcMiracleBattleEndProof
from towr.domain.pc_reinforcement_end_models import PcReinforcementBattleEndProof
from towr.domain.pc_raise_dead_models import PcSkeletonOrderProof, PcSkeletonExpiryProof, PcInitialSkeletonAppearance
from towr.domain.pc_daemon_rift_models import PcDaemonDeparture
from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
from towr.domain.pc_vitae_models import PcVitaeProof
from towr.domain.pc_spectral_steed_models import PcSpectralMountProof, PcSpectralEnd, PcSpectralArrival
from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof
from towr.domain.pc_martyr_models import PcMartyrWoundProof,PcMartyrProfileAck,PcMartyrReturnProof,PcMartyrNegationAck
from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
from towr.domain.pc_prayer_world_models import PcWorldObservationProof
from towr.domain.pc_object_prayer_models import PcDeceptionObservationProof
from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,PcDrownedMinionDefeatProof
from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof,PcDeferredTearsProof
from towr.domain.pc_bitter_hand_models import PcBitterHandPreparationProof
from towr.domain.pc_morr_hand_models import PcMorrHandPreparationProof
from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof
from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof
from towr.domain.pc_last_rites_models import PcLastRitesMinionAck,PcLastRitesProfileAck,PcCorpseObservationProof
from towr.domain.pc_justice_models import PcJusticeDefeatProof
from towr.domain.pc_hoarfrost_models import PcHoarfrostReactionProof
from towr.domain.pc_hoarfrost_wild_models import PcHoarfrostWildInterruptionProof
from towr.domain.pc_sigmar_favour_models import PcSigmarRecoveryProof
from towr.domain.pc_miracle_models import PcMiracleProof
from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck
from towr.domain.pc_riposte_models import PcRiposteProof, PcRiposteProfileAck
from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_faith_vigil_models import PcFaithVigilProof
from towr.domain.pc_beast_command_models import (PcBeastCommandCompletionProof,PcBeastBattleEndProof,
    PcBeastDepartureProof,PcBeastDepartureIntentProof,PcBeastDepartureCancelledProof,PcBeastTurnEndProof)
from towr.domain.pc_beast_movement_models import PcBeastMovementProof
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)

from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof
from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
from towr.domain.pc_water_rescue_models import PcWaterRescueProof
from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
from towr.domain.pc_faith_battle_end_models import PcFaithBattleEndProof

from towr.domain.pc_magic_minion_models import PcMagicMinionDefeatAck

from towr.domain.pc_familiar_lifecycle_models import PcFamiliarObservationProof,PcFamiliarDestructionProof,PcFamiliarReturnProof
from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,PcGrimoireRecoverProof

from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
from towr.domain.pc_hold_line_models import PcHoldLineIntentProof,PcHoldLineProof
from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
from towr.domain.pc_scrutiny_models import PcScrutinyProof
from towr.domain.pc_chariot_models import PcChariotControlProof
from towr.domain.pc_social_identity_models import PcQuickChangeProof
from towr.domain.pc_investigation_models import PcInvestigationProof
from towr.domain.pc_steer_clear_models import PcSteerClearProof
from towr.domain.pc_distraction_models import PcDistractEnded, PcDistractProof, PcDistractRecovery
from towr.domain.pc_group_distraction_models import PcGroupDistractProof
from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
from towr.domain.pc_whistleblower_models import (PcWhistleblowerSignalProof, PcWhistleblowerArrivalProof,
    expected_whistleblower_signal, expected_whistleblower_arrival)
from towr.domain.pc_battle_howl_models import (PcBattleHowlProof, PcBattleHowlEchoProof,
    expected_battle_howl, expected_battle_howl_echo)
from towr.domain.pc_waaagh_models import PcWaaaghProof
from towr.domain.pc_giant_models import PcGiantRollProof,PcGiantJumpProof,PcGiantUnavailableProof,PcGiantThrowProof,PcGiantLandingProof,expected_giant_unavailable,expected_giant_roll,expected_giant_jump,expected_giant_hazard,pending_giant_throw,expected_giant_landing
from towr.domain.pc_innate_priest_models import PcInnateSigmarProof,PcInnateBeaconProof,expected_innate_sigmar
from towr.domain.pc_vampire_models import PcVampireFeedingProof,expected_vampire_feeding
from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof,pending_whirlpool_drag
from towr.domain.pc_daemonologist_magic_models import PcDaemonVesselPriceProof,expected_daemon_vessel_price
from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalProof
from towr.domain.pc_taal_priest_models import PcInnateTanglefootProof
from towr.domain.pc_gullet_models import (PcGulletCaptureProof,PcGulletReleaseProof,
    expected_gullet_transition,expected_gullet_hazard,project_gullet_positions)
from towr.domain.pc_cunning_plan_models import (PcCunningPlanSignalProof,PcCunningPlanRetreatProof,
    pending_cunning_plan,expected_cunning_plan_signal)
from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrderProof
from towr.domain.pc_spatial_illusion_models import PcCrystalColumnCrossing, PcShimmeringBeastProof
from towr.domain.pc_bilocation_combat import (
    PcBilocationAppearance, PcBilocationFocus, PcBilocationRevealProof, PcBilocationEnd,
    PcBilocationChannelStart, PcBilocationChannelEnd,
)
from towr.domain.pc_social_illusion_models import PcSocialIllusionInspectionProof
from towr.domain.pc_changeling_models import ChangelingObservationProof,ChangelingTransformationProof,ChangelingBlockedProof
from towr.domain.pc_group_retreat_models import PcRetreatCoverProof,PcGroupRetreatProof,expected_group_retreat
from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof,PcStolenItemDropProof,PcStolenItemPickupProof
from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof,expected_prebattle_people
from towr.domain.pc_persuade_models import PcPersuadeProof
from towr.domain.pc_vehicle_models import PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleDepartureProof,PcVehicleFireProof
from towr.domain.pc_vehicle_boarding_models import PcVehicleBoardingProof,PcVehicleDouseProof
from towr.domain.pc_vehicle_traction_models import PcVehicleTractionExposureProof,PcVehicleTractionStaggerProof,PcVehicleTractionRecoveryProof,PcVehicleTractionControlProof
from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance, PcInitialApparitionAppearance
from towr.domain.pc_perception_models import PcPerceptionProof
from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,PcIngestionAilmentProof

from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof

PcMeleeProof = (
    PcGlamourweaveProof | PcCrystalBallProof | PcMonstrosityReactionProof | PcMonstrousRegenerationProof | PcTrollRegenerationProof |
    PcInterceptorOpenProof | PcInterceptorDecisionProof | PcInterceptorAdvanceProof | PcInterceptorEndProof | PcInterceptorMovementProof | PcInterceptorTerrainProof |
    PcHatredProof | PcTrollStupidityProof |
    PcHoldLineIntentProof | PcHoldLineProof | PcGoldenVoiceProof | PcScrutinyProof | PcDistractProof | PcGroupDistractProof | PcCoolerHeadsActionProof | PcWhistleblowerSignalProof | PcWhistleblowerArrivalProof | PcBattleHowlProof | PcBattleHowlEchoProof | PcWaaaghProof | PcCunningPlanSignalProof | PcCunningPlanRetreatProof | PcGulletCaptureProof | PcGulletReleaseProof | PcInnateSigmarProof | PcInnateBeaconProof | PcVampireFeedingProof | PcInnateTanglefootProof | PcSwarmEnvironmentalProof | PcGiantRollProof | PcGiantJumpProof | PcGiantUnavailableProof | PcGiantThrowProof | PcWhirlpoolDragProof | PcGiantLandingProof | PcDistractEnded | PcDistractRecovery | PcSteerClearProof | PcChariotControlProof | PcQuickChangeProof | PcInvestigationProof | PcPerceptionProof | PcShortSizeHidingProof |
    PcIngestionProof | PcIngestionCompletionProof | PcIngestionAilmentProof | PcEarthSpiritOrderProof |
    PcCrystalColumnCrossing | PcShimmeringBeastProof | PcSocialIllusionInspectionProof | ChangelingObservationProof | ChangelingTransformationProof | ChangelingBlockedProof | PcRetreatCoverProof | PcGroupRetreatProof | PcThievingBlighterTheftProof | PcStolenItemDropProof | PcStolenItemPickupProof | PcPrebattlePeopleProof | PcPersuadeProof | PcVehicleDriveProof | PcVehicleAttackProof | PcVehicleFaultProof | PcVehicleDepartureProof | PcVehicleFireProof | PcVehicleBoardingProof | PcVehicleDouseProof | PcVehicleTractionExposureProof | PcVehicleTractionStaggerProof | PcVehicleTractionRecoveryProof | PcVehicleTractionControlProof |
    PcVitaeProof | PcSkullAttackProof | PcSkullBreakProof | PcSpectralMountProof | PcSpectralEnd | PcSpectralArrival |
    PcBilocationAppearance | PcBilocationFocus | PcBilocationRevealProof | PcBilocationEnd |
    PcBilocationChannelStart | PcBilocationChannelEnd |
    PcApparitionDiscovery | PcApparitionReassurance | PcInitialApparitionAppearance | PcInitialPitBurial | PcInitialAgeing | PcInitialVoiceLoss | PcInitialCombustion | PcInitialRustDestruction | PcInitialSmash | PcDwellersBurial |
    PcFeignedFlightProof |
    PcFamiliarObservationProof | PcFamiliarDestructionProof | PcFamiliarReturnProof | PcGrimoireEquipmentProof | PcGrimoireRecoverProof |
    PcMagicMinionDefeatAck |
    PcFaithBattleEndProof |
    PcMountedProfileCriticalProof |
    PcWaterHazardProof | PcWaterHazardCompletionProof | PcWaterRouteContinuationProof | PcWaterRescueProof | PcWaterManoeuvreCompletionProof |
    PcFaithVigilProof | PcBeastCommandCompletionProof | PcBeastBattleEndProof | PcBeastDepartureProof | PcBeastDepartureIntentProof | PcBeastDepartureCancelledProof | PcBeastTurnEndProof | PcBeastMovementProof |
    PcMiracleProof |
    PcSummonBattleEndProof | PcMiracleBattleEndProof | PcReinforcementBattleEndProof | PcSkeletonOrderProof | PcSkeletonExpiryProof | PcInitialSkeletonAppearance | PcDaemonDeparture | PcFascinatingRiftClose | PcMartyrWoundProof | PcMartyrProfileAck | PcMartyrReturnProof | PcMartyrNegationAck |
    PcFaithHealingBoundaryProof | PcDeferredTearsProof | PcBitterHandPreparationProof | PcMorrHandPreparationProof |
    PcBitterStaggerProof | PcBitterProfileAck | PcBitterGiveGroundProof |
    PcHazardStaggerProof | PcHazardProfileAck | PcHazardConditionsProof |
    PcInitialMorrPrayerResult | PcMorrPrayerResult | PcPrayerEffectProof | PcRanaldLuckPreludeProof | PcWorldObservationProof | PcDeceptionObservationProof | PcDrownedProfileProof | PcDrownedMinionDefeatProof | PcLastRitesMinionAck | PcLastRitesProfileAck | PcCorpseObservationProof | PcJusticeDefeatProof | PcSigmarRecoveryProof | PcFaithGmJudgementProof | PcFaithGmConsciousnessProof | PcMorrReleaseProof | PcFaithFreeMoveResult | PcFaithCombatProof |
    PcBoundWeaponPreparationProof | PcBoundWeaponDestructionProof | PcBoundSpellCompletionProof |
    PcMedicalIntentProof | PcMedicalEquipmentProof | PcMedicalToolRecoverProof | PcGrimoireEquipmentProof | PcGrimoireRecoverProof |
    PcMedicalTreatmentProof | PcMedicalTreatmentApplicationProof | PcMedicalSuppressionProof | PcMedicalSurgeryProof | PcMedicalRiskProof |
    PcScarabChargeProof | PcScarabHealingProof | PcTerrainTraversalProof | PcHammerRetrievalProof | PcGiveGroundProof | PcAfterGiveGroundProof | PcBrokenMoveProof | PcBrokenRunProof | PcBrokenBlockedProof | PcBrawnShoveProof |
    PcWeaponAreaConditionProof | PcWeaponAreaEndProof | PcWeaponHazardProof | PcWeaponHazardCompletionProof | PcExtinguishProof | PcConditionRecoverProof |
    CombatTurnStartResult | CombatActionSlotResult | PcAttackProof | PcDemigryphIntentProof | PcDemigryphStrikeProof | PcBashDecisionProof | PcImmediateStrikeProof | PcFallingProof | PcFallingAcknowledgementProof | PcWoundCompletionProof | PcNpcBloodRageProof
    | PcNpcRecoverProof | PcFlagellantMissWoundProof | PcWildAttackProof | PcDefensiveStanceProof
    | PcCleavingStartProof | PcCleavingTargetProof | PcCleavingProfileProof
    | PcCleavingMinionDefeatProof | PcCleavingEndProof
    | PcQuickeningStormActivationProof | PcQuickeningStormCleanupProof | PcQuickeningStormChargeAbandonedProof | PcReactionChargeAbandonedProof | PcDrunkenRampageProof | PcDrunkenRampageAbandonedProof | PcChargingBullProof
    | PcDaemonVesselPriceProof | PcWarpedFormActivationProof | PcWarpedFormTargetProof | PcWarpedFormProfileProof
    | PcWarpedFormMinionDefeatProof | PcWarpedFormEndProof
    | PcEnduranceProof | PcHandDropProof | PcAttackerStaggerProof | PcProfileWoundProof
    | PcRecoverProof | PcPotionRecoverProof | PcNpcPotionRecoverProof | PcWhisperRecoverProof | PcEnchantedDrinkProof | PcCastingProof | PcCastingTestProof | PcCastingCommitProof | PcCountercastingProof | PcCountercastingMiscastProof | PcSmashOpposition | PcPitRelease | PcPitDeadline | PcOngoingDispelTestProof | PcOngoingMaintenanceProof | PcOngoingDispelCommitProof | PcOngoingMiscastProof | PcOngoingBattleEndProof | PcMagicInterruptionProof | PcMiscastRollProof | PcWeaponSwapProof | PcNpcWeaponEquipProof
    | PcMagicEffectProof | PcMagicCleanupProof | PcNpcMagicRecoverProof | PcPettyHazardExposure | PcMusicianActionProof | PcMusicianSignalProof | PcMusicianIntentProof | PcMusicianEquipmentProof | PcMusicianRecoverProof
    | PcTurnEndProof | PcIncapacitatedTurnEndProof | PcBodyConsequenceProof | PcMinionStaggerDefeatProof | PcNpcHelpProof
    | PcWoundChoiceProof | PcHandSwapProof | PcBackupWeaponDrawProof | PcHelpProof | PcNpcExitProof | CombatRoundAdvanceResult | PcSpellRoundAdvanceProof
    | PcNpcDistractionExpiredProof
    | PcRiposteProof | PcRiposteProfileAck
    | PcAimProof | PcAimSecondActionProof | PcAimConsumptionProof
    | PcNpcAimProof | PcNpcAimConsumptionProof
    | PcBlunderbussNearbyProof | PcNpcGrudgeEncounterProof | PcNpcNetDrawProof | PcShieldReleaseProof | PcRangedReloadProof | PcNpcRangedReloadProof | PcNpcApproachProof
    | PcNpcShieldDropProof | PcNpcShieldRecoverProof | PcBriarrootProof | PcBriarrootReleaseProof
    | PcShieldDropProof | PcShieldApproachProof
    | PcBriarrootWeaponDropProof | PcBriarrootWeaponPickupProof | PcBriarrootWeaponApproachProof
    | PcBattlefieldMoveProof | PcBattlefieldRecoverProof | PcNpcChampionRecoverProof
    | PcBattlefieldChargeProof | PcBattlefieldRunProof | PcBattlefieldCarefulProof
    | PcBlunderbussTargetProof | PcBlunderbussProfileProof | PcBlunderbussEndProof | PcBlunderbussMinionDefeatProof
    | PcDismountProof | PcCarpetMoveProof | PcGauntletChallengeProof | PcGauntletEndProof | PcGauntletPickupProof | PcSilverHornActionProof | PcSilverHornEffectProof | PcSilverHornTerrainProof | PcSilverHornEndProof | PcMountRetentionProof | PcCompanionWaitProof | PcCompanionDepartureProof | PcCompanionLandingProof | PcMonsterLandingProof | PcMonsterBreathProof | PcWyvernStenchProof | PcBackInSaddleMoveProof | PcBackInSaddleRecoverProof
    | PcNetReleaseProof | PcNetPickupProof | PcNetApproachProof | PcNetIncidentalPickupProof | PcLadyPrayerProof | PcOathNegationAckProof | PcQuestingRecoveryProof | PcGrailNearMissProof
    | PcHoarfrostReactionProof | PcHoarfrostWildInterruptionProof | PcPortalMovementProof | PcPortalDismountMovementProof
    | PcPortalManoeuvreProof | PcPortalGiveGroundProof | PcPortalForcedMovementProof | PcPortalGiveGroundProfileAck
)


@dataclass(frozen=True, slots=True)
class PcMeleeStep:
    source: PcMeleeState
    proof: PcMeleeProof
    state: PcMeleeState = field(init=False)

    def __post_init__(self):
        if not isinstance(self.source, PcMeleeState):
            raise TypeError('PC transition requires its complete source owner')
        object.__setattr__(self, 'state', project_pc_melee_step(self.source, self.proof))


@dataclass(frozen=True, slots=True)
class PcMeleeScenarioResult:
    source: PcMeleeScenario
    steps: tuple[PcMeleeStep, ...]
    outcome: PcMeleeOutcome
    unsupported: PcMeleeUnsupported | PcNpcBrokenTurnUnsupported | PcNpcBrokenWaveTurnUnsupported | PcRangedCloseUnsupported | None = None
    aftermath: tuple[PcAftermathResult, ...] = field(default=(), kw_only=True)

    def __post_init__(self):
        validate_pc_melee_scenario_admission(self.source)
        if not isinstance(self.outcome, PcMeleeOutcome) or not isinstance(self.steps, (tuple, list)):
            raise TypeError('PC result needs typed outcome and ordered steps')
        if self.unsupported is not None:
            if not isinstance(self.unsupported,(PcMeleeUnsupported,PcNpcBrokenTurnUnsupported,PcNpcBrokenWaveTurnUnsupported,PcRangedCloseUnsupported,PcMagicUnsupported)):
                raise TypeError('PC unsupported result must be typed')
            replace(self.unsupported)
        steps = tuple(self.steps)
        current = initial_pc_melee_state(self.source)
        for step in steps:
            if not isinstance(step, PcMeleeStep):
                raise TypeError('PC journal requires typed steps')
            # Recorded frames are compared with independently projected,
            # fully admitted states. Replaying each recorded frame again
            # would duplicate the canonical audit of the same prefix.
            if step.source != current:
                raise ValueError('PC journal is detached, reordered or has a missing prefix')
            validate_pc_melee_source_types(step.source,current)
            actual = project_pc_melee_step(current, step.proof)
            if actual != step.state:
                raise ValueError('PC journal has a forged transition result')
            validate_pc_melee_source_types(step.state,actual)
            current = actual
        if not steps:
            raise ValueError('PC encounter cannot finish without an executed action')
        validate_pc_melee_terminal(current,self.outcome,self.unsupported)
        from towr.domain.pc_aftermath_models import validate_pc_aftermath
        validate_pc_aftermath(current, self.outcome, self.aftermath)
        object.__setattr__(self, 'steps', steps)

    @property
    def state(self) -> PcMeleeState:
        return self.steps[-1].state

    @property
    def defeated_pc_ids(self) -> tuple[str, ...]:
        return pc_melee_defeated_pc_ids(self.state)

    @property
    def exited_npc_ids(self) -> tuple[str, ...]:
        return self.state.exited_npc_ids

    @property
    def executed_actions(self) -> int:
        return sum(pc_proof_executes_action(step.proof) for step in self.steps)

    @property
    def started_rounds(self) -> int:
        return self.state.round_state.round_number

    @property
    def completed_rounds(self) -> int:
        return self.started_rounds - 1 + int(self.state.round_state.round_complete)

    @property
    def tactical_decisions(self):
        """Explain automatic choices from their exact pre-reservation snapshots."""
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_tactical_models import select_pc_tactic
        from towr.domain.turn_models import CombatActionSlotResult
        return tuple(select_pc_tactic(step.source) for step in self.steps
            if isinstance(pc_melee_proof_event(step.proof), CombatActionSlotResult)
            and step.source.round_state.active_turn.actor_id in self.source.pc_activation_order
            and self.source.participant(step.source.round_state.active_turn.actor_id).policy
                is PcMeleePolicy.AUTOMATIC_COMBAT)


def pc_melee_defeated_pc_ids(state):
    pending_actor = state.pending_actor_id if state.pending_wound is not None else None
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    justice=frozenset(pc_justice_defeated_actor_ids(state))
    return tuple(member.actor_id for member in state.party
        if (member.injury.dead and member.actor_id != pending_actor) or member.actor_id in justice)


def pc_melee_proof_event(proof):
    """The actual event of an already admitted before-frame binding."""
    from towr.domain.pc_faith_combat_models import PcFaithCombatProof
    return proof.proof if type(proof) is PcFaithCombatProof else proof


def pc_proof_executes_action(proof):
    """Count one actual ordinary action, shared with streaming execution."""
    from towr.domain.pc_faith_combat_models import PcFaithCombatProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_initial_morr_prayer_models import PcInitialMorrPrayerResult
    from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.faith_miracle_models import MiracleCost
    if type(proof) is PcStolenItemPickupProof:return proof.result is not None
    if type(proof) is PcStolenItemDropProof:return False
    if type(proof) is PcFaithCombatProof:return pc_proof_executes_action(proof.proof)
    if type(proof) in (PcVehicleDriveProof,PcVehicleBoardingProof):return proof.receipt is not None
    if type(proof) in (PcVehicleAttackProof,PcPersuadeProof,PcVehicleDouseProof,PcVehicleTractionRecoveryProof):return True
    if type(proof) in (PcVehicleFaultProof,PcVehicleDepartureProof,PcVehicleFireProof,PcVehicleTractionExposureProof,PcVehicleTractionStaggerProof,PcVehicleTractionControlProof):return False
    if type(proof) in (PcIngestionProof,PcIngestionCompletionProof,PcIngestionAilmentProof):return False
    if type(proof) in (PcInterceptorOpenProof,PcInterceptorDecisionProof,PcInterceptorAdvanceProof,PcInterceptorEndProof,PcInterceptorMovementProof,PcInterceptorTerrainProof):return False
    if type(proof) is PcWhirlpoolDragProof:return proof.ends_charge
    if type(proof) in (PcHoldLineIntentProof,PcHoldLineProof,PcWhistleblowerSignalProof,PcWhistleblowerArrivalProof,PcBattleHowlProof,PcBattleHowlEchoProof,PcWaaaghProof,PcCunningPlanSignalProof,PcCunningPlanRetreatProof,PcGulletCaptureProof,PcGulletReleaseProof,PcInnateSigmarProof,PcVampireFeedingProof,PcGiantRollProof,PcGiantThrowProof,PcWhirlpoolDragProof,PcGiantLandingProof):return False
    if type(proof) is PcGoldenVoiceProof:return proof.receipt is not None
    if type(proof) is PcEarthSpiritOrderProof:return proof.execution is not None
    if type(proof) in (PcVitaeProof, PcSkullBreakProof, PcSpectralMountProof):return True
    if type(proof) is PcShimmeringBeastProof:return proof.receipt is not None
    if type(proof) is PcApparitionReassurance:return True
    if type(proof) is PcCrystalColumnCrossing:return False
    if type(proof) in (PcScrutinyProof,PcDistractProof,PcGroupDistractProof,PcCoolerHeadsActionProof,PcInnateBeaconProof,PcInnateTanglefootProof,PcSwarmEnvironmentalProof,PcGiantJumpProof,PcGiantUnavailableProof,PcDistractRecovery,PcMonsterBreathProof):return True
    if type(proof) is PcDistractEnded:return False
    if type(proof) is PcChargingBullProof:return True
    if type(proof) is PcReactionChargeAbandonedProof:return False
    if type(proof) is PcInvestigationProof:return proof.test is not None and proof.casting_request_id is None
    if type(proof) is PcCrystalBallProof:return True
    if type(proof) is PcPerceptionProof:return proof.receipt is not None
    if type(proof) in (PcShortSizeHidingProof,PcChariotControlProof,PcPitRelease):return True
    if type(proof) is PcGrimoireRecoverProof:return True
    if type(proof) is PcFaithVigilProof:return True
    if type(proof) is PcBeastMovementProof:return proof.intent.run
    if type(proof) is PcPortalManoeuvreProof:
        from towr.domain.pc_bilocation_combat import active_bilocation_channel
        from towr.domain.pc_fascinating_rift_models import rift_run_selected
        if active_bilocation_channel(proof.source) is None and not rift_run_selected(proof.source):
            return False
        before = proof.source.round_state.active_turn
        after = proof.updates.get('round_state',proof.source.round_state).active_turn
        return bool(before is not None and before.action_slots and not before.action_slots[-1].closed
            and after is not None and after.action_slots and after.action_slots[-1].execution is not None)
    if type(proof) in (PcPrayerEffectProof,PcInitialMorrPrayerResult,PcMorrPrayerResult):return True
    if type(proof) is PcMiracleProof:return proof.offer.cost is MiracleCost.ACTION
    return (isinstance(proof, (PcMedicalTreatmentProof,PcMedicalSurgeryProof,PcMedicalToolRecoverProof,PcLadyPrayerProof, PcMusicianActionProof, PcMusicianRecoverProof, PcAimProof, PcNpcAimProof, PcAttackProof, PcCastingProof, PcCastingTestProof, PcOngoingDispelCommitProof, PcNpcMagicRecoverProof, PcRecoverProof, PcExtinguishProof,PcConditionRecoverProof, PcPotionRecoverProof, PcNpcPotionRecoverProof, PcWhisperRecoverProof, PcGauntletPickupProof, PcSilverHornActionProof, PcScarabHealingProof, PcHammerRetrievalProof, PcHelpProof, PcNpcHelpProof, PcNpcRecoverProof, PcRangedReloadProof, PcNpcRangedReloadProof, PcBattlefieldRecoverProof,PcNpcChampionRecoverProof,PcBattlefieldRunProof,PcBattlefieldCarefulProof,PcBrokenRunProof,PcNetReleaseProof,PcNetPickupProof,PcNpcShieldRecoverProof,PcBriarrootReleaseProof,PcBriarrootWeaponPickupProof))
            or type(proof) is PcBattlefieldChargeProof and not proof.result.attack_allowed)


def validate_pc_melee_terminal(current,outcome,unsupported,*,_settling_summons=False,_settling_miracles=False,
        _settling_reinforcements=False,_settling_prayers=False):
    """Canonical terminal guards shared by cold replay and owned runtime."""
    from towr.domain.pc_glamourweave_models import pending_glamourweave
    if pending_glamourweave(current) is not None:
        raise ValueError('terminal result cannot omit its committed Glamourweave Attack')
    from towr.domain.pc_bilocation_combat import expected_bilocation_step
    if expected_bilocation_step(current) is not None:
        raise ValueError('terminal result must settle the actual Bilocation continuation')
    from towr.domain.pc_raise_dead_models import expected_initial_skeleton_appearance
    if expected_initial_skeleton_appearance(current) is not None:
        raise ValueError('terminal result must settle initial raised bodies')
    from towr.domain.pc_spectral_steed_models import expected_initial_spectral_arrival
    if expected_initial_spectral_arrival(current) is not None:
        raise ValueError('terminal result must settle initial Spectral Steed arrivals')
    from towr.domain.pc_apparition_models import expected_initial_apparition
    if expected_initial_apparition(current) is not None:
        raise ValueError('terminal result must settle initial apparition')
    from towr.domain.pc_pit_of_despair_models import expected_initial_pit_burial
    if expected_initial_pit_burial(current) is not None:
        raise ValueError('terminal result must settle initial Pit burials')
    from towr.domain.pc_curse_of_years_models import expected_initial_ageing
    from towr.domain.pc_seance_models import expected_initial_voice_loss
    if expected_initial_ageing(current) is not None or expected_initial_voice_loss(current) is not None:
        raise ValueError('terminal result must settle initial Necromancy effects')
    from towr.domain.pc_initial_material_models import expected_initial_material_effect
    if expected_initial_material_effect(current) is not None:
        raise ValueError('terminal result must settle initial material effects')
    from towr.domain.pc_miracle_end_models import expected_pc_miracle_battle_end,pc_miracle_battle_outcome
    from towr.domain.pc_faith_battle_end_models import expected_pc_faith_battle_end,pc_faith_battle_outcome
    ended=pc_faith_battle_outcome(current) or pc_miracle_battle_outcome(current)
    if not _settling_prayers and expected_pc_faith_battle_end(current) is not None:
        raise ValueError('terminal result skipped its actual Battle-duration Prayer expiry')
    if current.reinforcements:
        from towr.domain.pc_reinforcement_end_models import pc_reinforcement_battle_outcome,expected_pc_reinforcement_battle_end
        ended=ended or pc_reinforcement_battle_outcome(current)
        if not _settling_miracles and not _settling_reinforcements and expected_pc_reinforcement_battle_end(current) is not None:
            raise ValueError('terminal result skipped its actual Miracle reinforcement departure')
    if not _settling_miracles and expected_pc_miracle_battle_end(current) is not None:
        raise ValueError('terminal result skipped its actual returned-life expiry')
    if not _settling_summons and not _settling_miracles and not _settling_reinforcements:
        from towr.domain.pc_summon_models import expected_pc_summon_battle_end
        if expected_pc_summon_battle_end(current) is not None:
            raise ValueError('terminal result skipped its actual summoned creature expiry')
    from towr.domain.pc_magic_minion_models import expected_magic_minion_ack
    if expected_magic_minion_ack(current) is not None:
        raise ValueError('terminal result skipped its actual Magic Minion defeat equipment acknowledgement')
    from towr.domain.pc_justice_models import expected_pc_justice_defeat
    if expected_pc_justice_defeat(current) is not None:
        raise ValueError('terminal result skipped its actual accepted Sword of Justice Wound consequence')
    from towr.domain.pc_hoarfrost_models import pending_pc_hoarfrost
    if pending_pc_hoarfrost(current) is not None:
        raise ValueError('terminal result skipped its actual immediate Hoarfrost target Test')
    from towr.domain.pc_steer_clear_models import expected_pc_steer_clear
    if expected_pc_steer_clear(current) is not None:
        raise ValueError('terminal result skipped its actual successful Steer Clear')
    from towr.domain.pc_daemon_rift_models import expected_daemon_departure
    if expected_daemon_departure(current) is not None:
        raise ValueError('terminal result must settle the actual Daemon departure')
    from towr.domain.pc_fascinating_rift_models import expected_fascinating_rift_close
    actual_stop = pc_melee_unsupported(current)
    from towr.domain.pc_pit_of_despair_models import expected_pit_deadline
    if actual_stop is None and expected_pit_deadline(current) is not None:
        raise ValueError('terminal result must settle actual Pit deadlines')
    if actual_stop is None and expected_fascinating_rift_close(current) is not None:
        raise ValueError('terminal result must settle the actual Fascinating Rift closure')
    if actual_stop is None:
        from towr.domain.pc_raise_dead_models import expected_skeleton_expiry
        if expected_skeleton_expiry(current) is not None:
            raise ValueError('terminal result must settle the actual raised bodies at expiry')
    if actual_stop is None:
        from towr.domain.pc_spatial_illusion_models import expected_column_crossing
        if expected_column_crossing(current) is not None:
            raise ValueError('terminal result must settle the actual Crystal Column crossing')
    from towr.domain.pc_hatred_models import expected_pc_hatred
    from towr.domain.pc_troll_stupidity_models import expected_troll_stupidity
    if expected_whistleblower_signal(current) is not None or expected_whistleblower_arrival(current) is not None:
        raise ValueError('terminal result skipped its actual Whistleblower signal or arrival')
    from towr.domain.pc_thieving_blighter_models import expected_thieving_blighter_attempt
    if expected_thieving_blighter_attempt(current) is not None:
        raise ValueError('terminal result must settle the declared theft')
    if expected_group_retreat(current):
        raise ValueError('terminal result must settle the declared group Retreat')
    if pending_whirlpool_drag(current) is not None:
        raise ValueError('terminal result must settle the actual Whirlpool drag')
    if expected_giant_roll(current) is not None or expected_giant_jump(current) is not None or expected_giant_unavailable(current) is not None or expected_giant_hazard(current) is not None or pending_giant_throw(current) is not None or expected_giant_landing(current) is not None:
        raise ValueError('terminal result must settle the actual Giant Attack')
    if expected_vampire_feeding(current) is not None:
        raise ValueError('terminal result must settle the actual Vampire feeding')
    if expected_innate_sigmar(current) is not None:
        raise ValueError('terminal result must settle the actual innate Sigmar recovery')
    if expected_gullet_transition(current) is not None or expected_gullet_hazard(current) is not None:
        raise ValueError('terminal result must settle the actual swallowed body')
    if pending_cunning_plan(current) is not None or expected_cunning_plan_signal(current) is not None:
        raise ValueError('terminal result must settle the actual Cunning Plan')
    if expected_necropolis_curse(current) is not None:
        raise ValueError('terminal result must settle the actual Necropolis curse')
    if expected_battle_howl(current) is not None or expected_battle_howl_echo(current) is not None:
        raise ValueError('terminal result skipped its actual Battle Howl')
    if expected_troll_stupidity(current) is not None:
        raise ValueError('terminal result skipped actual Stupidity consequences')
    from towr.domain.pc_distraction_models import expected_pc_distract_end
    if actual_stop is None and expected_pc_distract_end(current) is not None:
        raise ValueError('terminal result must settle the actual Distract expiry')
    if actual_stop is None and expected_pc_hatred(current) is not None:
        raise ValueError('terminal result skipped its actual visible Hatred source refresh')
    from towr.domain.pc_companion_departure_models import expected_companion_departure
    if expected_companion_departure(current) is not None:
        raise ValueError('terminal result skipped its confirmed rider-source companion departure')
    from towr.domain.pc_companion_landing_models import expected_companion_landing
    from towr.domain.pc_monster_landing_models import expected_monster_landing
    if expected_companion_landing(current) is not None or expected_monster_landing(current) is not None:
        raise ValueError('terminal result skipped its source-bound wounded Pegasus landing')
    from towr.domain.pc_magic_weapon_models import expected_scarab_charge
    if expected_scarab_charge(current) is not None:
        raise ValueError('terminal result skipped its actual Scarab Wound resource completion')
    if expected_pc_terrain_traversal(current) is not None:
        raise ValueError('terminal result skipped its actual Difficult Terrain crossing Test')
    if expected_pc_broken_battlefield_step(current) is not None:
        raise ValueError('terminal result skipped its actual mandatory Broken movement')
    if actual_stop is None and (current.magic_pending is not None or current.casting_window is not None or expected_countercasting_miscast(current) is not None or expected_magic_interruption(current) is not None):
        raise ValueError('terminal result skipped mandatory magic or Casting interruption')
    if actual_stop is None and (current.ongoing_dispel_window is not None or expected_ongoing_miscast(current) is not None):
        raise ValueError('terminal result skipped mandatory ongoing spell continuation')
    from towr.domain.pc_spectral_steed_models import expected_spectral_end
    if actual_stop is None and expected_spectral_end(current) is not None:
        raise ValueError('terminal result skipped actual Spectral Steed expiry')
    from towr.domain.pc_necromancy_battlefield_models import expected_dwellers_burial
    if actual_stop is None and expected_dwellers_burial(current) is not None:
        raise ValueError('terminal result skipped confirmed burial in the Dwellers zone')
    if actual_stop is None and expected_ongoing_battle_end(current) is not None:
        raise ValueError('terminal result skipped actual Battle-duration spell expiry')
    from towr.domain.pc_petty_hazard_models import expected_petty_hazard_exposure
    if actual_stop is None and expected_petty_hazard_exposure(current) is not None:
        raise ValueError('terminal result skipped an actual due Petty Hazard exposure')
    if actual_stop is None and current_pc_blunderbuss_wave(current) is not None:
        raise ValueError('terminal result skipped its actual nearby targets or consequences')
    if actual_stop is None and (current_cleaving_wave(current) is not None or expected_cleaving_start(current) is not None):
        raise ValueError('terminal result skipped an actual Cleaving Blow weapon Wound or wave')
    from towr.domain.pc_riposte_models import pending_riposte
    from towr.domain.pc_water_route_models import pending_pc_water_route
    from towr.domain.pc_water_manoeuvre_models import pending_pc_water_manoeuvre
    if actual_stop is None and (pending_riposte(current) is not None
            or pending_pc_water_route(current) is not None or pending_pc_water_manoeuvre(current) is not None):
        raise ValueError('terminal result skipped its actual reaction or retained manoeuvre')
    if current.source.battlefield is not None and current.source.battlefield.water is not None:
        from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
        from towr.domain.pc_water_rescue_models import expected_pc_water_rescue
        if (expected_pc_water_hazard(current) is not None or water_hazard_completion(current) is not None
                or expected_pc_water_rescue(current) is not None):
            raise ValueError('terminal result skipped its actual water Hazard, retained route or due rescue')
    if (current_monster_breath(current) is not None or expected_wyvern_stench(current) is not None
            or expected_wyvern_stench_focus(current) is not None or current_weapon_area(current) is not None or weapon_hazard_completion(current) is not None or expected_ablaze_hazard(current) is not None or expected_unsteady_hazard(current) is not None):
        raise ValueError('terminal result skipped its actual weapon area or Ablaze end phase')
    if actual_stop is None and expected_reaction_charge_abandonment(current) is not None:
        raise ValueError('terminal result skipped its actual abandoned Charge slot')
    if actual_stop is None and (current_warped_form(current) is not None
            or expected_pc_warped_form_activation(current) is not None
            or expected_daemon_vessel_price(current) is not None
            or expected_quickening_storm_activation(current) is not None
            or expected_drunken_rampage(current) is not None or expected_drunken_abandonment(current) is not None
            or expected_quickening_storm_cleanup(current) is not None
            or expected_quickening_storm_charge_abandonment(current) is not None):
        raise ValueError('terminal result skipped its Warped Form end phase')
    if (actual_stop is None and current.round_state.active_turn is not None
            and current.round_state.active_turn.actor_id in {p.actor_id for p in current.source.npc_warped_form_policies}
            and current.round_state.active_turn.action_slots
            and all(s.executed for s in current.round_state.active_turn.action_slots)):
        raise ValueError('terminal result skipped Skin Wolf TurnEnd')
    if expected_pc_aim_consumption(current) is not None:
        raise ValueError('terminal result skipped actual Aim consumption')
    if expected_npc_aim_consumption(current) is not None:
        raise ValueError('terminal result skipped actual NPC Aim consumption')
    if pending_medical_work(current) is not None:
        raise ValueError('terminal result skipped actual treatment, surgeon Recall or surgical risk')
    from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss
    if expected_briarroot_weapon_loss(current) is not None:
        raise ValueError('terminal result skipped actual physical Wound weapon loss')
    from towr.domain.pc_gauntlet_models import expected_gauntlet_challenge
    from towr.domain.pc_silver_horn_models import pending_silver_horn
    if pending_silver_horn(current) is not None:
        raise ValueError('terminal result must settle the actual Silver Horn recipients')
    if type(expected_gauntlet_challenge(current)) is PcGauntletEndProof:
        raise ValueError('terminal result must settle the actual defeated duel')
    if expected_pc_dismount(current) is not None:
        raise ValueError('terminal result skipped the actual forced dismount')
    if (expected_pc_falling_request(current) is not None
            or falling_acknowledgement_source(current) is not None):
        raise ValueError('terminal result skipped actual falling or its completed Wound acknowledgement')
    from towr.domain.pc_demigryph_models import build_pc_demigryph_strike
    if actual_stop is None and build_pc_demigryph_strike(current) is not None:
        raise ValueError('terminal result skipped the committed same-action Demigryph strike')
    from towr.domain.pc_vehicle_models import expected_vehicle_consequence,expected_vehicle_hazard
    if expected_vehicle_consequence(current) is not None or expected_vehicle_hazard(current) is not None:
        raise ValueError('terminal result skipped its physical vehicle consequence')
    if expected_prebattle_people(current) is not None:
        raise ValueError('terminal result skipped an actual prebattle opportunity')
    if expected_pc_npc_grudge_encounter(current) is not None:
        raise ValueError('PC result skipped its initial grudge encounters')
    if expected_pc_npc_blood_rage(current) is not None:
        raise ValueError('PC result skipped its selected pre-Attack Blood Rage')
    from towr.domain.pc_weapon_inventory import pending_pc_weapon_swap
    if (expected_wild_attack(current) is not None or pending_wild_attack(current) is not None
            or pending_pc_weapon_swap(current) is not None):
        raise ValueError('terminal result skipped the selected Wild Attack price or next Melee Test')
    if actual_stop is None and expected_pc_npc_distraction_expiry(current) is not None:
        raise ValueError('PC result skipped mandatory focus-death distraction expiry')
    if unsupported != actual_stop:
        raise ValueError('PC unsupported result must preserve its actual pending source')
    active = current.round_state.active_turn
    if (ended is None and actual_stop is None and active is not None and active.actor_id in current.source.pc_activation_order
            and current.participant(active.actor_id).injury.dead):
        raise ValueError('terminal result skipped the active dead PC real turn end phase')
    from towr.domain.pc_crown_models import active_stag_crown
    if (actual_stop is None and active is not None and active.action_slots
            and all(slot.closed for slot in active.action_slots) and active_stag_crown(current)):
        raise ValueError('terminal result skipped the Great Stag completed turn or Crown opportunity')
    from towr.domain.pc_profile_critical_models import pc_critical_end_required,expected_mounted_profile_critical
    if (ended is None and actual_stop is None and (pc_critical_end_required(current)
            or expected_mounted_profile_critical(current) is not None)):
        raise ValueError('terminal result skipped the active body mandatory Critical end phase')
    expected = (PcMeleeOutcome.UNSUPPORTED_PATH if actual_stop else ended if ended is not None else
        PcMeleeOutcome.PARTY_DEFEATED if not current.live_party else
        PcMeleeOutcome.OBJECTIVE_ACHIEVED if not current.live_enemies else
        PcMeleeOutcome.ROUND_LIMIT if current.round_state.round_complete
            and current.round_state.round_number == current.source.max_rounds else None)
    if (current.pending_wound is not None and actual_stop is None) or (current.pending and actual_stop is None) or outcome is not expected:
        raise ValueError('PC outcome skipped mandatory work or misclassified the battle')


def _pc_wound_unsupported(state: PcMeleeState) -> PcMeleeUnsupported | None:
    # Finish the entire actual Wound lifecycle and immediate consequence queue
    # before reporting the caller-selected boundary; never infer this from a roll.
    if not state.pending and state.pending_wound is None:
        from towr.domain.pc_weapon_models import pc_weapon_requires_two_hands
        for member, source in zip(state.party,state.source.party):
            from towr.domain.pc_melee_models import PC_TWO_HANDED_RANGED_WEAPONS
            if source.pc.weapon in PC_TWO_HANDED_RANGED_WEAPONS:
                continue  # Two-handed ranged grip stops belong to its actual next own Shoot/draw boundary.
            if (member.injury.dead or member.using_backup_weapon
                    or not pc_weapon_requires_two_hands(source.pc.weapon) or len(usable_hands(member)) == 2):
                continue
            if source.backup_weapon_policy is not None and len(usable_hands(member)) == 1:
                continue
            if source.policy is PcMeleePolicy.AUTOMATIC_COMBAT:
                # Keep the actual body/equipment state. The automatic selector
                # chooses standard Recover when this melee grip is unusable;
                # it grants no hand, pickup or healing, and still owes the
                # ordinary action and mandatory end-phase consequences.
                continue
            if source.wizard is not None:
                from towr.domain.pc_magic_models import magic_hand
                if magic_hand(state,member.actor_id) is not None:
                    continue  # A one-hand Casting action does not need its primary weapon grip.
            turn = state.round_state.active_turn
            if (turn is not None and turn.actor_id == member.actor_id
                    and turn.action_slots and all(slot.closed for slot in turn.action_slots)
                    and any(type(proof) is PcPotionRecoverProof and proof.actor_id == member.actor_id
                        and proof.result.round_state.round_number == state.round_state.round_number
                        for proof in reversed(state.history))):
                # An actual potion action still owes its mandatory Critical
                # end phase, even if it healed a different Wound and grip is
                # still unavailable. Report that boundary after TurnEnd.
                continue
            # Keep the native prefix alive until its own healing Recover. The
            # potion must be physically usable; absent stock/hands keeps the
            # previous precise unsupported boundary.
            from towr.domain.pc_potion_models import potion_options
            if any(option.wound_sequence is not None for option in potion_options(member)):
                continue
            facts = tuple(f for f in member.body_facts if f.kind in (
                PcBodyFactKind.UNUSABLE_ARM,PcBodyFactKind.LOST_ARM,PcBodyFactKind.CLUTCH_STOMACH))
            fact = max(facts,key=lambda f:f.wound_sequence) if source.backup_weapon_policy is not None else facts[0]
            wound = member.injury.wounds[fact.wound_sequence-1]
            return PcMeleeUnsupported(member.actor_id,
                f'RULE-EQUIPMENT-002:{member.actor_id}:w{wound.sequence}:two-handed-grip',
                'two_handed_grip_unavailable',wound.sequence,wound.table_total)
    if not state.pending or state.pending_wound is not None:
        return None
    pending = state.pending[0]
    if not isinstance(pending,WoundConsequenceRequest):
        return None
    from towr.domain.pc_actor_models import pc_actor_character_body
    member = pc_actor_character_body(state,state.pending_actor_id)
    kinds = {WoundConsequence.RANDOMISE_SEVERED_ARM:(PcBodyFactKind.LOST_ARM,),
        WoundConsequence.RANDOMISE_SEVERED_LEG:(PcBodyFactKind.LOST_LEG,),
        WoundConsequence.LOSE_RANDOM_EYE:(PcBodyFactKind.LOST_EYE,),
        WoundConsequence.RANDOMISE_INJURED_ARM:(PcBodyFactKind.LOST_ARM,)}
    if pending.consequence is WoundConsequence.DROP_RANDOM_HAND_ITEM and member.injury.wounds[pending.wound_sequence-1].table_total == 12:
        kinds[pending.consequence] = (PcBodyFactKind.LOST_ARM,)
    if pending.consequence not in kinds or available_sides(member,kinds[pending.consequence]):
        return None
    wound = member.injury.wounds[pending.wound_sequence-1]
    return PcMeleeUnsupported(member.actor_id,
        f'{pending.rule_id}:{member.actor_id}:w{pending.wound_sequence}:{pending.consequence.value}',
        'unavailable_anatomical_target',pending.wound_sequence,wound.table_total)


def pc_melee_unsupported(state: PcMeleeState) -> PcMeleeUnsupported | PcNpcBrokenTurnUnsupported | PcNpcBrokenWaveTurnUnsupported | PcRangedCloseUnsupported | None:
    magic_stop = pc_magic_unsupported(state)
    wound_stop = _pc_wound_unsupported(state)
    if magic_stop is not None:
        return magic_stop
    if wound_stop is not None and wound_stop.reason == 'unavailable_anatomical_target':
        return wound_stop
    if state.magic_pending is not None or expected_magic_interruption(state) is not None:
        return None
    return wound_stop or pc_npc_broken_turn_unsupported(state) or pc_ranged_unsupported(state)


def pc_melee_action_id(state: PcMeleeState, actor_id: str,*,round_number=None) -> str:
    number=state.round_state.round_number if round_number is None else round_number
    if type(number) is not int or number<1:
        raise ValueError('an upcoming action needs its exact positive round number')
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    channel = active_bilocation_channel(state)
    suffix = (f':bilocation:{channel.focus.body.value}' if channel is not None
        and (channel.focus.turn_actor_id,channel.focus.round_number) == (actor_id,number) else '')
    return f'{state.source.id}:r{number}:{actor_id}{suffix}'


def pc_melee_net_recovery(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    turn=state.round_state.active_turn
    if turn is None:
        return None
    actor=turn.actor_id
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,actor) is not None:return None
    from towr.domain.pc_summon_registry_models import pc_summon
    if actor in pc_npc_actor_ids(state) or pc_summon(state,actor) is not None:
        return selected_weighted_net_recovery(state,actor)
    if state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:
        return None
    from towr.domain.pc_tactical_models import select_pc_tactic
    choice=select_pc_tactic(state,actor)
    if choice.net_item_id is None:
        return None
    return next((option for option in weighted_net_recovery_options(state,actor)
        if option.item_id==choice.net_item_id and option.target_id==choice.net_release_target_id),None)


def pc_melee_briarroot_recovery(state):
    """Break a real restraint when the selected actor needs separation."""
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    from towr.domain.pc_musician_tactics import committed_musician_intent
    if committed_musician_intent(state) is not None:
        return None
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots and turn.action_slots[-1].executed:
        return None
    actor=turn.actor_id
    from towr.domain.pc_briarroot_models import briarroot_recovery_options
    options=briarroot_recovery_options(state,actor)
    own=next((item for item in state.briarroot_bindings if item.attacker_id==actor and item.id in options),None)
    if own is None:
        return None
    from towr.domain.pc_summoned_attack_models import pc_wolf_current_body
    summoned=pc_wolf_current_body(state,actor)
    if summoned is not None:
        from towr.domain.pc_battlefield_movement_models import _enemies,pc_battlefield_attack_available
        targets=_enemies(state,actor)
        return own if targets and not any(pc_battlefield_attack_available(state,actor,target)
            for target in targets) else None
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    creature=None if actor in state.source.pc_activation_order else pc_npc_creature_source(state,actor)
    brawn=(state.source.participant(actor).pc.brawn if actor in state.source.pc_activation_order else
        creature.characteristic_for_skill(Skill.BRAWN) if type(creature) is FullCreatureSource else
        getattr(creature,'brawn',None))
    if brawn is None:
        return None
    from towr.domain.pc_battlefield_movement_models import _ranges
    return own if _ranges(state,actor)[0] is not RangedWeaponRange.CLOSE else None


def pc_melee_briarroot_weapon_drop(state):
    """Abandon one held restraint when separation is needed and Brawn is absent."""
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots:
        return None
    actor=turn.actor_id
    from towr.domain.pc_briarroot_models import BriarrootWeaponKind
    binding=next((item for item in state.briarroot_bindings if item.attacker_id==actor
        and item.kind is BriarrootWeaponKind.HELD),None)
    if binding is None:
        return None
    from towr.domain.pc_battlefield_movement_models import _ranges
    if _ranges(state,actor)[0] is RangedWeaponRange.CLOSE:
        return None
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    creature=None if actor in state.source.pc_activation_order else pc_npc_creature_source(state,actor)
    brawn=(state.source.participant(actor).pc.brawn if actor in state.source.pc_activation_order else
        creature.characteristic_for_skill(Skill.BRAWN) if type(creature) is FullCreatureSource else
        getattr(creature,'brawn',None))
    if brawn is not None:
        return None
    injury=(state.participant(actor).injury if actor in state.source.pc_activation_order
        else state.enemy(actor).state.injury)
    if injury.conditions.has(Condition.DEFENCELESS) or injury_is_defeated(injury):
        return None
    return build_briarroot_weapon_drop(state,actor,binding.weapon_id)


def pc_melee_briarroot_weapon_recovery(state):
    """Only a recoverable actual owned ground item can drive pickup positioning."""
    from towr.domain.pc_musician_tactics import committed_musician_intent
    if committed_musician_intent(state) is not None:
        return None
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots and turn.action_slots[-1].executed:
        return None
    actor=turn.actor_id
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,actor) is not None:return None
    if actor in state.source.pc_activation_order:
        member=state.participant(actor)
        if (state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT
                or member.injury.dead or member.injury.conditions.has(Condition.DEFENCELESS)
                or usable_weapon_hand(member) is not None or pc_preferred_weapon_hand(state,actor) is None):
            return None
        return briarroot_weapon_on_ground(state,actor,pc_active_weapon_item_id(state,actor))
    from towr.domain.pc_changeling_models import changeling_transformation
    if changeling_transformation(state,actor) is not None:return None
    enemy=state.enemy(actor)
    if enemy.state.wields_weapon or injury_is_defeated(enemy.state.injury) or enemy.state.injury.conditions.has(Condition.DEFENCELESS):
        return None
    return briarroot_weapon_on_ground(state,actor)


def pc_melee_selected_action(state: PcMeleeState) -> CombatActionKind:
    turn = state.round_state.active_turn
    # A reserved action is already committed, including a Talent's extra Attack.
    # Losing a thrown weapon cannot turn that slot into an ordinary Recover.
    if turn is not None and turn.action_slots and not turn.action_slots[-1].executed:
        return turn.action_slots[-1].declaration.kind
    from towr.domain.pc_gullet_models import gullet_turn_declaration
    gullet=gullet_turn_declaration(state)
    if gullet is not None:return gullet.kind
    from towr.domain.pc_vehicle_models import vehicle_turn_declaration
    vehicle=vehicle_turn_declaration(state)
    if vehicle is not None:return vehicle.kind
    from towr.domain.pc_fascinating_rift_models import rift_run_selected
    if rift_run_selected(state):
        return CombatActionKind.MANOEUVRE
    from towr.domain.pc_apparition_models import apparition_fleeing, selected_apparition_help
    if turn is not None and apparition_fleeing(state,turn.actor_id):
        from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected
        return CombatActionKind.MANOEUVRE if pc_broken_run_selected(state) else CombatActionKind.RECOVER
    if selected_apparition_help(state) is not None:
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_thieving_blighter_models import stolen_pickup_recover_selected
    if stolen_pickup_recover_selected(state):return CombatActionKind.RECOVER
    from towr.domain.pc_whistleblower_models import selected_whistleblower_call
    if selected_whistleblower_call(state) is not None:return CombatActionKind.RECOVER
    from towr.domain.pc_innate_priest_models import selected_innate_beacon
    if selected_innate_beacon(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_taal_priest_models import selected_innate_tanglefoot
    if selected_innate_tanglefoot(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_charging_bull_models import selected_charging_bull
    if selected_charging_bull(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_swarm_environment_models import selected_swarm_environment_test
    if selected_swarm_environment_test(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_cooler_heads_models import selected_cooler_heads
    if selected_cooler_heads(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_monster_breath_models import selected_monster_breath
    if selected_monster_breath(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_beast_command_models import pc_beast_selected_action
    beast=pc_beast_selected_action(state)
    if beast is not None:return beast
    from towr.domain.pc_vitae_models import selected_vitae
    from towr.domain.pc_screaming_skull_models import selected_skull_strike
    from towr.domain.pc_spectral_steed_models import spectral_mount_available
    if selected_vitae(state) is not None or spectral_mount_available(state) is not None:
        return CombatActionKind.RECOVER
    if selected_skull_strike(state) is not None:
        return CombatActionKind.ATTACK
    from towr.domain.pc_spatial_illusion_models import selected_beast_action
    if selected_beast_action(state,paid=True) is not None:
        return CombatActionKind.ATTACK
    from towr.domain.pc_earth_spirit_models import selected_earth_spirit_order
    if selected_earth_spirit_order(state,paid=True) is not None:
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_bound_object_models import selected_bound_weapon_instance
    if selected_bound_weapon_instance(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_medical_tactics import committed_medical_intent, MedicalActionKind
    medical_intent = committed_medical_intent(state)
    if medical_intent is not None and medical_intent.choice.kind is MedicalActionKind.SURGERY:
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected,pc_broken_standard_recover_selected
    if pc_broken_run_selected(state):
        return CombatActionKind.MANOEUVRE
    if pc_broken_standard_recover_selected(state):
        return CombatActionKind.RECOVER
    if selected_whisper_use(state) is not None:
        return CombatActionKind.RECOVER
    from towr.domain.pc_gauntlet_models import selected_gauntlet_pickup
    if selected_gauntlet_pickup(state) is not None:
        return CombatActionKind.RECOVER
    from towr.domain.pc_chariot_models import selected_pc_chariot_crossing
    if selected_pc_chariot_crossing(state) is not None:
        return CombatActionKind.MANOEUVRE
    from towr.domain.pc_short_size_hiding import selected_short_size_hiding
    if selected_short_size_hiding(state) is not None:
        return CombatActionKind.MANOEUVRE
    from towr.domain.pc_golden_voice_models import selected_pc_golden_voice
    from towr.domain.golden_voice_models import GoldenVoiceCost
    if selected_pc_golden_voice(state,cost=GoldenVoiceCost.IMPROVISE) is not None:
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_perception_models import selected_pc_perception
    from towr.domain.perception_models import PerceptionCost
    if selected_pc_perception(state,cost=PerceptionCost.IMPROVISE) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_scrutiny_models import selected_pc_scrutiny
    if selected_pc_scrutiny(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_persuade_models import selected_persuade
    if selected_persuade(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_distraction_models import selected_pc_distract
    if selected_pc_distract(state) is not None:
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_investigation_models import select_investigation
    if select_investigation(state,incidental=False) is not None:
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_crystal_ball_models import selected_crystal_ball_study
    if selected_crystal_ball_study(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_silver_horn_models import selected_silver_horn_use
    if selected_silver_horn_use(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_taal_ring_models import selected_taal_ring_cast
    if selected_taal_ring_cast(state) is not None:return CombatActionKind.IMPROVISE
    from towr.domain.pc_improvised_spell_models import selected_petty_lore
    if selected_petty_lore(state,state.round_state.active_turn.actor_id) is not None:
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_hold_line_models import selected_pc_hold_line
    if selected_pc_hold_line(state):return CombatActionKind.RECOVER
    from towr.domain.pc_condition_recover_models import selected_transient_recover
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_tactics_models import pc_summon_selected_action
    summon_action=pc_summon_selected_action(state)
    if summon_action is not None:return summon_action
    if (state.round_state.active_turn is not None
            and pc_companion(state, state.round_state.active_turn.actor_id) is not None):
        actor=state.round_state.active_turn.actor_id
        body=pc_companion(state,actor)
        if body.snapshot.definition.monstrosity is not None:
            from towr.domain.pc_companion_turn_models import companion_uses_recovery_turn
            if companion_uses_recovery_turn(state) or pc_battlefield_npc_recover_selected(state):return CombatActionKind.RECOVER
            return CombatActionKind.MANOEUVRE if proposed_pc_battlefield_manoeuvre(state) is not None else CombatActionKind.ATTACK
        return CombatActionKind.RECOVER
    if lady_prayer_selected(state):
        return CombatActionKind.IMPROVISE
    from towr.domain.pc_medical_tactics import current_medical_choice
    medical=current_medical_choice(state)
    if medical is not None:
        return (CombatActionKind.IMPROVISE if medical.kind is MedicalActionKind.SURGERY
            and not medical.pickup_tool else CombatActionKind.RECOVER)
    from towr.domain.pc_musician_tactics import committed_musician_intent
    committed_music=committed_musician_intent(state)
    if committed_music is not None:
        return committed_music.choice.action
    from towr.domain.pc_help_models import selected_scene_help
    from towr.domain.pc_broken_battlefield_models import selected_broken_rally
    if selected_broken_rally(state) is not None or selected_transient_recover(state) is not None:
        return CombatActionKind.HELP if selected_scene_help(state) is not None else CombatActionKind.RECOVER
    from towr.domain.pc_magic_weapon_models import pc_hammer_retrieval_selected
    if pc_hammer_retrieval_selected(state):
        return CombatActionKind.RECOVER
    if pc_melee_briarroot_recovery(state) is not None or pc_melee_briarroot_weapon_recovery(state) is not None:
        return CombatActionKind.RECOVER
    from towr.domain.pc_distraction_models import selected_distract_recovery
    if selected_distract_recovery(state) is not None:
        return CombatActionKind.RECOVER
    actor_id = turn.actor_id
    from towr.domain.pc_back_in_saddle_models import available_remount
    if available_remount(state, actor_id) is not None:
        return CombatActionKind.RECOVER
    from towr.domain.pc_musician_tactics import committed_musician_intent,npc_music_choice
    music_intent=committed_musician_intent(state,actor_id)
    if music_intent is not None:
        return music_intent.choice.action
    if selected_scene_help(state) is not None:
        return CombatActionKind.HELP
    if actor_id in pc_npc_actor_ids(state):
        music=npc_music_choice(state,actor_id)
        if music is not None:
            return music.action
    from towr.domain.pc_hail_arrow_models import hail_attack_target
    if hail_attack_target(state) is not None:
        return CombatActionKind.ATTACK
    if selected_npc_potion(state) is not None:
        return CombatActionKind.RECOVER
    if actor_id in state.source.pc_activation_order:
        member = state.participant(actor_id)
        from towr.domain.pc_melee_models import PcMeleePolicy
        if state.source.participant(actor_id).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
            from towr.domain.pc_tactical_models import select_pc_tactic
            from towr.domain.pc_grimoire_models import grimoire_pickup_selected
            if grimoire_pickup_selected(state,actor_id):return CombatActionKind.RECOVER
            from towr.domain.pc_stand_and_shoot_models import stand_and_shoot_ready_to_aim
            if stand_and_shoot_ready_to_aim(state, actor_id):
                return CombatActionKind.AIM
            return select_pc_tactic(state).action
        if _pc_recover_needed(member,unarmed_available=state.source.participant(actor_id).pc.weapon is PcMeleeWeapon.UNARMED):
            return CombatActionKind.RECOVER
        from towr.domain.pc_ally_recover_models import pc_ally_recover_beneficiary
        if pc_ally_recover_beneficiary(state) is not None:
            return CombatActionKind.RECOVER
        from towr.domain.pc_help_models import pc_help_beneficiary
        if pc_help_beneficiary(state) is not None:
            return CombatActionKind.HELP
        from towr.domain.pc_backup_weapon_models import pc_active_weapon
        from towr.domain.pc_melee_models import PC_RANGED_WEAPONS
        if (pc_active_weapon(state,actor_id) in PC_RANGED_WEAPONS
                and type(member.ranged) is ReloadableWeaponState
                and not member.using_backup_weapon and not member.ranged.loaded):
            return CombatActionKind.IMPROVISE
        if pc_hochland_needs_aim(state,actor_id):
            return CombatActionKind.AIM
    else:
        from towr.domain.pc_scarab_recover_models import selected_scarab_healing
        from towr.domain.pc_magic_actor_models import npc_magic_tactic
        magic_choice=npc_magic_tactic(state,actor_id)
        if is_npc_champion(state,actor_id):
            from towr.domain.pc_npc_champion_models import npc_champion_body
            body=npc_champion_body(state,actor_id)
            if body.injury.conditions.has(Condition.PRONE) and not has_ongoing_condition(body.injury,Condition.PRONE):
                return CombatActionKind.RECOVER
            from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
            enemy=state.enemy(actor_id)
            natural=any(profile.hands is None and profile.id in enemy.state.available_attack_ids for profile in enemy.definition.attacks)
            if npc_attack_weapon_use(state,actor_id) is None and not natural and magic_choice is not CombatActionKind.IMPROVISE:
                return CombatActionKind.RECOVER
        from towr.domain.pc_oath_models import npc_oath_attack_blocked
        if npc_oath_attack_blocked(state, actor_id):
            return CombatActionKind.RECOVER
        if selected_scarab_healing(state) is not None:
            return CombatActionKind.RECOVER
        if pc_extinguish_selected(state):
            return CombatActionKind.RECOVER
        if pc_uses_mount_attack(state,actor_id):
            return CombatActionKind.ATTACK
        if build_npc_shield_pickup(state) is not None:
            return CombatActionKind.RECOVER
        if pc_flagellant_recover_selected(state, actor_id):
            return CombatActionKind.RECOVER
        recovery=pc_melee_net_recovery(state)
        if recovery is not None and not recovery.requires_approach:
            return CombatActionKind.RECOVER
        from towr.domain.pc_ongoing_spell_models import selected_ongoing_dispel
        if selected_ongoing_dispel(state) is not None:return CombatActionKind.IMPROVISE
        from towr.domain.pc_grimoire_models import grimoire_pickup_selected
        if grimoire_pickup_selected(state,actor_id):return CombatActionKind.RECOVER
        if magic_choice is not None:return magic_choice
        from towr.domain.pc_npc_help_models import pc_npc_help_beneficiary
        if pc_npc_help_beneficiary(state) is not None:
            return CombatActionKind.HELP
        from towr.domain.pc_npc_normal_help_models import npc_normal_help_choice
        if npc_normal_help_choice(state) is not None:
            return CombatActionKind.HELP
        if pc_battlefield_npc_recover_selected(state):
            return CombatActionKind.RECOVER
        from towr.domain.reload_models import ranged_weapon_is_loaded
        weapon = pc_npc_ranged_weapon(state,actor_id)
        if weapon is not None and not ranged_weapon_is_loaded(weapon):
            from towr.domain.pc_npc_ranged_models import npc_ranged_hands_available,npc_can_release_shield_for_reload
            if (not npc_ranged_hands_available(state,actor_id,reload=True)
                    and not npc_can_release_shield_for_reload(state,actor_id)):
                return CombatActionKind.RECOVER
            return CombatActionKind.IMPROVISE
        if npc_needs_aim(state,actor_id):
            from towr.domain.pc_npc_aim_models import npc_can_aim
            if not npc_can_aim(state,actor_id):
                return CombatActionKind.RECOVER
            return CombatActionKind.AIM
        if proposed_pc_battlefield_manoeuvre(state) is not None:
            return CombatActionKind.MANOEUVRE
    return CombatActionKind.ATTACK


def pc_melee_action_declaration(state):
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_bilocation_combat import bilocation_channel_declaration
    channel = bilocation_channel_declaration(state)
    if channel is not None:
        return channel
    from towr.domain.pc_pit_of_despair_models import pit_turn_declaration
    pit = pit_turn_declaration(state,actor)
    if pit is not None:
        return pit
    from towr.domain.pc_gullet_models import gullet_turn_declaration
    gullet=gullet_turn_declaration(state)
    if gullet is not None:return gullet
    from towr.domain.pc_vehicle_models import vehicle_turn_declaration
    vehicle=vehicle_turn_declaration(state)
    if vehicle is not None:return vehicle
    from towr.domain.pc_fascinating_rift_models import rift_run_selected
    if rift_run_selected(state):
        return CombatActionDeclaration(CombatActionKind.MANOEUVRE, manoeuvre=ManoeuvreKind.RUN)
    from towr.domain.pc_apparition_models import REASSURE, apparition_fleeing, selected_apparition_help
    if apparition_fleeing(state,actor):
        from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected
        if pc_broken_run_selected(state):
            return CombatActionDeclaration(CombatActionKind.MANOEUVRE,manoeuvre=ManoeuvreKind.RUN)
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    if selected_apparition_help(state) is not None:
        return REASSURE
    from towr.domain.pc_innate_priest_models import INNATE_BEACON_DECLARATION,selected_innate_beacon
    if selected_innate_beacon(state) is not None:return INNATE_BEACON_DECLARATION
    from towr.domain.pc_taal_priest_models import TAAL_INNATE_TANGLEFOOT_DECLARATION,selected_innate_tanglefoot
    if selected_innate_tanglefoot(state) is not None:return TAAL_INNATE_TANGLEFOOT_DECLARATION
    from towr.domain.pc_charging_bull_models import CHARGING_BULL_DECLARATION,selected_charging_bull
    if selected_charging_bull(state) is not None:return CHARGING_BULL_DECLARATION
    from towr.domain.pc_swarm_environment_models import SWARM_ENVIRONMENT_DECLARATION,selected_swarm_environment_test
    if selected_swarm_environment_test(state) is not None:return SWARM_ENVIRONMENT_DECLARATION
    from towr.domain.pc_cooler_heads_models import COOLER_HEADS_DECLARATION, selected_cooler_heads
    if selected_cooler_heads(state) is not None:return COOLER_HEADS_DECLARATION
    from towr.domain.pc_monster_breath_models import monster_breath_action
    breath=monster_breath_action(state)
    if breath is not None:return breath
    from towr.domain.pc_earth_spirit_models import EARTH_SPIRIT_COMMAND, selected_earth_spirit_order
    from towr.domain.pc_beast_command_models import pc_beast_command
    from towr.domain.pc_spatial_illusion_models import selected_beast_action
    if (pc_beast_command(state,actor) is None and selected_beast_action(state,paid=True) is None
            and selected_earth_spirit_order(state,paid=True) is not None):
        return EARTH_SPIRIT_COMMAND
    kind = pc_melee_selected_action(state)
    if kind is CombatActionKind.HELP:
        return CombatActionDeclaration(kind)
    from towr.domain.pc_medical_tactics import committed_medical_intent, MedicalActionKind
    medical_intent = committed_medical_intent(state)
    if kind is CombatActionKind.IMPROVISE and medical_intent is not None and medical_intent.choice.kind is MedicalActionKind.SURGERY:
        from towr.domain.turn_models import ImproviseKind
        from towr.domain.combat_surgeon_models import COMBAT_SURGEON_RULE_ID
        return CombatActionDeclaration(kind,improvise_kind=ImproviseKind.ABILITY,
            improvise_approach_id=COMBAT_SURGEON_RULE_ID)
    from towr.domain.pc_chariot_models import CHARIOT_MANOEUVRE, selected_pc_chariot_crossing
    if kind is CombatActionKind.MANOEUVRE and selected_pc_chariot_crossing(state) is not None:
        return CHARIOT_MANOEUVRE
    from towr.domain.pc_short_size_hiding import SHORT_SIZE_HIDING, selected_short_size_hiding
    if kind is CombatActionKind.MANOEUVRE and selected_short_size_hiding(state) is not None:
        return SHORT_SIZE_HIDING
    from towr.domain.pc_golden_voice_models import selected_pc_golden_voice,golden_voice_declaration
    from towr.domain.golden_voice_models import GoldenVoiceCost
    voice=selected_pc_golden_voice(state,cost=GoldenVoiceCost.IMPROVISE)
    if kind is CombatActionKind.IMPROVISE and voice is not None:
        return golden_voice_declaration(voice)
    from towr.domain.pc_scrutiny_models import selected_pc_scrutiny,scrutiny_declaration
    from towr.domain.pc_perception_models import selected_pc_perception,perception_declaration
    from towr.domain.perception_models import PerceptionCost
    perception=selected_pc_perception(state,cost=PerceptionCost.IMPROVISE)
    if kind is CombatActionKind.IMPROVISE and perception is not None:return perception_declaration(perception)
    scrutiny=selected_pc_scrutiny(state)
    if kind is CombatActionKind.IMPROVISE and scrutiny is not None:return scrutiny_declaration(scrutiny)
    from towr.domain.pc_persuade_models import selected_persuade,persuade_declaration
    persuade=selected_persuade(state)
    if kind is CombatActionKind.IMPROVISE and persuade is not None:return persuade_declaration(persuade)
    from towr.domain.pc_distraction_models import distract_declaration, selected_pc_distract
    distract = selected_pc_distract(state)
    if kind is CombatActionKind.IMPROVISE and distract is not None:
        return distract_declaration(distract)
    from towr.domain.pc_investigation_models import investigation_declaration, select_investigation
    investigation=select_investigation(state,incidental=False)
    if kind is CombatActionKind.IMPROVISE and investigation is not None:
        return investigation_declaration(investigation)
    from towr.domain.pc_crystal_ball_models import CRYSTAL_BALL_ACTION,selected_crystal_ball_study
    if kind is CombatActionKind.IMPROVISE and selected_crystal_ball_study(state) is not None:
        return CRYSTAL_BALL_ACTION
    from towr.domain.pc_silver_horn_models import SILVER_HORN_ACTION,selected_silver_horn_use
    horn=selected_silver_horn_use(state)
    if kind is CombatActionKind.IMPROVISE and horn is not None:
        from towr.domain.pc_brayhorn_models import BRAYHORN_ACTION,BrayhornUse
        return BRAYHORN_ACTION if type(horn) is BrayhornUse else SILVER_HORN_ACTION
    from towr.domain.pc_taal_ring_models import TAAL_RING_ACTION,selected_taal_ring_cast
    if kind is CombatActionKind.IMPROVISE and selected_taal_ring_cast(state) is not None:
        return TAAL_RING_ACTION
    from towr.domain.pc_improvised_spell_models import selected_petty_lore
    petty = selected_petty_lore(state,actor)
    if kind is CombatActionKind.IMPROVISE and petty is not None:
        from towr.domain.turn_models import ImproviseKind
        return CombatActionDeclaration(kind,improvise_kind=ImproviseKind.SPELL,improvise_approach_id=petty)
    from towr.domain.pc_hold_line_models import selected_pc_hold_line,hold_line_declaration
    if kind is CombatActionKind.RECOVER and selected_pc_hold_line(state):return hold_line_declaration(state)
    from towr.domain.pc_beast_command_models import pc_beast_selected_action
    beast=pc_beast_selected_action(state)
    if beast is not None:
        if beast is CombatActionKind.IMPROVISE:
            if actor in state.source.pc_activation_order:
                from towr.domain.pc_ranged_models import ranged_reload_declaration as beast_pc_reload_declaration
                return beast_pc_reload_declaration(state,actor)
            from towr.domain.pc_npc_ranged_models import npc_ranged_reload_declaration as beast_npc_reload_declaration
            return beast_npc_reload_declaration(state,actor)
        if beast is CombatActionKind.MANOEUVRE:
            from towr.domain.pc_beast_command_models import beast_charge_proposal
            proposal=beast_charge_proposal(state)
            return CombatActionDeclaration(beast,manoeuvre=ManoeuvreKind.CHARGE if proposal is not None else ManoeuvreKind.RUN)
        return CombatActionDeclaration(beast)
    from towr.domain.pc_bound_object_models import selected_bound_weapon_instance,_row
    if selected_bound_weapon_instance(state) is not None:
        from towr.domain.bound_spell_object_models import BOUND_OBJECT_DESTRUCTION_RULE_ID
        seed=_row(state,selected_bound_weapon_instance(state)).bound_object
        return CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=seed.method.improvise_kind,
            improvise_approach_id=BOUND_OBJECT_DESTRUCTION_RULE_ID)
    if lady_prayer_selected(state):
        from towr.domain.talent_lady_prayer_models import lady_prayer_declaration
        return lady_prayer_declaration()
    if kind is CombatActionKind.MANOEUVRE:
        from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected
        if pc_broken_run_selected(state):
            return CombatActionDeclaration(kind,manoeuvre=ManoeuvreKind.RUN)
        if actor in state.source.pc_activation_order:
            from towr.domain.pc_tactical_models import select_pc_tactic
            manoeuvre=select_pc_tactic(state,actor).manoeuvre
        else:
            manoeuvre=proposed_pc_battlefield_manoeuvre(state).kind
        return CombatActionDeclaration(kind,manoeuvre=manoeuvre)
    if kind is CombatActionKind.IMPROVISE:
        from towr.domain.pc_ongoing_spell_models import selected_ongoing_dispel,DISPELLER_RULE_ID
        if selected_ongoing_dispel(state) is not None:
            from towr.domain.turn_models import ImproviseKind
            return CombatActionDeclaration(kind,improvise_kind=ImproviseKind.ABILITY,
                improvise_approach_id=DISPELLER_RULE_ID)
        from towr.domain.pc_musician_tactics import current_music_choice
        music=current_music_choice(state)
        if music is not None and not music.music_pickup:
            from towr.domain.talent_battlefield_musician_models import BATTLEFIELD_MUSICIAN_RULE_ID
            from towr.domain.turn_models import ImproviseKind
            return CombatActionDeclaration(kind,improvise_kind=ImproviseKind.ABILITY,
                improvise_approach_id=BATTLEFIELD_MUSICIAN_RULE_ID)
        if pc_is_casting_action(state):
            from towr.domain.turn_models import ImproviseKind
            from towr.domain.pc_magic_models import casting_lore_choice
            return CombatActionDeclaration(kind,improvise_kind=ImproviseKind.SPELL,
                improvise_approach_id=casting_lore_choice(state,actor))
        return (ranged_reload_declaration(state,actor) if actor in state.source.pc_activation_order
            else npc_ranged_reload_declaration(state,actor))
    return CombatActionDeclaration(kind)


def pc_is_casting_action(state):
    turn=state.round_state.active_turn
    if turn is None:
        return False
    if turn.action_slots and not turn.action_slots[-1].executed:
        from towr.domain.turn_models import ImproviseKind
        return turn.action_slots[-1].declaration.improvise_kind is ImproviseKind.SPELL
    from towr.domain.pc_bilocation_combat import active_bilocation_channel, bilocation_channel_declaration
    if active_bilocation_channel(state) is not None:
        from towr.domain.turn_models import ImproviseKind
        channel = bilocation_channel_declaration(state)
        return channel is not None and channel.improvise_kind is ImproviseKind.SPELL
    from towr.domain.pc_apparition_models import apparition_fleeing, selected_apparition_help
    if apparition_fleeing(state,turn.actor_id) or selected_apparition_help(state) is not None:
        return False
    from towr.domain.pc_earth_spirit_models import selected_earth_spirit_order
    if selected_earth_spirit_order(state,paid=True) is not None:
        return False
    from towr.domain.pc_medical_tactics import current_medical_choice
    if current_medical_choice(state) is not None:
        return False
    from towr.domain.pc_crystal_ball_models import selected_crystal_ball_study
    if selected_crystal_ball_study(state) is not None:
        return False
    from towr.domain.pc_silver_horn_models import selected_silver_horn_use
    if selected_silver_horn_use(state) is not None:return False
    from towr.domain.pc_taal_ring_models import selected_taal_ring_cast
    if selected_taal_ring_cast(state) is not None:return True
    if turn.actor_id in pc_npc_actor_ids(state):
        if turn.action_slots and not turn.action_slots[-1].executed:
            declaration=turn.action_slots[-1].declaration
            from towr.domain.turn_models import ImproviseKind
            return declaration.kind is CombatActionKind.IMPROVISE and declaration.improvise_kind is ImproviseKind.SPELL
        from towr.domain.pc_magic_actor_models import npc_magic_tactic
        return npc_magic_tactic(state,turn.actor_id) is CombatActionKind.IMPROVISE
    source=state.source.participant(turn.actor_id)
    from towr.domain.pc_improvised_spell_models import casting_spells
    if (not casting_spells(state,turn.actor_id,preparable=True)
            or pc_melee_selected_action(state) is not CombatActionKind.IMPROVISE):
        return False
    if source.policy is PcMeleePolicy.AUTOMATIC_COMBAT:
        from towr.domain.pc_tactical_models import select_pc_tactic
        choice=select_pc_tactic(state)
        return not choice.ranged_reload and choice.music_item_id is None and choice.dispel_instance_id is None
    return True


def pc_attack_skill(state,actor):
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
    use=pc_attack_weapon_use(state,actor)
    if use is not None:
        return use.skill
    weapon=pc_active_weapon(state,actor)
    from towr.domain.weapon_catalog import weapon_profile
    return weapon_profile(weapon).skill


def _pc_recover_needed(member, *, unarmed_available=False):
    return pc_shield_recover_needed(member) or (usable_weapon_hand(member) is None and not unarmed_available) or (member.injury.conditions.has(Condition.PRONE)
        and not has_ongoing_condition(member.injury,Condition.PRONE))


def pc_melee_next_actor(state: PcMeleeState) -> str:
    from towr.domain.pc_actor_models import pc_active_actor_ids
    active = pc_active_actor_ids(state, state.round_state.next_side)
    eligible = state.round_state.next_turn_entity_ids
    return next(actor for actor in active if actor in eligible)


_SELECT_WEAPON_USE = object()


def _pc_test(state: PcMeleeState, actor_id: str, test_id: str, skill: Skill,
             dice_modifiers: tuple[DiceModifier, ...] = (), *, oppose_attack: bool = False,
             control_mount: bool = False, weapon_use=_SELECT_WEAPON_USE, incoming_attack_skill=None,
             casting: bool = False, magical_reaction: bool = False, attack: bool = False,
             focus_actor_id: str | None = None, ignore_drained: bool = False,
             honour: bool = True, medical_help: bool = False, reload_help: bool = False,
             aim_help: bool = False, skill_help: bool = False, profile_override=None) -> TestRequest:
    from towr.domain.pc_medical_models import medical_effective_body
    member = medical_effective_body(state,actor_id)
    pc = pc_effective_definition(state, actor_id)
    if profile_override is not None:
        profile=profile_override
    elif skill is Skill.WILLPOWER:
        profile = pc.willpower_profile
    elif skill is Skill.RECALL:
        profile = pc.recall_profile
    elif skill is Skill.DEXTERITY:
        profile = pc.dexterity_profile
    elif skill is Skill.LEADERSHIP:
        profile=pc.leadership_profile
    elif skill is Skill.CHARM:
        profile=pc.charm_profile
    elif skill is Skill.STEALTH:
        profile=pc.stealth_profile
    elif skill in (Skill.THROWING,Skill.BRAWN):
        profile=pc.throwing_profile if skill is Skill.THROWING else pc.brawn_profile
    elif skill is Skill.AWARENESS:
        profile = pc.awareness_profile
    elif skill is Skill.SHOOTING:
        if pc.ranged is None:
            raise ValueError('this PC has no authored Shooting/Dexterity profile')
        profile = pc.ranged.shooting_profile
    else:
        profile = {Skill.MELEE: pc.melee_profile, Skill.DEFENCE: pc.defence_profile,
            Skill.ATHLETICS: pc.athletics_profile, Skill.ENDURANCE: pc.endurance_profile}[skill]
    drained = member.injury.conditions.has(Condition.DRAINED) and not ignore_drained
    turn=state.round_state.active_turn
    charge=current_pc_charge(state,turn.actor_id) if turn is not None else None
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use,pc_protection_weapon_use
    from towr.domain.weapon_effect_preparation import weapon_test_modifiers
    if weapon_use is _SELECT_WEAPON_USE:
        weapon_use = None
        if skill is Skill.DEFENCE or skill is Skill.MELEE and oppose_attack:
            weapon_use=pc_protection_weapon_use(member,skill,incoming_attack_skill,
                talents=state.source.participant(actor_id).talents)
        elif skill is pc_attack_skill(state,actor_id):
            weapon_use=pc_attack_weapon_use(state,actor_id)
    weapon_modifiers=(() if weapon_use is None else weapon_test_modifiers(weapon_use,
        member.injury.conditions,against_charge=charge is not None and charge.target_id==actor_id,
        actor_mounted=pc_is_mounted(state,actor_id),
        charging=charge is not None and charge.actor_id==actor_id and not oppose_attack,
        talents=state.source.participant(actor_id).talents).modifiers)
    magic_dice,magic_qualities = pc_ongoing_test_modifiers(state,actor_id,skill)
    from towr.domain.pc_armour_models import actor_armour_test_modifiers,actor_armour_quality_modifiers
    modifiers = (*dice_modifiers,*weapon_modifiers,*magic_dice,
        *actor_armour_test_modifiers(state,actor_id,skill,oppose_attack=oppose_attack,control_mount=control_mount))
    from towr.domain.pc_greenskin_magic_models import greenskin_attack_modifiers,greenskin_protection_modifiers
    if attack:modifiers=(*modifiers,*greenskin_attack_modifiers(state,actor_id,skill))
    if oppose_attack:modifiers=(*modifiers,*greenskin_protection_modifiers(state,actor_id))
    from towr.domain.pc_hatred_models import pc_hatred_melee_modifiers,pc_hatred_distraction_modifiers
    from towr.domain.pc_distraction_models import distract_test_modifiers
    distraction = distract_test_modifiers(state,actor_id,focus_actor_id)
    if distraction is None:
        distraction = pc_hatred_distraction_modifiers(state,actor_id,
            () if focus_actor_id is None else (focus_actor_id,))
    modifiers = (*modifiers,*distraction)
    if attack or oppose_attack:
        modifiers=(*modifiers,*pc_hatred_melee_modifiers(state,actor_id,focus_actor_id,skill))
    if oppose_attack and turn is not None:
        from towr.domain.pc_deep_formation_models import deep_formation_modifiers
        modifiers=(*modifiers,*deep_formation_modifiers(state,actor_id,turn.actor_id,incoming_attack_skill))
    if drained:
        modifiers = tuple(m for m in modifiers if m.amount <= 0)
    qualities = list(magic_qualities)
    if skill in (Skill.MELEE,Skill.SHOOTING,Skill.THROWING,Skill.BRAWN):
        qualities.extend(actor_armour_quality_modifiers(state,actor_id,
            charge_attack=charge is not None and charge.actor_id==actor_id))
    from towr.domain.exceptional_hearing_models import exceptional_hearing_ignores_blinded
    if (skill not in (Skill.ENDURANCE,Skill.WILLPOWER) and member.injury.conditions.has(Condition.BLINDED)
            and not exceptional_hearing_ignores_blinded(state.source.participant(actor_id).talents,
                member.injury.conditions,skill=skill,attack=attack,oppose_attack=oppose_attack)):
        qualities.append(QualityModifier('RULE-HEALTH-008:blinded', TestQuality.GRIM))
    if skill is Skill.WILLPOWER and casting:
        wizard = state.source.participant(actor_id).wizard
        from towr.domain.pc_armour_models import actor_armour
        equipment=actor_armour(state,actor_id)
        from towr.domain.armour_models import armour_casting_grim
        grim=(armour_casting_grim(equipment,working_shield=pc_has_working_shield(member))
            if equipment is not None else state.source.participant(actor_id).armour_worn is True
                or pc.armour_bonus>0 or pc_has_working_shield(member))
        if grim:
            qualities.append(QualityModifier('RULE-MAGIC-004:armoured-casting',TestQuality.GRIM))
    qualities.extend(QualityModifier(CRUSHED_RIB_TEST_RULE_ID, TestQuality.GRIM)
        for e in member.injury.active_wound_effects
        if isinstance(e, WoundRestrictionEffect) and e.restriction is WoundRestriction.NEXT_TEST_IS_GRIM)
    from towr.domain.pc_oath_models import filter_honour_test, prepare_pc_honour_test
    from towr.domain.weapon_catalog import WeaponKind
    from towr.domain.weapon_use_models import WeaponUse
    area_weapon = (not oppose_attack and type(weapon_use) is WeaponUse
        and weapon_use.kind in (WeaponKind.BLASTING_CHARGE, WeaponKind.OIL_FLASK, WeaponKind.BLUNDERBUSS))
    test = TestRequest(test_id, profile, modifiers, tuple(qualities))
    if casting:
        from towr.domain.pc_casting_help_models import apply_casting_help
        test = apply_casting_help(state, actor_id, test)
    if medical_help:
        from towr.domain.pc_medical_help_models import apply_medical_help
        test = apply_medical_help(state, actor_id, skill, test)
    if reload_help:
        from towr.domain.pc_reload_help_models import apply_reload_help
        test = apply_reload_help(state, actor_id, test, drained=drained)
    if aim_help:
        from towr.domain.pc_aim_help_models import apply_aim_help
        test = apply_aim_help(state, actor_id, test, drained=drained)
    if skill_help:
        from towr.domain.pc_help_models import apply_skill_help
        test = apply_skill_help(state, actor_id, skill, test, drained=drained)
    from towr.domain.pc_illusion_spell_models import illusion_skill_test
    test = illusion_skill_test(state,actor_id,skill,test)
    if not attack and not oppose_attack and focus_actor_id is not None:
        from towr.domain.pc_gauntlet_models import gauntlet_interference_test
        test=gauntlet_interference_test(state,actor_id,(focus_actor_id,),test)
    from towr.domain.pc_professional_pride_models import weapon_pride_test
    if attack or oppose_attack:
        test=weapon_pride_test(state,actor_id,test,weapon_use)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    if not honour:
        return prepare_luckstone_test(state,actor_id,test)
    test = prepare_pc_honour_test(state, actor_id, filter_honour_test(test),
        rule_of_nine=casting or magical_reaction, area_weapon=area_weapon)
    return prepare_luckstone_test(state,actor_id,test)


def pc_after_test(state: PcMeleeState, actor_id: str, injury=None) -> CharacterInjuryState:
    injury = state.participant(actor_id).injury if injury is None else injury
    return replace(injury, active_wound_effects=tuple(e for e in injury.active_wound_effects
        if not isinstance(e, WoundRestrictionEffect) or e.restriction is not WoundRestriction.NEXT_TEST_IS_GRIM))


def pc_selected_npc_attack_profile(state,actor):
    from towr.domain.pc_giant_models import giant_selected_profile
    giant=giant_selected_profile(state,actor)
    if giant is not None:return giant
    from towr.domain.pc_companion_natural_attack_models import companion_natural_attack_profile
    own=companion_natural_attack_profile(state,actor)
    if own is not None:return own
    from towr.domain.pc_summoned_attack_models import pc_wolf_combat_source
    wolf=pc_wolf_combat_source(state,actor)
    if wolf is not None:
        from towr.domain.pc_summoned_attack_models import summoned_wolf_attack_profile
        turn=state.round_state.active_turn
        grant=(getattr(turn.action_slots[-1],'pin_and_tear',None)
            if turn is not None and turn.actor_id==actor and turn.action_slots else None)
        selected=(wolf.abilities.claws_attack_id if grant is not None
            else wolf.abilities.jaws_attack_id if current_pc_charge(state,actor) is not None
            else wolf.abilities.claws_attack_id)
        return summoned_wolf_attack_profile(wolf,selected)
    enemy = state.enemy(actor)
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.pc_monstrosity_attack_models import selected_natural_primary, monster_attack_enabled
    natural = selected_natural_primary(state,actor)
    if natural is not None:return natural
    if pc_npc_creature_source(state,actor) is not None:
        from towr.domain.pc_npc_weapon_inventory import npc_selected_weapon_profile
        actual=npc_selected_weapon_profile(state,actor)
        if actual is not None:return actual
    turn = state.round_state.active_turn
    crown = (turn.action_slots[-1].crown_of_antlers if turn is not None and turn.actor_id==actor
        and turn.action_slots else None)
    selected = crown.attack_id if crown is not None else selected_pc_npc_net_attack(state,actor)
    available = tuple(profile for profile in enemy.definition.attacks if monster_attack_enabled(state,actor,profile))
    return next((profile for profile in available if profile.id==selected),
        available[0] if available else enemy.definition.attacks[0])


def pc_protection_skill(member,attack_skill,choice=None):
    if attack_skill is Skill.BRAWN:
        return Skill.ENDURANCE
    if attack_skill in (Skill.SHOOTING,Skill.THROWING) and choice is not None:
        return choice
    if attack_skill in (Skill.SHOOTING,Skill.THROWING):
        return Skill.DEFENCE if pc_has_working_shield(member) else Skill.ATHLETICS
    from towr.domain.pc_weapon_inventory import pc_protection_weapon_use
    return Skill.DEFENCE if pc_protection_weapon_use(member,Skill.DEFENCE,attack_skill) is not None else Skill.ATHLETICS


def build_pc_melee_attack(state: PcMeleeState, *, weapon_intent=None) -> tuple[AttackActionExecutionRequest, ProtectionPreparationRequest]:
    from towr.domain.pc_actor_models import pc_companion
    turn=state.round_state.active_turn
    if turn is not None and pc_companion(state,turn.actor_id) is not None:
        from towr.domain.pc_companion_natural_attack_models import build_companion_natural_attack
        intent=build_pc_attack_weapon_intent(state) if weapon_intent is None else weapon_intent
        return build_companion_natural_attack(state,intent)
    if expected_pc_npc_approach(state) is not None:
        raise ValueError('NPC must approach before its actual Melee Attack')
    if (current_warped_form(state) is not None or expected_pc_warped_form_activation(state) is not None
            or expected_drunken_rampage(state) is not None):
        raise ValueError('Warped Form end phase must finish before another Attack preparation')
    if expected_pc_npc_blood_rage(state) is not None:
        raise ValueError('Attack must follow its selected Blood Rage proof')
    if expected_wild_attack(state) is not None:
        raise ValueError('selected Wild Attack must pay Staggered before its Melee Test')
    if expected_pc_npc_net_draw(state) is not None:
        raise ValueError('Attack must follow its actual carried weapon draw')
    if expected_pc_shield_release(state) is not None:
        raise ValueError('Attack must follow its actual weapon-first shield release')
    turn = state.round_state.active_turn
    actor = turn.actor_id
    intent = build_pc_attack_weapon_intent(state) if weapon_intent is None else weapon_intent
    if type(intent) is not PcAttackWeaponIntent or intent.actor_id != actor:
        raise ValueError('Attack requires its exact actor-owned weapon intent')
    target = intent.target_id
    # Preparation can precede reservation; actual execution still requires a slot.
    charge=current_pc_charge(state,actor)
    from towr.domain.pc_stand_and_shoot_models import stand_and_shoot_charge_reaction
    from towr.domain.pc_detachment_models import detachment_charge_reaction
    charge_reaction = None if charge is None else (detachment_charge_reaction(state,charge) or stand_and_shoot_charge_reaction(state,charge))
    slot_index = len(turn.action_slots) or 1
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    mount_defender=pc_attached_monstrosity(state,target)
    if intent.mount_attack:
        build_pc_mounted_attack_intent(state,actor,target,mount_weapon=intent.mount_weapon)
        action_id=pc_melee_action_id(state,actor)+(f':attack{slot_index}' if slot_index>1 else '')
        kernel,protection=prepare_pc_mounted_attack(state,actor,target,action_id,is_charge=charge is not None,
            weapon_intent=intent,mount_weapon=intent.mount_weapon)
        from towr.domain.pc_actor_models import pc_companion
        from towr.domain.pc_companion_models import mount_companion_actor_id
        return AttackActionExecutionRequest(action_id+':execute',state.round_state,actor,target,slot_index,
            kernel,charge_movement=charge,mount_defender=mount_defender,charge_reaction=charge_reaction,
            mount_attacker=pc_companion(state,mount_companion_actor_id(actor))),protection
    crown = turn.action_slots[-1].crown_of_antlers if turn.action_slots else None
    action_id = pc_melee_action_id(state, actor) + (f':attack{slot_index}' if slot_index > 1 else '')
    kernel,protection=prepare_pc_weapon_kernel(state,intent,action_id,charge=charge,crown=crown)
    from towr.domain.pc_bestigor_models import pending_blood_rage
    request = AttackActionExecutionRequest(action_id + ':execute',state.round_state,actor,target,slot_index,kernel,
        charge_movement=charge, charge_reaction=charge_reaction,mount_defender=mount_defender,
        charge_rage=None if charge is None else pending_blood_rage(state))
    if actor in state.source.pc_activation_order and intent.attack_skill is Skill.SHOOTING:
        preparation = prepare_pc_ranged_shot(state,request)
        if pc_conditioned_ranged_attack(state,actor,preparation)!=request:
            raise ValueError('PC ranged preparation changed its complete canonical profile')
    elif actor in pc_npc_actor_ids(state) and intent.attack_skill is Skill.SHOOTING:
        from towr.domain.pc_npc_ranged_models import pc_conditioned_npc_ranged_attack
        preparation = prepare_pc_npc_ranged_shot(state,request)
        # Let K1 derive the printed Damage/Aim/range/nearby/Wound traits from
        # their complete source. The Protection source must witness precisely
        # the resulting Attack too; re-preparation then checks single use.
        request = pc_conditioned_npc_ranged_attack(state,actor,preparation)
        protection = replace(protection,attack=replace(request.kernel_request.attack,
            defender_test=None))
        if pc_conditioned_npc_ranged_attack(state,actor,
                prepare_pc_npc_ranged_shot(state,request)) != request:
            raise ValueError('NPC ranged preparation changed its full canonical printed profile')
    return request, protection

def prepare_pc_weapon_kernel(state: PcMeleeState,weapon_intent,action_id: str,*,charge=None,crown=None,series_charge=None,reaction_charge=None):
    """Prepare a real physical strike without reserving/executing any action.

    Ordinary Attack supplies its actual action/Charge source. An immediate
    Talent strike supplies its own identifier and explicit physical implements.
    No clock or inventory is changed by this preparation.
    """
    if type(weapon_intent) is not PcAttackWeaponIntent:
        raise TypeError('physical strike requires its exact committed weapon intent')
    intent=weapon_intent
    replace(intent)
    actor,target=intent.actor_id,intent.target_id
    if intent.vehicle_ram is not None:
        from towr.domain.pc_vehicle_models import prepare_vehicle_ram_kernel
        return prepare_vehicle_ram_kernel(state,intent,action_id,charge)
    if intent.vehicle_animal is not None:
        from towr.domain.pc_vehicle_traction_models import prepare_vehicle_animal_kernel
        return prepare_vehicle_animal_kernel(state,intent,action_id,charge)
    from towr.domain.pc_summoned_attack_models import pc_wolf_combat_source
    wolf=pc_wolf_combat_source(state,actor)
    from towr.domain.pc_hammerhand_models import selected_hammerhand_effect,hammerhand_impact
    if intent.hammerhand_effect!=selected_hammerhand_effect(state,actor,intent.attack_use,
            brawn_effect=intent.brawn_effect):
        raise ValueError('physical strike changed its actual active Hammerhand source')
    if type(action_id) is not str or not action_id.strip() or intent.action_id!=action_id:
        raise ValueError('physical strike changed its committed action identifier')
    if intent.mount_attack:
        raise ValueError('natural mount strikes use their own preparation')
    if charge is not None and charge!=current_pc_charge(state,actor):
        raise ValueError('physical strike cannot inherit a completed or foreign Charge')
    if reaction_charge is not None:
        from towr.domain.pc_detachment_models import DetachmentPermission
        if (type(reaction_charge) is not DetachmentPermission or not reaction_charge.charge
                or reaction_charge.actor_id != actor or reaction_charge.trigger.target_id != target
                or reaction_charge.skill is not Skill.MELEE or intent.attack_skill is not Skill.MELEE
                or charge is not None or series_charge is not None or crown is not None):
            raise ValueError('reaction Charge requires its actual Detachment permission and melee target')
    charging = charge is not None or reaction_charge is not None
    from towr.domain.pc_magic_weapon_models import actor_inventory
    for use,owner in ((intent.attack_use,actor),(intent.protection_use,target)):
        if use is not None and use.inventory!=actor_inventory(state,owner):
            raise ValueError('physical strike changed its actual Attack/Protection inventory')
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    visibility=scene_attack_visibility(state,actor,target,intent.attack_skill)
    if visibility.column_blocks_attack:
        raise ValueError('Crystal Column blocks the selected Attack without an actual known ranged target')
    from towr.domain.pc_night_dweller_models import night_dweller_attack_effect, night_dweller_attack_test
    night_dweller=night_dweller_attack_effect(state,actor,target,visible=visibility.visible)
    from towr.domain.pc_glamourweave_models import committed_glamour_target
    glamour_lost_sight = (intent.attack_use is not None and intent.attack_use.kind.value=='dragon_bow'
        and not visibility.visible and committed_glamour_target(state,actor,target))
    if (intent.attack_use is not None and intent.attack_use.kind.value=='dragon_bow'
            and not visibility.visible and not glamour_lost_sight):
        raise ValueError('Dragon Bow requires an actually visible target')
    pc_attacks = actor in state.source.pc_activation_order
    target_is_pc = target in state.source.pc_activation_order
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_actor_side
    same_side = pc_actor_side(state, actor) is pc_actor_side(state, target)
    if same_side:
        from towr.domain.pc_beast_command_models import pc_beast_attack_command
        if pc_beast_attack_command(state,actor,target) is None:
            raise ValueError('physical Attack requires opposing sides or its actual commanded target')
    from towr.domain.pc_monstrosity_attack_models import natural_target_available, natural_attack_source
    actual_range_ok=(natural_target_available(state,actor,target,intent.natural_attack)
        if intent.natural_attack is not None else
        pc_battlefield_attack_available(state,actor,target,
            weapon=None if intent.attack_use is None else intent.attack_use.kind))
    if ((state.battlefield is not None or intent.attack_skill is Skill.THROWING or intent.natural_attack is not None)
            and not actual_range_ok):
        raise ValueError('Attack target is outside the actual battlefield weapon Range')
    modifiers = []
    if (series_charge is not None or reaction_charge is not None) and intent.attack_skill is Skill.MELEE:
        from towr.domain.pc_battlefield_manoeuvre_models import CHARGE_MELEE_BONUS_RULE_ID
        modifiers.append(DiceModifier(CHARGE_MELEE_BONUS_RULE_ID,1))
    elif charge is not None:
        modifiers.extend(pc_charge_attack_modifiers(state,actor,target))
    damage_modifiers = ()
    wound_dice_modifiers = ()
    additional_profile_wounds = ()
    from towr.domain.pc_swarm_models import actor_swarm_spreads
    swarm_attacker=actor_swarm_spreads(state,actor)
    outnumbering=(state.source.facts.outnumbering_bonus_approved or
        swarm_attacker and intent.attack_skill is Skill.MELEE) and pc_battlefield_allows_outnumbering(
            state,actor,target_id=target)
    if outnumbering:
        modifiers.append(DiceModifier('RULE-COMBAT-007:outnumbering',1) if pc_attacks else
            pc_npc_outnumbering_modifier(state.enemy(actor).definition))
    if pc_attacks:
        pc = pc_effective_definition(state, actor)
        from towr.domain.pc_weapon_inventory import pc_weapon_target_modifiers
        weapon_use=intent.attack_use
        if weapon_use is None:
            raise ValueError("Attack requires actual held weapons and usable hands")
        weapon = weapon_use.kind
        member = state.participant(actor)
        target_snapshot = None if target_is_pc else pc_actor_npc_snapshot(state, target)
        target_body=state.participant(target).injury if target_is_pc else target_snapshot.state.injury
        shooting = intent.attack_skill is Skill.SHOOTING
        throwing = intent.attack_skill is Skill.THROWING
        if shooting or throwing:
            modifiers = []
        if shooting:
            modifiers.extend(pc_repeater_attack_modifiers(state, actor))
            modifiers.extend(pc_ranged_profile_modifiers(state, actor, target))
            if target_body.conditions.has(Condition.PRONE):
                modifiers.append(DiceModifier('RULE-HEALTH-008:prone-shooting',-1))
        if (not shooting and not throwing and target_body.conditions.has(Condition.PRONE)
                and (target_is_pc or pc_npc_allows_enemy_higher_ground(target_snapshot.definition))):
            modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground', 1))
        modifiers.extend(pc_weapon_target_modifiers(weapon_use,target_body.conditions,
            target_mounted=pc_is_mounted(state,target)))
        if shooting or throwing:
            modifiers.extend(pc_aim_attack_modifiers(state,actor,target))
        attacker = _pc_test(state, actor, action_id + ':attack', intent.attack_skill, tuple(modifiers),weapon_use=weapon_use,attack=True,focus_actor_id=target)
        from towr.domain.pc_npc_help_models import build_pc_npc_attack_help
        attacker,_ = build_pc_npc_attack_help(state,actor,attacker,skill=intent.attack_skill)
        from towr.domain.pc_help_models import build_pc_test_help
        attacker,_ = build_pc_test_help(state,actor,intent.attack_skill,attacker)
        skill=intent.protection_skill
        if skill is None:
            defender = None
        elif intent.snake_charmer is not None:
            from towr.domain.pc_distraction_talent_models import snake_charmer_alternative
            defender = snake_charmer_alternative(state,intent.snake_charmer,action_id+':protection')
        elif target_is_pc:
            defender=_pc_test(state,target,action_id+':protection',skill,
                oppose_attack=True,incoming_attack_skill=intent.attack_skill,weapon_use=intent.protection_use,focus_actor_id=actor)
            if defender is not None:defender,_=build_pc_test_help(state,target,skill,defender)
        else:
            from towr.domain.pc_generated_equipment import npc_protection_test
            protection_profile,defender = npc_protection_test(state,target,actor,
                action_id+':protection',intent.npc_protection,attack_skill=intent.attack_skill,
                weapon_use=intent.protection_use)
            skill=protection_profile.skill
        from towr.domain.pc_melee_models import PcTwoHandedGrip
        damage = (None if weapon in (PcMeleeWeapon.UNARMED,PcMeleeWeapon.WEIGHTED_NET,
            PcMeleeWeapon.ROCK,PcMeleeWeapon.OIL_FLASK,PcMeleeWeapon.BLASTING_CHARGE) else pc_weapon_damage(weapon, pc.strength,
            two_handed=weapon_use.primary is not None and weapon_use.primary.grip is WeaponGrip.BOTH))
        resilience = pc_shield_resilience(state,target) if target_is_pc else target_snapshot.state.current_resilience
        from towr.domain.weapon_effect_preparation import weapon_damage_preparation
        damage_modifiers = weapon_damage_preparation(weapon_use,pc.strength,resilience).modifiers
        attacker_conditions = member.injury.conditions
        target_injury = (pc_after_test(state,target,critical_for_hand(state.participant(target),
            weapon_use_hand(intent.protection_use))) if target_is_pc
            and defender is not None and not target_body.conditions.has(Condition.DEFENCELESS) else target_body)
        if target_is_pc:
            from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
            wound_dice_modifiers=actor_wound_dice_modifiers(state,target,state.source.participant(target).talents)
        target_armed = bool(intent.protection_use is not None and intent.protection_use.item_ids) if target_is_pc else target_snapshot.state.wields_weapon
    else:
        enemy = state.enemy(actor)
        profile = pc_selected_npc_attack_profile(state,actor)
        if intent.natural_attack is not None:
            if intent.natural_attack not in enemy.definition.attacks:
                raise ValueError('natural immediate profile differs from the actual creature source')
            profile=intent.natural_attack
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        from towr.domain.faith_summon_models import SummonedNpcSource
        creature=None if type(wolf) is SummonedNpcSource else pc_npc_creature_source(state,actor)
        npc_strength=(creature.characteristics.strength if type(creature) is FullCreatureSource else
            getattr(creature,'strength',None))
        from towr.domain.pc_npc_potion_models import npc_potion_bonus,npc_enhanced_profile
        if npc_strength is not None:
            npc_strength += npc_potion_bonus(state,actor,'strength')
        if creature is not None and intent.attack_use is not None:
            from towr.domain.generated_npc_models import generated_unarmed_attack_profile
            from towr.domain.pc_npc_weapon_inventory import npc_unit_attack_profile
            use=intent.attack_use
            profile=(generated_unarmed_attack_profile(creature) if use.primary is None
                else npc_unit_attack_profile(state,actor,use.primary,use.primary.grip))
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_crown_models import crown_of_antlers_source
        if crown is not None and (not crown_of_antlers_source(enemy.definition) and enemy.definition.id!='pc-book-npc:great_stag'
                or profile.id!='trample' or target!=crown.target_id
                or not pc_actor_injury(state,target).conditions.has(Condition.PRONE)
                or injury_is_defeated(pc_actor_injury(state,target))):
            raise ValueError('Trample requires the granted same living Prone target')
        member = state.participant(target) if target_is_pc else None
        target_snapshot = None if target_is_pc else pc_actor_npc_snapshot(state, target)
        target_body = member.injury if target_is_pc else target_snapshot.state.injury
        if profile.skill in (Skill.THROWING,Skill.SHOOTING):
            modifiers = []  # Ranged attacks receive no Melee/Brawn outnumbering.
        if target_body.conditions.has(Condition.PRONE):
            if profile.skill is Skill.SHOOTING:
                modifiers.append(DiceModifier('RULE-HEALTH-008:prone-shooting', -1))
            elif profile.skill is not Skill.THROWING and (target_is_pc or pc_npc_allows_enemy_higher_ground(target_snapshot.definition)):
                modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground', 1))
        from towr.domain.injury_models import injury_wound_count
        modifiers.extend(pc_npc_attack_modifiers(enemy.definition,enemy.state.injury.conditions,
            target_conditions=target_body.conditions,attacker_wounds=injury_wound_count(enemy.state.injury),skill=profile.skill))
        from towr.domain.pc_generated_equipment import generated_attack_modifiers,generated_damage_modifiers
        npc_use=intent.attack_use
        if creature is not None and npc_use is None and intent.natural_attack is None and (type(creature) is not FullCreatureSource or profile.hands is not None):
            raise ValueError('generated NPC Attack requires its actual held physical implements')
        if intent.natural_attack is None:modifiers.extend(generated_attack_modifiers(enemy.definition,enemy.state.injury.conditions,
            target_body.conditions,target_mounted=pc_is_mounted(state,target),weapon_use=npc_use,
            actor_mounted=pc_is_mounted(state,actor),charging=charging,creature_source=creature))
        if profile.skill is Skill.SHOOTING:
            from towr.domain.pc_npc_ranged_models import pc_npc_ranged_profile_modifiers
            modifiers.extend(pc_npc_ranged_profile_modifiers(state,actor,target))
        if profile.skill in (Skill.SHOOTING, Skill.THROWING):
            from towr.domain.pc_npc_aim_models import npc_aim_attack_modifiers
            modifiers.extend(npc_aim_attack_modifiers(state,actor,target))
        if profile.skill is Skill.MELEE:
            modifiers.extend(pc_npc_grudge_melee_modifiers(state,actor,target))
            from towr.domain.pc_greenskin_magic_models import greenskin_attack_modifiers
            modifiers.extend(greenskin_attack_modifiers(state,actor,profile.skill))
            from towr.domain.pc_hatred_models import pc_hatred_melee_modifiers
            modifiers.extend(pc_hatred_melee_modifiers(state,actor,target,profile.skill))
        modifiers.extend(pc_npc_distraction_test_modifiers(state,actor,target))
        if enemy.state.injury.conditions.has(Condition.DRAINED):
            modifiers = [m for m in modifiers if m.amount <= 0]
        from towr.domain.pc_bestigor_models import foe_render_quality
        attacker = TestRequest(action_id + ':attack', npc_enhanced_profile(state,actor,profile.skill,profile.test_profile),
            (*modifiers,*pc_ongoing_test_modifiers(state,actor,profile.skill)[0]),
            (*pc_bestigor_attack_quality(state, actor),*foe_render_quality(state,actor,profile.skill),
                *pc_ongoing_test_modifiers(state,actor,profile.skill)[1]))
        from towr.domain.pc_npc_help_models import build_pc_npc_attack_help
        from towr.domain.pc_armour_models import actor_armour_quality_modifiers
        attacker=replace(attacker,quality_modifiers=(*attacker.quality_modifiers,
            *actor_armour_quality_modifiers(state,actor,charge_attack=charging)))
        from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
        _,body_qualities=npc_champion_test_modifiers(state,actor,profile.skill,attack=True)
        attacker=replace(attacker,quality_modifiers=tuple(dict.fromkeys((*attacker.quality_modifiers,*body_qualities))))
        attacker,_ = build_pc_npc_attack_help(state,actor,attacker,skill=profile.skill)
        from towr.domain.pc_help_models import build_pc_test_help
        attacker,_=build_pc_test_help(state,actor,profile.skill,attacker)
        skill = intent.protection_skill
        if skill is None:
            defender = None
        elif intent.snake_charmer is not None:
            from towr.domain.pc_distraction_talent_models import snake_charmer_alternative
            defender = snake_charmer_alternative(state,intent.snake_charmer,action_id+':protection')
        elif target_is_pc:
            defender = _pc_test(state, target, action_id + ':protection', skill,
                oppose_attack=True,incoming_attack_skill=profile.skill,weapon_use=intent.protection_use,focus_actor_id=actor)
        else:
            from towr.domain.pc_generated_equipment import npc_protection_test
            protection_profile, defender = npc_protection_test(state, target, actor, action_id+':protection',
                intent.npc_protection, attack_skill=profile.skill, weapon_use=intent.protection_use)
            skill = protection_profile.skill
        if defender is not None and target_is_pc:
            from towr.domain.pc_help_models import build_pc_test_help
            defender,_ = build_pc_test_help(state,target,skill,defender)
        if creature is not None and profile.skill is Skill.SHOOTING:
            from towr.domain.pc_generated_ranged_advice import npc_repeater_bonus
            from towr.domain.ranged_weapon_profiles import ranged_weapon_reload_profile,RangedWeaponId
            if npc_repeater_bonus(state,actor,attacker,
                    None if target_body.conditions.has(Condition.DEFENCELESS) else defender,target,
                    defender_skill=skill):
                bonus=ranged_weapon_reload_profile(RangedWeaponId(
                    npc_use.primary.kind.value)).optional_bonus_modifier()
                attacker=replace(attacker,dice_modifiers=(*attacker.dice_modifiers,bonus))
        resilience = pc_shield_resilience(state,target) if target_is_pc else target_snapshot.state.current_resilience
        damage_modifiers = (pc_npc_damage_modifiers(enemy.definition)
            + (() if intent.natural_attack is not None else generated_damage_modifiers(enemy.definition,resilience,weapon_use=npc_use,creature_source=creature)))
        from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
        from towr.domain.pc_npc_command_models import pass_sentence_wound_modifiers
        from towr.domain.pc_giant_models import giant_headbutt_modifiers
        devour_modifiers=(*pc_npc_wound_dice_modifiers(enemy.definition,target_body),
            *giant_headbutt_modifiers(profile),
            *pass_sentence_wound_modifiers(state,actor))
        if target_is_pc:
            wound_dice_modifiers=(*devour_modifiers,*actor_wound_dice_modifiers(state,target,state.source.participant(target).talents))
        elif target_snapshot.definition.injury_policy is TargetInjuryPolicy.CHAMPION:
            wound_dice_modifiers=devour_modifiers
        elif target_snapshot.definition.injury_policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
            from towr.domain.injury_models import AdditionalProfileWound
            additional_profile_wounds=tuple(AdditionalProfileWound(m.rule_id,m.amount) for m in devour_modifiers)
        attacker_conditions = enemy.state.injury.conditions
        target_injury = (target_body if not target_is_pc or defender is None or target_body.conditions.has(Condition.DEFENCELESS)
            else pc_after_test(state, target,critical_for_hand(member,weapon_use_hand(intent.protection_use))))
        damage=profile.damage
        natural_source = natural_attack_source(state,actor,intent.natural_attack)
        if natural_source is not None and npc_strength is not None and damage is not None:
            damage = replace(damage,base=npc_strength+natural_source.damage_modifier)
        from towr.domain.pc_weapon_inventory import pc_protection_weapon_use
        defence_use=pc_protection_weapon_use(member,Skill.DEFENCE,Skill.MELEE) if target_is_pc else None
        target_armed = (defence_use is not None and bool(defence_use.item_ids)) if target_is_pc else target_snapshot.state.wields_weapon
    if pc_attacks and shooting:
        from towr.domain.ranged_weapon_profiles import RangedWeaponId, ranged_weapon_combat_profile
        ignores_armour = ranged_weapon_combat_profile(RangedWeaponId(weapon.value)).ignores_armour
    else:
        ignores_armour = False if pc_attacks else profile.ignores_armour
    from towr.domain.attack_models import ConditionImpactSpec
    from towr.domain.pc_oath_models import oath_allows_attack
    if not oath_allows_attack(state, actor, intent.attack_skill if pc_attacks else profile.skill,
            weapon_use=weapon_use if pc_attacks else npc_use):
        raise ValueError('automatic Attack cannot skip the actual GM-confirmed oath restriction')
    from towr.domain.pc_npc_net_policy_models import NET_RULE_ID
    from towr.domain.weapon_impact_preparation import UNARMED_IMPACT_RULE_ID
    if is_npc_champion(state,target):
        from towr.domain.talent_actor_models import actor_acquired_talents
        from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
        wound_dice_modifiers=(*wound_dice_modifiers,
            *actor_wound_dice_modifiers(state,target,actor_acquired_talents(state,target)))
    if defender is not None and is_npc_champion(state,target) and not target_injury.conditions.has(Condition.DEFENCELESS):
        from towr.domain.pc_npc_champion_models import npc_champion_body,npc_champion_after_test
        target_injury=npc_champion_after_test(state,target,
            critical_for_hand(npc_champion_body(state,target),weapon_use_hand(intent.protection_use)))
    actual_use = weapon_use if pc_attacks else npc_use
    if actual_use is not None:
        from towr.domain.weapon_impact_preparation import prepare_weapon_impact
        from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
        preparation=prepare_weapon_impact(actual_use,pc.strength if pc_attacks else npc_strength,
            resilience,actor_mounted=pc_is_mounted(state,actor),charging=charging,
            dragon_fire=intent.dragon_fire,enchanted_item_ids=pc_prayer_enchanted_item_ids(state,actual_use))
        impact=preparation.impact_spec
        modifiers_for_wounds=preparation.wound_dice_modifiers
        if target_is_pc or target_snapshot.definition.injury_policy is TargetInjuryPolicy.CHAMPION:
            wound_dice_modifiers=(*wound_dice_modifiers,*modifiers_for_wounds)
        elif target_snapshot.definition.injury_policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
            from towr.domain.injury_models import AdditionalProfileWound
            additional_profile_wounds=(*additional_profile_wounds,*(AdditionalProfileWound(m.rule_id,m.amount) for m in modifiers_for_wounds))
    else:
        from towr.domain.gullet_models import GulletImpactSpec,GIANT_DEVOUR_RULE_ID,SWALLOW_WHOLE_RULE_ID
        from towr.domain.giant_models import GiantThrowImpactSpec
        from towr.domain.ogre_models import OGRE_THROW_RULE_ID
        from towr.domain.pc_gullet_models import edible_target
        if not pc_attacks and profile.gullet_impact:
            if not edible_target(state,actor,target):
                raise ValueError('Swallow Whole needs its actual edible Close target')
            impact=GulletImpactSpec(actor,GIANT_DEVOUR_RULE_ID if profile.source_rule_id==GIANT_DEVOUR_RULE_ID else SWALLOW_WHOLE_RULE_ID)
            wound_dice_modifiers=()
            additional_profile_wounds=()
        elif not pc_attacks and profile.giant_throw_impact:
            impact=GiantThrowImpactSpec(actor)
        elif not pc_attacks and natural_source is not None and natural_source.rough_shove and target_injury.conditions.has(Condition.STAGGERED):
            impact=GiantThrowImpactSpec(actor,OGRE_THROW_RULE_ID)
        else:
            impact=(profile.condition_impact if not pc_attacks and profile.condition_impact is not None
                else profile.hazard_impact if not pc_attacks and profile.hazard_impact is not None
                else DamageImpactSpec(damage,resilience,ignores_armour=ignores_armour,damage_modifiers=damage_modifiers))
    from towr.domain.gullet_models import GULLET_INTERNAL_RULE_ID
    from towr.domain.pc_gullet_models import gullet_ignore_armour,gullet_inward_attack,gullet_attack_quality
    from towr.domain.brawn_impact_models import BrawnAttackEffect,prepare_brawn_displacement_impact
    if intent.brawn_effect is not BrawnAttackEffect.STAGGER:
        impact=prepare_brawn_displacement_impact(actual_use,intent.brawn_effect)
    elif intent.hammerhand_effect is not None:
        strength=(pc.strength if pc_attacks else npc_strength)
        impact=hammerhand_impact(intent.hammerhand_effect,actor,actual_use,strength,resilience)
    ammunition_effects = ()
    if isinstance(impact,DamageImpactSpec):
        from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
        impact=pc_faith_weapon_impact(state,actual_use,target,impact)
        from towr.domain.pc_rust_models import rust_weapon_impact
        impact=rust_weapon_impact(state,actual_use,impact)
        from towr.domain.pc_ignite_missiles_models import prepare_ignited_shot
        impact,ammunition_effects=prepare_ignited_shot(state,actual_use,impact,target,dragon_fire=intent.dragon_fire)
    if intent.hail_arrow is not None:
        from towr.domain.pc_hail_arrow_models import hail_primary_impact
        from towr.domain.talent_actor_models import actor_acquired_talents
        from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
        impact=hail_primary_impact(impact)
        wound_dice_modifiers=actor_wound_dice_modifiers(state,target,actor_acquired_talents(state,target))
    from towr.domain.pc_magic_weapon_models import magic_weapon_attack_test
    from towr.domain.pc_daemonologist_magic_models import daemon_vessel_attack_quality
    attacker=replace(attacker,quality_modifiers=(*attacker.quality_modifiers,*daemon_vessel_attack_quality(state,actor,intent.attack_skill)))
    attacker=replace(attacker,dice_modifiers=(*attacker.dice_modifiers,*visibility.modifiers))
    attacker=night_dweller_attack_test(attacker,night_dweller,attacker_conditions)
    if not visibility.visible and intent.attack_skill in (Skill.SHOOTING,Skill.THROWING):
        from towr.domain.pc_scene_feature_models import unseen_attack_quality
        attacker=replace(attacker,quality_modifiers=tuple(dict.fromkeys((*attacker.quality_modifiers,
            unseen_attack_quality(visibility)))))
    from towr.domain.pc_gauntlet_models import gauntlet_attack_test,active_gauntlet_duels
    affected=()
    if actual_use is not None and active_gauntlet_duels(state):
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.pc_weapon_area_models import weapon_area_target_ids
        if intent.hail_arrow is not None:
            from towr.domain.pc_hail_arrow_models import hail_zone_victims
            affected=hail_zone_victims(state,target)
        elif actual_use.kind in (WeaponKind.OIL_FLASK,WeaponKind.BLASTING_CHARGE):
            affected=weapon_area_target_ids(state,actual_use.kind,target,origin=actor)
            if actual_use.kind is WeaponKind.BLASTING_CHARGE:
                affected=(*affected,*weapon_area_target_ids(state,actual_use.kind,actor,hit=False,origin=actor))
        elif actual_use.kind is WeaponKind.BLUNDERBUSS:
            if state.battlefield is not None:
                from towr.domain.pc_battlefield_models import battlefield_nearby
                from towr.domain.pc_bilocation_combat import physical_spell_targets
                from towr.domain.pc_actor_models import pc_active_actor_ids
                affected=battlefield_nearby(state.battlefield,target,physical_spell_targets(state,pc_active_actor_ids(state),origin=actor,reachable=True))
            elif state.source.blunderbuss_nearby is not None:
                affected=state.source.blunderbuss_nearby.target_priority
    attacker=gauntlet_attack_test(state,actor,target,attacker,affected_target_ids=affected)
    attacker=magic_weapon_attack_test(intent,attacker)
    if glamour_lost_sight:
        from towr.domain.talisman_models import GLAMOURWEAVE_RULE_ID
        attacker=replace(attacker,automatic_failure_rule_id=GLAMOURWEAVE_RULE_ID, luckstone=None)
    from towr.domain.pc_ulric_favour_models import pc_ulric_attack_test
    actual_skill=intent.attack_skill if pc_attacks else profile.skill
    if actual_skill is Skill.MELEE:
        from towr.domain.pc_necromancy_models import vanhel_melee_test
        attacker=vanhel_melee_test(state,actor,attacker)
        from towr.domain.pc_my_will_be_done_models import my_will_melee_test
        attacker=my_will_melee_test(state,actor,attacker)
    from towr.domain.pc_npc_command_models import offensive_command_test
    attacker=offensive_command_test(state,actor,attacker,actual_skill,charging=charging or series_charge is not None)
    from towr.domain.pc_battle_howl_models import battle_howl_quality
    attacker=battle_howl_quality(state,actor,attacker,charge=charging or series_charge is not None)
    from towr.domain.pc_waaagh_models import waaagh_attack_test
    attacker=waaagh_attack_test(state,actor,attacker,actual_skill)
    from towr.domain.pc_mount_models import mounted_boar_charge,GIANT_BOAR_RIDER_RULE_ID
    boar_charge=mounted_boar_charge(state,actor,charging=charging or series_charge is not None)
    if boar_charge:
        if actual_skill is Skill.MELEE and not attacker_conditions.has(Condition.DRAINED):
            attacker=replace(attacker,dice_modifiers=(*attacker.dice_modifiers,DiceModifier(GIANT_BOAR_RIDER_RULE_ID,1)))
        if type(impact) is DamageImpactSpec:
            from towr.domain.attack_models import DamageModifier
            impact=replace(impact,damage_modifiers=(*impact.damage_modifiers,DamageModifier(GIANT_BOAR_RIDER_RULE_ID,1)))
    if not pc_attacks and natural_source is not None and natural_source.charge_bonus and (charging or series_charge is not None):
        from towr.domain.npc_natural_combat_models import NATURAL_CHARGE_RULE_ID
        if not attacker_conditions.has(Condition.DRAINED):
            attacker=replace(attacker,dice_modifiers=(*attacker.dice_modifiers,DiceModifier(NATURAL_CHARGE_RULE_ID,1)))
        if type(impact) is DamageImpactSpec:
            from towr.domain.attack_models import DamageModifier
            impact=replace(impact,damage_modifiers=(*impact.damage_modifiers,DamageModifier(NATURAL_CHARGE_RULE_ID,1)))
    if not intent.mount_attack:
        attacker=pc_ulric_attack_test(state,actual_use,attacker,
            actor_id=actor if actual_skill is Skill.MELEE else None)
    from towr.domain.pc_oath_models import filter_honour_test
    from towr.domain.pc_distraction_talent_models import taunter_attack_test
    attacker=filter_honour_test(taunter_attack_test(state,actor,target,attacker))
    from towr.domain.pc_crystal_ball_models import crystal_ball_attack_test
    attacker=crystal_ball_attack_test(state,actor,target,attacker)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    from towr.domain.pc_platter_models import platter_attack_test
    attacker=platter_attack_test(state,actor,target,attacker)
    from towr.domain.pc_npc_psychology_models import npc_psychology_attack_test
    attacker=npc_psychology_attack_test(state,target,attacker)
    from towr.domain.pc_professional_pride_models import weapon_pride_test
    if not intent.mount_attack:attacker=weapon_pride_test(state,actor,attacker,intent.attack_use)
    attacker=prepare_luckstone_test(state,actor,attacker)
    if defender is not None:
        defender=prepare_luckstone_test(state,target,defender)
    impact=gullet_ignore_armour(state,actor,target,impact)
    inward=gullet_inward_attack(state,actor,target)
    if inward:
        attacker=gullet_attack_quality(state,actor,target,attacker)
        defender=None
        skill=None
    weapon_effects=(() if actual_use is None else preparation.secondary_effects)
    from towr.domain.attack_models import ProneBeforeGiveGroundSpec
    from towr.domain.ogre_models import OGRE_THROW_RULE_ID
    from towr.domain.giant_models import GiantThrowImpactSpec
    ogre_effects=(ProneBeforeGiveGroundSpec(OGRE_THROW_RULE_ID),) if type(impact) is GiantThrowImpactSpec and impact.rule_id==OGRE_THROW_RULE_ID else ()
    from towr.domain.pc_crown_models import crown_of_antlers_source,MIGHTY_ANTLERS_CHARGE_RULE_ID
    antler_effects=(ProneBeforeGiveGroundSpec(MIGHTY_ANTLERS_CHARGE_RULE_ID),) if (
        not pc_attacks and not intent.mount_attack and profile.id=='mighty_antlers'
        and (charging or series_charge is not None) and crown_of_antlers_source(enemy.definition)) else ()
    from towr.domain.pc_hammer_prayer_models import pc_hammer_hit_effects
    prayer_effects=pc_hammer_hit_effects(state,actual_use)
    from towr.domain.pc_fire_spell_models import fire_immunities, flaming_sword_effects
    flaming_effects = flaming_sword_effects(state,actual_use,target) if isinstance(impact,DamageImpactSpec) else ()
    from towr.domain.pc_summoned_attack_models import summoned_wolf_secondary_effects
    summon_effects=() if wolf is None else summoned_wolf_secondary_effects(wolf,profile.id)
    from towr.domain.pc_musician_effect_models import pc_attack_tie_break
    from towr.domain.pc_frightening_models import pc_frightening_attack_effects
    from towr.domain.pc_necromancy_battlefield_models import face_of_death_effects
    from towr.domain.pc_raise_dead_models import skeleton_fearsome_effects
    from towr.domain.pc_brute_ability_models import brute_fearsome_effects
    from towr.domain.pc_nehekharan_models import nehekharan_fearsome_effects
    frightening_effects=() if intent.mount_attack or same_side else pc_frightening_attack_effects(state,actor,target,
        intent.attack_skill if pc_attacks else profile.skill)
    from towr.domain.weapon_impact_preparation import is_blast_impact, is_stagger_weapon_impact
    outcome_effects = (night_dweller,) if night_dweller is not None and (
        isinstance(impact,DamageImpactSpec) or is_stagger_weapon_impact(impact) or is_blast_impact(impact)) else ()
    from towr.domain.pc_monstrosity_models import monstrosity_miss_immunity, monstrosity_reaction_spec, mounted_reaction_source,terrifying_attack_effects
    from towr.domain.gullet_models import GulletImpactSpec
    attack = AttackRequest(action_id + ':attack-request', attacker, None,impact,
        pc_enemy_range(state,actor,target).value == 'close', attacker_conditions.has(Condition.STAGGERED),
        close_miss_stagger_immunity_rule_id=monstrosity_miss_immunity(state,actor,actual_skill),
        tie_break=pc_attack_tie_break(state,actor,target,attack_skill=intent.attack_skill,
            protection_skill=intent.protection_skill),
        secondary_effects=() if type(impact) is GulletImpactSpec else tuple(dict.fromkeys((*((NearbyTargetsStaggerSpec(BLUNDERBUSS_NEARBY_STAGGER_RULE_ID),)
            if pc_attacks and shooting and weapon is PcMeleeWeapon.BLUNDERBUSS else () if pc_attacks else profile.secondary_effects),
            *pc_mounted_attack_effects(state,actor,target,is_charge=charging,
                attack_skill=intent.attack_skill if pc_attacks else profile.skill,using_mount_attack=intent.mount_attack),
            *weapon_effects,*ogre_effects,*antler_effects,*prayer_effects,*summon_effects,*frightening_effects,*outcome_effects,
            *ammunition_effects,*flaming_effects,*face_of_death_effects(state,actor,actual_skill),
            *skeleton_fearsome_effects(state,actor,actual_skill),
            *(() if same_side else terrifying_attack_effects(state,actor)),
            *(() if same_side else brute_fearsome_effects(state,actor,target,actual_skill,mounted_attack=intent.mount_attack)),
            *(() if same_side else nehekharan_fearsome_effects(state,actor,actual_skill,mounted_attack=intent.mount_attack))))))
    from towr.domain.swarm_models import swarm_paid_attack,SwarmExterminationImpactSpec,SWARM_EXTERMINATION_RULE_ID
    extermination = (intent.hail_arrow is None and isinstance(impact,DamageImpactSpec)
        and swarm_paid_attack(state,actor,target,action_id))
    if extermination:
        attack=replace(attack,impact_spec=SwarmExterminationImpactSpec(actor,target),secondary_effects=(),tie_break=None)
        defender=None
        skill=None
    if intent.hail_arrow is not None:
        attack=replace(attack,secondary_effects=(),tie_break=None)
    if not intent.mount_attack:
        from towr.domain.talent_actor_models import actor_acquired_talents
        from towr.domain.talent_vow_models import vow_talent
        from towr.domain.talent_catalog import TalentId
        attack=replace(attack,magical_attack_talent=vow_talent(actor_acquired_talents(state,actor),TalentId.GRAIL_VOW))
    defenceless = target_injury.conditions.has(Condition.DEFENCELESS)
    from towr.domain.protection_models import halfling_stealth_permission
    from towr.domain.pc_opening_models import pc_protection_aware
    aware = pc_protection_aware(state, actor, target, skill)
    from towr.domain.pc_pit_of_despair_models import pit_burial
    burial = pit_burial(state,target)
    buried = burial is not None and not burial.monstrosity
    opposed = aware and not defenceless and not buried and intent.hail_arrow is None and not extermination and not inward
    if not intent.mount_attack:
        from towr.domain.pc_skulking_models import backstabba_impact
        attack=replace(attack,impact_spec=backstabba_impact(state,actor,actual_skill,opposed,attack.impact_spec))
    stealth_permission = (halfling_stealth_permission(state,target,target_snapshot.definition)
        if not target_is_pc and skill is Skill.STEALTH else None)
    from towr.domain.pc_hail_arrow_models import HAIL_ARROW_RULE_ID
    protection = ProtectionPreparationRequest(action_id + ':prepare-protection', target, attack,
        intent.attack_skill if pc_attacks else profile.skill,
        aware, defenceless, target_armed, pc_has_working_shield(state.participant(target)) if target_is_pc else target_snapshot.state.holds_shield,
        skill if opposed else None,(ProtectionTestOption(target,skill,defender),) if opposed else (),
        halfling_stealth_permission=stealth_permission, snake_charmer=intent.snake_charmer, buried=buried,
        unopposed_rule_id=HAIL_ARROW_RULE_ID if intent.hail_arrow is not None else SWARM_EXTERMINATION_RULE_ID if extermination else GULLET_INTERNAL_RULE_ID if inward else None)
    from towr.domain.protection_models import _expected_protection
    prepared_attack = _expected_protection(protection)[0]
    from towr.domain.pc_briarroot_models import briarroot_allows_give_ground
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    give_ground=pc_give_ground_context(state,target,actor)
    living_harm=None
    from towr.domain.injury_models import ProfileInjuryState
    if type(target_injury) is ProfileInjuryState and target_injury.defeated:
        ledger=next((row for row in state.morr_protections if row.target_id==target and not row.dead),None)
        if ledger is not None:
            from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
            living_harm=MorrProfileHarmPermission(ledger,action_id+':kernel:wound')
    from towr.domain.pc_summoned_attack_models import summoned_wolf_allows_give_ground
    from towr.domain.pc_npc_wound_models import brute_must_choose_wound
    from towr.domain.pc_mount_models import mounted_allows_give_ground
    from towr.domain.pc_trained_pet_models import dog_prevents_give_ground
    kernel = KernelAttackRequest(action_id + ':kernel',target,prepared_attack,
        TargetInjuryPolicy.PLAYER if target_is_pc else target_snapshot.definition.injury_policy, target_injury,
        not inward and give_ground.can_leave and (pc_attacks or (summoned_wolf_allows_give_ground(wolf,profile.id)
            if wolf is not None else pc_npc_allows_give_ground(enemy.definition)))
            and briarroot_allows_give_ground(state,target)
            and mounted_allows_give_ground(state,actor,actual_skill)
            and not dog_prevents_give_ground(state,actor,actual_skill)
            and (actual_use is None or not preparation.forbids_give_ground)
            and (pc_attacks or (natural_source is None or not natural_source.forbids_give_ground)),
        give_ground.given_this_round,physical_attack=True,must_choose_wound=brute_must_choose_wound(state,target),
        wound_dice_modifiers=wound_dice_modifiers,
        additional_profile_wounds=additional_profile_wounds,minion_stagger_defeat=(
            pc_npc_stagger_defeat_spec(target_snapshot.definition) if not target_is_pc and living_harm is None else None),
        first_stagger_wound=(pc_flagellant_first_stagger_spec(state,target) if not target_is_pc else None),
        living_profile_harm=living_harm,monstrosity_reaction=monstrosity_reaction_spec(state,target),
        mounted_monstrosity=mounted_reaction_source(state,target))
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    undead = pc_undead_minion_source(state, target)
    if undead is not None:
        from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec, undead_minion_effect_immunities
        kernel = replace(kernel, minion_stagger_defeat=undead_minion_stagger_defeat_spec(undead,target),
            target_effect_immunities=undead_minion_effect_immunities(undead,target))
    if intent.magic_context is not None and intent.magic_context.headsman_execution:
        from towr.domain.injury_models import FixedWoundSelection
        from towr.domain.weapon_quality_preparation import HEADSMAN_EXECUTION_RULE_ID
        kernel=replace(kernel,fixed_character_wound=FixedWoundSelection(
            WoundEntryId.DECAPITATION,27,HEADSMAN_EXECUTION_RULE_ID))
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    kernel=replace(kernel,target_effect_immunities=tuple(dict.fromkeys((*kernel.target_effect_immunities,
        *pc_undead_psychological_immunities(state,target)))))
    from towr.domain.pc_oath_models import pc_oath_wound_options
    kernel = replace(kernel,wound_negation_options=pc_oath_wound_options(state,target),
        target_effect_immunities=(*kernel.target_effect_immunities,*fire_immunities(state,target)))
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    bilocation_target = current_bilocation_target(state, target)
    if bilocation_target is not None:
        kernel = replace(kernel, bilocation_target=bilocation_target)
    from towr.domain.pc_summon_defeat_models import validate_pc_summon_defeat_source
    validate_pc_summon_defeat_source(state,actor,kernel)
    return kernel,protection



def build_pc_melee_recover(state: PcMeleeState) -> RecoverActionExecutionRequest:
    actor = state.round_state.active_turn.actor_id
    member = state.participant(actor)
    action_id = pc_melee_action_id(state, actor)
    from towr.domain.pc_bilocation_combat import active_bilocation_channel, channel_recover_target
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    if active_bilocation_channel(state) is not None:
        enemy_in_zone,valour = recover_enemy_zone_source(state,actor,member.injury.conditions,
            pc_has_close_enemy(state,actor))
        choice = RecoverStandardChoice(member.magic,
            staggered_target=channel_recover_target(state,actor,Condition.STAGGERED),
            prone_target=channel_recover_target(state,actor,Condition.PRONE))
        potion = selected_pc_potion(state)
        healing = None
        if potion is not None:
            choice=replace(choice,object_interaction=RecoverObjectInteractionFollowUp(
                action_id+':drink',actor,potion.item_id,True))
            item=next(item for item in member.potions if item.id==potion.item_id)
            if item.kind is ConsumableKind.HEALING:
                healing=HealingPotionRecoverSource(actor,item,member.injury,potion.wound_sequence)
        return RecoverActionExecutionRequest(action_id+':execute',state.round_state,actor,member.injury.conditions,
            enemy_in_zone,1,RecoverMode.STANDARD,choice,healing_potion=healing,valour=valour)
    from towr.domain.pc_ally_recover_models import pc_recover_targets
    from towr.domain.pc_weapon_inventory import pc_weapon_pickup_member
    staggered_target,prone_target = pc_recover_targets(state)
    active_item=pc_active_weapon_item_id(state,actor)
    from towr.domain.pc_briarroot_weapon_models import can_pickup_pc_weapon
    weapon_pickup = (member.weapon_hand is None and pc_preferred_weapon_hand(state,actor) is not None
        and can_pickup_pc_weapon(state,actor,active_item)
        and (member.weapon_inventory is None
            or pc_weapon_pickup_member(state,actor,pc_active_weapon_item_id(state,actor)) is not None))
    choice = RecoverStandardChoice(member.magic if member.magic is not None else WizardMagicState(),
        staggered_target=staggered_target,
        prone_target=prone_target,
        object_interaction=(RecoverObjectInteractionFollowUp(action_id + ':pickup',actor,
            pc_active_weapon_item_id(state,actor),True) if weapon_pickup else
            RecoverObjectInteractionFollowUp(action_id+':pickup-shield',actor,actor+':shield',True)
            if pc_shield_recover_hand(member, state=state) is not None else None))
    if state.source.participant(actor).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
        from towr.domain.pc_tactical_models import select_pc_tactic
        pickup=select_pc_tactic(state,actor).pickup_item_id
        if pickup is not None:
            if pc_weapon_pickup_member(state,actor,pickup) is None:
                raise ValueError('selected dropped weapon requires its actual available pickup hand')
            choice=replace(choice,object_interaction=RecoverObjectInteractionFollowUp(
                action_id+':pickup-item',actor,pickup,True))
    potion = selected_pc_potion(state)
    from towr.domain.pc_scarab_recover_models import selected_scarab_healing
    scarab=selected_scarab_healing(state)
    healing = None
    if potion is not None:
        choice = replace(choice, object_interaction=RecoverObjectInteractionFollowUp(
            action_id+':drink', actor, potion.item_id, True))
        item = next(item for item in member.potions if item.id == potion.item_id)
        if item.kind is ConsumableKind.HEALING:
            healing = HealingPotionRecoverSource(actor, item, member.injury, potion.wound_sequence)
    elif scarab is not None:
        choice=replace(choice,object_interaction=RecoverObjectInteractionFollowUp(
            action_id+':scarab-heal',actor,scarab.item_id,True))
    from towr.domain.pc_back_in_saddle_models import configure_back_in_saddle_recover
    choice = configure_back_in_saddle_recover(state, actor, action_id, choice)
    enemy_in_zone, valour = recover_enemy_zone_source(state, actor, member.injury.conditions,
        pc_has_close_enemy(state, actor) if state.battlefield is not None else bool(state.live_enemies))
    return RecoverActionExecutionRequest(action_id + ':execute',state.round_state,actor,member.injury.conditions,
        enemy_in_zone, 1,RecoverMode.STANDARD,choice,healing_potion=healing,valour=valour)


def build_pc_wound_completion(state: PcMeleeState) -> CharacterWoundLifecycleCompletionRequest:
    """Bind the explicit strategy to this actual rolled Wound and resource prefix."""
    pending = state.pending_wound
    if pending is None:
        raise ValueError('no actual PC Wound awaits its Fate decision')
    if is_npc_champion(state,state.pending_actor_id):
        from towr.domain.pc_npc_champion_models import npc_champion_wound_completion
        return npc_champion_wound_completion(state)
    member = state.participant(state.pending_actor_id)
    participant = state.source.participant(member.actor_id)
    completions = tuple(p.completion for p in state.history if isinstance(p, PcWoundCompletionProof))
    consumed = tuple(c.source_request.roll.request_id for c in completions)
    effects = completions[-1].consumed_near_miss_effect_ids if completions else ()
    near_miss = None
    strategy = participant.near_miss_policy
    from towr.domain.pc_armour_models import actor_armour_allows_near_miss
    if (participant.fate_policy is PcFatePolicy.CONFIGURED and strategy is not None
            and actor_armour_allows_near_miss(state,member.actor_id)
            and pending.near_miss_eligible
            and pending.wound_result.table_roll.total >= strategy.minimum_table_total
            and member.fate.rating > strategy.minimum_rating_to_keep):
        base_id = pending.request_id+':near-miss-burn'
        used_ids = {*member.fate.resource_event_ids, *(spend.id for spend in member.fate.spends)}
        burn_id, suffix = base_id, 0
        while burn_id in used_ids:
            suffix += 1
            burn_id = f'{base_id}:{suffix}'
        near_miss = FateNearMissBurnRequest(burn_id, member.fate,
            ConsumeWoundNegationRequest(pending.source_request.wound.id, FATE_NEAR_MISS_RULE_ID))
    return CharacterWoundLifecycleCompletionRequest(pending.request_id+':complete', pending,
        member.injury, member.daily_wounds,
        daily_registration_id=pending.request_id+':daily' if near_miss is None and pending.wound_result.wound_accepted else None,
        near_miss=near_miss, consumed_roll_ids=consumed, consumed_near_miss_effect_ids=effects)


def _decline(state: PcMeleeState, actual: PcFateDecline, actor_id: str, source_id: str, window: str):
    if not isinstance(actual,PcFateDecline):
        raise TypeError('PC Fate decision must be typed')
    replace(actual)
    member = state.source.participant(actor_id)
    if actual != PcFateDecline(actor_id,source_id,window,member.fate_policy):
        raise ValueError('Fate decline differs from the actor, window or selected source policy')


def _party_update(state: PcMeleeState, actor_id: str, **changes):
    member = state.participant(actor_id)
    sources = changes.get('hit_condition_sources',member.hit_condition_sources)
    if sources:
        changes['injury'] = retain_pc_hit_conditions(changes.get('injury',member.injury),sources)
    net_sources = changes.get('net_condition_sources',member.net_condition_sources)
    if net_sources:
        injury = changes.get('injury',member.injury)
        changes['injury'] = replace(injury,conditions=injury.conditions.with_condition(Condition.BURDENED))
    from towr.domain.pc_weapon_inventory import replace_pc_member
    return tuple(replace_pc_member(m,**changes)
        if m.actor_id==actor_id else m for m in state.party)


def _test_result(request: TestRequest, actual: TestResult):
    if not isinstance(actual,TestResult) or not isinstance(actual.trace,RollTrace):
        raise TypeError('PC Test requires its actual trace')
    if request.automatic_failure_rule_id is not None:
        from towr.rules.test_resolution import automatic_test_failure
        expected = automatic_test_failure(request)
        if actual != expected:
            raise ValueError('automatic Test failure changed its source or outcome')
        validate_pc_melee_source_types(actual,expected)
        return
    trace = actual.trace
    if type(trace.request_id) is not str:
        raise TypeError('PC Test trace request ID must be a string')
    for name in ('base_dice','pool_cap','regular_dice_delta','cap_bypassing_dice','dice_before_minimum',
            'rolled_dice','threshold','rolled_successes','success_delta','successes'):
        if type(getattr(trace,name)) is not int:
            raise TypeError('PC Test trace counters must be exact integers')
    if type(trace.minimum_die_rule_applied) is not bool or not isinstance(trace.quality,TestQuality):
        raise TypeError('PC Test trace requires a bool minimum flag and typed quality')
    if type(trace.rerolls) is not tuple or type(trace.applied_rule_ids) is not tuple:
        raise TypeError('PC Test trace collections must be canonical tuples')
    if any(type(v) is not str or not v for v in trace.applied_rule_ids):
        raise TypeError('PC Test rule IDs must be strings')
    if any(type(r) is not RerollTrace for r in trace.rerolls):
        raise TypeError('PC reroll traces must be typed')
    parameters = _expected_initial_roll_parameters(request)
    for values in (trace.initial_values,trace.final_values):
        if type(values) is not tuple:
            raise TypeError('PC Test dice require canonical tuples')
        if len(values) != parameters[5] or any(type(v) is not int or not 1 <= v <= 10 for v in values):
            raise ValueError('PC Test has malformed d10 values')
    grim = any(m.quality is TestQuality.GRIM for m in request.quality_modifiers)
    glorious = any(m.quality is TestQuality.GLORIOUS for m in request.quality_modifiers)
    quality = TestQuality.NORMAL if grim == glorious else TestQuality.GRIM if grim else TestQuality.GLORIOUS
    locked = {modifier.value for modifier in request.reroll_locks}
    indices = tuple(i for i,v in enumerate(trace.initial_values) if
        v not in locked and (v <= parameters[6] if quality is TestQuality.GRIM else v > parameters[6])) if quality is not TestQuality.NORMAL else ()
    if tuple(r.index for r in trace.rerolls) != indices:
        raise ValueError('PC Test has a missing or extra Grim reroll')
    final = list(trace.initial_values)
    for reroll in trace.rerolls:
        if any(type(getattr(reroll,name)) is not int for name in ('index','original','replacement')):
            raise TypeError('PC reroll coordinates and values must be exact integers')
        if reroll.original != final[reroll.index] or type(reroll.replacement) is not int or not 1 <= reroll.replacement <= 10:
            raise ValueError('PC Test reroll has a stale original or invalid replacement')
        final[reroll.index] = reroll.replacement
    from towr.domain.test_models import rolled_test_successes, test_applied_rule_ids
    successes = rolled_test_successes(request, tuple(final), parameters[6])
    success_delta = sum(m.amount for m in request.success_modifiers)
    rules = test_applied_rule_ids(request)
    expected = RollTrace(request.id,*parameters[:6],parameters[6],parameters[7],quality,
        trace.initial_values,trace.rerolls,tuple(final),successes,success_delta,max(0,successes+success_delta),rules,
        luckstone=request.luckstone)
    if trace != expected:
        raise ValueError('PC Test trace is not canonical for its bound request')
    if actual.honour_bound is not None:
        replace(actual)
        grant = actual.honour_bound
        if grant.activation.source_request.test != request or grant.raw_test.trace != trace:
            raise ValueError('exceptional Test outcome changed its actual prepared source or dice')


def _enemy_update(state: PcMeleeState, actor_id: str, injury: ProfileInjuryState):
    injury = replace(injury,conditions=flagellant_conditions(state.enemy(actor_id).definition,injury.conditions))
    return tuple(replace(e,state=replace(e.state,injury=injury)) if e.state.actor_id == actor_id else e for e in state.enemies)


def _ready(state: PcMeleeState):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or pending_medical_work(state) is not None
            or state.ongoing_dispel_window is not None or expected_ongoing_miscast(state) is not None
            or expected_countercasting_miscast(state) is not None
            or expected_magic_interruption(state) is not None or expected_pc_aim_consumption(state) is not None
            or pc_melee_unsupported(state) is not None
            or current_warped_form(state) is not None or expected_pc_warped_form_activation(state) is not None):
        raise ValueError('mandatory PC continuation blocks the next ordinary phase')
    if not state.live_party or not state.live_enemies:
        raise ValueError('terminal PC encounter cannot continue')


def project_pc_melee_step(state: PcMeleeState, proof: PcMeleeProof) -> PcMeleeState:
    """Pure projection from one exact source and explicit typed K1 evidence."""
    from towr.domain._pc_melee_projection import project_pc_step
    return _project_pc_melee_transition(state,proof,project_pc_step,validate_pc_melee_state_shape)


def _project_pc_melee_transition(state,proof,ordinary,admit):
    """One rule owner for cold projection and compiler-owned execution."""
    from towr.domain.pc_vow_models import VOW_NATIVE_PROOFS,expected_questing_recovery
    from towr.domain.pc_faith_combat_models import PcFaithCombatProof
    recovery=expected_questing_recovery(state)
    actual=proof.proof if type(proof) is PcFaithCombatProof else proof
    from towr.domain.pc_glamourweave_models import validate_glamourweave_order
    validate_glamourweave_order(state,actual)
    from towr.domain.pc_enchanted_drinks_models import validate_whisper_speech_order
    validate_whisper_speech_order(state,actual)
    from towr.domain.pc_luckstone_models import validate_luckstone_step
    validate_luckstone_step(state,actual)
    if recovery is not None and actual!=recovery:
        raise ValueError('actual Questing Broken recovery must settle immediately before continuation')
    from towr.domain.pc_faith_journal_models import FAITH_NATIVE_PROOFS,project_pc_faith_step
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    if type(proof) in VOW_NATIVE_PROOFS:
        if pc_uses_faith_journal(state):return project_pc_faith_step(state,proof)
        from towr.domain.pc_oath_models import project_pc_oath_step
        admit(state)
        return project_pc_oath_step(state,proof)
    if type(proof) in FAITH_NATIVE_PROOFS and (type(proof) not in (PcFeignedFlightProof,PcIngestionProof,PcIngestionCompletionProof,PcIngestionAilmentProof,PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof,PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck) or pc_uses_faith_journal(state)):
        return project_pc_faith_step(state,proof)
    from towr.domain.pc_oath_models import project_pc_oath_step, project_oath_aftermath, validate_oath_proof_access
    validate_oath_proof_access(state, proof)
    from towr.domain.pc_oath_models import expected_oath_negation_ack
    acknowledgement = expected_oath_negation_ack(state)
    settling_aim = type(proof) in (PcAimConsumptionProof, PcNpcAimConsumptionProof)
    if (acknowledgement is not None and not settling_aim) or type(proof) in (PcLadyPrayerProof, PcOathNegationAckProof):
        if acknowledgement is not None and proof != acknowledgement:
            raise ValueError('actual Wound resource consumption must settle before continuation')
        admit(state)
        return project_pc_oath_step(state, proof)
    from towr.domain.pc_npc_champion_models import npc_champion_aftermath
    projected=npc_champion_aftermath(state,ordinary(state,proof),proof)
    after = project_oath_aftermath(state,projected,proof)
    gullet_updates=project_gullet_positions(state,proof,dict(history=after.history,battlefield=after.battlefield,
        party=after.party,enemies=after.enemies,reinforcements=after.reinforcements,companions=after.companions))
    if gullet_updates['battlefield'] is not after.battlefield:
        if after.reinforcements:
            from towr.domain.pc_reinforcement_models import refresh_pc_reinforcement_positions
            refresh_pc_reinforcement_positions(gullet_updates)
        after=replace(after,battlefield=gullet_updates['battlefield'],reinforcements=gullet_updates['reinforcements'])
    if state.pets:
        from towr.domain.pc_trained_pet_models import refresh_pet_positions
        pet_updates=dict(history=after.history,battlefield=after.battlefield,pets=after.pets)
        refresh_pet_positions(state,proof,pet_updates)
        if pet_updates['pets']!=after.pets:
            after=replace(after,pets=pet_updates['pets'])
    from towr.domain.pc_oath_models import validate_native_oath_resources
    validate_native_oath_resources(after)
    falls = unsteady_falls_after(state, after)
    stench = wyvern_stench_entries_after(state,after)
    regeneration = regeneration_after(state,after,proof)
    flight_losses = monster_flight_losses_after(state,after)
    curses = necropolis_curses_after(state,after,proof)
    return after if (falls is state.unsteady_falls and regeneration is state.regeneration
        and flight_losses is state.monster_flight_losses and stench is state.wyvern_stench_entries
        and curses is state.necropolis_curses) else replace(
        after,unsteady_falls=falls,regeneration=regeneration,monster_flight_losses=flight_losses,wyvern_stench_entries=stench,necropolis_curses=curses)


def validate_pc_melee_combat_shape(combat: CombatRoundState) -> None:
    if not isinstance(combat,CombatRoundState):
        raise TypeError('PC clock must be a CombatRoundState')
    replace(combat)
    for participant in combat.participants:
        replace(participant)
    if combat.active_turn is not None:
        replace(combat.active_turn)
        for slot in combat.active_turn.action_slots:
            replace(slot)
            if slot.execution is not None:
                replace(slot.execution)
            if slot.abandonment is not None:
                replace(slot.abandonment)


def validate_pc_melee_source_types(recorded: object, canonical: object) -> None:
    """Equal source snapshots must retain canonical nested value types.

    The canonical prefix has already checked the rules. This data walk catches
    bool/int or Enum/string substitutions in copied historical proofs without
    replaying every prefix again. Shared immutable nodes are visited once.
    """
    visited = set()

    def check(actual, expected):
        if type(actual) is not type(expected):
            raise TypeError('recorded PC source changed a canonical value type')
        pair = (id(actual),id(expected))
        if actual is expected or pair in visited:
            return
        visited.add(pair)
        if is_dataclass(expected):
            for item in fields(expected):
                if item.compare:
                    check(getattr(actual,item.name),getattr(expected,item.name))
        elif isinstance(expected,tuple):
            for left,right in zip(actual,expected):
                check(left,right)
        elif isinstance(expected,frozenset):
            if {(type(item),item) for item in actual} != {(type(item),item) for item in expected}:
                raise TypeError('recorded PC source changed a canonical set value type')

    check(recorded,canonical)


def validate_pc_melee_state_shape(state: PcMeleeState) -> None:
    """Readmit state and require complete effects for ordinary combat steps."""
    validate_pc_melee_state_source(state)
    from towr.domain.pc_melee_models import validate_pc_melee_scenario_execution_scope
    validate_pc_melee_scenario_execution_scope(state.source)


def validate_pc_melee_state_source(state: PcMeleeState) -> None:
    """Readmit native source/resources without claiming whole-battle coverage."""
    if not isinstance(state,PcMeleeState):
        raise TypeError('PC owner must be typed')
    from towr.domain._pc_faith_admission import faith_admission_scope,admit_source_once
    with faith_admission_scope(state):
        admit_source_once(state,_validate_pc_melee_state_source)


def _validate_pc_melee_state_source(state: PcMeleeState) -> None:
    replace(state)
    from towr.domain.pc_monster_regeneration_models import validate_regeneration_wound_counts
    validate_regeneration_wound_counts(state)
    from towr.domain.pc_monster_landing_models import validate_monster_flight_losses
    validate_monster_flight_losses(state)
    from towr.domain.pc_melee_models import validate_pc_melee_scenario_source
    validate_pc_melee_scenario_source(state.source)
    from towr.domain.pc_oath_models import validate_native_oath_resources
    validate_native_oath_resources(state)
    from towr.domain.pc_oath_models import oath_context_for
    expected_oath_actors = tuple(actor for actor in (*state.source.pc_activation_order, *pc_npc_actor_ids(state))
        if oath_context_for(state, actor) is not None)
    if tuple(row.actor_id for row in state.oaths) != expected_oath_actors:
        raise ValueError('native oath resource bank must match actual complete source owners')
    for row in state.oaths:
        if row.context != oath_context_for(state, row.actor_id):
            raise ValueError('native oath GM context replaced its actual complete actor source')
    validate_pc_melee_combat_shape(state.round_state)
    for member in state.party:
        replace(member)
        from towr.domain.pc_melee_models import _readmit_fate
        _readmit_fate(member.fate, member.actor_id)
        replace(member.injury)
        replace(member.injury.conditions)
        if type(member.injury.dead) is not bool:
            raise TypeError('PC death flag must be a bool')
        for wound in member.injury.wounds:
            replace(wound)
            if any(type(value) is not int for value in wound.roll_values):
                raise TypeError('Wound d10 values must be exact integers')
        for effect in member.injury.active_wound_effects:
            replace(effect)
        replace(member.daily_wounds)
        for receipt in member.daily_wounds.receipts:
            replace(receipt)
            replace(receipt.wound)
        for expiry in member.timed_wounds:
            replace(expiry)
            replace(expiry.effect)
    for enemy in state.enemies:
        replace(enemy)
        replace(enemy.state)
        replace(enemy.state.injury)
        replace(enemy.state.current_resilience)
        if (type(enemy.state.actor_id) is not str or type(enemy.state.definition_id) is not str
                or type(enemy.state.injury) not in (CharacterInjuryState,ProfileInjuryState)
                or any(type(value) is not str for value in enemy.state.available_attack_ids)):
            raise TypeError('Minion owner scalar/ID fields must retain canonical types')
        if type(enemy.state.injury) is ProfileInjuryState:
            if (type(enemy.state.injury.wounds) is not int or type(enemy.state.injury.wound_limit) is not int
                    or type(enemy.state.injury.defeated) is not bool):
                raise TypeError('profile NPC health must retain canonical counter/flag types')
        elif type(enemy.state.injury.dead) is not bool:
            raise TypeError('Champion death must retain its exact flag')
        replace(enemy.state.injury.conditions)
    if any(type(proof) not in PcMeleeProof.__args__ for proof in state.history):
        raise TypeError('PC owner history requires the explicit M9 proof variants')
    if state.pending_wound is not None:
        replace(state.pending_wound)
        replace(state.pending_wound.source_request)
        replace(state.pending_wound.source_request.wound)
        table = state.pending_wound.wound_result.table_roll
        replace(table)
        replace(table.entry)
        if any(type(value) is not int for value in table.values):
            raise TypeError('pending Wound d10 values must be exact integers')
    for pending in state.pending:
        from towr.domain.wound_interception_models import DeferredCharacterWound
        from towr.domain.pc_martyr_models import PcMartyrReturnRequest
        if type(pending) in (DeferredCharacterWound,PcMartyrReturnRequest):
            replace(pending)
            continue
        if isinstance(pending,(WoundEnduranceTestRequest,WoundConsequenceRequest,WoundChoiceRequest)) or type(pending) in (HazardExposureRequest,GiveGroundRequest,ConditionAfterGiveGroundRequest,BrawnDisplacementRequest,MonstrosityReactionRequest):
            replace(pending)
        elif isinstance(pending,AttackerStaggerRequest):
            if type(pending.attack_id) is not str or type(pending.rule_id) is not str:
                raise TypeError('miss follow-up IDs must be strings')
        elif isinstance(pending,ProfileStateChangeRequest):
            if (not isinstance(pending.npc_type,ProfileNpcType)
                    or type(pending.previous_wounds) is not int or type(pending.current_wounds) is not int
                    or type(pending.defeated) is not bool):
                raise TypeError('profile change requires typed integer/bool values')
        elif type(pending) in (MinionStaggerDefeatCause,LastRitesMinionDestructionCause):
            replace(pending)
        elif type(pending) is ConsumeWoundNegationRequest:
            replace(pending)
        elif type(pending) is NearbyTargetsStaggerRequest:
            replace(pending)
            if type(pending.resolution_id) is not str or type(pending.rule_id) is not str:
                raise TypeError('nearby trigger requires exact resolution/rule IDs')
        else:
            raise TypeError('unsupported pending PC continuation type')

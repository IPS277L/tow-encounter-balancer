"""Common PC/NPC Casting, direct spells and mandatory Miscast journal phases."""
from __future__ import annotations

from towr.domain.talisman_protection_models import TalismanProtectionRoll, roll_talisman_protection, protection_receipt
from towr.domain.injury_models import CharacterInjuryState, injury_is_defeated

from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.bilocation_impact_models import BilocationHarm, BilocationImpactReveal
from towr.domain.magic_models import (WizardMagicState, CastingTestRequest, CastingTestResult,
    CastingAbandonmentResult,
    CastingChoice, CastingDecisionRequest, CastingSpellSelection, MiscastPreparationRequest,
    MiscastRollRequest, MiscastRollResult, SpellCastRequest, IdentifiedSpellTarget,SpellDuration,
    SpellTargetPreflightRequest, SpellCastExecutionResult,SpellPotencyModifier,SpellPotencyRequest,SpellTargetKind)
from towr.domain.action_execution_models import (CastingAttemptExecutionRequest, CastingAttemptExecutionResult,
    CastingActionPostTestRequest, CastingActionPostTestResult, CastingActionMiscastPreparationRequest,
    CastingActionMiscastPreparationResult, SkippedCastingTestAfterActionRequest,SkippedCastingTestAfterActionResult)
from towr.domain.magic_models import MiscastPoolResolutionResult,MiscastPreparationResult,MiscastTableEntryId
from towr.domain.resolution_models import GiveGroundRequest, StaggerImpactResult, MonstrosityReactionResolutionResult, MonstrosityReactionResolutionRequest
from towr.domain.injury_models import MonstrosityImpactResult
from towr.domain.injury_models import ProfileInjuryState, ProfileWoundResult
from towr.domain.condition_models import ConditionApplicationResult
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult,FixedCharacterWoundLifecycleCompletionResult
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition, pc_spell_damage
from towr.domain.pc_improvised_spell_models import (
    PcImprovisedSpell, PettyEffect, PettyHazardTrigger, casting_spells, petty_area_occupants, petty_spell_area,
)
from towr.domain.pc_npc_necromancy_models import NPC_HEAL_SPELLS,PcNecromancyHeal
from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind, pc_spatial_miscast_tasks
from towr.domain.test_models import TestResult, DiceModifier, QualityModifier, TestQuality, Skill
from towr.domain.turn_models import CombatActionKind
from towr.domain.ongoing_spell_lifetime_models import OngoingSpellLifetimeOrigin
from towr.domain.pc_casting_intent_models import PcCastingIntent
from towr.domain.pc_staunch_models import PcStaunchWound
from towr.domain.pc_pit_of_despair_models import PcPitDeadline

if TYPE_CHECKING:
    from towr.domain.miscast_effect_models import MiscastSunlightBlindnessResult, MiscastTruthboundResult
    from towr.domain.pc_arcane_sight_models import PcArcaneSight
    from towr.domain.pc_feared_foe_models import PcFearedFoeAppearance
    from towr.domain.miscast_effect_models import MiscastSenseOfLossResult, MiscastNauseatingWaveResult
    from towr.domain.pc_miscast_sensory_models import PcShadowChittering
    from towr.domain.pc_miscast_environment_models import PcFoodSpoilage, PcWeatherChange
    from towr.domain.pc_daemon_rift_models import PcDaemonArrival
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftOpening
    from towr.domain.pc_spell_recast_models import PcSpellRecast
    from towr.domain.pc_miscast_object_models import PcMiscastTransfiguration
    from towr.domain.pc_spatial_miscast_models import PcMiscastHazardZone, PcMiscastTransport
    from towr.domain.pc_apparition_models import PcApparitionAppearance
    from towr.domain.pc_throw_voice_models import PcThrowVoiceDelivery
    from towr.domain.pc_curse_of_years_models import PcAgeing
    from towr.domain.pc_seance_models import PcSeanceDialogue
    from towr.domain.pc_spectral_steed_models import PcSpectralArrival
    from towr.domain.pc_necromancy_corpse_models import PcFinalActReenactment
    from towr.domain.pc_raise_dead_models import RaisedSkeletonArrival
    from towr.domain.pc_melee_result_models import PcMeleeState, PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.recover_models import RecoverActionExecutionRequest,RecoverActionExecutionResult
    from towr.domain.pc_familiar_magic_models import PcFamiliarMiscastReroll
    from towr.domain.talent_models import AcquiredTalent


@dataclass(frozen=True, slots=True)
class PcMagicPending:
    caster_id: str
    source_id: str
    tasks: tuple[PcMagicTask, ...] = ()
    miscast_request: MiscastRollRequest | None = None
    miscast_roll: MiscastRollResult | None = None
    active_release_id: str | None = field(default=None, kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value for value in (self.caster_id,self.source_id)):
            raise ValueError('pending magic requires its actor and origin')
        if type(self.tasks) is not tuple or any(type(task) is not PcMagicTask for task in self.tasks):
            raise TypeError('pending magic requires exact ordered tasks')
        for task in self.tasks:
            replace(task)
        if len({task.id for task in self.tasks}) != len(self.tasks):
            raise ValueError('a magic task cannot repeat')
        for value, cls in ((self.miscast_request,MiscastRollRequest),(self.miscast_roll,MiscastRollResult)):
            if value is not None:
                if type(value) is not cls:
                    raise TypeError('pending Miscast must retain its typed source')
                replace(value)
        if self.miscast_request is not None and self.miscast_roll is not None:
            raise ValueError('an actual Miscast cannot await another roll')

        if self.active_release_id is not None and (
                self.miscast_roll is None or self.miscast_roll.entry.id is not MiscastTableEntryId.SPELL_RECAST
                or type(self.active_release_id) is not str or not self.active_release_id):
            raise ValueError('a repeat release requires its actual Spell Recast roll')

    @property
    def spell_source_id(self):
        return self.active_release_id or self.source_id


@dataclass(frozen=True, slots=True)
class PcMagicModifier:
    source_id: str
    target_id: str
    kind: PcMagicTaskKind
    spell_condition: Condition | None = None
    effect_placement_id: str | None = field(default=None,kw_only=True)
    spell_effect_id: str | None = field(default=None, kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value for value in (self.source_id,self.target_id)):
            raise ValueError('magic modifier requires actor/source IDs')
        if type(self.kind) is not PcMagicTaskKind or self.kind not in (PcMagicTaskKind.PRONE,
                PcMagicTaskKind.NEXT_TEST_PENALTY,PcMagicTaskKind.NEXT_TEST_GRIM,
                PcMagicTaskKind.FELLOWSHIP_GRIM,PcMagicTaskKind.SPELL_CONDITION):
            raise ValueError('unknown supported magic modifier')
        if (self.kind is PcMagicTaskKind.SPELL_CONDITION) != (type(self.spell_condition) is Condition):
            raise TypeError('timed spell Condition requires its exact source')
        if self.effect_placement_id is not None and (self.kind is not PcMagicTaskKind.SPELL_CONDITION
                or type(self.effect_placement_id) is not str or not self.effect_placement_id):
            raise TypeError('only a timed spell Condition retains its original target placement')
        if self.spell_effect_id is not None and (self.kind is not PcMagicTaskKind.SPELL_CONDITION
                or type(self.spell_effect_id) is not str or not self.spell_effect_id):
            raise TypeError('only a timed spell Condition retains its original spell effect')

    @property
    def lifetime_effect_id(self):
        return self.spell_effect_id or self.source_id

    @property
    def condition(self):
        return self.spell_condition or (Condition.PRONE if self.kind is PcMagicTaskKind.PRONE else None)


@dataclass(frozen=True, slots=True)
class PcCastingProof:
    request: CastingAttemptExecutionRequest
    execution: CastingAttemptExecutionResult
    post_test: CastingActionPostTestResult
    preparation: CastingActionMiscastPreparationResult | None
    spell_id: PcSpellId | PcImprovisedSpell | None
    targets: SpellCastExecutionResult | None
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None
    ongoing_origin: OngoingSpellLifetimeOrigin | None = field(default=None,kw_only=True)
    intent: PcCastingIntent | None = field(default=None,kw_only=True)
    wind_zones: tuple[str, ...] = field(default=(),kw_only=True)

    @property
    def actor_id(self):
        return self.request.actor_id

    @property
    def source_id(self):
        return self.request.id


@dataclass(frozen=True, slots=True)
class PcMagicInterruptionProof:
    actor_id: str
    source_action_id: str
    result: SkippedCastingTestAfterActionResult | MiscastPoolResolutionResult | CastingAbandonmentResult
    preparation: MiscastPreparationResult | None
    spell_id: PcSpellId | PcImprovisedSpell | None = field(default=None, kw_only=True)
    targets: SpellCastExecutionResult | None = field(default=None, kw_only=True)
    ongoing_origin: OngoingSpellLifetimeOrigin | None = field(default=None, kw_only=True)
    wind_zones: tuple[str, ...] = field(default=(), kw_only=True)
    ring_interruption: bool = field(default=False,kw_only=True)

    @property
    def source_id(self):
        return self.source_action_id


@dataclass(frozen=True, slots=True)
class PcMiscastRollProof:
    request: MiscastRollRequest
    result: MiscastRollResult
    familiar_reroll:PcFamiliarMiscastReroll|None=field(default=None,kw_only=True)

    @property
    def actor_id(self):
        return self.request.target_id


from towr.domain.swarm_models import SwarmMagicDefeat
from towr.domain.pc_greenskin_magic_models import GREENSKIN_SPELLS,PcMorksCurseArmour
from towr.domain.pc_bray_magic_models import BRAY_SPELLS
from towr.domain.pc_troll_hag_models import TROLL_HAG_SPELLS,PcBigSmartz
from towr.domain.pc_daemonologist_magic_models import DAEMONOLOGIST_SPELLS

@dataclass(frozen=True, slots=True)
class PcMagicEffectProof:
    task: PcMagicTask
    result: (StaggerImpactResult | ProfileWoundResult | ConditionApplicationResult
        | CharacterWoundLifecycleRollResult | DeferredCharacterWound
        | FixedCharacterWoundLifecycleCompletionResult | GiveGroundRequest | PcStaunchWound | TestResult
        | PcApparitionAppearance | PcThrowVoiceDelivery | PcFinalActReenactment
        | RaisedSkeletonArrival | BilocationImpactReveal | PcAgeing | PcSeanceDialogue | PcSpectralArrival
        | PcMiscastTransport | PcMiscastHazardZone | PcMiscastTransfiguration | PcSpellRecast | PcDaemonArrival
        | PcFascinatingRiftOpening | MiscastSunlightBlindnessResult | MiscastTruthboundResult
        | PcArcaneSight | PcFearedFoeAppearance | MiscastSenseOfLossResult | MiscastNauseatingWaveResult
        | PcShadowChittering | PcFoodSpoilage | PcWeatherChange | SwarmMagicDefeat | PcNecromancyHeal | PcMorksCurseArmour | PcBigSmartz | None) = None
    decision: MinionDefeatDecision | None = None
    previous_injury: ProfileInjuryState | CharacterInjuryState | None = field(default=None, kw_only=True)
    gm_disposition: NpcDefeatDisposition | None = field(default=None, kw_only=True)
    fate_decline: PcFateDecline | None = field(default=None, kw_only=True)
    glorious: FateGloriousSpendResult | None = field(default=None, kw_only=True)

    talisman_protection: 'TalismanProtectionRoll | None' = field(default=None, kw_only=True)
    monstrosity_impact: MonstrosityImpactResult | None = field(default=None, kw_only=True)
    monstrosity_reaction: MonstrosityReactionResolutionResult | None = field(default=None, kw_only=True)
    monstrosity_request: 'MonstrosityReactionResolutionRequest | None' = field(default=None, kw_only=True)

    def __post_init__(self):
        if (self.monstrosity_request is None) != (self.monstrosity_reaction is None):
            raise ValueError('magic Reaction requires its actual complete resolution source')
        if self.monstrosity_request is not None:
            replace(self.monstrosity_request)
            if (self.monstrosity_request.id != self.task.id or self.monstrosity_request.source.target_id not in (self.task.target_id,self.task.target_id+':mount')
                    or self.monstrosity_reaction.request_id != self.task.id):
                raise ValueError('magic Reaction changed its actual effect or target')
        if self.task.kind not in (PcMagicTaskKind.SPELL_HAZARD,PcMagicTaskKind.RALLY,PcMagicTaskKind.CURSE_RESISTANCE,
                PcMagicTaskKind.PIT_RESISTANCE,PcMagicTaskKind.MIND_RAZOR_RESISTANCE,PcMagicTaskKind.DEVOLVE_RESISTANCE,
                PcMagicTaskKind.RECAST_SMASH_RESISTANCE,PcMagicTaskKind.MISCAST_RIFT_WITNESS) and (
                type(self.result) is TestResult or self.fate_decline is not None or self.glorious is not None):
            raise TypeError('this magical effect cannot retain a Test or Fate decision')
        if self.gm_disposition is not None and type(self.gm_disposition) is not NpcDefeatDisposition:
            raise TypeError('magic profile defeat retains its explicit GM disposition')
        if self.previous_injury is not None:
            if type(self.previous_injury) not in (ProfileInjuryState,CharacterInjuryState):
                raise TypeError('magic effect retains its exact actual body before snapshot')
            replace(self.previous_injury)


@dataclass(frozen=True, slots=True)
class PcMagicCleanupProof:
    source_id: str


@dataclass(frozen=True, slots=True)
class PcPettyHazardExposure:
    cast_id: str | None
    caster_id: str | None
    task: PcMagicTask

    def __post_init__(self):
        if type(self.task) is not PcMagicTask or self.task.kind is not PcMagicTaskKind.SPELL_HAZARD:
            raise ValueError('standing Hazard exposure requires its actual typed subject task')
        if self.task.ambient_hazard_id is not None:
            if self.cast_id is not None or self.caster_id is not None:
                raise ValueError('ambient Hazard has no caster')
        elif (type(self.cast_id) is not str or not self.cast_id.strip()
                or type(self.caster_id) is not str or not self.caster_id.strip()
                or self.task.hazard_cast_id != self.cast_id):
            raise ValueError('spell Hazard exposure requires its actual cast')

    @property
    def id(self):
        return self.task.id

    @property
    def owner_id(self):
        return self.caster_id or self.task.target_id


@dataclass(frozen=True, slots=True)
class PcNpcMagicRecoverProof:
    request: RecoverActionExecutionRequest
    execution: RecoverActionExecutionResult
    previous_injury: ProfileInjuryState
    injury: ProfileInjuryState

    @property
    def actor_id(self):
        return self.request.actor_id

    def __post_init__(self):
        from towr.domain.recover_models import RecoverActionExecutionRequest,RecoverActionExecutionResult
        if (type(self.request) is not RecoverActionExecutionRequest
                or type(self.execution) is not RecoverActionExecutionResult
                or type(self.previous_injury) is not ProfileInjuryState or type(self.injury) is not ProfileInjuryState):
            raise TypeError('NPC Magic Recover requires its real action and unchanged profile Wounds')
        for value in (self.request,self.execution,self.previous_injury,self.injury):
            replace(value)


@dataclass(frozen=True, slots=True)
class PcMagicUnsupported:
    actor_id: str
    source_id: str
    entry_id: str
    total: int
    reason: str = 'pc_magic_miscast_unresolved'

    def __post_init__(self):
        if (any(type(value) is not str or not value for value in
                (self.actor_id, self.source_id, self.entry_id)) or type(self.total) is not int or self.total < 1
                or self.reason != 'pc_magic_miscast_unresolved'):
            raise ValueError('magic unsupported must retain its actual roll and entry')


MAGIC_PROOFS = (PcCastingProof, PcMagicInterruptionProof, PcMiscastRollProof,
    PcMagicEffectProof, PcMagicCleanupProof, PcNpcMagicRecoverProof,PcPettyHazardExposure,PcPitDeadline)


def magic_hand(state, actor):
    from towr.domain.pc_magic_actor_models import actor_magic_hand
    return actor_magic_hand(state,actor)


def npc_magic_recover_request(state):
    """A real profile Wizard Recover removes one own pool die, never a Wound."""
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state
    from towr.domain.pc_taal_ring_models import actor_ring
    from towr.domain.pc_actor_models import pc_actor_injury,pc_opponent_ids
    from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_selected_action
    from towr.domain.recover_models import (RecoverActionExecutionRequest,RecoverMode,
        RecoverStandardChoice,RecoverConditionTarget)
    turn=state.round_state.active_turn
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if turn is None or turn.actor_id not in pc_npc_actor_ids(state):
        return None
    actor=turn.actor_id
    injury=pc_actor_injury(state,actor)
    if (actor_wizard(state,actor) is None and actor_ring(state,actor) is None or type(injury) is not ProfileInjuryState or injury_is_defeated(injury)):
        return None
    if pc_melee_selected_action(state) is not CombatActionKind.RECOVER:
        return None
    from towr.domain.pc_magic_actor_models import npc_magic_tactic
    from towr.domain.pc_bilocation_combat import active_bilocation_channel, channel_recover_target
    channel=active_bilocation_channel(state)
    if channel is None and npc_magic_tactic(state,actor) is not CombatActionKind.RECOVER:
        return None
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    close=state.source.facts.all_opponents_close if state.battlefield is None else any(
        battlefield_range(state.battlefield,actor,enemy) is RangedWeaponRange.CLOSE
            for enemy in pc_opponent_ids(state,actor))
    def target(condition):
        return RecoverConditionTarget(actor,injury.conditions,None) if injury.conditions.has(condition) else None
    from towr.domain.pc_hold_line_models import hold_line_standard_staggered_target
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    occupied,valour=recover_enemy_zone_source(state,actor,injury.conditions,close)
    staggered = (hold_line_standard_staggered_target(state,target(Condition.STAGGERED)) if channel is None
        else channel_recover_target(state,actor,Condition.STAGGERED))
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    prone = (dwellers_prone_target(state, target(Condition.PRONE)) if channel is None
        else channel_recover_target(state,actor,Condition.PRONE))
    return RecoverActionExecutionRequest(pc_melee_action_id(state,actor)+':magic:recover',state.round_state,
        actor,injury.conditions,occupied,1,RecoverMode.STANDARD,
        RecoverStandardChoice(actor_magic_state(state,actor),staggered_target=staggered,prone_target=prone),valour=valour)


def _npc_magic_recovered_injury(injury,execution):
    conditions=injury.conditions
    for change in execution.resolution.condition_changes:
        if change.entity_id!=execution.source_request.actor_id:continue
        conditions=change.conditions
    return replace(injury,conditions=conditions)


def magic_test_modifiers(state, actor, skill):
    dice, qualities = [], []
    from towr.domain.pc_oath_models import honour_quality_modifiers
    qualities.extend(honour_quality_modifiers(state, actor))
    for modifier in state.magic_modifiers:
        if modifier.target_id != actor:
            continue
        if modifier.kind is PcMagicTaskKind.NEXT_TEST_PENALTY:
            dice.append(DiceModifier(modifier.source_id, -1))
        elif modifier.kind is PcMagicTaskKind.NEXT_TEST_GRIM:
            qualities.append(QualityModifier(modifier.source_id,TestQuality.GRIM))
        elif modifier.kind is PcMagicTaskKind.FELLOWSHIP_GRIM and skill in (Skill.CHARM, Skill.LEADERSHIP):
            qualities.append(QualityModifier(modifier.source_id, TestQuality.GRIM))
    return tuple(dice), tuple(qualities)


def external_magic_conditions(state, actor, *, body=None):
    from towr.domain.pc_curse_of_years_models import ageing_conditions
    from towr.domain.pc_enchanted_drinks_models import whisper_conditions
    return ageing_conditions(state, actor,body=body) | whisper_conditions(state,actor,body=body) | frozenset(modifier.condition for modifier in state.magic_modifiers
        if modifier.target_id == actor and modifier.condition is not None)


def consume_magic_modifiers(modifiers, proof):
    """Consume only modifiers proven by an actual Test or standard Recover."""
    from towr.domain.pc_countercasting_models import PcCastingCommitProof
    if type(proof) is PcCastingCommitProof:
        return modifiers
    from towr.domain.recover_models import RecoverStandardResult
    used, removed, visited = set(), set(), set()
    paths = {'execution','resolution','result','casting','test','test_result','attack',
        'attacker_test','defender_test','critical','completion','wound_effect','exacting','awareness_test_result','athletics_test_result',
        'help_test_result','recall_test_result','effect','healing','willpower','opposed','initiator','opponent'}
    def visit(value):
        if id(value) in visited:
            return
        visited.add(id(value))
        if isinstance(value, TestResult):
            used.update(value.trace.applied_rule_ids)
        elif isinstance(value, RecoverStandardResult):
            removed.update((change.entity_id,condition) for change in value.condition_changes
                for condition in change.removed_conditions)
        elif is_dataclass(value):
            for field in fields(value):
                if field.name in paths:
                    visit(getattr(value,field.name))
    visit(proof)
    return tuple(modifier for modifier in modifiers
        if not (modifier.kind in (PcMagicTaskKind.NEXT_TEST_PENALTY,PcMagicTaskKind.NEXT_TEST_GRIM) and modifier.source_id in used)
        and (modifier.kind is PcMagicTaskKind.SPELL_CONDITION or (modifier.target_id,modifier.condition) not in removed))


def guarded_casting_test(request):
    from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
    return replace(request.test, reroll_locks=(*request.test.reroll_locks,rule_of_nine_reroll_lock()))


def casting_lore_choice(state, actor, *, preparable=True):
    from towr.domain.pc_magic_actor_models import actor_wizard_level, actor_magic_state
    magic=actor_magic_state(state,actor)
    spells=casting_spells(state,actor,preparable=preparable)
    if not spells:
        raise ValueError('Casting Lore choice needs actual learned spells')
    lores=tuple(dict.fromkeys(pc_spell_definition(spell).lore_id for spell in spells))
    turn=state.round_state.active_turn
    from towr.domain.turn_models import ImproviseKind
    if turn is not None and turn.actor_id==actor and turn.action_slots and not turn.action_slots[-1].closed:
        declaration=turn.action_slots[-1].declaration
        if declaration.improvise_kind is ImproviseKind.SPELL:
            if declaration.improvise_approach_id not in lores:
                raise ValueError('declared Casting Lore has no actual learned spell')
            return declaration.improvise_approach_id
    if magic.casting_lore_id is not None:
        if magic.casting_lore_id not in lores:
            raise ValueError('current Casting Lore has no implemented formal spell in this consumer')
        return magic.casting_lore_id
    level = max(1, actor_wizard_level(state, actor))
    advised,_,_=spell_choice(state,actor,level,
        available_successes=magic.casting_successes+level,preparable=preparable)
    return pc_spell_definition(advised).lore_id if advised is not None else lores[0]


def build_pc_casting_request(state):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_magic_actor_models import actor_magic_state,actor_willpower_test
    from towr.domain.pc_actor_models import pc_actor_injury
    actor = state.round_state.active_turn.actor_id
    injury = pc_actor_injury(state,actor)
    from towr.domain.pc_taal_ring_models import (selected_taal_ring_cast,ring_casting_state,
        ring_casting_test,ring_casting_intent,TAAL_RING_RULE_ID)
    ring=selected_taal_ring_cast(state)
    if ring is not None:
        action_id=pc_melee_action_id(state,actor)
        _,test=ring_casting_intent(state,actor,ring_casting_test(state,actor,action_id+':willpower'))
        request=CastingTestRequest(action_id+':casting',actor,'battle_magic',test,
            ring_casting_state(actor_magic_state(state,actor)),rule_id=TAAL_RING_RULE_ID)
        return CastingAttemptExecutionRequest(action_id+':casting:execute',state.round_state,actor,1,request)
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    if actor_bound_to_chivalric_combat(state,actor):
        raise ValueError('Agilulf chivalric combat cannot replace hand-to-hand combat with an offensive spell')
    if (not casting_spells(state,actor)
            or injury_is_defeated(injury)
            or injury.conditions.has(Condition.DEFENCELESS) or magic_hand(state,actor) is None):
        raise ValueError('Casting requires actual learned spells, Arcane Paraphernalia, a living able Wizard and a usable hand')
    magic=actor_magic_state(state,actor)
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    lore=casting_lore_choice(state,actor,preparable=active_bilocation_channel(state) is None)
    action_id = pc_melee_action_id(state,actor)
    from towr.domain.pc_casting_intent_models import prepare_casting_intent
    _,test=prepare_casting_intent(state,actor,lore,
        actor_willpower_test(state,actor,action_id+':willpower',casting=True))
    request = CastingTestRequest(action_id+':casting',actor,lore,test,magic)
    return CastingAttemptExecutionRequest(action_id+':casting:execute',state.round_state,actor,1,request)


def _spell_target_ids(state, actor):
    """Original priorities precede every actual opposing actor, regardless of role."""
    from towr.domain.pc_actor_models import pc_opponent_ids
    opponents = pc_opponent_ids(state, actor)
    priority = (state.source.participant(actor).target_priority if actor in state.source.pc_activation_order
        else state.source.enemy_target_priority)
    return tuple(dict.fromkeys((*tuple(target for target in priority if target in opponents),*opponents)))


def _magic_body_view(state, placement):
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement, bilocation_body_view
    body = bilocation_targets_by_placement(state).get(placement)
    return (state,placement) if body is None else (bilocation_body_view(state,body),body.effect.caster_id)


def _magic_resilience(state,actor):
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_shield_models import pc_shield_resilience
        return pc_shield_resilience(state,actor)
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return pc_actor_npc_snapshot(state,actor).state.current_resilience


def _magic_potency_modifiers(state,actor):
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_talisman_models import actor_talisman
    from towr.domain.talisman_models import talisman_potency_modifiers
    from towr.domain.pc_brute_ability_models import actor_brute_source
    innate=()
    bands=actor_brute_source(state,actor)
    if bands is not None and bands.stone_troll:
        from towr.rules.stone_troll import stone_troll_spell_potency_modifier
        innate=(stone_troll_spell_potency_modifier(),)
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    from towr.domain.pc_npc_command_models import innate_magic_resistance
    resistance=tuple(dict.fromkeys((*talent_spell_potency_modifiers(actor_acquired_talents(state,actor)),
        *innate_magic_resistance(actor_npc_support(state,actor)))))
    return (*resistance,*talisman_potency_modifiers(actor_talisman(state,actor)),*innate)


def spell_effect_potency(state,actor,definition,potency):
    modifiers = _magic_potency_modifiers(state,actor)
    if not modifiers:
        return potency
    from towr.rules.spell_potency_resolution import resolve_spell_potency
    return resolve_spell_potency(SpellPotencyRequest('pc-magic:target:'+actor,definition.rule_id,
        actor,potency,modifiers)).effective_potency


def _damage_value(state, spell, target, potency, *, conditions=None):
    from towr.domain.pc_actor_models import pc_actor_injury
    state,target = _magic_body_view(state,target)
    resilience = _magic_resilience(state,target)
    damage = _effective_spell_damage(state,spell,target,potency,armoured=resilience.is_armoured)
    if not damage:
        return 0.0
    resistance = resilience.without_armour if spell is PcSpellId.MIND_RAZOR else resilience.total
    if conditions is None:
        conditions = pc_actor_injury(state,target).conditions
    will_wound = damage > resistance or conditions.has(Condition.STAGGERED)
    return 1.0 if will_wound else 0.5


def _effective_spell_damage(state,spell,target,potency,*,armoured=None):
    from towr.domain.pc_fire_spell_models import spell_damage_after_fire_ward
    state,target = _magic_body_view(state,target)
    if armoured is None:
        armoured = _magic_resilience(state,target).is_armoured
    return spell_damage_after_fire_ward(state,spell,target,pc_spell_damage(spell,potency,armoured))


def _is_monstrosity(state, target):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.resolution_models import TargetInjuryPolicy
    return (target not in state.source.pc_activation_order
        and pc_actor_npc_snapshot(state,target).definition.injury_policy is TargetInjuryPolicy.MONSTROSITY)


def _fireball_choice(state, actor, centres, definition, potency, maximum_targets):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_actor_side
    from towr.domain.pc_bilocation_combat import parked_bilocation_bodies, physical_spell_targets
    from towr.domain.pc_battlefield_models import battlefield_nearby, battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_range,pc_pet
    living=physical_area_targets(state,pc_active_actor_ids(state),origin=actor)
    parked = {body: (owner, conditions) for owner, body, conditions in parked_bilocation_bodies(state)}
    side=pc_actor_side(state,actor)
    best_targets=()
    best_value=float('-inf')
    from towr.domain.pc_platter_models import platter_violent_targets
    for centre in platter_violent_targets(state,actor,centres):
        if state.battlefield is not None:
            if battlefield_range(state.battlefield,actor,centre) is RangedWeaponRange.EXTREME:
                continue
            nearby=(*battlefield_nearby(state.battlefield,centre,
                tuple(target for target in living if pc_pet(state,target) is None)),
                *(target for target in living if pc_pet(state,target) is not None
                    and area_target_range(state,centre,target) is RangedWeaponRange.CLOSE))
        else:
            nearby=tuple(target for target in living if target!=centre)
        targets=platter_violent_targets(state,actor,(centre,*nearby))
        if maximum_targets is not None and len(targets)>maximum_targets:
            continue
        value=0.0
        for body in targets:
            target, conditions = parked[body] if body in parked else (body, pc_actor_injury(state,body).conditions)
            effective=spell_effect_potency(state,target,definition,potency)
            if effective==0:
                continue
            loss=_damage_value(state,PcSpellId.FIREBALL,body,effective,conditions=conditions)
            if not _is_monstrosity(state,target) and not conditions.has(Condition.PRONE):
                loss+=0.25
            value+=loss if pc_actor_side(state,target) is not side else -loss
        if value>best_value:
            best_targets,best_value=targets,value
    return best_targets,best_value


@dataclass(frozen=True, slots=True)
class SpellChoice:
    spell: PcSpellId | PcImprovisedSpell | None = None
    targets: tuple[str, ...] = ()
    value: float = 0.0
    wind_zones: tuple[str, ...] = ()
    zone_id: str | None = None


def spell_choice(state, actor, potency, **options):
    choice = spell_plan(state, actor, potency, **options)
    return choice.spell, choice.targets, choice.value


def spell_plan(state, actor, potency, *, maximum_targets=None, lore_id=None, available_successes=None,
        only_spell=None,target_priority=None,preparable=False,wind_zones=(),zone_id=None,recast=False,use_ashur=None,ring_cast=False):
    """Plan a learned cast or resolve a fixed repeat against current targets."""
    if recast and (only_spell is None or lore_id is None or target_priority is None):
        raise ValueError('Spell Recast requires its actual spell and GM target declaration')
    from towr.domain.pc_arcane_casting_models import staff_of_power_bonus
    if not recast and not ring_cast:
        potency += staff_of_power_bonus(state,actor)
    if potency < 1:
        return SpellChoice()
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS
    from towr.domain.pc_spatial_illusion_models import (
        SPATIAL_ILLUSIONS, spatial_illusion_definition, spatial_illusion_plan,
    )
    from towr.domain.pc_necromancy_item_models import NECROMANCY_ITEMS, necromancy_item_plan
    from towr.domain.pc_social_illusion_models import SOCIAL_ILLUSIONS, social_illusion_plan
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.pc_bilocation_combat import physical_spell_targets, parked_bilocation_bodies
    lore_id=lore_id or actor_magic_state(state,actor).casting_lore_id
    opponents = pc_active_actor_ids(state) if recast else _spell_target_ids(state,actor)
    live = opponents
    if target_priority is not None:
        live=tuple(target for target in target_priority if target in live)
    best = SpellChoice()
    from towr.domain.pc_platter_models import platter_violent_targets, platter_prevents_violence
    options = ((PcSpellId.OAKEN_SHIELD,) if ring_cast else (only_spell,) if recast
        else casting_spells(state,actor,preparable=preparable))
    for spell in options:
        if only_spell is not None and spell != only_spell:continue
        from towr.domain.pc_grimoire_models import ashur_readable
        read_ashur=(not recast and type(spell) is PcImprovisedSpell and use_ashur is not False
            and ashur_readable(state,actor,preparable=preparable))
        if use_ashur is True and not read_ashur:
            continue
        definition = spatial_illusion_definition(state,actor,spell,use_ashur=read_ashur)
        if (lore_id is not None and definition.lore_id!=lore_id
                or available_successes is not None and available_successes<definition.casting_value):
            continue
        from towr.domain.pc_npc_necromancy_models import NPC_BUFF_SPELLS,npc_necromancy_buff_plan
        if spell in NPC_BUFF_SPELLS:
            choice=npc_necromancy_buff_plan(state,actor,spell,potency,target_priority,maximum_targets,zone_id=zone_id,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell in (PcSpellId.DESTROY_UNDEAD, PcSpellId.VANHELS_DANSE_MACABRE):
            from towr.domain.pc_necromancy_models import necromancy_plan
            choice = necromancy_plan(state, actor, spell, potency, target_priority, maximum_targets, recast=recast)
            if choice.spell is not None and (choice.value > best.value + 1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in DAEMONOLOGIST_SPELLS:
            from towr.domain.pc_daemonologist_magic_models import daemonologist_spell_plan
            choice=daemonologist_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,zone_id=zone_id,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell in TROLL_HAG_SPELLS:
            from towr.domain.pc_troll_hag_models import troll_hag_spell_plan
            choice=troll_hag_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,zone_id=zone_id,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell in BRAY_SPELLS:
            from towr.domain.pc_bray_magic_models import bray_spell_plan
            choice=bray_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,zone_id=zone_id,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell in GREENSKIN_SPELLS:
            from towr.domain.pc_greenskin_magic_models import greenskin_spell_plan
            choice=greenskin_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,zone_id=zone_id,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell is PcSpellId.NIGHTS_DARK_MASTER:
            from towr.domain.pc_vampire_weakness_models import npc_nights_dark_master_plan
            choice=npc_nights_dark_master_plan(state,actor,potency,target_priority,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell is PcSpellId.NPC_THE_DWELLERS_BELOW:
            from towr.domain.pc_npc_dwellers_models import npc_dwellers_plan
            choice=npc_dwellers_plan(state,actor,potency,target_priority,zone_id=zone_id,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell in (PcSpellId.THE_DWELLERS_BELOW, PcSpellId.FACE_OF_DEATH):
            from towr.domain.pc_necromancy_battlefield_models import battlefield_necromancy_plan
            priority = (zone_id,) if spell is PcSpellId.THE_DWELLERS_BELOW and zone_id is not None else target_priority
            choice = battlefield_necromancy_plan(state, actor, spell, potency, priority, recast=recast)
            if choice.spell is not None and (choice.value > best.value + 1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in (PcSpellId.THE_FINAL_ACT, PcSpellId.RAISE_THE_DEAD):
            from towr.domain.pc_necromancy_corpse_models import final_act_plan
            from towr.domain.pc_raise_dead_models import raise_dead_plan
            choice = (final_act_plan(state, actor, potency, target_priority, maximum_targets, recast=recast)
                if spell is PcSpellId.THE_FINAL_ACT else raise_dead_plan(state, actor, potency, target_priority, maximum_targets))
            if choice.spell is not None and (choice.value > best.value + 1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in (PcSpellId.CURSE_OF_YEARS, PcSpellId.SEANCE_OF_THE_STOLEN_VOICE):
            from towr.domain.pc_curse_of_years_models import curse_plan
            from towr.domain.pc_seance_models import seance_plan
            choice = (curse_plan(state, actor, potency, target_priority,recast=recast) if spell is PcSpellId.CURSE_OF_YEARS
                else seance_plan(state, actor, target_priority, recast=recast))
            if choice.spell is not None and (choice.value > best.value + 1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.SPECTRAL_STEED:
            from towr.domain.pc_spectral_steed_models import spectral_plan
            choice = spectral_plan(state, actor, potency, target_priority, maximum_targets, recast=recast)
            if choice.spell is not None and (choice.value > best.value + 1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in NECROMANCY_ITEMS:
            choice = necromancy_item_plan(state, actor, spell, potency, target_priority, maximum_targets)
            if choice.spell is not None and (choice.value > best.value + 1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.BILOCATION:
            from towr.domain.pc_bilocation_combat import bilocation_available
            if (target_priority is None or actor in target_priority) and bilocation_available(state, actor):
                effective = spell_effect_potency(state, actor, definition, potency)
                if effective and (best.value < 1.25 or only_spell is not None):
                    best = SpellChoice(spell, (actor,), 1.25)
            continue
        if spell in SPATIAL_ILLUSIONS:
            choice = spatial_illusion_plan(state,actor,spell,target_priority)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in SOCIAL_ILLUSIONS:
            choice = social_illusion_plan(state,actor,spell,target_priority,potency)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in (PcSpellId.MORRS_APPARITION,PcSpellId.THROW_VOICE):
            from towr.domain.pc_apparition_models import apparition_plan
            from towr.domain.pc_throw_voice_models import throw_voice_plan
            plan = apparition_plan if spell is PcSpellId.MORRS_APPARITION else throw_voice_plan
            choice = plan(state,actor,target_priority,potency)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.GLITTERING_ROBE:
            from towr.domain.pc_illusion_spell_models import glittering_robe_effects
            if (target_priority is None or actor in target_priority) and (recast or not glittering_robe_effects(state,actor)):
                effective = spell_effect_potency(state,actor,definition,potency)
                value = .4 + .25*effective if effective else 0.
                if value > best.value+1e-12 or only_spell is not None:
                    best = SpellChoice(spell,(actor,),value)
            continue
        if spell is PcSpellId.HAMMERHAND:
            if target_priority is not None and actor not in target_priority:continue
            from towr.domain.pc_ongoing_spell_models import active_hammerhand_effect
            from towr.domain.pc_hammerhand_models import hammerhand_cast_value
            if recast or active_hammerhand_effect(state,actor) is None:
                utility=hammerhand_cast_value(state,actor,potency)
                if utility>best.value+1e-12 or only_spell is not None:
                    best=SpellChoice(spell,(actor,),utility)
            continue
        if spell in (PcSpellId.OAKEN_SHIELD,PcSpellId.FLEETFOOT,PcSpellId.RALLY):
            from towr.domain.pc_formal_buff_models import formal_buff_plan
            choice=formal_buff_plan(state,actor,spell,potency,target_priority,maximum_targets,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best=choice
            continue
        if spell is PcSpellId.CURSE_OF_COWARDLY_FLIGHT:
            from towr.domain.pc_cowardly_flight_models import cowardly_flight_plan
            enemies = platter_violent_targets(state,actor,physical_spell_targets(state,opponents,origin=actor,reachable=True))
            if target_priority is not None and not recast:
                enemies = tuple(target for target in enemies if target in target_priority)
            if recast:
                spatial = state.battlefield.spatial
                enemies = platter_violent_targets(state,actor,tuple(target for target in physical_spell_targets(state,_spell_target_ids(state, actor),origin=actor,reachable=True)
                    if spatial.placement_for(target).zone_id == zone_id))
            choice = cowardly_flight_plan(state,actor,enemies,potency,maximum_targets)
            if recast and choice.spell is None:
                from towr.domain.pc_battlefield_models import _zone_distance
                origin = spatial.placement_for(actor).zone_id
                if _zone_distance(spatial.graph, origin, zone_id) <= 2:
                    choice = SpellChoice(spell, (), zone_id=zone_id)
            elif recast:
                choice = replace(choice, zone_id=zone_id)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in NPC_HEAL_SPELLS:
            from towr.domain.pc_npc_necromancy_models import npc_necromancy_heal_plan
            choice = npc_necromancy_heal_plan(state,actor,spell,potency,target_priority,maximum_targets,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.STAUNCH:
            from towr.domain.pc_staunch_models import staunch_plan
            choice = staunch_plan(state,actor,potency,target_priority,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.IGNITE_MISSILES:
            from towr.domain.pc_ignite_missiles_models import ignite_missiles_plan
            choice = ignite_missiles_plan(state,actor,potency,target_priority)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.SMASH:
            from towr.domain.pc_smash_models import smash_plan
            choice = smash_plan(state,actor,potency,target_priority)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.PLAGUE_OF_RUST:
            from towr.domain.pc_rust_models import rust_plan
            choice = rust_plan(state,actor,potency,target_priority,zone_id,maximum_targets)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.SUMMON_EARTH_SPIRIT:
            from towr.domain.pc_earth_spirit_models import earth_spirit_plan
            choice = earth_spirit_plan(state,actor,target_priority,maximum_targets,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in ENVIRONMENT_SPELLS:
            from towr.domain.pc_elemental_weather_models import environment_plan
            choice = environment_plan(state,actor,spell,potency,target_priority,maximum_targets,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell in (PcSpellId.FIERY_AEGIS,PcSpellId.FLAMING_SWORD):
            from towr.domain.pc_fire_spell_models import fiery_aegis_plan, flaming_sword_plan
            choice = (fiery_aegis_plan(state,actor,potency,target_priority,recast=recast) if spell is PcSpellId.FIERY_AEGIS
                else flaming_sword_plan(state,actor,target_priority,recast=recast))
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.PIT_OF_DESPAIR:
            from towr.domain.pc_pit_of_despair_models import pit_plan
            choice = pit_plan(state,actor,potency,zone_id,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.FIREBALL:
            centres = physical_spell_targets(state,opponents,origin=actor,reachable=True)
            if target_priority is not None:
                centres = tuple(target for target in target_priority if target in centres)
            targets,utility=_fireball_choice(state,actor,centres,definition,potency,maximum_targets)
            if targets and (utility>best.value+1e-12 or only_spell is not None):
                best=SpellChoice(spell,targets,utility)
            continue
        if spell is PcSpellId.WIND_BLAST:
            choice = _wind_blast_plan(state,actor,definition,potency,maximum_targets,wind_zones,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        if spell is PcSpellId.SPONTANEOUS_COMBUSTION:
            choice = _combustion_plan(state,actor,opponents,definition,potency,target_priority,recast=recast)
            if choice.spell is not None and (choice.value>best.value+1e-12 or only_spell is not None):
                best = choice
            continue
        quota = potency if spell is PcSpellId.FIRE_BREATH else 1
        if maximum_targets is not None:
            quota = min(quota, maximum_targets)
        values = []
        candidates = live
        parked = {}
        if spell in (PcSpellId.FIRE_BREATH,PcSpellId.LIGHTNING_BLAST,PcSpellId.MIND_RAZOR):
            candidates = physical_spell_targets(state,opponents,origin=actor,reachable=True)
            if target_priority is not None:
                candidates = tuple(target for target in target_priority if target in candidates)
            parked = {body: (owner, conditions) for owner, body, conditions in parked_bilocation_bodies(state)}
        standing_hazard = False
        if type(spell) is PcImprovisedSpell:
            from towr.domain.pc_gullet_models import gullet_area_target_allowed
            standing_hazard = spell.standing_hazard
            present = pc_active_actor_ids(state)
            allowed = present if spell.effect is PettyEffect.NARRATIVE else live
            if recast:
                present = physical_spell_targets(state,present)
                allowed = tuple(target for target in target_priority if target in present)
                parked = {body: (owner, conditions) for owner, body, conditions in parked_bilocation_bodies(state)}
            if spell.effect is not PettyEffect.NARRATIVE and platter_prevents_violence(state,actor,spell.target_id) and not spell.area_effect:
                continue
            if spell.target_id not in (present if spell.area_effect else allowed):
                continue
            if (spell.target_id!=actor and not spell.area_effect
                    and not gullet_area_target_allowed(state,actor,spell.target_id)):
                continue
            from towr.domain.pc_battlefield_models import battlefield_range
            from towr.domain.ranged_weapon_profiles import RangedWeaponRange
            bands = tuple(RangedWeaponRange)
            if bands.index(battlefield_range(state.battlefield,actor,spell.target_id)) > bands.index(RangedWeaponRange(spell.range.value)):
                continue
            candidates = (spell.target_id,)
            if spell.area_effect:
                zones = petty_spell_area(state,spell)
                if not zones:
                    continue
                if spell.effect is PettyEffect.NARRATIVE:
                    candidates = (spell.target_id, *(target for target in petty_area_occupants(state,spell,zones)
                        if target != spell.target_id))
                else:
                    candidates = petty_area_occupants(state,spell,zones)
                    parked = {body: (owner, conditions)
                        for owner, body, conditions in parked_bilocation_bodies(state)}
                if maximum_targets is not None and (standing_hazard or len(candidates)>maximum_targets):
                    continue
                quota = len(candidates)
            elif target_priority is not None:
                candidates = tuple(target for target in target_priority if target in candidates)
            if spell.duration is not None and not recast:
                from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
                lifetimes = tuple(row for row in pc_cast_spell_lifetimes(state)
                    if row.origin.instance.caster_id == actor
                    and row.origin.instance.preflight.definition.rule_id == definition.rule_id)
                if standing_hazard and any(
                        row.active and row.instance.preflight.selected_target_id == zones[0]
                        for row in lifetimes):
                    continue
                from towr.domain.pc_bilocation_combat import current_spell_effect_target
                active = {target for row in lifetimes for effect in row.active_effects
                    if (target := current_spell_effect_target(state,effect)) is not None}
                candidates = tuple(target for target in candidates if target not in active)
        if type(spell) is not PcImprovisedSpell or spell.effect is not PettyEffect.NARRATIVE:
            candidates = platter_violent_targets(state,actor,candidates)
        for enemy in candidates:
            if state.battlefield is not None and type(spell) is not PcImprovisedSpell:
                from towr.domain.pc_battlefield_models import battlefield_range
                from towr.domain.ranged_weapon_profiles import RangedWeaponRange
                if tuple(RangedWeaponRange).index(battlefield_range(state.battlefield,actor,enemy)) > tuple(RangedWeaponRange).index(RangedWeaponRange(definition.range.value)):
                    continue
            target, conditions = parked.get(enemy,(enemy,None))
            effective_potency = spell_effect_potency(state,target,definition,potency)
            value = (0.0 if effective_potency == 0 and not standing_hazard else 0.5
                if type(spell) is PcImprovisedSpell and spell.effect is not PettyEffect.DAMAGE else
                _damage_value(state,spell,enemy,effective_potency,conditions=conditions))
            if spell is PcSpellId.MIND_RAZOR and effective_potency:
                from towr.domain.pc_illusion_spell_models import mind_razor_blocked
                from towr.domain.pc_actor_models import pc_actor_injury
                view,recipient = _magic_body_view(state,enemy)
                if mind_razor_blocked(view,recipient):
                    value = 0.
                elif not pc_actor_injury(view,recipient).conditions.has(Condition.BROKEN):
                    value += .55
            values.append((enemy,value))
        if target_priority is None and type(spell) is not PcImprovisedSpell:values.sort(key=lambda item:-item[1])
        if spell is PcSpellId.FIRE_BREATH and state.battlefield is not None:
            spatial=state.battlefield.spatial
            zones=tuple(dict.fromkeys(spatial.placement_for(target).zone_id for target,_ in values))
            groups=tuple(tuple(item for item in values if spatial.placement_for(item[0]).zone_id == zone)[:quota]
                for zone in zones)
            selected=max(groups,key=lambda group:sum(value for _,value in group),default=())
        else:
            selected = values[:quota]
        utility = sum(value for _,value in selected)
        if standing_hazard and not selected:
            utility = 0.5
        if utility > best.value+1e-12 or only_spell is not None and (selected or standing_hazard):
            best = SpellChoice(spell, tuple(target for target,_ in selected), utility)
    return best


def _wind_blast_plan(state, actor, definition, potency, maximum_targets, committed_zones, *, recast=False):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_side
    from towr.domain.pc_formal_spell_scene_models import wind_blast_areas, wind_blast_occupants
    from towr.domain.pc_bilocation_combat import parked_bilocation_bodies
    side = pc_actor_side(state,actor)
    parked = {body: (owner, conditions) for owner, body, conditions in parked_bilocation_bodies(state)}
    best = SpellChoice(value=float('-inf'))
    from towr.domain.pc_platter_models import platter_violent_targets
    for zones in wind_blast_areas(state,actor,potency,committed_zones):
        targets = platter_violent_targets(state,actor,wind_blast_occupants(state,zones,origin=actor))
        if (not targets and not recast) or maximum_targets is not None and len(targets)>maximum_targets:
            continue
        value = 0.
        for body in targets:
            target, conditions = parked[body] if body in parked else (body, pc_actor_injury(state,body).conditions)
            if spell_effect_potency(state,target,definition,potency) and not conditions.has(Condition.PRONE):
                value += 0.75 if pc_actor_side(state,target) is not side else -0.75
        if value > best.value:
            best = SpellChoice(PcSpellId.WIND_BLAST,targets,value,zones)
    return best if best.spell is not None else SpellChoice()


def _combustion_plan(state, actor, enemies, definition, potency, target_priority, *, recast=False):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_formal_spell_scene_models import combustible_objects_in_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    candidates = []
    from towr.domain.pc_bilocation_combat import physical_spell_targets, parked_bilocation_bodies
    parked = {body:(owner,conditions) for owner,body,conditions in parked_bilocation_bodies(state)}
    from towr.domain.pc_platter_models import platter_violent_targets
    for target in platter_violent_targets(state,actor,physical_spell_targets(state,enemies,origin=actor,reachable=True)):
        if target_priority is not None and target not in target_priority:
            continue
        if state.battlefield is not None and battlefield_range(state.battlefield,actor,target) in (
                RangedWeaponRange.LONG,RangedWeaponRange.EXTREME):
            continue
        owner,conditions = parked[target] if target in parked else (target,pc_actor_injury(state,target).conditions)
        effective = spell_effect_potency(state,owner,definition,potency)
        increase = (effective-conditions.magical_fire_hazard_rating
            if not conditions.immunity(Condition.ABLAZE) else 0)
        if increase > 0 or recast:
            candidates.append((target,0.5*increase))
    candidates.extend((row.id,0.25) for row in combustible_objects_in_range(state,actor,potency)
        if target_priority is None or row.id in target_priority)
    if not candidates:
        return SpellChoice()
    target,value=max(candidates,key=lambda row:row[1])
    return SpellChoice(PcSpellId.SPONTANEOUS_COMBUSTION,(target,),value)


def talent_spell_potency_modifiers(talents: tuple[AcquiredTalent,...]) -> tuple[SpellPotencyModifier,...]:
    """A passive acquired Talent affects cast spells, including when Drained.

    This contributes to each actual target's K1 Potency request. It is not a
    blanket immunity to magic or a modifier for raw Miscast consequences.
    """
    from towr.domain.talent_catalog import TalentId
    from towr.rules.stone_troll import magic_resistance_spell_potency_modifier
    from towr.domain.talent_models import has_talent
    if has_talent(talents,TalentId.MAGIC_RESISTANCE):
        return (magic_resistance_spell_potency_modifier(),)
    return ()


def complete_pc_casting(state, test, decline, glorious, *, request_override=None):
    from towr.rules.casting_test_resolution import _complete_casting_test
    from towr.rules.casting_action_execution import (_complete_casting_attempt_after_test,
        resolve_casting_action_post_test, prepare_casting_action_miscast)
    if request_override is not None:
        from towr.domain.pc_countercasting_models import PcCastingWindow
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        if type(state.casting_window) is not PcCastingWindow or state.casting_window.start.request != request_override:
            raise ValueError('a frozen Casting source requires its actual native window')
        validate_pc_melee_source_types(request_override,state.casting_window.start.request)
    request = build_pc_casting_request(state) if request_override is None else request_override
    from towr.domain.pc_taal_ring_models import is_ring_cast,casting_source_level,ring_casting_intent
    ring=is_ring_cast(request.casting_request)
    level = casting_source_level(state,request.actor_id,request.casting_request)
    casting = _complete_casting_test(request.casting_request,test)
    counter=(state.casting_window.reactions[-1].comparison
        if request_override is not None and state.casting_window.reactions else None)
    execution = _complete_casting_attempt_after_test(request,casting,countercasting=counter,
        fate_glorious=glorious if counter is not None else None,
        physical_opposition=state.casting_window.opposition if request_override is not None else None)
    post_pool = (counter.state if counter is not None else
        replace(casting.state,miscast_dice=casting.state.miscast_dice+casting.miscast_dice_added))
    post_pool = execution.apply_physical_opposition(post_pool)
    from towr.domain.pc_casting_intent_models import prepare_casting_intent,committed_spell_plan
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    intent=(state.casting_window.start.intent if request_override is not None else
        ring_casting_intent(state,request.actor_id,request.casting_request.test)[0] if ring else
        prepare_casting_intent(state,request.actor_id,request.casting_request.lore_id,
            actor_willpower_test(state,request.actor_id,request.casting_request.test.id,casting=True))[0])
    options=dict(maximum_targets=1 if test.honour_bound is not None else None,
        available_successes=post_pool.casting_successes)
    if ring:
        choice=spell_plan(state,request.actor_id,post_pool.latest_casting_roll_successes,
            lore_id='battle_magic',only_spell=PcSpellId.OAKEN_SHIELD,
            target_priority=intent.target_priority,ring_cast=True,**options)
    elif intent is None:
        choice=spell_plan(state,request.actor_id,post_pool.latest_casting_roll_successes,
            lore_id=request.casting_request.lore_id,**options)
    else:
        choice=committed_spell_plan(state,request.actor_id,post_pool.latest_casting_roll_successes,intent,**options)
    spell,targets=choice.spell,choice.targets
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_injury
    from towr.domain.pc_bilocation_combat import bilocation_can_release
    if (request.actor_id not in pc_active_actor_ids(state)
            or not bilocation_can_release(state,request.actor_id)
            or pc_actor_injury(state,request.actor_id).conditions.has(Condition.DEFENCELESS)):
        spell,targets=None,()
    from towr.domain.pc_spatial_illusion_models import spatial_illusion_definition
    definition = spatial_illusion_definition(state,request.actor_id,spell,
        use_ashur=intent is not None and intent.use_ashur) if spell is not None else None
    from towr.domain.pc_arcane_casting_models import staff_of_power_bonus
    selection = (CastingSpellSelection(definition.rule_id,definition.lore_id,definition.casting_value,
        potency_bonus=0 if ring else staff_of_power_bonus(state,request.actor_id))
        if definition is not None else None)
    decision = None if post_pool.miscast_dice > level else CastingDecisionRequest(
        request.id+':decision',request.actor_id,post_pool,level,
        CastingChoice.CAST if selection is not None else CastingChoice.WAIT,selection)
    post = resolve_casting_action_post_test(CastingActionPostTestRequest(request.id+':post',execution,
        level,decision))
    preparation = None
    if post_pool.miscast_dice > level:
        preparation = prepare_casting_action_miscast(CastingActionMiscastPreparationRequest(
            request.id+':miscast',post, MiscastPreparationRequest(request.id+':prepare',
                post.miscast_pool.roll_request,post.state,selection)))
    casts = preparation.preparation.follow_ups if preparation is not None else post.decision.follow_ups
    source = next((value for value in casts if isinstance(value,SpellCastRequest)),None)
    resolved = None
    origin = None
    if source is not None:
        preflight, resolved = resolve_native_spell_release(state, request.id, source, definition, choice)
        origin = spell_release_lifetime(state, choice.spell, preflight, resolved, preparation or post, execution.state)
    return PcCastingProof(request,execution,post,preparation,spell if source is not None else None,
        resolved,decline,glorious,ongoing_origin=origin,intent=intent,
        wind_zones=choice.wind_zones if source is not None else ())


def resolve_native_spell_release(state, source_id, source, definition, choice):
    from towr.domain.pc_spatial_illusion_models import BEAST
    from towr.rules.spell_target_preflight import resolve_spell_target_preflight
    from towr.rules.spell_cast_execution import resolve_spell_cast_targets

    spell, targets = choice.spell, choice.targets
    from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    owners = bilocation_body_owners(state)
    if spell is PcSpellId.SPONTANEOUS_COMBUSTION:
        object_ids = {row.id for row in state.source.battlefield.combustible_objects} if state.source.battlefield else set()
        kind = SpellTargetKind.OBJECT if targets[0] in object_ids else SpellTargetKind.CREATURE
        definition = replace(definition,target_kind=kind)
    affected = tuple(IdentifiedSpellTarget(target,() if definition.target_kind is SpellTargetKind.OBJECT
        or spell in (BEAST,PcSpellId.SHIMMERING_TWIN,PcSpellId.PLAGUE_OF_RUST,PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.THROW_VOICE,
            PcSpellId.THE_DWELLERS_BELOW,PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.FOETID_WHIRLPOOL,PcSpellId.SEANCE_OF_THE_STOLEN_VOICE,*ENVIRONMENT_SPELLS)
        else _magic_potency_modifiers(state,owners.get(target,target)))
        for target in targets)
    if spell is PcSpellId.WIND_BLAST:
        subject = choice.wind_zones[0]
    elif choice.zone_id is not None:
        subject = choice.zone_id
    elif type(spell) is PcImprovisedSpell and spell.area_effect:
        subject = petty_spell_area(state,spell)[0]
    else:
        subject = ((state.battlefield.spatial.placement_for(targets[0]).zone_id
            if state.battlefield is not None else state.source.facts.zone_id)
            if spell in (PcSpellId.FIRE_BREATH,PcSpellId.FLEETFOOT,PcSpellId.RALLY,
                PcSpellId.CURSE_OF_COWARDLY_FLIGHT) else targets[0])
    preflight_request=SpellTargetPreflightRequest(source_id+':preflight',source,
        definition,subject,definition.target_kind,True,affected)
    preflight = resolve_spell_target_preflight(preflight_request)
    resolved = resolve_spell_cast_targets(preflight.execution_request)
    return preflight_request, resolved


def spell_release_lifetime(state, spell, preflight, resolved, action, clock):
    from towr.domain.ongoing_spell_models import OngoingSpellInstance

    if (spell is not PcSpellId.FRIENDLY_FACE and (spell is PcSpellId.DESTROY_UNDEAD
            or preflight.definition.duration in (SpellDuration.INSTANT, SpellDuration.PERMANENT))):
        return None
    from towr.domain.pc_actor_models import pc_retained_activation_order
    order = pc_retained_activation_order(state,clock,tuple(row.entity_id for row in clock.participants))
    source = preflight.source
    return OngoingSpellLifetimeOrigin(OngoingSpellInstance(source.resolution_id + ':ongoing',
        state.source.id, preflight, resolved), action, order)


def casting_pending(proof, state):
    spell_source = (proof.preparation.preparation.follow_ups if proof.preparation is not None
        else proof.post_test.decision.follow_ups)
    tasks = spell_release_tasks(proof, state)
    roll = next((value for value in spell_source if isinstance(value, MiscastRollRequest)), None)
    return PcMagicPending(proof.actor_id, proof.source_id, tasks, roll) if tasks or roll is not None else None


def spell_release_tasks(proof, state):
    tasks = ()
    if proof.targets is not None and proof.spell_id in DAEMONOLOGIST_SPELLS:
        from towr.domain.pc_daemonologist_magic_models import daemonologist_release_tasks
        tasks=daemonologist_release_tasks(proof,state)
    elif proof.targets is not None and proof.spell_id in TROLL_HAG_SPELLS:
        from towr.domain.pc_troll_hag_models import troll_hag_release_tasks
        tasks=troll_hag_release_tasks(proof,state)
    elif proof.targets is not None and proof.spell_id in BRAY_SPELLS:
        from towr.domain.pc_bray_magic_models import bray_release_tasks
        tasks=bray_release_tasks(proof,state)
    elif proof.targets is not None and proof.spell_id in GREENSKIN_SPELLS:
        from towr.domain.pc_greenskin_magic_models import greenskin_release_tasks
        tasks=greenskin_release_tasks(proof,state)
    elif proof.targets is not None and proof.spell_id is PcSpellId.DESTROY_UNDEAD:
        from towr.domain.pc_bilocation_combat import bilocation_body_owners
        from towr.domain.pc_necromancy_models import destroy_undead_kind
        owners = bilocation_body_owners(state)
        planned = []
        for effect in proof.targets.follow_ups:
            actor = owners.get(effect.target_id, effect.target_id)
            kind = destroy_undead_kind(state, actor)
            if kind is None:
                raise ValueError('Destroy Undead lost its actual confirmed recipient')
            value = pc_spell_damage(proof.spell_id, effect.potency, False) if kind is PcMagicTaskKind.DAMAGE else 0
            planned.append(PcMagicTask(effect.resolution_id, kind, effect.target_id, value))
        tasks = tuple(planned)
    elif proof.targets is not None and proof.spell_id is PcSpellId.RALLY:
        tasks=tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.RALLY,effect.target_id)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id in (PcSpellId.MORRS_APPARITION,PcSpellId.THROW_VOICE):
        kind = (PcMagicTaskKind.APPARITION if proof.spell_id is PcSpellId.MORRS_APPARITION
            else PcMagicTaskKind.THROW_VOICE)
        tasks = tuple(PcMagicTask(effect.resolution_id,kind,effect.target_id) for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.THE_FINAL_ACT:
        tasks = tuple(PcMagicTask(effect.resolution_id, PcMagicTaskKind.FINAL_ACT, effect.target_id)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id in (PcSpellId.CURSE_OF_YEARS, PcSpellId.SEANCE_OF_THE_STOLEN_VOICE):
        kind = (PcMagicTaskKind.CURSE_OF_YEARS if proof.spell_id is PcSpellId.CURSE_OF_YEARS
            else PcMagicTaskKind.SEANCE)
        tasks = tuple(PcMagicTask(effect.resolution_id,kind,effect.target_id,effect.potency)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.SPECTRAL_STEED:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.SPECTRAL_STEED,effect.target_id)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.RAISE_THE_DEAD:
        tasks = tuple(PcMagicTask(effect.resolution_id, PcMagicTaskKind.RAISE_DEAD, effect.target_id, effect.potency)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.CURSE_OF_COWARDLY_FLIGHT:
        from towr.domain.pc_cowardly_flight_models import cowardly_flight_tasks
        tasks = cowardly_flight_tasks(state, proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION:
        from towr.domain.pc_npc_necromancy_models import npc_desiccation_tasks
        tasks=npc_desiccation_tasks(state,proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id in NPC_HEAL_SPELLS:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.NPC_NECROMANCY_HEAL,effect.target_id,effect.potency)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.STAUNCH:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.STAUNCH,effect.target_id,effect.potency)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.SMASH:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.SMASH_OBJECT,effect.target_id,effect.potency)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.PLAGUE_OF_RUST:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.RUST_OBJECT,effect.target_id,effect.potency)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.PIT_OF_DESPAIR:
        from towr.domain.pc_bilocation_combat import bilocation_body_owners
        owners = bilocation_body_owners(state)
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.PIT_RESISTANCE,effect.target_id,
            effect.potency,pit_caster_id=proof.actor_id,pit_round=state.round_state.round_number,
            pit_monstrosity=_is_monstrosity(state,owners.get(effect.target_id,effect.target_id))) for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.SPONTANEOUS_COMBUSTION:
        objects = () if state.source.battlefield is None else state.source.battlefield.combustible_objects
        if proof.targets.follow_ups:
            effect,=proof.targets.follow_ups
            if any(row.id==effect.target_id for row in objects):
                tasks = (PcMagicTask(effect.resolution_id,PcMagicTaskKind.IGNITE_OBJECT,effect.target_id),)
            else:
                tasks = (PcMagicTask(effect.resolution_id,PcMagicTaskKind.SPELL_CONDITION,effect.target_id,
                    spell_condition=Condition.ABLAZE,spell_condition_rule_id=effect.spell_rule_id,
                    fire_hazard_rating=effect.potency),)
    elif proof.targets is not None and proof.spell_id is PcSpellId.WIND_BLAST:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.SPELL_CONDITION,effect.target_id,
            spell_condition=Condition.PRONE,spell_condition_rule_id=effect.spell_rule_id)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.MIND_RAZOR:
        from towr.domain.pc_illusion_spell_models import mind_razor_tasks
        tasks = mind_razor_tasks(state,proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id is PcSpellId.FIREBALL:
        from towr.domain.pc_bilocation_combat import bilocation_body_owners
        owners = bilocation_body_owners(state)
        effects=proof.targets.follow_ups
        prone=tuple(PcMagicTask(effect.resolution_id+':prone',PcMagicTaskKind.SPELL_CONDITION,effect.target_id,
            spell_condition=Condition.PRONE,spell_condition_rule_id=effect.spell_rule_id)
            for effect in effects if not _is_monstrosity(state,owners.get(effect.target_id,effect.target_id)))
        damage=tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.DAMAGE,effect.target_id,amount)
            for effect in effects if (amount := _effective_spell_damage(state,proof.spell_id,
                effect.target_id,effect.potency)))
        tasks=(*prone,*damage)
    elif proof.targets is not None and type(proof.spell_id) is PcImprovisedSpell and proof.spell_id.effect is PettyEffect.STAGGER:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.STAGGER,effect.target_id)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and type(proof.spell_id) is PcImprovisedSpell and proof.spell_id.effect in (
            PettyEffect.CONDITION, PettyEffect.DAMAGE):
        tasks = _improvised_impact_tasks(proof, state)
    elif (proof.targets is not None and type(proof.spell_id) is PcImprovisedSpell
            and proof.spell_id.effect is PettyEffect.HAZARD and (not proof.spell_id.hazard.triggers
                or PettyHazardTrigger.APPEARANCE in proof.spell_id.hazard.triggers)):
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.SPELL_HAZARD,effect.target_id,
            spell_hazard=proof.spell_id.hazard,hazard_cast_id=proof.source_id,
            hazard_defeat_disposition=proof.spell_id.hazard.profile_defeat_disposition,
            hazard_rule_id=effect.spell_rule_id)
            for effect in proof.targets.follow_ups)
    elif proof.targets is not None and proof.spell_id in (PcSpellId.LIGHTNING_BLAST,PcSpellId.FIRE_BREATH):
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.DAMAGE,effect.target_id,amount)
            for effect in proof.targets.follow_ups
            if (amount := _effective_spell_damage(state,proof.spell_id,
                effect.target_id,effect.potency)))
    if tasks and (proof.spell_id in (PcSpellId.FIREBALL,PcSpellId.FIRE_BREATH,PcSpellId.WIND_BLAST,PcSpellId.DESTROY_UNDEAD,
            PcSpellId.PIT_OF_DESPAIR,PcSpellId.SPONTANEOUS_COMBUSTION,PcSpellId.CURSE_OF_YEARS,PcSpellId.RALLY,
            PcSpellId.LIGHTNING_BLAST,PcSpellId.MIND_RAZOR,PcSpellId.CURSE_OF_COWARDLY_FLIGHT,PcSpellId.STAUNCH,
            PcSpellId.MORRS_APPARITION,PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION,*NPC_HEAL_SPELLS,*GREENSKIN_SPELLS,*BRAY_SPELLS,*TROLL_HAG_SPELLS,*DAEMONOLOGIST_SPELLS)
            or type(proof.spell_id) is PcImprovisedSpell):
        from towr.domain.pc_bilocation_combat import freeze_bilocation_spell_tasks
        tasks = freeze_bilocation_spell_tasks(state,tasks)
    return tasks


def _improvised_impact_tasks(proof, state):
    spell = proof.spell_id
    conditions = spell.conditions
    tasks = []
    for effect in proof.targets.follow_ups:
        effect_id, target = effect.resolution_id, effect.target_id
        if spell.effect is PettyEffect.DAMAGE:
            amount = _effective_spell_damage(state, spell, target, effect.potency)
            if amount:
                tasks.append(PcMagicTask(effect_id, PcMagicTaskKind.DAMAGE, target, amount,
                    wound_die_rule_id=effect.spell_rule_id if spell.extra_wound_die else None))
                tasks.extend(PcMagicTask(f'{effect_id}:extra-wound:{index}', PcMagicTaskKind.RANDOM_WOUND,
                    target, spell_effect_id=effect_id) for index in range(1, spell.additional_wounds + 1))
        for condition in conditions:
            identifier = (effect_id if spell.effect is PettyEffect.CONDITION and len(conditions) == 1
                else f'{effect_id}:condition:{condition.condition.value}')
            if condition.condition is Condition.STAGGERED:
                tasks.append(PcMagicTask(identifier, PcMagicTaskKind.STAGGER, target, spell_effect_id=effect_id))
                continue
            tasks.append(PcMagicTask(identifier, PcMagicTaskKind.SPELL_CONDITION, target,
                spell_condition=condition.condition, spell_duration=spell.duration,
                spell_condition_rule_id=effect.spell_rule_id,
                spell_effect_id=effect_id if identifier != effect_id else None))
    return tuple(tasks)


def _taal_source_switch_miscast(state,actor,magic):
    """The shared reserve exceeds the capacity of the next actual source."""
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_taal_ring_models import TAAL_RING_RULE_ID
    from towr.domain.magic_models import MiscastPoolOutcome,MiscastPoolResolutionResult
    from towr.rules.miscast_resolution import prepare_miscast
    source_id=pc_melee_action_id(state,actor)+':ring-source-switch'
    identifier=source_id+':pool'
    roll=MiscastRollRequest(identifier,source_id,actor,magic.miscast_dice,rule_id=TAAL_RING_RULE_ID)
    result=MiscastPoolResolutionResult(identifier,actor,magic,magic.miscast_dice,0,
        MiscastPoolOutcome.MISCAST_TRIGGERED,roll,(TAAL_RING_RULE_ID,))
    preparation=prepare_miscast(MiscastPreparationRequest(identifier+':prepare',roll,magic))
    return PcMagicInterruptionProof(actor,source_id,result,preparation)


def expected_magic_interruption(state):
    from towr.domain.pc_ongoing_spell_models import expected_ongoing_miscast
    if (state.casting_window is not None or state.ongoing_dispel_window is not None
            or expected_ongoing_miscast(state) is not None):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.magic_models import MiscastPoolIncreaseRequest,MiscastPoolIncreaseSourceKind,MiscastPoolResolutionRequest
    from towr.rules.casting_interruption_resolution import resolve_skipped_casting_test_after_action
    from towr.rules.miscast_pool_resolution import resolve_miscast_pool_increase
    from towr.rules.miscast_resolution import prepare_miscast
    turn = state.round_state.active_turn
    if turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if turn.actor_id not in (*state.source.pc_activation_order,*pc_npc_actor_ids(state)):
        return None
    from towr.domain.pc_magic_actor_models import actor_magic_capable,actor_magic_state,actor_wizard_level
    from towr.domain.pc_actor_models import pc_actor_injury
    if not actor_magic_capable(state,turn.actor_id):
        return None
    magic=actor_magic_state(state,turn.actor_id)
    injury=pc_actor_injury(state,turn.actor_id)
    from towr.domain.pc_taal_ring_models import actor_ring,selected_taal_ring_cast
    from towr.domain.turn_models import ImproviseKind
    if (actor_ring(state,turn.actor_id) is not None and turn.action_slots
            and not turn.action_slots[-1].closed
            and turn.action_slots[-1].declaration.improvise_kind is ImproviseKind.SPELL):
        ring=selected_taal_ring_cast(state) is not None
        level=2 if ring else actor_wizard_level(state,turn.actor_id)
        if magic.miscast_dice>level:
            return _taal_source_switch_miscast(state,turn.actor_id,magic)
    if (magic.casting_lore_id is None and not magic.ring_casting_active) or injury_is_defeated(injury):
        return None
    from towr.domain.pc_casting_choice_models import expected_casting_abandonment
    abandonment = expected_casting_abandonment(state)
    if abandonment is not None:
        return abandonment
    receipt = turn.action_slots[-1].execution if turn.action_slots else None
    if turn.action_slots and receipt is None:return None
    if receipt is None and not injury.conditions.has(Condition.DEFENCELESS):
        return None
    casting=receipt is not None and receipt.declaration.improvise_kind is ImproviseKind.SPELL
    from towr.domain.pc_taal_ring_models import is_ring_cast,ring_casting_state
    from towr.domain.pc_countercasting_models import PcCastingTestProof
    used_ring=casting and any(type(proof) is PcCastingTestProof
        and proof.request.id==receipt.id and is_ring_cast(proof.request.casting_request) for proof in state.history)
    source_id = receipt.id if receipt is not None else pc_melee_action_id(state,turn.actor_id)+':incapacitated'
    consumed = tuple(p.source_action_id for p in state.history if type(p) is PcMagicInterruptionProof)
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
    consumed=(*consumed,*(p.result.action.id for p in state.history
        if type(p) is PcOngoingDispelCommitProof and p.skipped_casting is not None))
    ordinary_skipped=magic.casting_lore_id is not None and (not casting or used_ring) and source_id not in consumed
    ring_source=source_id+':ring'
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    ring_skipped=magic.ring_casting_active and not used_ring and ring_source not in consumed and active_bilocation_channel(state) is None
    if not ordinary_skipped and not ring_skipped:return None
    from towr.domain.pc_demigryph_models import build_pc_demigryph_strike
    if build_pc_demigryph_strike(state) is not None:return None
    ring=not ordinary_skipped
    if ring:
        source_id=ring_source
        magic=ring_casting_state(magic)
    level=2 if ring else actor_wizard_level(state,turn.actor_id)
    identifier = source_id+':skipped-casting'
    if magic.miscast_dice>level:
        from towr.domain.pc_magic_actor_models import actor_magic_state
        return _taal_source_switch_miscast(state,turn.actor_id,actor_magic_state(state,turn.actor_id))
    if receipt is not None and not casting and not ring:
        result = resolve_skipped_casting_test_after_action(SkippedCastingTestAfterActionRequest(
            identifier,turn.actor_id,receipt,magic,level,consumed))
        pool = result.miscast_pool
    else:
        source = MiscastPoolIncreaseRequest(identifier+':increase',turn.actor_id,1,
            MiscastPoolIncreaseSourceKind.ACTION,source_id,'RULE-MAGIC-004:skipped-casting-test')
        result = pool = resolve_miscast_pool_increase(MiscastPoolResolutionRequest(
            identifier,source,magic,level))
    prepared = (prepare_miscast(MiscastPreparationRequest(identifier+':prepare',pool.roll_request,pool.state))
        if pool.roll_request is not None else None)
    return PcMagicInterruptionProof(turn.actor_id,source_id,result,prepared,ring_interruption=ring)


def _miscast_tasks_for_state(state, entry, source_id, caster_id):
    """Snapshot actual subjects by role and the printed PG159 range.

    A retained allied animal is a profile NPC, not a PC injury/Fate owner.
    Mounted pairs stay one target. Original roster order is kept, followed by
    actually present companions and arrivals at the time of the Miscast roll.
    """
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_npc_snapshot
    ordered = pc_active_actor_ids(state)
    live = frozenset(ordered)
    party=tuple(actor for actor in state.source.pc_activation_order
        if actor in live or actor==caster_id)
    npcs=(*tuple(actor for actor in state.source.npc_activation_order if actor in live or actor==caster_id),
        *tuple(row.snapshot.state.actor_id for row in state.companions
            if row.snapshot.state.actor_id in live))
    npcs = tuple(dict.fromkeys((*npcs, *(actor for actor in (*ordered,caster_id)
        if actor not in state.source.pc_activation_order))))
    from towr.domain.pc_bilocation_combat import bilocation_body_targets, parked_bilocation_bodies
    bodies = {}
    for owner, parked, _ in parked_bilocation_bodies(state):
        if owner in party:
            party = (*party, parked)
        elif owner in npcs:
            npcs = (*npcs, parked)
        else:
            continue
        bodies.update(bilocation_body_targets(state,owner))
    own_bodies = tuple(body_id for body_id,target in bodies.items() if target.effect.caster_id == caster_id)
    if entry is MiscastTableEntryId.SPELL_RECAST:
        tasks = tuple(PcMagicTask(f'{source_id}:recast:{index}', PcMagicTaskKind.MISCAST_RECAST, body)
            for index, body in enumerate(own_bodies or (caster_id,)))
    elif entry is MiscastTableEntryId.FASCINATING_RIFT:
        from towr.domain.pc_fascinating_rift_models import fascinating_rift_declaration
        if fascinating_rift_declaration(state, caster_id) is None:
            return None
        tasks = tuple(PcMagicTask(f'{source_id}:rift:{index}', PcMagicTaskKind.MISCAST_FASCINATING_RIFT, body)
            for index, body in enumerate(own_bodies or (caster_id,)))
    elif entry is MiscastTableEntryId.DAEMON_RIFT:
        from towr.domain.pc_daemon_rift_models import daemon_rift_declaration
        if daemon_rift_declaration(state, caster_id) is None:
            return None
        tasks = tuple(PcMagicTask(f'{source_id}:daemon:{index}', PcMagicTaskKind.MISCAST_DAEMON, body)
            for index, body in enumerate(own_bodies or (caster_id,)))
    else:
        from towr.domain.pc_spatial_miscast_models import spatial_miscast_supported
        tasks = pc_spatial_miscast_tasks(entry,source_id,own_bodies or (caster_id,),party,npcs,state.battlefield,
            enable_spatial_effect=spatial_miscast_supported(state,entry))
    if entry is MiscastTableEntryId.ARCANE_SPILL:
        from towr.domain.pc_arcane_spill_models import arcane_spill_manifestation, studied_magic_lores
        from towr.domain.pc_magic_actor_models import actor_wizard
        wizard = actor_wizard(state, caster_id)
        scene = state.source.battlefield
        declaration = None if scene is None else next(
            (row for row in scene.arcane_spills if row.caster_id == caster_id), None)
        facts = (state.source.participant(caster_id).talent_facts if caster_id in state.source.pc_activation_order
            else pc_actor_npc_snapshot(state,caster_id).definition.talent_facts)
        lores = studied_magic_lores(wizard,facts)
        tasks = tuple(replace(task, arcane_spill=arcane_spill_manifestation(
            state, task.target_id, declaration, lores)) if task.kind is PcMagicTaskKind.NOTE else task
            for task in tasks)
    if entry is MiscastTableEntryId.UNNATURAL_WIND:
        from towr.domain.resolution_models import TargetInjuryPolicy
        tasks = tuple(task for task in tasks if task.target_id in party
            or pc_actor_npc_snapshot(state,bodies[task.target_id].effect.caster_id
                if task.target_id in bodies else task.target_id).definition.injury_policy is not TargetInjuryPolicy.MONSTROSITY)
    if tasks is not None:
        from towr.domain.pc_platter_models import platter_violent_targets
        protected = frozenset(platter_violent_targets(state,caster_id,tuple(task.target_id for task in tasks)))
        tasks = tuple(task for task in tasks
            if task.target_id in protected or task.target_id in own_bodies)
    if bodies and tasks is not None:
        tasks = tuple(replace(task,target_id=bodies[task.target_id].effect.caster_id,
            bilocation_target=None if task.kind is PcMagicTaskKind.FELLOWSHIP_GRIM else bodies[task.target_id])
            if task.target_id in bodies else task for task in tasks)
    if entry is MiscastTableEntryId.HIDEOUS_STENCH:
        quality = next(task for task in tasks if task.kind is PcMagicTaskKind.FELLOWSHIP_GRIM)
        tasks = (*(task for task in tasks if task.kind is PcMagicTaskKind.STENCH_RESPONSE), quality)
    return tasks


def pc_magic_unsupported(state):
    pending = state.magic_pending
    if pending is None or pending.miscast_roll is None or pending.tasks or state.pending or state.pending_wound is not None:
        return None
    roll = pending.miscast_roll
    if _miscast_tasks_for_state(state,roll.entry.id,roll.request_id+':effect',pending.caster_id) is None:
        return PcMagicUnsupported(pending.caster_id,roll.request_id,roll.entry.id.value,roll.total)
    return None


class _ReplayD10:
    def __init__(self, values):
        self.values, self.index = tuple(values), 0
    def randint(self, lower, upper):
        if self.index == len(self.values):
            raise ValueError('magic proof omitted required random dice')
        value = self.values[self.index]
        self.index += 1
        if type(value) is not int or not lower <= value <= upper:
            raise ValueError('magic proof contains a malformed random die')
        return value
    def exhausted(self):
        if self.index != len(self.values):
            raise ValueError('magic proof added unrelated random dice')


def _magic_profile_defeat(state,target,*,task=None):
    """Use a real, unambiguous GM fact; a Miscast never fabricates an attacker."""
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_trained_pet_models import pc_pet
    if pc_companion(state,target) is not None or pc_pet(state,target) is not None:
        return None,None
    decisions=tuple(decision for member in state.source.party for decision in member.defeat_decisions
        if decision.target_id==target)+tuple(decision for decision in state.source.npc_defeat_decisions
            if decision.target_id==target)
    phase=state.magic_pending
    caster=phase.caster_id
    task = phase.tasks[0] if task is None else task
    if task.hazard_defeat_disposition is not None:
        return None,task.hazard_defeat_disposition
    from towr.domain.pc_daemon_rift_models import daemon_defeat_disposition
    if (disposition := daemon_defeat_disposition(state, caster, target)) is not None:
        return None, disposition
    from towr.domain.pc_whistleblower_models import whistleblower_defeat_disposition
    if (disposition := whistleblower_defeat_disposition(state, caster, target)) is not None:
        return None, disposition
    from towr.domain.pc_raise_dead_models import raised_skeleton, skeleton_defeat_decision
    if raised_skeleton(state,target) is not None:
        decision = skeleton_defeat_decision(state,caster,target)
        return decision, decision.disposition
    # A real harmful spell has an identified Wound causer and keeps that
    # actor's explicit disposition, even if another PC would choose differently.
    # Environmental/self Miscasts still require an unambiguous separate fact.
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    actual_cast=next((proof for proof in reversed(completed_casting_proofs(state.history))
        if proof.source_id==(task.hazard_cast_id or phase.spell_source_id) and proof.targets is not None
        and any((effect.resolution_id==(task.spell_effect_id or task.id) or
                task.kind is PcMagicTaskKind.SPELL_HAZARD_WOUND
                and effect.resolution_id+':hazard-harm'==task.id
                or task.kind is PcMagicTaskKind.STAGGER
                and effect.resolution_id+':hazard:staggered'==task.id)
            and (effect.target_id==target or task.bilocation_target is not None
                and task.bilocation_target.effect.caster_id==target)
            for effect in proof.targets.follow_ups)),None)
    if actual_cast is not None and type(actual_cast.spell_id) is PcImprovisedSpell:
        disposition = actual_cast.spell_id.profile_defeat_disposition
        if disposition is not None:
            return None,disposition
    if actual_cast is not None and actual_cast.spell_id is PcSpellId.DESTROY_UNDEAD:
        from towr.domain.pc_summon_defeat_models import summon_attack_pair, _outcome
        if summon_attack_pair(state,caster,target):
            return None,_outcome(state,caster,target)
    if actual_cast is not None and actual_cast.spell_id is PcSpellId.FIREBALL:
        from towr.domain.pc_summon_defeat_models import summon_attack_pair, _outcome
        if summon_attack_pair(state,caster,target):
            return None,_outcome(state,caster,target)
        if not any(decision.attacker_id==caster for decision in decisions):
            from towr.domain.nearby_profile_defeat_models import nearby_profile_defeat_source
            nearby=nearby_profile_defeat_source(state,phase.source_id,caster,target,defeated=True,exact_decision=None)
            if nearby is not None:
                return None,nearby.disposition
            dispositions={decision.disposition for decision in decisions if decision.gm_approved}
            if len(dispositions)==1:
                return None,next(iter(dispositions))
            if not any(row.target_id==target and not row.dead for row in state.morr_protections):
                return None,None
            raise ValueError('Fireball splash under Morr needs an actual GM disposition')
    from towr.domain.pc_hail_arrow_models import committed_hail_task
    if committed_hail_task(state,task) is not None:
        from towr.domain.pc_summon_defeat_models import summon_attack_pair, _outcome
        if summon_attack_pair(state,caster,target):
            return None,_outcome(state,caster,target)
        decision = next((value for value in decisions if value.attacker_id==caster
            and value.target_id==target and value.gm_approved),None)
        if decision is not None:
            return decision, decision.disposition
        from towr.domain.nearby_profile_defeat_models import nearby_profile_defeat_source
        nearby = nearby_profile_defeat_source(state,phase.source_id,caster,target,
            defeated=True,exact_decision=None)
        if nearby is not None:
            return None,nearby.disposition
        from towr.domain.pc_falling_models import falling_npc_disposition
        return None,falling_npc_disposition(state.source,target)
    from towr.domain.pc_screaming_skull_models import committed_skull_hit
    skull_hit = committed_skull_hit(state, task) is not None
    if skull_hit:
        from towr.domain.pc_summon_defeat_models import summon_attack_pair, _outcome
        if summon_attack_pair(state,caster,target):
            return None,_outcome(state,caster,target)
    if (actual_cast is not None or skull_hit) and caster!=target:
        decision=next((value for value in decisions if value.attacker_id==caster),None)
        if decision is None or not decision.gm_approved:
            raise ValueError('spell profile defeat requires its actual causer-approved GM disposition')
        return decision,decision.disposition
    dispositions={decision.disposition for decision in decisions if decision.gm_approved}
    if len(dispositions)!=1 or any(not decision.gm_approved for decision in decisions):
        raise ValueError('non-Attack magic profile defeat requires one unambiguous actual GM disposition for its target')
    decision=next((value for value in decisions if value.attacker_id==caster and caster!=target
        and caster in state.source.pc_activation_order),None)
    return decision,next(iter(dispositions))


def magic_effect_profile_wound_request(state, task=None):
    """The exact current profile Wound source shared with mortality receipts."""
    from towr.domain.injury_models import AdditionalProfileWound,ProfileWoundRequest,ProfileNpcType
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_oath_models import pc_oath_wound_options
    task=state.magic_pending.tasks[0] if task is None else task
    injury=pc_actor_injury(state,task.target_id)
    permission=None
    if injury.defeated:
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        ledger=next((row for row in state.morr_protections if row.target_id==task.target_id and not row.dead),None)
        if ledger is None:raise ValueError('further magical harm requires its actual living Profile protection')
        permission=MorrProfileHarmPermission(ledger,task.id+':wound')
    policy=ProfileNpcType(pc_actor_npc_snapshot(state,task.target_id).definition.injury_policy.value)
    extra=tuple(AdditionalProfileWound(m.rule_id,m.amount) for m in _magic_wound_dice(state,task)) if policy in (ProfileNpcType.BRUTE,ProfileNpcType.MONSTROSITY) else ()
    return ProfileWoundRequest(task.id+':wound',policy,
        injury,additional_wounds=extra,base_wounds=task.value if task.kind is PcMagicTaskKind.SPELL_HAZARD_WOUND else 1,
        negation_options=pc_oath_wound_options(state,task.target_id),living_profile_harm=permission,target_id=task.target_id)


def magic_effect_stagger_request(state, task=None):
    """The same actual Staggered source used by resolution and Faith ledgers."""
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
    from towr.domain.injury_models import AdditionalProfileWound
    task=state.magic_pending.tasks[0] if task is None else task
    injury=pc_actor_injury(state,task.target_id)
    is_pc=task.target_id in state.source.pc_activation_order
    policy=TargetInjuryPolicy.PLAYER if is_pc else pc_actor_npc_snapshot(state,task.target_id).definition.injury_policy
    from towr.domain.pc_npc_ability_models import pc_npc_stagger_defeat_spec
    minion_defeat=(None if is_pc else pc_npc_stagger_defeat_spec(
        pc_actor_npc_snapshot(state,task.target_id).definition))
    if minion_defeat is None:
        minion_defeat=undead_minion_stagger_defeat_spec(pc_undead_minion_source(state,task.target_id),task.target_id)
    from towr.domain.pc_flagellant_models import pc_flagellant_first_stagger_spec
    first=None if is_pc else pc_flagellant_first_stagger_spec(state,task.target_id)
    permission=None
    if type(injury) is ProfileInjuryState and injury.defeated:
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        ledger=next((row for row in state.morr_protections if row.target_id==task.target_id and not row.dead),None)
        if ledger is None:raise ValueError('further magical Stagger requires its actual living Profile protection')
        permission=MorrProfileHarmPermission(ledger,task.id+':wound')
    ground=magic_damage_ground_context(state,task)
    from towr.domain.pc_daemonologist_magic_models import summoning_stagger_effects
    after_ground,immunities=summoning_stagger_effects(state,task)
    from towr.domain.pc_npc_wound_models import brute_must_choose_wound
    return StaggerImpactRequest(task.id,task.target_id,policy,injury,
        ground.can_leave if ground is not None else False,ground.given_this_round if ground is not None else False,
        must_choose_wound=brute_must_choose_wound(state,task.target_id),
        minion_stagger_defeat=minion_defeat,
        wound_dice_modifiers=_magic_wound_dice(state,task) + actor_wound_dice_modifiers(state,task.target_id,actor_acquired_talents(state,task.target_id))
            if type(injury) is CharacterInjuryState else (),
        additional_profile_wounds=tuple(AdditionalProfileWound(m.rule_id,m.amount) for m in _magic_wound_dice(state,task))
            if policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY) else (),
        wound_negation_options=pc_oath_wound_options(state,task.target_id),living_profile_harm=permission,
        first_stagger_wound=first,after_give_ground_effects=after_ground,target_effect_immunities=immunities,
        bilocation_target=_magic_bilocation_reveal_target(state, task))


def _magic_bilocation_reveal_target(state, task):
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    active = current_bilocation_target(state, task.target_id)
    if task.bilocation_target is not None and active != task.bilocation_target:
        return None
    return active


def _magic_wound_dice(state,task):
    from towr.domain.injury_models import WoundDiceModifier
    modifiers = () if task.wound_die_rule_id is None else (WoundDiceModifier(task.wound_die_rule_id, 1),)
    pending = state.magic_pending
    if pending is None or task.kind not in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.STAGGER,
            PcMagicTaskKind.RANDOM_WOUND,PcMagicTaskKind.SPELL_HAZARD_WOUND):
        return modifiers
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    source = task.hazard_cast_id or pending.spell_source_id
    cast = next((row for row in reversed(completed_casting_proofs(state.history))
        if row.source_id == source and row.targets is not None and any(
            effect.resolution_id in (task.id,task.spell_effect_id)
            or task.id in (effect.resolution_id+':hazard-harm',effect.resolution_id+':hazard:staggered')
            for effect in row.targets.follow_ups)),None)
    from towr.domain.pc_hail_arrow_models import committed_hail_task
    hail = committed_hail_task(state,task)
    if cast is not None or hail is not None:
        from towr.domain.pc_npc_command_models import pass_sentence_wound_modifiers
        modifiers = (*modifiers,*pass_sentence_wound_modifiers(state,cast.actor_id if cast is not None else pending.caster_id))
    return modifiers


def _improvised_primary_wounded(state, effect_id):
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome

    for proof in reversed(state.history):
        if type(proof) is PcWoundCompletionProof and proof.completion.wound_result.request_id == effect_id + ':wound':
            return proof.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED
        if type(proof) is PcMagicEffectProof and proof.task.id == effect_id:
            result = proof.result.profile_wound if type(proof.result) is StaggerImpactResult else proof.result
            return type(result) is ProfileWoundResult and result.wounds_inflicted > 0
    return False


def magic_damage_ground_context(state, task):
    if task.kind is not PcMagicTaskKind.DAMAGE:
        return None
    from towr.domain.pc_trained_pet_models import pc_pet
    if pc_pet(state,task.target_id) is not None:return None
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.pc_hail_arrow_models import hail_task_shot
    hail = hail_task_shot(state,task)
    if hail is not None:
        return pc_give_ground_context(state,task.target_id,
            hail.actor_id if task.target_id != hail.actor_id else None, allow_friendly_source=True)
    from towr.domain.pc_screaming_skull_models import committed_skull_hit
    skull = committed_skull_hit(state, task)
    if skull is not None:
        return pc_give_ground_context(state,task.target_id,skull.order.caster_id)
    from towr.domain.pc_daemonologist_magic_models import summoning_ground_context
    summoning=summoning_ground_context(state,task)
    if summoning is not None:return summoning
    if not _is_monstrosity(state,task.target_id):
        return None
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    cast=next((row for row in reversed(completed_casting_proofs(state.history))
        if row.source_id==state.magic_pending.spell_source_id),None)
    if cast is None or cast.spell_id is not PcSpellId.FIREBALL:
        return None
    return pc_give_ground_context(state,task.target_id,cast.actor_id,allow_friendly_source=True)


def magic_hazard_test(state, task):
    from towr.domain.pc_falling_models import prepare_hazard_avoidance
    from towr.domain.pc_fire_spell_models import MUNDANE_FIRE_HAZARD_RULE_ID, fire_ward_potency
    from towr.domain.pc_oath_models import filter_honour_test
    from towr.domain.pc_vampire_weakness_models import vampire_fire_hazard_skill,vampire_fire_protected
    if task.hazard_rule_id == MUNDANE_FIRE_HAZARD_RULE_ID and (fire_ward_potency(state,task.target_id)
            or vampire_fire_protected(state,task.target_id)):
        return None
    if task.ambient_hazard_id is not None:
        from towr.domain.pc_elemental_weather_models import (
            WEATHER_HAZARD_RULE_ID, WATER_NEED_RULE_ID, weather_suppressed, water_need_met,
        )
        scene = state.source.battlefield
        if task.hazard_rule_id == WEATHER_HAZARD_RULE_ID:
            fact=next(row for row in scene.weather_hazards if row.id == task.ambient_hazard_id)
            from towr.domain.pc_elemental_weather_models import WeatherKind
            from towr.domain.pc_npc_psychology_models import actor_npc_support
            support=actor_npc_support(state,task.target_id)
            if weather_suppressed(state,fact) or fact.kind is WeatherKind.COLD and support is not None and support.ulrics_favour:
                return None
        from towr.domain.pc_undead_minion_models import undead_physiological_immunity
        if task.hazard_rule_id == WATER_NEED_RULE_ID and (undead_physiological_immunity(state,task.target_id) or water_need_met(state,
                next(row for row in scene.water_needs if row.id == task.ambient_hazard_id))):
            return None
    exposure=task.hazard_exposure()
    skill=vampire_fire_hazard_skill(state,task)
    if skill is not exposure.avoidance_skill:
        exposure=replace(exposure,avoidance_skill=skill)
    return filter_honour_test(prepare_hazard_avoidance(state,task.target_id,exposure,environmental=True))


def magic_condition_request(state,task,conditions):
    from towr.domain.condition_models import ConditionApplicationRequest
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    from towr.domain.pc_fire_spell_models import fire_immunities

    immunities = pc_undead_psychological_immunities(state,task.target_id)
    if task.applied_condition is Condition.ABLAZE:
        immunities = (*immunities,*fire_immunities(state,task.target_id))
    return ConditionApplicationRequest(task.id,conditions,task.applied_condition,task.condition_rule_id,
        immunities=immunities,fire_hazard_rating=task.fire_hazard_rating)


def build_magic_effect(state, rng):
    """Resolve one committed task through its actual Character/profile owner."""
    from towr.domain.injury_models import (CharacterWoundRequest, FixedCharacterWoundRequest,
        CharacterWoundType,ProfileWoundRequest,ProfileNpcType,WoundEntryId,FixedWoundSelection)
    from towr.domain.wound_lifecycle_models import (CharacterWoundLifecycleRollRequest,
        FixedCharacterWoundLifecycleRequest, FixedCharacterWoundLifecycleCompletionRequest)
    from towr.rules.wound_lifecycle_resolution import (roll_character_wound_lifecycle,
        begin_fixed_character_wound_lifecycle,complete_fixed_character_wound_lifecycle)
    from towr.rules.condition_effect_resolution import resolve_condition_application
    from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
    from towr.rules.stagger_impact_resolution import resolve_stagger_impact
    from towr.rules.injury_resolution import resolve_profile_wound
    from towr.domain.pc_warped_form_models import WarpedFormDecisions
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot,pc_companion,pc_actor_character_body
    from towr.domain.pc_oath_models import pc_oath_wound_options, LadyWoundDecisions
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    task = state.magic_pending.tasks[0]
    if task.arcane_spill is not None:
        return PcMagicEffectProof(task)
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    if task.bilocation_target is not None and not frozen_bilocation_body_present(state,task.bilocation_target):
        return PcMagicEffectProof(task)
    if task.kind is PcMagicTaskKind.MISCAST_DAEMON:
        from towr.domain.pc_daemon_rift_models import build_daemon_arrival
        return PcMagicEffectProof(task, build_daemon_arrival(state, task))
    if task.kind is PcMagicTaskKind.MISCAST_FASCINATING_RIFT:
        from towr.domain.pc_fascinating_rift_models import build_fascinating_rift
        return PcMagicEffectProof(task, build_fascinating_rift(state, task, rng))
    if task.kind is PcMagicTaskKind.MISCAST_RECAST:
        from towr.domain.pc_spell_recast_models import build_spell_recast
        return PcMagicEffectProof(task, build_spell_recast(state, task, rng))
    if task.kind is PcMagicTaskKind.APPARITION:
        from towr.domain.pc_apparition_models import apparition_appearance
        return PcMagicEffectProof(task,apparition_appearance(state,task,rng))
    if task.kind is PcMagicTaskKind.THROW_VOICE:
        from towr.domain.pc_throw_voice_models import throw_voice_delivery
        return PcMagicEffectProof(task,throw_voice_delivery(state,task))
    if task.kind is PcMagicTaskKind.FINAL_ACT:
        from towr.domain.pc_necromancy_corpse_models import final_act_reenactment
        return PcMagicEffectProof(task, final_act_reenactment(state, task))
    if task.kind is PcMagicTaskKind.CURSE_OF_YEARS:
        from towr.domain.pc_curse_of_years_models import resolve_ageing
        return PcMagicEffectProof(task, resolve_ageing(state, task, rng))
    if task.kind is PcMagicTaskKind.SPECTRAL_STEED:
        from towr.domain.pc_spectral_steed_models import spectral_arrival
        return PcMagicEffectProof(task, spectral_arrival(state, task))
    if task.kind is PcMagicTaskKind.MISCAST_TRANSPORT:
        from towr.domain.pc_spatial_miscast_models import build_miscast_transport
        return PcMagicEffectProof(task, build_miscast_transport(state, task, rng))
    if task.kind is PcMagicTaskKind.MISCAST_HAZARD_ZONE:
        from towr.domain.pc_spatial_miscast_models import build_miscast_hazard_zone
        return PcMagicEffectProof(task, build_miscast_hazard_zone(state, task))
    if task.kind is PcMagicTaskKind.MISCAST_TRANSFIGURATION:
        from towr.domain.pc_miscast_object_models import build_miscast_transfiguration
        return PcMagicEffectProof(task, build_miscast_transfiguration(state, task, rng))
    if task.kind is PcMagicTaskKind.SEANCE:
        from towr.domain.pc_seance_models import seance_dialogue
        return PcMagicEffectProof(task, seance_dialogue(state, task))
    if task.kind is PcMagicTaskKind.RAISE_DEAD:
        from towr.domain.pc_raise_dead_models import build_raised_skeleton
        return PcMagicEffectProof(task, build_raised_skeleton(state, task))
    if task.kind is PcMagicTaskKind.CURSE_RETREAT:
        from towr.domain.pc_cowardly_flight_models import curse_retreat
        return PcMagicEffectProof(task, curse_retreat(state, task))
    if task.kind is PcMagicTaskKind.STENCH_RESPONSE:
        from towr.domain.pc_hideous_stench_models import stench_retreat
        return PcMagicEffectProof(task, stench_retreat(state, task))
    if task.kind is PcMagicTaskKind.SUNLIGHT_BLINDNESS:
        from towr.domain.pc_sunlight_blindness_models import resolve_pc_sunlight_blindness
        return PcMagicEffectProof(task, resolve_pc_sunlight_blindness(state,task))
    if task.kind is PcMagicTaskKind.ARCANE_SIGHT:
        from towr.domain.pc_arcane_sight_models import resolve_pc_arcane_sight
        return PcMagicEffectProof(task, resolve_pc_arcane_sight(state,task))
    if task.kind is PcMagicTaskKind.TRUTHBOUND:
        from towr.domain.pc_truthbound_models import resolve_pc_truthbound
        return PcMagicEffectProof(task, resolve_pc_truthbound(state,task))
    if task.kind is PcMagicTaskKind.FEARED_FOE_ILLUSION:
        from towr.domain.pc_feared_foe_models import resolve_pc_feared_foe
        return PcMagicEffectProof(task, resolve_pc_feared_foe(state,task))
    if task.kind in (PcMagicTaskKind.SENSE_OF_LOSS,PcMagicTaskKind.NAUSEATING_WAVE,PcMagicTaskKind.SHADOW_CHITTERING):
        from towr.domain.pc_miscast_sensory_models import build_sensory_miscast
        return PcMagicEffectProof(task, build_sensory_miscast(state,task))
    if task.kind is PcMagicTaskKind.FOOD_SPOILED:
        from towr.domain.pc_miscast_environment_models import build_food_spoilage
        return PcMagicEffectProof(task,build_food_spoilage(state,task))
    if task.kind is PcMagicTaskKind.UNNATURAL_WEATHER:
        from towr.domain.pc_miscast_environment_models import build_weather_change
        return PcMagicEffectProof(task,build_weather_change(state,task))
    if task.kind is PcMagicTaskKind.MORK_CURSE_ARMOUR:
        from towr.domain.pc_greenskin_magic_models import morks_curse_armour_result
        return PcMagicEffectProof(task,morks_curse_armour_result(state,task))
    if task.kind is PcMagicTaskKind.BIG_SMARTZ:
        from towr.domain.pc_troll_hag_models import big_smartz_result
        return PcMagicEffectProof(task,big_smartz_result(state,task))
    if task.kind is PcMagicTaskKind.NPC_NECROMANCY_HEAL:
        from towr.domain.pc_npc_necromancy_models import npc_necromancy_heal_result
        return PcMagicEffectProof(task,npc_necromancy_heal_result(state,task))
    if task.kind is PcMagicTaskKind.STAUNCH:
        from towr.domain.pc_staunch_models import staunch_result
        return PcMagicEffectProof(task, staunch_result(state, task))
    if task.kind is PcMagicTaskKind.IGNITE_OBJECT:
        return PcMagicEffectProof(task)
    if task.kind is PcMagicTaskKind.SMASH_OBJECT:
        from towr.domain.pc_smash_models import resolve_smash_effect
        return PcMagicEffectProof(task,resolve_smash_effect(state,task))
    if task.kind is PcMagicTaskKind.RUST_OBJECT:
        from towr.domain.pc_rust_models import resolve_rust_effect
        return PcMagicEffectProof(task,resolve_rust_effect(state,task))
    options = pc_oath_wound_options(state,task.target_id)
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    decisions = pc_martyr_decisions(state,LadyWoundDecisions(WarpedFormDecisions()))
    is_pc = task.target_id in state.source.pc_activation_order
    injury = pc_actor_injury(state, task.target_id)
    character=type(injury) is CharacterInjuryState
    companion = pc_companion(state, task.target_id)
    direct_death = task.kind in (PcMagicTaskKind.DEATH, PcMagicTaskKind.DESTROY_UNDEAD)
    previous = injury if companion is not None or direct_death else None
    if task.kind is PcMagicTaskKind.RANDOM_WOUND and task.spell_effect_id is not None and (
            injury_is_defeated(injury) or not _improvised_primary_wounded(state, task.spell_effect_id)):
        return PcMagicEffectProof(task, previous_injury=previous)
    protected_profile=(type(injury) is ProfileInjuryState and any(
        row.target_id==task.target_id and not row.dead for row in state.morr_protections))
    if injury_is_defeated(injury) and not protected_profile and task.kind is not PcMagicTaskKind.NOTE:
        return PcMagicEffectProof(task, previous_injury=previous)
    if task.kind is PcMagicTaskKind.SPELL_HAZARD:
        raise ValueError('spell Hazard avoidance requires its actual Test window')
    subject=CharacterWoundType.PLAYER if is_pc else CharacterWoundType.CHAMPION
    talents=actor_acquired_talents(state,task.target_id)
    result = decision = disposition = None
    protection = None
    monster_impact = monster_reaction = monster_request = None
    bilocation_target = _magic_bilocation_reveal_target(state, task)

    def wound(*,fixed=False):
        request=CharacterWoundRequest(task.id+':wound',injury,subject,negation_options=options,
            base_dice=task.value if task.kind is PcMagicTaskKind.SPELL_HAZARD_WOUND else 1,
            dice_modifiers=_magic_wound_dice(state,task),
            fixed_entry=FixedWoundSelection(WoundEntryId.EARS_RINGING,11,'RULE-MISCAST-TABLE:ear_damage')
                if fixed else None)
        if not fixed:request=replace(request,dice_modifiers=(*request.dice_modifiers,*actor_wound_dice_modifiers(state,task.target_id,talents)))
        return roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest(task.id,task.target_id,request),
            rng,decisions=decisions)

    def stagger():
        request=magic_effect_stagger_request(state,task)
        if request.can_target_leave_zone:
            from towr.domain.condition_models import StaggerChoice
            class LegalRetreat(WarpedFormDecisions):
                def choose_repeated_stagger(self, *, request, allowed_choices):
                    if StaggerChoice.GIVE_GROUND in allowed_choices:
                        return StaggerChoice.GIVE_GROUND
                    return super().choose_repeated_stagger(request=request,allowed_choices=allowed_choices)
            return resolve_stagger_impact(request,rng,decisions=pc_martyr_decisions(state, LadyWoundDecisions(LegalRetreat())))
        return resolve_stagger_impact(request,rng,decisions=decisions)

    from towr.domain.swarm_models import is_swarm_injury,swarm_direct_defeat,SwarmDefeatKind,SwarmMagicDefeat
    if is_swarm_injury(injury) and task.kind in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.RANDOM_WOUND,
            PcMagicTaskKind.FIXED_EARS,PcMagicTaskKind.SPELL_HAZARD_WOUND,PcMagicTaskKind.STAGGER,
            PcMagicTaskKind.DEATH,PcMagicTaskKind.DESTROY_UNDEAD):
        kind=SwarmDefeatKind.HAZARD if task.kind is PcMagicTaskKind.SPELL_HAZARD_WOUND else None
        if task.kind is PcMagicTaskKind.DAMAGE:
            from towr.domain.pc_hail_arrow_models import committed_hail_task
            from towr.domain.pc_improvised_spell_models import ImprovisedArea
            from towr.domain.pc_countercasting_models import completed_casting_proofs
            cast=next((row for row in reversed(completed_casting_proofs(state.history))
                if row.source_id==state.magic_pending.spell_source_id and row.targets is not None
                and any(effect.resolution_id==task.id for effect in row.targets.follow_ups)),None)
            if (committed_hail_task(state,task) is not None or task.whole_zone_spell
                    or cast is not None and type(cast.spell_id) is PcImprovisedSpell
                    and cast.spell_id.area is ImprovisedArea.ZONE):
                kind=SwarmDefeatKind.ZONE_ATTACK
        result=None if kind is None else SwarmMagicDefeat(task.target_id,injury,swarm_direct_defeat(injury,task.id,kind))
        return PcMagicEffectProof(task,result,previous_injury=injury)
    if task.kind in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.FIXED_EARS,PcMagicTaskKind.RANDOM_WOUND,
            PcMagicTaskKind.SPELL_HAZARD_WOUND):
        direct = True
        if task.kind is PcMagicTaskKind.DAMAGE:
            resilience = _magic_resilience(state,task.target_id)
            direct = task.value > (resilience.without_armour if task.ignores_armour else resilience.total)
            from towr.domain.pc_hail_arrow_models import committed_hail_task
            if committed_hail_task(state,task) is not None and injury.conditions.has(Condition.DEFENCELESS):
                direct = True
        from towr.domain.pc_monstrosity_models import actor_monstrosity, magic_monstrosity_impact, mounted_reaction_source
        mounted_reaction=mounted_reaction_source(state,task.target_id)
        if (task.kind is PcMagicTaskKind.DAMAGE and not injury_is_defeated(injury)
                and (actor_monstrosity(state,task.target_id) is not None or mounted_reaction is not None)):
            monster_impact = magic_monstrosity_impact(state,task)
            direct = monster_impact.wound_requested or monster_impact.reaction_requested
        if direct and (character or bilocation_target is not None) and not (monster_impact is not None and monster_impact.reaction_requested):
            protection=roll_talisman_protection(task.id+':wound',task.target_id,1,rng,decisions)
        if not direct:
            result=stagger()
        elif mounted_reaction is not None and monster_impact is not None and monster_impact.reaction_requested:
            from towr.domain.pc_monstrosity_models import magic_reaction_attacker,reaction_context,NativeMonstrosityDecisions
            from towr.domain.resolution_models import MonstrosityReactionRequest
            from towr.rules.monstrosity_reaction_resolution import resolve_monstrosity_reaction
            source=MonstrosityReactionRequest(task.id,mounted_reaction.reaction,
                target_effect_immunities=mounted_reaction.immunities,wound_negation_options=mounted_reaction.wound_negation_options,
                target_id=mounted_reaction.body_id)
            monster_request=MonstrosityReactionResolutionRequest(task.id,source,mounted_reaction.injury,
                reaction_context(state,source,magic_reaction_attacker(state,task),allow_friendly_source=True))
            monster_reaction=resolve_monstrosity_reaction(monster_request,rng,decisions=NativeMonstrosityDecisions(state,decisions))
        elif protection is not None and protection.prevented:
            return PcMagicEffectProof(task,previous_injury=previous,talisman_protection=protection)
        elif bilocation_target is not None:
            result = BilocationImpactReveal(task.id,bilocation_target,BilocationHarm.WOUND)
        elif not character:
            request = magic_effect_profile_wound_request(state,task)
            if monster_impact is not None and monster_impact.reaction_requested:
                from towr.domain.pc_monstrosity_models import magic_monstrosity_request,NativeMonstrosityDecisions
                from towr.rules.monstrosity_reaction_resolution import resolve_monstrosity_reaction
                monster_request = magic_monstrosity_request(state,task,request)
                monster_reaction = resolve_monstrosity_reaction(monster_request,rng,decisions=NativeMonstrosityDecisions(state,decisions))
                result = monster_reaction.profile_wound
            else:
                result=resolve_profile_wound(request,rng,decisions=decisions)
        elif task.kind is not PcMagicTaskKind.FIXED_EARS:
            result=wound()
        elif options:
            result=wound(fixed=True)
        else:
            pending=begin_fixed_character_wound_lifecycle(FixedCharacterWoundLifecycleRequest(task.id,task.target_id,
                FixedCharacterWoundRequest(task.id+':wound',injury,WoundEntryId.EARS_RINGING,11,
                    'RULE-MISCAST-TABLE:ear_damage',subject)),decisions=decisions)
            consumed=tuple(p.result.source_request.pending.request_id for p in state.history
                if type(p) is PcMagicEffectProof and p.task.kind is PcMagicTaskKind.FIXED_EARS
                    and type(p.result) is FixedCharacterWoundLifecycleCompletionResult)
            from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
            result=pending if type(pending) is FamiliarDestructionResult else complete_fixed_character_wound_lifecycle(FixedCharacterWoundLifecycleCompletionRequest(
                task.id+':complete',pending,pending.wound_result.state,
                pc_actor_character_body(state,task.target_id).daily_wounds,task.id+':daily',consumed))
    elif task.kind is PcMagicTaskKind.STAGGER:
        result=stagger()
    elif direct_death and bilocation_target is not None:
        result = BilocationImpactReveal(task.id,bilocation_target,BilocationHarm.DEATH)
    elif task.applied_condition is not None:
        result = resolve_condition_application(magic_condition_request(state,task,injury.conditions))
    profile_wound=(result.profile_wound if type(result) is StaggerImpactResult else
        result if type(result) is ProfileWoundResult else None)
    caused_defeat=(profile_wound is not None and profile_wound.wounds_inflicted>0
        or type(result) is StaggerImpactResult and result.minion_stagger_defeat is not None)
    if type(result) is StaggerImpactResult and result.minion_stagger_defeat is not None:
        from towr.domain.injury_models import MinionStaggerDefeatOutcome
        disposition=(NpcDefeatDisposition.KILLED if result.minion_stagger_defeat.cause.outcome
            is MinionStaggerDefeatOutcome.DESTROYED else None)
    elif (not character and caused_defeat and type(result.state) is ProfileInjuryState
            and result.state.defeated):
        decision,disposition=_magic_profile_defeat(state,task.target_id)
    if direct_death and not character and bilocation_target is None:
        disposition=NpcDefeatDisposition.KILLED
    return PcMagicEffectProof(task,result,decision,previous_injury=previous,gm_disposition=disposition,
        talisman_protection=protection,monstrosity_impact=monster_impact,monstrosity_reaction=monster_reaction,
        monstrosity_request=monster_request)


def effect_replay_dice(proof):
    from towr.domain.pc_spell_recast_models import PcSpellRecast
    if type(proof.result) is PcSpellRecast:
        selection = proof.result.selection
        return _ReplayD10(()) if selection is None else _ReplayD10((selection.selected_index,))
    from towr.domain.pc_miscast_object_models import PcMiscastTransfiguration
    if type(proof.result) is PcMiscastTransfiguration:
        return _ReplayD10(proof.result.draws)
    from towr.domain.pc_spatial_miscast_models import PcMiscastTransport
    if type(proof.result) is PcMiscastTransport and proof.result.result is not None:
        return _ReplayD10((proof.result.result.selected_index,))
    from towr.domain.pc_curse_of_years_models import PcAgeing
    if type(proof.result) is PcAgeing:
        return _ReplayD10(proof.result.dice)
    from towr.domain.pc_apparition_models import PcApparitionAppearance
    if type(proof.result) is PcApparitionAppearance and proof.result.imagined_wound is not None:
        return _ReplayD10(proof.result.imagined_wound.values)
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult
    from towr.domain.resolution_models import StaggerImpactResult
    protection = proof.talisman_protection or protection_receipt(proof.result)
    prefix = () if protection is None else protection.values
    if isinstance(proof.result, CharacterWoundLifecycleRollResult):
        return _ReplayD10((*prefix,*proof.result.wound_result.table_roll.values))
    if isinstance(proof.result, StaggerImpactResult) and proof.result.character_wound is not None:
        return _ReplayD10((*prefix,*proof.result.character_wound.table_roll.values))
    return _ReplayD10(prefix)


def project_petty_hazard(state, proof):
    """Consume the exact Test, then install the Hazard's mandatory prices in order."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    task = state.magic_pending.tasks[0]
    injury = pc_actor_injury(state,task.target_id)
    if injury_is_defeated(injury) and not any(
            row.target_id == task.target_id and not row.dead for row in state.morr_protections):
        from towr.domain._pc_projection_common import _same
        _same(proof,build_magic_effect(state,_ReplayD10(())),'an absent Hazard subject cannot take a Test')
        return (), {}
    request = magic_hazard_test(state,task)
    if request is None:
        from towr.domain._pc_projection_common import _same
        _same(proof,PcMagicEffectProof(task),'suppressed exposure leaves no Hazard Test or harm')
        return (), {}
    if type(proof.result) is not TestResult or proof.result.honour_bound is not None:
        raise ValueError('spell Hazard requires its actual avoidance Test')
    if proof.decision is not None or proof.gm_disposition is not None or proof.previous_injury is not None:
        raise ValueError('spell Hazard avoidance cannot decide a separate harm phase')
    from towr.domain.pc_vampire_weakness_models import vampire_fire_hazard_skill
    skill = vampire_fire_hazard_skill(state,task)
    changes = {}
    if task.target_id in state.source.pc_activation_order:
        _, fate = validate_pc_test_fate(state,task.target_id,skill,request,proof.result,
            proof.fate_decline,proof.glorious,allow_honour=False)
        from towr.domain.pc_melee_result_models import _party_update, pc_after_test
        changes['party'] = _party_update(state,task.target_id,injury=pc_after_test(state,task.target_id),fate=fate)
    else:
        project_distract_test(state,changes,task.target_id,skill,request,proof.result,proof.fate_decline,proof.glorious)
    exposure = task.hazard_exposure()
    shortfall = max(0,exposure.rating - proof.result.effective_successes)
    tasks = []
    if shortfall:
        from towr.domain.swarm_models import is_swarm_injury
        if exposure.inflicts_wound or is_swarm_injury(injury):
            tasks.append(PcMagicTask(task.id+':hazard-harm',PcMagicTaskKind.SPELL_HAZARD_WOUND,task.target_id,shortfall,
                hazard_cast_id=task.hazard_cast_id,ambient_hazard_id=task.ambient_hazard_id,
                hazard_defeat_disposition=task.hazard_defeat_disposition,bilocation_target=task.bilocation_target))
        for condition in exposure.failure_conditions:
            kind = PcMagicTaskKind.STAGGER if condition is Condition.STAGGERED else PcMagicTaskKind.SPELL_CONDITION
            tasks.append(PcMagicTask(task.id+':hazard:'+condition.value,kind,task.target_id,
                spell_condition=condition if kind is PcMagicTaskKind.SPELL_CONDITION else None,
                hazard_cast_id=task.hazard_cast_id,ambient_hazard_id=task.ambient_hazard_id,
                hazard_defeat_disposition=task.hazard_defeat_disposition,
                bilocation_target=task.bilocation_target,
                spell_condition_rule_id=task.hazard_rule_id if kind is PcMagicTaskKind.SPELL_CONDITION else None))
    return tuple(tasks), changes


def casting_test_actor_updates(state,actor,magic,fate,*,intent=None,ring=False,miscast=False):
    """Pay the actual Casting Test/body/Fate costs once, before reactions."""
    from towr.domain.pc_magic_actor_models import actor_magic_update
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import _party_update,pc_after_test
    if ring:
        from towr.domain.pc_taal_ring_models import merge_ring_casting_state
        from towr.domain.pc_magic_actor_models import actor_magic_state
        magic=merge_ring_casting_state(actor_magic_state(state,actor),magic,miscast=miscast)
    updates=actor_magic_update(state,actor,magic)
    injury=pc_actor_injury(state,actor)
    is_pc=actor in state.source.pc_activation_order
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_grimoire_models import casting_used_hands
        from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
        injury=pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,
            casting_used_hands(state,actor,None if ring else intent))
        if is_pc:
            injury=pc_after_test(state,actor,injury)
        else:
            from towr.domain.pc_npc_champion_models import npc_champion_after_test,npc_champion_updates
            injury=npc_champion_after_test(state,actor,injury)
            updates.update(npc_champion_updates(state,actor,injury=injury))
    if is_pc:
        updates['party']=_party_update(state,actor,injury=injury,fate=fate,magic=magic)
    return updates


def project_pc_magic_step(state, proof):
    return _project_pc_magic_step(state,proof,lambda **updates:replace(state,**updates))


def project_pc_magic_step_updates(state, proof):
    """The same canonical transition without constructing an intermediate frame."""
    return _project_pc_magic_step(state,proof,lambda **updates:updates)


def _project_pc_magic_step(state, proof, materialize):
    from towr.domain.pc_melee_result_models import (_ready,_party_update,_enemy_update,
        pc_melee_selected_action,pc_after_test,validate_pc_melee_source_types)
    from towr.domain.pc_heavy_wound_models import critical_for_action
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.rules.miscast_resolution import resolve_miscast_roll
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update, pc_companion
    from towr.domain.pc_magic_actor_models import actor_magic_state,actor_magic_update

    def same(actual, expected):
        if actual != expected:
            raise ValueError('magic proof changed its canonical current actor, effect, receipt or source')
        validate_pc_melee_source_types(actual,expected)

    def finish(**updates):
        from towr.domain.pc_hold_line_models import project_hold_line_standard_recipients
        updates=project_hold_line_standard_recipients(state,proof,updates)
        updates.setdefault('magic_modifiers',consume_magic_modifiers(state.magic_modifiers,proof))
        return materialize(history=(*state.history,proof),**updates)

    if state.pending or state.pending_wound is not None:
        raise ValueError('magic cannot skip an actual pending Wound consequence')
    if type(proof) is PcPettyHazardExposure:
        from towr.domain.pc_petty_hazard_models import expected_petty_hazard_exposure
        replace(proof)
        same(proof,expected_petty_hazard_exposure(state))
        return finish(magic_pending=PcMagicPending(proof.owner_id,proof.id,(proof.task,)))
    if type(proof) is PcPitDeadline:
        from towr.domain.pc_pit_of_despair_models import expected_pit_deadline
        same(proof,expected_pit_deadline(state))
        task = PcMagicTask(proof.id+':death',PcMagicTaskKind.DEATH,proof.burial.actor_id,
            bilocation_target=proof.burial.bilocation_target)
        return finish(magic_pending=PcMagicPending(proof.burial.caster_id,proof.id,(task,)))
    if type(proof) is PcNpcMagicRecoverProof:
        _ready(state)
        request=npc_magic_recover_request(state)
        if request is None:
            raise ValueError('NPC Magic Recover has no actual selected profile Wizard action')
        from towr.rules.recover_resolution import execute_recover_action
        execution=execute_recover_action(request,_ReplayD10(()))
        injury=pc_actor_injury(state,request.actor_id)
        expected=PcNpcMagicRecoverProof(request,execution,injury,_npc_magic_recovered_injury(injury,execution))
        same(proof,expected)
        updates=actor_magic_update(state,request.actor_id,execution.resolution.magic_state)
        updates.update(pc_actor_npc_update(state,request.actor_id,injury=expected.injury))
        return finish(round_state=execution.round_state,**updates)
    if type(proof) is PcCastingProof:
        _ready(state)
        from towr.domain.pc_melee_result_models import pc_is_casting_action
        if not pc_is_casting_action(state):
            raise ValueError('Casting cannot replace the selected action')
        expected = build_pc_casting_request(state)
        same(proof.request,expected)
        test = proof.execution.casting.test
        is_pc=proof.actor_id in state.source.pc_activation_order
        if is_pc:
            _,fate = validate_pc_test_fate(state,proof.actor_id,Skill.WILLPOWER,
                guarded_casting_test(expected.casting_request),test,proof.fate_decline,proof.glorious)
        else:
            if proof.fate_decline is not None or proof.glorious is not None or test.honour_bound is not None:
                raise ValueError('NPC Casting cannot spend, decline or inherit PC Fate')
            from towr.domain.talent_test_source import validate_completed_talent_test
            validate_completed_talent_test(guarded_casting_test(expected.casting_request),test)
        canonical = complete_pc_casting(state,test,proof.fate_decline,proof.glorious)
        same(proof,canonical)
        actor = proof.actor_id
        magic = proof.preparation.preparation.state if proof.preparation is not None else proof.post_test.state
        from towr.domain.pc_taal_ring_models import is_ring_cast
        updates=casting_test_actor_updates(state,actor,magic,fate if is_pc else None,intent=proof.intent,
            ring=is_ring_cast(expected.casting_request),miscast=proof.preparation is not None)
        if proof.spell_id is PcSpellId.OAKEN_SHIELD:
            from towr.domain.pc_ongoing_spell_models import refresh_ongoing_npc_resilience
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            updates.update(refresh_ongoing_npc_resilience(MorrPhysicalView(state,updates),(*state.history,proof)))
        return finish(round_state=proof.execution.state,magic_pending=casting_pending(proof,state),**updates)
    if type(proof) is PcMagicInterruptionProof:
        expected = expected_magic_interruption(state)
        if expected is None:
            raise ValueError('no actual non-Casting opportunity was skipped')
        same(proof,expected)
        magic = proof.preparation.state if proof.preparation is not None else proof.result.state
        roll = proof.preparation.follow_ups[-1] if proof.preparation is not None else None
        tasks = spell_release_tasks(proof, state)
        if proof.spell_id is PcSpellId.SMASH:
            from towr.domain.pc_smash_models import smash_holder_test
            tasks = tuple(replace(task, kind=PcMagicTaskKind.RECAST_SMASH_RESISTANCE)
                if smash_holder_test(state, task.target_id, task.id) is not None else task for task in tasks)
        if proof.ring_interruption:
            from towr.domain.pc_taal_ring_models import merge_ring_casting_state
            magic=merge_ring_casting_state(actor_magic_state(state,proof.actor_id),magic,
                miscast=proof.preparation is not None)
        updates = actor_magic_update(state,proof.actor_id,magic)
        if proof.spell_id is PcSpellId.OAKEN_SHIELD:
            from towr.domain.pc_ongoing_spell_models import refresh_ongoing_npc_resilience
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            updates.update(refresh_ongoing_npc_resilience(MorrPhysicalView(state,updates),(*state.history,proof)))
        return finish(**updates,magic_pending=(
            PcMagicPending(proof.actor_id,proof.source_action_id,tasks,roll) if tasks or roll is not None else None))
    pending = state.magic_pending
    if pending is None:
        raise ValueError('magic phase is detached from an actual Casting or interruption')
    if type(proof) is PcMiscastRollProof:
        if pending.tasks or pending.miscast_request is None:
            raise ValueError('spell targets must finish before the actual Miscast roll')
        same(proof.request,pending.miscast_request)
        from towr.domain.pc_familiar_magic_models import pc_familiar_magic_source,validate_familiar_miscast
        validate_familiar_miscast(pc_familiar_magic_source(state,pending.caster_id),pending.miscast_request,
            actor_magic_state(state,pending.caster_id),proof.result,proof.familiar_reroll)
        result=proof.result
        tasks = _miscast_tasks_for_state(state,result.entry.id,result.request_id+':effect',pending.caster_id)
        return finish(magic_pending=replace(pending,tasks=tasks or (),miscast_request=None,miscast_roll=result))
    if type(proof) is PcMagicEffectProof:
        if not pending.tasks:
            raise ValueError('magic effect has no committed next target')
        same(proof.task,pending.tasks[0])
        target = proof.task.bilocation_target
        if target is not None and proof.task.arcane_spill is None:
            from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
            if not frozen_bilocation_body_present(state,target):
                same(proof,PcMagicEffectProof(proof.task))
                return finish(magic_pending=replace(pending,tasks=pending.tasks[1:]))
        if proof.task.kind is PcMagicTaskKind.SPELL_HAZARD:
            tasks, changes = project_petty_hazard(state,proof)
            return finish(magic_pending=replace(pending,tasks=(*tasks,*pending.tasks[1:])),**changes)
        if proof.task.kind is PcMagicTaskKind.RALLY:
            from towr.domain.pc_formal_buff_models import project_rally_test
            changes=project_rally_test(state,proof)
            return finish(magic_pending=replace(pending,tasks=pending.tasks[1:]),**changes)
        if proof.task.kind is PcMagicTaskKind.PIT_RESISTANCE:
            from towr.domain.pc_pit_of_despair_models import project_pit_resistance
            return finish(magic_pending=replace(pending,tasks=pending.tasks[1:]),
                **project_pit_resistance(state,proof))
        if proof.task.kind is PcMagicTaskKind.CURSE_RESISTANCE:
            from towr.domain.pc_cowardly_flight_models import project_curse_resistance
            return finish(magic_pending=replace(pending, tasks=pending.tasks[1:]),
                **project_curse_resistance(state, proof))
        if proof.task.kind is PcMagicTaskKind.DEVOLVE_RESISTANCE:
            from towr.domain.pc_bray_magic_models import project_devolve_test
            return finish(magic_pending=replace(pending,tasks=pending.tasks[1:]),**project_devolve_test(state,proof))
        if proof.task.kind is PcMagicTaskKind.MIND_RAZOR_RESISTANCE:
            from towr.domain.pc_illusion_spell_models import project_mind_razor_test
            return finish(magic_pending=replace(pending,tasks=pending.tasks[1:]),
                **project_mind_razor_test(state,proof))
        if proof.task.kind is PcMagicTaskKind.MISCAST_RIFT_WITNESS:
            from towr.domain.pc_fascinating_rift_models import project_fascinating_rift_test
            return finish(magic_pending=replace(pending, tasks=pending.tasks[1:]),
                **project_fascinating_rift_test(state, proof))
        if proof.task.kind is PcMagicTaskKind.RECAST_SMASH_RESISTANCE:
            from towr.domain.pc_smash_models import project_recast_smash
            changes, follow_up = project_recast_smash(state, proof)
            tail = pending.tasks[1:]
            tasks = tail if follow_up is None else (follow_up, *tail)
            return finish(magic_pending=replace(pending, tasks=tasks), **changes)
        dice = effect_replay_dice(proof)
        canonical = build_magic_effect(state,dice)
        dice.exhausted()
        same(proof,canonical)
        task, result = proof.task, proof.result
        updates = dict(magic_pending=replace(pending,tasks=pending.tasks[1:]))
        if task.arcane_spill is not None or task.kind in (
                PcMagicTaskKind.SUNLIGHT_BLINDNESS,PcMagicTaskKind.ARCANE_SIGHT,PcMagicTaskKind.TRUTHBOUND,
                PcMagicTaskKind.SENSE_OF_LOSS,PcMagicTaskKind.NAUSEATING_WAVE,PcMagicTaskKind.SHADOW_CHITTERING,
                PcMagicTaskKind.FOOD_SPOILED,PcMagicTaskKind.UNNATURAL_WEATHER):
            return finish(magic_notes=(*state.magic_notes,task), **updates)
        if task.kind is PcMagicTaskKind.FEARED_FOE_ILLUSION:
            return finish(magic_notes=(*state.magic_notes,task), **updates) if result is not None else finish(**updates)
        if task.kind is PcMagicTaskKind.MISCAST_DAEMON:
            from towr.domain.pc_reinforcement_models import register_pc_reinforcement, PcReinforcementSource
            register_pc_reinforcement(state, (PcReinforcementSource(proof, 0, len(state.history)),), updates)
            return finish(round_state=result.clock_after, **updates)
        if task.kind is PcMagicTaskKind.MISCAST_FASCINATING_RIFT:
            from towr.domain.pc_fascinating_rift_models import fascinating_rift_witness_tasks
            tasks = fascinating_rift_witness_tasks(state, result)
            return finish(magic_pending=replace(pending, tasks=(*tasks, *pending.tasks[1:])))
        if task.kind is PcMagicTaskKind.MISCAST_RECAST:
            from towr.domain.pc_spell_recast_models import project_spell_recast
            return finish(**project_spell_recast(state, proof))
        if type(result) is BilocationImpactReveal or getattr(result, 'bilocation_reveal', None) is not None:
            return finish(**updates)
        if task.kind in (PcMagicTaskKind.THROW_VOICE, PcMagicTaskKind.FINAL_ACT, PcMagicTaskKind.SEANCE,
                PcMagicTaskKind.MISCAST_TRANSFIGURATION):
            return finish(**updates)
        if task.kind is PcMagicTaskKind.SPECTRAL_STEED:
            return finish(battlefield=result.battlefield, mounts=(*state.mounts,result.mount),
                companions=(*state.companions,result.companion), **updates)
        if task.kind is PcMagicTaskKind.MISCAST_TRANSPORT:
            from towr.domain.pc_spatial_miscast_models import project_miscast_transport
            return finish(**updates, **project_miscast_transport(state, result))
        if task.kind is PcMagicTaskKind.MISCAST_HAZARD_ZONE:
            from towr.domain.pc_spatial_miscast_models import miscast_hazard_appearance_tasks
            tasks = miscast_hazard_appearance_tasks(state,result)
            return finish(magic_pending=replace(pending,tasks=(*tasks,*pending.tasks[1:])))
        if task.kind is PcMagicTaskKind.RAISE_DEAD:
            from towr.domain.pc_reinforcement_models import register_pc_reinforcement, PcReinforcementSource
            register_pc_reinforcement(state, (PcReinforcementSource(proof, 0, len(state.history)),), updates)
            return finish(**updates)
        if task.kind is PcMagicTaskKind.APPARITION:
            from towr.domain.pc_apparition_models import APPARITION_RULE_ID, ApparitionReaction
            if result.fact.reaction is ApparitionReaction.FALL:
                falling = PcMagicTask(task.id+':fall',PcMagicTaskKind.SPELL_CONDITION,task.target_id,
                    spell_condition=Condition.PRONE,spell_condition_rule_id=APPARITION_RULE_ID,
                    bilocation_target=task.bilocation_target)
                updates['magic_pending'] = replace(pending,tasks=(falling,*pending.tasks[1:]))
            return finish(**updates)
        if task.kind in (PcMagicTaskKind.CURSE_RETREAT,PcMagicTaskKind.STENCH_RESPONSE):
            if result is not None:
                updates.update(pending=(result,), pending_actor_id=task.target_id)
            elif task.kind is PcMagicTaskKind.STENCH_RESPONSE:
                from towr.domain.pc_actor_models import pc_active_actor_ids
                from towr.domain.pc_hideous_stench_models import stench_next_test_penalty
                if task.target_id in pc_active_actor_ids(state):
                    updates['magic_modifiers'] = (*state.magic_modifiers, stench_next_test_penalty(task))
            return finish(**updates)
        if task.kind is PcMagicTaskKind.CURSE_OF_YEARS:
            from towr.domain.pc_drowned_prayer_models import _put_injury
            injury = pc_actor_injury(state, task.target_id)
            _put_injury(state, updates, task.target_id, replace(injury, conditions=result.application.state))
            return finish(**updates)
        if task.kind is PcMagicTaskKind.MORK_CURSE_ARMOUR:
            from towr.domain.pc_greenskin_magic_models import apply_morks_curse_armour
            return finish(**apply_morks_curse_armour(state,task,result,updates))
        if task.kind is PcMagicTaskKind.BIG_SMARTZ:
            from towr.domain.pc_troll_hag_models import apply_big_smartz
            return finish(**apply_big_smartz(state,result,updates))
        if task.kind is PcMagicTaskKind.NPC_NECROMANCY_HEAL:
            from towr.domain.pc_npc_necromancy_models import apply_npc_necromancy_heal
            return finish(**apply_npc_necromancy_heal(state,task,result,updates))
        if task.kind is PcMagicTaskKind.STAUNCH:
            from towr.domain.pc_drowned_prayer_models import _put_injury
            _put_injury(state, updates, task.target_id, result.state)
            return finish(**updates)
        if task.kind is PcMagicTaskKind.IGNITE_OBJECT:
            from towr.domain.pc_formal_spell_scene_models import combustible_appearance_tasks
            tasks=combustible_appearance_tasks(state,pending,task)
            if tasks:
                updates['magic_pending']=replace(pending,tasks=(*tasks,*pending.tasks[1:]))
            return finish(**updates)
        if task.kind is PcMagicTaskKind.SMASH_OBJECT:
            from towr.domain.pc_smash_models import smash_effect_updates
            effects = smash_effect_updates(state,result)
            if state.weighted_nets:
                from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment
                effects = weighted_nets_after_equipment(state,proof,effects)
            return finish(**updates,**effects)
        if task.kind is PcMagicTaskKind.RUST_OBJECT:
            from towr.domain.pc_rust_models import rust_effect_updates
            effects = rust_effect_updates(state,proof)
            if state.weighted_nets:
                from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment
                effects = weighted_nets_after_equipment(state,proof,effects)
            return finish(**updates,**effects)
        is_pc = task.target_id in state.source.pc_activation_order
        injury = pc_actor_injury(state, task.target_id)
        active = not injury_is_defeated(injury) or type(injury) is ProfileInjuryState and any(
            row.target_id==task.target_id and not row.dead for row in state.morr_protections)

        def changed_health(changed,**metadata):
            if is_pc:
                return dict(party=_party_update(state,task.target_id,injury=changed,**metadata))
            if type(injury) is CharacterInjuryState:
                from towr.domain.pc_npc_champion_models import npc_champion_updates
                return npc_champion_updates(state,task.target_id,injury=changed,**metadata)
            if metadata:
                raise ValueError('a profile NPC cannot receive Character Wound metadata')
            if pc_companion(state,task.target_id) is not None:
                from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
                changed=companion_wound_band_injury(companion_profile(state,task.target_id),changed)
            else:
                from towr.domain.pc_npc_wound_models import actor_brute_profile_bands
                profile = result.profile_wound if type(result) is StaggerImpactResult else result
                if type(profile) is ProfileWoundResult:
                    changed = actor_brute_profile_bands(state,task.target_id,changed,profile.state_change)
                    from towr.domain.pc_npc_distraction_models import apply_nearby_wound_distraction
                    changed = apply_nearby_wound_distraction(state,proof,changed,updates)
            return pc_actor_npc_update(state,task.target_id,injury=changed)

        def exclude_defeated(changed):
            combat=state.round_state
            if (injury_is_defeated(changed) and task.target_id in tuple(row.entity_id for row in combat.participants)
                    and task.target_id not in (*combat.completed_turn_entity_ids,*combat.excluded_turn_entity_ids)):
                updates['round_state']=replace(combat,
                    active_turn=None if combat.active_turn is not None and combat.active_turn.actor_id==task.target_id
                        else combat.active_turn,
                    excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids,task.target_id))

        if active and type(result) is DeferredCharacterWound:
            updates.update(pending=(result,),pending_wound=None,pending_actor_id=task.target_id)
        elif active and type(result) is CharacterWoundLifecycleRollResult:
            updates.update(changed_health(result.wound_result.state),pending_wound=result,pending_actor_id=task.target_id)
        elif active and type(result) is FixedCharacterWoundLifecycleCompletionResult:
            updates.update(changed_health(result.state,daily_wounds=result.daily_wounds),
                pending=result.wound_effect.follow_ups,
                pending_actor_id=task.target_id if result.wound_effect.follow_ups else None)
        elif active and type(result) is StaggerImpactResult:
            updates.update(changed_health(result.state))
            if type(injury) is CharacterInjuryState or (result.stagger is not None and result.stagger.gave_ground):
                updates.update(pending=result.follow_ups,pending_wound=result.pending_character_wound,
                    pending_actor_id=task.target_id if result.follow_ups or result.pending_character_wound is not None else None)
            exclude_defeated(result.state)
        elif active and proof.monstrosity_reaction is not None and proof.monstrosity_request.source.target_id!=task.target_id:
            reaction=proof.monstrosity_reaction
            from towr.domain.pc_monstrosity_models import native_monstrosity_follow_ups
            body_id=proof.monstrosity_request.source.target_id
            updates.update(pc_actor_npc_update(state,body_id,injury=reaction.state))
            # Magic commits the profile Wound itself, just as direct damage
            # to a Monstrosity does. Only actual remaining movement is queued.
            from towr.domain.injury_models import ProfileStateChangeRequest
            follow_ups=tuple(row for row in native_monstrosity_follow_ups(reaction)
                if type(row) is not ProfileStateChangeRequest)
            updates.update(pending=follow_ups,pending_actor_id=body_id if follow_ups else None)
        elif active and proof.monstrosity_reaction is not None and type(result) is not ProfileWoundResult:
            reaction=proof.monstrosity_reaction
            from towr.domain.pc_monstrosity_models import native_monstrosity_follow_ups
            follow_ups = native_monstrosity_follow_ups(reaction)
            updates.update(changed_health(reaction.state),pending=follow_ups,
                pending_actor_id=task.target_id if follow_ups else None)
        elif active and type(result) is SwarmMagicDefeat:
            updates.update(changed_health(result.state))
            exclude_defeated(result.state)
        elif active and type(result) is ProfileWoundResult:
            updates.update(changed_health(result.state))
            exclude_defeated(result.state)
        elif task.applied_condition is not None and active:
            updates.update(changed_health(replace(injury,conditions=result.state)))
            if not result.blocked and (task.kind is not PcMagicTaskKind.SPELL_CONDITION or task.spell_duration is not None):
                placement = None
                if task.spell_duration is not None and task.bilocation_target is not None:
                    from towr.domain.pc_countercasting_models import completed_casting_proofs
                    placement = next(effect.target_id for row in completed_casting_proofs(state.history)
                        if row.source_id == pending.spell_source_id and row.targets is not None
                        for effect in row.targets.follow_ups if effect.resolution_id == (task.spell_effect_id or task.id))
                updates['magic_modifiers'] = (*state.magic_modifiers,
                    PcMagicModifier(task.id,task.target_id,task.kind,task.spell_condition,
                        effect_placement_id=placement,spell_effect_id=task.spell_effect_id))
        elif task.kind in (PcMagicTaskKind.DEATH, PcMagicTaskKind.DESTROY_UNDEAD) and active and not getattr(injury,'swarm_progress',None):
            if task.kind is PcMagicTaskKind.DESTROY_UNDEAD:
                from towr.domain.pc_necromancy_models import destroyed_undead_injury
                changed = destroyed_undead_injury(injury, task)
            elif type(injury) is CharacterInjuryState:
                changed=replace(injury,dead=True)
            else:
                from towr.domain.injury_models import ProfileDirectDeathCause
                from towr.domain.pc_pit_of_despair_models import PIT_RULE_ID
                if pending.miscast_roll is not None:
                    cause = ProfileDirectDeathCause(task.id)
                else:
                    cause = ProfileDirectDeathCause(task.id, PIT_RULE_ID)
                changed=replace(injury,defeated=True,defeat_cause=cause)
            updates.update(changed_health(changed))
            exclude_defeated(changed)
        elif task.kind in (PcMagicTaskKind.NEXT_TEST_PENALTY,PcMagicTaskKind.NEXT_TEST_GRIM,PcMagicTaskKind.FELLOWSHIP_GRIM) and active:
            updates['magic_modifiers'] = (*state.magic_modifiers,PcMagicModifier(task.id,task.target_id,task.kind))
        elif task.kind is PcMagicTaskKind.NOTE:
            updates['magic_notes'] = (*state.magic_notes,task)
        return finish(**updates)
    if type(proof) is PcMagicCleanupProof:
        if pending.tasks or pending.miscast_request is not None or pc_magic_unsupported(state) is not None:
            raise ValueError('magic cannot clear its pool before all actual consequences')
        same(proof.source_id,pending.source_id)
        updates = dict(magic_pending=None)
        if pending.miscast_roll is not None:
            updates.update(actor_magic_update(state,pending.caster_id,
                replace(actor_magic_state(state,pending.caster_id),miscast_dice=0)))
        return finish(**updates)
    raise TypeError('unknown PC magic proof')

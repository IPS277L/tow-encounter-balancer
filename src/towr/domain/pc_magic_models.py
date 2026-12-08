"""Common PC/NPC Casting, direct spells and mandatory Miscast journal phases."""
from __future__ import annotations
from towr.domain.injury_models import CharacterInjuryState, injury_is_defeated

from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.magic_models import (WizardMagicState, CastingTestRequest, CastingTestResult,
    CastingChoice, CastingDecisionRequest, CastingSpellSelection, MiscastPreparationRequest,
    MiscastRollRequest, MiscastRollResult, SpellCastRequest, IdentifiedSpellTarget,SpellDuration,
    SpellTargetPreflightRequest, SpellCastExecutionResult,SpellPotencyModifier,SpellPotencyRequest)
from towr.domain.action_execution_models import (CastingAttemptExecutionRequest, CastingAttemptExecutionResult,
    CastingActionPostTestRequest, CastingActionPostTestResult, CastingActionMiscastPreparationRequest,
    CastingActionMiscastPreparationResult, SkippedCastingTestAfterActionRequest,SkippedCastingTestAfterActionResult)
from towr.domain.magic_models import MiscastPoolResolutionResult,MiscastPreparationResult,MiscastTableEntryId
from towr.domain.resolution_models import StaggerImpactResult
from towr.domain.injury_models import ProfileInjuryState, ProfileWoundResult
from towr.domain.condition_models import ConditionApplicationResult
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult,FixedCharacterWoundLifecycleCompletionResult
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.pc_magic_source_models import (PcSpellId, pc_spell_definition, pc_spell_damage,
    ELEMENTALISM_LORE_ID)
from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind, pc_miscast_tasks
from towr.domain.test_models import TestResult, DiceModifier, QualityModifier, TestQuality, Skill
from towr.domain.turn_models import CombatActionKind
from towr.domain.ongoing_spell_lifetime_models import OngoingSpellLifetimeOrigin
from towr.domain.pc_casting_intent_models import PcCastingIntent

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState, PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    from towr.domain.recover_models import RecoverActionExecutionRequest,RecoverActionExecutionResult
    from towr.domain.pc_familiar_magic_models import PcFamiliarMiscastReroll


@dataclass(frozen=True, slots=True)
class PcMagicPending:
    caster_id: str
    source_id: str
    tasks: tuple[PcMagicTask, ...] = ()
    miscast_request: MiscastRollRequest | None = None
    miscast_roll: MiscastRollResult | None = None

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


@dataclass(frozen=True, slots=True)
class PcMagicModifier:
    source_id: str
    target_id: str
    kind: PcMagicTaskKind

    def __post_init__(self):
        if any(type(value) is not str or not value for value in (self.source_id,self.target_id)):
            raise ValueError('magic modifier requires actor/source IDs')
        if type(self.kind) is not PcMagicTaskKind or self.kind not in (PcMagicTaskKind.PRONE,
                PcMagicTaskKind.BLINDED,PcMagicTaskKind.NEXT_TEST_PENALTY,
                PcMagicTaskKind.FELLOWSHIP_GRIM,PcMagicTaskKind.AWARENESS_GRIM):
            raise ValueError('unknown supported magic modifier')

    @property
    def condition(self):
        return {PcMagicTaskKind.PRONE: Condition.PRONE,
            PcMagicTaskKind.BLINDED: Condition.BLINDED}.get(self.kind)


@dataclass(frozen=True, slots=True)
class PcCastingProof:
    request: CastingAttemptExecutionRequest
    execution: CastingAttemptExecutionResult
    post_test: CastingActionPostTestResult
    preparation: CastingActionMiscastPreparationResult | None
    spell_id: PcSpellId | None
    targets: SpellCastExecutionResult | None
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None
    ongoing_origin: OngoingSpellLifetimeOrigin | None = field(default=None,kw_only=True)
    intent: PcCastingIntent | None = field(default=None,kw_only=True)

    @property
    def actor_id(self):
        return self.request.actor_id


@dataclass(frozen=True, slots=True)
class PcMagicInterruptionProof:
    actor_id: str
    source_action_id: str
    result: SkippedCastingTestAfterActionResult | MiscastPoolResolutionResult
    preparation: MiscastPreparationResult | None


@dataclass(frozen=True, slots=True)
class PcMiscastRollProof:
    request: MiscastRollRequest
    result: MiscastRollResult
    familiar_reroll:PcFamiliarMiscastReroll|None=field(default=None,kw_only=True)

    @property
    def actor_id(self):
        return self.request.target_id


@dataclass(frozen=True, slots=True)
class PcMagicEffectProof:
    task: PcMagicTask
    result: (StaggerImpactResult | ProfileWoundResult | ConditionApplicationResult
        | CharacterWoundLifecycleRollResult | DeferredCharacterWound
        | FixedCharacterWoundLifecycleCompletionResult | None) = None
    decision: MinionDefeatDecision | None = None
    previous_injury: ProfileInjuryState | CharacterInjuryState | None = field(default=None, kw_only=True)
    gm_disposition: NpcDefeatDisposition | None = field(default=None, kw_only=True)

    def __post_init__(self):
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
    PcMagicEffectProof, PcMagicCleanupProof, PcNpcMagicRecoverProof)


def magic_hand(state, actor):
    from towr.domain.pc_magic_actor_models import actor_magic_hand
    return actor_magic_hand(state,actor)


def npc_magic_recover_request(state):
    """A real profile Wizard Recover removes one own pool die, never a Wound."""
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state
    from towr.domain.pc_actor_models import pc_actor_injury,pc_opponent_ids
    from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_selected_action
    from towr.domain.recover_models import (RecoverActionExecutionRequest,RecoverMode,
        RecoverStandardChoice,RecoverConditionTarget)
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id not in state.source.npc_activation_order:
        return None
    actor=turn.actor_id
    injury=pc_actor_injury(state,actor)
    if actor_wizard(state,actor) is None or type(injury) is not ProfileInjuryState or injury_is_defeated(injury):
        return None
    if pc_melee_selected_action(state) is not CombatActionKind.RECOVER:
        return None
    from towr.domain.pc_magic_actor_models import npc_magic_tactic
    if npc_magic_tactic(state,actor) is not CombatActionKind.RECOVER:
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
    return RecoverActionExecutionRequest(pc_melee_action_id(state,actor)+':magic:recover',state.round_state,
        actor,injury.conditions,occupied,1,RecoverMode.STANDARD,
        RecoverStandardChoice(actor_magic_state(state,actor),staggered_target=hold_line_standard_staggered_target(state,target(Condition.STAGGERED)),
            prone_target=target(Condition.PRONE)),valour=valour)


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
        elif modifier.kind is PcMagicTaskKind.FELLOWSHIP_GRIM and skill in (Skill.CHARM, Skill.LEADERSHIP):
            qualities.append(QualityModifier(modifier.source_id, TestQuality.GRIM))
        elif modifier.kind is PcMagicTaskKind.AWARENESS_GRIM and skill is Skill.AWARENESS:
            qualities.append(QualityModifier(modifier.source_id, TestQuality.GRIM))
    return tuple(dice), tuple(qualities)


def external_magic_conditions(state, actor):
    return frozenset(modifier.condition for modifier in state.magic_modifiers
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
        if not (modifier.kind is PcMagicTaskKind.NEXT_TEST_PENALTY and modifier.source_id in used)
        and (modifier.target_id,modifier.condition) not in removed)


def guarded_casting_test(request):
    from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
    return replace(request.test, reroll_locks=(*request.test.reroll_locks,rule_of_nine_reroll_lock()))


def casting_lore_choice(state, actor):
    from towr.domain.pc_magic_actor_models import actor_wizard, actor_magic_state
    wizard=actor_wizard(state,actor)
    magic=actor_magic_state(state,actor)
    from towr.domain.pc_grimoire_models import grimoire_available_spells
    spells=grimoire_available_spells(state,actor,preparable=True)
    if wizard is None or not spells:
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
    advised,_,_=spell_choice(state,actor,max(1,wizard.wizard_level),
        available_successes=magic.casting_successes+max(1,wizard.wizard_level),preparable=True)
    return pc_spell_definition(advised).lore_id if advised is not None else lores[0]


def build_pc_casting_request(state):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state,actor_willpower_test
    from towr.domain.pc_actor_models import pc_actor_injury
    actor = state.round_state.active_turn.actor_id
    wizard = actor_wizard(state,actor)
    injury = pc_actor_injury(state,actor)
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    if actor_bound_to_chivalric_combat(state,actor):
        raise ValueError('Agilulf chivalric combat cannot replace hand-to-hand combat with an offensive spell')
    from towr.domain.pc_grimoire_models import grimoire_available_spells
    if (wizard is None or not wizard.arcane_paraphernalia or not grimoire_available_spells(state,actor)
            or injury_is_defeated(injury)
            or injury.conditions.has(Condition.DEFENCELESS) or magic_hand(state,actor) is None):
        raise ValueError('Casting requires actual learned spells, Arcane Paraphernalia, a living able Wizard and a usable hand')
    magic=actor_magic_state(state,actor)
    lore=casting_lore_choice(state,actor)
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


def _magic_resilience(state,actor):
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_shield_models import pc_shield_resilience
        return pc_shield_resilience(state,actor)
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return pc_actor_npc_snapshot(state,actor).state.current_resilience


def _magic_potency_modifiers(state,actor):
    if actor in state.source.pc_activation_order:
        from towr.domain.talent_models import has_talent
        from towr.domain.talent_catalog import TalentId
        if has_talent(state.source.participant(actor).talents,TalentId.MAGIC_RESISTANCE):
            from towr.rules.stone_troll import magic_resistance_spell_potency_modifier
            return (magic_resistance_spell_potency_modifier(),)
        return ()
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return generated_spell_potency_modifiers(pc_actor_npc_snapshot(state,actor))


def spell_choice(state, actor, potency, *, maximum_targets=None, lore_id=None, available_successes=None,
        only_spell=None,target_priority=None,preparable=False):
    """Choose spell and distinct current targets using printed direct Damage."""
    if potency < 1:
        return None, (), 0.0
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    if wizard is None:
        return None, (), 0.0
    from towr.domain.pc_magic_actor_models import actor_magic_state
    lore_id=lore_id or actor_magic_state(state,actor).casting_lore_id
    live = _spell_target_ids(state,actor)
    if target_priority is not None:
        live=tuple(target for target in target_priority if target in live)
    best = (None, (), 0.0)
    from towr.domain.pc_grimoire_models import grimoire_available_spells
    for spell in grimoire_available_spells(state,actor,preparable=preparable):
        if only_spell is not None and spell is not only_spell:continue
        definition = pc_spell_definition(spell)
        if (lore_id is not None and definition.lore_id!=lore_id
                or available_successes is not None and available_successes<definition.casting_value):
            continue
        if spell is PcSpellId.HAMMERHAND:
            if target_priority is not None and actor not in target_priority:continue
            from towr.domain.pc_ongoing_spell_models import active_hammerhand_effect
            from towr.domain.pc_hammerhand_models import hammerhand_cast_value
            if active_hammerhand_effect(state,actor) is None:
                utility=hammerhand_cast_value(state,actor,potency)
                if utility>best[2]+1e-12 or only_spell is not None:best=spell,(actor,),utility
            continue
        quota = potency if spell is PcSpellId.FIRE_BREATH else 1
        if maximum_targets is not None:
            quota = min(quota, maximum_targets)
        values = []
        for enemy in live:
            if state.battlefield is not None:
                from towr.domain.pc_battlefield_models import battlefield_range
                from towr.domain.ranged_weapon_profiles import RangedWeaponRange
                if tuple(RangedWeaponRange).index(battlefield_range(state.battlefield,actor,enemy)) > tuple(RangedWeaponRange).index(RangedWeaponRange(definition.range.value)):
                    continue
            modifiers = _magic_potency_modifiers(state,enemy)
            effective_potency = potency
            if modifiers:
                from towr.rules.spell_potency_resolution import resolve_spell_potency
                effective_potency = resolve_spell_potency(SpellPotencyRequest(
                    'pc-magic:advice:'+enemy,definition.rule_id,
                    enemy,potency,modifiers)).effective_potency
            resilience = _magic_resilience(state,enemy)
            value = (0.0 if effective_potency == 0 else
                1.0 if (pc_spell_damage(spell,effective_potency,resilience.is_armoured) > resilience.total
                    or pc_actor_injury(state,enemy).conditions.has(Condition.STAGGERED)) else 0.5)
            values.append((enemy,value))
        if target_priority is None:values.sort(key=lambda item:-item[1])
        if spell is PcSpellId.FIRE_BREATH and state.battlefield is not None:
            spatial=state.battlefield.spatial
            zones=tuple(dict.fromkeys(spatial.placement_for(target).zone_id for target,_ in values))
            groups=tuple(tuple(item for item in values if spatial.placement_for(item[0]).zone_id == zone)[:quota]
                for zone in zones)
            selected=max(groups,key=lambda group:sum(value for _,value in group),default=())
        else:
            selected = values[:quota]
        utility = sum(value for _,value in selected)
        if utility > best[2]+1e-12 or only_spell is not None and selected:
            best = spell, tuple(target for target,_ in selected), utility
    return best


def generated_spell_potency_modifiers(enemy: NpcParticipantSnapshot) -> tuple[SpellPotencyModifier,...]:
    """A passive acquired Talent affects cast spells, including when Drained.

    This contributes to each actual target's K1 Potency request. It is not a
    blanket immunity to magic or a modifier for raw Miscast consequences.
    """
    from towr.domain.generated_npc_models import TalentId
    from towr.rules.stone_troll import magic_resistance_spell_potency_modifier
    components = enemy.definition.generated_components
    from towr.domain.talent_models import has_talent
    if components is not None and has_talent(components.talents,TalentId.MAGIC_RESISTANCE):
        return (magic_resistance_spell_potency_modifier(),)
    return ()


def complete_pc_casting(state, test, decline, glorious, *, request_override=None):
    from towr.rules.casting_test_resolution import _complete_casting_test
    from towr.rules.casting_action_execution import (_complete_casting_attempt_after_test,
        resolve_casting_action_post_test, prepare_casting_action_miscast)
    from towr.rules.spell_target_preflight import resolve_spell_target_preflight
    from towr.rules.spell_cast_execution import resolve_spell_cast_targets
    if request_override is not None:
        from towr.domain.pc_countercasting_models import PcCastingWindow
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        if type(state.casting_window) is not PcCastingWindow or state.casting_window.start.request != request_override:
            raise ValueError('a frozen Casting source requires its actual native window')
        validate_pc_melee_source_types(request_override,state.casting_window.start.request)
    request = build_pc_casting_request(state) if request_override is None else request_override
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard = actor_wizard(state,request.actor_id)
    casting = _complete_casting_test(request.casting_request,test)
    counter=(state.casting_window.reactions[-1].comparison
        if request_override is not None and state.casting_window.reactions else None)
    execution = _complete_casting_attempt_after_test(request,casting,countercasting=counter,
        fate_glorious=glorious if counter is not None else None)
    post_pool = (counter.state if counter is not None else
        replace(casting.state,miscast_dice=casting.state.miscast_dice+casting.miscast_dice_added))
    from towr.domain.pc_casting_intent_models import prepare_casting_intent,committed_spell_choice
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    intent=(state.casting_window.start.intent if request_override is not None else
        prepare_casting_intent(state,request.actor_id,request.casting_request.lore_id,
            actor_willpower_test(state,request.actor_id,request.casting_request.test.id,casting=True))[0])
    options=dict(maximum_targets=1 if test.honour_bound is not None else None,
        available_successes=post_pool.casting_successes)
    if intent is None:
        spell,targets,_=spell_choice(state,request.actor_id,casting.latest_roll_successes,
            lore_id=request.casting_request.lore_id,**options)
    else:
        spell,targets,_=committed_spell_choice(state,request.actor_id,casting.latest_roll_successes,intent,**options)
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_injury
    if (request.actor_id not in pc_active_actor_ids(state)
            or pc_actor_injury(state,request.actor_id).conditions.has(Condition.DEFENCELESS)):
        spell,targets=None,()
    selection = (CastingSpellSelection(pc_spell_definition(spell).rule_id,pc_spell_definition(spell).lore_id,
        pc_spell_definition(spell).casting_value)
        if spell is not None else None)
    decision = None if post_pool.miscast_dice > wizard.wizard_level else CastingDecisionRequest(
        request.id+':decision',request.actor_id,post_pool,wizard.wizard_level,
        CastingChoice.CAST if selection is not None else CastingChoice.WAIT,selection)
    post = resolve_casting_action_post_test(CastingActionPostTestRequest(request.id+':post',execution,
        wizard.wizard_level,decision))
    preparation = None
    if post_pool.miscast_dice > wizard.wizard_level:
        preparation = prepare_casting_action_miscast(CastingActionMiscastPreparationRequest(
            request.id+':miscast',post, MiscastPreparationRequest(request.id+':prepare',
                post.miscast_pool.roll_request,post.state,selection)))
    casts = preparation.preparation.follow_ups if preparation is not None else post.decision.follow_ups
    source = next((value for value in casts if isinstance(value,SpellCastRequest)),None)
    resolved = None
    origin = None
    if source is not None:
        definition = pc_spell_definition(spell)
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        affected = tuple(IdentifiedSpellTarget(target,
            _magic_potency_modifiers(state,target)) for target in targets)
        subject = ((state.battlefield.spatial.placement_for(targets[0]).zone_id
            if state.battlefield is not None else state.source.facts.zone_id)
            if spell is PcSpellId.FIRE_BREATH else targets[0])
        preflight_request=SpellTargetPreflightRequest(request.id+':preflight',source,
            definition,subject,definition.target_kind,True,affected)
        preflight = resolve_spell_target_preflight(preflight_request)
        resolved = resolve_spell_cast_targets(preflight.execution_request)
        if definition.duration is SpellDuration.POTENCY_TURNS:
            from towr.domain.ongoing_spell_models import OngoingSpellInstance
            from towr.domain.ongoing_spell_lifetime_models import OngoingSpellLifetimeOrigin
            origin=OngoingSpellLifetimeOrigin(OngoingSpellInstance(source.resolution_id+':ongoing',
                state.source.id,preflight_request,resolved),preparation or post,
                tuple(row.entity_id for row in execution.state.participants))
    return PcCastingProof(request,execution,post,preparation,spell if source is not None else None,
        resolved,decline,glorious,ongoing_origin=origin,intent=intent)


def casting_pending(proof, state):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    spell_source = (proof.preparation.preparation.follow_ups if proof.preparation is not None
        else proof.post_test.decision.follow_ups)
    tasks = ()
    if proof.targets is not None and proof.spell_id is not PcSpellId.HAMMERHAND:
        tasks = tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.DAMAGE,effect.target_id,
            pc_spell_damage(proof.spell_id,effect.potency,
                _magic_resilience(state,effect.target_id).is_armoured))
            for effect in proof.targets.follow_ups)
    roll = next((value for value in spell_source if isinstance(value,MiscastRollRequest)),None)
    return PcMagicPending(proof.actor_id,proof.request.id,tasks,roll) if tasks or roll is not None else None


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
    if turn.actor_id not in (*state.source.pc_activation_order,*state.source.npc_activation_order):
        return None
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state
    from towr.domain.pc_actor_models import pc_actor_injury
    wizard = actor_wizard(state,turn.actor_id)
    if wizard is None:
        return None
    magic=actor_magic_state(state,turn.actor_id)
    injury=pc_actor_injury(state,turn.actor_id)
    if magic.casting_lore_id is None or injury_is_defeated(injury):
        return None
    receipt = turn.action_slots[-1].execution if turn.action_slots else None
    from towr.domain.turn_models import ImproviseKind
    if turn.action_slots and (receipt is None or turn.action_slots[-1].declaration.improvise_kind is ImproviseKind.SPELL):
        return None
    if receipt is None and not injury.conditions.has(Condition.DEFENCELESS):
        return None
    source_id = receipt.id if receipt is not None else pc_melee_action_id(state,turn.actor_id)+':incapacitated'
    consumed = tuple(p.source_action_id for p in state.history if type(p) is PcMagicInterruptionProof)
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
    consumed=(*consumed,*(p.result.action.id for p in state.history
        if type(p) is PcOngoingDispelCommitProof and p.skipped_casting is not None))
    if source_id in consumed:
        return None
    from towr.domain.pc_demigryph_models import build_pc_demigryph_strike
    if build_pc_demigryph_strike(state) is not None:
        return None  # The same Attack action still has its committed mount strike.
    identifier = source_id+':skipped-casting'
    if receipt is not None:
        result = resolve_skipped_casting_test_after_action(SkippedCastingTestAfterActionRequest(
            identifier,turn.actor_id,receipt,magic,wizard.wizard_level,consumed))
        pool = result.miscast_pool
    else:
        source = MiscastPoolIncreaseRequest(identifier+':increase',turn.actor_id,1,
            MiscastPoolIncreaseSourceKind.ACTION,source_id,'RULE-MAGIC-004:skipped-casting-test')
        result = pool = resolve_miscast_pool_increase(MiscastPoolResolutionRequest(
            identifier,source,magic,wizard.wizard_level))
    prepared = (prepare_miscast(MiscastPreparationRequest(identifier+':prepare',pool.roll_request,pool.state))
        if pool.roll_request is not None else None)
    return PcMagicInterruptionProof(turn.actor_id,source_id,result,prepared)


def _miscast_tasks_for_state(state, entry, source_id, caster_id, *, support_check=False):
    """Snapshot actual subjects by role and the printed PG159 range.

    A retained allied animal is a profile NPC, not a PC injury/Fate owner.
    Mounted pairs stay one target. Original roster order is kept, followed by
    source-ordered retained bodies, at the moment of the actual Miscast roll.
    """
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,caster_id)
    if entry is MiscastTableEntryId.ARCANE_SPILL and (wizard is None or ELEMENTALISM_LORE_ID not in wizard.lores):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    live=frozenset(pc_active_actor_ids(state))
    party=tuple(actor for actor in state.source.pc_activation_order
        if actor in live or actor==caster_id)
    npcs=(*tuple(actor for actor in state.source.npc_activation_order if actor in live or actor==caster_id),
        *tuple(row.snapshot.state.actor_id for row in state.companions
            if row.snapshot.state.actor_id in live))
    ranges={MiscastTableEntryId.SENSE_OF_LOSS:RangedWeaponRange.MEDIUM,
        MiscastTableEntryId.NAUSEATING_WAVE:RangedWeaponRange.SHORT,
        MiscastTableEntryId.FOOD_SPOILED:RangedWeaponRange.LONG,
        MiscastTableEntryId.ARCANE_SPILL:RangedWeaponRange.SHORT,
        MiscastTableEntryId.HIDEOUS_STENCH:RangedWeaponRange.SHORT,
        MiscastTableEntryId.UNNATURAL_WIND:RangedWeaponRange.SHORT,
        MiscastTableEntryId.EAR_DAMAGE:RangedWeaponRange.SHORT}
    maximum=ranges.get(entry)
    if maximum is not None and state.battlefield is not None:
        bands=tuple(RangedWeaponRange)
        def in_range(actor):
            return actor==caster_id or bands.index(battlefield_range(state.battlefield,caster_id,actor))<=bands.index(maximum)
        party=tuple(actor for actor in party if in_range(actor))
        npcs=tuple(actor for actor in npcs if in_range(actor))
    return pc_miscast_tasks(entry,source_id,caster_id,party,npcs)


def pc_magic_unsupported(state):
    pending = state.magic_pending
    if pending is None or pending.miscast_roll is None or pending.tasks or state.pending or state.pending_wound is not None:
        return None
    roll = pending.miscast_roll
    if _miscast_tasks_for_state(state,roll.entry.id,roll.request_id+':effect',pending.caster_id,
            support_check=True) is None:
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


def _magic_profile_defeat(state,target):
    """Use a real, unambiguous GM fact; a Miscast never fabricates an attacker."""
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,target) is not None:
        return None,None
    decisions=tuple(decision for member in state.source.party for decision in member.defeat_decisions
        if decision.target_id==target)+tuple(decision for decision in state.source.npc_defeat_decisions
            if decision.target_id==target)
    phase=state.magic_pending
    caster=phase.caster_id
    # A real harmful spell has an identified Wound causer and keeps that
    # actor's explicit disposition, even if another PC would choose differently.
    # Environmental/self Miscasts still require an unambiguous separate fact.
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    actual_cast=next((proof for proof in reversed(completed_casting_proofs(state.history))
        if proof.request.id==phase.source_id and proof.targets is not None
        and any(effect.resolution_id==phase.tasks[0].id and effect.target_id==target
            for effect in proof.targets.follow_ups)),None)
    if actual_cast is not None and caster!=target:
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
    from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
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
    return ProfileWoundRequest(task.id+':wound',
        ProfileNpcType(pc_actor_npc_snapshot(state,task.target_id).definition.injury_policy.value),
        injury,negation_options=pc_oath_wound_options(state,task.target_id),living_profile_harm=permission,target_id=task.target_id)


def magic_effect_stagger_request(state, task=None):
    """The same actual Staggered source used by resolution and Faith ledgers."""
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_injury_models import hardy_wound_dice_modifiers
    from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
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
    return StaggerImpactRequest(task.id,task.target_id,policy,injury,False,False,
        minion_stagger_defeat=minion_defeat,
        wound_dice_modifiers=hardy_wound_dice_modifiers(actor_acquired_talents(state,task.target_id))
            if type(injury) is CharacterInjuryState else (),
        wound_negation_options=pc_oath_wound_options(state,task.target_id),living_profile_harm=permission,
        first_stagger_wound=first)


def build_magic_effect(state, rng):
    """Resolve one committed task through its actual Character/profile owner."""
    from towr.domain.injury_models import (CharacterWoundRequest, FixedCharacterWoundRequest,
        CharacterWoundType,ProfileWoundRequest,ProfileNpcType,WoundEntryId,FixedWoundSelection)
    from towr.domain.wound_lifecycle_models import (CharacterWoundLifecycleRollRequest,
        FixedCharacterWoundLifecycleRequest, FixedCharacterWoundLifecycleCompletionRequest)
    from towr.rules.wound_lifecycle_resolution import (roll_character_wound_lifecycle,
        begin_fixed_character_wound_lifecycle,complete_fixed_character_wound_lifecycle)
    from towr.domain.condition_models import ConditionApplicationRequest
    from towr.rules.condition_effect_resolution import resolve_condition_application
    from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
    from towr.rules.stagger_impact_resolution import resolve_stagger_impact
    from towr.rules.injury_resolution import resolve_profile_wound
    from towr.domain.pc_warped_form_models import WarpedFormDecisions
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot,pc_companion,pc_actor_character_body
    from towr.domain.pc_oath_models import pc_oath_wound_options, LadyWoundDecisions
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_injury_models import prepare_hardy_wound,hardy_wound_dice_modifiers
    task = state.magic_pending.tasks[0]
    options = pc_oath_wound_options(state,task.target_id)
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    decisions = pc_martyr_decisions(state,LadyWoundDecisions(WarpedFormDecisions()))
    is_pc = task.target_id in state.source.pc_activation_order
    injury = pc_actor_injury(state, task.target_id)
    character=type(injury) is CharacterInjuryState
    companion = pc_companion(state, task.target_id)
    previous = injury if companion is not None or task.kind is PcMagicTaskKind.DEATH else None
    protected_profile=(type(injury) is ProfileInjuryState and any(
        row.target_id==task.target_id and not row.dead for row in state.morr_protections))
    if injury_is_defeated(injury) and not protected_profile and task.kind is not PcMagicTaskKind.NOTE:
        return PcMagicEffectProof(task, previous_injury=previous)
    subject=CharacterWoundType.PLAYER if is_pc else CharacterWoundType.CHAMPION
    talents=actor_acquired_talents(state,task.target_id)
    result = decision = disposition = None

    def wound(*,fixed=False):
        request=CharacterWoundRequest(task.id+':wound',injury,subject,negation_options=options,
            fixed_entry=FixedWoundSelection(WoundEntryId.EARS_RINGING,11,'RULE-MISCAST-TABLE:ear_damage')
                if fixed else None)
        if not fixed:request=prepare_hardy_wound(request,talents)
        return roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest(task.id,task.target_id,request),
            rng,decisions=decisions)

    def stagger():
        return resolve_stagger_impact(magic_effect_stagger_request(state,task),rng,decisions=decisions)

    if task.kind in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.FIXED_EARS,PcMagicTaskKind.RANDOM_WOUND):
        direct=(task.kind is not PcMagicTaskKind.DAMAGE or task.value>_magic_resilience(state,task.target_id).total)
        if not direct:
            result=stagger()
        elif not character:
            result=resolve_profile_wound(magic_effect_profile_wound_request(state,task),decisions=decisions)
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
    elif task.kind in (PcMagicTaskKind.PRONE,PcMagicTaskKind.BLINDED):
        from towr.domain.pc_undead_minion_models import pc_undead_minion_source
        from towr.domain.undead_minion_models import undead_minion_effect_immunities
        condition = Condition.PRONE if task.kind is PcMagicTaskKind.PRONE else Condition.BLINDED
        result = resolve_condition_application(ConditionApplicationRequest(task.id,injury.conditions,condition,
            'RULE-MISCAST-TABLE:'+task.note.value, immunities=undead_minion_effect_immunities(
                pc_undead_minion_source(state,task.target_id),task.target_id)))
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
    if task.kind is PcMagicTaskKind.DEATH and not character:
        disposition=NpcDefeatDisposition.KILLED
    return PcMagicEffectProof(task,result,decision,previous_injury=previous,gm_disposition=disposition)


def effect_replay_dice(proof):
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult
    from towr.domain.resolution_models import StaggerImpactResult
    if type(proof.result) is DeferredCharacterWound:
        return _ReplayD10(())
    if isinstance(proof.result, CharacterWoundLifecycleRollResult):
        return _ReplayD10(proof.result.wound_result.table_roll.values)
    if isinstance(proof.result, StaggerImpactResult) and proof.result.character_wound is not None:
        return _ReplayD10(proof.result.character_wound.table_roll.values)
    return _ReplayD10(())


def casting_test_actor_updates(state,actor,magic,fate,*,intent=None):
    """Pay the actual Casting Test/body/Fate costs once, before reactions."""
    from towr.domain.pc_magic_actor_models import actor_magic_update
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import _party_update,pc_after_test
    updates=actor_magic_update(state,actor,magic)
    injury=pc_actor_injury(state,actor)
    is_pc=actor in state.source.pc_activation_order
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_grimoire_models import casting_used_hands
        from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
        injury=pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,
            casting_used_hands(state,actor,intent))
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
        updates=casting_test_actor_updates(state,actor,magic,fate if is_pc else None,intent=proof.intent)
        return finish(round_state=proof.execution.state,magic_pending=casting_pending(proof,state),**updates)
    if type(proof) is PcMagicInterruptionProof:
        expected = expected_magic_interruption(state)
        if expected is None:
            raise ValueError('no actual non-Casting opportunity was skipped')
        same(proof,expected)
        magic = proof.preparation.state if proof.preparation is not None else proof.result.state
        roll = proof.preparation.follow_ups[-1] if proof.preparation is not None else None
        return finish(**actor_magic_update(state,proof.actor_id,magic),magic_pending=(
            PcMagicPending(proof.actor_id,proof.source_action_id,(),roll) if roll is not None else None))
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
        dice = effect_replay_dice(proof)
        canonical = build_magic_effect(state,dice)
        dice.exhausted()
        same(proof,canonical)
        task, result = proof.task, proof.result
        updates = dict(magic_pending=replace(pending,tasks=pending.tasks[1:]))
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
            if type(injury) is CharacterInjuryState:
                updates.update(pending=result.follow_ups,pending_wound=result.pending_character_wound,
                    pending_actor_id=task.target_id if result.follow_ups or result.pending_character_wound is not None else None)
            exclude_defeated(result.state)
        elif active and type(result) is ProfileWoundResult:
            updates.update(changed_health(result.state))
            exclude_defeated(result.state)
        elif task.kind in (PcMagicTaskKind.PRONE,PcMagicTaskKind.BLINDED) and active:
            updates.update(changed_health(replace(injury,conditions=result.state)))
            updates['magic_modifiers'] = (*state.magic_modifiers,PcMagicModifier(task.id,task.target_id,task.kind))
        elif task.kind is PcMagicTaskKind.DEATH and active:
            if type(injury) is CharacterInjuryState:
                changed=replace(injury,dead=True)
            else:
                from towr.domain.injury_models import ProfileDirectDeathCause
                changed=replace(injury,defeated=True,defeat_cause=ProfileDirectDeathCause(task.id))
            updates.update(changed_health(changed))
            exclude_defeated(changed)
        elif task.kind in (PcMagicTaskKind.NEXT_TEST_PENALTY,PcMagicTaskKind.FELLOWSHIP_GRIM,
                PcMagicTaskKind.AWARENESS_GRIM) and active:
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

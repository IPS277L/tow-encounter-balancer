"""Morr's Apparition keeps the delusion separate from the target's injury."""
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, ConditionApplicationResult, EffectClassification
from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.injury_models import WoundTableRoll
from towr.domain.pc_bilocation_models import BilocationBody, InitialSpellBody
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.domain.skill_improvise_models import (
    SkillImproviseActionExecutionRequest, SkillImproviseActionExecutionResult, SkillImproviseApproach,
)
from towr.domain.test_models import QualityModifier, Skill, TestQuality, TestRequest, TestResult
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline


APPARITION = PcSpellId.MORRS_APPARITION
APPARITION_RULE_ID = pc_spell_definition(APPARITION).rule_id
REASSURE = CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.SKILL,
    improvise_approach_id=APPARITION_RULE_ID+':reassure')


class ApparitionReaction(str,Enum):
    CONTINUE = 'continue'
    FALL = 'fall'
    FLEE = 'flee'


@dataclass(frozen=True,slots=True)
class PcApparition:
    caster_id: str
    target_id: str
    reaction: ApparitionReaction
    gm_confirmation_id: str
    imagined_wound_dice: tuple[int, ...] = ()
    body: InitialSpellBody | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.caster_id,self.target_id,self.gm_confirmation_id)):
            raise ValueError('Morr’s Apparition requires actual actor IDs and GM confirmation')
        if type(self.reaction) is not ApparitionReaction:
            raise TypeError('Morr’s Apparition needs the exact GM-confirmed reaction')
        if self.body is not None and type(self.body) is not InitialSpellBody:
            raise TypeError('apparition requires its exact physical recipient declaration')
        if (type(self.imagined_wound_dice) is not tuple
                or self.imagined_wound_dice and (len(self.imagined_wound_dice) != 3
                    or any(type(die) is not int or not 1 <= die <= 10 for die in self.imagined_wound_dice))):
            raise ValueError('initial imagined wound requires exactly three confirmed d10 values')


@dataclass(frozen=True,slots=True)
class PcApparitionHelp:
    helper_id: str
    target_id: str
    round_number: int
    gm_confirmation_id: str
    body: BilocationBody | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.helper_id,self.target_id,self.gm_confirmation_id)):
            raise ValueError('apparition help requires two actual actor IDs and GM confirmation')
        if self.helper_id == self.target_id or type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('apparition help needs another actor and an actual round')
        if self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('apparition help requires its exact physical recipient')


def validate_apparition_scene(scene):
    for rows,kind in ((scene.apparitions,PcApparition),(scene.apparition_help,PcApparitionHelp)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('apparition scene requires immutable typed declarations')
        for row in rows:
            replace(row)
    if len({row.caster_id for row in scene.apparitions}) != len(scene.apparitions):
        raise ValueError('one apparition target per caster')
    if len({(row.helper_id,row.round_number) for row in scene.apparition_help}) != len(scene.apparition_help):
        raise ValueError('one reassurance offer per helper and round')
    if any(row.target_id not in {fact.target_id for fact in scene.apparitions} for row in scene.apparition_help):
        raise ValueError('reassurance requires its declared apparition target')
    from towr.domain.pc_bilocation_models import bilocation_declaration
    if any(row.body is not None and bilocation_declaration(scene,row.target_id) is None
            for row in (*scene.apparitions,*scene.apparition_help)):
        raise ValueError('apparition physical recipient requires a Bilocation declaration')


def validate_apparition_actors(scene,sides,max_rounds,profiles):
    if scene is None or not scene.apparitions:
        return
    for row in scene.apparitions:
        if row.caster_id not in sides or row.target_id not in sides:
            raise ValueError('apparition needs actual caster and target')
        if row.target_id in profiles:
            profile = profiles[row.target_id]
            if profile is None or profile.reason is None or profile.willpower is None:
                raise ValueError('apparition needs actual Reason and Willpower of its declared target')
    for row in scene.apparition_help:
        if row.helper_id not in sides or sides[row.helper_id] != sides[row.target_id] or row.round_number > max_rounds:
            raise ValueError('reassurance needs an actual ally and round')
        if row.helper_id in profiles:
            profile = profiles[row.helper_id]
            if profile is None or profile.fellowship is None or profile.leadership is None:
                raise ValueError('reassurance needs actual Fellowship and Leadership')


def apparition_effect_placements(state,effect,instance_id,*,initial=None,creation_index=None):
    """Physical ownership of a delusion, including independent recognition."""
    from towr.domain.pc_bilocation_combat import formal_effect_placements
    initial_body = None if initial is None else next(row.body for row in state.source.battlefield.apparitions
        if row.caster_id == initial.instance.caster_id)
    return formal_effect_placements(state,effect,initial=initial,creation_index=creation_index,
        initial_body=initial_body,apparition_id=instance_id)


def apparition_placements(state,row,effect):
    from towr.domain.pc_ongoing_spell_models import PcInitialOngoingSpell
    initial = type(row) is PcInitialOngoingSpell
    return apparition_effect_placements(state,effect,row.instance.id,initial=row if initial else None,
        creation_index=None if initial else row.creation_history_index)


def active_apparitions(state,actor=None):
    scene = state.source.battlefield
    if scene is None or not scene.apparitions:
        return ()
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes, active_initial_spell_effects
    def affected(row,effect):
        placements = apparition_placements(state,row,effect)
        return bool(placements) if actor is None else actor in placements

    initial = tuple((row,effect) for row in state.source.ongoing_spells if row.spell_id is APPARITION
        for effect in active_initial_spell_effects(state,row) if affected(row,effect))
    return (*initial, *((lifetime,effect) for lifetime in pc_cast_spell_lifetimes(state)
        if lifetime.instance.preflight.definition.rule_id == APPARITION_RULE_ID
        for effect in lifetime.active_effects if affected(lifetime,effect)))


def apparition_target_placement(state,caster):
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    scene = state.source.battlefield
    fact = None if scene is None else next((row for row in scene.apparitions if row.caster_id == caster),None)
    return None if fact is None or fact.body is InitialSpellBody.BOTH else declared_bilocation_placement(state,fact.target_id,fact.body)


def apparition_plan(state,caster,targets,potency):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities

    scene = state.source.battlefield
    if scene is None:
        return SpellChoice()
    fact = next((row for row in scene.apparitions if row.caster_id == caster),None)
    if fact is None or fact.body is InitialSpellBody.BOTH:
        return SpellChoice()
    owner = fact.target_id
    target = apparition_target_placement(state,caster)
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.pc_gullet_models import gullet_area_target_allowed
    if (target is None or not gullet_area_target_allowed(state,caster,target)
            or platter_prevents_violence(state,caster,target) or (targets is not None and target not in targets)):
        return SpellChoice()
    if owner not in pc_active_actor_ids(state) or active_apparitions(state,target):
        return SpellChoice()
    if battlefield_range(state.battlefield,caster,target) not in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT):
        return SpellChoice()
    from towr.domain.pc_social_illusion_models import confirmed_skeleton
    if confirmed_skeleton(scene,owner) or any(immunity.classification is EffectClassification.PSYCHOLOGICAL
            for immunity in pc_undead_psychological_immunities(state,owner)):
        return SpellChoice()
    value = spell_effect_potency(state,owner,pc_spell_definition(APPARITION),potency)
    return SpellChoice(APPARITION,(target,),.45+.25*value) if value else SpellChoice()


@dataclass(frozen=True,slots=True)
class PcApparitionAppearance:
    fact: PcApparition
    imagined_wound: WoundTableRoll | None


def apparition_appearance(state,task,rng):
    from towr.rules.wound_table import lookup_wound

    caster = state.magic_pending.caster_id
    fact = next(row for row in state.source.battlefield.apparitions
        if row.caster_id == caster and row.target_id == task.target_id)
    wound = None
    if task.target_id in state.source.pc_activation_order:
        dice = tuple(rng.randint(1,10) for _ in range(3))
        wound = WoundTableRoll(3,dice,sum(dice),lookup_wound(sum(dice)))
    return PcApparitionAppearance(fact,wound)


def validate_initial_apparition(scene,caster,targets,pc_ids,seen,*,active_bilocators=()):
    from towr.domain.pc_social_illusion_models import confirmed_skeleton
    fact = None if scene is None else next((row for row in scene.apparitions if row.caster_id == caster),None)
    if fact is None or targets != (fact.target_id,):
        raise ValueError('initial apparition needs its matching declaration and one active illusion per target')
    if (fact.target_id in active_bilocators) != (fact.body is not None):
        raise ValueError('initial apparition requires its actual physical recipient')
    keys = {(fact.target_id,body) for body in ((InitialSpellBody.FIRST,InitialSpellBody.SECOND)
        if fact.body is InitialSpellBody.BOTH else (fact.body,))}
    if keys & seen:
        raise ValueError('initial apparition needs one active illusion per physical recipient')
    if confirmed_skeleton(scene,fact.target_id):
        raise ValueError('initial apparition cannot affect an immune Skeleton')
    if bool(fact.imagined_wound_dice) != (fact.target_id in pc_ids):
        raise ValueError('initial apparition requires prior 3d10 for a PC and the declared reaction for NPCs')
    seen.update(keys)
    return fact


def validate_apparition_body_sources(scene,initial_casters,initial_bilocators):
    if scene is None:
        return
    for row in scene.apparitions:
        if row.body is InitialSpellBody.BOTH and row.caster_id not in initial_casters:
            raise ValueError('inherited apparition requires a confirmed initial spell')
        if row.target_id in initial_bilocators and row.body is None:
            raise ValueError('apparition requires its actual physical recipient')
    for row in scene.apparition_help:
        if row.target_id in initial_bilocators and row.body is None:
            raise ValueError('reassurance requires its actual physical recipient')


@dataclass(frozen=True,slots=True)
class PcInitialApparitionAppearance:
    instance_id: str
    appearance: PcApparitionAppearance
    falls: tuple[tuple[BilocationImpactTarget | None, ConditionApplicationResult], ...] = ()

    @property
    def id(self):
        return self.instance_id + ':initial-apparition'


def expected_initial_apparition(state):
    if not state.source.ongoing_spells or state.round_state.round_number != 1:
        return None
    from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance
    from towr.domain.pc_raise_dead_models import PcInitialSkeletonAppearance
    from towr.domain.pc_spectral_steed_models import PcSpectralArrival
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement, bilocation_body_view
    from towr.domain.condition_models import ConditionApplicationRequest
    from towr.rules.condition_effect_resolution import resolve_condition_application
    from towr.rules.wound_table import lookup_wound
    if state.history and type(state.history[-1]) not in (PcRanaldLuckPreludeProof,PcBilocationAppearance,
            PcInitialSkeletonAppearance,PcSpectralArrival,PcInitialApparitionAppearance):
        return None
    opened = {proof.instance_id for proof in state.history if type(proof) is PcInitialApparitionAppearance}
    for row in state.source.ongoing_spells:
        if row.spell_id is not APPARITION or row.instance.id in opened or not active_initial_spell_effects(state,row):
            continue
        fact = next(fact for fact in state.source.battlefield.apparitions if fact.caster_id == row.instance.caster_id)
        dice = fact.imagined_wound_dice
        wound = WoundTableRoll(3,dice,sum(dice),lookup_wound(sum(dice))) if dice else None
        appearance = PcInitialApparitionAppearance(row.instance.id,PcApparitionAppearance(fact,wound))
        if fact.reaction is not ApparitionReaction.FALL:
            return appearance
        effect, = active_initial_spell_effects(state,row)
        targets = bilocation_targets_by_placement(state)
        falls = []
        for placement in apparition_placements(state,row,effect):
            body = targets.get(placement)
            view = state if body is None else bilocation_body_view(state,body)
            request = ConditionApplicationRequest(appearance.id+':fall:'+placement,
                pc_actor_injury(view,fact.target_id).conditions,Condition.PRONE,APPARITION_RULE_ID)
            falls.append((body,resolve_condition_application(request)))
        return replace(appearance,falls=tuple(falls))
    return None


def project_initial_apparition(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_bilocation_combat import current_bilocation_target

    _same(proof,expected_initial_apparition(state),'initial apparition changed its prior wound or reaction')
    updates = {}
    fact = proof.appearance.fact
    current = current_bilocation_target(state,fact.target_id)
    for body,application in proof.falls:
        if body != current:
            continue
        injury = pc_actor_injury(state,fact.target_id)
        _put_injury(state,updates,fact.target_id,replace(injury,conditions=application.state))
    return updates


def apparition_fleeing(state,actor):
    scene = state.source.battlefield
    if scene is None or not any(row.target_id == actor and row.reaction is ApparitionReaction.FLEE
            for row in scene.apparitions):
        return False
    casters = {lifetime.instance.caster_id for lifetime,_ in active_apparitions(state,actor)}
    return any(row.target_id == actor and row.caster_id in casters and row.reaction is ApparitionReaction.FLEE
        for row in scene.apparitions)


@dataclass(frozen=True,slots=True)
class PcApparitionDiscovery:
    actor_id: str
    instance_id: str
    potency: int
    round_number: int
    test: TestRequest
    result: TestResult
    decline: 'PcFateDecline | None' = None
    glorious: 'FateGloriousSpendResult | None' = None
    body: BilocationImpactTarget | None = None

    @property
    def ended(self):
        return self.result.effective_successes >= self.potency


@dataclass(frozen=True,slots=True)
class PcApparitionReassurance:
    offer: PcApparitionHelp
    instance_id: str
    potency: int
    execution: SkillImproviseActionExecutionResult
    decline: 'PcFateDecline | None' = None
    glorious: 'FateGloriousSpendResult | None' = None
    body: BilocationImpactTarget | None = None

    @property
    def actor_id(self):
        return self.offer.helper_id

    @property
    def ended(self):
        return self.execution.test_result.effective_successes >= self.potency


def prepare_apparition_discovery(state):
    turn = state.round_state.active_turn
    if (turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    actor = turn.actor_id
    active = active_apparitions(state,actor)
    if not active:
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    from towr.domain.pc_bilocation_combat import (
        active_bilocation_channel, expected_channel_boundary, current_bilocation_target, surviving_bilocation_target,
    )
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId

    channel = active_bilocation_channel(state)
    ready = (_end_phase_ready(state) if channel is None else
        expected_channel_boundary(state,check_apparition=False) is not None)
    if actor not in pc_active_actor_ids(state) or not ready:
        return None
    conscious = next((row.current_consciousness for row in state.faith_actors if row.actor_id == actor),None)
    if conscious is not None and not conscious.conscious:
        return None
    lifetime,effect = active[0]
    instance = lifetime.instance
    round_number = state.round_state.round_number
    body = current_bilocation_target(state,actor) or surviving_bilocation_target(state,actor)
    if any(type(proof) is PcApparitionDiscovery and proof.actor_id == actor and proof.round_number == round_number
            and proof.body == body
            for proof in state.history):
        return None
    identity = '' if body is None else ':'+body.body_id
    test = _social_test(state,actor,pc_melee_action_id(state,actor)+':apparition'+identity+':willpower',Skill.WILLPOWER,
        instance.caster_id,sight_required=False,honour=False)
    if not pc_actor_injury(state,actor).conditions.has(Condition.DRAINED) and any(
            actor_has_talent(state,actor,talent) for talent in (TalentId.WIZARD,TalentId.TOUCHED_BY_THE_WINDS)):
        test = replace(test,quality_modifiers=(*test.quality_modifiers,
            QualityModifier(APPARITION_RULE_ID,TestQuality.GLORIOUS)))
    return actor,instance.id,effect.potency,round_number,test,body


def selected_apparition_help(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.apparition_help or turn is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration != REASSURE):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_bilocation_combat import (
        bilocation_can_release, bilocation_targets_by_placement, bilocation_body_view, surviving_bilocation_target,
        declared_bilocation_placement,
    )
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_hold_line_models import _heard
    from towr.domain.pc_golden_voice_models import _available_body, _voice_owner
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    helper = turn.actor_id
    active = pc_active_actor_ids(state,pc_actor_side(state,helper))
    from towr.domain.pc_actor_models import pc_actor_injury
    voice = _voice_owner(state,helper)
    if (helper not in active or not _available_body(state,helper) or not bilocation_can_release(state,helper)
            or pc_actor_injury(state,helper).conditions.has(Condition.BROKEN)
            or apparition_fleeing(state,helper) or pit_burial(state,helper) is not None
            or voice is not None and not voice.voice_available_confirmed):
        return None
    for row in scene.apparition_help:
        if (row.helper_id,row.round_number) != (helper,state.round_state.round_number) or row.target_id not in active:
            continue
        placement = declared_bilocation_placement(state,row.target_id,row.body)
        if placement is None or battlefield_range(state.battlefield,helper,placement) is not RangedWeaponRange.CLOSE:
            continue
        body = bilocation_targets_by_placement(state).get(placement)
        view = state if body is None else bilocation_body_view(state,body)
        if not _heard(view,helper,row.target_id):
            continue
        effects = active_apparitions(state,placement)
        if effects:
            lifetime,effect = effects[0]
            return row,lifetime.instance.id,effect.potency,body or surviving_bilocation_target(state,row.target_id)
    return None


def apparition_restricts_preparation(state):
    turn = state.round_state.active_turn
    return (turn is not None and not turn.action_slots
        and (apparition_fleeing(state,turn.actor_id) or selected_apparition_help(state) is not None))


def build_apparition_reassurance(state,offer):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    actor = offer.helper_id
    identifier = pc_melee_action_id(state,actor)+':apparition:reassure'
    test = _social_test(state,actor,identifier+':leadership',Skill.LEADERSHIP,offer.target_id,sight_required=False)
    return SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,pc_actor_injury(state,actor).conditions,
        1,SkillImproviseApproach(REASSURE.improvise_approach_id,Skill.LEADERSHIP),test)


def project_apparition_check(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise
    updates = {}
    if type(proof) is PcApparitionDiscovery:
        prepared = prepare_apparition_discovery(state)
        if prepared is None:
            raise ValueError('apparition discovery needs the actual end of the affected actor’s turn')
        actor,instance,potency,round_number,test,body = prepared
        test = project_distract_test(state,updates,actor,Skill.WILLPOWER,test,proof.result,
            proof.decline,proof.glorious,allow_honour=False)
        canonical = PcApparitionDiscovery(actor,instance,potency,round_number,test,
            proof.result,proof.decline,proof.glorious,body)
    else:
        selected = selected_apparition_help(state)
        if selected is None or not state.round_state.active_turn.action_slots:
            raise ValueError('reassurance needs the actual reserved action and Close ally')
        offer,instance,potency,body = selected
        request = build_apparition_reassurance(state,offer)
        roll = proof.execution.test_result
        test = project_distract_test(state,updates,offer.helper_id,Skill.LEADERSHIP,request.test,roll,
            proof.decline,proof.glorious,action=CombatActionKind.IMPROVISE)
        execution = complete_skill_improvise(replace(request,test=test),roll,prepare_skill_improvise(request))
        canonical = PcApparitionReassurance(offer,instance,potency,execution,proof.decline,proof.glorious,body)
        updates['round_state'] = execution.round_state
    _same(proof,canonical,'apparition check changed its actual spell, Test or action')
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
    return updates

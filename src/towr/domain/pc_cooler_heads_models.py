"""Cooler Heads Prevail, one paid Leadership Test (GM1.1 VII104)."""
from __future__ import annotations
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.pc_npc_psychology_models import COOLER_HEADS_RULE_ID, actor_npc_support
from towr.domain.skill_improvise_models import (SkillImproviseActionExecutionRequest,
    SkillImproviseActionExecutionResult, SkillImproviseApproach)
from towr.domain.test_models import Skill, TestResult
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.pc_bilocation_models import BilocationBody
    from towr.domain.bilocation_impact_models import BilocationImpactTarget
    from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState


COOLER_HEADS_DECLARATION = CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.SKILL,improvise_approach_id=COOLER_HEADS_RULE_ID)


@dataclass(frozen=True, slots=True)
class CoolerHeadsBodyTarget:
    actor_id: str
    body: BilocationBody

    def __post_init__(self):
        from towr.domain.pc_bilocation_models import BilocationBody
        if type(self.actor_id) is not str or not self.actor_id.strip() or type(self.body) is not BilocationBody:
            raise TypeError('Cooler Heads requires its actual target and physical body')


@dataclass(frozen=True, slots=True)
class CoolerHeadsUse:
    id: str
    gm_confirmation_id: str
    actor_id: str
    round_number: int
    target_ids: tuple[str, ...]
    target_bodies: tuple[CoolerHeadsBodyTarget, ...] = ()

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.id,self.gm_confirmation_id,self.actor_id)):
            raise ValueError('Cooler Heads requires its actual GM confirmation and speaker')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Cooler Heads requires its actual battle round')
        if (type(self.target_ids) is not tuple or not self.target_ids
                or any(type(value) is not str or not value.strip() for value in self.target_ids)
                or len(set(self.target_ids)) != len(self.target_ids)):
            raise ValueError('Cooler Heads requires distinct ordered actual target IDs')
        if (type(self.target_bodies) is not tuple or any(type(row) is not CoolerHeadsBodyTarget
                or row.actor_id not in self.target_ids for row in self.target_bodies)
                or len(set(self.target_bodies))!=len(self.target_bodies)):
            raise ValueError('Cooler Heads requires distinct actual listed body recipients')
        for row in self.target_bodies:replace(row)


def validate_cooler_heads_uses(scene, actor_sources, max_rounds):
    if scene is None:
        return
    from towr.domain.npc_support_models import npc_support_source
    rows = scene.cooler_heads_uses
    if type(rows) is not tuple or any(type(row) is not CoolerHeadsUse for row in rows):
        raise TypeError('Cooler Heads declarations retain exact immutable scene facts')
    ids, turns = set(), set()
    for row in rows:
        replace(row)
        key = (row.round_number,row.actor_id)
        if row.id in ids or key in turns or row.round_number > max_rounds:
            raise ValueError('Cooler Heads admits one declared attempt per actual own turn')
        ids.add(row.id)
        turns.add(key)
        # Actor sources are actual descriptions; original IDs have no late-arrival aliases.
        owner = actor_sources.get(row.actor_id)
        if owner is None or any(target not in actor_sources for target in row.target_ids):
            raise ValueError('Cooler Heads declaration requires actual original scene actors')
        bilocators={fact.caster_id for fact in scene.bilocations}
        if {target.actor_id for target in row.target_bodies}!=bilocators.intersection(row.target_ids):
            raise ValueError('Cooler Heads requires explicit body choices exactly for Bilocation recipients')
        source = getattr(owner,'support',None)
        if source is None and hasattr(owner,'definition'):
            source = npc_support_source(owner.definition)
        if source is None or not source.cooler_heads:
            raise ValueError('Cooler Heads declaration requires its actual source ability')


@dataclass(frozen=True, slots=True)
class PcCoolerHeadsTarget:
    actor_id: str
    body: BilocationImpactTarget | None

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise ValueError('Cooler Heads retains the actual recipient')
        if self.body is not None:
            from towr.domain.bilocation_impact_models import BilocationImpactTarget
            if type(self.body) is not BilocationImpactTarget or self.body.effect.caster_id != self.actor_id:
                raise ValueError('Cooler Heads retains the actual physical recipient')
            replace(self.body)


@dataclass(frozen=True, slots=True)
class PcCoolerHeadsSelection:
    actor_id: str
    use: CoolerHeadsUse | None
    targets: tuple[PcCoolerHeadsTarget, ...]

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise ValueError('Cooler Heads requires its actual speaker')
        if self.use is not None:
            if type(self.use) is not CoolerHeadsUse or self.use.actor_id != self.actor_id:
                raise ValueError('Cooler Heads retains its actual GM declaration')
            replace(self.use)
        if (type(self.targets) is not tuple or not self.targets
                or any(type(target) is not PcCoolerHeadsTarget for target in self.targets)
                or len(set(self.targets)) != len(self.targets)):
            raise ValueError('Cooler Heads retains distinct eligible recipients')
        for target in self.targets:
            replace(target)


def persistent_distraction_without_hatred(state, actor, injury):
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect, WoundEffectDuration
    from towr.domain.pc_medical_models import medical_suppressions
    retained = pc_ailment_conditions(state,actor) | external_magic_conditions(state,actor) | pc_prayer_ongoing_conditions(state,actor)
    if type(injury) is CharacterInjuryState:
        retained |= frozenset(effect.condition for effect in injury.active_wound_effects
            if type(effect) is WoundConditionEffect and effect.duration is not WoundEffectDuration.UNTIL_REMOVED)
        retained |= frozenset(effect.condition for suppression in medical_suppressions(state).suppressions
            if suppression.target_id == actor for effect in suppression.suppressed_effects
            if type(effect) is WoundConditionEffect and not injury.wounds[effect.wound_sequence-1].healed
            and effect.duration is not WoundEffectDuration.UNTIL_REMOVED)
    return Condition.DISTRACTED in retained


def _persistent_condition(state, actor, injury):
    from towr.domain.pc_hatred_models import visible_hated_enemies
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_catalog import TalentId
    hatred = next((talent for talent in actor_acquired_talents(state,actor) if talent.id is TalentId.HATRED),None)
    return (persistent_distraction_without_hatred(state, actor, injury) or hatred is not None
        and bool(visible_hated_enemies(state,actor,hatred)))


def _removable(state, actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import active_distract_source
    from towr.domain.pc_troll_stupidity_models import active_stupidity
    from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect, WoundEffectDuration
    injury = pc_actor_injury(state,actor)
    if not injury.conditions.has(Condition.DISTRACTED):
        return False
    if not _persistent_condition(state,actor,injury):
        return True
    return (active_distract_source(state,actor) is not None or any(row.actor_id == actor for row in state.npc_distractions)
        or active_stupidity(state,actor)
        or type(injury) is CharacterInjuryState and any(type(effect) is WoundConditionEffect
            and effect.condition is Condition.DISTRACTED and effect.duration is WoundEffectDuration.UNTIL_REMOVED
            for effect in injury.active_wound_effects))


def selected_cooler_heads(state, *, paid=False):
    turn = state.round_state.active_turn
    if (turn is None or state.battlefield is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None or state.ongoing_dispel_window is not None
            or state.interceptions):
        return None
    actor = turn.actor_id
    source = actor_npc_support(state,actor)
    if source is None or not source.cooler_heads:
        return None
    from towr.domain.pc_hold_line_models import _can_command, hearing_from_zone
    from towr.domain.pc_seance_models import has_spoken_voice
    if not _can_command(state,actor) or not has_spoken_voice(state,actor):
        return None
    if paid:
        if not turn.action_slots or turn.action_slots[-1].closed or turn.action_slots[-1].declaration != COOLER_HEADS_DECLARATION:
            return None
    elif turn.action_slots:
        return None
    if any(type(row) is PcCoolerHeadsActionProof and row.actor_id == actor
            and row.execution.previous_round_state.round_number == state.round_state.round_number for row in state.history):
        return None
    use = next((row for row in state.source.battlefield.cooler_heads_uses
        if row.actor_id == actor and row.round_number == state.round_state.round_number),None)
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side, pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_bilocation_combat import (bilocation_body_targets,bilocation_body_view,
        declared_bilocation_placement,current_bilocation_target,surviving_bilocation_target)
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    active = pc_active_actor_ids(state)
    candidates = use.target_ids if use is not None else (actor,*(target for target in active
        if target != actor and pc_actor_side(state,target) is pc_actor_side(state,actor)))
    targets=[]
    origin=state.battlefield.spatial.placement_for(actor).zone_id
    for target in candidates:
        if target not in active:continue
        bodies=bilocation_body_targets(state,target)
        if use is None:
            recipients=tuple(bodies.items()) if bodies else ((target,surviving_bilocation_target(state,target)),)
            recipients=tuple(sorted(recipients,key=lambda row:row[0]!=target))
        else:
            declared=tuple(row.body for row in use.target_bodies if row.actor_id==target)
            if declared:
                recipients=tuple((position,bodies.get(position) or surviving_bilocation_target(state,target))
                    for body in declared if (position:=declared_bilocation_placement(state,target,body)) is not None)
            else:recipients=((target,current_bilocation_target(state,target)),)
        for placement,body in recipients:
            view=state if body is None else bilocation_body_view(state,body)
            if injury_is_defeated(pc_actor_injury(view,target)) or not _removable(view,target):continue
            distance=battlefield_range(state.battlefield,pc_spatial_actor_id(state,actor),placement)
            if distance not in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM):continue
            if placement!=actor and not hearing_from_zone(view,origin,target):continue
            targets.append(PcCoolerHeadsTarget(target,body))
    return PcCoolerHeadsSelection(actor,use,tuple(targets)) if targets else None


def build_cooler_heads_action(state):
    selection = selected_cooler_heads(state,paid=True)
    if selection is None:
        raise ValueError('Cooler Heads requires its actual paid attempt and eligible targets')
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    actor = selection.actor_id
    identifier = pc_melee_action_id(state,actor)+':cooler-heads'
    test = longbeard_recovery_test(state,actor,_social_test(state,actor,identifier+':leadership',
        Skill.LEADERSHIP,None,sight_required=False))
    return selection, SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,
        pc_actor_injury(state,actor).conditions,len(state.round_state.active_turn.action_slots),
        SkillImproviseApproach(COOLER_HEADS_RULE_ID,Skill.LEADERSHIP),test)


@dataclass(frozen=True, slots=True)
class PcCoolerHeadsEffect:
    target: PcCoolerHeadsTarget
    previous_injury: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState

    def __post_init__(self):
        from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
        if type(self.target) is not PcCoolerHeadsTarget:
            raise TypeError('Cooler Heads requires its exact selected body')
        replace(self.target)
        if type(self.previous_injury) not in (CharacterInjuryState,ProfileInjuryState) or type(self.injury) is not type(self.previous_injury):
            raise TypeError('Cooler Heads retains its actual body before and after')
        replace(self.previous_injury)
        replace(self.injury)


@dataclass(frozen=True, slots=True)
class PcCoolerHeadsActionProof:
    selection: PcCoolerHeadsSelection
    execution: SkillImproviseActionExecutionResult
    effects: tuple[PcCoolerHeadsEffect, ...]

    def __post_init__(self):
        if (type(self.selection) is not PcCoolerHeadsSelection or type(self.execution) is not SkillImproviseActionExecutionResult
                or type(self.execution.test_result) is not TestResult
                or self.execution.source_request.actor_id != self.selection.actor_id
                or self.execution.source_request.approach != SkillImproviseApproach(COOLER_HEADS_RULE_ID,Skill.LEADERSHIP)):
            raise ValueError('Cooler Heads retains its actual paid Leadership Test')
        replace(self.selection)
        replace(self.execution)
        if (type(self.effects) is not tuple or any(type(effect) is not PcCoolerHeadsEffect for effect in self.effects)
                or tuple(effect.target for effect in self.effects) != self.selection.targets[:self.execution.test_result.effective_successes]):
            raise ValueError('Cooler Heads uses one success for each selected actual target')
        for effect in self.effects:
            replace(effect)

    @property
    def id(self): return self.execution.request_id

    @property
    def actor_id(self): return self.selection.actor_id

    @property
    def tests(self): return ((self.actor_id,self.execution.source_request.test,self.execution.test_result),)

    @property
    def target_ids(self): return tuple(effect.target.actor_id for effect in self.effects)

    def affects_body(self,actor,body):
        return any(effect.target.actor_id==actor and effect.target.body==body for effect in self.effects)

    @property
    def applied_rule_ids(self): return (COOLER_HEADS_RULE_ID,*self.execution.applied_rule_ids)


def cooler_heads_affects_focused_body(state,proof,actor):
    from towr.domain.pc_bilocation_combat import current_bilocation_target,surviving_bilocation_target
    body=current_bilocation_target(state,actor) or surviving_bilocation_target(state,actor)
    return proof.affects_body(actor,body)

def _after_removal(state, actor, injury):
    from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect, WoundEffectDuration
    retained = _persistent_condition(state,actor,injury)
    changes = {}
    if type(injury) is CharacterInjuryState:
        changes['active_wound_effects'] = tuple(effect for effect in injury.active_wound_effects if not (
            type(effect) is WoundConditionEffect and effect.condition is Condition.DISTRACTED
            and effect.duration is WoundEffectDuration.UNTIL_REMOVED))
    if not retained:
        changes['conditions'] = injury.conditions.without_condition(Condition.DISTRACTED)
    return replace(injury,**changes)


def _completion(state, selection, request, test):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_bilocation_combat import bilocation_body_view,current_bilocation_target,surviving_bilocation_target
    from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise
    updates={}
    project_distract_test(state,updates,request.actor_id,Skill.LEADERSHIP,request.test,test,None,None,
        action=CombatActionKind.IMPROVISE)
    execution = complete_skill_improvise(request,test,prepare_skill_improvise(request))
    effects=[]
    focused_targets=[]
    for target in selection.targets[:test.effective_successes]:
        view = MorrPhysicalView(state,updates)
        current=current_bilocation_target(view,target.actor_id) or surviving_bilocation_target(view,target.actor_id)
        parked=target.body is not None and target.body!=current
        if parked:view=bilocation_body_view(view,target.body)
        injury = pc_actor_injury(view,target.actor_id)
        after = _after_removal(view,target.actor_id,injury)
        effects.append(PcCoolerHeadsEffect(target,injury,after))
        if not parked:
            focused_targets.append(target.actor_id)
            _put_injury(state,updates,target.actor_id,after)
    proof = PcCoolerHeadsActionProof(selection,execution,tuple(effects))
    updates['npc_distractions'] = tuple(row for row in state.npc_distractions if row.actor_id not in focused_targets)
    updates['round_state'] = execution.round_state
    return proof,updates


def resolve_cooler_heads_action(state,rng,decisions):
    from towr.rules.test_resolution import resolve_test
    selection, request = build_cooler_heads_action(state)
    test = resolve_test(request.test,rng,decisions=decisions)
    return _completion(state,selection,request,test)[0]


def project_cooler_heads_action(state,proof):
    from towr.domain._pc_projection_common import _same
    selection,request = build_cooler_heads_action(state)
    expected,updates = _completion(state,selection,request,proof.execution.test_result)
    _same(proof,expected,'Cooler Heads changed its actual Test, cost or selected recipient')
    return updates

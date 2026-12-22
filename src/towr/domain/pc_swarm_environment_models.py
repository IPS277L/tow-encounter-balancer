"""GM-confirmed environmental Skill Tests against an actual Swarm, GM1.1 VII134/160."""
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.exacting_test_models import ExactingTestContributionRequest,ExactingTestContributionResult
from towr.domain.skill_improvise_models import (
    SkillImproviseActionExecutionRequest, SkillImproviseActionExecutionResult, SkillImproviseApproach,
)
from towr.domain.swarm_models import SWARM_EXTERMINATION_RULE_ID,complete_swarm_progress,is_swarm_injury
from towr.domain.test_models import Skill,TestProfile,TestResult
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline


SWARM_ENVIRONMENT_RULE_ID = SWARM_EXTERMINATION_RULE_ID+':environment'
SWARM_ENVIRONMENT_DECLARATION = CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.SKILL,improvise_approach_id=SWARM_ENVIRONMENT_RULE_ID)


@dataclass(frozen=True,slots=True)
class PcSwarmEnvironmentalTest:
    actor_id: str
    target_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.actor_id,self.target_id,self.gm_confirmation_id))
                or self.actor_id==self.target_id):
            raise ValueError('environmental extermination needs distinct actors and actual GM confirmation')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('environmental extermination requires its actual positive round')
        if type(self.skill) is not Skill:
            raise TypeError('environmental extermination requires its exact GM-confirmed Skill')


def swarm_environment_skill_profile(description,skill):
    """A confirmed environment cannot invent a missing actor Skill rating."""
    if callable(getattr(description,'characteristic_for_skill',None)):
        return TestProfile(description.characteristic_for_skill(skill),description.skill_rating(skill))
    direct={Skill.MELEE:'weapon_skill',Skill.DEFENCE:'weapon_skill',Skill.BRAWN:'strength',
        Skill.ATHLETICS:'agility',Skill.ENDURANCE:'toughness',Skill.THROWING:'ballistic_skill'}
    if skill in direct:
        characteristic=getattr(description,direct[skill],None)
        rating=getattr(description,skill.value,None)
        if characteristic is not None and rating is not None:
            return TestProfile(characteristic,rating)
    if skill is Skill.SHOOTING:
        ranged=getattr(description,'ranged',None)
        if ranged is not None:
            return TestProfile(ranged.ballistic_skill,ranged.shooting)
    if skill not in (Skill.SHOOTING,*direct):
        profile=getattr(description,skill.value+'_profile',None)
        if profile is not None:
            return profile
    raise ValueError(f'environmental extermination requires actual {skill.value} Skill source')


def selected_swarm_environment_test(state,*,paid=False):
    turn=state.round_state.active_turn
    scene=state.source.battlefield
    if (scene is None or turn is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    if paid:
        if not turn.action_slots or turn.action_slots[-1].closed or turn.action_slots[-1].declaration!=SWARM_ENVIRONMENT_DECLARATION:
            return None
    elif turn.action_slots:
        return None
    uses=getattr(scene,'swarm_environmental_tests',())
    if not uses:return None
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:return None
    use=next((row for row in uses if row.actor_id==turn.actor_id
        and row.round_number==state.round_state.round_number),None)
    if use is None:return None
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_side,pc_combatant_actor_ids,pc_spatial_actor_id
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.pc_gullet_models import gullet_target_allowed
    from towr.domain.pc_pit_of_despair_models import pit_burial
    actors=pc_combatant_actor_ids(state)
    if (use.actor_id not in actors or use.target_id not in actors
            or not _available_body(state,use.actor_id)
            or pc_actor_injury(state,use.actor_id).conditions.has(Condition.BROKEN)
            or not is_swarm_injury(pc_actor_injury(state,use.target_id))
            or pc_actor_side(state,use.actor_id) is pc_actor_side(state,use.target_id)
            or platter_prevents_violence(state,use.actor_id,use.target_id)
            or not gullet_target_allowed(state,use.actor_id,use.target_id)
            or pit_burial(state,use.actor_id) is not None):
        return None
    placement=state.battlefield.spatial.placement_for
    if placement(pc_spatial_actor_id(state,use.actor_id)).zone_id != placement(
            pc_spatial_actor_id(state,use.target_id)).zone_id:
        return None
    return use


def _preparation(state):
    use=selected_swarm_environment_test(state,paid=True)
    if use is None:raise ValueError('environmental extermination requires its actual paid Skill declaration')
    actor=use.actor_id
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id,_pc_test
    from towr.domain.pc_potion_models import pc_effective_definition
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.pc_scrutiny_models import _social_test
    identifier=pc_melee_action_id(state,actor)+':swarm-environment'
    if actor in state.source.pc_activation_order:
        profile=swarm_environment_skill_profile(pc_effective_definition(state,actor),use.skill)
        test=_pc_test(state,actor,identifier+':'+use.skill.value,use.skill,
            weapon_use=None,focus_actor_id=use.target_id,profile_override=profile,skill_help=True)
    else:
        profile=swarm_environment_skill_profile(pc_npc_creature_source(state,actor),use.skill)
        test=_social_test(state,actor,identifier+':'+use.skill.value,use.skill,use.target_id,
            profile_override=profile,assisted=True)
    request=SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,pc_actor_injury(state,actor).conditions,
        len(state.round_state.active_turn.action_slots),SkillImproviseApproach(SWARM_ENVIRONMENT_RULE_ID,use.skill),test)
    return use,request


@dataclass(frozen=True,slots=True)
class PcSwarmEnvironmentalProof:
    use: PcSwarmEnvironmentalTest
    execution: SkillImproviseActionExecutionResult
    contribution: ExactingTestContributionResult
    decline: 'PcFateDecline | None' = None
    glorious: 'FateGloriousSpendResult | None' = None

    def __post_init__(self):
        if (type(self.use) is not PcSwarmEnvironmentalTest or type(self.execution) is not SkillImproviseActionExecutionResult
                or type(self.contribution) is not ExactingTestContributionResult
                or type(self.execution.test_result) is not TestResult):
            raise TypeError('environmental extermination retains its actual paid action and contribution')
        for value in (self.use,self.execution,self.contribution):replace(value)
        source=self.execution.source_request
        if (source.actor_id!=self.actor_id or source.approach!=SkillImproviseApproach(SWARM_ENVIRONMENT_RULE_ID,self.use.skill)
                or source.round_state.round_number!=self.use.round_number
                or self.contribution.source_request.contributor_id!=self.actor_id
                or self.contribution.source_request.test!=source.test
                or self.contribution.test_result!=self.execution.test_result
                or self.contribution.source_request.progress.id!=self.target_id+':extermination'):
            raise ValueError('environmental extermination changed its actual target, contributor, round or Test')

    @property
    def actor_id(self):return self.use.actor_id
    @property
    def target_id(self):return self.use.target_id
    @property
    def id(self):return self.execution.request_id
    @property
    def tests(self):return ((self.actor_id,self.execution.source_request.test,self.execution.test_result),)
    @property
    def applied_rule_ids(self):return (SWARM_ENVIRONMENT_RULE_ID,*self.execution.applied_rule_ids)


def _complete(state,use,request,test,decline,glorious):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.rules.skill_improvise_resolution import complete_skill_improvise,prepare_skill_improvise
    from towr.rules.exacting_test_resolution import complete_exacting_test_contribution
    updates={}
    effective=project_distract_test(state,updates,use.actor_id,use.skill,request.test,test,decline,glorious,
        action=CombatActionKind.IMPROVISE)
    execution=complete_skill_improvise(replace(request,test=effective),test,prepare_skill_improvise(request))
    previous=pc_actor_injury(state,use.target_id)
    contribution=complete_exacting_test_contribution(ExactingTestContributionRequest(
        execution.request_id+':extermination',previous.swarm_progress,use.actor_id,effective),test)
    proof=PcSwarmEnvironmentalProof(use,execution,contribution,decline,glorious)
    injury=complete_swarm_progress(previous,contribution)
    _put_injury(state,updates,use.target_id,injury)
    clock=execution.round_state
    if (injury.defeated and use.target_id in tuple(row.entity_id for row in clock.participants)
            and use.target_id not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)):
        clock=replace(clock,excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,use.target_id))
    updates['round_state']=clock
    updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof)
    return proof,updates


def resolve_swarm_environment_test(state,rng,decisions):
    use,request=_preparation(state)
    if use.actor_id in state.source.pc_activation_order:
        from towr.engine.pc_test_execution import resolve_pc_test
        test,decline,glorious,_=resolve_pc_test(state,use.actor_id,use.skill,request.test,rng,decisions)
    else:
        from towr.rules.test_resolution import resolve_test
        test=resolve_test(request.test,rng,decisions=decisions)
        decline=glorious=None
    return _complete(state,use,request,test,decline,glorious)[0]


def project_swarm_environment_test(state,proof):
    from towr.domain._pc_projection_common import _same
    canonical,updates=_complete(state,*_preparation(state),proof.execution.test_result,proof.decline,proof.glorious)
    _same(proof,canonical,'environmental extermination changed its actual paid Test or progress')
    return updates


def validate_swarm_environmental_tests(scene, descriptions, swarms, player_ids, actor_ids, max_rounds, *, generated_ids=()):
    rows=scene.swarm_environmental_tests
    if type(rows) is not tuple or any(type(row) is not PcSwarmEnvironmentalTest for row in rows):
        raise TypeError('environmental extermination needs exact ordered declarations')
    if len({(row.actor_id,row.round_number) for row in rows})!=len(rows):
        raise ValueError('environmental extermination repeats an actor and round')
    for row in rows:
        replace(row)
        if (row.actor_id not in actor_ids or row.target_id not in actor_ids or row.round_number>max_rounds
                or (row.actor_id in player_ids)==(row.target_id in player_ids)
                or row.target_id not in generated_ids and swarms.get(row.target_id) is None):
            raise ValueError('environmental extermination needs actual opposing Swarm and acting creature')
        if row.actor_id not in generated_ids:
            swarm_environment_skill_profile(descriptions.get(row.actor_id),row.skill)
        elif row.skill in (Skill.TOIL,Skill.SURVIVAL):
            raise ValueError('generated environmental extermination requires an available Skill')

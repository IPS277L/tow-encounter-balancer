"""Minotaur's declared Zone and actual opposed paid rampage (GM1.1 VII147)."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.condition_models import Condition
from towr.domain.skill_improvise_models import (
    SkillImproviseActionExecutionRequest, SkillImproviseActionExecutionResult, SkillImproviseApproach)
from towr.domain.test_models import Skill,OpposedTestRequest,OpposedSide
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

CHARGING_BULL_RULE_ID='BOOK-GM-GUIDE:1.1:p147:charging-bull'
CHARGING_BULL_DECLARATION=CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.SKILL,improvise_approach_id=CHARGING_BULL_RULE_ID)


@dataclass(frozen=True,slots=True)
class ChargingBullDeclaration:
    actor_id:str
    round_number:int
    zone_id:str
    gm_confirmation_id:str

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.actor_id,self.zone_id,self.gm_confirmation_id))
                or type(self.round_number) is not int or self.round_number<1):
            raise ValueError('Charging Bull requires its actual source, Zone and round')


def _zone_targets(state,actor,zone):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_spatial_actor_id,pc_actor_injury
    from towr.domain.pc_bilocation_combat import (physical_spell_targets,bilocation_body_owners,bilocation_targets_by_placement)
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.pc_platter_models import platter_violent_targets
    spatial=state.battlefield.spatial
    owners=bilocation_body_owners(state)
    body_targets=bilocation_targets_by_placement(state)
    targets=[]
    for placement in physical_spell_targets(state,pc_active_actor_ids(state),origin=actor,reachable=True):
        if spatial.placement_for(placement if placement in owners else pc_spatial_actor_id(state,placement)).zone_id!=zone:
            continue
        if placement!=actor:targets.append(placement)
        if placement not in owners:
            targets.extend(animal for animal in water_physical_subjects(state,placement)[1:]
                if not injury_is_defeated(pc_actor_injury(state,animal)))
    targets=platter_violent_targets(state,actor,tuple(dict.fromkeys(targets)))
    return targets,tuple((target,body_targets[target]) for target in targets if target in body_targets)


def _opposition(state,actor,targets,bodies):
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_bilocation_combat import bilocation_body_view
    from towr.domain.pc_generated_equipment import npc_protection_test
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.pc_melee_result_models import _pc_test,pc_melee_action_id
    identifier=pc_melee_action_id(state,actor)+':charging-bull'
    options=[]
    for placement in targets:
        body=bodies.get(placement)
        target=placement if body is None else body.effect.caster_id
        view=bilocation_body_view(state,body)
        if pc_actor_side(view,target) is pc_actor_side(state,actor) or pc_actor_injury(view,target).conditions.has(Condition.DEFENCELESS):
            continue
        if target in state.source.pc_activation_order:
            for skill in (Skill.DEFENCE,Skill.ENDURANCE):
                options.append((placement,body,target,skill,_pc_test(view,target,identifier+':opposition',skill,
                    oppose_attack=True,focus_actor_id=actor,incoming_attack_skill=Skill.MELEE)))
        else:
            definition=pc_actor_npc_snapshot(view,target).definition
            for profile in definition.protection:
                if profile.skill is Skill.DEFENCE:
                    try:
                        _,test=npc_protection_test(view,target,actor,identifier+':opposition',profile)
                    except ValueError:
                        continue
                    options.append((placement,body,target,profile.skill,test))
            from towr.domain.pc_npc_source_registry import pc_npc_creature_source,pc_npc_actor_ids
            if target in pc_npc_actor_ids(view):
                source=pc_npc_creature_source(view,target)
                if source is not None and not callable(getattr(source,'characteristic_for_skill',None)) and source.endurance is None:
                    continue
                if source is None and not any(row.skill is Skill.ENDURANCE for row in definition.protection):
                    continue
            try:profile=_social_test(view,target,identifier+':opposition',Skill.ENDURANCE,actor,sight_required=False)
            except ValueError:continue
            options.append((placement,body,target,Skill.ENDURANCE,profile))
    return max(options,key=lambda row:sum(index*chance for index,chance in enumerate(_distribution(row[-1]))),default=None)


def selected_charging_bull(state,*,paid=False):
    scene=state.source.battlefield
    if scene is None or not getattr(scene,'charging_bulls',()):return None
    from towr.domain.pc_quickening_storm_models import _wave_ready
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    turn=state.round_state.active_turn
    if turn is None or not _wave_ready(state) or active_bilocation_channel(state) is not None:return None
    if paid:
        if len(turn.action_slots)!=1 or turn.action_slots[0].closed or turn.action_slots[0].declaration!=CHARGING_BULL_DECLARATION:return None
    elif turn.action_slots:return None
    offer=next((row for row in scene.charging_bulls if row.actor_id==turn.actor_id
        and row.round_number==state.round_state.round_number),None)
    if (offer is None or not getattr(actor_npc_support(state,offer.actor_id),'charging_bull',False)
            or not _available_body(state,offer.actor_id)):return None
    actor=offer.actor_id
    if any(pc_actor_injury(state,actor).conditions.has(value) for value in (Condition.BROKEN,Condition.PRONE)):return None
    spatial=state.battlefield.spatial
    origin=spatial.placement_for(actor).zone_id
    if _zone_distance(spatial.graph,origin,offer.zone_id)>1:return None
    targets,bodies=_zone_targets(state,actor,offer.zone_id)
    opposition=_opposition(state,actor,targets,dict(bodies))
    return None if opposition is None else (offer,targets,bodies,opposition)


def charging_bull_focus(state):
    selected=selected_charging_bull(state,paid=True)
    if selected is None:return None
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    return focus_for_bilocation_target(state,selected[3][1])


def prepare_charging_bull(state,selected):
    from towr.domain.pc_scrutiny_models import _social_test,_scrutiny_tie_break
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_actor_models import pc_actor_injury
    offer,_,_,opposition=selected
    actor=offer.actor_id
    _,_,target,skill,test=opposition
    identifier=pc_melee_action_id(state,actor)+':charging-bull'
    attacker=_social_test(state,actor,identifier+':brawn',Skill.BRAWN,target,sight_required=False,assisted=True)
    opposed=OpposedTestRequest(identifier+':opposed',attacker,test,
        _scrutiny_tie_break(state,actor,target,initiator_skill=Skill.BRAWN,opponent_skill=skill))
    return SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,pc_actor_injury(state,actor).conditions,
        1,SkillImproviseApproach(CHARGING_BULL_RULE_ID,Skill.BRAWN),opposed)


@dataclass(frozen=True,slots=True)
class PcChargingBullProof:
    offer:ChargingBullDeclaration
    execution:SkillImproviseActionExecutionResult
    opposition_id:str
    opposition_skill:Skill
    target_ids:tuple[str,...]
    body_targets:tuple[tuple[str,BilocationImpactTarget],...]
    decline:PcFateDecline|None=None
    glorious:FateGloriousSpendResult|None=None

    def __post_init__(self):
        if (type(self.offer) is not ChargingBullDeclaration
                or type(self.execution) is not SkillImproviseActionExecutionResult
                or self.opposition_skill not in (Skill.DEFENCE,Skill.ENDURANCE)
                or type(self.opposition_id) is not str or not self.opposition_id.strip()):
            raise TypeError('Charging Bull retains exact declaration, paid proof and opposition')
        replace(self.offer)
        succeeded=self.execution.test_result.winner is OpposedSide.INITIATOR
        if succeeded and self.actor_id in self.target_ids or not succeeded and self.target_ids!=(self.actor_id,):
            raise ValueError('Charging Bull failure staggers only the actor, success only other actual bodies')
        from towr.domain.pc_warped_form_models import validate_stagger_wave_targets
        validate_stagger_wave_targets(self.actor_id if succeeded else self.opposition_id,self.target_ids,self.body_targets)

    @property
    def id(self):return self.execution.request_id
    @property
    def activation_id(self):return self.id
    @property
    def actor_id(self):return self.offer.actor_id
    @property
    def applied_rule_ids(self):return (CHARGING_BULL_RULE_ID,)
    @property
    def tests(self):
        request=self.execution.source_request.test
        result=self.execution.test_result
        return ((self.actor_id,request.initiator,result.initiator),
            (self.opposition_id,request.opponent,result.opponent))


def _recipients(state,selected,result):
    offer,targets,bodies,_=selected
    if result.winner is OpposedSide.INITIATOR:return targets,bodies
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    body=current_bilocation_target(state,offer.actor_id)
    return (offer.actor_id,),() if body is None else ((offer.actor_id,body),)


def resolve_charging_bull(state,rng,decisions):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    from towr.rules.pc_test_resolution import resolve_pc_test
    from towr.rules.test_resolution import resolve_test
    from towr.rules.opposed_test import complete_opposed_test
    from towr.rules.skill_improvise_resolution import prepare_skill_improvise,complete_skill_improvise
    selected=selected_charging_bull(state,paid=True)
    if selected is None:raise ValueError('Charging Bull requires its actual paid source and Zone')
    offer,_,_,opposition=selected
    _,body,target,skill,_=opposition
    if focus_for_bilocation_target(state,body) is not None:
        raise ValueError('Charging Bull must focus its actual opposed body before rolling')
    request=prepare_charging_bull(state,selected)
    slot=prepare_skill_improvise(request)
    initiator=resolve_test(request.test.initiator,rng,decisions=decisions)
    decline=glorious=None
    if target in state.source.pc_activation_order:
        opponent,decline,glorious,test=resolve_pc_test(state,target,skill,request.test.opponent,rng,decisions)
    else:
        test=request.test.opponent
        opponent=resolve_test(test,rng,decisions=decisions)
    request=replace(request,test=replace(request.test,opponent=test))
    result=complete_opposed_test(request.test,initiator,opponent)
    targets,bodies=_recipients(state,selected,result)
    return PcChargingBullProof(offer,complete_skill_improvise(request,result,slot),target,skill,targets,bodies,decline,glorious)


def project_charging_bull(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.rules.opposed_test import complete_opposed_test
    from towr.rules.skill_improvise_resolution import prepare_skill_improvise,complete_skill_improvise
    selected=selected_charging_bull(state,paid=True)
    if selected is None:raise ValueError('Charging Bull requires its actual reserved source')
    offer,_,_,opposition=selected
    _,body,target,skill,_=opposition
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    if focus_for_bilocation_target(state,body) is not None:raise ValueError('Charging Bull changed its actual opposed body')
    request=prepare_charging_bull(state,selected)
    slot=prepare_skill_improvise(request)
    result=proof.execution.test_result
    updates={}
    initiative=project_distract_test(state,updates,offer.actor_id,Skill.BRAWN,request.test.initiator,
        result.initiator,None,None,action=CombatActionKind.IMPROVISE)
    opponent=project_distract_test(state,updates,target,skill,request.test.opponent,result.opponent,
        proof.decline,proof.glorious)
    request=replace(request,test=replace(request.test,initiator=initiative,opponent=opponent))
    canonical=complete_opposed_test(request.test,result.initiator,result.opponent)
    targets,bodies=_recipients(state,selected,canonical)
    expected=PcChargingBullProof(offer,complete_skill_improvise(request,canonical,slot),
        target,skill,targets,bodies,proof.decline,proof.glorious)
    _same(proof,expected,'Charging Bull changed its actual opposition, action or affected bodies')
    return dict(updates,round_state=proof.execution.round_state)

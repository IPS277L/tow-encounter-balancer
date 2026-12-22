"""Stupidity's battle-lifetime effect, sourced by actual body and Wound history."""
from dataclasses import dataclass, replace
from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileInjuryState, ProfileStateChangeRequest
from towr.domain.npc_effect_models import (TrollStupidityState, TrollStupidityStartRequest,
    TrollStupidityConditionRemovedRequest, TrollStupidityLeadershipRequest, TrollStupidityOutcome, TrollStupidityResult)
from towr.domain.pc_brute_ability_models import actor_brute_source
from towr.domain.bilocation_impact_models import BilocationImpactTarget


def _troll_ids(state):
    return tuple(actor for actor in (*tuple(row.state.actor_id for row in state.source.npc_sources),
        *tuple(row.source.actor_id for row in getattr(state,'reinforcements',())))
        if (source := actor_brute_source(state,actor)) is not None and source.stupidity)


@dataclass(frozen=True, slots=True)
class PcStupidityWoundSource:
    id: str
    target_id: str
    target_state: ProfileInjuryState
    ability_state: TrollStupidityState
    wound_id: str
    wound_change: ProfileStateChangeRequest
    history_index: int

    def __post_init__(self):
        if (type(self.history_index) is not int or self.history_index < 0
                or type(self.wound_change) is not ProfileStateChangeRequest
                or self.wound_change.current_wounds <= self.wound_change.previous_wounds
                or type(self.target_state) is not ProfileInjuryState
                or type(self.ability_state) is not TrollStupidityState):
            raise ValueError('Stupidity suppression requires an accepted Wound and actual current body')


@dataclass(frozen=True, slots=True)
class PcTrollStupidityProof:
    actor_id: str
    request: TrollStupidityStartRequest | PcStupidityWoundSource | TrollStupidityConditionRemovedRequest | TrollStupidityLeadershipRequest
    result: TrollStupidityResult
    body: BilocationImpactTarget | None = None

    @property
    def id(self):
        return self.request.id

    def __post_init__(self):
        if self.actor_id != self.request.target_id or self.result.target_id != self.actor_id:
            raise ValueError('Stupidity keeps its actual creature')
        if self.request.id != self.result.request_id:
            raise ValueError('Stupidity keeps its actual source')
        if self.body is not None and (type(self.body) is not BilocationImpactTarget
                or self.body.effect.caster_id!=self.actor_id):
            raise ValueError('Stupidity keeps its actual physical body')


def _stupidity_proofs(state,actor,body=None):
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    return tuple(row for _,row in bilocation_body_history(state,actor,body=body)
        if type(row) is PcTrollStupidityProof and row.actor_id==actor)


def actual_stupidity_state(state,actor,*,body=None):
    source=actor_brute_source(state,actor)
    if source is None or not source.stupidity:
        return None
    history = _stupidity_proofs(state,actor,body)
    return history[-1].result.ability_state if history else TrollStupidityState()


def active_stupidity(state,actor,*,body=None):
    ability = actual_stupidity_state(state,actor,body=body)
    return ability is not None and not ability.suppressed_until_battle_end


def stupidity_modifiers(state,actor):
    if not active_stupidity(state,actor):
        return ()
    from towr.rules.troll_stupidity_resolution import troll_stupidity_test_modifiers
    return troll_stupidity_test_modifiers(actual_stupidity_state(state,actor))


def other_distracted(state,actor):
    from towr.domain.pc_distraction_models import active_distract_source
    from towr.domain.pc_cooler_heads_models import _persistent_condition
    from towr.domain.pc_actor_models import pc_actor_injury
    return (any(row.actor_id==actor for row in state.npc_distractions)
        or active_distract_source(state,actor) is not None
        or _persistent_condition(state,actor,pc_actor_injury(state,actor)))


def expected_troll_stupidity(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    from towr.domain.pc_bilocation_combat import (bilocation_body_targets,bilocation_body_view,
        surviving_bilocation_target)
    for actor in _troll_ids(state):
        bodies=tuple(bilocation_body_targets(state,actor).values()) or (surviving_bilocation_target(state,actor),)
        for body in bodies:
            view=bilocation_body_view(state,body)
            proof=_expected_body_stupidity(view,actor,body)
            if proof is not None:return proof
    return None


def _expected_body_stupidity(state,actor,body):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    from towr.rules.troll_stupidity_resolution import (start_troll_stupidity,
        resolve_troll_stupidity_after_condition_removal, resolve_troll_stupidity_after_leadership)
    from towr.domain.pc_npc_wound_models import acknowledged_brute_crossing
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    injury = pc_actor_injury(state,actor)
    if injury_is_defeated(injury) or actor in state.exited_npc_ids:
        return None
    history = _stupidity_proofs(state,actor,body)
    ability = history[-1].result.ability_state if history else TrollStupidityState()
    if ability.suppressed_until_battle_end:
        return None
    identifier = state.source.id+':stupidity:'+actor
    if body is not None:identifier+=':'+body.effect.source_cast_id+':'+body.body_id
    if not history:
        request=TrollStupidityStartRequest(identifier+':start',actor,injury,ability)
        return PcTrollStupidityProof(actor,request,start_troll_stupidity(request),body)
    # Only accepted Wounds after this body's initial Stupidity count.
    for index,event in reversed(tuple(bilocation_body_history(state,actor,body=body))):
        if event is history[0]:
            break
        from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
        from towr.domain.test_models import Skill
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_troll_hag_models import PcBigSmartz
        if type(event) is PcMagicEffectProof and type(event.result) is PcBigSmartz and event.result.target_id==actor:
            removed=replace(injury,conditions=injury.conditions.without_condition(Condition.DISTRACTED))
            request=TrollStupidityConditionRemovedRequest(identifier+':big-smartz:'+event.task.id,actor,
                removed,event.task.id,ability)
            result=resolve_troll_stupidity_after_condition_removal(request)
            if other_distracted(state,actor):
                result=replace(result,state=replace(injury,conditions=injury.conditions.with_condition(Condition.DISTRACTED)))
            return PcTrollStupidityProof(actor,request,result,body)
        if type(event) is PcCoolerHeadsActionProof and event.affects_body(actor,body):
            request = TrollStupidityLeadershipRequest(identifier+':cooler-heads:'+event.id,actor,injury,
                event.execution.test_result,ability)
            result = resolve_troll_stupidity_after_leadership(request)
            if other_distracted(state,actor):
                result = replace(result,state=replace(injury,conditions=injury.conditions.with_condition(Condition.DISTRACTED)))
            return PcTrollStupidityProof(actor,request,result,body)
        if (type(event) is PcConditionRecoverProof and event.target_id == actor
                and event.request.choice.condition is Condition.DISTRACTED and event.result.resolution.removed):
            if event.request.choice.test_skill is Skill.LEADERSHIP:
                request=TrollStupidityLeadershipRequest(identifier+':wrangle:'+event.request.id,actor,injury,
                    event.result.resolution.test_result,ability)
                result=resolve_troll_stupidity_after_leadership(request)
            else:
                removed = replace(injury,conditions=injury.conditions.without_condition(Condition.DISTRACTED))
                request=TrollStupidityConditionRemovedRequest(identifier+':refocus:'+event.request.id,actor,
                    removed,event.request.choice.rule_id,ability)
                result=resolve_troll_stupidity_after_condition_removal(request)
            if other_distracted(state,actor):
                result=replace(result,state=replace(injury,conditions=injury.conditions.with_condition(Condition.DISTRACTED)))
            return PcTrollStupidityProof(actor,request,result,body)
        crossing=acknowledged_brute_crossing(state.history,index)
        if crossing is None or crossing[0]!=actor or crossing[1].current_wounds <= crossing[1].previous_wounds:
            continue
        request=PcStupidityWoundSource(identifier+':wound:'+crossing[2],actor,injury,
            ability,crossing[2],crossing[1],index)
        retained=injury if other_distracted(state,actor) else replace(injury,
            conditions=injury.conditions.without_condition(Condition.DISTRACTED))
        result=TrollStupidityResult(request.id,actor,retained,
            replace(ability,suppressed_until_battle_end=True),TrollStupidityOutcome.REMOVED_BY_WOUND,
            None,(ability.rule_id,))
        return PcTrollStupidityProof(actor,request,result,body)
    if not injury.conditions.has(Condition.DISTRACTED):
        request=TrollStupidityConditionRemovedRequest(identifier+':removed',actor,injury,
            ability.rule_id+':actual-removal',ability)
        return PcTrollStupidityProof(actor,request,resolve_troll_stupidity_after_condition_removal(request),body)
    return None

def project_troll_stupidity(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_npc_update
    _same(proof,expected_troll_stupidity(state),'Stupidity changed its actual condition or Wound source')
    from towr.domain.pc_bilocation_combat import current_bilocation_target,surviving_bilocation_target
    current=current_bilocation_target(state,proof.actor_id) or surviving_bilocation_target(state,proof.actor_id)
    if proof.body is not None and proof.body!=current:return {}
    return pc_actor_npc_update(state,proof.actor_id,injury=proof.result.state)

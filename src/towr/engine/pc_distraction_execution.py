"""Resolve a reserved single-target Distract through its actual opposed Tests."""
from dataclasses import replace

from towr.domain.pc_distraction_models import (
    PcDistractProof, distract_condition, distract_focus_visible, prepare_pc_distract, selected_pc_distract,
)
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise
from towr.rules.test_resolution import resolve_test


def execute_pc_distract(state, rng, decisions):
    offer = selected_pc_distract(state)
    if offer is None:
        return None
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale = expected_whisper_speech_exhale(state,'distract')
    if exhale is not None:return exhale
    from towr.domain.distraction_models import GroupDistractOpportunity
    if type(offer) is GroupDistractOpportunity:
        from towr.domain.pc_group_distraction_models import (
            PcGroupDistractProof, group_distract_effects, prepare_group_distract,
        )
        request = prepare_group_distract(state,offer)
        slot = prepare_skill_improvise(request)
        test = request.test
        decline = glorious = None
        if offer.actor_id in state.source.pc_activation_order:
            roll, decline, glorious, test = resolve_pc_test(state,offer.actor_id,offer.skill,test,rng,decisions)
        else:
            roll = resolve_test(test,rng,decisions=decisions)
        execution = complete_skill_improvise(replace(request,test=test),roll,slot)
        return PcGroupDistractProof(offer,execution,group_distract_effects(state,offer,execution),decline,glorious)
    request, resistance = prepare_pc_distract(state, offer)
    slot = prepare_skill_improvise(request)
    rolls = []
    actual = []
    spends = []
    for actor, skill, test in ((offer.actor_id, offer.skill, request.test.initiator),
            (offer.target_id, resistance, request.test.opponent)):
        if actor in state.source.pc_activation_order:
            roll, decline, glorious, test = resolve_pc_test(state, actor, skill, test, rng, decisions)
        else:
            roll, decline, glorious = resolve_test(test, rng, decisions=decisions), None, None
        rolls.append(roll)
        actual.append(test)
        spends.extend((decline, glorious))
    opposed = replace(request.test, initiator=actual[0], opponent=actual[1])
    execution = complete_skill_improvise(replace(request, test=opposed),
        complete_opposed_test(opposed, *rolls), slot)
    from towr.domain.pc_social_expectation_models import pc_social_standing
    return PcDistractProof(offer,execution,distract_condition(state,execution),resistance,*spends,
        focus_initially_visible=distract_focus_visible(state,offer),
        social_standing=pc_social_standing(state,offer.actor_id,offer.target_id,offer.id,offer.skill))


def execute_distract_recovery(state, rng, decisions):
    from towr.domain.pc_distraction_models import PcDistractRecovery, build_distract_recovery
    from towr.domain.recover_models import _expected_recover_execution, _validate_recover_action
    from towr.domain.test_models import Skill
    from towr.rules.recover_resolution import _complete_condition_removal_after_test
    request = build_distract_recovery(state)
    if request is None:
        return None
    _validate_recover_action(request)
    test = request.choice.test
    decline = glorious = None
    if request.actor_id in state.source.pc_activation_order:
        roll, decline, glorious, test = resolve_pc_test(state,request.actor_id,Skill.WILLPOWER,
            test,rng,decisions)
    else:
        roll = resolve_test(test,rng,decisions=decisions)
    choice = replace(request.choice,test=test)
    result = _expected_recover_execution(replace(request,choice=choice),
        _complete_condition_removal_after_test(choice,roll))
    return PcDistractRecovery(request,result,decline,glorious)

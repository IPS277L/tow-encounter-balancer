"""Resolve the delusion’s Willpower and allied Leadership with battle dice."""
from towr.domain.pc_apparition_models import (
    PcApparitionDiscovery, PcApparitionReassurance, build_apparition_reassurance,
    prepare_apparition_discovery, selected_apparition_help,
)
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise
from towr.rules.test_resolution import resolve_test
from dataclasses import replace


def _resolve(state,actor,skill,test,rng,decisions,*,honour):
    if actor in state.source.pc_activation_order:
        return resolve_pc_test(state,actor,skill,test,rng,decisions,allow_honour=honour)
    return resolve_test(test,rng,decisions=decisions),None,None,test


def execute_apparition_discovery(state,rng,decisions):
    prepared = prepare_apparition_discovery(state)
    if prepared is None:
        return None
    actor,instance,potency,round_number,test,body = prepared
    result,decline,glorious,test = _resolve(state,actor,Skill.WILLPOWER,test,rng,decisions,honour=False)
    return PcApparitionDiscovery(actor,instance,potency,round_number,test,result,decline,glorious,body)


def execute_apparition_reassurance(state,rng,decisions):
    selected = selected_apparition_help(state)
    if selected is None:
        raise ValueError('reserved reassurance needs the actual eligible ally and apparition')
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale = expected_whisper_speech_exhale(state,'apparition')
    if exhale is not None:return exhale
    offer,instance,potency,body = selected
    request = build_apparition_reassurance(state,offer)
    slot = prepare_skill_improvise(request)
    result,decline,glorious,test = _resolve(state,offer.helper_id,Skill.LEADERSHIP,request.test,rng,decisions,honour=True)
    return PcApparitionReassurance(offer,instance,potency,
        complete_skill_improvise(replace(request,test=test),result,slot),decline,glorious,body)

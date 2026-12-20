"""Resolve one declared discovery through the native Test and Fate owners."""
from towr.domain.pc_investigation_models import (
    PcInvestigationProof, investigation_opposition, investigation_skill, investigation_test, select_investigation,
    select_casting_observation,
)
from towr.domain.pc_arcane_observation_models import PcArcaneObservation, spoken_bargain_reason
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.test_resolution import resolve_test


def execute_pc_investigation(state, rng, decisions, *, incidental):
    opportunity = select_investigation(state,incidental=incidental)
    if opportunity is None:
        return None
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale = expected_whisper_speech_exhale(state,'investigation_free' if incidental else 'investigation_paid')
    if exhale is not None:return exhale
    if incidental:
        return PcInvestigationProof(opportunity)
    if not state.round_state.active_turn.action_slots:
        return None
    return _roll_investigation(state,opportunity,rng,decisions)


def execute_casting_observation(state,rng,decisions):
    opportunity = select_casting_observation(state)
    if opportunity is None:
        return None
    return _roll_investigation(state,opportunity,rng,decisions,
        casting_request_id=state.casting_window.start.request.id)


def _roll_investigation(state,opportunity,rng,decisions,*,casting_request_id=None):
    test = investigation_test(state,opportunity)
    actor = opportunity.actor_id
    if actor in state.source.pc_activation_order:
        roll,decline,glorious,_ = resolve_pc_test(state,actor,investigation_skill(state,opportunity),test,rng,decisions)
    else:
        roll,decline,glorious = resolve_test(test,rng,decisions=decisions),None,None
    opposition = investigation_opposition(state, opportunity)
    words = spoken_bargain_reason(state,opportunity) if type(opportunity) is PcArcaneObservation else None
    return PcInvestigationProof(opportunity,test,roll,decline,glorious,
        None if opposition is None else resolve_test(opposition,rng,decisions=decisions),
        casting_request_id=casting_request_id,spoken_reason=words)

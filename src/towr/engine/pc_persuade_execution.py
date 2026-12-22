"""Paid Persuade with the actual speaker, listener and declared consequence."""
from dataclasses import replace

from towr.domain.pc_persuade_models import PcPersuadeProof, prepare_persuade, selected_persuade
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise
from towr.rules.test_resolution import resolve_test


def execute_persuade(state, rng, decisions):
    offer = selected_persuade(state)
    if offer is None:
        return None
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale = expected_whisper_speech_exhale(state, 'persuade')
    if exhale is not None:
        return exhale
    request, standing = prepare_persuade(state, offer)
    slot = prepare_skill_improvise(request)
    test = request.test.initiator if offer.opposed else request.test
    if offer.actor_id in state.source.pc_activation_order:
        result, decline, glorious, test = resolve_pc_test(state, offer.actor_id, offer.skill, test, rng, decisions)
    else:
        result, decline, glorious = resolve_test(test, rng, decisions=decisions), None, None
    if offer.opposed:
        test = replace(request.test, initiator=test)
        result = complete_opposed_test(test, result, resolve_test(test.opponent, rng, decisions=decisions))
    execution = complete_skill_improvise(replace(request, test=test), result, slot)
    return PcPersuadeProof(offer, execution, standing, decline, glorious)

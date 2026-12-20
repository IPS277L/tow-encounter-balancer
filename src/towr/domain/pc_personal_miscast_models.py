"""Look up accepted personal Miscast effects by the currently observed body."""


def personal_miscast_results(state, observer, kind, result_type):
    notes = tuple(note for note in getattr(state,'magic_notes',()) if note.kind is kind)
    if not notes:
        return
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement, frozen_bilocation_body_present
    from towr.domain.pc_magic_models import PcMagicEffectProof

    body = bilocation_targets_by_placement(state).get(observer)
    owner = observer if body is None else body.effect.caster_id
    for proof in reversed(state.history):
        if (type(proof) is not PcMagicEffectProof or type(proof.result) is not result_type
                or proof.task.target_id != owner or proof.task not in notes):
            continue
        affected = proof.task.bilocation_target
        if affected is None or affected == body:
            yield proof.result
        elif (body is None or affected.effect != body.effect) and frozen_bilocation_body_present(state,affected):
            yield proof.result

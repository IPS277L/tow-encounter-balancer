"""Connect actual native medical actions to an existing Morr body ledger.

The physical medical owner validates and projects each proof first. These
finite witnesses retain its Test, hands, successful treatment/suppression or
explicit surgical risk; no extra action, roll, healing or frame is created.
"""


def _test_source(proof):
    from towr.domain.pc_medical_models import (
        PcMedicalTreatmentProof,PcMedicalSuppressionProof,PcMedicalSurgeryProof,
    )
    if type(proof) is PcMedicalTreatmentProof:
        return proof.request.actor_id,proof.request.test,proof.execution.resolution.test_result
    if type(proof) is PcMedicalSuppressionProof:
        return proof.request.surgeon_id,proof.request.recall_test,proof.result.recall_test_result
    if type(proof) is PcMedicalSurgeryProof:
        return proof.request.surgeon_id,proof.request.dexterity_test,proof.result.exacting.test_result
    return None


def project_faith_medical_mortality(state,proof,updates,ledger):
    """Propose one actual patient's ledger after its physical medical step."""
    from towr.domain.injury_models import CharacterInjuryState,WoundRestrictionEffect,WoundRestriction
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.faith_morr_test_models import MorrTestConsumption
    from towr.domain.pc_morr_body_models import morr_character_body
    from towr.domain.pc_medical_models import (
        PcMedicalTreatmentProof,PcMedicalTreatmentApplicationProof,PcMedicalSuppressionProof,
        PcMedicalSurgeryProof,PcMedicalRiskProof,
    )
    from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof,PcMedicalToolRecoverProof
    if ledger.dead:return ledger
    actor=ledger.target_id
    if type(proof) is PcMedicalToolRecoverProof and proof.actor_id==actor:
        from towr.domain.faith_morr_tool_recover_models import MorrToolRecover
        return append_morr_mortality(ledger,MorrToolRecover(state,proof))
    if type(ledger.state) is not CharacterInjuryState:return ledger
    test=_test_source(proof)
    if test is not None and test[0]==actor and test[1] is not None and any(
            type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
            for effect in ledger.state.active_wound_effects):
        request=proof.glorious.test if proof.glorious is not None else test[1]
        ledger=append_morr_mortality(ledger,MorrTestConsumption(actor,ledger.state,request,test[2]))
    hands=();kind=None;identifier=None
    if type(proof) is PcMedicalTreatmentProof and proof.request.actor_id==actor:
        hands=proof.request.hand_use.hands;kind=MorrBodyUseKind.MEDICAL_RECOVER;identifier=proof.request.id
    elif type(proof) is PcMedicalSurgeryProof and proof.request.surgeon_id==actor:
        hands=proof.hand_use.hands;kind=MorrBodyUseKind.MEDICAL_ACTION;identifier=proof.request.id
    elif type(proof) is PcMedicalEquipmentProof and proof.actor_id==actor:
        from towr.domain.pc_musician_equipment_models import _participant,_touched
        previous=_participant(proof.equipment.previous);following=_participant(proof.equipment.state)
        hands=tuple(sorted(_touched(previous.tool_inventory,following.tool_inventory,
            previous.weapon_inventory,following.weapon_inventory),key=lambda hand:hand.value))
        if hands:kind=MorrBodyUseKind.EQUIPMENT;identifier=proof.action_id+':medical-equipment'
    if kind is not None:
        body=morr_character_body(state,actor)
        ledger=append_morr_mortality(ledger,MorrBodyUse(identifier+':body-use',actor,ledger.state,
            kind,hands,body.body_facts))
    if type(proof) is PcMedicalTreatmentApplicationProof and proof.result.target_id==actor:
        from towr.domain.faith_morr_medical_models import MorrWoundTreatment
        ledger=append_morr_mortality(ledger,MorrWoundTreatment(proof.result))
    elif (type(proof) is PcMedicalSuppressionProof and proof.request.target_id==actor
            and proof.result.suppression is not None):
        from towr.domain.faith_morr_medical_models import MorrMedicalSuppression
        ledger=append_morr_mortality(ledger,MorrMedicalSuppression(state,proof))
    elif type(proof) is PcMedicalRiskProof and proof.result.source_request.surgery.source_request.target_id==actor:
        from towr.domain.faith_morr_surgery_models import MorrSurgeryRisk
        ledger=append_morr_mortality(ledger,MorrSurgeryRisk(proof.result))
    return ledger

"""Finite existing Dispeller and bound-object Test/equipment body prices."""
from towr.domain.injury_models import CharacterInjuryState,WoundRestrictionEffect,WoundRestriction


def ordinary_magic_hand_actors(state,proof):
    from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof,PcBoundWeaponDestructionProof
    if type(proof) is PcBoundWeaponDestructionProof:
        return frozenset((proof.actor_id,)) if proof.hands else frozenset()
    if type(proof) is PcBoundWeaponPreparationProof and proof.equipment is not None:
        return frozenset((proof.actor_id,)) if _preparation_hands(proof) else frozenset()
    return frozenset()


def _preparation_hands(proof):
    from towr.domain.pc_musician_equipment_models import _touched
    from towr.domain.weapon_inventory_models import WeaponGrip
    equipment=proof.equipment
    touched=_touched(equipment.previous_tools,equipment.tools,equipment.previous_weapons,equipment.weapons)
    return tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT) if hand in touched)


def ordinary_magic_action_types():
    from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof,PcBoundWeaponDestructionProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelTestProof
    from towr.domain.pc_apparition_models import PcApparitionReassurance
    return (PcBoundWeaponPreparationProof,PcBoundWeaponDestructionProof,PcOngoingDispelTestProof,PcApparitionReassurance)


def ordinary_magic_test(proof):
    from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance
    if type(proof) is PcApparitionDiscovery:
        return proof.actor_id,proof.test,proof.result,proof.glorious
    if type(proof) is PcApparitionReassurance:
        return proof.actor_id,proof.execution.source_request.test,proof.execution.test_result,proof.glorious
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelTestProof,PcOngoingMaintenanceProof
    from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof
    if type(proof) in (PcOngoingDispelTestProof,PcOngoingMaintenanceProof):
        from towr.domain.magic_willpower_models import guarded_magic_willpower_test
        return proof.actor_id,guarded_magic_willpower_test(proof.request),proof.result.test,proof.glorious
    if type(proof) is PcBoundWeaponDestructionProof and proof.request.test is not None:
        return proof.actor_id,proof.request.test,proof.result.test_result,proof.glorious
    return None


def project_faith_ordinary_mortality(state,proof,updates,ledger):
    from towr.domain.pc_apparition_models import PcApparitionDiscovery
    from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof,PcBoundWeaponDestructionProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelTestProof,PcOngoingMaintenanceProof
    if type(proof) not in (*ordinary_magic_action_types(),PcOngoingMaintenanceProof,PcApparitionDiscovery):return ledger
    if type(ledger.state) is not CharacterInjuryState:return ledger
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_test_models import MorrTestConsumption
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.pc_morr_body_models import morr_character_body
    from towr.domain.pc_faith_combat_models import faith_combat_proof_id
    actual=ordinary_magic_test(proof)
    if actual is not None and actual[0]==ledger.target_id and any(
            type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
            for effect in ledger.state.active_wound_effects):
        actor,request,result,glorious=actual
        ledger=append_morr_mortality(ledger,MorrTestConsumption(actor,ledger.state,
            glorious.test if glorious is not None else request,result))
    if type(proof) in (PcOngoingMaintenanceProof,PcApparitionDiscovery) or proof.actor_id!=ledger.target_id:return ledger
    hands=();kind=MorrBodyUseKind.IMPROVISE
    if type(proof) is PcBoundWeaponPreparationProof:
        if proof.equipment is None:return ledger
        hands=_preparation_hands(proof);kind=MorrBodyUseKind.EQUIPMENT
    elif type(proof) is PcBoundWeaponDestructionProof:hands=proof.hands
    body=morr_character_body(state,ledger.target_id)
    return append_morr_mortality(ledger,MorrBodyUse(
        faith_combat_proof_id(proof,state)+':body-use',ledger.target_id,ledger.state,kind,hands,body.body_facts))

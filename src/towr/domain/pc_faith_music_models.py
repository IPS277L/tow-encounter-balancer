"""Connect actual music/tool receipts to one protected body's chronology."""

from towr.domain.injury_models import CharacterInjuryState,WoundRestrictionEffect,WoundRestriction


def project_faith_music_mortality(state,proof,updates,ledger):
    """Append only this body's actual musical Test, hand use or paid pickup.

    Physical projection has already authenticated the concrete proof. The
    mortality owner still verifies each chronological before/after source;
    this adapter creates neither a combat frame nor another effect/action.
    """
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof,PcMusicianSignalProof
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
    from towr.domain.faith_morr_tool_recover_models import MorrToolRecover
    from towr.domain.faith_morr_death_models import append_morr_mortality
    if type(proof) not in (PcMusicianActionProof,PcMusicianSignalProof,PcMusicianEquipmentProof,PcMusicianRecoverProof):
        return ledger
    if type(proof) is PcMusicianRecoverProof:
        if ledger.target_id==proof.equipment.actor_id:
            return append_morr_mortality(ledger,MorrToolRecover(state,proof))
        return ledger
    if type(ledger.state) is not CharacterInjuryState:return ledger
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.pc_morr_body_models import morr_character_body
    body=morr_character_body(state,ledger.target_id)
    actor=identifier=kind=None;hands=()
    if type(proof) is PcMusicianActionProof:
        request=proof.result.source_request
        actor=request.actor_id;identifier=request.id;hands=request.source.tool_use.used_hands
        if actor!=ledger.target_id:return ledger
        if any(type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in ledger.state.active_wound_effects):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            ledger=append_morr_mortality(ledger,MorrTestConsumption(actor,ledger.state,
                request.leadership_test,proof.result.test_result))
        kind=MorrBodyUseKind.MUSIC_ACTION
    elif type(proof) is PcMusicianSignalProof:
        request=proof.result.source_request
        actor=request.source.actor_id;identifier=request.id;hands=request.source.tool_use.used_hands
        kind=MorrBodyUseKind.EQUIPMENT
    elif type(proof) is PcMusicianEquipmentProof:
        from towr.domain.pc_musician_equipment_models import _touched
        from towr.domain.weapon_inventory_models import WeaponGrip
        actor=proof.actor_id
        identifier=proof.action_id+':tool-arrangement:'+str(proof.history_index)
        touched=_touched(proof.previous_tools,proof.tools,proof.previous_weapons,proof.weapons)
        hands=tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT) if hand in touched)
        kind=MorrBodyUseKind.EQUIPMENT
    if actor!=ledger.target_id:return ledger
    return append_morr_mortality(ledger,MorrBodyUse(identifier+':body-use',actor,ledger.state,kind,hands,body.body_facts))

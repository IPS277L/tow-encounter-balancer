"""Finite ordinary trait/nearby effects connected to one actual Morr body."""
from towr.domain.faith_morr_npc_effect_models import (
    npc_trait_body_types,npc_wave_body_types,npc_wave_impact,
    MorrNpcTraitBody,MorrNpcWaveConditions,MorrNpcWaveMinionDefeat,MorrNpcWaveProfileWound,
)


def project_faith_npc_effect_mortality(before,proof,updates,ledger):
    from towr.domain.faith_morr_death_models import append_morr_mortality
    target=ledger.target_id
    if type(proof) in npc_trait_body_types() and proof.actor_id==target:
        receipt=MorrNpcTraitBody(before,proof)
        if receipt.state!=ledger.state:ledger=append_morr_mortality(ledger,receipt)
    elif type(proof) in npc_wave_body_types():
        from towr.domain.pc_blunderbuss_models import PcBlunderbussNearbyProof
        targets=(tuple(row.target_id for row in proof.request.targets)
            if type(proof) is PcBlunderbussNearbyProof else (proof.request.target_id,))
        if target in targets:
            request,result=npc_wave_impact(before,proof,target)
            conditions=MorrNpcWaveConditions(before,proof,target)
            if conditions.state.conditions!=ledger.state.conditions:
                ledger=append_morr_mortality(ledger,conditions)
            if result.profile_wound is not None:
                ledger=append_morr_mortality(ledger,MorrNpcWaveProfileWound(before,proof,target))
            elif result.minion_stagger_defeat is not None:
                ledger=append_morr_mortality(ledger,MorrNpcWaveMinionDefeat(before,proof,target))
    else:
        from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
        from towr.domain.pc_blunderbuss_models import PcBlunderbussProfileProof
        if type(proof) in (PcWarpedFormProfileProof,PcBlunderbussProfileProof) and proof.target_id==target:
            from towr.domain.pc_actor_models import pc_actor_injury
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            if pc_actor_injury(MorrPhysicalView(before,updates),target)!=ledger.state:
                from towr.domain.faith_morr_profile_ack_models import MorrProfileAcknowledgement
                ledger=append_morr_mortality(ledger,MorrProfileAcknowledgement(before,proof))
    return ledger

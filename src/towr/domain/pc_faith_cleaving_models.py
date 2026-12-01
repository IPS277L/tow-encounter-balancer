"""Bridge the existing concrete Cleaving wave to the shared Faith body.

The ordinary wave owner still authenticates all ordered targets, dice,
Wounds and acknowledgements. This bridge retains their literal mortality.
"""
from dataclasses import replace

from towr.domain.pc_cleaving_blow_models import (
    PcCleavingStartProof,PcCleavingTargetProof,PcCleavingProfileProof,
    PcCleavingMinionDefeatProof,PcCleavingEndProof,cleaving_profile_decision,current_cleaving_wave,
)


def faith_cleaving_proof_id(proof):
    if type(proof) is PcCleavingStartProof:return proof.wave_id+':start'
    if type(proof) is PcCleavingTargetProof:return proof.request.id
    if type(proof) is PcCleavingProfileProof:return proof.wave_id+':profile:'+proof.target_id
    if type(proof) is PcCleavingMinionDefeatProof:return proof.wave_id+':minion-defeat:'+proof.target_id
    if type(proof) is PcCleavingEndProof:return proof.wave_id+':end'
    raise TypeError('Faith Cleaving identity requires its actual concrete wave proof')


def project_faith_cleaving_mortality(before,proof,updates,ledger):
    from towr.domain.faith_morr_death_models import append_morr_mortality,MorrProfileWound
    from towr.domain.faith_morr_cleaving_models import MorrCleavingConditions,MorrCleavingMinionDefeat
    if type(proof) is PcCleavingTargetProof and proof.request.target_id==ledger.target_id:
        wave=current_cleaving_wave(before)
        condition=MorrCleavingConditions(before.source.id,wave,proof)
        if condition.state.conditions!=ledger.state.conditions:
            ledger=append_morr_mortality(ledger,condition)
        if proof.result.profile_wound is not None:
            from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
            request=profile_wound_request_for_impact(proof.request,
                replace(proof.request.target_state,conditions=proof.result.stagger.state))
            decision=(cleaving_profile_decision(before,proof)
                if proof.result.profile_wound.state.defeated and proof.result.profile_wound.wounds_inflicted else None)
            ledger=append_morr_mortality(ledger,MorrProfileWound(
                ledger.target_id,request,proof.result.profile_wound,decision))
        elif proof.result.minion_stagger_defeat is not None:
            ledger=append_morr_mortality(ledger,MorrCleavingMinionDefeat(before.source.id,wave,proof))
    elif type(proof) is PcCleavingProfileProof and proof.target_id==ledger.target_id:
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if pc_actor_injury(MorrPhysicalView(before,updates),ledger.target_id)!=ledger.state:
            from towr.domain.faith_morr_profile_ack_models import MorrProfileAcknowledgement
            ledger=append_morr_mortality(ledger,MorrProfileAcknowledgement(before,proof))
    return ledger

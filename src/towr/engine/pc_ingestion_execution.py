"""Execute concrete exposures through the existing Test/Hazard owners."""


def resolve_pc_ingestion(state,rng,decisions=None):
    from towr.domain.pc_ingestion_models import (
        ingestion_completion,ingestion_ailment_completion,expected_pc_ingestion,
        ingestion_hazard_resolution_request,ingestion_disposition,PcIngestionProof,
    )
    ack=ingestion_completion(state)
    if ack is not None:return ack
    acquisition=ingestion_ailment_completion(state)
    if acquisition is not None:return acquisition
    request=expected_pc_ingestion(state)
    if request is None:return None
    if request.suppressed:return PcIngestionProof(request,None,None)
    if request.actor_id in state.source.pc_activation_order:
        from towr.engine.pc_test_execution import resolve_pc_test
        test,decline,glorious,_=resolve_pc_test(state,request.actor_id,request.fact.avoidance_skill,
            request.avoidance_test,rng,decisions)
    else:
        from towr.rules.test_resolution import resolve_test
        test=resolve_test(request.avoidance_test,rng,decisions=decisions)
        decline=glorious=None
    if request.exposure is None:
        from towr.domain.ingestion_models import IngestionResistanceResult
        return PcIngestionProof(request,test,None,decline,glorious,
            resistance=IngestionResistanceResult(request.id,request.fact,test))
    from towr.rules.hazard_resolution import resolve_hazard
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    result=resolve_hazard(ingestion_hazard_resolution_request(request,test),rng,
        decisions=pc_martyr_decisions(state,LadyWoundDecisions(decisions)))
    return PcIngestionProof(request,test,result,decline,glorious,ingestion_disposition(request,result))

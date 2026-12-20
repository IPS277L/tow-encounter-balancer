"""Resolve a declared incidental examination with the battle's own dice."""
from towr.domain.pc_social_illusion_models import PcSocialIllusionInspectionProof, prepare_social_illusion_inspection
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.test_resolution import resolve_test


def execute_social_illusion_inspection(state,rng,decisions):
    prepared = prepare_social_illusion_inspection(state)
    if prepared is None:
        return None
    offer,instance,potency,test,body = prepared
    observer = offer.observer_id
    if observer in state.source.pc_activation_order:
        result,decline,glorious,test = resolve_pc_test(state,observer,Skill.AWARENESS,test,rng,decisions,allow_honour=False)
    else:
        result = resolve_test(test,rng,decisions=decisions)
        decline = glorious = None
    return PcSocialIllusionInspectionProof(offer,instance,potency,test,result,decline,glorious,body)

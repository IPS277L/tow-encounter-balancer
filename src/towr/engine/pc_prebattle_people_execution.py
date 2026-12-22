"""Execute explicitly declared outside-battle Tests, with native PC Fate only."""
from dataclasses import replace

from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof,expected_prebattle_people,_roles,prebattle_physical_receipt
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.test_resolution import resolve_test


def execute_prebattle_people(state,rng,decisions):
    request=expected_prebattle_people(state)
    if request is None:return None
    actor,skill,other,opposition_skill=_roles(request.opportunity)
    def roll(who,ability,test):
        if who in state.source.pc_activation_order:
            return resolve_pc_test(state,who,ability,test,rng,decisions)
        return resolve_test(test,rng,decisions=decisions),None,None,test
    result,decline,glorious,left=roll(actor,skill,request.initiator)
    if request.opposition is None:return PcPrebattlePeopleProof(request,result,None,decline,glorious)
    opposed,opposition_decline,opposition_glorious,right=roll(other,opposition_skill,request.opposition.opponent)
    contest=complete_opposed_test(replace(request.opposition,initiator=left,opponent=right),result,opposed)
    receipt=prebattle_physical_receipt(state,request.opportunity,contest)
    return PcPrebattlePeopleProof(request,result,contest,decline,glorious,opposition_decline,opposition_glorious,receipt)

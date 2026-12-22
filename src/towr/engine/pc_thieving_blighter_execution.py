"""One actual opposed theft following the Halfling's paid Move Quietly."""
from dataclasses import replace

from towr.domain.pc_thieving_blighter_models import (expected_thieving_blighter_attempt,
    build_thieving_blighter_theft,complete_thieving_blighter_theft)
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.test_resolution import resolve_test


def execute_thieving_blighter_theft(state,rng,decisions):
    selected=expected_thieving_blighter_attempt(state)
    if selected is None:return None
    attempt,_=selected
    request=build_thieving_blighter_theft(state)
    thief=resolve_test(request.initiator,rng,decisions=decisions)
    if attempt.owner_id in state.source.pc_activation_order:
        owner,decline,glorious,effective=resolve_pc_test(state,attempt.owner_id,Skill.AWARENESS,
            request.opponent,rng,decisions)
    else:
        owner=resolve_test(request.opponent,rng,decisions=decisions)
        decline=glorious=None
        effective=request.opponent
    result=complete_opposed_test(replace(request,opponent=effective),thief,owner)
    return complete_thieving_blighter_theft(state,result,decline,glorious)

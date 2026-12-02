"""Read an actual Turn Start without replacing its owning native history entry.

A compound divine intervention can own a real start. This is a closed typed
adapter for that evidence, not a new clock, action or admission boundary.
"""
from towr.domain.turn_models import CombatTurnStartResult


def pc_turn_start_evidence(proof:object)->CombatTurnStartResult|None:
    if type(proof) is CombatTurnStartResult:return proof
    from towr.domain.pc_miracle_models import PcMiracleProof
    if type(proof) is PcMiracleProof:
        start=proof.turn_start
    else:
        from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
        from towr.domain.pc_initial_morr_prayer_models import PcInitialMorrPrayerResult
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        if type(proof) in (PcMorrPrayerResult,PcInitialMorrPrayerResult):start=proof.turn_start
        elif type(proof) is PcPrayerEffectProof:start=proof.action.turn_start
        else:return None
    if start is not None and type(start) is not CombatTurnStartResult:
        raise TypeError('compound native Turn Start retains its exact actual clock result')
    return start

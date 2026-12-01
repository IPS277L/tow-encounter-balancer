"""Execute a source-bound Hoarfrost target Test with the ordinary PC Fate owner."""
from towr.domain.pc_hoarfrost_models import (
    PcHoarfrostReactionProof,pending_pc_hoarfrost,pc_hoarfrost_test_request,
)
from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test


def execute_pc_hoarfrost_reaction(before,rng,decisions):
    trigger=pending_pc_hoarfrost(before)
    if trigger is None:raise ValueError('no actual new owned Staggered awaits Hoarfrost reaction')
    prepared=pc_hoarfrost_test_request(before,trigger)
    actual=resolve_pc_prayer_test(before,prepared,rng,decisions)
    return PcHoarfrostReactionProof(before,trigger,actual)

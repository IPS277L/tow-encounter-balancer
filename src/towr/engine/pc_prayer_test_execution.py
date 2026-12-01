"""Execute a prepared Prayer Test through the existing PC Fate window."""
from dataclasses import replace

from towr.domain.faith_prayer_test_models import PrayerTestRequest, PrayerTestResult
from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate,validate_pc_prayer_test_oath_scope


def resolve_pc_prayer_test(state, request: PrayerTestRequest, rng, decisions) -> PcPrayerTestFate:
    if type(request) is not PrayerTestRequest:
        raise TypeError('Prayer execution requires its actual prepared actor/Skill Test')
    validate_pc_prayer_test_oath_scope(state,request)
    if request.actor_id in state.source.pc_activation_order:
        from towr.engine.pc_test_execution import resolve_pc_test
        actual, decline, glorious, effective = resolve_pc_test(state, request.actor_id,
            request.skill, request.test, rng, decisions)
    else:
        from towr.rules.test_resolution import resolve_test
        actual = resolve_test(request.test, rng, decisions=decisions)
        decline, glorious, effective = None, None, request.test
    result = PrayerTestResult(replace(request, test=effective), actual)
    return PcPrayerTestFate(request, result, decline, glorious)

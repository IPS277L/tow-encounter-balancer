"""PG123 direct profile death remains distinct from PG159 body destruction."""
from dataclasses import dataclass,replace

from towr.domain.profile_critical_injury_models import ProfileCriticalInjuryTestResult


@dataclass(frozen=True,slots=True)
class MorrProfileCriticalTest:
    result:ProfileCriticalInjuryTestResult

    def __post_init__(self):
        from towr.domain.faith_prayer_test_models import _same
        if type(self.result) is not ProfileCriticalInjuryTestResult:
            raise TypeError('Morr profile Critical consequence retains its actual completed Test')
        if not _same(self.result,replace(self.result)):
            raise ValueError('Morr profile Critical consequence changed its canonical result')

    @property
    def target_id(self):return self.result.source_request.actor_id
    @property
    def previous_state(self):return self.result.source_request.state
    @property
    def state(self):return self.result.state
    @property
    def source_id(self):return self.result.source_request.id
    @property
    def cause_key(self):return ('profile-critical',self.result.source_request.endurance_test.id)
    @property
    def fatal(self):return self.result.fatal
    @property
    def request(self):return self.result.source_request

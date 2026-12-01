"""Frozen prepared Prayer Tests and canonical recorded dice, PG1.4 VII138–149.

The native actor owner supplies the actual characteristic/Skill profile and
modifiers. This component authenticates its recorded Test; it does not infer
actor statistics from identifiers or admit an action into the native runner.
"""
from dataclasses import dataclass,fields,is_dataclass,replace

from towr.domain.honour_bound_models import validate_honour_bound_test_source
from towr.domain.talent_test_source import validate_completed_talent_test
from towr.domain.test_models import (Skill,TestRequest,TestResult,TestProfile,InlineProfile,
    DiceModifier,QualityModifier,SuccessModifier,RerollLock)


def _same(actual,expected):
    # Full before-frames are shared immutable source objects. Equality must
    # not recursively revisit the same history through every receipt path.
    # This compares sources; their canonical admission is checked separately.
    if actual is expected:return True
    if type(actual) is not type(expected):return False
    if type(expected) is tuple:
        return len(actual)==len(expected) and all(_same(a,b) for a,b in zip(actual,expected))
    if is_dataclass(expected):
        return all(_same(getattr(actual,row.name),getattr(expected,row.name)) for row in fields(expected))
    return actual==expected


@dataclass(frozen=True,slots=True)
class PrayerTestRequest:
    actor_id:str
    skill:Skill
    test:TestRequest

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('Prayer Test requires an exact actual actor ID')
        if type(self.skill) is not Skill or type(self.test) is not TestRequest:
            raise TypeError('Prayer Test requires its exact prepared Skill and Test')
        if type(self.test.profile) not in (TestProfile,InlineProfile):
            raise TypeError('Prayer Test retains its exact prepared roll profile')
        if not _same(self.test.profile,replace(self.test.profile)):
            raise ValueError('Prayer Test changed its prepared roll profile')
        for name,kind in (('dice_modifiers',DiceModifier),('quality_modifiers',QualityModifier),
                ('success_modifiers',SuccessModifier),('reroll_locks',RerollLock)):
            rows=getattr(self.test,name)
            if type(rows) is not tuple or any(type(row) is not kind for row in rows):
                raise TypeError('Prayer Test retains exact immutable prepared modifiers')
            for row in rows:
                if not _same(row,replace(row)):raise ValueError('Prayer Test changed a prepared modifier')
        if not _same(self.test,replace(self.test)):
            raise ValueError('Prayer Test differs from its prepared source')


@dataclass(frozen=True,slots=True)
class PrayerTestResult:
    source:PrayerTestRequest
    test:TestResult

    def __post_init__(self):
        if type(self.source) is not PrayerTestRequest or not _same(self.source,replace(self.source)):
            raise TypeError('Prayer Test completion requires its exact prepared actor source')
        validate_completed_talent_test(self.source.test,self.test)
        validate_honour_bound_test_source(self.source.test,self.test,actor_id=self.source.actor_id)
        if not _same(self.test,replace(self.test)):
            raise ValueError('Prayer Test result differs from its actual retained dice')

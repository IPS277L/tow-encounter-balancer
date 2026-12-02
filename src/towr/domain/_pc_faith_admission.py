"""One complete audit per immutable before-frame in a pure Faith operation.

Historical native frames form a shared DAG, not a tree. A scope retains only
objects whose complete validator already succeeded in this operation. It is
never a published flag or a cache across operations, RNG or user callbacks.
Ordinary encounters without Faith keep their existing admission path.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass,field
from functools import wraps


@dataclass
class _Admission:
    validated:dict=field(default_factory=dict)
    active:dict=field(default_factory=dict)


_current:ContextVar[_Admission|None]=ContextVar('pc_faith_source_admission',default=None)


@contextmanager
def faith_admission_scope(state=None):
    if _current.get() is not None:
        yield
        return
    if state is not None and not any(getattr(state,name,()) for name in (
            'faith_actors','morr_protections','faith_combat_steps')):
        yield
        return
    token=_current.set(_Admission())
    try:yield
    finally:_current.reset(token)


def admit_source_once(state,validate):
    """The caller supplies the unchanged full, synchronous source validator."""
    scope=_current.get()
    if scope is None:return validate(state)
    key=id(state)
    if scope.validated.get(key) is state:return None
    if scope.active.get(key) is state:
        raise ValueError('native Faith before-frame history cannot contain a cycle')
    scope.active[key]=state
    try:
        validate(state)
        scope.validated[key]=state
    finally:scope.active.pop(key,None)


def faith_admission_operation(operation):
    """For pure native projection only; never wrap RNG or external code."""
    @wraps(operation)
    def checked(*args,**kwargs):
        with faith_admission_scope():return operation(*args,**kwargs)
    return checked

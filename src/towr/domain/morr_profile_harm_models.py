"""Exact living-body permission for further profile harm, PG145/191/GM91.

Defeat is not itself death. A complete mortality prefix proves that this
already defeated body is still alive; it never resets its HP or disposition.
The native owner must consume a result against that same complete prefix.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.faith_morr_death_models import MorrMortalityLedger
    from towr.domain.resolution_models import KernelAttackRequest


@dataclass(frozen=True,slots=True)
class MorrProfileHarmPermission:
    ledger:MorrMortalityLedger
    source_id:str
    pre_stagger_source:KernelAttackRequest|None=field(default=None,kw_only=True)
    state:ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import MorrMortalityLedger
        from towr.domain.wound_expiry_models import _readmit_children
        if type(self.ledger) is not MorrMortalityLedger:
            raise TypeError('living profile harm requires its complete exact mortality ledger')
        if type(self.source_id) is not str or not self.source_id.strip():
            raise TypeError('living profile harm requires its exact new Wound source ID')
        _readmit_children(self.ledger)
        if type(self.ledger.state) is not ProfileInjuryState or not self.ledger.state.defeated:
            raise ValueError('living profile harm permission requires an actually defeated profile body')
        if self.ledger.dead:
            raise ValueError('living profile harm cannot resurrect a confirmed dead body')
        if any(getattr(entry,'source_id',None)==self.source_id for entry in self.ledger.entries):
            raise ValueError('living profile harm requires an unconsumed actual Wound source')
        state=self.ledger.state
        if self.pre_stagger_source is not None:
            from towr.domain.resolution_models import KernelAttackRequest
            from towr.domain.wound_expiry_models import _exact
            from towr.rules.kernel import _apply_pre_stagger_secondary
            source=self.pre_stagger_source
            if type(source) is not KernelAttackRequest or replace(source)!=source:
                raise TypeError('living profile pre-Staggered changes require the complete actual Kernel source')
            base=source.living_profile_harm
            if (type(base) is not MorrProfileHarmPermission or base.pre_stagger_source is not None
                    or base.ledger!=self.ledger or base.source_id!=self.source_id
                    or source.target_id!=self.target_id or source.target_state!=state
                    or source.id+':wound'!=self.source_id):
                raise ValueError('living profile pre-Staggered source changed its original body or harm permission')
            _exact(base.ledger,self.ledger);_exact(source.target_state,state)
            prepared,rules=_apply_pre_stagger_secondary(replace(source,living_profile_harm=None))
            if not rules or prepared.target_state==state:
                raise ValueError('living profile pre-Staggered permission requires its actual changed body')
            state=prepared.target_state
        object.__setattr__(self,'state',state)

    @property
    def target_id(self):return self.ledger.target_id

def validate_living_profile_harm(permission,*,target_id,state,source_id):
    if permission is None:return
    from towr.domain.wound_expiry_models import _exact
    if type(permission) is not MorrProfileHarmPermission:
        raise TypeError('living profile harm cannot use a boolean or an unrelated permission')
    if replace(permission)!=permission:
        raise ValueError('living profile harm changed its canonical mortality source')
    if (type(target_id) is not str or target_id!=permission.target_id
            or type(source_id) is not str or source_id!=permission.source_id or state!=permission.state):
        raise ValueError('living profile harm changed its actual target, body or new Wound source')
    _exact(state,permission.state)

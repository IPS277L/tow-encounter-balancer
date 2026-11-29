"""Prepared execution for independent Monte Carlo trials (ADR-0143).

The diagnostic runner remains the externally auditable full-journal path.
This internal owner uses exactly its loop and canonical transition functions.
"""
from copy import deepcopy
from dataclasses import dataclass, replace

from towr.domain._pc_runtime_frame import _PcRuntimeFrame, _PcRuntimeOwner
from towr.domain.pc_melee_result_models import (
    PcMeleeOutcome, initial_pc_melee_state,
    validate_pc_melee_terminal, pc_melee_defeated_pc_ids,
)
from towr.domain.pc_runtime_features import PcRuntimeFeatures
from towr.engine.pc_melee_runner import _run_pc_melee_loop, complete_pc_equipment_proof


@dataclass(frozen=True, slots=True, init=False)
class PreparedPcMeleeScenario:
    """One privately owned, fully admitted immutable template per composition."""
    _template: object
    features: PcRuntimeFeatures

    def __init__(self, scenario):
        template = initial_pc_melee_state(deepcopy(scenario))
        object.__setattr__(self,'_template',template)
        object.__setattr__(self,'features',PcRuntimeFeatures.from_initial(template))


def prepare_pc_melee_scenario(scenario):
    return PreparedPcMeleeScenario(scenario)


@dataclass(frozen=True, slots=True)
class PcMeleeRunSummary:
    """Terminal facts; no array of historical before/after frames."""
    state: _PcRuntimeFrame
    outcome: PcMeleeOutcome
    unsupported: object
    executed_actions: int

    def __post_init__(self):
        self.state._owner.require_current(self.state)
        if not self.state.history:
            raise ValueError('PC encounter cannot finish without an executed action')
        if type(self.executed_actions) is not int or self.executed_actions != self.state._owner.executed_actions:
            raise ValueError('prepared completion changed its actual action count')
        if type(self.outcome) is not PcMeleeOutcome:
            raise TypeError('prepared completion requires its actual terminal outcome')
        if self.unsupported is not None:
            replace(self.unsupported)
        validate_pc_melee_terminal(self.state,self.outcome,self.unsupported)

    @property
    def source(self):
        return self.state.source

    @property
    def started_rounds(self):
        return self.state.round_state.round_number

    @property
    def completed_rounds(self):
        return self.started_rounds-1+int(self.state.round_state.round_complete)

    @property
    def defeated_pc_ids(self):
        return pc_melee_defeated_pc_ids(self.state)

    @property
    def exited_npc_ids(self):
        return self.state.exited_npc_ids

    def close(self):
        self.state._owner.close()


def run_prepared_pc_melee(prepared,rng,*,on_transition=None):
    """Internal execution; transition observer belongs to the simulation layer."""
    if type(prepared) is not PreparedPcMeleeScenario:
        raise TypeError('prepared execution requires the actual compiled scenario')
    if on_transition is not None and not callable(on_transition):
        raise TypeError('internal transition observer must be callable')
    owner = _PcRuntimeOwner(prepared._template,prepared.features)
    def consume(before,proof):
        owner.require_current(before)
        proof = complete_pc_equipment_proof(before,proof)
        after = owner.apply(before,proof)
        if on_transition is not None:
            on_transition(before,proof,after)
        owner.release_views()
        return after
    def complete(after,stop):
        return PcMeleeRunSummary(after,stop.outcome,stop.unsupported,owner.executed_actions)
    try:
        return _run_pc_melee_loop(owner.current,rng,consume,complete)
    except BaseException:
        owner.close()
        raise

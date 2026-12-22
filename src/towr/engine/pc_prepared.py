"""Prepared execution for independent Monte Carlo trials (ADR-0143).

The diagnostic runner remains the externally auditable full-journal path.
This internal owner uses exactly its loop and canonical transition functions.
"""
from copy import deepcopy
from dataclasses import dataclass, field, replace

from towr.domain._pc_runtime_frame import _PcRuntimeFrame, _PcRuntimeOwner
from towr.domain.pc_melee_result_models import (
    PcMeleeOutcome, initial_pc_melee_state,
    validate_pc_melee_terminal, validate_pc_melee_state_source, pc_melee_defeated_pc_ids,
    PcMeleeState, pc_proof_executes_action,
)
from towr.domain.pc_runtime_features import PcRuntimeFeatures
from towr.domain.pc_aftermath_models import PcAftermathResult, validate_pc_aftermath
from towr.engine.pc_melee_runner import _run_pc_melee_loop, complete_pc_equipment_proof,complete_pc_melee_step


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
    """Terminal facts from either the private runtime or canonical Faith journal."""
    state: _PcRuntimeFrame|PcMeleeState
    outcome: PcMeleeOutcome
    unsupported: object
    executed_actions: int
    aftermath: tuple[PcAftermathResult, ...] = field(default=(), kw_only=True)

    def __post_init__(self):
        if type(self.state) is _PcRuntimeFrame:
            self.state._owner.require_current(self.state)
            actions=self.state._owner.executed_actions
        elif type(self.state) is PcMeleeState:
            validate_pc_melee_state_source(self.state)
            actions=sum(pc_proof_executes_action(proof) for proof in self.state.history)
        else:
            raise TypeError('prepared completion requires an exact runtime or canonical public frame')
        if not self.state.history:
            raise ValueError('PC encounter cannot finish without an executed action')
        if type(self.executed_actions) is not int or self.executed_actions != actions:
            raise ValueError('prepared completion changed its actual action count')
        if type(self.outcome) is not PcMeleeOutcome:
            raise TypeError('prepared completion requires its actual terminal outcome')
        if self.unsupported is not None:
            replace(self.unsupported)
        validate_pc_melee_terminal(self.state,self.outcome,self.unsupported)
        validate_pc_aftermath(self.state, self.outcome, self.aftermath)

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
        if type(self.state) is _PcRuntimeFrame:self.state._owner.close()


def _requires_canonical_frame(template):
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    from towr.domain.pc_magic_source_models import PcSpellId, wizard_knows_spell
    if pc_uses_faith_journal(template):
        return True
    source = template.source
    if source.battlefield is None:
        return False
    from towr.domain.pc_magic_actor_models import magic_count_actors
    if magic_count_actors(source):
        # A spatial Miscast may queue a retreat with a complete route receipt.
        return True
    from towr.domain.pc_elemental_weather_models import active_environment_scene
    from towr.domain.pc_social_illusion_models import has_social_illusions
    if (active_environment_scene(source.battlefield) or source.battlefield.ignite_missiles or source.battlefield.smash_objects
            or source.battlefield.fire_zones or source.battlefield.rust_objects or source.battlefield.earth_spirit_orders
            or source.battlefield.crystal_columns or source.battlefield.shimmering_beasts or source.battlefield.shimmering_twins
            or has_social_illusions(source.battlefield) or source.battlefield.apparitions or source.battlefield.throw_voices
            or source.battlefield.bilocations or source.battlefield.undead_creatures
            or source.battlefield.necromancy_corpses or source.battlefield.age_facts or source.battlefield.seances or source.battlefield.spectral_steeds):
        return True
    wizards = (*(row.wizard for row in source.party),
        *(row.definition.generated_components.wizard for row in source.npc_sources
            if row.definition.generated_components is not None))
    return any(wizard_knows_spell(wizard,spell) for wizard in wizards
        for spell in (PcSpellId.CURSE_OF_COWARDLY_FLIGHT,PcSpellId.PIT_OF_DESPAIR,
            PcSpellId.DESTROY_UNDEAD,PcSpellId.VANHELS_DANSE_MACABRE,
            PcSpellId.THE_DWELLERS_BELOW,PcSpellId.FACE_OF_DEATH,PcSpellId.THE_FINAL_ACT,PcSpellId.RAISE_THE_DEAD,
            PcSpellId.INVIGORATING_VITAE,PcSpellId.SCREAMING_SKULL))


def _run_canonical_faith(template,rng,*,on_transition=None):
    """Use the same loop and public journal for admitted source-bound phases.

    This is an internal execution seam, not a way to admit a public scenario.
    Receipts retain their genuine PcMeleeState sources; no runtime frame
    is promoted into public evidence or accepted through a trusted flag.
    """
    if type(template) is not PcMeleeState:
        raise TypeError('canonical Faith execution requires its exact public initial frame')
    validate_pc_melee_state_source(template)
    PcRuntimeFeatures.from_initial(template)  # The same fresh encounter boundary.
    if not _requires_canonical_frame(template):
        raise ValueError('canonical execution requires its actual owner or mechanical scene source')
    if on_transition is not None and not callable(on_transition):
        raise TypeError('internal transition observer must be callable')
    def consume(before,proof):
        after=complete_pc_melee_step(before,proof).state
        if on_transition is not None:
            on_transition(before,after.history[-1],after)
        return after
    def complete(after,stop,aftermath):
        actions=sum(pc_proof_executes_action(proof) for proof in after.history)
        return PcMeleeRunSummary(after,stop.outcome,stop.unsupported,actions,aftermath=aftermath)
    return _run_pc_melee_loop(template,rng,consume,complete)


def run_prepared_pc_melee(prepared,rng,*,on_transition=None):
    """Internal execution; transition observer belongs to the simulation layer."""
    if type(prepared) is not PreparedPcMeleeScenario:
        raise TypeError('prepared execution requires the actual compiled scenario')
    if on_transition is not None and not callable(on_transition):
        raise TypeError('internal transition observer must be callable')
    if _requires_canonical_frame(prepared._template):
        from towr.domain.pc_melee_models import validate_pc_melee_scenario_admission
        validate_pc_melee_scenario_admission(prepared._template.source)
        return _run_canonical_faith(prepared._template,rng,on_transition=on_transition)
    owner = _PcRuntimeOwner(prepared._template,prepared.features)
    def consume(before,proof):
        owner.require_current(before)
        proof = complete_pc_equipment_proof(before,proof)
        after = owner.apply(before,proof)
        if on_transition is not None:
            on_transition(before,proof,after)
        owner.release_views()
        return after
    def complete(after,stop,aftermath):
        return PcMeleeRunSummary(after,stop.outcome,stop.unsupported,owner.executed_actions,aftermath=aftermath)
    try:
        return _run_pc_melee_loop(owner.current,rng,consume,complete)
    except BaseException:
        owner.close()
        raise

"""One encounter application for an explicitly declared Miner grudge."""
from dataclasses import dataclass,replace

from towr.domain.pc_npc_grudge_policy_models import npc_has_grudges
from towr.domain.pc_npc_grudge_policy_models import (
    GRUDGES_TO_SETTLE_RULE_ID,PcNpcGrudgePolicy,
)
from towr.domain.test_models import DiceModifier


@dataclass(frozen=True,slots=True)
class PcNpcGrudgeDistractionSource:
    actor_id: str
    focus_actor_id: str
    encounter_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in
                (self.actor_id,self.focus_actor_id,self.encounter_id)):
            raise TypeError('grudge distraction requires exact source/focus IDs')
        if self.actor_id==self.focus_actor_id:
            raise ValueError('Miner grudge requires another enemy')


@dataclass(frozen=True,slots=True)
class PcNpcGrudgeEncounterProof:
    request_id: str
    policy: PcNpcGrudgePolicy

    def __post_init__(self):
        if type(self.request_id) is not str or not self.request_id.strip():
            raise TypeError('grudge encounter requires its exact request ID')
        if type(self.policy) is not PcNpcGrudgePolicy:
            raise TypeError('grudge encounter requires its exact source policy')
        replace(self.policy)


def grudge_distraction_from_encounter(source,proof):
    replace(proof)
    from towr.domain.pc_npc_grudge_policy_models import validate_pc_npc_grudge_policies
    validate_pc_npc_grudge_policies(source)
    if proof.policy not in source.npc_grudge_policies:
        raise ValueError('grudge encounter does not belong to this complete source')
    enemy=source.npc(proof.policy.actor_id)
    if (not npc_has_grudges(enemy.definition)
            or proof.request_id!=source.id+':grudge-encounter:'+proof.policy.actor_id):
        raise ValueError('grudge encounter changed its canonical Miner/focus/source ID')
    return PcNpcGrudgeDistractionSource(proof.policy.actor_id,proof.policy.focus_actor_id,proof.request_id)


def expected_pc_npc_grudge_encounter(state):
    """One deterministic source-roster queue, before the first combat turn."""
    if not state.source.npc_grudge_policies:
        return None
    applied={proof.policy.actor_id for proof in state.history if type(proof) is PcNpcGrudgeEncounterProof}
    policies={policy.actor_id:policy for policy in state.source.npc_grudge_policies}
    for enemy in state.source.npc_sources:
        actor=enemy.state.actor_id
        if actor not in policies or actor in applied:
            continue
        clock=state.round_state
        if (clock.round_number!=1 or clock.active_turn is not None or clock.completed_turn_entity_ids
                or clock.excluded_turn_entity_ids):
            raise ValueError('grudge encounter must precede the first ordinary combat phase')
        return PcNpcGrudgeEncounterProof(state.source.id+':grudge-encounter:'+actor,policies[actor])
    return None


def grudge_for_body(state,actor,body=None):
    from towr.domain.pc_npc_distraction_models import npc_distraction_for_body
    if not any(row.actor_id==actor for row in state.source.npc_grudge_policies):return None
    source=npc_distraction_for_body(state,actor,body)
    return source if type(source) is PcNpcGrudgeDistractionSource else None


def pc_npc_grudge_melee_modifiers(state,actor_id,target_id):
    """A relationship grants Melee dice, independently of current Distracted."""
    policy=next((policy for policy in state.source.npc_grudge_policies if policy.actor_id==actor_id),None)
    if policy is None or policy.focus_actor_id!=target_id:
        return ()
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_injury
    enemy=pc_actor_npc_snapshot(state,actor_id)
    if not npc_has_grudges(enemy.definition):
        raise ValueError('grudge Melee bonus requires its confirmed Miner ability')
    injury=pc_actor_injury(state,target_id)
    from towr.domain.pc_npc_distraction_models import _confirmed_death_source
    if getattr(injury,'dead',False) or _confirmed_death_source(state.history,target_id) is not None:
        return ()
    return (DiceModifier(GRUDGES_TO_SETTLE_RULE_ID,1),)

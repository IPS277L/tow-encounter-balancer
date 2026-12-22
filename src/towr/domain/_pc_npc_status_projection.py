"""Source-bound NPC rage, distraction and exit acknowledgements."""

from dataclasses import replace
from towr.domain._pc_projection_common import _same
from towr.domain.condition_models import Condition
from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
from towr.domain.pc_melee_result_models import _enemy_update, _ready
from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof, ordered_npc_distractions
from towr.domain.pc_npc_exit_models import PcNpcExitProof
from towr.domain.pc_npc_grudge_models import PcNpcGrudgeEncounterProof, grudge_distraction_from_encounter


def project_pc_npc_status_step(state,proof,finish,*,blood_rage,grudge_encounter,distraction_expiry,exit_actor,exit_proof):
    combat,scenario=state.round_state,state.source
    if type(proof) is PcNpcBloodRageProof:
        replace(proof)
        if blood_rage is None:
            raise ValueError('no voluntary Blood Rage is available for this action')
        _same(proof, blood_rage, 'Blood Rage changed its actor, action or selected policy')
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update
        enemy = pc_actor_npc_snapshot(state,proof.actor_id)
        injury = replace(enemy.state.injury,
            conditions=enemy.state.injury.conditions.with_condition(Condition.STAGGERED))
        return finish(**pc_actor_npc_update(state,proof.actor_id,injury=injury))
    if type(proof) is PcNpcGrudgeEncounterProof:
        replace(proof)
        _same(proof,grudge_encounter,'grudge encounter changed its complete source or source-roster order')
        if grudge_encounter is None:
            raise ValueError('no initial grudge encounter is available')
        cause=grudge_distraction_from_encounter(scenario,proof)
        from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
        previous=pc_actor_injury(state,cause.actor_id)
        injury=replace(previous,conditions=previous.conditions.with_condition(Condition.DISTRACTED))
        causes=(*state.npc_distractions,cause) if injury.conditions.has(Condition.DISTRACTED) else state.npc_distractions
        return finish(**pc_actor_npc_update(state,cause.actor_id,injury=injury),
            npc_distractions=ordered_npc_distractions(scenario,causes))
    if type(proof) is PcNpcDistractionExpiredProof:
        replace(proof)
        _same(proof,distraction_expiry,'NPC distraction expiry changed its actual cause or confirmed death')
        if distraction_expiry is None:
            raise ValueError('no completed focus death permits distraction expiry')
        from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
        actor=proof.source.actor_id
        from towr.domain.pc_bilocation_combat import current_bilocation_target,surviving_bilocation_target
        if proof.body is not None and proof.body!=(current_bilocation_target(state,actor) or surviving_bilocation_target(state,actor)):
            return finish()
        previous=pc_actor_injury(state,actor)
        injury=proof.injury if proof.injury is not None else replace(previous,conditions=previous.conditions.without_condition(Condition.DISTRACTED))
        return finish(**pc_actor_npc_update(state,actor,injury=injury),
            npc_distractions=tuple(c for c in state.npc_distractions if c!=proof.source))
    if type(proof) is PcNpcExitProof:
        _ready(state)
        replace(proof)
        _same(proof,exit_proof,'NPC exit changed its actual own-turn movement source or result')
        if exit_proof is None:
            raise ValueError('no supported NPC exit exists at this source')
        clock = replace(combat,active_turn=None,
            excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids,exit_actor))
        return finish(round_state=clock)
    return None

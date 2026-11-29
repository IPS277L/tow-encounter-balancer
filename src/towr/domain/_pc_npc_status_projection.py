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
        enemy = state.enemy(proof.actor_id)
        injury = replace(enemy.state.injury,
            conditions=enemy.state.injury.conditions.with_condition(Condition.STAGGERED))
        return finish(enemies=_enemy_update(state, proof.actor_id, injury))
    if type(proof) is PcNpcGrudgeEncounterProof:
        replace(proof)
        _same(proof,grudge_encounter,'grudge encounter changed its complete source or source-roster order')
        if grudge_encounter is None:
            raise ValueError('no initial grudge encounter is available')
        cause=grudge_distraction_from_encounter(scenario,proof)
        enemy=state.enemy(cause.actor_id)
        injury=replace(enemy.state.injury,conditions=enemy.state.injury.conditions.with_condition(Condition.DISTRACTED))
        return finish(enemies=_enemy_update(state,cause.actor_id,injury),
            npc_distractions=ordered_npc_distractions(scenario,(*state.npc_distractions,cause)))
    if type(proof) is PcNpcDistractionExpiredProof:
        replace(proof)
        _same(proof,distraction_expiry,'NPC distraction expiry changed its actual cause or confirmed death')
        if distraction_expiry is None:
            raise ValueError('no completed focus death permits distraction expiry')
        enemy=state.enemy(proof.source.actor_id)
        injury=replace(enemy.state.injury,conditions=enemy.state.injury.conditions.without_condition(Condition.DISTRACTED))
        return finish(enemies=_enemy_update(state,enemy.state.actor_id,injury),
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

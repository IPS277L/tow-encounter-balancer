"""Turn-end execution shared by all ordinary runner completion branches."""
from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState, PcMeleeProof
    from towr.rules.dice import RandomSource
    from towr.rules.test_resolution import TestDecisionProvider

from dataclasses import replace
from towr.domain.condition_models import Condition
from towr.domain.critical_injury_models import CriticalInjuryTestRequest
from towr.domain.pc_melee_result_models import (
    PcCriticalProof,
    PcIncapacitatedTurnEndProof,
    PcTurnEndProof,
    _pc_test,
    pc_after_test,
    pc_melee_action_id,
)
from towr.domain.pc_warped_form_models import expected_pc_warped_form_activation
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatTurnEndRequest, CombatTurnEndResult
from towr.engine.pc_test_execution import (
    decline_pc_fate as _decline,
    resolve_pc_test as _resolve_pc_test,
)
from towr.rules.critical_injury_resolution import resolve_critical_injury_test
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import end_combat_turn


def resolve_pc_turn_end(state: PcMeleeState, rng: RandomSource, decisions: TestDecisionProvider) -> PcMeleeProof:
    """Resolve the current end-phase proof without applying or recording it."""
    if state.round_state.active_turn is None:
        raise ValueError('turn completion requires an active turn')
    scenario = state.source
    activation = expected_pc_warped_form_activation(state)
    if activation is not None:
        return activation
    from towr.domain.pc_monster_regeneration_models import resolve_pc_regeneration
    regeneration = resolve_pc_regeneration(state)
    if regeneration is not None:
        return regeneration
    combat = state.round_state
    actor = combat.active_turn.actor_id
    action_id = pc_melee_action_id(state, actor)
    is_pc = actor in scenario.pc_activation_order
    from towr.domain.pc_npc_champion_models import is_npc_champion, npc_champion_test, npc_champion_after_test
    from towr.domain.pc_actor_models import pc_actor_injury
    champion = is_npc_champion(state, actor)
    critical = None
    dead = (is_pc or champion) and pc_actor_injury(state, actor).dead
    if (is_pc or champion) and (not dead) and pc_actor_injury(state, actor).conditions.has(Condition.CRITICALLY_INJURED):
        test_request = _pc_test(state, actor, action_id + ':critical:endurance', Skill.ENDURANCE) if is_pc else npc_champion_test(state, actor, action_id + ':critical:endurance', Skill.ENDURANCE)
        if is_pc:
            test, decline, glorious, _ = _resolve_pc_test(state, actor, Skill.ENDURANCE, test_request, rng, decisions)
        else:
            test = resolve_test(test_request, rng, decisions=decisions)
            decline = glorious = None
        injury = pc_after_test(state, actor) if is_pc else npc_champion_after_test(state, actor)
        request = CriticalInjuryTestRequest(action_id + ':critical', actor, injury, test_request.id)
        critical = PcCriticalProof(test_request, resolve_critical_injury_test(request, test), decline, glorious)
    from towr.domain.pc_profile_critical_models import pc_profile_critical_due
    if not is_pc and not champion and pc_profile_critical_due(state,actor):
        from towr.domain.pc_profile_critical_models import pc_profile_critical_request,PcProfileCriticalProof
        from towr.rules.profile_critical_injury_resolution import resolve_profile_critical_injury_test
        source=pc_profile_critical_request(state)
        test=resolve_test(source.endurance_test,rng,decisions=decisions)
        critical=PcProfileCriticalProof(source.endurance_test,resolve_profile_critical_injury_test(source,test))
    if not combat.active_turn.action_slots:
        from towr.domain.pc_companion_turn_models import expected_companion_wait
        waiting=expected_companion_wait(state)
        if waiting is not None:return replace(waiting,critical=critical)
        from towr.domain.pc_beast_command_models import pending_beast_departure,PcBeastTurnEndProof
        if pending_beast_departure(state,actor) is not None:
            clock=replace(combat,active_turn=None,completed_turn_entity_ids=(*combat.completed_turn_entity_ids,actor))
            result=CombatTurnEndResult(action_id+':end',clock,combat.active_turn,clock.next_side,clock.round_complete,
                ('RULE-COMBAT-001:rounds-sides-turns','RULE-FAITH-003:command-departure-turn'))
            return PcBeastTurnEndProof(state,result,critical)
        defenceless = pc_actor_injury(state, actor).conditions.has(Condition.DEFENCELESS)
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
        from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
        from towr.domain.pc_miracle_life_models import returned_body_allows_actions
        terminal=not returned_body_allows_actions(state,actor)
        justice=actor in pc_justice_defeated_actor_ids(state)
        from towr.domain.pc_pit_of_despair_models import pit_burial
        burial = pit_burial(state,actor)
        from towr.domain.pc_bray_magic_models import devolved
        placid=devolved(state,actor)
        rule = ('RULE-FAITH-003:terminal-incapacity-turn' if terminal and not defenceless else
            'RULE-FAITH-003:justice-defeated-turn' if justice and not defenceless else
            'RULE-SPELL-002:pit-of-despair:buried-turn' if burial is not None and not defenceless else
            'RULE-SPELL-NPC:devolve:placid-turn' if placid and not defenceless else
            'RULE-HEALTH-008:broken-blocked-turn' if pc_broken_turn_blocked(state) and not defenceless else
            'RULE-HEALTH-008:defenceless-turn')
        clock = replace(combat, active_turn=None, completed_turn_entity_ids=(*combat.completed_turn_entity_ids, actor))
        result = CombatTurnEndResult(action_id + ':end', clock, combat.active_turn, clock.next_side, clock.round_complete, ('RULE-COMBAT-001:rounds-sides-turns', rule))
        return PcIncapacitatedTurnEndProof(result, critical)
    else:
        decline = _decline(state, actor, action_id + ':end', 'action') if is_pc and (not dead) else None
        result = end_combat_turn(CombatTurnEndRequest(action_id + ':end', combat, actor))
        return PcTurnEndProof(result, decline, critical)

"""Source-bound PC end phase, including genuinely actionless incapacity turns."""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.critical_injury_models import CriticalInjuryTestRequest, CriticalInjuryTestResult
from towr.domain.injury_models import WoundConditionEffect
from towr.domain.test_models import Skill
from towr.domain.pc_fate_test_models import validate_pc_test_fate
from towr.domain.pc_melee_result_models import (
    PcCriticalProof, PcIncapacitatedTurnEndProof, PcTurnEndProof, _decline, _pc_test,
    _test_result, _party_update, pc_after_test, pc_melee_action_id,
    validate_pc_melee_combat_shape, validate_pc_melee_source_types,
)


def pc_wound_expiry_independent_conditions(state,actor):
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.pc_briarroot_models import external_briarroot_conditions
    from towr.domain.pc_inventory_conditions import external_inventory_conditions
    member=state.participant(actor)
    from towr.domain.pc_condition_recover_models import active_transient_conditions
    transient = active_transient_conditions(state,actor) if member.timed_wounds else frozenset()
    return (external_magic_conditions(state,actor) | pc_prayer_ongoing_conditions(state,actor) | external_armour_conditions(state,actor)
        | external_briarroot_conditions(state,actor) | external_inventory_conditions(state,actor) | transient
        | (frozenset((Condition.DRAINED,)) if member.hit_condition_sources else frozenset())
        | (frozenset((Condition.BURDENED,)) if member.net_condition_sources else frozenset()))


def project_heavy_turn_end(state,proof,finish):
    combat = state.round_state
    turn = combat.active_turn
    if turn is None or state.pending or state.pending_wound is not None:
        raise ValueError('end phase requires its active turn and closed mandatory work')
    from towr.domain.pc_profile_critical_models import expected_mounted_profile_critical
    if expected_mounted_profile_critical(state) is not None:
        raise ValueError('the attached mount must complete its actual Critical end phase first')
    from towr.domain.pc_monstrosity_attack_models import build_pc_monstrosity_strike
    if build_pc_monstrosity_strike(state) is not None:
        raise ValueError('actual Monstrosity attack series must settle before ending its own turn')
    from towr.domain.pc_monster_regeneration_models import expected_pc_regeneration
    if expected_pc_regeneration(state) is not None:
        raise ValueError('actual Monstrous Regeneration must settle before ending its own turn')
    validate_pc_melee_combat_shape(proof.result.state)
    replace(proof.result.completed_turn)
    if type(proof.result.round_complete) is not bool:
        raise TypeError('end phase round-complete must retain its bool type')
    action_id = pc_melee_action_id(state,turn.actor_id)
    is_pc = turn.actor_id in state.source.pc_activation_order
    incapable = isinstance(proof,PcIncapacitatedTurnEndProof)
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof,pending_beast_departure
    beast=type(proof) is PcBeastTurnEndProof
    if beast:
        intent=pending_beast_departure(state,turn.actor_id)
        if intent is None or turn.action_slots or proof.source!=state or proof.intent!=intent:
            raise ValueError('voluntary actionless end requires its actual beast departure source')
        rules=('RULE-COMBAT-001:rounds-sides-turns','RULE-FAITH-003:command-departure-turn')
    elif incapable:
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
        from towr.domain.pc_actor_models import pc_actor_injury
        defenceless=pc_actor_injury(state,turn.actor_id).conditions.has(Condition.DEFENCELESS)
        blocked=pc_broken_turn_blocked(state)
        from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
        from towr.domain.pc_miracle_life_models import returned_body_allows_actions
        terminal=not returned_body_allows_actions(state,turn.actor_id)
        from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
        justice=turn.actor_id in pc_justice_defeated_actor_ids(state)
        from towr.domain.pc_pit_of_despair_models import pit_burial, pit_turn_declaration
        burial = pit_burial(state,turn.actor_id)
        buried = burial is not None and (pit_turn_declaration(state,turn.actor_id) is None
            or defenceless or terminal or justice)
        from towr.domain.pc_bray_magic_models import devolved
        placid=devolved(state,turn.actor_id)
        if turn.action_slots or not (defenceless or blocked or terminal or justice or buried or placid):
            raise ValueError('actionless end requires actual incapacity or a source-bound blocked Broken turn')
        rules = ('RULE-COMBAT-001:rounds-sides-turns',
            'RULE-HEALTH-008:defenceless-turn' if defenceless else
            'RULE-FAITH-003:terminal-incapacity-turn' if terminal else
            'RULE-FAITH-003:justice-defeated-turn' if justice else
            'RULE-SPELL-002:pit-of-despair:buried-turn' if buried else
            'RULE-SPELL-NPC:devolve:placid-turn' if placid else 'RULE-HEALTH-008:broken-blocked-turn')
    else:
        if not turn.action_slots or any(not slot.closed for slot in turn.action_slots):
            raise ValueError('ordinary turn end requires all its reserved action budgets to be closed')
        rules = ('RULE-COMBAT-001:rounds-sides-turns',)
    expected_clock = replace(combat,active_turn=None,completed_turn_entity_ids=(*combat.completed_turn_entity_ids,turn.actor_id))
    expected = (action_id+':end',expected_clock,turn,expected_clock.next_side,expected_clock.round_complete,rules)
    actual = (proof.result.request_id,proof.result.state,proof.result.completed_turn,proof.result.next_side,
        proof.result.round_complete,proof.result.applied_rule_ids)
    if actual != expected:
        raise ValueError('end phase changed its actor, source, actual action or clock')
    validate_pc_melee_source_types(actual,expected)
    if not is_pc:
        if getattr(proof,'fate_decline',None) is not None:
            raise ValueError('NPC end cannot invent PC Fate')
        from towr.domain.pc_profile_critical_models import project_pc_profile_critical
        from towr.domain.pc_actor_models import pc_actor_npc_update
        injury=project_pc_profile_critical(state,proof.critical)
        return finish(round_state=expected_clock,**pc_actor_npc_update(state,turn.actor_id,injury=injury))
    member = state.participant(turn.actor_id)
    if member.injury.dead:
        if proof.critical is not None or getattr(proof,'fate_decline',None) is not None:
            raise ValueError('dead PC cannot initiate another action or Test window')
        return finish(round_state=expected_clock)
    if not incapable and not beast:
        _decline(state,proof.fate_decline,turn.actor_id,proof.result.request_id,'action')
    injury = member.injury
    fate = member.fate
    if injury.conditions.has(Condition.CRITICALLY_INJURED):
        critical = proof.critical
        if type(critical) is not PcCriticalProof or type(critical.result) is not CriticalInjuryTestResult:
            raise TypeError('Critical end phase must retain its actual Test and result')
        test_request = _pc_test(state,turn.actor_id,action_id+':critical:endurance',Skill.ENDURANCE)
        if critical.test_request != test_request:
            raise ValueError('critical Endurance differs from the current PC profile/quality')
        validate_pc_melee_source_types(critical.test_request,test_request)
        _,fate = validate_pc_test_fate(state,turn.actor_id,Skill.ENDURANCE,test_request,
            critical.result.test,critical.fate_decline,critical.glorious)
        source = CriticalInjuryTestRequest(action_id+':critical',turn.actor_id,
            pc_after_test(state,turn.actor_id),test_request.id)
        replace(critical.result)
        if critical.result.source_request != source:
            raise ValueError('critical consequence changed its actual post-Test source')
        validate_pc_melee_source_types(critical.result.source_request,source)
        injury = critical.result.state
    elif proof.critical is not None:
        raise ValueError('healthy end phase cannot invent a Critical Test')
    expired = tuple(t.effect for t in member.timed_wounds if t.deadline_round == combat.round_number)
    if any(t.deadline_round < combat.round_number for t in member.timed_wounds):
        raise ValueError('PC expiry clock is stale')
    independent=frozenset()
    if expired:
        independent=pc_wound_expiry_independent_conditions(state,turn.actor_id)
    from towr.domain.wound_expiry_models import (
        WoundEffectExpiryRequest,resolve_wound_effect_expiry,expired_wound_body,
    )
    if expired and not incapable and not beast:
        from towr.domain.turn_models import CombatTurnEndRequest
        expiry=resolve_wound_effect_expiry(WoundEffectExpiryRequest(
            proof.result.request_id+':wound-expiry',turn.actor_id,injury,member.timed_wounds,
            CombatTurnEndRequest(proof.result.request_id,combat,turn.actor_id),proof.result,
            independent_conditions=independent))
        injury=expiry.state
    else:
        # Genuinely actionless end phases keep their existing owner. The same
        # body projection does not pretend to witness an ordinary paid turn.
        injury=expired_wound_body(injury,expired,independent)
    return finish(round_state=expected_clock,party=_party_update(state,turn.actor_id,injury=injury,fate=fate,
        timed_wounds=tuple(t for t in member.timed_wounds if t.effect not in expired)))

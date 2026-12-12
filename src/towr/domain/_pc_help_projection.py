"""Actual PC and NPC Help receipts, preserving source-specific Test funding."""

from dataclasses import replace
from towr.domain._pc_projection_common import _same
from towr.domain.pc_fate_test_models import validate_pc_test_fate
from towr.domain.pc_heavy_wound_models import critical_for_action
from towr.domain.pc_help_models import build_pc_help_action
from towr.domain.pc_melee_result_models import (
    PcHelpProof, PcNpcHelpProof, _party_update, _ready, _test_result, pc_after_test,
    pc_melee_selected_action,
)
from towr.domain.pc_npc_help_models import build_pc_npc_help_action
from towr.domain.pc_npc_ranged_models import npc_ranged_inventory_update_enemies
from towr.domain.turn_models import CombatActionKind


def project_pc_help_step(state,proof,finish):
    combat=state.round_state
    from towr.domain.pc_help_models import selected_scene_help
    if isinstance(proof,PcNpcHelpProof):
        from towr.domain.automatic_help_models import expected_automatic_help_action
        _ready(state)
        turn = combat.active_turn
        if (turn is None or len(turn.action_slots)!=1 or turn.action_slots[0].closed
                or pc_melee_selected_action(state) is not CombatActionKind.HELP
                or selected_scene_help(state) is not None):
            raise ValueError('NPC Help must consume its selected unused standard slot once')
        expected = build_pc_npc_help_action(state)
        _same(proof.request,expected,'NPC Help changed its exact actor/recipient/Test/source')
        canonical = expected_automatic_help_action(expected)
        _same(proof.execution,canonical,'NPC Help changed its no-Test bonus/action receipt/clock')
        return finish(round_state=canonical.round_state)
    if isinstance(proof,PcHelpProof):
        from towr.domain.help_models import _expected_help_execution
        from towr.domain.pc_allies_in_arms_models import build_allies_in_arms_application,allies_in_arms_updates
        from towr.domain.pc_weapon_intent_models import weapon_use_hand
        _ready(state)
        turn = combat.active_turn
        if (turn is None or len(turn.action_slots) != 1 or turn.action_slots[0].closed
                or pc_melee_selected_action(state) is not CombatActionKind.HELP):
            raise ValueError('Help must consume its selected unused standard slot once')
        actor=turn.actor_id
        scene_help = selected_scene_help(state) is not None
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
        if actor in pc_npc_actor_ids(state):
            from towr.domain.pc_npc_normal_help_models import (
                build_npc_normal_help_action,npc_help_weapon_use,npc_normal_help_choice,complete_npc_ranged_help,
            )
            expected=build_npc_normal_help_action(state)
            weapon_use=npc_help_weapon_use(state,actor,expected.help_skill)
            _same(proof.fate_decline,None,'ordinary NPC Help cannot spend or decline PC Fate')
            _same(proof.glorious,None,'ordinary NPC Help cannot invent a Fate proof')
            _test_result(expected.help_test,proof.execution.help_test_result)
            canonical=_expected_help_execution(expected,proof.execution.help_test_result)
            item=None if scene_help else npc_normal_help_choice(state).beneficiary_weapon_item_id
            use=complete_npc_ranged_help(state,expected,canonical)
            updates={}
            if use is not None:
                from towr.domain.pc_npc_ranged_models import npc_ranged_inventory_updates
                updates.update(npc_ranged_inventory_updates(state,actor,use.weapon_state))
            from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_body,npc_champion_after_test
            if is_npc_champion(state,actor):
                injury=npc_champion_after_test(state,actor,critical_for_action(npc_champion_body(state,actor),
                    CombatActionKind.HELP,used_hand=weapon_use_hand(weapon_use)))
                from towr.domain.pc_actor_models import pc_actor_npc_update
                from towr.domain.pc_morr_body_models import MorrPhysicalView
                updates.update(pc_actor_npc_update(MorrPhysicalView(state,updates),actor,injury=injury))
        else:
            from towr.domain.pc_help_models import pc_help_weapon_use,pc_help_beneficiary_weapon,pc_selected_help_policy
            from towr.domain.pc_ranged_models import complete_pc_ranged_help
            expected=build_pc_help_action(state)
            weapon_use=pc_help_weapon_use(state)
            effective,fate=validate_pc_test_fate(state,actor,expected.help_skill,
                expected.help_test,proof.execution.help_test_result,proof.fate_decline,proof.glorious)
            canonical=_expected_help_execution(replace(expected,help_test=effective),proof.execution.help_test_result)
            item=None if scene_help else pc_help_beneficiary_weapon(state,pc_selected_help_policy(state))
            use=complete_pc_ranged_help(state,expected,replace(expected,help_test=effective),canonical)
            injury=pc_after_test(state,actor,critical_for_action(state.participant(actor),CombatActionKind.HELP,
                used_hand=weapon_use_hand(weapon_use)))
            updates=dict(party=_party_update(state,actor,injury=injury,fate=fate,
                **({} if use is None else {'ranged':use.weapon_state})))
        _same(proof.request,expected,'Help changed its current actor/ally/Test/action source')
        _same(proof.weapon_use,weapon_use,'Help changed its pre-price actual weapon use')
        _same(proof.execution,canonical,'Help execution changed its exact bonus/receipt/clock/Test source')
        _same(proof.beneficiary_weapon_item_id,item,'Help changed the concrete item of its promised Test')
        _same(proof.ranged_use,use,'Shooting Help changed its actual weapon/Test/bonus/Reload cycle')
        application=build_allies_in_arms_application(state,canonical)
        _same(proof.allies_in_arms,application,'Allies in Arms changed its actual completed Help, acquisition or removable target')
        updates=allies_in_arms_updates(state,application,updates)
        return finish(round_state=canonical.round_state,**updates)
    return None

"""Ordinary and granted Attack projection with exact source, Fate and item evidence."""

from dataclasses import replace
from towr.domain._pc_attack_evidence import (
    _canonical_attack, _kernel_impact_updates, _ordinary_resolution,
)
from towr.domain._pc_projection_common import _same
from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
from towr.domain.pc_bestigor_models import pc_bestigor_glorious_source
from towr.domain.pc_blunderbuss_models import pc_blunderbuss_snapshot
from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
from towr.domain.pc_fate_test_models import validate_pc_test_fate
from towr.domain.pc_heavy_wound_models import critical_for_action, critical_for_hand
from towr.domain.pc_help_models import pc_attack_help_applications
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_result_models import (
    PcAttackProof, _ready, build_pc_melee_attack, pc_after_test,
    pc_melee_selected_action, validate_pc_melee_combat_shape,
)
from towr.domain.pc_net_models import spend_pc_npc_net
from towr.domain.pc_npc_help_models import pc_npc_attack_help_applications
from towr.domain.pc_npc_ranged_models import (
    complete_pc_npc_ranged_shot, npc_ranged_inventory_update_enemies,
)
from towr.domain.pc_ranged_models import complete_pc_ranged_shot
from towr.domain.pc_weapon_inventory import replace_pc_member
from towr.domain.pc_weighted_net_models import weighted_net_updates_from_attack
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind


def project_pc_attack_step(state,proof,finish,*,pc_actor,member,selected_attack_intent,immediate_strike,demigryph_strike):
    combat=state.round_state
    if type(proof) in (PcDemigryphStrikeProof,PcImmediateStrikeProof):
        _ready(state)
        immediate=type(proof) is PcImmediateStrikeProof
        selected=immediate_strike if immediate else demigryph_strike
        if selected is None:
            raise ValueError('no actual unconsumed same-action strike is available')
        expected,protection=selected
        from towr.domain.pc_glamourweave_models import strike_glamourweave
        if strike_glamourweave(state,expected,immediate=immediate) is not None:
            raise ValueError("Attack must settle its actual Glamourweave exposure before Tests")
        from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent,weapon_use_hand
        intent=(expected.weapon_intent if immediate else build_pc_explicit_attack_weapon_intent(state,
            expected.actor_id,expected.target_id,expected.id,mount_attack=True))
        _same(proof.weapon_intent,intent,'free strike changed its pre-roll physical weapon intent')
        if immediate:
            from towr.domain.pc_hail_arrow_models import build_hail_arrow_shot,hail_tasks_from_attack
            _same(proof.hail_arrow,build_hail_arrow_shot(state,expected,proof.execution,intent.attack_use),
                'immediate Hail of Doom changed its actual shot, use or zone recipients')
            _same(proof.help_applications,pc_attack_help_applications(state,expected.kernel_request.attack,
                weapon_intent=intent,mount_attack=intent.mount_attack),'free strike Help changed its exact Test/item source')
            _same(proof.npc_help_applications,(() if intent.mount_attack else pc_npc_attack_help_applications(state,expected.kernel_request.attack,
                actor_id=expected.actor_id)),
                'immediate strike NPC Help changed its intended Test source')
        _same(proof.request,expected,'Demigryph strike changed its committed primary source or current target')
        replace(proof)
        _same(proof.protection.source_request,protection,'Demigryph Protection changed its actual equipment/Skill')
        _same(proof.protection.attack,expected.kernel_request.attack,'Demigryph Protection changed its prepared Attack')
        result=proof.resolution
        pc_test=(None if pc_actor is None else expected.kernel_request.attack.attacker_test
            if expected.actor_id==pc_actor else expected.kernel_request.attack.defender_test)
        effective_attack=expected.kernel_request.attack
        if pc_test is None:
            if proof.fate_decline is not None or proof.glorious is not None:
                raise ValueError('Defenceless Protection cannot invent a Demigryph Test/Fate window')
            pc_fate=None if member is None else member.fate
            pc_injury=None if member is None else member.injury
        else:
            actual=(result.attack.attacker_test if expected.actor_id==pc_actor else result.attack.defender_test)
            skill=intent.attack_skill if expected.actor_id==pc_actor else protection.selected_skill
            effective_test,pc_fate=validate_pc_test_fate(state,pc_actor,skill,pc_test,actual,
                proof.fate_decline,proof.glorious)
            effective_attack=replace(effective_attack,
                **({'attacker_test':effective_test} if expected.actor_id==pc_actor else {'defender_test':effective_test}))
            # The mount attacks without using the rider's hand. A PC defending
            # against it still incurs the real hand consequences of that Defence.
            caused=((critical_for_action(member,CombatActionKind.ATTACK,
                used_hand=weapon_use_hand(intent.attack_use)) if immediate and not intent.mount_attack else member.injury)
                if expected.actor_id==pc_actor else critical_for_hand(member,weapon_use_hand(intent.protection_use)))
            pc_injury=pc_after_test(state,pc_actor,caused)
        _canonical_attack(effective_attack,result.attack)
        _ordinary_resolution(expected.kernel_request,result,state=state,action_request=expected)
        if result.request_id!=expected.kernel_request.id:
            raise ValueError('Demigryph result changed its actual K1 source')
        updates=_kernel_impact_updates(state,expected,result,pc_actor,pc_fate,pc_injury,
            mount_attack=not immediate or intent.mount_attack)
        if immediate:
            from towr.domain.pc_magic_weapon_models import magic_weapon_attack_updates
            from towr.domain.pc_armour_bane_models import build_armour_bane_application,armour_bane_attack_updates
            _same(proof.armour_bane,build_armour_bane_application(state,expected,proof.execution,intent.attack_use),
                'immediate Armour Bane changed its actual acquisition/WeaponUse/HIT')
            from towr.domain.pc_detachment_models import DetachmentPermission
            from towr.domain.pc_weapon_area_models import weapon_area_snapshot
            from towr.domain.pc_throwing_inventory_models import throwing_inventory_updates
            detachment = type(proof.request.grant) is DetachmentPermission
            if detachment:
                _same(proof.weapon_area,weapon_area_snapshot(state,expected,proof.execution,intent.attack_use),
                    'Detachment changed its actual weapon area')
                net_updates=weighted_net_updates_from_attack(state,expected,proof.execution,proof.weighted_net_landing)
                updates.update(net_updates)
                updates=throwing_inventory_updates(state,expected,proof.execution,intent.attack_use,proof.throwing_inventory,updates)
            elif proof.weapon_area is not None or proof.throwing_inventory is not None or proof.weighted_net_landing is not None:
                raise ValueError('immediate strike cannot invent a Detachment inventory or area effect')
            updates=magic_weapon_attack_updates(state,expected,proof.execution,intent,proof.magic_weapon,updates)
            updates=armour_bane_attack_updates(state,proof.armour_bane,updates)
            from towr.domain.pc_sundering_models import sundering_attack_updates
            updates=sundering_attack_updates(state,proof,updates)
            _same(proof.nearby_snapshot, pc_blunderbuss_snapshot(state, proof),
                'immediate shot changed its actual nearby impact source')
            from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant, project_stand_and_shoot_weapon
            if type(proof.request.decision) is StandAndShootGrant or detachment and proof.request.grant.skill is Skill.SHOOTING:
                project_stand_and_shoot_weapon(state, proof.request, updates)
            if proof.hail_arrow is not None:
                phase=hail_tasks_from_attack(state,proof)
                if phase is not None:updates['magic_pending']=phase
        return finish(**updates)
    if isinstance(proof,PcAttackProof):
        _ready(state)
        turn = combat.active_turn
        if turn is None or not turn.action_slots or turn.action_slots[-1].closed:
            raise ValueError('PC Attack must consume its unused reserved slot once')
        if (pc_melee_selected_action(state) is not CombatActionKind.ATTACK
                and current_pc_charge(state,combat.active_turn.actor_id) is None):
            raise ValueError('PC Attack cannot replace the selected Recover')
        from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent, weapon_use_hand
        weapon_intent = (selected_attack_intent if selected_attack_intent is not None
            else build_pc_attack_weapon_intent(state))
        _same(proof.weapon_intent,weapon_intent,'Attack changed its pre-price weapon/Protection intent')
        from towr.domain.pc_glamourweave_models import attack_glamourweave,GlamourAttackKind
        if attack_glamourweave(state,weapon_intent,GlamourAttackKind.ORDINARY) is not None:
            raise ValueError("Attack must settle its actual Glamourweave exposure before Tests")
        expected, protection = build_pc_melee_attack(state,weapon_intent=weapon_intent)
        from towr.domain.pc_mount_attack_models import pc_uses_mount_attack,build_pc_mounted_attack_intent
        mount_attack=(build_pc_mounted_attack_intent(state,expected.actor_id,expected.target_id,mount_weapon=weapon_intent.mount_weapon)
            if weapon_intent.mount_attack else None)
        _same(proof.mount_attack,mount_attack,'mounted primary changed its actual pre-roll mount intent')
        traction_attack=weapon_intent.vehicle_animal is not None
        _same(proof.npc_glorious_source, None if traction_attack else pc_bestigor_glorious_source(state, expected.actor_id),
            'Bestigor Glorious changed its actual first-Wound source or next Attack')
        _same(proof.help_applications,pc_attack_help_applications(state,expected.kernel_request.attack,
            mount_attack=mount_attack is not None or traction_attack,weapon_intent=weapon_intent),
            'Attack Help applications changed their exact intended-Test source/prefix')
        _same(proof.npc_help_applications,() if traction_attack else pc_npc_attack_help_applications(state,expected.kernel_request.attack),
            'NPC Help applications changed their exact intended-Test source/prefix')
        _same(proof.request,expected,'PC Attack request differs from the current complete source')
        replace(proof.protection)
        _same(proof.protection.source_request,protection,'PC Protection changed profile or equipment eligibility')
        _same(proof.protection.attack,expected.kernel_request.attack,'PC Protection Attack differs from execution')
        execution = proof.execution
        validate_pc_melee_combat_shape(execution.previous_state)
        validate_pc_melee_combat_shape(execution.state)
        replace(execution)
        _same((execution.request_id,execution.previous_state,execution.actor_id,execution.target_id,execution.slot_index),
            (expected.id,combat,expected.actor_id,expected.target_id,expected.slot_index),'PC Attack receipt is detached')
        result = execution.resolution
        _same(execution.applied_rule_ids,('RULE-COMBAT-004:attack-action-execution',),'Attack action rule trace changed')
        pc_test = (None if pc_actor is None else expected.kernel_request.attack.attacker_test
            if expected.actor_id == pc_actor else expected.kernel_request.attack.defender_test)
        if traction_attack and expected.actor_id==pc_actor:pc_test=None
        if pc_test is None:
            if proof.fate_decline is not None or proof.glorious is not None:
                raise ValueError('Defenceless Protection cannot invent a Test/Fate window')
            pc_fate = None if member is None else member.fate
            effective_attack = expected.kernel_request.attack
        else:
            actual_test = result.attack.attacker_test if expected.actor_id == pc_actor else result.attack.defender_test
            skill = (weapon_intent.attack_skill
                if expected.actor_id == pc_actor else proof.protection.source_request.selected_skill)
            effective_test,pc_fate = validate_pc_test_fate(state,pc_actor,skill,
                pc_test,actual_test,proof.fate_decline,proof.glorious)
            effective_attack = replace(expected.kernel_request.attack,
                **({'attacker_test':effective_test} if expected.actor_id == pc_actor else {'defender_test':effective_test}))
        both_pc=(expected.actor_id in state.source.pc_activation_order
            and expected.target_id in state.source.pc_activation_order)
        defender_fate=None
        if both_pc and expected.kernel_request.attack.defender_test is not None:
            defender_test,defender_fate=validate_pc_test_fate(state,expected.target_id,
                protection.selected_skill,expected.kernel_request.attack.defender_test,
                result.attack.defender_test,proof.defender_fate_decline,proof.defender_glorious)
            effective_attack=replace(effective_attack,defender_test=defender_test)
        elif proof.defender_fate_decline is not None or proof.defender_glorious is not None:
            raise ValueError('only an actual second PC Protection Test has a defender Fate window')
        expected_shot = (complete_pc_ranged_shot(state,expected,
            replace(expected,kernel_request=replace(expected.kernel_request,attack=effective_attack)),execution)
            if mount_attack is None and expected.actor_id==pc_actor and weapon_intent.attack_skill is Skill.SHOOTING else None)
        _same(proof.ranged_shot,expected_shot,'Ranged shot changed its full preparation/instance/cycle/source')
        _same(proof.nearby_snapshot,pc_blunderbuss_snapshot(state,proof),'HIT changed its committed nearby snapshot/source')
        expected_npc_shot = (complete_pc_npc_ranged_shot(state,expected,
            replace(expected,kernel_request=replace(expected.kernel_request,attack=effective_attack)),execution)
            if mount_attack is None and expected.actor_id!=pc_actor and weapon_intent.attack_skill is Skill.SHOOTING else None)
        _same(proof.npc_ranged_shot,expected_npc_shot,'NPC shot changed its full preparation/actor/instance/cycle')
        from towr.domain.pc_weapon_area_models import weapon_area_snapshot
        _same(proof.weapon_area,weapon_area_snapshot(state,expected,execution,weapon_intent.attack_use),
            'area Attack changed its frozen geometry/victims')
        from towr.domain.pc_hail_arrow_models import build_hail_arrow_shot,hail_tasks_from_attack
        _same(proof.hail_arrow,build_hail_arrow_shot(state,expected,execution,weapon_intent.attack_use),
            'Hail of Doom changed its actual arrow or zone victims')
        _canonical_attack(effective_attack,result.attack)
        _ordinary_resolution(expected.kernel_request,result,state=state,action_request=expected)
        if result.request_id != expected.kernel_request.id:
            raise ValueError('PC Attack kernel result changed its source ID')
        from towr.domain.pc_armour_bane_models import build_armour_bane_application,armour_bane_attack_updates
        _same(proof.armour_bane,build_armour_bane_application(state,expected,execution,
            weapon_intent.attack_use if mount_attack is None else None),
            'Armour Bane changed its actual successful Attack, acquisition or effective item sources')
        if pc_test is None:
            pc_injury = None if member is None else member.injury
            if traction_attack and expected.actor_id==pc_actor:
                pc_injury=critical_for_action(member,CombatActionKind.ATTACK)
        else:
            attack_hand=weapon_use_hand(weapon_intent.attack_use)
            caused = (critical_for_action(member,CombatActionKind.ATTACK,
                used_hand=attack_hand)
                if expected.actor_id == pc_actor else critical_for_hand(member,
                    weapon_use_hand(weapon_intent.protection_use)))
            pc_injury = pc_after_test(state,pc_actor,caused)
        updates = _kernel_impact_updates(state,expected,result,pc_actor,pc_fate,pc_injury,
            mount_attack=proof.mount_attack is not None)
        if defender_fate is not None:
            updates['party']=tuple(replace_pc_member(row,fate=defender_fate)
                if row.actor_id==expected.target_id else row for row in updates['party'])
        updates["enemies"] = spend_pc_npc_net(state,updates["enemies"],expected)
        if expected_shot is not None:
            updates["party"] = tuple(replace_pc_member(item,ranged=expected_shot.execution.weapon_state)
                if item.actor_id==pc_actor else item for item in updates["party"])
        if expected_npc_shot is not None:
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            from towr.domain.pc_npc_ranged_models import npc_ranged_inventory_updates
            updates.update(npc_ranged_inventory_updates(MorrPhysicalView(state,updates),
                expected.actor_id,expected_npc_shot.execution.weapon_state))
        net_updates=weighted_net_updates_from_attack(state,expected,execution,proof.weighted_net_landing)
        from towr.domain.pc_throwing_inventory_models import throwing_inventory_updates
        updates=throwing_inventory_updates(state,expected,execution,weapon_intent.attack_use,proof.throwing_inventory,updates)
        from towr.domain.pc_magic_weapon_models import magic_weapon_attack_updates
        updates=magic_weapon_attack_updates(state,expected,execution,weapon_intent,proof.magic_weapon,updates)
        updates=armour_bane_attack_updates(state,proof.armour_bane,updates)
        from towr.domain.pc_sundering_models import sundering_attack_updates
        updates=sundering_attack_updates(state,proof,updates)
        if proof.hail_arrow is not None:
            phase=hail_tasks_from_attack(state,proof)
            if phase is not None:updates['magic_pending']=phase
        return finish(round_state=execution.state,**updates,**net_updates)
    return None

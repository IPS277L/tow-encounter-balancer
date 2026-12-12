"""Ordinary Help and exact applications to upcoming allied Tests."""
from towr.domain.injury_models import injury_is_defeated
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.help_models import (
    HELP_BONUS_RULE_ID, HelpActionExecutionRequest, HelpBonusApplicationRequest,
    HelpBonusApplicationResult, _expected_help_application,
)
from towr.domain.pc_heavy_wound_models import usable_weapon_hand
from towr.domain.pc_melee_models import PcHelpTarget, PcMeleePolicy
from towr.domain.test_models import Skill
from towr.domain.reload_models import ranged_weapon_is_loaded


SCENE_HELP_SKILLS = (Skill.ATHLETICS, Skill.ENDURANCE, Skill.AWARENESS,
    Skill.DEXTERITY, Skill.STEALTH, Skill.WILLPOWER, Skill.RECALL, Skill.LEADERSHIP, Skill.CHARM)


def selected_scene_help(state):
    from towr.domain.pc_action_help_models import selected_action_help
    from towr.domain.pc_aim_help_models import selected_aim_help
    from towr.domain.pc_arcane_observation_help_models import selected_arcane_observation_help
    from towr.domain.pc_casting_help_models import selected_casting_help
    from towr.domain.pc_control_help_models import selected_control_help
    from towr.domain.pc_distract_help_models import selected_distract_help
    from towr.domain.pc_hold_line_help_models import selected_hold_line_help
    from towr.domain.pc_insight_help_models import selected_insight_help
    from towr.domain.pc_medical_help_models import selected_medical_help
    from towr.domain.pc_move_quietly_help_models import selected_move_quietly_help
    from towr.domain.pc_perception_help_models import selected_perception_help
    from towr.domain.pc_reload_help_models import selected_reload_help
    from towr.domain.pc_scrutiny_help_models import selected_scrutiny_help
    from towr.domain.pc_spite_bargain_help_models import selected_spite_bargain_help
    return (selected_casting_help(state) or selected_medical_help(state) or selected_reload_help(state)
        or selected_aim_help(state) or selected_distract_help(state) or selected_scrutiny_help(state)
        or selected_insight_help(state) or selected_perception_help(state) or selected_spite_bargain_help(state)
        or selected_hold_line_help(state) or selected_arcane_observation_help(state)
        or selected_move_quietly_help(state) or selected_control_help(state) or selected_action_help(state))


def build_declared_help_action(state, announcement):
    from towr.domain.pc_action_help_models import PcActionHelp, build_action_help_action
    from towr.domain.pc_aim_help_models import PcAimHelp, build_aim_help_action
    from towr.domain.pc_arcane_observation_help_models import PcArcaneObservationHelp, build_arcane_observation_help_action
    from towr.domain.pc_casting_help_models import PcCastingHelp, build_casting_help_action
    from towr.domain.pc_control_help_models import PcControlHelp, build_control_help_action
    from towr.domain.pc_distract_help_models import PcDistractHelp, build_distract_help_action
    from towr.domain.pc_hold_line_help_models import PcHoldLineHelp, build_hold_line_help_action
    from towr.domain.pc_insight_help_models import PcInsightHelp, build_insight_help_action
    from towr.domain.pc_medical_help_models import PcMedicalHelp, build_medical_help_action
    from towr.domain.pc_move_quietly_help_models import PcMoveQuietlyHelp, build_move_quietly_help_action
    from towr.domain.pc_perception_help_models import build_perception_help_action
    from towr.domain.pc_reload_help_models import PcReloadHelp, build_reload_help_action
    from towr.domain.pc_scrutiny_help_models import PcScrutinyHelp, build_scrutiny_help_action
    from towr.domain.pc_spite_bargain_help_models import PcSpiteBargainHelp, build_spite_bargain_help_action
    if type(announcement) is PcCastingHelp:
        return build_casting_help_action(state, announcement)
    if type(announcement) is PcMedicalHelp:
        return build_medical_help_action(state, announcement)
    if type(announcement) is PcReloadHelp:
        return build_reload_help_action(state, announcement)
    if type(announcement) is PcAimHelp:
        return build_aim_help_action(state, announcement)
    if type(announcement) is PcHoldLineHelp:
        return build_hold_line_help_action(state, announcement)
    if type(announcement[0]) is PcDistractHelp:
        return build_distract_help_action(state, announcement)
    if type(announcement[0]) is PcScrutinyHelp:
        return build_scrutiny_help_action(state, announcement)
    if type(announcement[0]) is PcInsightHelp:
        return build_insight_help_action(state, announcement)
    if type(announcement[0]) is PcSpiteBargainHelp:
        return build_spite_bargain_help_action(state, announcement)
    if type(announcement[0]) is PcArcaneObservationHelp:
        return build_arcane_observation_help_action(state, announcement)
    if type(announcement[0]) is PcMoveQuietlyHelp:
        return build_move_quietly_help_action(state, announcement)
    if type(announcement[0]) is PcControlHelp:
        return build_control_help_action(state, announcement)
    if type(announcement[0]) is PcActionHelp:
        return build_action_help_action(state, announcement)
    return build_perception_help_action(state, announcement)


def validate_scene_help_turns(*groups, opportunity_turns=()):
    turns = list(opportunity_turns)
    turns.extend((row.helper_id, row.round_number) for group in groups for row in group)
    if len(set(turns)) != len(turns):
        raise ValueError('scene Help allows one announcement for a helper in a round')


def scene_help_available(state, helper, recipient, skill, *, allow_broken_recipient=False):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.pc_medical_models import effective_medical_injury
    available = pc_combatant_actor_ids(state)
    if (helper not in available or recipient not in available or recipient in state.round_state.completed_turn_entity_ids
            or not _help_turn_eligible(state, recipient)):
        return False
    helper_conditions = effective_medical_injury(state, helper).conditions
    recipient_conditions = effective_medical_injury(state, recipient).conditions
    if (any(helper_conditions.has(c) for c in (Condition.BROKEN, Condition.DEFENCELESS, Condition.DEAFENED))
            or recipient_conditions.has(Condition.DEFENCELESS)
            or recipient_conditions.has(Condition.BROKEN) and not allow_broken_recipient):
        return False
    from towr.domain.pc_morr_combat_models import validate_morr_help_preparation
    try:
        validate_morr_help_preparation(state, helper, skill, scene_help=True)
    except ValueError:
        return False
    return True


def upcoming_help_turn(state, actor):
    """Project only the clock for a later eligible ally, without executing turns."""
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.turn_models import CombatTurnState
    clock = state.round_state
    turn = clock.active_turn
    if turn is None or actor == turn.actor_id:
        return None
    clock = replace(clock, active_turn=None, completed_turn_entity_ids=(
        *clock.completed_turn_entity_ids,turn.actor_id))
    eligible = clock.next_turn_entity_ids
    while eligible and actor not in eligible:
        clock = replace(clock, completed_turn_entity_ids=(*clock.completed_turn_entity_ids,*eligible))
        eligible = clock.next_turn_entity_ids
    if not eligible:
        return None
    side = clock.participant_for(actor).side
    return MorrPhysicalView(state,{'round_state':replace(clock,active_turn=CombatTurnState(actor,side))})


def build_scene_help_action(state, helper, recipient, skill, beneficiary_skill, beneficiary_test_id):
    from towr.domain.pc_melee_result_models import _pc_test, pc_melee_action_id
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.pc_npc_normal_help_models import npc_help_test
    action = pc_melee_action_id(state, helper)
    if helper in state.source.pc_activation_order:
        test = _pc_test(state, helper, action+':help:test', skill, weapon_use=None, focus_actor_id=recipient)
    else:
        test = npc_help_test(state, helper, action+':help:test', skill, focus_actor_id=recipient)
    return HelpActionExecutionRequest(action+':help:execute', state.round_state, helper,
        effective_medical_injury(state, helper).conditions, recipient, beneficiary_test_id, 1, test,
        skill, beneficiary_skill, different_skill_approved_by_gm=skill is not beneficiary_skill)


def pc_help_beneficiary(state):
    strategy = pc_selected_help_policy(state)
    return None if strategy is None else eligible_pc_help_beneficiary(state, strategy)


def pc_selected_help_policy(state):
    actor = state.round_state.active_turn.actor_id
    if actor not in state.source.pc_activation_order:
        return None
    source = state.source.participant(actor)
    if source.policy is PcMeleePolicy.AUTOMATIC_COMBAT:
        from towr.domain.pc_tactical_models import select_pc_tactic
        return select_pc_tactic(state).help_policy
    return source.help_policy


def help_side_order(state,actor):
    from towr.domain.pc_actor_models import pc_actor_side,pc_combatant_actor_ids
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    ordinary={*state.source.pc_activation_order,*pc_npc_actor_ids(state)}
    return tuple(other for other in pc_combatant_actor_ids(state,pc_actor_side(state,actor)) if other in ordinary)


def _help_turn_eligible(state,actor,*,round_number=None):
    """An actual upcoming turn; physical Protection needs no turn grant."""
    current=state.round_state.round_number
    selected=current if round_number is None else round_number
    if type(selected) is not int or selected<current:
        raise ValueError('Help forecast retains its actual current or future round')
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    row=pc_reinforcement(state,actor)
    if row is not None and (row.departed or selected<row.source.first_turn_round):return False
    if selected==current and (actor not in tuple(row.entity_id for row in state.round_state.participants)
            or actor in state.round_state.excluded_turn_entity_ids):return False
    from towr.domain.pc_miracle_life_models import current_morr_return,returned_body_allows_actions
    returned=current_morr_return(state.history,actor)
    if returned is not None and selected<=returned[0].source.round_state.round_number:return False
    return returned_body_allows_actions(state,actor)


def _help_opponent_order(state,actor,*,round_number=None):
    from towr.domain.pc_actor_models import pc_opponent_ids
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    ordinary={*state.source.pc_activation_order,*pc_npc_actor_ids(state)}
    return tuple(other for other in pc_opponent_ids(state,actor) if other in ordinary
        and _help_turn_eligible(state,other,round_number=round_number))


def _help_beneficiary_snapshot(state,actor):
    if actor in tuple(row.entity_id for row in state.round_state.participants):return None
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if actor not in pc_npc_actor_ids(state):return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return pc_actor_npc_snapshot(state,actor)


def help_recipient_attack(state,actor,*,planned_choice=None):
    """Current attainable Attack and physical item, with no resource mutation."""
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    if actor not in pc_combatant_actor_ids(state):return None
    if not _help_turn_eligible(state,actor):return None
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile,_pc_recover_needed
    from towr.domain.turn_models import CombatActionKind
    injury=effective_medical_injury(state,actor)
    if injury_is_defeated(injury) or any(injury.conditions.has(c) for c in
            (Condition.DEFENCELESS,Condition.BROKEN)):return None
    if actor in state.source.pc_activation_order:
        source=state.source.participant(actor);view=state
        if source.policy is PcMeleePolicy.AUTOMATIC_COMBAT:
            if planned_choice is None:
                from towr.domain.pc_tactical_models import select_pc_tactic
                planned_choice=select_pc_tactic(state,actor)
            if planned_choice.action is not CombatActionKind.ATTACK:return None
            if planned_choice.weapon_item_id is not None or planned_choice.unarmed_attack:
                from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
                view=pc_weapon_inventory_view(state,actor,planned_choice.weapon_item_id)
                if view is None:return None
        elif source.help_policy is not None:return None
        if _pc_recover_needed(view.participant(actor),unarmed_available=source.pc.brawn is not None):return None
        member=view.participant(actor);skill=pc_attack_skill(view,actor)
        if skill is Skill.SHOOTING and (member.ranged is None or not ranged_weapon_is_loaded(member.ranged)):return None
        inventory=member.weapon_inventory
    else:
        if injury.conditions.has(Condition.PRONE):return None
        from towr.domain.pc_medical_tactics import choose_medical_action
        if choose_medical_action(state,actor) is not None:return None
        from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
        weapon=pc_npc_ranged_weapon(state,actor)
        if weapon is not None and not ranged_weapon_is_loaded(weapon):return None
        view=state;skill=pc_selected_npc_attack_profile(state,actor).skill
        inventory=state.enemy(actor).state.weapon_inventory
    return view,skill,None if inventory is None else inventory.active_item_id,planned_choice


def help_recipient_protection(state,actor,incoming,test_id):
    """One actual Protection Test, selected by injury role rather than side."""
    from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile,_pc_test,pc_protection_skill
    incoming_skill=(pc_attack_skill(state,incoming) if incoming in state.source.pc_activation_order else
        pc_selected_npc_attack_profile(state,incoming).skill)
    if actor not in state.source.pc_activation_order:
        from towr.domain.pc_generated_equipment import npc_protection_test
        profile,test=npc_protection_test(state,actor,incoming,test_id,attack_skill=incoming_skill)
        return profile.skill,test
    source=state.source.participant(actor)
    if source.policy is PcMeleePolicy.AUTOMATIC_COMBAT and incoming_skill in (Skill.SHOOTING,Skill.THROWING):
        from towr.domain.pc_generated_ranged_advice import pc_shooting_protection
        return pc_shooting_protection(state,actor,incoming,test_id,attack_skill=incoming_skill)
    if source.policy is PcMeleePolicy.AUTOMATIC_COMBAT and incoming_skill is Skill.BRAWN:
        from towr.domain.pc_generated_ranged_advice import pc_brawn_protection
        return pc_brawn_protection(state,actor,test_id)
    skill=pc_protection_skill(state.participant(actor),incoming_skill,source.close_shooting_protection_skill)
    return skill,_pc_test(state,actor,test_id,skill,oppose_attack=True,incoming_attack_skill=incoming_skill,focus_actor_id=incoming)


def eligible_pc_help_beneficiary(state,strategy,actor=None,*,planned_choice=None):
    from towr.domain.pc_melee_result_models import _pc_recover_needed
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury
    actor=actor or state.round_state.active_turn.actor_id
    if actor not in state.source.pc_activation_order or strategy is None:return None
    beneficiary=strategy.beneficiary_id
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if (beneficiary==actor or beneficiary not in (*state.source.pc_activation_order,*pc_npc_actor_ids(state))
            or pc_actor_side(state,actor) is not pc_actor_side(state,beneficiary)):return None
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    if strategy.skill in (Skill.SHOOTING,Skill.THROWING) and actor_bound_to_chivalric_combat(state,actor):return None
    member=state.participant(actor);body_help=strategy.skill in (Skill.BRAWN,Skill.ENDURANCE,Skill.ATHLETICS)
    if strategy.skill is Skill.BRAWN and state.source.participant(actor).pc.brawn is None:return None
    if (member.injury.dead or any(member.injury.conditions.has(c) for c in (Condition.DEFENCELESS,Condition.DEAFENED))
            or _pc_recover_needed(member,unarmed_available=body_help)
            or not body_help and usable_weapon_hand(member) is None):return None
    from towr.domain.pc_medical_models import effective_medical_injury
    ally=effective_medical_injury(state,beneficiary)
    from towr.domain.pc_allies_in_arms_models import allies_in_arms_choice
    if (injury_is_defeated(ally) or ally.conditions.has(Condition.DEFENCELESS)
            or ally.conditions.has(Condition.DRAINED) and allies_in_arms_choice(state,actor,beneficiary)[0] is None):return None
    if strategy.target is PcHelpTarget.ATTACK:
        order=help_side_order(state,actor)
        if order.index(actor)>=order.index(beneficiary):return None
        if beneficiary in (*state.round_state.completed_turn_entity_ids,*state.round_state.excluded_turn_entity_ids):return None
        selected=help_recipient_attack(state,beneficiary,planned_choice=planned_choice)
        if selected is None or selected[1] is not strategy.skill:return None
        view,skill,item,planned_choice=selected
        if strategy.skill is Skill.SHOOTING:
            from towr.domain.pc_melee_models import PC_RANGED_WEAPONS
            from towr.domain.pc_backup_weapon_models import pc_active_weapon
            if (pc_active_weapon(state,actor) not in PC_RANGED_WEAPONS
                    or member.ranged is None or not ranged_weapon_is_loaded(member.ranged)):return None
            from towr.domain.pc_short_opening_models import pc_has_close_enemy
            from towr.domain.pc_weapon_models import pc_weapon_allows_close_shooting
            if not pc_weapon_allows_close_shooting(pc_active_weapon(state,actor)) and pc_has_close_enemy(state,actor):return None
        elif strategy.skill is Skill.THROWING:
            from towr.domain.pc_melee_models import PC_THROWING_WEAPONS
            from towr.domain.pc_backup_weapon_models import pc_active_weapon
            if pc_active_weapon(state,actor) not in PC_THROWING_WEAPONS:return None
        if strategy.skill in (Skill.SHOOTING,Skill.THROWING) and planned_choice is not None:
            from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
            if not pc_battlefield_attack_available(state,actor,planned_choice.target_id):return None
    else:
        incoming=pc_help_incoming_actor(state,strategy)
        if incoming is None:return None
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        skill,_=help_recipient_protection(state,beneficiary,incoming,pc_melee_action_id(state,incoming)+':protection')
        if skill is not strategy.skill:return None
    return beneficiary


def pc_help_incoming_actor(state,strategy=None):
    """First actual opposing actor intending this recipient."""
    strategy=strategy or pc_selected_help_policy(state)
    if strategy is None:return None
    from towr.domain.pc_actor_models import pc_opponent_ids
    from towr.domain.pc_battlefield_movement_models import _enemies,pc_battlefield_attack_available
    opponents=pc_opponent_ids(state,strategy.beneficiary_id)
    unavailable=(*state.round_state.completed_turn_entity_ids,*state.round_state.excluded_turn_entity_ids)
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
    for incoming in _help_opponent_order(state,strategy.beneficiary_id):
        if incoming not in opponents or incoming in unavailable:continue
        weapon=pc_npc_ranged_weapon(state,incoming)
        if weapon is not None and not ranged_weapon_is_loaded(weapon):continue
        targets=_enemies(state,incoming)
        if not targets:continue
        predicted=next((target for target in targets if state.battlefield is not None
            and pc_battlefield_attack_available(state,incoming,target)),targets[0])
        if predicted==strategy.beneficiary_id:return incoming
    return None


def build_pc_help_action(state):
    announcement = selected_scene_help(state)
    if announcement is not None:
        return build_declared_help_action(state, announcement)
    from towr.domain.pc_melee_result_models import pc_melee_action_id, _pc_test
    from towr.domain.pc_generated_talents import expected_wild_attack
    if expected_wild_attack(state) is not None:
        raise ValueError('selected Wild Attack must pay Staggered before its Melee Help Test')
    beneficiary = pc_help_beneficiary(state)
    if beneficiary is None:
        raise ValueError('the explicit Help strategy cannot select an eligible ally')
    actor = state.round_state.active_turn.actor_id
    strategy = pc_selected_help_policy(state)
    action_id = pc_melee_action_id(state,actor)
    skill = strategy.skill
    from towr.domain.pc_morr_combat_models import validate_morr_help_preparation
    validate_morr_help_preparation(state,actor,skill)
    intended = (pc_melee_action_id(state,beneficiary)+':attack' if strategy.target is PcHelpTarget.ATTACK else
        pc_melee_action_id(state,pc_help_incoming_actor(state))+':protection')
    test=_pc_test(state,actor,action_id+':help:test',skill,weapon_use=pc_help_weapon_use(state),focus_actor_id=beneficiary)
    if skill is Skill.SHOOTING:
        from towr.domain.pc_ranged_models import pc_repeater_attack_modifiers
        test=replace(test,dice_modifiers=(*test.dice_modifiers,*pc_repeater_attack_modifiers(state,actor)))
    return HelpActionExecutionRequest(action_id+':help:execute',state.round_state,actor,
        state.participant(actor).injury.conditions,beneficiary,
        intended,1,test,skill,skill,beneficiary_snapshot=_help_beneficiary_snapshot(state,beneficiary))


def pc_help_weapon_use(state):
    if selected_scene_help(state) is not None:
        return None
    from towr.domain.pc_generated_talents import pending_wild_attack
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use, pc_protection_weapon_use
    from towr.domain.pc_melee_result_models import pc_attack_skill
    actor = state.round_state.active_turn.actor_id
    paid = pending_wild_attack(state)
    if paid is not None:
        return paid.help_weapon_use
    strategy = pc_selected_help_policy(state)
    if strategy is None:
        return None
    if strategy.skill is Skill.DEFENCE:
        return pc_protection_weapon_use(state.participant(actor), strategy.skill)
    if strategy.skill is Skill.BRAWN:
        from towr.domain.weapon_use_models import build_weapon_use
        from towr.domain.pc_weapon_inventory import _usable_pc_grips
        member=state.participant(actor)
        return build_weapon_use(actor,member.weapon_inventory,None,usable_hands=_usable_pc_grips(member))
    return pc_attack_weapon_use(state, actor) if strategy.skill is pc_attack_skill(state, actor) else None


def build_pc_attack_help(state, test):
    from towr.domain.pc_melee_result_models import pc_attack_skill
    actor=state.round_state.active_turn.actor_id
    return build_pc_test_help(state,actor,pc_attack_skill(state,actor),test)


def apply_skill_help(state, actor, skill, test, *, drained):
    scene = state.source.battlefield
    if scene is None or not (scene.distract_help or scene.scrutiny_help or scene.insight_help
            or scene.perception_help or scene.spite_bargain_help or scene.hold_line_help
            or scene.arcane_observation_help or scene.move_quietly_help or scene.control_help):
        return test
    return build_pc_test_help(state,actor,skill,test,drained=drained)[0]


def build_pc_test_help(state, actor, skill, test, *, drained=None):
    """Retain every exact intended-Test application, including zero/capped dice."""
    from towr.domain.pc_melee_result_models import PcHelpProof
    applications = []
    for proof in state.history:
        if not isinstance(proof,PcHelpProof):
            continue
        execution = proof.execution
        if (execution.bonus.beneficiary_id != actor or execution.bonus.beneficiary_test_id != test.id
                or execution.bonus.beneficiary_skill is not skill):
            continue
        if proof.beneficiary_weapon_item_id is not None:
            from towr.domain.pc_backup_weapon_models import pc_active_weapon_item_id
            actual=(pc_active_weapon_item_id(state,actor) if actor in state.source.pc_activation_order else
                state.enemy(actor).state.weapon_inventory.active_item_id)
            if proof.beneficiary_weapon_item_id!=actual:
                continue
        request = HelpBonusApplicationRequest(test.id+':apply:'+execution.request_id,
            execution,actor,skill,test)
        updated,modifier = _expected_help_application(request)
        application = HelpBonusApplicationResult(request.id,request.rule_id,request,updated,
            modifier,(request.rule_id,execution.rule_id))
        applications.append(application)
        test = updated
    if drained is None:
        from towr.domain.pc_generated_talents import actor_conditions
        drained = actor_conditions(state,actor).has(Condition.DRAINED)
    if drained:
        test = replace(test,dice_modifiers=tuple(modifier for modifier in test.dice_modifiers
            if modifier.amount <= 0))
    return test,tuple(applications)


def pc_attack_help_applications(state, attack, *, mount_attack=False,weapon_intent=None):
    """Exact ordinary Help chains on both sides of this Attack, before Fate."""
    if weapon_intent is None:
        from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
        weapon_intent=build_pc_attack_weapon_intent(state)
    active=weapon_intent.actor_id
    pc_attacks=active in state.source.pc_activation_order
    pc_actor=active if pc_attacks else weapon_intent.target_id
    npc_actor=weapon_intent.target_id if pc_attacks else active
    from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile
    pairs=[]
    if pc_attacks and not mount_attack:
        pairs.append((pc_actor,weapon_intent.attack_skill,attack.attacker_test))
    elif not pc_attacks and attack.defender_test is not None:
        pairs.append((pc_actor,weapon_intent.protection_skill,attack.defender_test))
    if pc_attacks and attack.defender_test is not None:
        pairs.append((npc_actor,weapon_intent.protection_skill,attack.defender_test))
    elif not pc_attacks and not mount_attack:
        pairs.append((npc_actor,weapon_intent.attack_skill,attack.attacker_test))
    applications=[]
    for actor,skill,test in pairs:
        base=replace(test,dice_modifiers=tuple(modifier for modifier in test.dice_modifiers
            if modifier.rule_id!=HELP_BONUS_RULE_ID))
        applications.extend(build_pc_test_help(state,actor,skill,base)[1])
    return tuple(applications)


def pc_help_beneficiary_weapon(state,strategy):
    """Bind automatic Help to the concrete item of its promised future Test."""
    if strategy is None:
        return None
    target=strategy.beneficiary_id
    from towr.domain.pc_magic_weapon_models import actor_inventory
    inventory=actor_inventory(state,target)
    if inventory is None or strategy.skill in (Skill.ATHLETICS,Skill.ENDURANCE):return None
    if strategy.target is PcHelpTarget.ATTACK:
        selected=help_recipient_attack(state,target)
        if selected is not None:return selected[2]
    return inventory.active_item_id

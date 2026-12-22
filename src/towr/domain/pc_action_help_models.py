"""Ordinary Help for existing paid music, dispelling and condition removal."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.pc_help_models import (
    SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available, upcoming_help_turn,
)
from towr.domain.test_models import Skill, TestRequest
from towr.domain.turn_models import ActionSlotGrant

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


class AssistedAction(str, Enum):
    MUSIC = 'music'
    DISPEL = 'dispel'
    BROKEN = 'broken'
    BROKEN_RALLY = 'broken_rally'
    BLINDED = 'blinded'
    DEAFENED = 'deafened'
    DRAINED = 'drained'
    REFOCUS = 'refocus'
    EXTINGUISH = 'extinguish'
    NET_RELEASE = 'net_release'
    BRIARROOT_RELEASE = 'briarroot_release'


_CONDITION_RECOVER_ACTIONS = {
    (Condition.BROKEN, Skill.WILLPOWER): AssistedAction.BROKEN,
    (Condition.BROKEN, Skill.LEADERSHIP): AssistedAction.BROKEN_RALLY,
    (Condition.BLINDED, Skill.AWARENESS): AssistedAction.BLINDED,
    (Condition.DEAFENED, Skill.AWARENESS): AssistedAction.DEAFENED,
    (Condition.DRAINED, Skill.ENDURANCE): AssistedAction.DRAINED,
    (Condition.DISTRACTED, Skill.WILLPOWER): AssistedAction.REFOCUS,
}

RECOVER_HELP_SKILLS = {
    **{action: skill for (_, skill), action in _CONDITION_RECOVER_ACTIONS.items()},
    AssistedAction.REFOCUS: Skill.WILLPOWER,
    AssistedAction.EXTINGUISH: Skill.ATHLETICS,
    AssistedAction.NET_RELEASE: Skill.BRAWN,
    AssistedAction.BRIARROOT_RELEASE: Skill.BRAWN,
}


def apply_condition_recover_help(state, actor, condition, skill, test):
    return apply_action_help(state,actor,_CONDITION_RECOVER_ACTIONS[condition,skill],skill,test)


@dataclass(frozen=True, slots=True)
class PcActionHelp:
    helper_id: str
    recipient_id: str
    round_number: int
    skill: Skill
    action: AssistedAction
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id,self.recipient_id,self.gm_confirmation_id)):
            raise TypeError('action Help requires actors and GM confirmation')
        if self.helper_id == self.recipient_id:
            raise ValueError('action Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('action Help requires a positive round')
        if type(self.skill) is not Skill or self.skill not in (*SCENE_HELP_SKILLS, Skill.BRAWN):
            raise ValueError('action Help requires a supported Skill without weapon use')
        if type(self.action) is not AssistedAction:
            raise TypeError('action Help requires its exact supported action')


def validate_action_help_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcActionHelp for row in rows):
        raise TypeError('action Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def validate_action_help_actors(rows, ids, player_ids, descriptions, fixed_talents, max_rounds, *,
                                music_acoustics, allowed_talents=None, wizard_sources=None, allowed_wizards=()):
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.talent_catalog import TalentId
    required = {
        AssistedAction.MUSIC: (TalentId.BATTLEFIELD_MUSICIAN,),
        AssistedAction.DISPEL: (TalentId.DISPELLER,),
    }
    for row in rows:
        if row.round_number > max_rounds or row.helper_id not in ids or row.recipient_id not in ids:
            raise ValueError('action Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.recipient_id in player_ids):
            raise ValueError('action Help requires an actual ally')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id],row.skill)
        if row.action is AssistedAction.MUSIC and (music_acoustics is None or not music_acoustics.audible_confirmed):
            raise ValueError('music Help requires confirmed music acoustics')
        talents = required.get(row.action)
        if row.action is AssistedAction.DISPEL:
            from towr.domain.pc_dispel_scroll_models import declared_ongoing_scrolls
            sources = wizard_sources or {}
            wizards = (sources.get(row.recipient_id),) if row.recipient_id in sources or row.recipient_id in fixed_talents else allowed_wizards
            if any(declared_ongoing_scrolls(wizard,row.recipient_id,row.round_number) for wizard in wizards):
                continue
        if talents is None:
            continue
        if row.recipient_id in fixed_talents:
            if not any(entry.id in talents for entry in fixed_talents[row.recipient_id]):
                raise ValueError('action Help requires an applicable Talent on the fixed recipient')
        elif allowed_talents is not None and not any(talent in allowed_talents for talent in talents):
            raise ValueError('generated action Help requires an applicable Talent in the permitted pool')


def music_help_test_id(state, actor, item_id):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return f'{pc_melee_action_id(state,actor)}:music:{len(item_id)}:{item_id}:leadership'


def action_help_declared(state, actor, action):
    scene = state.source.battlefield
    return scene is not None and any(row.recipient_id == actor and row.action is action
        and row.round_number == state.round_state.round_number for row in scene.action_help)


def apply_action_help(state, actor, action: AssistedAction, skill: Skill, test: TestRequest, *,
                      target_id: str | None = None) -> TestRequest:
    turn = state.round_state.active_turn
    if (turn is None or turn.actor_id != actor or len(turn.action_slots) != 1
            or turn.action_slots[0].grant is not ActionSlotGrant.STANDARD
            or not action_help_declared(state,actor,action)):
        return test
    if target_id is not None:
        test = replace(test,id=f'{test.id}:target:{len(target_id)}:{target_id}')
    from towr.domain.pc_help_models import build_pc_test_help
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,build_pc_test_help(state,actor,skill,test)[0])


def _music_test(view, actor):
    from towr.domain.pc_musician_tactics import current_music_choice
    from towr.domain.pc_melee_result_models import pc_melee_action_declaration
    from towr.domain.talent_battlefield_musician_models import BATTLEFIELD_MUSICIAN_RULE_ID
    choice = current_music_choice(view)
    if (choice is None or choice.music_pickup
            or pc_melee_action_declaration(view).improvise_approach_id != BATTLEFIELD_MUSICIAN_RULE_ID):
        return None
    return Skill.LEADERSHIP,music_help_test_id(view,actor,choice.music_item_id)


def _dispel_test(view, actor):
    from towr.domain.pc_ongoing_spell_models import (
        DISPELLER_RULE_ID, ongoing_dispel_test_id, selected_ongoing_dispel,
    )
    from towr.domain.pc_melee_result_models import pc_melee_action_declaration
    instance = selected_ongoing_dispel(view)
    if instance is None or pc_melee_action_declaration(view).improvise_approach_id != DISPELLER_RULE_ID:
        return None
    return Skill.WILLPOWER,ongoing_dispel_test_id(view,actor,instance)+':willpower'


def _condition_recover_test(view, actor, action):
    from towr.domain.pc_melee_result_models import pc_melee_action_declaration, pc_melee_action_id
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.turn_models import CombatActionKind, CombatActionSlotRequest
    from towr.rules.turn_resolution import reserve_combat_action_slot
    declaration = pc_melee_action_declaration(view)
    if declaration.kind is not CombatActionKind.RECOVER:
        return None
    from towr.domain.pc_hold_line_models import selected_pc_hold_line
    from towr.domain.pc_broken_battlefield_models import pc_broken_standard_recover_selected
    if not pc_broken_standard_recover_selected(view) and selected_pc_hold_line(view):
        return None
    clock = reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(view,actor)+':help-forecast',
        view.round_state,actor,declaration,ActionSlotGrant.STANDARD)).state
    selected, request = _recover_before_roll(MorrPhysicalView(view,{'round_state':clock}))
    return request if selected is action else None


def _recover_before_roll(state):
    """Find the assisted request along the existing Recover order, without RNG."""
    from towr.domain.pc_condition_recover_models import build_condition_recover
    from towr.domain.pc_extinguish_models import build_pc_extinguish, pc_extinguish_selected
    from towr.domain.pc_distraction_models import build_distract_recovery
    from towr.domain.pc_melee_result_models import (
        pc_melee_briarroot_recovery, pc_melee_briarroot_weapon_recovery, pc_melee_net_recovery,
    )
    from towr.domain.pc_magic_weapon_models import pc_hammer_retrieval_selected
    from towr.domain.pc_scarab_recover_models import selected_scarab_healing
    from towr.domain.pc_briarroot_weapon_models import can_pickup_briarroot_weapon
    from towr.domain.pc_npc_shield_models import build_npc_shield_pickup
    from towr.domain.pc_briarroot_models import build_briarroot_release
    from towr.domain.pc_weighted_net_models import build_weighted_net_release, PcNetRecoverKind

    actor = state.round_state.active_turn.actor_id
    request = build_condition_recover(state)
    if request is not None:
        return _CONDITION_RECOVER_ACTIONS[request.choice.condition,request.choice.test_skill], request
    from towr.domain.pc_summoned_attack_models import pc_wolf_current_body
    if ((pc_wolf_current_body(state,actor) is None and pc_hammer_retrieval_selected(state))
            or selected_scarab_healing(state) is not None):
        return None, None
    if pc_extinguish_selected(state):
        return AssistedAction.EXTINGUISH, build_pc_extinguish(state)
    briarroot = pc_melee_briarroot_recovery(state)
    if briarroot is not None:
        return AssistedAction.BRIARROOT_RELEASE, build_briarroot_release(state,briarroot.id)
    weapon = pc_melee_briarroot_weapon_recovery(state)
    if (actor in state.source.npc_activation_order and weapon is not None
            and can_pickup_briarroot_weapon(state,actor,weapon.weapon_id)):
        return None, None
    request = build_distract_recovery(state)
    if request is not None:
        return AssistedAction.REFOCUS, request
    if build_npc_shield_pickup(state) is None:
        net = pc_melee_net_recovery(state)
        if net is not None and net.kind is PcNetRecoverKind.RELEASE and not net.requires_approach:
            return AssistedAction.NET_RELEASE, build_weighted_net_release(state,net.target_id,net.item_id)
    return None, None


def selected_action_help(state: PcMeleeState) -> tuple[PcActionHelp, Skill, str] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.action_help or turn is None or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    row = next((row for row in scene.action_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number),None)
    if row is None or not scene_help_available(state,row.helper_id,row.recipient_id,row.skill,
            allow_broken_recipient=row.action in _CONDITION_RECOVER_ACTIONS.values()):
        return None
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_bound_object_models import bound_weapon_preparation
    from towr.domain.pc_medical_tactics import expected_medical_intent
    actor = row.recipient_id
    view = upcoming_help_turn(state,actor)
    if (view is None or not _available_body(view,actor) or bound_weapon_preparation(view) is not None
            or expected_medical_intent(view) is not None):
        return None
    if row.action is AssistedAction.MUSIC:
        test = _music_test(view,actor)
    elif row.action is AssistedAction.DISPEL:
        test = _dispel_test(view,actor)
    else:
        from towr.domain.pc_musician_tactics import expected_musician_intent
        if expected_musician_intent(view) is not None:
            return None
        request = _condition_recover_test(view,actor,row.action)
        test = None if request is None else (request.choice.test_skill, request.choice.test.id)
    return None if test is None else (row,*test)


def build_action_help_action(state, selection):
    row, skill, test_id = selection
    return build_scene_help_action(state,row.helper_id,row.recipient_id,row.skill,skill,test_id)

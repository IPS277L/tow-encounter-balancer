"""One declared Help action for an upcoming physical weapon's Reload Test."""
from dataclasses import dataclass, replace

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.reload_models import ReloadableWeaponState
from towr.domain.test_models import Skill
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, weapon_unit_id


@dataclass(frozen=True, slots=True)
class PcReloadHelp:
    helper_id: str
    reloader_id: str
    weapon_source_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.reloader_id, self.weapon_source_id, self.gm_confirmation_id)):
            raise TypeError('Reload Help requires actual actors, a weapon source and GM confirmation')
        if self.helper_id == self.reloader_id:
            raise ValueError('Reload Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Reload Help requires an actual positive round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Reload Help requires a supported Skill without weapon use')


def validate_reload_help_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcReloadHelp for row in rows):
        raise TypeError('Reload Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def validate_reload_help_actors(rows, ids, player_ids, descriptions, max_rounds):
    from towr.domain.pc_distraction_models import distract_skill_profile
    for row in rows:
        if row.helper_id not in ids or row.reloader_id not in ids or row.round_number > max_rounds:
            raise ValueError('Reload Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.reloader_id in player_ids):
            raise ValueError('Reload Help requires actors on the same side')
        if row.helper_id in descriptions:
            distract_skill_profile(descriptions[row.helper_id], row.skill)


def _attainable_reload(state, actor, inventory, item):
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    from towr.domain.pc_tool_models import actor_tools
    if (actor_bound_to_chivalric_combat(state, actor) or len(pc_actor_usable_hands(state, actor)) != 2
            or actor_tools(state, actor).occupied_hands):
        return False
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
        if (state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT
                and inventory.active_item_id != item.id):
            return False
        return pc_weapon_inventory_view(state, actor, item.id, for_reload=True, future_turn=True) is not None
    from towr.domain.pc_npc_weapon_inventory import _plan, _view
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    from towr.domain.weapon_catalog import weapon_profile
    without_shield = _view(state, actor, replace(inventory, shield_hand=None)) if inventory.shield_hand else state
    grips = ((WeaponGrip.BOTH,) if weapon_profile(item.kind).hands is RangedWeaponHands.TWO_HANDED else
        (WeaponGrip.LEFT, WeaponGrip.RIGHT))
    for grip in grips:
        try:
            _plan(without_shield, actor, item, grip, reload=True)
        except ValueError:
            continue
        return True
    return False


def selected_reload_help(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.reload_help or turn is None:
        return None
    row = next((row for row in scene.reload_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number), None)
    if row is None or not scene_help_available(state, row.helper_id, row.reloader_id, row.skill):
        return None
    from towr.domain.pc_actor_models import pc_actor_inventory
    inventory = pc_actor_inventory(state, row.reloader_id)
    if inventory is None:
        return None
    instance = weapon_unit_id(row.reloader_id, row.weapon_source_id, 0)
    item = next((item for item in inventory.items if item.id == instance), None)
    if (item is None or item.location not in (WeaponItemLocation.HELD, WeaponItemLocation.CARRIED)
            or type(item.reload) is not ReloadableWeaponState or item.reload.loaded
            or not _attainable_reload(state, row.reloader_id, inventory, item)):
        return None
    return row


def reload_test_id(state, actor, weapon):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return f'{pc_melee_action_id(state, actor)}:reload:{weapon.reload_cycle_id}:dexterity'


def build_reload_help_action(state, row):
    from towr.domain.pc_actor_models import pc_actor_inventory
    item = pc_actor_inventory(state, row.reloader_id).item(weapon_unit_id(row.reloader_id, row.weapon_source_id, 0))
    return build_scene_help_action(state, row.helper_id, row.reloader_id, row.skill,
        Skill.DEXTERITY, reload_test_id(state, row.reloader_id, item.reload))


def apply_reload_help(state, actor, test, *, drained=None):
    scene = state.source.battlefield
    if scene is None or not scene.reload_help:
        return test
    from towr.domain.pc_help_models import build_pc_test_help
    return build_pc_test_help(state, actor, Skill.DEXTERITY, test, drained=drained)[0]

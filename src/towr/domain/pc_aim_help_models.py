"""One declared Help action for a specific weapon and target of Aim."""
from dataclasses import dataclass, replace

from towr.domain.pc_help_models import SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available
from towr.domain.test_models import Skill
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, weapon_unit_id


@dataclass(frozen=True, slots=True)
class PcAimHelp:
    helper_id: str
    aimer_id: str
    weapon_source_id: str
    target_id: str
    round_number: int
    skill: Skill
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.aimer_id, self.weapon_source_id, self.target_id, self.gm_confirmation_id)):
            raise TypeError('Aim Help requires actual actors, a weapon source and GM confirmation')
        if len({self.helper_id, self.aimer_id, self.target_id}) != 3:
            raise ValueError('Aim Help requires another actor and an opposing target')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Aim Help requires an actual positive round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('Aim Help requires a supported Skill without weapon use')


def validate_aim_help_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcAimHelp for row in rows):
        raise TypeError('Aim Help requires immutable typed GM announcements')
    for row in rows:
        replace(row)


def validate_aim_help_actors(rows, ids, player_ids, descriptions, max_rounds):
    from towr.domain.pc_distraction_models import distract_skill_profile
    for row in rows:
        if row.round_number > max_rounds or any(actor not in ids for actor in (row.helper_id,row.aimer_id,row.target_id)):
            raise ValueError('Aim Help requires actual source actors and round')
        side = row.aimer_id in player_ids
        if (row.helper_id in player_ids) != side or (row.target_id in player_ids) == side:
            raise ValueError('Aim Help requires an ally and an opposing target')
        for actor, skill in ((row.helper_id,row.skill),(row.aimer_id,Skill.AWARENESS)):
            if actor in descriptions:
                distract_skill_profile(descriptions[actor],skill)


def _aim_available(state, actor, target, unit_id):
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_aim_source_models import actor_aim_weapon_use, actor_can_aim
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_npc_aim_models import npc_can_aim
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    from towr.domain.weapon_catalog import weapon_profile
    inventory = pc_actor_inventory(state,actor)
    item = None if inventory is None else next((item for item in inventory.items if item.id == unit_id),None)
    if item is None or item.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):
        return False
    profile = weapon_profile(item.kind)
    if profile.skill not in (Skill.SHOOTING,Skill.THROWING):
        return False
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
        view = pc_weapon_inventory_view(state,actor,item.id,future_turn=True)
        return (view is not None and actor_can_aim(view,actor)
            and actor_aim_weapon_use(view,actor).primary_item_id == unit_id
            and pc_battlefield_attack_available(view,actor,target))
    from towr.domain.pc_npc_weapon_inventory import _plan, _view
    grips = ((WeaponGrip.BOTH,) if profile.hands is RangedWeaponHands.TWO_HANDED else
        (WeaponGrip.LEFT,WeaponGrip.RIGHT))
    for grip in grips:
        try:
            plan = _plan(state,actor,item,grip)
        except ValueError:
            continue
        view = state if plan is None else _view(state,actor,plan.after)
        if (npc_can_aim(view,actor) and actor_aim_weapon_use(view,actor).primary_item_id == unit_id
                and pc_battlefield_attack_available(view,actor,target)):
            return True
    return False


def selected_aim_help(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or not scene.aim_help or turn is None:
        return None
    row = next((row for row in scene.aim_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number),None)
    if row is None or not scene_help_available(state,row.helper_id,row.aimer_id,row.skill):
        return None
    from towr.domain.pc_actor_models import pc_opponent_ids
    if row.target_id not in pc_opponent_ids(state,row.aimer_id):
        return None
    weapon = weapon_unit_id(row.aimer_id,row.weapon_source_id,0)
    return row if _aim_available(state,row.aimer_id,row.target_id,weapon) else None


def aim_test_id(state, actor, target, weapon_id):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return f'{pc_melee_action_id(state,actor)}:aim:{len(weapon_id)}:{weapon_id}:{len(target)}:{target}:awareness'


def build_aim_help_action(state, row):
    weapon = weapon_unit_id(row.aimer_id,row.weapon_source_id,0)
    return build_scene_help_action(state,row.helper_id,row.aimer_id,row.skill,
        Skill.AWARENESS,aim_test_id(state,row.aimer_id,row.target_id,weapon))


def apply_aim_help(state, actor, test, *, drained):
    scene = state.source.battlefield
    if scene is None or not scene.aim_help:
        return test
    from towr.domain.pc_help_models import build_pc_test_help
    return build_pc_test_help(state,actor,Skill.AWARENESS,test,drained=drained)[0]

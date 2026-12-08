"""Short Size preferences on actual opposed Skills (PG1.4 III80)."""
from dataclasses import dataclass
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, has_talent
from towr.domain.test_models import OpposedSide, Skill, TieBreak

SHORT_SIZE_RULE_ID = 'RULE-TALENT-002:short-size'
AGILITY_SKILLS = (Skill.ATHLETICS, Skill.STEALTH)
STRENGTH_SKILLS = (Skill.BRAWN, Skill.TOIL)


@dataclass(frozen=True, slots=True)
class ShortSizePassage:
    first_zone: int
    second_zone: int

    def __post_init__(self):
        if (type(self.first_zone) is not int or type(self.second_zone) is not int
                or self.second_zone != self.first_zone + 1):
            raise ValueError('Short Size passage requires adjacent ground indices in ascending order')


@dataclass(frozen=True, slots=True)
class ShortSizeHidingSpot:
    id: str
    zone: int
    larger_observer_id: str

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.id, self.larger_observer_id))
                or type(self.zone) is not int):
            raise ValueError('Short Size hiding requires a confirmed spot, zone and larger observer')


@dataclass(frozen=True, slots=True)
class ShortSizeHidingPermission:
    actor_id: str
    talent: AcquiredTalent
    spot: ShortSizeHidingSpot

    def __post_init__(self):
        if (type(self.actor_id) is not str or not self.actor_id.strip()
                or type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.SHORT_SIZE
                or type(self.spot) is not ShortSizeHidingSpot
                or self.actor_id == self.spot.larger_observer_id):
            raise ValueError('Short Size hiding retains its actual acquisition, actor and larger observer')

    @property
    def position_id(self):
        return self.spot.id

    @property
    def larger_observer_id(self):
        return self.spot.larger_observer_id


def short_size_path_allowed(state, actor, path, battlefield) -> bool:
    source = state.source.battlefield
    if source is None or not source.short_size_passages or not path:
        return True
    prefix = state.source.facts.zone_id + ':zone:'
    edges = {frozenset((prefix + str(row.first_zone), prefix + str(row.second_zone)))
        for row in source.short_size_passages}
    origin = battlefield.spatial.placement_for(actor).zone_id
    if not any(frozenset(edge) in edges for edge in zip((origin, *path), path)):
        return True
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.talent_actor_models import actor_has_talent
    return (actor_has_talent(state, actor, TalentId.SHORT_SIZE)
        and not pc_is_mounted(state, actor) and pc_companion(state, actor) is None)


def short_size_weapon_burden(inventory, talents) -> bool:
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    from towr.domain.weapon_catalog import weapon_profile
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    if not has_talent(talents, TalentId.SHORT_SIZE):
        return False
    return any(item.location in (WeaponItemLocation.HELD, WeaponItemLocation.CARRIED)
        and (profile := weapon_profile(item.kind)).skill is Skill.MELEE
        and profile.hands is RangedWeaponHands.TWO_HANDED
        for item in inventory.items)


def short_size_tie_preferences(initiator_talents, initiator_skill, opponent_talents,
        opponent_skill, *, enemy_action: bool) -> tuple[TieBreak, ...]:
    preferences = []
    if has_talent(initiator_talents, TalentId.SHORT_SIZE) and initiator_skill in STRENGTH_SKILLS:
        preferences.append(TieBreak(SHORT_SIZE_RULE_ID+':initiator-strength', OpposedSide.OPPONENT))
    if has_talent(opponent_talents, TalentId.SHORT_SIZE):
        if opponent_skill in STRENGTH_SKILLS:
            preferences.append(TieBreak(SHORT_SIZE_RULE_ID+':opponent-strength', OpposedSide.INITIATOR))
        elif enemy_action and opponent_skill in AGILITY_SKILLS:
            preferences.append(TieBreak(SHORT_SIZE_RULE_ID+':opponent-agility', OpposedSide.OPPONENT))
    return tuple(preferences)

"""Complete descriptive sources for Monstrosities (GM1.1 VII92)."""
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_platter_models import PlatterArrivalSource

from towr.domain.resolution_models import (
    MonstrousFlightReactionSpec, MonstrousRegenerationReactionSpec,
    UndeadMonstrosityReactionSpec, UnsteadyReactionSpec,
)
from towr.domain.test_models import Skill, InlineProfile
from towr.domain.attack_models import DamageProfile, ConditionOnHitSpec, ProneBeforeGiveGroundSpec
from towr.domain.condition_models import Condition
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.movement_models import MovementSpeed

MONSTROSITY_RULE_ID = 'RULE-NPC-005'
MONSTROSITY_ATTACK_RULE_ID = MONSTROSITY_RULE_ID + ':attack-series'
MONSTROSITY_PRONE_RULE_ID = MONSTROSITY_RULE_ID + ':natural-prone'
MONSTROSITY_DRAINED_RULE_ID = MONSTROSITY_RULE_ID + ':natural-drained'
BRUTE_NATURAL_ATTACK_RULE_ID = 'RULE-NPC-003:natural-attack'


class MonstrosityReactionKind(str, Enum):
    UNDEAD = 'undead_monstrosity'
    FLIGHT = 'monstrous_flight'
    REGENERATION = 'monstrous_regeneration'
    UNSTEADY = 'unsteady'


@dataclass(frozen=True, slots=True)
class MonstrosityNaturalAttack:
    id: str
    skill: Skill
    damage_modifier: int
    prone_only: bool = False
    untargeted_enemies: bool = False
    prone_on_hit: bool = False
    drained_on_hit: bool = False
    forbids_give_ground: bool = False
    disabled_from_wounds: int | None = None
    swallow_whole: bool = False
    base_dice_modifier: int = 0
    charge_bonus: bool = False
    rough_shove: bool = False

    def __post_init__(self):
        if type(self.id) is not str or not self.id.strip() or self.id.startswith('generated'):
            raise ValueError('natural attack requires a distinct confirmed identifier')
        if type(self.skill) is not Skill or self.skill not in (Skill.MELEE, Skill.BRAWN):
            raise ValueError('natural attack requires Melee or Brawn')
        if type(self.damage_modifier) is not int or type(self.base_dice_modifier) is not int:
            raise TypeError('natural Damage modifier requires an exact integer')
        for value in (self.prone_only,self.untargeted_enemies,self.prone_on_hit,
                self.drained_on_hit,self.forbids_give_ground,self.swallow_whole,self.charge_bonus,self.rough_shove):
            if type(value) is not bool:
                raise TypeError('natural attack traits require exact booleans')
        if self.swallow_whole and (self.skill is not Skill.MELEE or self.damage_modifier != 0
                or self.prone_on_hit or self.drained_on_hit or self.forbids_give_ground):
            raise ValueError('Swallow Whole requires one actual non-Damage Melee impact')
        if self.prone_on_hit and self.drained_on_hit:
            raise ValueError('natural attack supports one declared on-hit trait')
        if self.charge_bonus and (self.skill is not Skill.MELEE or self.swallow_whole):
            raise ValueError('natural charge benefits require a numeric Melee attack')
        if self.rough_shove and (self.skill is not Skill.BRAWN or self.damage_modifier or self.swallow_whole
                or self.prone_on_hit or self.drained_on_hit or self.forbids_give_ground or self.untargeted_enemies):
            raise ValueError('Rough Shove needs its actual non-Damage Brawn attack')
        if self.disabled_from_wounds is not None and (type(self.disabled_from_wounds) is not int
                or self.disabled_from_wounds < 1):
            raise ValueError('natural attack wound threshold requires a positive integer')

    def profile(self, *, strength, weapon_skill, melee, brawn, source_rule_id=MONSTROSITY_ATTACK_RULE_ID):
        dice, threshold = (weapon_skill,melee) if self.skill is Skill.MELEE else (strength,brawn)
        if threshold is None:
            raise ValueError('natural attack requires its actual Skill rating')
        effects = ((ProneBeforeGiveGroundSpec(MONSTROSITY_PRONE_RULE_ID),) if self.prone_on_hit else
            (ConditionOnHitSpec(Condition.DRAINED,MONSTROSITY_DRAINED_RULE_ID),) if self.drained_on_hit else ())
        from towr.domain.attack_models import ConditionImpactSpec
        from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID
        return NpcAttackProfile(self.id,source_rule_id,self.skill,
            InlineProfile(dice+self.base_dice_modifier,threshold,2*dice if self.base_dice_modifier else None),
            None if self.swallow_whole or self.rough_shove else DamageProfile(strength+self.damage_modifier),RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None,
            secondary_effects=effects,gullet_impact=self.swallow_whole,
            condition_impact=ConditionImpactSpec(Condition.PRONE,OGRE_SHOVE_RULE_ID) if self.rough_shove else None)


@dataclass(frozen=True, slots=True)
class MonstrositySource:
    size: int
    reaction: MonstrosityReactionKind
    gm_confirmation_id: str
    natural_attacks: tuple[MonstrosityNaturalAttack, ...] = ()
    speed: MovementSpeed | None = None
    fly: bool = False
    flight_lost_from_wounds: int | None = None
    unwounded_casting_bonus: bool = False
    giant_attacks: bool = False
    terrifying: bool = False

    def __post_init__(self):
        if type(self.size) is not int or self.size < 1:
            raise ValueError('Monstrosity requires a positive confirmed size category')
        if type(self.reaction) is not MonstrosityReactionKind:
            raise TypeError('Monstrosity requires its exact reaction kind')
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise ValueError('Monstrosity requires its actual GM confirmation')
        if type(self.natural_attacks) is not tuple or any(type(row) is not MonstrosityNaturalAttack for row in self.natural_attacks):
            raise TypeError('Monstrosity requires its immutable natural attack sources')
        if len({row.id for row in self.natural_attacks}) != len(self.natural_attacks):
            raise ValueError('natural attack identities must be distinct')
        from dataclasses import replace
        for row in self.natural_attacks:
            replace(row)
        if self.speed is not None and type(self.speed) is not MovementSpeed:
            raise TypeError('Monstrosity speed requires its exact typed profile')
        if any(type(value) is not bool for value in (self.fly,self.unwounded_casting_bonus,self.giant_attacks,self.terrifying)):
            raise TypeError('Monstrosity abilities require exact booleans')
        if self.giant_attacks and (self.reaction is not MonstrosityReactionKind.UNSTEADY or self.natural_attacks):
            raise ValueError('Giant Attack table requires its actual Unsteady profile without an independent natural series')
        if self.flight_lost_from_wounds is not None and (not self.has_flight
                or type(self.flight_lost_from_wounds) is not int or self.flight_lost_from_wounds < 1):
            raise ValueError('flight loss requires actual Fly and a positive wound threshold')

    @property
    def has_flight(self):
        return self.fly or self.reaction is MonstrosityReactionKind.FLIGHT

    def validate_wound_limit(self, limit):
        if limit < self.minimum_wound_limit:
            raise ValueError('Monstrosity wound threshold must precede profile defeat')

    @property
    def minimum_wound_limit(self):
        thresholds = (self.flight_lost_from_wounds, *(row.disabled_from_wounds for row in self.natural_attacks))
        return max((0, *(value for value in thresholds if value is not None))) + 1

    @property
    def reaction_spec(self):
        kind, rule = {
            MonstrosityReactionKind.UNDEAD: (UndeadMonstrosityReactionSpec, 'RULE-NPC-015'),
            MonstrosityReactionKind.FLIGHT: (MonstrousFlightReactionSpec, 'RULE-NPC-012'),
            MonstrosityReactionKind.REGENERATION: (MonstrousRegenerationReactionSpec, 'RULE-NPC-014'),
            MonstrosityReactionKind.UNSTEADY: (UnsteadyReactionSpec, 'RULE-NPC-013'),
        }[self.reaction]
        return kind(rule)


@dataclass(frozen=True, slots=True)
class MonstrosityReactionChoice:
    impact_id: str
    target_id: str | None = None
    arrival_source: 'PlatterArrivalSource | None' = None
    undead_outcome: 'UndeadMonstrosityReactionChoice | None' = None

    def __post_init__(self):
        from towr.domain.resolution_models import UndeadMonstrosityReactionChoice
        if self.undead_outcome is not None and type(self.undead_outcome) is not UndeadMonstrosityReactionChoice:
            raise TypeError('undead outcome requires its typed explicit choice')
        if type(self.impact_id) is not str or not self.impact_id.strip():
            raise ValueError('reaction choice requires an exact impact ID')
        if (self.target_id is None) == (self.arrival_source is None):
            raise ValueError('reaction choice requires one initial target or arrival source')
        if self.target_id is not None and (type(self.target_id) is not str or not self.target_id.strip()):
            raise ValueError('reaction choice requires an exact target ID')
        if self.arrival_source is not None:
            from dataclasses import replace
            from towr.domain.pc_platter_models import PlatterArrivalSource,PlatterArrivalKind
            if type(self.arrival_source) is not PlatterArrivalSource or self.arrival_source.kind not in (
                    PlatterArrivalKind.MIRACLE_REINFORCEMENT,PlatterArrivalKind.DAEMON_RIFT):
                raise ValueError('Monstrosity arrival requires a Miracle or Daemon Rift source')
            replace(self.arrival_source)

    def validate_arrival(self,scene,actor_ids):
        from towr.domain.pc_platter_models import PlatterArrivalKind
        from towr.domain.faith_creature_source_models import FullCreatureSource
        reference=self.arrival_source
        if scene is None:raise ValueError('Monstrosity arrival requires its actual scene')
        reference.validate_scene(scene,actor_ids)
        if reference.kind is PlatterArrivalKind.DAEMON_RIFT:
            sources=tuple(row.npc for row in scene.daemon_rifts if row.caster_id==reference.owner_id)
        else:
            sources=tuple(spec.npc for offer in scene.faith_context.miracle_offers
                if offer.id==reference.source_id and (not offer.actor_ids or reference.owner_id in offer.actor_ids)
                for spec in offer.reinforcements if spec.id==reference.reinforcement_id)
        from towr.domain.pc_mount_models import CombatMount,MONSTROSITY_MOUNTS
        if not sources or any((row.definition.monstrosity if type(row) is FullCreatureSource else row.monstrosity) is None
                and getattr(row,'mount',None) not in MONSTROSITY_MOUNTS for row in sources):
            raise ValueError('reaction arrival requires its confirmed Monstrosity profile')
        if self.undead_outcome is not None and any(getattr(row,'mount',None) is not CombatMount.BONE_DRAGON for row in sources):
            raise ValueError('explicit Undead outcome requires its confirmed Bone Dragon source')

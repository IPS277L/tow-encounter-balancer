"""Complete finite NPC sources for GM Miracle reinforcements, accepted C55.

A combat-loadout catalog entry is not a full creature card. Authored cards
declare every Characteristic and Skill; canonical adapters retain their real
book source. Existing typed attacks/equipment execute the concrete mechanics.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, replace

from towr.domain.talisman_models import TalismanSource, validate_talisman
from towr.domain.potion_models import ConsumableItem
from towr.domain.enchanted_item_models import EnchantedItems, validate_enchanted_items
from towr.domain.armour_models import (
    ArmourLoadout, armour_burden_sources, body_resilience_bonus, helmet_resilience_bonus,
)
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_summon_models import (
    WHITE_WOLF_SOURCE, WhiteWolfAbilities, WhiteWolfProfile, white_wolf_definition,
)
from towr.domain.generated_npc_models import GeneratedNpc, generated_initial_weapon_inventory
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_roster_models import NpcDefinition, NpcParticipantSnapshot, NpcParticipantState
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.tool_inventory_models import (
    ToolItemSource, initial_tool_inventory, validate_tool_equipment_hands,
)
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_inventory_models import (
    WeaponGrip, WeaponItemLocation, WeaponItemSource, carrying_burden_rule_ids,
    initial_weapon_inventory, weapon_unit_id,
)
from towr.domain.wound_expiry_models import _readmit_children


def _id(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True,slots=True)
class CreatureRangedFacts:
    ammunition_supply_confirmed:bool
    has_blackpowder_lore:bool|None
    has_blackpowder_kit:bool|None

    def __post_init__(self):
        if self.ammunition_supply_confirmed is not True:
            raise ValueError('creature Shooting requires actual confirmed ammunition supply')
        for value in (self.has_blackpowder_lore,self.has_blackpowder_kit):
            if value is not None and type(value) is not bool:
                raise TypeError('creature Blackpowder facts require exact booleans or None')


@dataclass(frozen=True, slots=True)
class CreatureCharacteristics:
    weapon_skill: int
    ballistic_skill: int
    strength: int
    toughness: int
    initiative: int
    agility: int
    reason: int
    fellowship: int

    def __post_init__(self):
        for item in fields(self):
            value=getattr(self,item.name)
            if type(value) is not int or value<0:
                raise TypeError('creature Characteristics require exact nonnegative integers')


@dataclass(frozen=True, slots=True)
class CreatureSkills:
    melee: int
    defence: int
    shooting: int
    throwing: int
    brawn: int
    toil: int
    survival: int
    endurance: int
    awareness: int
    dexterity: int
    athletics: int
    stealth: int
    willpower: int
    recall: int
    leadership: int
    charm: int

    def __post_init__(self):
        for item in fields(self):
            value=getattr(self,item.name)
            if type(value) is not int or not 1<=value<=10:
                raise TypeError('creature Skills require every exact rating in 1..10')


_CHARACTERISTIC_FOR_SKILL={
    Skill.MELEE:'weapon_skill',Skill.DEFENCE:'weapon_skill',
    Skill.SHOOTING:'ballistic_skill',Skill.THROWING:'ballistic_skill',
    Skill.BRAWN:'strength',Skill.TOIL:'strength',
    Skill.SURVIVAL:'toughness',Skill.ENDURANCE:'toughness',
    Skill.AWARENESS:'initiative',Skill.DEXTERITY:'initiative',
    Skill.ATHLETICS:'agility',Skill.STEALTH:'agility',
    Skill.WILLPOWER:'reason',Skill.RECALL:'reason',
    Skill.LEADERSHIP:'fellowship',Skill.CHARM:'fellowship',
}


def _wolf_parts():
    printed=WhiteWolfProfile()
    characteristics=CreatureCharacteristics(*(getattr(printed,item.name)
        for item in fields(CreatureCharacteristics)))
    # GM1.1 VII136 expressly prints Default 1. This adapter expands that
    # actual source; authored inputs have no implicit default Skill.
    skills=CreatureSkills(*(printed.skill_rating(Skill(item.name))
        for item in fields(CreatureSkills)))
    return characteristics,skills


@dataclass(frozen=True, slots=True)
class FullCreatureSource:
    gm_confirmation_id: str
    characteristics: CreatureCharacteristics
    skills: CreatureSkills
    speed: MovementSpeed
    definition: NpcDefinition
    weapons: tuple[WeaponItemSource,...]
    armour: ArmourLoadout
    tools: tuple[ToolItemSource,...]
    shield_hand: WeaponGrip|None
    undead: bool
    can_fly: bool
    usable_hands: tuple[WeaponGrip,...]=field(kw_only=True)
    ranged: CreatureRangedFacts|None=field(default=None,kw_only=True)
    white_wolf_abilities: WhiteWolfAbilities|None=field(default=None,kw_only=True)
    talisman: TalismanSource | None = field(default=None, kw_only=True)
    enchanted_items: EnchantedItems = field(default_factory=EnchantedItems,kw_only=True)
    consumables: tuple[ConsumableItem,...] = field(default=(),kw_only=True)

    def __post_init__(self):
        validate_talisman(self.talisman)
        validate_enchanted_items(self.enchanted_items)
        _id(self.gm_confirmation_id,'complete creature GM source')
        for value,kind in ((self.characteristics,CreatureCharacteristics),(self.skills,CreatureSkills),
                (self.definition,NpcDefinition),(self.armour,ArmourLoadout)):
            if type(value) is not kind or not _same(value,replace(value)):
                raise TypeError('creature retains exact complete Characteristics, Skills, combat and armour sources')
        _readmit_children(self.definition)
        from towr.domain.enchanted_item_models import validate_silver_horn_owner
        validate_silver_horn_owner(self.enchanted_items,self.definition.talent_facts,self.characteristics.fellowship,self.skills.leadership)
        from towr.domain.talent_catalog import TalentId
        from towr.domain.talent_models import TalentOwnerFacts,validate_acquired_talents
        requirements={TalentId.HOLD_THE_LINE:'fellowship',TalentId.INTENSE_SCRUTINY:'initiative',
            TalentId.KEEN_EYED:'initiative',TalentId.EXCEPTIONAL_HEARING:'initiative',
            TalentId.INTERCEPTOR:'agility',
            TalentId.STAND_AND_SHOOT:'initiative',TalentId.RIPOSTE:'weapon_skill',
            TalentId.LIGHTNING_REFLEXES:'initiative',TalentId.ACCELERATED_RECOVERY:'toughness'}
        facts=self.definition.talent_facts or TalentOwnerFacts()
        updates={}
        for talent in self.definition.talents:
            name=requirements.get(talent.id)
            if name is None:continue
            actual=getattr(self.characteristics,name)
            declared=getattr(facts,name)
            if declared is not None and declared!=actual:
                raise ValueError('social Talent prerequisites differ from actual creature '+name)
            updates[name]=actual if actual>0 else None
        if any(talent.id is TalentId.QUICK_THROW for talent in self.definition.talents):
            for name in ('weapon_skill', 'ballistic_skill'):
                actual = getattr(self.characteristics, name)
                declared = getattr(facts, name)
                if declared is not None and declared != actual:
                    raise ValueError('Quick Throw prerequisites differ from actual creature ' + name)
                updates[name] = actual if actual > 0 else None
        if updates:validate_acquired_talents(self.definition.talents,replace(facts,**updates))
        perception=self.definition.perception
        if (perception is not None and self.characteristics.initiative<1
                and any(row.test_required for row in perception.opportunities)):
            raise ValueError('creature Awareness requires its actual usable Initiative')
        if self.definition.generated_components is not None:
            raise ValueError('generated creatures retain their actual GeneratedNpc source directly')
        if type(self.speed) is not MovementSpeed:
            raise TypeError('creature Speed requires its actual typed source')
        if type(self.undead) is not bool or type(self.can_fly) is not bool:
            raise TypeError('creature nature/capabilities require exact bool facts')
        if (type(self.usable_hands) is not tuple or len(set(self.usable_hands))!=len(self.usable_hands)
                or any(type(hand) is not WeaponGrip or hand not in (WeaponGrip.LEFT,WeaponGrip.RIGHT)
                    for hand in self.usable_hands)):
            raise TypeError('creature usable hands require distinct explicit anatomical left/right facts')
        if self.characteristics.strength<1 or self.characteristics.toughness<1:
            raise ValueError('a physical creature needs actual positive Strength and Toughness')
        if self.definition.resilience.toughness!=self.characteristics.toughness:
            raise ValueError('creature Resilience cannot replace its actual Toughness')
        for collection,kind in ((self.weapons,WeaponItemSource),(self.tools,ToolItemSource)):
            if type(collection) is not tuple or any(type(row) is not kind for row in collection):
                raise TypeError('creature equipment retains immutable complete physical sources')
            for row in collection:_readmit_children(row)
        from towr.domain.enchanted_item_models import validate_consumable_sources
        validate_consumable_sources(self.consumables, (item.id for item in (*self.weapons,*self.tools)))
        from towr.domain.enchanted_item_models import validate_enchanted_equipment
        validate_enchanted_equipment(self.enchanted_items,self.weapons,barding=self.armour.barding)
        if self.shield_hand is not None and self.shield_hand not in (WeaponGrip.LEFT,WeaponGrip.RIGHT):
            raise TypeError('creature Shield hand is its actual individual WeaponGrip or None')
        if self.shield_hand is not None and type(self.shield_hand) is not WeaponGrip:
            raise TypeError('creature Shield hand cannot use a string alias')
        if (self.armour.shield is None)!=(self.shield_hand is None):
            raise ValueError('creature Shield requires its actual physical equipment and hand')
        from towr.domain.weapon_capability_models import weapon_ranged_requirements
        requirements=weapon_ranged_requirements(tuple(item.kind for item in self.weapons))
        if requirements is None:
            if self.ranged is not None:raise ValueError('creature Shooting facts require an actual Shooting item')
        else:
            if type(self.ranged) is not CreatureRangedFacts or not _same(self.ranged,replace(self.ranged)):
                raise TypeError('creature Shooting inventory requires its complete actual preparation facts')
            for name in ('has_blackpowder_lore','has_blackpowder_kit'):
                if getattr(self.ranged,name) is not (True if requirements.firearm else None):
                    raise ValueError('creature Blackpowder facts must match its actual whole firearm inventory')
            if self.characteristics.ballistic_skill<1:
                raise ValueError('creature Shooting requires its actual usable Ballistic Skill')
            if requirements.exacting and self.characteristics.initiative<1:
                raise ValueError('creature Reload requires its actual usable Initiative')
        equipment_bonus=(body_resilience_bonus(self.armour)+helmet_resilience_bonus(self.armour)
            +int(self.shield_hand is not None)+int(self.armour.barding))
        if self.definition.resilience.bonus<equipment_bonus:
            raise ValueError('creature combat source cannot omit its actual worn armour or Shield benefit')
        if any(attack.hands is not None for attack in self.definition.attacks) and not self.weapons:
            raise ValueError('equipped creature attacks require their actual physical weapon sources')
        for attack in self.definition.attacks:
            self._bind_profile(attack.skill,attack.test_profile)
        for protection in self.definition.protection:
            self._bind_profile(protection.skill,protection.test_profile)
        from towr.domain.pc_npc_ability_models import validate_pc_npc_ability_definition
        validate_pc_npc_ability_definition(self.definition)
        if self.definition.source_rule_id==WHITE_WOLF_SOURCE or self.white_wolf_abilities is not None:
            expected_characteristics,expected_skills=_wolf_parts()
            if (type(self.white_wolf_abilities) is not WhiteWolfAbilities
                    or not _same(self.white_wolf_abilities,WhiteWolfAbilities())
                    or not _same(self.definition,white_wolf_definition())
                    or not _same(self.characteristics,expected_characteristics)
                    or not _same(self.skills,expected_skills) or self.speed is not MovementSpeed.FAST
                    or self.weapons or self.tools or self.armour!=ArmourLoadout() or self.talisman is not None
                    or self.shield_hand is not None or self.undead or self.can_fly or self.usable_hands):
                raise ValueError('White Wolf abilities require its complete canonical GM136 creature source')
        # Admission verifies real finite stacks, hand occupancy and tools
        # without borrowing a summoner's inventory or creating a native frame.
        inventory=self._initial_inventory('creature:source-validation')
        tools=initial_tool_inventory('creature:source-validation',self.tools)
        validate_tool_equipment_hands(tools,inventory)
        occupied=set(() if self.shield_hand is None else (self.shield_hand,))
        for item in inventory.items:
            if item.location is WeaponItemLocation.HELD:
                occupied.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if item.grip is WeaponGrip.BOTH else (item.grip,))
        for tool in tools.items:
            if tool.location is WeaponItemLocation.HELD:occupied.update(tool.occupied_hands)
        if not occupied<=set(self.usable_hands):
            raise ValueError('creature initial held equipment requires its actual declared usable hands')

    def _bind_profile(self,skill,profile):
        if (profile.base_dice!=self.characteristic_for_skill(skill)
                or profile.threshold!=self.skill_rating(skill)
                or profile.maximum_dice!=2*self.characteristic_for_skill(skill)):
            raise ValueError('creature combat profile conflicts with its declared full Characteristics/Skills')

    def characteristic_for_skill(self,skill):
        if type(skill) is not Skill:raise TypeError('creature Test requires its exact Skill')
        return getattr(self.characteristics,_CHARACTERISTIC_FOR_SKILL[skill])

    def skill_rating(self,skill):
        if type(skill) is not Skill:raise TypeError('creature Test requires its exact Skill')
        return getattr(self.skills,skill.value)

    def _initial_inventory(self,actor_id):
        primary=next((row for row in self.weapons if row.initial_location is WeaponItemLocation.HELD),None)
        return initial_weapon_inventory(actor_id,self.weapons,shield_hand=self.shield_hand,
            active_item_id=None if primary is None else weapon_unit_id(actor_id,primary.id,0))

    def initial_snapshot(self,actor_id,side):
        _id(actor_id,'reinforcement actor')
        if type(side) is not CombatSide:raise TypeError('reinforcement needs its actual CombatSide')
        if not _same(self,replace(self)):raise ValueError('creature source changed its canonical full body')
        inventory=self._initial_inventory(actor_id)
        from towr.domain.talent_vow_models import actor_condition_immunities
        conditions=ConditionState(immunities=actor_condition_immunities(self.definition.talents,self.definition))
        if armour_burden_sources(self.armour,self.characteristics.strength) or carrying_burden_rule_ids(
                inventory,self.characteristics.strength,talents=self.definition.talents):
            conditions=conditions.with_condition(Condition.BURDENED)
        champion=self.definition.injury_policy is TargetInjuryPolicy.CHAMPION
        injury=(CharacterInjuryState(conditions=conditions) if champion else
            ProfileInjuryState(0,self.definition.wound_limit,conditions))
        armed=any(row.location is WeaponItemLocation.HELD for row in inventory.items)
        return NpcParticipantSnapshot(self.definition,NpcParticipantState(actor_id,self.definition.id,side,
            injury,tuple(attack.id for attack in self.definition.attacks if armed or attack.hands is None),self.definition.resilience,
            armed,self.shield_hand is not None,weapon_inventory=(inventory if champion or self.weapons or self.tools or self.shield_hand is not None else None),
            tool_inventory=initial_tool_inventory(actor_id,self.tools)))


CreatureSource=GeneratedNpc|FullCreatureSource


def validate_creature_source(source):
    if type(source) not in (GeneratedNpc,FullCreatureSource) or not _same(source,replace(source)):
        raise TypeError('Miracle creature requires its exact complete GeneratedNpc or FullCreatureSource')
    _readmit_children(source)


def initial_creature_snapshot(source,actor_id,side):
    validate_creature_source(source)
    _id(actor_id,'reinforcement actor')
    if type(side) is not CombatSide:raise TypeError('reinforcement needs its actual CombatSide')
    if type(source) is FullCreatureSource:return source.initial_snapshot(actor_id,side)
    snapshot=source.participant(actor_id,side=side)
    inventory=generated_initial_weapon_inventory(source,actor_id)
    conditions=snapshot.state.injury.conditions
    if carrying_burden_rule_ids(inventory,source.strength,talents=source.talents):
        conditions=conditions.with_condition(Condition.BURDENED)
    return replace(snapshot,state=replace(snapshot.state,weapon_inventory=inventory,
        injury=replace(snapshot.state.injury,conditions=conditions)))


def white_wolf_creature_source(gm_confirmation_id):
    characteristics,skills=_wolf_parts()
    return FullCreatureSource(gm_confirmation_id,characteristics,skills,MovementSpeed.FAST,
        white_wolf_definition(),(),ArmourLoadout(),(),None,False,False,usable_hands=(),white_wolf_abilities=WhiteWolfAbilities())

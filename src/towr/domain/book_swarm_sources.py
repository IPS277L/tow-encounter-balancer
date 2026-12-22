"""Book Swarm examples, GM1.1 VII134/160; literal full sources for arrival tests."""
from dataclasses import fields

from towr.domain.armour_models import ArmourLoadout
from towr.domain.attack_models import DamageProfile, ResilienceProfile
from towr.domain.faith_creature_source_models import CreatureCharacteristics, CreatureSkills, FullCreatureSource
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.npc_roster_models import NpcDefinition, NpcProtectionProfile
from towr.domain.ranged_weapon_profiles import RangedWeaponHands, RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.swarm_models import SwarmSource
from towr.domain.test_models import InlineProfile, Skill
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, WeaponItemSource


def _skills(**overrides):
    return CreatureSkills(**({row.name:1 for row in fields(CreatureSkills)} | overrides))


def _source(confirmation, name, page, threshold, characteristics, skills, attacks, weapons, hands):
    rule = f'BOOK-GM-GUIDE:1.1:VII:{page}:{name}'
    swarm = SwarmSource(threshold,confirmation,protection_threshold=3)
    # The book prints Resilience n/a. Retain the actual Toughness for the
    # generic source component; Swarm injury never uses Damage vs Resilience.
    definition = NpcDefinition('book-creature:'+name,rule,TargetInjuryPolicy.MINION,1,
        ResilienceProfile(characteristics.toughness), attacks,
        (NpcProtectionProfile(rule,Skill.ATHLETICS,InlineProfile(characteristics.agility,3)),),
        swarm=swarm)
    return FullCreatureSource(confirmation,characteristics,skills,MovementSpeed.NORMAL,definition,
        weapons,ArmourLoadout(),(),None,False,False,usable_hands=hands)


def rat_swarm_creature_source(confirmation):
    """GM1.1 VII134. The printed Bite 3d includes They're Everywhere's +1d."""
    rule = 'BOOK-GM-GUIDE:1.1:VII:134:rat_swarm'
    skills = _skills(melee=3,survival=3,awareness=3,athletics=2,stealth=3)
    bite = NpcAttackProfile('bite',rule,Skill.MELEE,InlineProfile(2,3),DamageProfile(2),
        RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None)
    return _source(confirmation,'rat_swarm',134,5,CreatureCharacteristics(2,0,2,2,4,4,2,1),
        skills,(bite,),(),())


def snotling_swarm_creature_source(confirmation, *, projectile_count, starts_throwing=False):
    """GM1.1 VII160. The number of available projectiles comes from the scene."""
    if type(projectile_count) is not int or projectile_count < 1:
        raise ValueError('Snotling source requires actual positive finite projectile stock')
    if type(starts_throwing) is not bool:
        raise TypeError('Snotling initial weapon choice must be an exact boolean')
    rule = 'BOOK-GM-GUIDE:1.1:VII:160:snotling_swarm'
    skills = _skills(melee=3,throwing=3,toil=3,dexterity=3,athletics=2,stealth=3)
    melee = NpcAttackProfile(WeaponKind.PLANKS_AND_HAMMERS.value,rule,Skill.MELEE,
        InlineProfile(2,3),DamageProfile(2),RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,
        RangedWeaponHands.ONE_HANDED)
    projectile = NpcAttackProfile(WeaponKind.ASSORTED_PROJECTILES.value,rule,Skill.THROWING,
        InlineProfile(2,3),DamageProfile(3),RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,
        RangedWeaponHands.ONE_HANDED)
    def item(weapon,count,held):
        return WeaponItemSource(weapon.value,weapon,
            WeaponItemLocation.HELD if held else WeaponItemLocation.CARRIED,
            WeaponGrip.RIGHT if held else None,quantity=count)
    weapons = (item(WeaponKind.PLANKS_AND_HAMMERS,1,not starts_throwing),
        item(WeaponKind.ASSORTED_PROJECTILES,projectile_count,starts_throwing))
    return _source(confirmation,'snotling_swarm',160,6,CreatureCharacteristics(2,2,2,2,3,4,1,1),
        skills,(melee,projectile),weapons,(WeaponGrip.LEFT,WeaponGrip.RIGHT))

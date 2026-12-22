"""Complete example Brutes, GM1.1 VII93/148/169/182.

Each card uses the same physical equipment, wound bands and ability sources
as an authored creature. These examples do not select generated encounters.
"""
from dataclasses import fields
from enum import Enum

from towr.domain.armour_models import ArmourLoadout, BodyArmour, ShieldKind
from towr.domain.attack_models import DamageProfile, ResilienceProfile
from towr.domain.brute_wound_models import BruteRegenerationKind, BruteWoundSource
from towr.domain.faith_creature_source_models import (
    CreatureCharacteristics, CreatureSkills, CreatureRangedFacts, FullCreatureSource,
)
from towr.domain.monstrosity_models import BRUTE_NATURAL_ATTACK_RULE_ID, MonstrosityNaturalAttack
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.npc_roster_models import NpcDefinition, NpcProtectionProfile
from towr.domain.ranged_weapon_profiles import RangedWeaponHands, RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import InlineProfile, Skill
from towr.domain.weapon_catalog import WeaponKind, weapon_printed_damage, weapon_profile
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, WeaponItemSource


class TrollVariant(str, Enum):
    NORMAL = 'normal'
    STONE = 'stone'
    RIVER = 'river'


class WightGuardArmament(str, Enum):
    KHOPESH = 'khopesh'
    SCYTHING_HALBERD = 'scything_halberd'


def _skills(default, **overrides):
    values = {row.name: default for row in fields(CreatureSkills)}
    return CreatureSkills(**(values | overrides))


def _creature(gm_confirmation_id, *, name, page, characteristics, skills, bands,
        wound_limit, resilience, weapon, armour, protection, undead=False):
    source_rule_id = f'BOOK-GM-GUIDE:1.1:VII:{page}:{name}'
    printed = weapon_profile(weapon)
    grip = WeaponGrip.BOTH if printed.hands is RangedWeaponHands.TWO_HANDED else WeaponGrip.RIGHT
    shield_hand = WeaponGrip.LEFT if armour.shield is not None else None
    attack = NpcAttackProfile(weapon.value, source_rule_id, Skill.MELEE,
        InlineProfile(characteristics.weapon_skill, skills.melee),
        DamageProfile(weapon_printed_damage(weapon, strength=characteristics.strength,
            two_handed=grip is WeaponGrip.BOTH)), RangedWeaponRange.CLOSE,
        RangedWeaponRange.CLOSE, printed.hands)
    natural = tuple(row.profile(strength=characteristics.strength,
        weapon_skill=characteristics.weapon_skill, melee=skills.melee, brawn=skills.brawn,
        source_rule_id=BRUTE_NATURAL_ATTACK_RULE_ID) for row in bands.natural_attacks)
    defence_profiles = tuple(NpcProtectionProfile(source_rule_id, skill,
        InlineProfile(characteristics.weapon_skill if skill is Skill.DEFENCE else characteristics.agility,
            getattr(skills, skill.value))) for skill in protection)
    definition = NpcDefinition(f'book-creature:{name}', source_rule_id, TargetInjuryPolicy.BRUTE,
        wound_limit, ResilienceProfile(characteristics.toughness, resilience-characteristics.toughness,
            armoured=True), (attack, *natural), defence_profiles, brute_wounds=bands)
    return FullCreatureSource(gm_confirmation_id, characteristics, skills, bands.speed, definition,
        (WeaponItemSource(weapon.value, weapon, WeaponItemLocation.HELD, grip),), armour, (),
        shield_hand, undead, False, usable_hands=(WeaponGrip.LEFT, WeaponGrip.RIGHT))


def troll_creature_source(gm_confirmation_id, *, variant=TrollVariant.NORMAL):
    """GM1.1 VII182: the natural armoured hide includes Stone Troll's +1."""
    if type(variant) is not TrollVariant:
        raise TypeError('Troll requires its exact variant')
    stone = variant is TrollVariant.STONE
    bands = BruteWoundSource(gm_confirmation_id, speed=MovementSpeed.NORMAL,
        regeneration=BruteRegenerationKind.TROLL, fearsome=True, stupidity=True, vomit=True,
        stone_troll=stone, river_troll=variant is TrollVariant.RIVER)
    return _creature(gm_confirmation_id, name=f'troll:{variant.value}', page=182,
        characteristics=CreatureCharacteristics(3, 1, 5, 4, 2, 3, 1, 1),
        skills=_skills(1, melee=4, brawn=4, endurance=4, awareness=2, athletics=3, willpower=2),
        bands=bands, wound_limit=3, resilience=6 if stone else 5, weapon=WeaponKind.LARGE_CLUB,
        armour=ArmourLoadout(), protection=(Skill.ATHLETICS,))


def dragon_ogre_creature_source(gm_confirmation_id):
    """GM1.1 VII148: 2H weapon and independent Raking Claws, no held shield."""
    claws = MonstrosityNaturalAttack('raking_claws', Skill.MELEE, 0,
        untargeted_enemies=True, disabled_from_wounds=2)
    bands = BruteWoundSource(gm_confirmation_id, speed=MovementSpeed.FAST,
        natural_attacks=(claws,), fearsome=True, quickening_storm=True)
    return _creature(gm_confirmation_id, name='dragon_ogre', page=148,
        characteristics=CreatureCharacteristics(4, 2, 5, 5, 2, 4, 3, 3),
        skills=_skills(2, melee=5, brawn=4, endurance=4, athletics=5, willpower=5, leadership=4),
        bands=bands, wound_limit=4, resilience=8, weapon=WeaponKind.HOOKS_BLADES_AND_MACES,
        armour=ArmourLoadout((BodyArmour.LIGHT,), BodyArmour.LIGHT), protection=(Skill.ATHLETICS,))


def skin_wolf_creature_source(gm_confirmation_id):
    """GM1.1 VII187: corrupted animal body, Blood Rage and Warped Form."""
    rule='BOOK-GM-GUIDE:1.1:VII:187:skin_wolf'
    characteristics=CreatureCharacteristics(5,0,4,4,4,4,2,1)
    skills=_skills(1,melee=3,brawn=3,endurance=3,awareness=3,athletics=3,stealth=3,willpower=3)
    attack=MonstrosityNaturalAttack('claws_and_fangs',Skill.MELEE,1)
    bands=BruteWoundSource(gm_confirmation_id,speed=MovementSpeed.FAST,
        natural_attacks=(attack,),regeneration=BruteRegenerationKind.WARPED_FORM)
    profile=attack.profile(strength=4,weapon_skill=5,melee=3,brawn=3,source_rule_id=BRUTE_NATURAL_ATTACK_RULE_ID)
    from towr.domain.npc_support_models import NpcSupportSource
    definition=NpcDefinition('book-creature:skin_wolf',rule,TargetInjuryPolicy.BRUTE,3,
        ResilienceProfile(4,1,armoured=True),(profile,),
        (NpcProtectionProfile(rule,Skill.ATHLETICS,InlineProfile(4,3)),),
        brute_wounds=bands,support=NpcSupportSource(gm_confirmation_id,blood_rage=True))
    return FullCreatureSource(gm_confirmation_id,characteristics,skills,MovementSpeed.FAST,definition,
        (),ArmourLoadout(),(),None,False,False,usable_hands=())


def wight_guard_creature_source(gm_confirmation_id, *, armament=WightGuardArmament.KHOPESH):
    """GM1.1 VII169/93: select one loadout, reduce Resilience without Shield."""
    if type(armament) is not WightGuardArmament:
        raise TypeError('Wight Guard requires its exact armament')
    shield = armament is WightGuardArmament.KHOPESH
    bands = BruteWoundSource(gm_confirmation_id, speed=MovementSpeed.SLOW,
        fearsome=True, undead_warlord=True, sundering_blow=True)
    armour = ArmourLoadout((BodyArmour.LIGHT,), BodyArmour.LIGHT,
        shield=ShieldKind.SHIELD if shield else None)
    return _creature(gm_confirmation_id, name=f'wight_guard:{armament.value}', page=169,
        characteristics=CreatureCharacteristics(3, 3, 4, 4, 2, 2, 2, 2),
        skills=_skills(3, melee=4, defence=4, charm=1), bands=bands, wound_limit=2,
        resilience=6 if shield else 5, weapon=WeaponKind(armament.value), armour=armour,
        protection=(Skill.DEFENCE, Skill.ATHLETICS), undead=True)


def hochland_sharpshooter_creature_source(gm_confirmation_id, *, initially_loaded=True):
    """GM1.1 VII114: distinct rifle, carried Axe, and W1 Aim cancellation."""
    from towr.domain.npc_support_models import NpcSupportSource
    rule = 'BOOK-GM-GUIDE:1.1:VII:114:hochland_sharpshooter'
    characteristics = CreatureCharacteristics(3, 4, 3, 4, 4, 4, 3, 2)
    skills = _skills(3, shooting=5, awareness=4, dexterity=5, stealth=4, willpower=4, athletics=4)
    rifle = NpcAttackProfile('hochland_sharpshooter_rifle', rule, Skill.SHOOTING, InlineProfile(4, 5),
        DamageProfile(6), RangedWeaponRange.MEDIUM, RangedWeaponRange.EXTREME,
        RangedWeaponHands.TWO_HANDED, ignores_armour=True)
    axe = NpcAttackProfile('axe', rule, Skill.MELEE, InlineProfile(3, 3),
        DamageProfile(3), RangedWeaponRange.CLOSE, RangedWeaponRange.CLOSE, RangedWeaponHands.ONE_HANDED)
    definition = NpcDefinition('book-creature:hochland_sharpshooter', rule, TargetInjuryPolicy.BRUTE,
        2, ResilienceProfile(4, 1, armoured=True), (rifle, axe),
        (NpcProtectionProfile(rule, Skill.ATHLETICS, InlineProfile(4, 4)),),
        brute_wounds=BruteWoundSource(gm_confirmation_id, cancel_aim=True),
        support=NpcSupportSource(gm_confirmation_id, rapid_reload=True, snipers_nest=True))
    weapons = (WeaponItemSource('hochland_sharpshooter_rifle', WeaponKind.HOCHLAND_SHARPSHOOTER_RIFLE,
        WeaponItemLocation.HELD, WeaponGrip.BOTH, initially_loaded=initially_loaded),
        WeaponItemSource('axe', WeaponKind.AXE, WeaponItemLocation.CARRIED, None))
    return FullCreatureSource(gm_confirmation_id, characteristics, skills, MovementSpeed.NORMAL,
        definition, weapons, ArmourLoadout((BodyArmour.LIGHT,), BodyArmour.LIGHT), (), None, False, False,
        usable_hands=(WeaponGrip.LEFT, WeaponGrip.RIGHT), ranged=CreatureRangedFacts(True, True, True))

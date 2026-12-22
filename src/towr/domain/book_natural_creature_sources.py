"""Complete natural creature examples, GM1.1 VII136–138,175–176."""
from dataclasses import fields

from towr.domain.armour_models import ArmourLoadout
from towr.domain.attack_models import ResilienceProfile
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.faith_creature_source_models import CreatureCharacteristics,CreatureSkills,FullCreatureSource
from towr.domain.monstrosity_models import MonstrosityNaturalAttack
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_natural_combat_models import NpcNaturalCombatSource,NATURAL_ATTACK_RULE_ID
from towr.domain.npc_roster_models import NpcDefinition,NpcProtectionProfile
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import InlineProfile,Skill


def _skills(**overrides):
    return CreatureSkills(**({row.name:1 for row in fields(CreatureSkills)} | overrides))


def _source(confirmation,name,page,characteristics,skills,attacks,*,speed=MovementSpeed.FAST,
        wound_limit=1,natural_armour=0,bands=None,support=None,enduring_strength=False,fearsome=False,
        crown_of_antlers=False):
    source_rule_id=f'BOOK-GM-GUIDE:1.1:VII:{page}:{name}'
    natural=NpcNaturalCombatSource(confirmation,attacks,speed,natural_armour,
        enduring_strength=enduring_strength,fearsome=fearsome,crown_of_antlers=crown_of_antlers)
    profiles=tuple(row.profile(strength=characteristics.strength,weapon_skill=characteristics.weapon_skill,
        melee=skills.melee,brawn=skills.brawn,source_rule_id=NATURAL_ATTACK_RULE_ID) for row in attacks)
    definition=NpcDefinition('book-creature:'+name,source_rule_id,
        TargetInjuryPolicy.MINION if wound_limit==1 else TargetInjuryPolicy.BRUTE,wound_limit,
        ResilienceProfile(characteristics.toughness,natural_armour),profiles,
        (NpcProtectionProfile(source_rule_id,Skill.ATHLETICS,InlineProfile(characteristics.agility,skills.athletics)),),
        brute_wounds=bands,support=support,natural_combat=natural)
    return FullCreatureSource(confirmation,characteristics,skills,speed,definition,(),ArmourLoadout(),(),None,False,
        bands is not None and bands.fly,usable_hands=())


def giant_wolf_creature_source(confirmation):
    return _source(confirmation,'giant_wolf',136,CreatureCharacteristics(3,0,3,3,3,4,2,1),
        _skills(melee=3,brawn=3,endurance=3,awareness=4,athletics=4,stealth=3,willpower=3),
        (MonstrosityNaturalAttack('clamping_jaws',Skill.MELEE,0,forbids_give_ground=True),))


def giant_spider_creature_source(confirmation):
    return _source(confirmation,'giant_spider',137,CreatureCharacteristics(3,0,3,3,4,4,2,1),
        _skills(melee=3,endurance=3,awareness=3,athletics=3,stealth=3,willpower=3),
        (MonstrosityNaturalAttack('poisonous_fangs',Skill.MELEE,0,drained_on_hit=True),),
        support=NpcSupportSource(confirmation,scitter_scatter=True))


def giant_boar_creature_source(confirmation):
    return _source(confirmation,'giant_boar',137,CreatureCharacteristics(3,0,3,3,4,3,1,1),
        _skills(melee=4,brawn=4,endurance=3,awareness=3,athletics=3,willpower=4),
        (MonstrosityNaturalAttack('goring_tusks',Skill.MELEE,0,charge_bonus=True),),natural_armour=2)


def razorgor_creature_source(confirmation):
    return _source(confirmation,'razorgor',138,CreatureCharacteristics(3,0,5,5,2,3,2,1),
        _skills(melee=4,brawn=4,endurance=3,awareness=3,athletics=3,willpower=3),
        (MonstrosityNaturalAttack('razor_tusks',Skill.MELEE,0,charge_bonus=True),),natural_armour=1,
        wound_limit=3,bands=BruteWoundSource(confirmation,melee_die_per_wound=True),fearsome=True,
        support=NpcSupportSource(confirmation,devour_the_fallen=True))


def bear_creature_source(confirmation):
    return _source(confirmation,'bear',138,CreatureCharacteristics(4,0,5,5,3,3,2,1),
        _skills(melee=3,brawn=4,endurance=4,awareness=3,athletics=3,willpower=4),
        (MonstrosityNaturalAttack('crushing_weight',Skill.MELEE,2,prone_on_hit=True,base_dice_modifier=-1),
            MonstrosityNaturalAttack('sweeping_claws',Skill.MELEE,0)),speed=MovementSpeed.NORMAL,natural_armour=1,
        wound_limit=3,bands=BruteWoundSource(confirmation,drained_from_wounds=1),enduring_strength=True,fearsome=True)


def demigryph_creature_source(confirmation):
    return _source(confirmation,'demigryph',175,CreatureCharacteristics(4,0,5,4,4,4,2,1),
        _skills(melee=4,brawn=4,endurance=3,awareness=3,athletics=3,stealth=2,willpower=4),
        (MonstrosityNaturalAttack('wicked_claws',Skill.MELEE,0),),wound_limit=3,
        bands=BruteWoundSource(confirmation,drained_from_wounds=1),fearsome=True)


def pegasus_creature_source(confirmation):
    return _source(confirmation,'pegasus',176,CreatureCharacteristics(3,0,4,3,4,4,2,1),
        _skills(melee=3,brawn=3,endurance=3,awareness=3,athletics=4,willpower=3),
        (MonstrosityNaturalAttack('hooves',Skill.MELEE,-1),),wound_limit=2,
        bands=BruteWoundSource(confirmation,speed=MovementSpeed.FAST,fly=True,flight_lost_from_wounds=1))


def great_stag_creature_source(confirmation):
    return _source(confirmation,'great_stag',176,CreatureCharacteristics(4,0,5,5,4,5,2,2),
        _skills(melee=3,brawn=3,endurance=3,awareness=4,athletics=4,stealth=3,willpower=3),
        (MonstrosityNaturalAttack('mighty_antlers',Skill.MELEE,1),
            MonstrosityNaturalAttack('trample',Skill.BRAWN,0,prone_only=True)),wound_limit=3,
        bands=BruteWoundSource(confirmation,drained_from_wounds=2),fearsome=True,crown_of_antlers=True)


def fhomhair_murder_aspect_source(confirmation):
    """GM1.1 VII186: true combat aspect; a disguise uses its own confirmed humanoid profile."""
    name='fhomhair_murder_aspect'
    rule='BOOK-GM-GUIDE:1.1:VII:186:'+name
    characteristics=CreatureCharacteristics(5,4,4,4,5,5,3,4)
    skills=CreatureSkills(**({row.name:3 for row in fields(CreatureSkills)} | dict(
        melee=4,endurance=4,athletics=4,willpower=4,charm=4)))
    natural=NpcNaturalCombatSource(confirmation,(MonstrosityNaturalAttack('sapwood_talons',Skill.MELEE,1),),
        natural_armour=1,fearsome=True)
    attack=natural.attacks[0].profile(strength=4,weapon_skill=5,melee=4,brawn=skills.brawn,
        source_rule_id=NATURAL_ATTACK_RULE_ID)
    definition=NpcDefinition('book-creature:'+name,rule,TargetInjuryPolicy.CHAMPION,None,
        ResilienceProfile(4,1),(attack,),(NpcProtectionProfile(rule,Skill.ATHLETICS,InlineProfile(5,4)),),
        natural_combat=natural,support=NpcSupportSource(confirmation,child_of_the_forest=True,dark_spirit=True))
    return FullCreatureSource(confirmation,characteristics,skills,MovementSpeed.NORMAL,definition,(),ArmourLoadout(),(),
        None,False,False,usable_hands=())


def imperial_ogre_creature_source(confirmation, *, pistol=False, initially_loaded=True):
    """GM1.1 VII103,93: choose the actual Greathammer or Ogre Pistol loadout."""
    from towr.domain.armour_models import BodyArmour
    from towr.domain.attack_models import DamageProfile
    from towr.domain.faith_creature_source_models import CreatureRangedFacts
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile
    from towr.domain.ogre_models import OGRE_GREATHAMMER_RULE_ID
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands,RangedWeaponRange
    from towr.domain.weapon_catalog import WeaponKind
    from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource
    if type(pistol) is not bool or type(initially_loaded) is not bool:
        raise TypeError('Ogre loadout needs exact actual weapon and reload choice')
    name='imperial_ogre_'+('pistol' if pistol else 'greathammer')
    rule='BOOK-GM-GUIDE:1.1:VII:103:'+name
    characteristics=CreatureCharacteristics(3,3,5,5,2,3,2,2)
    skills=CreatureSkills(**({row.name:2 for row in fields(CreatureSkills)} | dict(
        melee=4,brawn=4,endurance=4,athletics=3,willpower=3,leadership=3)))
    shove=MonstrosityNaturalAttack('rough_shove',Skill.BRAWN,0,rough_shove=True)
    natural=NpcNaturalCombatSource(confirmation,(shove,),MovementSpeed.FAST,usable_hands=True,fearsome=True)
    bands=BruteWoundSource(confirmation,speed=MovementSpeed.FAST,wounded_speed=MovementSpeed.NORMAL)
    if pistol:
        weapon=WeaponKind.OGRE_PISTOL
        attack=NpcAttackProfile('ogre_pistol',rule,Skill.SHOOTING,InlineProfile(3,2),DamageProfile(5),
            RangedWeaponRange.CLOSE,RangedWeaponRange.MEDIUM,RangedWeaponHands.ONE_HANDED,ignores_armour=True)
        item=WeaponItemSource(weapon.value,weapon,WeaponItemLocation.HELD,WeaponGrip.RIGHT,
            initially_loaded=initially_loaded,gm_fit_confirmed=True)
    else:
        weapon=WeaponKind.GREATHAMMER
        attack=NpcAttackProfile('greathammer',OGRE_GREATHAMMER_RULE_ID,Skill.MELEE,InlineProfile(2,4,6),DamageProfile(8),
            RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,RangedWeaponHands.TWO_HANDED)
        item=WeaponItemSource(weapon.value,weapon,WeaponItemLocation.HELD,WeaponGrip.BOTH)
    definition=NpcDefinition('book-creature:'+name,rule,TargetInjuryPolicy.BRUTE,3,ResilienceProfile(5,1),(
        attack,shove.profile(strength=5,weapon_skill=3,melee=4,brawn=4,source_rule_id=NATURAL_ATTACK_RULE_ID)),
        (NpcProtectionProfile(rule,Skill.ATHLETICS,InlineProfile(3,3)),),brute_wounds=bands,natural_combat=natural)
    return FullCreatureSource(confirmation,characteristics,skills,MovementSpeed.FAST,definition,(item,),
        ArmourLoadout((BodyArmour.LIGHT,),BodyArmour.LIGHT),(),None,False,False,
        usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),ranged=CreatureRangedFacts(True,True,True) if pistol else None)

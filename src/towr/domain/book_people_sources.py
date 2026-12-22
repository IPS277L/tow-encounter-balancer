"""Complete generated components for GM1.1 VII103/105 combat examples."""
from towr.domain.armour_models import ArmourLoadout,BodyArmour
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource


def dwarf_miner_source(confirmation,*,blasting_charge_held=False):
    """The complete Pickaxe and finite charge inventory; combat uses shared rules."""
    if type(blasting_charge_held) is not bool:
        raise TypeError('Miner weapon choice requires its actual initial hands')
    pick=WeaponItemSource('pickaxe',WeaponKind.PICKAXE,
        WeaponItemLocation.CARRIED if blasting_charge_held else WeaponItemLocation.HELD,
        None if blasting_charge_held else WeaponGrip.BOTH)
    charge=WeaponItemSource('blasting-charge',WeaponKind.BLASTING_CHARGE,
        WeaponItemLocation.HELD if blasting_charge_held else WeaponItemLocation.CARRIED,
        WeaponGrip.RIGHT if blasting_charge_held else None)
    return GeneratedNpc(4,3,4,2,3,3,(charge,pick) if blasting_charge_held else (pick,charge),
        ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY),defence=3,initiative=2,awareness=3,
        reason=4,willpower=4,recall=3,dexterity=3,throwing=3,ballistic_skill=3,
        endurance=3,fellowship=2,charm=3,leadership=3,stealth=3,
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF),
        support=NpcSupportSource(confirmation,down_in_the_dark=True,grudges_to_settle=True))


def halfling_thief_source(confirmation,*,throwing_knives_held=False):
    if type(throwing_knives_held) is not bool:
        raise TypeError('Halfling weapon choice requires its actual initial hands')
    dagger=WeaponItemSource('dagger',WeaponKind.DAGGER,WeaponItemLocation.HELD,WeaponGrip.RIGHT)
    knives=WeaponItemSource('throwing-knives',WeaponKind.THROWING_KNIVES,
        WeaponItemLocation.HELD if throwing_knives_held else WeaponItemLocation.CARRIED,
        WeaponGrip.LEFT if throwing_knives_held else None)
    return GeneratedNpc(2,2,2,3,3,3,(knives,dagger) if throwing_knives_held else (dagger,knives),
        ArmourLoadout(),defence=3,initiative=5,awareness=3,reason=3,willpower=3,recall=3,
        dexterity=4,throwing=3,ballistic_skill=4,endurance=3,fellowship=4,charm=4,leadership=3,stealth=5,
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.HALFLING),
        support=NpcSupportSource(confirmation,now_you_see_me=True,thieving_blighter=True))

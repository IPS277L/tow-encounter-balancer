"""Finite real book Endurance sources needed by opposed Prayers.

Combat Protection options are not the complete NPC Skill card. These adapters
retain the canonical combat descriptor and expand only the explicitly printed
Toughness and Default Skill: GM1.1 VII104/144/156. Unknown opaque cards remain
opaque; this is neither a guessed default nor an added Protection option.
"""
from towr.domain.npc_roster_models import NpcDefinition
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.test_models import TestProfile


_ENDURANCE_PROFILES={
    'pc-book-npc:dwarf_brewguard_warhammer':(4,3),  # GM104: T4, Default3.
    'pc-book-npc:bestigor_massive_axe':(4,3),       # GM144: T4, Default3.
    'pc-book-npc:goblin_warrior_spear':(3,2),      # GM156: T3, Default2.
}


def book_prayer_endurance_profile(definition):
    """The exact printed profile, or None for an unexpanded opaque source."""
    if type(definition) is not NpcDefinition:
        raise TypeError('book Prayer Test retains its exact complete NPC definition')
    values=_ENDURANCE_PROFILES.get(definition.id)
    if values is None:return None
    validate_pc_book_npc_definition(definition)
    return TestProfile(*values)


# GM1.1 VII135–138, 145, 175–176, 187. Only these printed cards
# establish both classification and the numeric source for these Skills.
# Each pair retains the printed Characteristic followed by Skill.
_BOOK_BEAST_TESTS = {
    #                             Willpower  Charm  Leadership  Brawn  Athletics  Dexterity
    'horse':                       ((2,3), (1,1), (1,1), (3,4), (4,4), (3,1)),
    'giant_wolf':                  ((2,3), (1,1), (1,1), (3,3), (4,4), (3,1)),
    'white_wolf_clamping_jaws':    ((2,4), (1,1), (1,1), (5,3), (4,4), (4,1)),
    'white_wolf_rending_claws':    ((2,4), (1,1), (1,1), (5,3), (4,4), (4,1)),
    'giant_spider':                ((2,3), (1,1), (1,1), (3,1), (4,3), (4,1)),
    'giant_boar':                  ((1,4), (1,1), (1,1), (3,4), (3,3), (4,1)),
    'razorgor':                    ((2,3), (1,1), (1,1), (5,4), (3,3), (2,1)),
    'bear_sweeping_claws':         ((2,4), (1,1), (1,1), (5,4), (3,3), (3,1)),
    'bear_crushing_weight':        ((2,4), (1,1), (1,1), (5,4), (3,3), (3,1)),
    'chaos_warhound':              ((2,3), (1,1), (1,1), (3,1), (4,3), (3,1)),
    'demigryph':                   ((2,4), (1,1), (1,1), (5,4), (4,3), (4,1)),
    'great_stag':                  ((2,3), (2,1), (2,1), (5,3), (5,4), (4,1)),
    'pegasus_grounded':            ((2,3), (1,1), (1,1), (4,3), (4,4), (4,1)),
    'skin_wolf':                   ((2,3), (1,1), (1,1), (4,3), (4,3), (4,1)),
}


def _book_beast_card(definition):
    if not definition.id.startswith('pc-book-npc:'):
        return None
    profiles = _BOOK_BEAST_TESTS.get(definition.id.removeprefix('pc-book-npc:'))
    if profiles is not None:
        validate_pc_book_npc_definition(definition)
    return profiles


def book_beast_or_monster(definition):
    return _book_beast_card(definition) is not None


def book_beast_distract_profile(definition, skill):
    from towr.domain.distraction_models import DISTRACT_SKILLS
    from towr.domain.test_models import Skill
    supported = (Skill.WILLPOWER,*DISTRACT_SKILLS)
    card = _book_beast_card(definition) if skill in supported else None
    return None if card is None else TestProfile(*card[supported.index(skill)])


# GM1.1 VII98/104. These humanoid cards supply the same actual Skill
# preparation without classifying these actors as beasts or monsters.
_BOOK_SOCIAL_TESTS = {
    #                             Willpower  Charm  Leadership  Brawn  Athletics  Dexterity
    'empire_official_dagger':      ((3,3), (3,3), (3,3), (3,3), (3,3), (3,3)),
    'empire_official_pistol':      ((3,3), (3,3), (3,3), (3,3), (3,3), (3,3)),
    'dwarf_brewguard_warhammer':   ((4,4), (4,3), (4,3), (3,4), (2,3), (2,3)),
    'halfling_thief_dagger':       ((3,3), (4,4), (4,3), (2,3), (3,3), (5,4)),
    'empire_townsfolk':            ((3,3), (3,3), (3,2), (3,2), (3,2), (3,2)),
    'artisan':                     ((3,3), (2,2), (2,2), (3,2), (3,2), (3,4)),
    'footpad':                     ((2,2), (2,2), (2,3), (3,2), (3,3), (3,2)),
    'elf_merchant_jewelled_blade': ((4,3), (4,4), (4,3), (3,3), (4,3), (4,4)),
}


def book_distract_profile(definition, skill):
    from towr.domain.distraction_models import DISTRACT_SKILLS
    from towr.domain.test_models import Skill
    supported = (Skill.WILLPOWER,*DISTRACT_SKILLS)
    if definition.id.startswith('pc-book-npc:') and skill in supported:
        card = _BOOK_SOCIAL_TESTS.get(definition.id.removeprefix('pc-book-npc:'))
        if card is not None:
            validate_pc_book_npc_definition(definition)
            return TestProfile(*card[supported.index(skill)])
    return book_beast_distract_profile(definition,skill)


def book_skulking_profile(definition, skill):
    """GM VII156–157 provides the Skulker's Stealth and Goblin Awareness."""
    from towr.domain.test_models import Skill
    sources={
        'pc-book-npc:footpad':{Skill.STEALTH:(3,3),Skill.AWARENESS:(3,2)},
        'pc-book-npc:empire_townsfolk':{Skill.STEALTH:(3,2),Skill.AWARENESS:(3,2)},
        'pc-book-npc:artisan':{Skill.STEALTH:(3,2),Skill.AWARENESS:(3,2)},
        'pc-book-npc:elf_merchant_jewelled_blade':{Skill.STEALTH:(4,3),Skill.AWARENESS:(4,3)},
        'pc-book-npc:halfling_thief_dagger':{Skill.STEALTH:(3,5),Skill.AWARENESS:(5,3)},
        'pc-book-npc:dwarf_miner_pickaxe':{Skill.STEALTH:(2,3),Skill.AWARENESS:(2,3)},
        'pc-book-npc:nasty_skulker':{Skill.STEALTH:(3,5),Skill.AWARENESS:(4,3)},
        'pc-book-npc:goblin_warrior_spear':{Skill.AWARENESS:(2,2)},
        'pc-book-npc:night_goblin_spear':{Skill.AWARENESS:(3,2)},
        'pc-book-npc:night_goblin_net_spear':{Skill.AWARENESS:(3,2)},
    }
    values=sources.get(definition.id,{}).get(skill)
    if values is None:return None
    validate_pc_book_npc_definition(definition)
    return TestProfile(*values)


def book_theft_weapon_source(scenario, actor, definition):
    """Expand the selected printed dagger loadout when physical theft needs it.

    GM1.1 VII96,97,103 supplies the full Characteristics and Default Skill
    for these cards. The catalogue's unselected alternative weapons are not
    added to the chosen loadout.
    """
    scene = scenario.battlefield
    if scene is None:
        return None
    from towr.domain.pc_thieving_blighter_models import ThievablePhysicalKind
    item_ids = {row.id for row in scene.thievable_items
        if row.physical is not None and row.physical.kind is ThievablePhysicalKind.WEAPON}
    if not item_ids:
        return None
    if not (any(row.owner_id == actor and row.id in item_ids for row in scene.thievable_items)
            or any(row.thief_id == actor and row.item_id in item_ids
                for row in (*scene.thieving_blighter_attempts, *scene.prebattle_pickpockets))
            or any(row.actor_id==actor and row.item_id in item_ids for row in scene.stolen_item_pickups)):
        return None
    cards = {
        'pc-book-npc:halfling_thief_dagger': ((2,4,2,2,5,3,3,4), 3,
            dict(dexterity=4, stealth=5, charm=4)),
        'pc-book-npc:footpad': ((3,2,3,3,3,3,2,2), 2,
            dict(melee=3, athletics=3, stealth=3, leadership=3)),
    }
    card = cards.get(definition.id)
    if card is None:
        return None
    validate_pc_book_npc_definition(definition)
    from dataclasses import fields
    from towr.domain.armour_models import ArmourLoadout
    from towr.domain.faith_creature_source_models import CreatureCharacteristics, CreatureSkills, FullCreatureSource
    from towr.domain.movement_models import MovementSpeed
    from towr.domain.weapon_catalog import WeaponKind
    from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, WeaponItemSource
    characteristics, default, ratings = card
    skills = CreatureSkills(*(ratings.get(field.name, default) for field in fields(CreatureSkills)))
    weapon = WeaponItemSource('weapon', WeaponKind.DAGGER, WeaponItemLocation.HELD, WeaponGrip.LEFT)
    return FullCreatureSource(definition.source_rule_id, CreatureCharacteristics(*characteristics), skills,
        MovementSpeed.NORMAL, definition, (weapon,), ArmourLoadout(), (), None, False, False,
        usable_hands=(WeaponGrip.LEFT, WeaponGrip.RIGHT))

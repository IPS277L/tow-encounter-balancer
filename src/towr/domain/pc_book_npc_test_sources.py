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

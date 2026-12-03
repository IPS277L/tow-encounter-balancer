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

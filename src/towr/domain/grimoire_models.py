"""Physical formal-spell knowledge, PG1.4 VI134/VIII160.

A grimoire source is not a free spell or an implicit held item. The actor
owner must bind its source ID to a real one-handed tool before reading it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_magic_source_models import PcSpellId, NPC_ONLY_SPELLS


@dataclass(frozen=True,slots=True)
class GrimoireSource:
    tool_source_id:str
    spells:tuple[PcSpellId,...]
    own:bool
    literacy_confirmed:bool

    def __post_init__(self):
        from towr.domain.pc_magic_source_models import PcSpellId, NPC_ONLY_SPELLS
        if type(self.tool_source_id) is not str or not self.tool_source_id.strip():
            raise TypeError('grimoire knowledge retains its actual physical tool source ID')
        if (type(self.spells) is not tuple or not self.spells
                or any(type(spell) is not PcSpellId or (spell in NPC_ONLY_SPELLS and spell not in (
                    PcSpellId.THE_SUMMONING,PcSpellId.GATHERING_DARKNESS,PcSpellId.DAEMONIC_VESSEL)) for spell in self.spells)
                or len(set(self.spells))!=len(self.spells)):
            raise ValueError('grimoire retains distinct actually supported formal spells')
        if type(self.own) is not bool or type(self.literacy_confirmed) is not bool:
            raise TypeError('grimoire authorship and actual Literacy require exact facts')


def validate_grimoire_tool(source:GrimoireSource,tools)->None:
    from dataclasses import replace
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
    if type(source) is not GrimoireSource or not _same(source,replace(source)):
        raise TypeError('grimoire retains its exact complete knowledge source')
    if type(tools) is not tuple or any(type(item) is not ToolItemSource for item in tools):
        raise TypeError('grimoire admission requires actual physical tool sources')
    item=next((item for item in tools if item.id==source.tool_source_id),None)
    if item is None or item.kind is not ToolKind.GRIMOIRE:
        raise ValueError('grimoire spells require their actual physical Grimoire tool')
    replace(item)

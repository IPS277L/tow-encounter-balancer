"""Explicit permitted Wizard knowledge and provenance, without NPC ratings."""
from dataclasses import dataclass, fields, replace
from towr.domain.tool_inventory_models import ToolItemSource, ToolKind, initial_tool_inventory

from towr.domain.pc_magic_source_models import PcWizardProfile
from towr.domain.talent_actor_models import wizard_talent_facts
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts, validate_acquired_talents


@dataclass(frozen=True, slots=True)
class GeneratedMagicSource:
    wizard: PcWizardProfile
    talent: AcquiredTalent
    talent_facts: TalentOwnerFacts
    tools: tuple[ToolItemSource, ...] = ()

    def __post_init__(self):
        if type(self.wizard) is not PcWizardProfile:
            raise TypeError('allowed Magic requires complete actual Wizard knowledge')
        replace(self.wizard)
        initial_tool_inventory('allowed-magic',self.tools)
        if any(tool.kind is not ToolKind.GRIMOIRE for tool in self.tools):
            raise ValueError('allowed Magic tools must be actual Grimoire items')
        book_id = self.wizard.arcane_items.book_of_ashur
        if book_id is not None and not any(tool.id == book_id for tool in self.tools):
            raise ValueError('allowed Book of Ashur requires its physical tool source')
        if type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.WIZARD:
            raise TypeError('allowed Magic requires actual Wizard acquisitions')
        replace(self.talent)
        if len(self.talent.acquisitions) != self.wizard.wizard_level:
            raise ValueError('permitted Wizard Level must match actual acquisitions')
        if type(self.talent_facts) is not TalentOwnerFacts:
            raise TypeError('allowed Magic requires explicit acquisition facts')
        replace(self.talent_facts)
        if any(lore.magic and lore.id not in self.wizard.lores for lore in self.talent_facts.lores):
            raise ValueError('allowed Magic knowledge conflicts with acquisition Lore facts')
        for field in fields(TalentOwnerFacts):
            if field.name in ('weapon_skill','ballistic_skill','strength','toughness',
                    'initiative','agility','reason','fellowship') and getattr(self.talent_facts,field.name) is not None:
                raise ValueError('allowed Magic declares knowledge, not prebuilt Characteristic ratings')
        facts=wizard_talent_facts(self.talent_facts,self.wizard)
        validate_acquired_talents((self.talent,),facts)


def matches_magic_source(npc, source: GeneratedMagicSource) -> bool:
    if type(source) is not GeneratedMagicSource:
        raise TypeError('Magic membership requires its complete allowed source')
    replace(source)
    if npc.wizard != source.wizard or any(tool not in npc.tools for tool in source.tools):
        return False
    if tuple(talent for talent in npc.talents if talent.id is TalentId.WIZARD) != (source.talent,):
        return False
    actual=wizard_talent_facts(npc.talent_facts,npc.wizard)
    required=wizard_talent_facts(source.talent_facts,source.wizard)
    for field in fields(TalentOwnerFacts):
        wanted,got=getattr(required,field.name),getattr(actual,field.name)
        if field.name in ('lores','equipment'):
            if any(value not in got for value in wanted):
                return False
        elif type(wanted) is bool:
            if wanted and not got:
                return False
        elif wanted is not None and wanted != got:
            return False
    return True

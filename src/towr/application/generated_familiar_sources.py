"""Complete permitted Familiar acquisitions/physical facts, never NPC ratings."""
from dataclasses import dataclass,fields,replace

from towr.application.generated_magic_sources import GeneratedMagicSource,matches_magic_source
from towr.application.generated_oath_sources import merge_oath_facts
from towr.application.generated_faith_sources import origin_rider_choices
from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_battle_source_models import FamiliarBattleSource,validate_familiar_battle_source
from towr.domain.generated_familiar_models import GENERATED_FAMILIAR_PREFIX
from towr.domain.talent_actor_models import wizard_talent_facts
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent,TalentOwnerFacts
from towr.domain.tool_inventory_models import ToolItemSource


@dataclass(frozen=True,slots=True)
class GeneratedFamiliarSource:
    talent:AcquiredTalent
    talent_facts:TalentOwnerFacts
    familiar:FamiliarBattleSource
    wizard:GeneratedMagicSource|None=None
    tools:tuple[ToolItemSource,...]=()

    def __post_init__(self):
        if type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.FAMILIAR:
            raise TypeError('allowed Familiar requires its actual complete Familiar acquisitions')
        if type(self.talent_facts) is not TalentOwnerFacts:
            raise TypeError('allowed Familiar requires its exact acquisition provenance')
        if type(self.familiar) is not FamiliarBattleSource:
            raise TypeError('allowed Familiar requires its complete current physical source')
        for value in (self.talent,self.talent_facts,self.familiar):
            if not _same(value,replace(value)):
                raise ValueError('allowed Familiar source differs from its canonical complete data')
        if self.familiar.facts.id.startswith(GENERATED_FAMILIAR_PREFIX):
            raise ValueError('allowed Familiar identity is a template, not an already bound actor instance')
        if self.wizard is not None and (type(self.wizard) is not GeneratedMagicSource
                or not _same(self.wizard,replace(self.wizard))):
            raise TypeError('allowed Familiar Wizard prerequisite retains its complete genuine Magic source')
        if type(self.tools) is not tuple or any(type(tool) is not ToolItemSource
                or not _same(tool,replace(tool)) for tool in self.tools):
            raise TypeError('allowed Familiar tools retain exact complete physical items')
        if len({tool.id for tool in self.tools})!=len(self.tools):
            raise ValueError('allowed Familiar cannot duplicate a physical tool')
        for row in fields(TalentOwnerFacts):
            if row.name in ('weapon_skill','ballistic_skill','strength','toughness',
                    'initiative','agility','reason','fellowship') and getattr(self.talent_facts,row.name) is not None:
                raise ValueError('allowed Familiar declares provenance, not prebuilt Characteristic ratings')
        facts=self.talent_facts
        talents=(self.talent,)
        if self.wizard is not None:
            facts=wizard_talent_facts(merge_oath_facts(facts,self.wizard.talent_facts),self.wizard.wizard)
            talents=(self.wizard.talent,self.talent)
            if self.wizard.wizard.grimoire is not None:
                from towr.domain.grimoire_models import validate_grimoire_tool
                validate_grimoire_tool(self.wizard.wizard.grimoire,tuple(dict.fromkeys((*self.tools,*self.wizard.tools))))
        validate_familiar_battle_source(talents,facts,self.familiar)
        from towr.domain.pc_familiar_models import validate_initial_familiar_tools
        validate_initial_familiar_tools(self.familiar,tuple(dict.fromkeys((*self.tools,*(self.wizard.tools if self.wizard is not None else ())))))


def matches_familiar_source(npc,source:GeneratedFamiliarSource)->bool:
    if type(source) is not GeneratedFamiliarSource or not _same(source,replace(source)):
        raise TypeError('Familiar membership retains its exact full permitted source')
    if not _same(npc.familiar,source.familiar):return False
    if tuple(entry for entry in npc.talents if entry.id is TalentId.FAMILIAR)!=(source.talent,):return False
    if any(tool not in npc.tools for tool in source.tools):return False
    if source.wizard is not None and not matches_magic_source(npc,source.wizard):return False
    try:
        if not familiar_rider_choices(source,(npc.rider_kind,),facts=npc.talent_facts,wizard=npc.wizard):return False
    except ValueError:
        return False
    actual=wizard_talent_facts(npc.talent_facts,npc.wizard)
    for row in fields(TalentOwnerFacts):
        required,current=getattr(source.talent_facts,row.name),getattr(actual,row.name)
        if row.name in ('lores','equipment'):
            if any(value not in current for value in required):return False
        elif type(required) is bool:
            if required and not current:return False
        elif required is not None and required!=current:return False
    return True


def familiar_rider_choices(source:GeneratedFamiliarSource|None,choices,*,facts=None,wizard=None):
    """Familiar provenance and its real Wizard source cannot invent ancestry."""
    if source is None:return choices
    if type(source) is not GeneratedFamiliarSource:
        raise TypeError('Familiar rider choice retains its complete permitted source')
    supplied=source.talent_facts if facts is None else merge_oath_facts(source.talent_facts,facts)
    if source.wizard is not None:
        supplied=merge_oath_facts(supplied,source.wizard.talent_facts)
        if wizard is not None and wizard!=source.wizard.wizard:
            raise ValueError('Familiar rider Origin changed its actual bundled Wizard source')
        wizard=source.wizard.wizard
    return origin_rider_choices(wizard_talent_facts(supplied,wizard).origin,choices)

"""Finite source selection for a declared purchased tool on generated actors."""
from itertools import product

from towr.domain.talent_catalog import TalentId


def required_pride_tool_sources(scene,actor):
    if scene is None:return frozenset()
    from towr.domain.tool_inventory_models import tool_item_id
    prefix=f'tool-item:{len(actor)}:{actor}:'
    weapon_prefix=f'weapon-unit:{len(actor)}:{actor}:'
    result=[]
    identifiers=tuple(row.item_id for row in scene.professional_pride_purchases if row.buyer_id==actor)
    identifiers+=tuple(row.physical.unit_id for row in scene.thievable_items
        if row.owner_id==actor and row.physical is not None and row.physical.kind.value=='tool')
    for identifier in identifiers:
        if identifier.startswith(weapon_prefix):continue
        if not identifier.startswith(prefix):
            raise ValueError('Declared equipment needs the actual generated buyer weapon or tool ID')
        size,separator,source_id=identifier[len(prefix):].partition(':')
        if not separator or not size.isdigit() or identifier!=tool_item_id(actor,source_id):
            raise ValueError('Declared equipment needs the exact generated tool identity')
        result.append(source_id)
    return frozenset(result)


def bundle_tools(magic,medical,familiar):
    return tuple(dict.fromkeys(tool for source in (magic,medical,familiar,None if familiar is None else familiar.wizard)
        if source is not None for tool in source.tools))


def bundle_tool_ids(magic,medical,familiar):
    return frozenset(tool.id for tool in bundle_tools(magic,medical,familiar))


def tool_bundle_with_pride(tools, support, kit):
    from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    if support is not None and support.grimoire is not None:
        item=ToolItemSource(support.grimoire.tool_source_id,ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None)
        if any(row.id==item.id for row in tools):return None
        tools=(*tools,item)
    if kit is not None:
        if any(row.id==kit.id for row in tools):return None
        tools=(*tools,kit)
    return tools


def pride_tool_bundles(space,required,*,magic=None,familiar=None,support=None,faith=None,voice=None,scrutiny=None,perception=None,required_support_flags=frozenset(),
        required_spell_items=(),required_rust_armour=frozenset(),required_touched_lore=None):
    """Select only genuine explicit source combinations, not newly invented tools."""
    from towr.application.generated_component_compatibility import compatible_preparation_sources,origin_sources_compatible
    from towr.domain.npc_support_models import npc_support_flag
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    from towr.domain.tool_inventory_models import ToolKind
    from towr.domain.resolution_models import TargetInjuryPolicy
    from towr.application.generated_initial_spell_equipment import initial_spell_equipment_choices
    if not required:return ()
    medical_choices=(None,*tuple(row for row in space.allowed_medical_sources if required.intersection(tool.id for tool in row.tools)))
    magic_choices=(magic,) if magic is not None else (None,*tuple(row for row in space.allowed_magic_sources if required.intersection(tool.id for tool in row.tools)))
    familiar_choices=(familiar,) if familiar is not None else (None,*tuple(row for row in space.allowed_familiar_sources if required.intersection(bundle_tool_ids(None,None,row))))
    support_choices=(support,) if support is not None else (None,*tuple(row for row in space.allowed_support_sources
        if row.grimoire is not None and row.grimoire.tool_source_id in required))
    grooming_choices=(None,*tuple(row for row in space.allowed_grooming_kits if row.id in required))
    result=[]
    for mage,medic,fam,innate,kit in product(magic_choices,medical_choices,familiar_choices,support_choices,grooming_choices):
        actual_magic=mage or (None if fam is None else fam.wizard)
        if innate is not None:
            if any(not npc_support_flag(innate,flag) for flag in required_support_flags):continue
            if innate.spellcasting is not None:
                role=TargetInjuryPolicy.MONSTROSITY if innate.spellcasting is NpcSpellcastingKind.TROLL_HAG else TargetInjuryPolicy.CHAMPION
                if actual_magic is not None or role not in space.injury_policy:continue
        if required_touched_lore is not None and (actual_magic is not None or innate is not None and innate.spellcasting is not None):continue
        if not compatible_preparation_sources(mage,medic,None,faith,fam,voice,scrutiny,perception):continue
        sources=(mage,medic,faith,fam,voice,scrutiny,perception)
        if not any(origin_sources_compatible(origin,*sources) for origin in space.allowed_origins):continue
        if space.allowed_statuses!=(None,) and any(
                (status:=getattr(getattr(source,'talent_facts',None),'status',None)) is not None
                and status not in space.allowed_statuses for source in sources):continue
        tools=tool_bundle_with_pride(bundle_tools(mage,medic,fam),innate,kit)
        if tools is None:continue
        ids=frozenset(tool.id for tool in tools)
        missing=required-ids
        musician=False
        if (missing=={'musicians-gear'} and TalentId.BATTLEFIELD_MUSICIAN in space.allowed_talents
                and not any(tool.kind is ToolKind.MUSICIANS_GEAR for tool in tools)):
            musician=True
        elif missing:
            continue
        if (ids|({'musicians-gear'} if musician else set()))&space.consumable_ids:continue
        if (required_spell_items or required_rust_armour) and not initial_spell_equipment_choices(space,tools,
                required_spell_items,required_rust_armour=required_rust_armour,reserved_ids=space.consumable_ids):continue
        result.append((mage,medic,fam,innate,kit,musician))
    return tuple(result)

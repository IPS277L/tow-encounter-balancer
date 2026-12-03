"""Explicit generated Familiar entitlement bundles in the current JSON1."""
from dataclasses import replace

from towr.adapters._familiar_json import parse_familiar_source,familiar_source_document
from towr.adapters._json_common import build_value
from towr.adapters._talent_json import (_object,_array,parse_acquired_talents,
    acquired_talents_document,parse_talent_owner_facts,talent_owner_facts_document)
from towr.adapters._tool_json import parse_tool_item_sources,tool_item_sources_document
from towr.application.generated_familiar_sources import GeneratedFamiliarSource


def parse_generated_familiar_sources(raw,*,path,error_type):
    from towr.adapters._pc_melee_scenario_json import parse_generated_magic_sources
    result=[]
    for index,item in enumerate(_array(raw,path=path,error_type=error_type)):
        entry=path+'/'+str(index)
        item=_object(item,allowed=('talent','talent_facts','familiar','wizard','tools'),
            required=('talent','talent_facts','familiar'),path=entry,error_type=error_type)
        talent=parse_acquired_talents([item['talent']],path=entry+'/talent',error_type=error_type)[0]
        wizard=item.get('wizard')
        if wizard is not None:
            wizard=parse_generated_magic_sources([wizard],path=entry+'/wizard',error_type=error_type)[0]
        result.append(build_value(error_type,entry,GeneratedFamiliarSource,talent,
            parse_talent_owner_facts(item['talent_facts'],path=entry+'/talent_facts',error_type=error_type),
            parse_familiar_source(item['familiar'],path_prefix=entry+'/familiar',error_type=error_type),wizard,
            parse_tool_item_sources(item.get('tools',[]),path_prefix=entry+'/tools',error_type=error_type)))
    return tuple(result)


def generated_familiar_sources_document(sources):
    from towr.adapters._pc_melee_scenario_json import generated_magic_sources_document
    if type(sources) is not tuple:raise TypeError('allowed Familiar output requires its immutable complete source bank')
    result=[]
    for source in sources:
        if type(source) is not GeneratedFamiliarSource or replace(source)!=source:
            raise TypeError('allowed Familiar output requires its canonical complete entitlement')
        result.append(dict(talent=acquired_talents_document((source.talent,))[0],
            talent_facts=talent_owner_facts_document(source.talent_facts),familiar=familiar_source_document(source.familiar),
            wizard=None if source.wizard is None else generated_magic_sources_document((source.wizard,))[0],
            tools=tool_item_sources_document(source.tools)))
    return result

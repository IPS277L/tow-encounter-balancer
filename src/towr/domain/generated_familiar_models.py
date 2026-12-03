"""Bind one permitted Familiar template to one real generated NPC owner."""
from dataclasses import replace

GENERATED_FAMILIAR_PREFIX='generated-familiar:'


def bound_generated_familiar(npc,actor_id):
    if type(actor_id) is not str or not actor_id.strip():
        raise TypeError('generated Familiar binding requires its exact actual owner ID')
    if npc.familiar is None:return npc
    from towr.domain.familiar_battle_source_models import FamiliarBattleSource
    if type(npc.familiar) is not FamiliarBattleSource:
        raise TypeError('generated Familiar binding retains its exact complete physical source')
    replace(npc.familiar)
    original=npc.familiar.facts.id
    prefix=f'{GENERATED_FAMILIAR_PREFIX}{len(actor_id)}:{actor_id}:'
    if original.startswith(prefix):return npc
    if original.startswith(GENERATED_FAMILIAR_PREFIX):
        raise ValueError('a bound generated Familiar cannot be reassigned to another owner')
    identifier=prefix+original
    familiar=replace(npc.familiar,facts=replace(npc.familiar.facts,id=identifier))
    tools=tuple(replace(item,initial_familiar_holder_id=identifier)
        if item.initial_familiar_holder_id==original else item for item in npc.tools)
    return replace(npc,familiar=familiar,tools=tools)

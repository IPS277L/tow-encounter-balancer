"""One actual Familiar component per owner; no extra roster actor or HP body."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_battle_source_models import (
    FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind,FamiliarSensoryFact,validate_familiar_battle_source,
)
from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,_id,validate_familiar_facts

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True,slots=True)
class PcFamiliarState:
    owner_id:str
    source:FamiliarBattleSource
    access:FamiliarAccess
    facts:FamiliarFacts
    location:FamiliarLocation|None
    readable_grimoire_confirmed:bool
    grimoire_transfer_reachable_confirmed:bool
    speech_confirmed:bool
    focus_confirmed:bool
    sensory_facts:tuple[FamiliarSensoryFact,...]

    def __post_init__(self):
        _id(self.owner_id,'Familiar owner')
        if type(self.source) is not FamiliarBattleSource or not _same(self.source,replace(self.source)):
            raise TypeError('Familiar component retains its exact initial source')
        validate_familiar_facts(self.access,self.facts)
        FamiliarBattleSource(self.facts,self.location,self.readable_grimoire_confirmed,
            self.grimoire_transfer_reachable_confirmed,self.speech_confirmed,self.focus_confirmed,self.sensory_facts)
        if self.facts.id!=self.source.facts.id or self.facts.gm_confirmation_id!=self.source.facts.gm_confirmation_id:
            raise ValueError('Familiar component cannot change its actual identity or GM source')


def _bound_familiar(actor,talents,facts,source,field,fallback_zone):
    access=validate_familiar_battle_source(talents,facts,source)
    if source is None:return None
    location=source.location
    if location is not None and location.kind is FamiliarLocationKind.BESIDE_OWNER:
        zone=fallback_zone if field is None else field.spatial.placement_for(actor).zone_id
        location=FamiliarLocation(FamiliarLocationKind.ZONE,zone_id=zone)
    if field is not None and location is not None and location.kind is FamiliarLocationKind.ZONE:
        if location.zone_id not in field.spatial.graph.zone_ids:
            raise ValueError('Familiar initial location needs an actual scene Zone')
    elif field is None and location is not None and location.kind is FamiliarLocationKind.ZONE and location.zone_id!=fallback_zone:
        raise ValueError('a one-Zone source cannot invent another physical Familiar Zone')
    return PcFamiliarState(actor,source,access,source.facts,location,source.readable_grimoire_confirmed,
        source.grimoire_transfer_reachable_confirmed,source.speech_confirmed,source.focus_confirmed,source.sensory_facts)


def initial_pc_familiars(source,field=None)->tuple[PcFamiliarState,...]:
    from towr.domain.talent_actor_models import pc_talent_owner_facts,generated_talent_owner_facts
    result=[]
    for member in source.party:
        if member.familiar is not None:
            result.append(_bound_familiar(member.actor_id,member.talents,pc_talent_owner_facts(member),
                member.familiar,field,source.facts.zone_id))
    for snapshot in source.npc_sources:
        component=snapshot.definition.generated_components
        if component is not None and component.familiar is not None:
            result.append(_bound_familiar(snapshot.state.actor_id,component.talents,generated_talent_owner_facts(component),
                component.familiar,field,source.facts.zone_id))
    ids=[row.facts.id for row in result]
    if len(set(ids))!=len(ids) or set(ids).intersection((*source.pc_activation_order,*source.npc_activation_order)):
        raise ValueError('Familiar identities cannot alias another Familiar or actual battle actor')
    return tuple(result)


def arriving_npc_familiar(snapshot,field):
    from towr.domain.talent_actor_models import generated_talent_owner_facts
    component=snapshot.definition.generated_components
    if component is None or component.familiar is None:return None
    return _bound_familiar(snapshot.state.actor_id,component.talents,generated_talent_owner_facts(component),
        component.familiar,field,field.spatial.placement_for(snapshot.state.actor_id).zone_id)


def pc_familiar(state,actor_id)->PcFamiliarState|None:
    return next((row for row in getattr(state,'familiars',()) if row.owner_id==actor_id),None)


def validate_initial_familiar_tools(source,tools):
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    held=tuple(item for item in tools if item.initial_location is WeaponItemLocation.FAMILIAR_HELD)
    claimed=None if source is None else source.facts.holding_grimoire_id
    if not held and claimed is None:return
    if source is None or len(held)!=1 or claimed!=held[0].id or held[0].initial_familiar_holder_id!=source.facts.id:
        raise ValueError('initial Bookrest holding must match one actual physical grimoire source and its holder')


def validate_pc_familiars(state)->None:
    bank=state.familiars
    if type(bank) is not tuple or any(type(row) is not PcFamiliarState or not _same(row,replace(row)) for row in bank):
        raise TypeError('battle Familiars retain exact immutable complete components')
    if len({row.owner_id for row in bank})!=len(bank) or len({row.facts.id for row in bank})!=len(bank):
        raise ValueError('a body owns one actual Familiar with an independent identity')
    actual_actors={*state.source.pc_activation_order,*state.source.npc_activation_order,
        *(row.snapshot.state.actor_id for row in state.companions),
        *(row.source.actor_id for row in state.summons),
        *(row.source.actor_id for row in state.reinforcements)}
    if actual_actors.intersection(row.facts.id for row in bank):
        raise ValueError('a Familiar identity cannot alias an original or actually arrived physical body')
    expected_sources=[(member.actor_id,member.familiar,FamiliarAccess(member.talents))
        for member in state.source.party if member.familiar is not None]
    for snapshot in state.source.npc_sources:
        component=snapshot.definition.generated_components
        if component is not None and component.familiar is not None:
            expected_sources.append((snapshot.state.actor_id,component.familiar,FamiliarAccess(component.talents)))
    for arrival in state.reinforcements:
        snapshot=arrival.source.initial_snapshot
        component=snapshot.definition.generated_components
        if component is not None and component.familiar is not None:
            expected_sources.append((snapshot.state.actor_id,component.familiar,FamiliarAccess(component.talents)))
    if tuple(row.owner_id for row in bank)!=tuple(row[0] for row in expected_sources):
        raise ValueError('Familiar bank cannot drop, insert or reorder an actual original or arrived owner')
    for current,original in zip(bank,expected_sources,strict=True):
        if not _same((current.source,current.access),(original[1],original[2])):
            raise ValueError('Familiar bank changed its complete actual actor acquisition or initial source')
    if not state.history:
        expected=initial_pc_familiars(state.source,state.battlefield)
        if not _same(bank,expected):raise ValueError('initial Familiar state differs from its actual source')
    from towr.domain.pc_familiar_lifecycle_models import PcFamiliarDestructionProof
    if type(state.familiar_destructions) is not tuple or any(type(row) is not PcFamiliarDestructionProof
            or not _same(row,replace(row)) for row in state.familiar_destructions):
        raise TypeError('Combatant destructions retain their exact actual parent source receipts')
    if not state.history and state.familiar_destructions:
        raise ValueError('initial Familiar cannot claim a Wound destruction without its actual parent')
    # Nonempty canonical history is reconstructed with all fields by the
    # existing full-source journal, including actual item and life changes.


def familiar_book_handoff_result(state,owner,transition):
    from towr.domain.familiar_book_handoff_models import FamiliarBookHandoffRequest,FamiliarBookHandoffResult
    from towr.domain.pc_familiar_lifecycle_models import current_familiar_scene
    current=pc_familiar(state,owner)
    if current is None:raise ValueError('a grimoire handoff needs its actual Familiar owner')
    return FamiliarBookHandoffResult(FamiliarBookHandoffRequest(
        state.source.id+':'+owner+':familiar-book-handoff:'+str(len(state.history)),owner,current.access,
        current_familiar_scene(current),transition))


def familiar_book_handoff_updates(state,owner,transition)->dict:
    current=pc_familiar(state,owner)
    result=familiar_book_handoff_result(state,owner,transition)
    updated=replace(current,facts=result.state.facts)
    return {'familiars':tuple(updated if row.owner_id==owner else row for row in state.familiars)}

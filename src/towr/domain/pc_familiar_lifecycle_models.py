"""Source-bound Familiar observations, destruction and mandatory Long return."""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING
from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
from towr.domain.familiar_models import FamiliarPresence
from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
from towr.domain.familiar_observation_models import FamiliarObservationResult
from towr.domain.pc_familiar_models import pc_familiar
from towr.domain.talent_catalog import FamiliarEffect
from towr.domain.tool_inventory_models import ToolInventoryTransition

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def current_familiar_scene(component):
    return FamiliarBattleSource(component.facts,component.location,component.readable_grimoire_confirmed,
        component.grimoire_transfer_reachable_confirmed,component.speech_confirmed,
        component.focus_confirmed,component.sensory_facts)


def _owner_zone(state,owner):
    if state.battlefield is None:return state.source.facts.zone_id
    return next((row.zone_id for row in state.battlefield.spatial.placements if row.entity_id==owner),None)


def _beyond_long(state,component):
    if not component.facts.alive or component.facts.presence is not FamiliarPresence.MANIFESTED:return False
    # Leaving the represented scene does not invent an off-board owner position.
    if _owner_zone(state,component.owner_id) is None:return False
    location=component.location
    if location is None:return False
    if location.kind is FamiliarLocationKind.EXTERNAL:return not location.within_long_confirmed
    if location.kind is FamiliarLocationKind.BESIDE_OWNER:return False
    if state.battlefield is None:return location.zone_id!=state.source.facts.zone_id
    from towr.domain.pc_battlefield_models import _zone_distance
    return _zone_distance(state.battlefield.spatial.graph,_owner_zone(state,component.owner_id),location.zone_id)>2


def _drop(state,component):
    from towr.domain.pc_grimoire_models import drop_familiar_grimoire
    location=component.location
    if location is None:
        if component.facts.holding_grimoire_id is not None:raise ValueError('held book lost its actual physical holder location')
        return None
    zone=location.zone_id if location.kind is FamiliarLocationKind.ZONE else None
    if zone is not None and state.battlefield is not None:
        from towr.domain.pc_battlefield_models import battlefield_ground_below
        zone=battlefield_ground_below(state.battlefield,zone)
    return drop_familiar_grimoire(state,component.owner_id,
        zone_id=zone,
        external_location_id=location.reference_id if location.kind is FamiliarLocationKind.EXTERNAL else None)


@dataclass(frozen=True,slots=True)
class PcFamiliarObservationProof:
    source:PcMeleeState
    observation:FamiliarObservationResult
    grimoire_drop:ToolInventoryTransition|None=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.observation) is not FamiliarObservationResult:
            raise TypeError('Familiar observation retains its actual native before frame and typed GM result')
        if not _same(self.observation,replace(self.observation)):raise ValueError('Familiar observation result was mutated')
        current=pc_familiar(self.source,self.observation.owner_id)
        if current is None or not _same(current.access,self.observation.source.access) or not _same(
                current_familiar_scene(current),self.observation.source.previous):
            raise ValueError('Familiar observation changed its actual complete preceding component')
        location=self.observation.state.location
        if location is not None and location.kind is FamiliarLocationKind.BESIDE_OWNER:
            raise ValueError('runtime observations need actual physical places, not an initial placement directive')
        if self.source.battlefield is not None and location is not None and location.kind is FamiliarLocationKind.ZONE:
            if location.zone_id not in self.source.battlefield.spatial.graph.zone_ids:
                raise ValueError('Familiar observation refers to a foreign physical Zone')
        elif self.source.battlefield is None and location is not None and location.kind is FamiliarLocationKind.ZONE:
            if location.zone_id!=self.source.source.facts.zone_id:
                raise ValueError('a one-Zone source cannot invent another physical Familiar Zone')
        hidden=self.observation.state.facts.presence is FamiliarPresence.HIDDEN
        object.__setattr__(self,'grimoire_drop',_drop(self.source,current) if hidden else None)

    @property
    def id(self):return self.observation.id
    @property
    def owner_id(self):return self.observation.owner_id


@dataclass(frozen=True,slots=True)
class PcFamiliarDestructionProof:
    source:PcMeleeState
    destruction:FamiliarDestructionResult
    grimoire_drop:ToolInventoryTransition|None=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.destruction) is not FamiliarDestructionResult:
            raise TypeError('Familiar destruction retains its actual native before frame and real cause')
        if not _same(self.destruction,replace(self.destruction)):raise ValueError('Familiar destruction source was mutated')
        current=pc_familiar(self.source,self.destruction.owner_id)
        if current is None or not _same(current.access,self.destruction.access) or not _same(current.facts,self.destruction.previous):
            raise ValueError('Familiar destruction changed its actual life, owner or acquired effects')
        object.__setattr__(self,'grimoire_drop',_drop(self.source,current))

    @property
    def id(self):return self.destruction.id
    @property
    def owner_id(self):return self.destruction.owner_id


@dataclass(frozen=True,slots=True)
class PcFamiliarReturnProof:
    source:PcMeleeState
    owner_id:str
    location:FamiliarLocation=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Familiar return requires its actual complete before frame')
        current=pc_familiar(self.source,self.owner_id)
        if current is None or not _beyond_long(self.source,current):
            raise ValueError('Familiar return requires actual separation beyond Long')
        object.__setattr__(self,'location',FamiliarLocation(FamiliarLocationKind.ZONE,zone_id=_owner_zone(self.source,self.owner_id)))

    @property
    def id(self):return self.owner_id+':familiar-return:'+str(len(self.source.history))


FAMILIAR_NATIVE_PROOFS=(PcFamiliarObservationProof,PcFamiliarDestructionProof,PcFamiliarReturnProof)


def expected_familiar_return(state):
    return next((PcFamiliarReturnProof(state,row.owner_id) for row in state.familiars if _beyond_long(state,row)),None)


def pending_familiar_return_owner(state):
    return next((row.owner_id for row in state.familiars if _beyond_long(state,row)),None)


def project_familiar_lifecycle(state,proof,*,wound_parent=False):
    if type(proof) not in FAMILIAR_NATIVE_PROOFS or not _same(proof.source,state) or not _same(proof,replace(proof)):
        raise ValueError('Familiar lifecycle lost its exact complete native source')
    current=pc_familiar(state,proof.owner_id)
    if type(proof) is PcFamiliarDestructionProof and proof.destruction.source.wound is not None and not wound_parent:
        raise ValueError('Combatant destruction is committed only with its actual Wound-producing parent proof')
    if type(proof) is PcFamiliarObservationProof:
        scene=proof.observation.state
        updated=replace(current,facts=scene.facts,location=scene.location,
            readable_grimoire_confirmed=scene.readable_grimoire_confirmed,
            grimoire_transfer_reachable_confirmed=scene.grimoire_transfer_reachable_confirmed,
            speech_confirmed=scene.speech_confirmed,focus_confirmed=scene.focus_confirmed,sensory_facts=scene.sensory_facts)
    elif type(proof) is PcFamiliarDestructionProof:
        updated=replace(current,facts=proof.destruction.state,readable_grimoire_confirmed=False,
            grimoire_transfer_reachable_confirmed=False,speech_confirmed=False,focus_confirmed=False,sensory_facts=())
    else:
        updated=replace(current,location=proof.location)
    updates={'familiars':tuple(updated if row.owner_id==proof.owner_id else row for row in state.familiars)}
    drop=getattr(proof,'grimoire_drop',None)
    if drop is not None:
        from towr.domain.pc_grimoire_models import actor_tools_updates
        updates.update(actor_tools_updates(state,proof.owner_id,drop.after))
    return updates


def familiar_observes(state,owner,subject_id,*,hearing=False):
    component=pc_familiar(state,owner)
    if component is None or not component.facts.alive or not component.focus_confirmed:return False
    return any(row.subject_id==subject_id and (row.heard if hearing else row.seen) for row in component.sensory_facts)


def familiar_speech_understood(state,owner,listener_id):
    component=pc_familiar(state,owner)
    return bool(component is not None and component.facts.alive and component.speech_confirmed
        and (listener_id==owner or FamiliarEffect.POISON_TONGUE in component.access.effects))

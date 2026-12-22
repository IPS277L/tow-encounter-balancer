"""Descriptive NPC sources from the original roster and real Miracle arrivals.

The immutable encounter description stays unchanged. An arrival contributes its
own initial snapshot only after its actual paid source enters the body bank.
Howl's natural White Wolf and retained mounts keep their separate owners.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from towr.domain.npc_roster_models import NpcParticipantSnapshot
from towr.domain.pc_companion_models import _actor_id

if TYPE_CHECKING:
    from towr.domain.faith_creature_source_models import CreatureSource


def _reinforcements(state):
    rows=getattr(state,'reinforcements',())
    if type(rows) is not tuple:
        raise TypeError('reinforcement sources require their exact immutable body bank')
    if not rows:
        return ()
    from towr.domain.pc_reinforcement_models import pc_reinforcement_bank
    return pc_reinforcement_bank(state)


def pc_npc_source_snapshots(state)->tuple[NpcParticipantSnapshot,...]:
    """Original descriptive order followed by actual paid arrival order.

    Departed and dead actors retain their source for cold history and item
    provenance. Physical presence and own-turn eligibility are separate queries.
    """
    from towr.domain._pc_runtime_frame import pc_owned_query
    return pc_owned_query(state, 'npc-source-snapshots', (), lambda: _admit_sources(state))


def _admit_sources(state) -> tuple[NpcParticipantSnapshot, ...]:
    originals=state.source.npc_sources
    if type(originals) is not tuple or any(type(row) is not NpcParticipantSnapshot for row in originals):
        raise TypeError('NPC sources require exact immutable descriptive snapshots')
    arrivals=_reinforcements(state)
    sources=(*originals,*(row.source.initial_snapshot for row in arrivals))
    from towr.domain.pc_actor_models import _readmit_actor_snapshot
    occupied=set(state.source.pc_activation_order)
    for row in sources:
        _readmit_actor_snapshot(row)
        actor=row.state.actor_id
        _actor_id(actor)
        if actor in occupied:
            raise ValueError('an NPC source cannot alias a PC or another original/arrived actor')
        occupied.add(actor)
    return sources


def pc_npc_source(state,actor:str)->NpcParticipantSnapshot:
    _actor_id(actor)
    source=next((row for row in pc_npc_source_snapshots(state) if row.state.actor_id==actor),None)
    if source is None:
        raise ValueError('actor has no actual original or arrived NPC source')
    return source


def pc_npc_current_source(state,actor:str)->NpcParticipantSnapshot:
    """The active descriptive aspect, retaining the original source separately."""
    from towr.domain.pc_changeling_models import changeling_transformation
    transformation=changeling_transformation(state,actor)
    return pc_npc_source(state,actor) if transformation is None else transformation.after


def pc_npc_actor_ids(state)->tuple[str,...]:
    return tuple(row.state.actor_id for row in pc_npc_source_snapshots(state))


def pc_npc_creature_source(state,actor:str)->CreatureSource|None:
    """The real full descriptor; an opaque original remains opaque."""
    _actor_id(actor)
    from towr.domain.pc_trained_pet_models import pc_pet
    if pc_pet(state,actor) is not None:return None
    arrival=next((row for row in _reinforcements(state) if row.source.actor_id==actor),None)
    if arrival is not None:
        return arrival.source.npc
    from towr.domain.pc_changeling_models import changeling_transformation
    transformation=changeling_transformation(state,actor)
    if transformation is not None:return transformation.aspect
    definition=pc_npc_source(state,actor).definition
    if definition.generated_components is not None:return definition.generated_components
    from towr.domain.pc_book_npc_test_sources import book_theft_weapon_source
    return book_theft_weapon_source(state.source,actor,definition)

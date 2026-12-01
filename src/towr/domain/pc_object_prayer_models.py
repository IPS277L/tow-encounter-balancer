"""Paid An Invitation/Truth Will Out on actual declared GM world objects.

Opening changes the real fastener, retaining independent wards. A truth
finding retains knowledge from that invocation; later GM observations only
change the facts available to future invocations, never the past finding.
"""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_object_prayer_models import (
    FaithFastenerState,FaithFastenerOpening,FaithFastenerHistory,FaithDeceptionFact,FaithTruthFinding,
)
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_prayer_effect_source_models import paid_prayer_slot_key
from towr.domain.faith_world_models import world_id,world_source

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _world(state):
    from towr.domain.pc_prayer_world_models import _world
    return _world(state)


@dataclass(frozen=True,slots=True)
class PcObjectPrayerEffect:
    effect:FaithFastenerOpening|FaithTruthFinding

    def __post_init__(self):
        if type(self.effect) not in (FaithFastenerOpening,FaithTruthFinding):
            raise TypeError('object Prayer retains its concrete paid opening or finding')
        world_source(self.effect,type(self.effect))

    @property
    def source(self):return self.effect.source


@dataclass(frozen=True,slots=True)
class PcDeceptionObservationProof:
    id:str
    source:PcMeleeState
    fact:FaithDeceptionFact

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        world_id(self.id,'actual deception observation')
        if type(self.source) is not PcMeleeState:raise TypeError('deception observation retains its actual before frame')
        world_source(self.fact,FaithDeceptionFact)


def _objects(state,extra=()):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    world=_world(state)
    fasteners={row.id:FaithFastenerHistory(row) for row in world.fasteners}
    deceptions={row.id:row for row in world.deceptions}
    findings=[];seen=set();invocations=set();slots=set()
    for record in (*state.history,*extra):
        if type(record) is PcDeceptionObservationProof:
            if record.id in seen:raise ValueError('an actual deception observation cannot repeat')
            seen.add(record.id)
            fact=record.fact;world_source(fact,FaithDeceptionFact)
            known=deceptions.get(fact.id)
            if known is not None and known.kind is not fact.kind:
                raise ValueError('deception observation cannot rewrite the kind of an earlier actual source')
            if not set(fact.nearby_actor_ids)<=set(world.actor_ids):
                raise ValueError('deception observation invented absent observers')
            deceptions[fact.id]=fact
        elif type(record) is PcPrayerEffectProof and type(record.effect) is PcObjectPrayerEffect:
            effect=record.effect.effect
            world_source(effect,type(effect))
            activation=effect.source.activation;slot=paid_prayer_slot_key(effect.source)
            if activation.instance_id in invocations or slot in slots:
                raise ValueError('object Prayer cannot reuse an actual paid invocation or slot')
            invocations.add(activation.instance_id);slots.add(slot)
            if type(effect) is FaithFastenerOpening:
                identifier=effect.before.id
                if identifier not in fasteners:raise ValueError('Prayer cannot create a fastener to open')
                history=fasteners[identifier]
                fasteners[identifier]=FaithFastenerHistory(history.initial,(*history.openings,effect))
            else:
                if not _same(effect.facts,tuple(deceptions.values())):
                    raise ValueError('truth finding replaced the actual current complete deception facts')
                findings.append(effect)
    return tuple(fasteners.values()),tuple(deceptions.values()),tuple(findings)


def pc_fastener_histories(state):return _objects(state)[0]
def pc_current_deceptions(state):return _objects(state)[1]
def pc_truth_findings(state):return _objects(state)[2]


def validate_pc_object_effect(before,action,effect):
    world_source(effect,PcObjectPrayerEffect)
    source=effect.source
    if (not _same(source.payment,action.prayer)
            or not _same(source.observance,action.prayer.observance)
            or not _same(source.activation_battlefield,before.battlefield)):
        raise ValueError('object Prayer replaced its actual payment or activation positions')
    actual=effect.effect
    if type(actual) is FaithFastenerOpening:
        history=next((row for row in pc_fastener_histories(before) if row.initial.id==actual.before.id),None)
        if history is None or not _same(actual.before,history.current):
            raise ValueError('object Prayer replaced its actual current fastener')
    elif not _same(actual.facts,pc_current_deceptions(before)):
        raise ValueError('truth Prayer omitted or replaced its actual current GM facts')
    # This also authenticates the real paid slot and object-specific geometry.
    replace(actual)


def apply_pc_object_effect(before,proof,updates):
    validate_pc_object_effect(before,proof.action,proof.effect)
    _objects(before,(proof,))


def validate_pc_deception_observation(before,proof):
    world_source(proof,PcDeceptionObservationProof)
    if not _same(proof.source,before):raise ValueError('deception observation replaced its actual preceding frame')
    if before.pending or before.pending_wound is not None:
        raise ValueError('actual Wound consequences must finish before a deception observation')
    _objects(before,(proof,))

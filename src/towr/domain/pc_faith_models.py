"""Source-bound Faith ownership and explicit native GM observation prefixes.

The bank remains tied to descriptive acquisitions and current initial GM
facts. Only actual typed GM observations extend that bank; no action is
automatically classified as a breach and no observation grants an action.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_observance_models import FaithObservanceLedger,observe_faith_event
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_faith_observation_models import PcFaithGmJudgementProof,PcFaithGmConsciousnessProof
from towr.domain.talent_actor_models import pc_talent_owner_facts,generated_talent_owner_facts
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import has_talent

if TYPE_CHECKING:
    from towr.domain.pc_melee_models import PcMeleeScenario


def _actor_id(actor):
    if type(actor) is not str or not actor.strip():
        raise TypeError('native Faith requires an exact nonempty actor identifier')


@dataclass(frozen=True,slots=True)
class PcFaithActor:
    actor_id:str
    observance:FaithObservanceLedger
    initial_consciousness:FaithConsciousnessFact|None
    consciousness_observations:tuple[PcFaithGmConsciousnessProof,...]=field(default=(),kw_only=True)

    def __post_init__(self):
        _actor_id(self.actor_id)
        if type(self.observance) is not FaithObservanceLedger or replace(self.observance)!=self.observance:
            raise TypeError('native Faith retains its complete exact current observance source')
        if self.observance.source.actor_id!=self.actor_id:
            raise ValueError('native Faith observance belongs to another actor')
        fact=self.initial_consciousness
        if fact is not None:
            if type(fact) is not FaithConsciousnessFact or replace(fact)!=fact:
                raise TypeError('native consciousness retains its exact explicit GM fact')
            if fact.actor_id!=self.actor_id:
                raise ValueError('native consciousness cannot borrow another actor\'s fact')
        if type(self.consciousness_observations) is not tuple:
            raise TypeError('native consciousness observations retain their exact immutable tuple')
        seen={fact.id} if fact is not None else set()
        seen.update(getattr(event,'event_id',getattr(event,'use_id',None)) for event in self.observance.entries)
        previous=-1
        for observation in self.consciousness_observations:
            if type(observation) is not PcFaithGmConsciousnessProof or replace(observation)!=observation:
                raise TypeError('native consciousness retains exact canonical GM proofs')
            if observation.fact.actor_id!=self.actor_id:
                raise ValueError('native consciousness observation belongs to another actor')
            if observation.id in seen or observation.after_step_count<=previous:
                raise ValueError('native consciousness cannot alias a prior fact or rewind its observation order')
            seen.add(observation.id);previous=observation.after_step_count

    @property
    def current_consciousness(self)->FaithConsciousnessFact|None:
        return (self.consciousness_observations[-1].fact if self.consciousness_observations
            else self.initial_consciousness)


def _has_source_faith(source):
    # Ordinary source-validated battles must not reconstruct every actor's
    # Talent prerequisites or GM scene source at every native state creation.
    return (any(member.faith is not None or any(value.id is TalentId.FAITH for value in member.talents)
                for member in source.party)
        or any(any(value.id is TalentId.FAITH for value in row.definition.talents)
            or row.definition.generated_components is not None and row.definition.generated_components.faith is not None
            for row in source.npc_sources))


def initial_pc_faith(source:PcMeleeScenario)->tuple[PcFaithActor,...]:
    from towr.domain.pc_melee_models import PcMeleeScenario,validate_pc_melee_scenario_source
    if type(source) is not PcMeleeScenario:
        raise TypeError('native Faith preparation requires its actual PcMeleeScenario')
    if not _has_source_faith(source):return ()
    validate_pc_melee_scenario_source(source)
    context=None if source.battlefield is None else source.battlefield.faith_context
    if context is not None:context.validate_actors((*source.pc_activation_order,*source.npc_activation_order))
    rows=[]
    for actor in (*source.pc_activation_order,*source.npc_activation_order):
        if actor in source.pc_activation_order:
            description=source.participant(actor)
            if not has_talent(description.talents,TalentId.FAITH):continue
            talents=description.talents
            facts=pc_talent_owner_facts(description)
        else:
            definition=source.enemy(actor).definition
            if not has_talent(definition.talents,TalentId.FAITH):continue
            description=definition.generated_components
            if description is None:
                raise ValueError('native NPC Faith requires its complete generated acquisition source')
            talents=description.talents
            facts=generated_talent_owner_facts(description)
        favour=FaithFavourSource(actor,source.id,talents,facts,description.faith,
            caster_capable=description.wizard is not None)
        conscious=(None if context is None else
            next((fact for fact in context.consciousness if fact.actor_id==actor),None))
        rows.append(PcFaithActor(actor,FaithObservanceLedger(favour),conscious))
    return tuple(rows)


def fold_pc_faith_actors(source:PcMeleeScenario,history)->tuple[PcFaithActor,...]:
    if type(history) is not tuple:
        raise TypeError('native Faith fold requires its actual immutable history tuple')
    rows=initial_pc_faith(source)
    observations=tuple((index,proof) for index,proof in enumerate(history)
        if type(proof) in (PcFaithGmJudgementProof,PcFaithGmConsciousnessProof))
    if not observations:return rows
    context=None if source.battlefield is None else source.battlefield.faith_context
    if context is None:
        raise ValueError('native Faith observations require the actual explicit scene GM context')
    context.validate_actors((*source.pc_activation_order,*source.npc_activation_order))
    seen={fact.id for fact in (*context.consciousness,*context.terminal_wounds,*context.terminal_restorations)}
    for index,proof in observations:
        if replace(proof)!=proof:
            raise ValueError('native Faith observation differs from its complete canonical source')
        if proof.after_step_count!=index:
            raise ValueError('native Faith observation lost its exact actual history prefix')
        judgement=type(proof) is PcFaithGmJudgementProof
        confirmation=proof.event.gm_confirmation_id if judgement else proof.gm_confirmation_id
        if confirmation!=context.gm_confirmation_id:
            raise ValueError('native Faith observation borrows another GM scene confirmation')
        if proof.id in seen:
            raise ValueError('native Faith observation cannot alias an initial or prior GM fact')
        seen.add(proof.id)
        actor=proof.event.actor_id if judgement else proof.fact.actor_id
        old=next((row for row in rows if row.actor_id==actor),None)
        if old is None:
            raise ValueError('a GM observation cannot create Faith ownership for an unrelated actor')
        if judgement:
            if proof.event.battle_id!=source.id:
                raise ValueError('native Faith judgement belongs to another actual battle')
            current=replace(old,observance=observe_faith_event(old.observance,proof.event))
        else:
            current=replace(old,consciousness_observations=(*old.consciousness_observations,proof))
        rows=tuple(current if row.actor_id==actor else row for row in rows)
    return rows


def validate_native_faith(state)->None:
    rows=state.faith_actors
    if type(rows) is not tuple:
        raise TypeError('native Faith bank retains an exact immutable tuple')
    if (not rows and not _has_source_faith(state.source)
            and not any(type(proof) in (PcFaithGmJudgementProof,PcFaithGmConsciousnessProof) for proof in state.history)):
        return
    for row in rows:
        if type(row) is not PcFaithActor or replace(row)!=row:
            raise TypeError('native Faith bank retains complete canonical typed actor rows')
    expected=fold_pc_faith_actors(state.source,state.history)
    if rows!=expected:
        raise ValueError('native Faith differs from its actual actor, battle, acquisitions or GM observation prefix')


def actor_faith(state,actor)->PcFaithActor|None:
    _actor_id(actor)
    validate_native_faith(state)
    return next((row for row in state.faith_actors if row.actor_id==actor),None)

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
    from towr.domain.pc_miracle_models import PcMiracleConsciousnessSource


def _actor_id(actor):
    if type(actor) is not str or not actor.strip():
        raise TypeError('native Faith requires an exact nonempty actor identifier')


@dataclass(frozen=True,slots=True)
class PcFaithActor:
    actor_id:str
    observance:FaithObservanceLedger
    initial_consciousness:FaithConsciousnessFact|None
    consciousness_observations:tuple[PcFaithGmConsciousnessProof|PcMiracleConsciousnessSource,...]=field(default=(),kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_miracle_models import PcMiracleConsciousnessSource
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
            if type(observation) not in (PcFaithGmConsciousnessProof,PcMiracleConsciousnessSource) or replace(observation)!=observation:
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


def initial_npc_faith_for_source(snapshot,battle_id,*,consciousness=None)->PcFaithActor|None:
    """Prepare one complete actual NPC acquisition, without assigning PC resources."""
    from towr.domain.pc_actor_models import _readmit_actor_snapshot
    _readmit_actor_snapshot(snapshot)
    _actor_id(battle_id)
    actor=snapshot.state.actor_id
    if consciousness is not None:
        if type(consciousness) is not FaithConsciousnessFact or replace(consciousness)!=consciousness:
            raise TypeError('NPC Faith consciousness requires its exact explicit GM fact')
        if consciousness.actor_id!=actor:
            raise ValueError('NPC Faith consciousness belongs to another actual actor')
    definition=snapshot.definition
    if not has_talent(definition.talents,TalentId.FAITH):return None
    description=definition.generated_components
    if description is None:
        raise ValueError('native NPC Faith requires its complete generated acquisition source')
    favour=FaithFavourSource(actor,battle_id,description.talents,generated_talent_owner_facts(description),
        description.faith,caster_capable=description.wizard is not None)
    return PcFaithActor(actor,FaithObservanceLedger(favour),consciousness)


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
        conscious=(None if context is None else
            next((fact for fact in context.consciousness if fact.actor_id==actor),None))
        if actor in source.pc_activation_order:
            description=source.participant(actor)
            if not has_talent(description.talents,TalentId.FAITH):continue
            talents=description.talents
            facts=pc_talent_owner_facts(description)
        else:
            row=initial_npc_faith_for_source(source.enemy(actor),source.id,consciousness=conscious)
            if row is not None:rows.append(row)
            continue
        favour=FaithFavourSource(actor,source.id,talents,facts,description.faith,
            caster_capable=description.wizard is not None)
        rows.append(PcFaithActor(actor,FaithObservanceLedger(favour),conscious))
    return tuple(rows)


def fold_pc_faith_actors(source:PcMeleeScenario,history)->tuple[PcFaithActor,...]:
    from towr.domain.pc_miracle_models import PcMiracleProof,PcMiracleConsciousnessSource
    if type(history) is not tuple:
        raise TypeError('native Faith fold requires its actual immutable history tuple')
    rows=initial_pc_faith(source)
    observations=tuple((index,proof) for index,proof in enumerate(history)
        if type(proof) in (PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMiracleProof))
    if not observations:return rows
    context=None if source.battlefield is None else source.battlefield.faith_context
    if context is None:
        raise ValueError('native Faith observations require the actual explicit scene GM context')
    context.validate_actors((*source.pc_activation_order,*source.npc_activation_order))
    seen={fact.id for fact in (*context.consciousness,*context.terminal_wounds,*context.terminal_restorations)}
    for index,proof in observations:
        if replace(proof)!=proof:
            raise ValueError('native Faith observation differs from its complete canonical source')
        if type(proof) is PcMiracleProof:
            from towr.domain.faith_prayer_test_models import _same
            if not _same(proof.source.history,history[:index]) or proof.source.source!=source:
                raise ValueError('Miracle expenditure lost its complete actual battle and history prefix')
            old=next((row for row in rows if row.actor_id==proof.actor_id),None)
            if old is None:raise ValueError('Miracle cannot create a Faith owner')
            current=replace(old,observance=replace(old.observance,entries=(*old.observance.entries,proof.payment)))
            rows=tuple(current if row.actor_id==current.actor_id else row for row in rows)
            from towr.domain.pc_reinforcement_arrival_models import reinforcement_consciousness
            for arrival in proof.reinforcements:
                row=initial_npc_faith_for_source(arrival.initial_snapshot,source.id,
                    consciousness=reinforcement_consciousness(arrival))
                if row is not None:
                    if any(old.actor_id==row.actor_id for old in rows):
                        raise ValueError('Miracle arrival cannot duplicate an existing actual Faith owner')
                    rows=(*rows,row)
            for recovery in (*proof.recoveries,*proof.returns):
                if recovery.spec.body_function is None:continue
                witness=PcMiracleConsciousnessSource(proof,recovery.spec.target_id)
                rows=tuple(replace(row,consciousness_observations=(*row.consciousness_observations,witness))
                    if row.actor_id==witness.target_id else row for row in rows)
            continue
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
    from towr.domain.pc_miracle_models import PcMiracleProof
    rows=state.faith_actors
    if type(rows) is not tuple:
        raise TypeError('native Faith bank retains an exact immutable tuple')
    if (not rows and not _has_source_faith(state.source)
            and not any(type(proof) in (PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMiracleProof)
                for proof in state.history)):
        return
    for row in rows:
        if type(row) is not PcFaithActor or replace(row)!=row:
            raise TypeError('native Faith bank retains complete canonical typed actor rows')
    expected=fold_pc_faith_actors(state.source,state.history)
    if rows!=expected:
        raise ValueError('native Faith differs from its actual actor, battle, acquisitions or GM observation prefix')


def actor_faith(state,actor)->PcFaithActor|None:
    _actor_id(actor)
    # Query-only reuse follows the same scope as physical actor admission.
    # Source/history/bank identities are retained; cold validation above stays
    # unconditional, and a new operation must audit the complete bank again.
    from towr.domain.pc_actor_models import _actor_query_admissions
    admissions=_actor_query_admissions.get()
    source,history,rows=state.source,state.history,state.faith_actors
    key=('faith-bank',id(source),id(history),id(rows))
    known=None if admissions is None else admissions.get(key)
    if known is None or known[0] is not source or known[1] is not history or known[2] is not rows:
        validate_native_faith(state)
        if admissions is not None:admissions[key]=(source,history,rows)
    return next((row for row in state.faith_actors if row.actor_id==actor),None)

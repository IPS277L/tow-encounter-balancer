"""C54: actual battle end consumes the life granted by Morr, without a Wound.

The final outcome belongs to the battle before this expiry. Its mortal
receipt follows the same actual Stay Morr's Hand contact owner as other
fatal causes; expiry itself never damages or destroys the restored body.
"""
from __future__ import annotations

from dataclasses import dataclass,field,fields,replace
from typing import TYPE_CHECKING

from towr.domain.faith_miracle_healing_models import _id,_injury
from towr.domain.faith_miracle_revival_models import MorrReturnTransition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,ProfileMiracleLifeEndCause,WoundRecord,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeOutcome
    from towr.domain.pc_miracle_models import PcMiracleProof


def _ended_body(returned,before,ending_id):
    if type(returned) is not MorrReturnTransition or not _same(returned,replace(returned)):
        raise TypeError('Miracle life end retains the exact actual returned life')
    _id(ending_id,'Miracle actual battle end')
    _injury(before)
    if type(before) is not type(returned.after):
        raise ValueError('Miracle life end cannot replace its actual injury family')
    if type(before) is CharacterInjuryState:
        if before.dead:raise ValueError('Miracle life end cannot kill an already dead Character again')
        if len(before.wounds)<len(returned.after.wounds):
            raise ValueError('Miracle life end cannot discard its preceding returned injuries')
        mutable={'treated','effect_resolved','healed'}
        for original,current in zip(returned.after.wounds,before.wounds):
            for item in fields(WoundRecord):
                if item.name not in mutable and not _same(getattr(original,item.name),getattr(current,item.name)):
                    raise ValueError('Miracle life end replaced an intrinsic returned injury source')
        return replace(before,dead=True)
    if before.wound_limit!=returned.after.wound_limit:
        raise ValueError('Miracle life end cannot replace its actual Profile Wound capacity')
    if type(before.defeat_cause) is ProfileMiracleLifeEndCause:
        raise ValueError('one returned Profile life cannot expire twice')
    return replace(before,defeated=True,defeat_cause=ProfileMiracleLifeEndCause(
        ending_id+':life-end:'+returned.spec.target_id))


@dataclass(frozen=True,slots=True)
class MiracleLifeEndTransition:
    returned:MorrReturnTransition
    before:CharacterInjuryState|ProfileInjuryState
    after:CharacterInjuryState|ProfileInjuryState
    ending_id:str

    def __post_init__(self):
        expected=_ended_body(self.returned,self.before,self.ending_id)
        _injury(self.after)
        if not _same(self.after,expected):
            raise ValueError('Miracle life end changed its actual body or fabricated additional harm')


def resolve_miracle_life_end(returned,before,ending_id)->MiracleLifeEndTransition:
    return MiracleLifeEndTransition(returned,before,_ended_body(returned,before,ending_id),ending_id)


def _ending(history):
    found=None
    for index,proof in enumerate(history):
        if type(proof) is not PcMiracleBattleEndProof:continue
        if found is not None:raise ValueError('one actual battle cannot end its returned lives twice')
        if not _same(proof.source.history,history[:index]):
            raise ValueError('Miracle battle end lost its actual full preceding history')
        # This reader does not admit a second battle journal. The native
        # event owner independently derives the complete ending and matches
        # all bodies/causes during cold replay. Authenticate the outcome
        # header here without recursively re-admitting that preceding battle.
        from towr.domain.pc_melee_result_models import PcMeleeOutcome
        expected=(PcMeleeOutcome.PARTY_DEFEATED if not proof.source.live_party else
            PcMeleeOutcome.OBJECTIVE_ACHIEVED if not proof.source.live_enemies else None)
        if (expected is None or type(proof.outcome) is not PcMeleeOutcome or proof.outcome is not expected
                or proof.id!=proof.source.source.id+':miracles:battle-end'):
            raise ValueError('Miracle ending changed its actual pre-expiry outcome or identity')
        found=proof
    return found


def pc_miracle_battle_outcome(state):
    """The pre-expiry terminal outcome survives any resulting new death."""
    if not getattr(state,'faith_actors',()):return None
    proof=_ending(state.history)
    return None if proof is None else proof.outcome


def _lifetimes(state):
    from towr.domain.pc_miracle_life_models import current_morr_return
    return tuple(actual for actor in (*state.source.pc_activation_order,*state.source.npc_activation_order)
        if (actual:=current_morr_return(state.history,actor)) is not None)


@dataclass(frozen=True,slots=True)
class PcMiracleBattleEndProof:
    source:PcMeleeState
    id:str=field(init=False)
    outcome:PcMeleeOutcome=field(init=False)
    lifetimes:tuple[tuple[PcMiracleProof,int],...]=field(init=False)
    targets:tuple[str,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import (
            PcMeleeState,PcMeleeOutcome,validate_pc_melee_state_source,validate_pc_melee_terminal,
        )
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        if type(self.source) is not PcMeleeState:
            raise TypeError('Miracle battle end retains its exact actual native terminal source')
        validate_pc_melee_state_source(self.source)
        if _ending(self.source.history) is not None:
            raise ValueError('the actual battle already ended its returned lives')
        lifetimes=_lifetimes(self.source)
        if not lifetimes:raise ValueError('Miracle battle end cannot invent a returned life')
        if self.source.pending or self.source.pending_wound is not None or self.source.magic_pending is not None:
            raise ValueError('Miracle battle end must wait for actual mandatory health work')
        if self.source.live_party and self.source.live_enemies:
            raise ValueError('a round budget is not the actual end of the last battle')
        outcome=PcMeleeOutcome.PARTY_DEFEATED if not self.source.live_party else PcMeleeOutcome.OBJECTIVE_ACHIEVED
        validate_pc_melee_terminal(self.source,outcome,None,_settling_miracles=True)
        targets=tuple(proof.returns[index].spec.target_id for proof,index in lifetimes
            if not _confirmed_dead(self.source,proof.returns[index].spec.target_id,
                pc_actor_injury(self.source,proof.returns[index].spec.target_id)))
        object.__setattr__(self,'id',self.source.source.id+':miracles:battle-end')
        object.__setattr__(self,'outcome',outcome)
        object.__setattr__(self,'lifetimes',lifetimes)
        object.__setattr__(self,'targets',targets)


def expected_pc_miracle_battle_end(state):
    from towr.domain.pc_unsteady_models import current_unsteady_fall
    if current_unsteady_fall(state) is not None:return None
    if not getattr(state,'faith_actors',()):return None
    if (_ending(state.history) is not None or not _lifetimes(state)
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.live_party and state.live_enemies):return None
    return PcMiracleBattleEndProof(state)


@dataclass(frozen=True,slots=True)
class MorrMiracleLifeEnd:
    proof:PcMiracleBattleEndProof
    target_id:str
    transition:MiracleLifeEndTransition=field(init=False)

    def __post_init__(self):
        if type(self.proof) is not PcMiracleBattleEndProof:
            raise TypeError('Morr Miracle life end retains its exact actual terminal proof')
        _id(self.target_id,'Morr expired returned hero')
        if self.target_id not in self.proof.targets:
            raise ValueError('Morr Miracle life end needs its actual still-living returned target')
        from towr.domain.pc_actor_models import pc_actor_injury
        actual,index=next((actual,index) for actual,index in self.proof.lifetimes
            if actual.returns[index].spec.target_id==self.target_id)
        object.__setattr__(self,'transition',resolve_miracle_life_end(actual.returns[index],
            pc_actor_injury(self.proof.source,self.target_id),self.proof.id))

    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def source_id(self):return self.proof.id+':life-end:'+self.target_id
    @property
    def previous_state(self):return self.transition.before
    @property
    def state(self):return self.transition.after
    @property
    def cause_key(self):return ('morr-miracle-life-end',self.source_id)
    @property
    def fatal(self):return True


def apply_pc_miracle_battle_end(before,proof,updates):
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.pc_morr_combat_models import settle_morr_contacts
    from towr.domain.pc_actor_models import pc_actor_character_body
    if (type(proof) is not PcMiracleBattleEndProof or proof.source is not before
            or not _same(proof,expected_pc_miracle_battle_end(before))):
        raise ValueError('Miracle battle end replaced its complete actual terminal before source')
    bank=list(updates.get('morr_protections',before.morr_protections))
    for target in proof.targets:
        receipt=MorrMiracleLifeEnd(proof,target)
        index=next((index for index,row in enumerate(bank) if row.target_id==target),None)
        if index is None:
            injury=receipt.state
        else:
            bank[index]=append_morr_mortality(bank[index],receipt)
            injury=bank[index].state
        updates['morr_protections']=tuple(bank)
        view=MorrPhysicalView(before,updates)
        terminal=pc_actor_character_body(view,target).terminal_body if type(injury) is CharacterInjuryState else ()
        put_morr_body(before,updates,target,injury=injury,terminal_body=terminal)
    updates['morr_protections']=tuple(bank)
    settle_morr_contacts(before,proof,updates)

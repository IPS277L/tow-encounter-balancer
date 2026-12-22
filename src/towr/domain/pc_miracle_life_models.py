"""C54 current-life and actual returned-body evidence.

Earlier death, injury and resource receipts remain in the full journal.
A returned body is not a healed-Wound restoration or a second actor.
"""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_terminal_wound_models import MorrTorsoOutcome
from towr.domain.injury_models import WoundEntryId

if TYPE_CHECKING:
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.faith_miracle_healing_models import MiracleHealingTransition
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult


def _actual_return(history,index,target):
    from towr.domain.pc_miracle_models import PcMiracleProof
    proof=history[index]
    if type(proof) is not PcMiracleProof:return None
    returns=proof.returns
    selected=next((position for position,row in enumerate(returns) if row.spec.target_id==target),None)
    if selected is None:return None
    if not _same(proof.source.history,history[:index]):
        raise ValueError('returned life lost its preceding full history')
    # Read the body's recorded lifetime; admission of the complete paid
    # intervention belongs to the native journal. This query is also used
    # while that same journal derives its bodies and mortality chronology.
    from towr.domain.faith_miracle_revival_models import MorrReturnTransition
    transition=returns[selected]
    if type(transition) is not MorrReturnTransition or not _same(transition,replace(transition)):
        raise ValueError('returned life changed its canonical recorded body transition')
    return proof,selected


def current_life_start(history,target):
    """Keep original indexes: other receipts authenticate full history prefixes."""
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_npc_necromancy_models import PcNecromancyHeal
    for index in range(len(history)-1,-1,-1):
        proof=history[index]
        if (type(proof) is PcMagicEffectProof and type(proof.result) is PcNecromancyHeal
                and proof.result.target_id==target and proof.result.revived):
            return index+1
        if _actual_return(history,index,target) is not None:return index+1
    return 0


def current_morr_return(history,target):
    start=max(0,current_life_start(history,target)-1)
    for index in range(len(history)-1,start-1,-1):
        actual=_actual_return(history,index,target)
        if actual is not None:return actual
    return None


def confirmed_current_death(state,target):
    """An actual cause of this life, with the current ward's decision first."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_npc_distraction_models import _confirmed_death_source
    protection=next((row for row in state.morr_protections if row.target_id==target),None)
    if protection is not None:
        if not protection.dead:return None
        if not protection.pending_causes:
            raise ValueError('confirmed Morr death needs its actual unresolved lethal cause')
        return protection.pending_causes[-1].source_id
    injury=pc_actor_injury(state,target)
    from towr.domain.injury_models import CharacterInjuryState
    if type(injury) is CharacterInjuryState and not injury.dead:return None
    return _confirmed_death_source(state.history,target)


def morr_return_forbidden(state,target):
    """PG159/C37's specific ban is not erased by a general GM body fact."""
    from towr.domain.faith_morr_miscast_models import MorrCatastrophicMiscast
    ledger=next((row for row in state.morr_protections if row.target_id==target),None)
    if ledger is not None and any(type(row) is MorrCatastrophicMiscast for row in ledger.entries):
        return True
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.injury_models import injury_is_defeated
    first=current_life_start(state.history,target)
    return any(type(proof) is PcMagicEffectProof and proof.task.target_id==target
        and proof.task.kind is PcMagicTaskKind.DEATH and proof.result is not None
        and proof.previous_injury is not None and not injury_is_defeated(proof.previous_injury)
        for proof in state.history[first:])


def returned_profile_function(state,target):
    """Profile anatomy has no Character terminal-body bank."""
    if not getattr(state,'faith_actors',()):return None
    actual=current_morr_return(state.history,target)
    if actual is None:return None
    proof,index=actual
    function=proof.returns[index].spec.body_function
    from towr.domain.pc_miracle_models import PcMiracleProof
    first=current_life_start(state.history,target)
    for event in state.history[first:]:
        if type(event) is PcMiracleProof:
            for recovery in event.recoveries:
                if recovery.spec.target_id==target and recovery.spec.body_function is not None:
                    function=recovery.spec.body_function
    return function


def returned_body_allows_actions(state,target):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body
    from towr.domain.injury_models import CharacterInjuryState
    if type(pc_actor_injury(state,target)) is CharacterInjuryState:
        from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
        return terminal_body_allows_actions(pc_actor_character_body(state,target))
    function=returned_profile_function(state,target)
    return function is None or function.conscious and function.voluntary_actions_allowed


def apply_morr_returns(before,proof,updates):
    from towr.domain.pc_miracle_models import miracle_recovered_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.injury_models import CharacterInjuryState
    for index,returned in enumerate(proof.returns):
        target=returned.spec.target_id
        view=MorrPhysicalView(before,updates)
        injury=miracle_recovered_injury(returned)
        # Retire the dead old-life owner. Its full death/contact ledger is
        # retained in proof.source, never reused as this body's live ward.
        updates['morr_protections']=tuple(row for row in view.morr_protections if row.target_id!=target)
        if type(injury) is CharacterInjuryState:
            body=returned_character_body(view,proof,index)
            from towr.domain.pc_terminal_equipment_models import project_terminal_equipment
            equipment=project_terminal_equipment(view,body)
            body=replace(body,**equipment.member_updates)
            if target in before.source.pc_activation_order:
                updates['party']=tuple(body if row.actor_id==target else row for row in view.party)
            else:
                from towr.domain.pc_npc_champion_models import npc_champion_updates
                updates.update(npc_champion_updates(view,target,body=body))
            updates.update(equipment.state_updates)
        else:
            from towr.domain.pc_miracle_equipment_models import project_returned_profile_equipment
            equipment=project_returned_profile_equipment(view,proof,index)
            updates.update(equipment.state_updates)
        clock=updates['round_state']
        present=target in tuple(row.entity_id for row in clock.participants)
        if present and target not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids):
            updates['round_state']=replace(clock,excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,target))


def returned_character_body(view,proof,index):
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.pc_miracle_models import miracle_recovered_injury,_repaired_body_facts
    returned=proof.returns[index]
    injury=miracle_recovered_injury(returned)
    body=pc_actor_character_body(view,returned.spec.target_id)
    injury,timed=returned_wound_clock(proof.source.history,body.actor_id,body.timed_wounds,
        injury,returned.independent_conditions,proof.source.round_state.round_number+1)
    return replace(body,injury=injury,body_facts=_repaired_body_facts(body,returned),
        timed_wounds=timed,
        terminal_body=(MorrReturnedBodyApplication(proof,index),))


def returned_wound_clock(history,target,timed,injury,independent,first_round):
    """PG190: an absent actor has not taken its next actual own turn.

    Keep the real Wound/effect IDs. A genuine closing turn already recorded
    while dead fulfils that deadline; otherwise C54 postpones the next turn
    to the returned actor's first eligible round, without inventing a turn.
    """
    from towr.domain.pc_melee_result_models import (
        PcWoundCompletionProof,PcEnduranceProof,PcTurnEndProof,PcIncapacitatedTurnEndProof,
    )
    from towr.domain.wound_expiry_models import expired_wound_body
    if type(first_round) is not int or first_round<1:
        raise ValueError('returned Wound clock retains its actual positive first eligible round')
    active=tuple(row for row in timed if row.effect in injury.active_wound_effects)
    expired=[];remaining=[]
    for row in active:
        origin=next((index for index,event in enumerate(history)
            if type(event) is PcWoundCompletionProof and event.completion.request_id==row.source_id
            or type(event) is PcEnduranceProof and event.request.test_id==row.source_id),None)
        if origin is None:raise ValueError('returned Wound deadline lost its actual original application')
        completed=any(type(event) in (PcTurnEndProof,PcIncapacitatedTurnEndProof)
            and event.result.completed_turn.actor_id==target
            and event.result.state.round_number>=row.deadline_round for event in history[origin+1:])
        if completed:expired.append(row.effect)
        else:remaining.append(replace(row,deadline_round=max(row.deadline_round,first_round)))
    return expired_wound_body(injury,tuple(expired),independent),tuple(remaining)


@dataclass(frozen=True,slots=True)
class MorrReturnedLifeSource:
    """Actual new-life admission for a later paid Stay Morr's Hand."""
    source:PcMeleeState
    target_id:str
    prayer:PcMorrPrayerResult

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('returned-life admission retains its complete actual native frame')
        # The native ward proof and the journal admit this preceding frame.
        # This mortality witness binds its living body to that same source;
        # rederiving a pure ledger is not another battle-admission boundary.
        if current_morr_return(self.source.history,self.target_id) is None:
            raise ValueError('returned-life admission requires its actual paid return')
        if confirmed_current_death(self.source,self.target_id) is not None:
            raise ValueError('a later ward cannot resurrect the newly dead life')
        from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
        if (type(self.prayer) is not PcMorrPrayerResult
                or not _same(self.prayer.source_request.source,self.source)
                or self.prayer.source_request.target_id!=self.target_id):
            raise ValueError('returned-life admission retains its actual newly paid ward and body price')
    @property
    def battle_id(self):return self.source.source.id
    @property
    def state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return (self.prayer.actor_injury if self.prayer.source_request.actor_id==self.target_id else
            pc_actor_injury(self.source,self.target_id))


@dataclass(frozen=True,slots=True)
class MorrReturnedBodyApplication:
    proof:PcMiracleProof
    return_index:int
    healing_history:tuple[tuple[str,MiracleHealingTransition],...]=()

    def __post_init__(self):
        from towr.domain.pc_miracle_models import PcMiracleProof
        if type(self.proof) is not PcMiracleProof:
            raise TypeError('returned body retains its exact typed intervention source')
        if type(self.return_index) is not int or not 0<=self.return_index<len(self.proof.returns):
            raise ValueError('returned body requires its exact actual outcome position')
        # This is physical anatomy, not another native journal owner. The
        # complete paid proof is admitted by PcMiracleProof and the journal;
        # cold replay also matches this body against that exact history.
        # Re-admitting the whole preceding battle on each hand query would
        # recursively execute unrelated source audits through every body.
        from towr.domain.faith_miracle_revival_models import MorrReturnTransition
        if type(self.transition) is not MorrReturnTransition or not _same(self.transition,replace(self.transition)):
            raise ValueError('returned anatomy replaced its actual canonical body transition')
        from towr.domain.faith_miracle_healing_models import MiracleHealingTransition
        if type(self.healing_history) is not tuple:
            raise TypeError('returned body retains immutable actual later recovery sources')
        ids=set()
        for pair in self.healing_history:
            if (type(pair) is not tuple or len(pair)!=2 or type(pair[0]) is not str or not pair[0].strip()
                    or type(pair[1]) is not MiracleHealingTransition or not _same(pair[1],replace(pair[1]))):
                raise TypeError('returned body recovery retains exact intervention and physical result')
            if pair[0] in ids or pair[1].spec.target_id!=self.target_id:
                raise ValueError('returned body cannot repeat a recovery or borrow another patient')
            ids.add(pair[0])
    @property
    def transition(self):return self.proof.returns[self.return_index]
    @property
    def target_id(self):return self.transition.spec.target_id
    @property
    def id(self):return self.proof.id+':life:'+self.target_id
    @property
    def first_round(self):return self.proof.source.round_state.round_number+1
    @property
    def current_facts(self):return self
    @property
    def function(self):
        return next((healing.spec.body_function for _,healing in reversed(self.healing_history)
            if healing.spec.body_function is not None),self.transition.spec.body_function)
    @property
    def conscious(self):return self.function.conscious
    @property
    def usable_hands(self):return self.function.usable_hands
    @property
    def voluntary_actions_allowed(self):return self.function.voluntary_actions_allowed
    @property
    def voluntary_movement_allowed(self):return self.function.voluntary_movement_allowed
    @property
    def limb_sources(self):
        regrown={limb for _,healing in self.healing_history for limb in healing.spec.regrown_limbs}
        return tuple((sequence,limb) for sequence,limb in self.transition.limb_sources
            if limb not in (*self.transition.spec.regrown_limbs,*regrown)
            and self.transition.after.wounds[sequence-1].entry_id in (WoundEntryId.APPALLING_STRIKE,WoundEntryId.BISECTION))
    @property
    def severed_limbs(self):return tuple(limb for _,limb in self.limb_sources)
    @property
    def crushed_limbs(self):return ()
    @property
    def torso(self):return MorrTorsoOutcome.NONE
    @property
    def body_destroyed(self):return False
    @property
    def head_severed(self):return False

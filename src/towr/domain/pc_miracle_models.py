"""One concrete divine intervention, actual bodies and lifetime expenditure.

No Prayer/Test is fabricated. A GM-priced ordinary intervention closes its
own real Improvise slot; a GM-priced free intervention never creates one.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MIRACLE_RULE_ID
from towr.domain.faith_models import MiracleUse
from towr.domain.faith_prayer_test_models import _same
from towr.domain.turn_models import (
    CombatActionDeclaration,CombatActionKind,ImproviseKind,ActionExecutionReceipt,
    CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.faith_miracle_healing_models import MiracleHealingTransition
    from towr.domain.faith_miracle_revival_models import MorrReturnTransition
    from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival
    from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
    from towr.domain.turn_models import CombatRoundState,CombatTurnStartResult,CombatActionSlotResult


class MiracleUnavailable(ValueError):
    """A valid scene permission has no legal useful invocation in this frame."""


def miracle_declaration():
    return CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.ABILITY,
        improvise_approach_id=MIRACLE_RULE_ID)


def _lost_limb_sources(body):
    from towr.domain.faith_terminal_wound_models import MorrLimb
    from towr.domain.pc_heavy_wound_models import PcBodyFactKind as K
    result=[]
    for fact in body.body_facts:
        if fact.kind not in (K.LOST_ARM,K.LOST_LEG):continue
        limb=MorrLimb(fact.side.value+('_arm' if fact.kind is K.LOST_ARM else '_leg'))
        result.append((fact.wound_sequence,limb))
    for entry in body.terminal_body:
        from towr.domain.pc_miracle_life_models import MorrReturnedBodyApplication
        if type(entry) is MorrReturnedBodyApplication:
            result.extend(entry.limb_sources)
            continue
        result.extend((entry.wound_sequence,limb) for limb in entry.current_facts.severed_limbs)
    return tuple(result)


def _independent_recovery_conditions(state,target,recovery,*,profile_wound_conditions=frozenset()):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import ProfileInjuryState
    if type(pc_actor_injury(state,target)) is ProfileInjuryState:
        # Healing a profile point is not a standard Recover action. Its
        # independent Conditions are not erased as an incidental HP change.
        from towr.domain.pc_prayer_effect_models import _independent_conditions
        independent=(pc_actor_injury(state,target).conditions.conditions-profile_wound_conditions
            | _independent_conditions(state,target))
    else:
        from towr.domain.pc_prayer_effect_models import _independent_conditions
        independent=_independent_conditions(state,target)
    protection=next((row for row in state.morr_protections if row.target_id==target),None)
    if (recovery.body_function is not None and recovery.body_function.conscious and protection is not None
            and protection.consciousness_fact is not None and not protection.consciousness_fact.conscious):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_prayer_effect_models import _independent_nonconscious_conditions
        external=_independent_nonconscious_conditions(state,target)
        if Condition.DEFENCELESS not in external:independent=independent-frozenset((Condition.DEFENCELESS,))
    return independent


def _prepare_recovery(state,actor,permission,identifier):
    from towr.domain.pc_miracle_patient_models import (
        miracle_patient_ids,miracle_patient_present,miracle_profile_wound_conditions,
    )
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.faith_miracle_healing_models import resolve_shallya_miracle_recovery
    for target in miracle_patient_ids(state,actor,permission):
        if not miracle_patient_present(state,target):continue
        before=pc_actor_injury(state,target)
        if _confirmed_dead(state,target,before):continue
        recovery=(permission if permission.patient_source is None else
            replace(permission,target_id=target,patient_source=None))
        limbs=(_lost_limb_sources(pc_actor_character_body(state,target))
            if type(before) is CharacterInjuryState else ())
        profile_conditions=miracle_profile_wound_conditions(state,target)
        independent=_independent_recovery_conditions(state,target,recovery,profile_wound_conditions=profile_conditions)
        try:
            healing=resolve_shallya_miracle_recovery(recovery,before,
                independent,tuple(limb for _,limb in limbs),limb_sources=limbs,
                profile_wound_conditions=profile_conditions)
            if type(before) is CharacterInjuryState:
                body=pc_actor_character_body(state,target)
                _restored_character_body(body,healing,miracle_recovered_injury(healing),body.terminal_body,identifier)
        except ValueError:
            # The permission and whole native source are already admitted.
            # A matching source can exist before the selected injury does.
            continue
        return healing
    raise MiracleUnavailable('this confirmed recovery has no actual present living patient with matching injuries')


def _values(state,actor,offer):
    from towr.domain.pc_melee_result_models import (
        PcMeleeState,validate_pc_melee_state_source,pc_melee_next_actor,pc_melee_action_id,_ready,
    )
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.condition_models import Condition
    from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
    from towr.domain.faith_miracle_healing_models import resolve_shallya_miracle_recovery
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
    if type(state) is not PcMeleeState or type(offer) is not FaithMiracleOffer or not _same(offer,replace(offer)):
        raise TypeError('Miracle retains its exact native before frame and canonical GM offer')
    validate_pc_melee_state_source(state);_ready(state)
    if not state.live_party or not state.live_enemies:
        raise MiracleUnavailable('a Miracle cannot reopen the actual terminal encounter outcome')
    from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss
    from towr.domain.pc_shield_models import expected_pc_shield_drop
    from towr.domain.pc_npc_shield_models import expected_npc_shield_drop
    from towr.domain.pc_mount_models import expected_pc_dismount
    from towr.domain.pc_companion_departure_models import expected_companion_departure
    from towr.domain.pc_companion_landing_models import expected_companion_landing
    from towr.domain.pc_monster_landing_models import expected_monster_landing
    from towr.domain.pc_falling_models import expected_pc_falling_request,falling_acknowledgement_source
    for query in (expected_briarroot_weapon_loss,expected_pc_shield_drop,expected_npc_shield_drop,expected_pc_dismount,
            expected_companion_departure,expected_companion_landing,expected_monster_landing,expected_pc_falling_request,falling_acknowledgement_source):
        if query(state) is not None:
            raise MiracleUnavailable('settle the actual mandatory item or mount consequence before invoking a Miracle')
    from towr.domain.pc_justice_models import pc_justice_pending_effect,pc_justice_defeated_actor_ids
    if pc_justice_pending_effect(state) is not None or actor in pc_justice_defeated_actor_ids(state):
        raise ValueError('Miracle cannot skip an actual Justice consequence or undo its scenario defeat')
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    if context is None or not any(_same(offer,row) for row in context.miracle_offers):
        raise ValueError('Miracle needs its actual declared scene offer')
    owner=actor_faith(state,actor)
    if (owner is None or not owner.observance.benefits_active
            or owner.observance.miracles.access.deity is not offer.deity
            or owner.observance.miracles.access.available_miracles<1):
        raise MiracleUnavailable('Miracle needs actual active Faith, its own deity and an unspent lifetime use')
    if offer.actor_ids and actor not in offer.actor_ids:
        raise ValueError('this actual GM intervention is not offered to that actor')
    if owner.current_consciousness is not None and not owner.current_consciousness.conscious:
        raise MiracleUnavailable('an unconscious owner cannot intentionally invoke this own-turn Miracle')
    injury=pc_actor_injury(state,actor)
    if (_confirmed_dead(state,actor,injury) or injury.conditions.has(Condition.DEFENCELESS)
            or injury.conditions.has(Condition.BROKEN)):
        raise MiracleUnavailable('a dead, Defenceless or compulsory fleeing actor cannot invoke this own-turn Miracle')
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    if not returned_body_allows_actions(state,actor):
        raise MiracleUnavailable('the actual terminal body cannot invoke this own-turn Miracle')
    turn=state.round_state.active_turn
    if turn is None and pc_melee_next_actor(state)!=actor or turn is not None and turn.actor_id!=actor:
        raise ValueError('Miracle retains its actual own turn and actor priority')
    if turn is not None and any(not slot.closed for slot in turn.action_slots):
        raise ValueError('Miracle cannot replace an unfinished reserved action')
    identifier=pc_melee_action_id(state,actor)+':miracle:'+offer.id+':'+str(len(owner.observance.miracles.uses)+1)
    start=None
    clock=state.round_state
    if turn is None:
        start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',clock,actor))
        clock=start.state
        # A prospective real start may make the Pegasus landing due. Commit
        # that ordinary start and compulsory movement before any voluntary
        # Miracle can heal W1 away; this read-only view grants neither event.
        from towr.domain.pc_companion_landing_models import companion_landing_after_turn_start
        if companion_landing_after_turn_start(state,start) is not None:
            raise MiracleUnavailable('start the actual turn and settle compulsory Pegasus landing before a Miracle')
    reservation=None
    if offer.cost is MiracleCost.ACTION:
        try:
            reservation=reserve_combat_action_slot(CombatActionSlotRequest(identifier+':reserve',clock,actor,
                miracle_declaration(),ActionSlotGrant.STANDARD))
        except ValueError as error:
            raise MiracleUnavailable('the actual ordinary action is unavailable for this GM-priced Miracle') from error
        slot=reservation.slot
        execution=ActionExecutionReceipt(identifier,MIRACLE_RULE_ID,identifier,identifier,actor,
            clock.round_number,slot.index,slot.declaration)
        executed=replace(slot,execution=execution)
        clock=replace(reservation.state,active_turn=replace(reservation.state.active_turn,
            action_slots=tuple(executed if row.index==slot.index else row for row in reservation.state.active_turn.action_slots)))
    actor_injury=(pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,())
        if offer.cost is MiracleCost.ACTION else injury)
    # Outcomes use the real post-action body, without an unvalidated frame.
    from towr.domain.pc_drowned_prayer_models import _put_injury
    changes={};_put_injury(state,changes,actor,actor_injury)
    view=MorrPhysicalView(state,changes)
    transitions=[]
    for recovery in offer.recoveries:
        healing=_prepare_recovery(view,actor,recovery,identifier)
        if any(row.spec.target_id==healing.spec.target_id for row in transitions):
            raise MiracleUnavailable('one Miracle cannot recover the same actual body through two permissions')
        transitions.append(healing)
    from towr.domain.faith_miracle_revival_models import resolve_morr_miracle_return
    from towr.domain.pc_miracle_life_models import confirmed_current_death,morr_return_forbidden
    returns=[]
    for restoration in offer.returns:
        target=restoration.target_id
        before=pc_actor_injury(view,target)
        death_source=confirmed_current_death(view,target)
        if death_source is None:
            raise MiracleUnavailable('Morr returns only a confirmed dead recipient of this actual life')
        if morr_return_forbidden(view,target):
            raise MiracleUnavailable('PG159 Catastrophic Death cannot be overridden by a general restored-body offer')
        limbs=(_lost_limb_sources(pc_actor_character_body(view,target))
            if type(before) is CharacterInjuryState else ())
        try:
            returned=resolve_morr_miracle_return(restoration,before,
                _independent_recovery_conditions(view,target,restoration),
                tuple(limb for _,limb in limbs),limb_sources=limbs,death_source_id=death_source)
        except ValueError as error:
            raise MiracleUnavailable('this confirmed return does not match the actual fallen body') from error
        returns.append(returned)
    from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival
    from towr.domain.pc_actor_models import pc_actor_side
    reinforcements=[];arrival_field=state.battlefield
    for spec in offer.reinforcements:
        arrival=MiracleReinforcementArrival(spec,identifier,state.source.id,actor,
            pc_actor_side(state,actor),arrival_field,state.round_state.round_number)
        reinforcements.append(arrival)
        arrival_field=arrival.battlefield_after
    from towr.domain.pc_reinforcement_arrival_models import validate_pc_reinforcement_arrivals
    validate_pc_reinforcement_arrivals(state,tuple(reinforcements))
    payment=MiracleUse(identifier+':use',actor,state.source.id,identifier,offer.id,True,owner.observance.miracles.access)
    # The canonical resource ledger validates before acceptance. Nothing in
    # a failed preparation mutates the original frame or consumes its use.
    replace(owner.observance,entries=(*owner.observance.entries,payment))
    return identifier,start,reservation,clock,actor_injury,tuple(transitions),tuple(returns),tuple(reinforcements),payment


@dataclass(frozen=True,slots=True)
class PcMiracleProof:
    source:PcMeleeState
    actor_id:str
    offer:FaithMiracleOffer
    id:str=field(init=False)
    turn_start:CombatTurnStartResult|None=field(init=False)
    reservation:CombatActionSlotResult|None=field(init=False)
    round_state:CombatRoundState=field(init=False)
    actor_injury:CharacterInjuryState|ProfileInjuryState=field(init=False)
    recoveries:tuple[MiracleHealingTransition,...]=field(init=False)
    returns:tuple[MorrReturnTransition,...]=field(init=False)
    reinforcements:tuple[MiracleReinforcementArrival,...]=field(init=False)
    payment:MiracleUse=field(init=False)

    def __post_init__(self):
        values=_values(self.source,self.actor_id,self.offer)
        for name,value in zip(('id','turn_start','reservation','round_state','actor_injury','recoveries','returns','reinforcements','payment'),values,strict=True):
            object.__setattr__(self,name,value)


def build_pc_miracle(state,actor_id,offer_id):
    context=state.source.battlefield.faith_context
    offer=next((row for row in context.miracle_offers if row.id==offer_id),None)
    if offer is None:raise ValueError('unknown actual GM Miracle offer')
    return PcMiracleProof(state,actor_id,offer)


def select_pc_miracle(state,actor_id,*,free_only=False):
    """Choose a useful available whole intervention from actual GM offers.

    This is also the finite selection seam for general Faith execution;
    unfinished Faith admission is not opened by exposing the query.
    """
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.pc_melee_result_models import pc_melee_next_actor
    if type(free_only) is not bool:raise TypeError('Miracle cost filter requires an exact bool')
    owner=actor_faith(state,actor_id)
    if owner is None or not owner.observance.benefits_active or not owner.observance.miracles.access.available_miracles:
        return None
    turn=state.round_state.active_turn
    if turn is None and pc_melee_next_actor(state)!=actor_id or turn is not None and turn.actor_id!=actor_id:return None
    if state.pending or state.pending_wound is not None:return None
    if not state.live_party or not state.live_enemies:return None
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    if context is None:return None
    candidates=[]
    for offer in context.miracle_offers:
        if free_only and offer.cost is not MiracleCost.FREE:continue
        if offer.deity is not owner.observance.miracles.access.deity or offer.actor_ids and actor_id not in offer.actor_ids:continue
        try:proof=PcMiracleProof(state,actor_id,offer)
        except MiracleUnavailable:continue
        # Compare actual repaired disability and injuries. Never inspect a
        # future roll, reserve Fate or run another Monte Carlo search here.
        from towr.domain.condition_models import Condition
        terminal=sum(row.before.wounds[sequence-1].table_total>=24 for row in proof.recoveries
            for sequence in row.spec.wound_sequences)
        critical=sum(row.before.conditions.has(Condition.CRITICALLY_INJURED)
            and not row.after.conditions.has(Condition.CRITICALLY_INJURED) for row in proof.recoveries)
        limbs=sum(len(row.spec.regrown_limbs) for row in proof.recoveries)
        wounds=sum(len(row.spec.wound_sequences)+row.spec.profile_wounds for row in proof.recoveries)
        severity=sum(row.before.wounds[sequence-1].table_total for row in proof.recoveries
            for sequence in row.spec.wound_sequences)
        score=(len(proof.returns),terminal,critical,len(proof.reinforcements),limbs,wounds,severity,int(offer.cost is MiracleCost.FREE))
        candidates.append((score,proof))
    return max(candidates,key=lambda row:row[0])[1] if candidates else None


@dataclass(frozen=True,slots=True)
class PcMiracleConsciousnessSource:
    """Derived body fact from an executed Miracle, never a new GM command."""
    proof:PcMiracleProof
    target_id:str

    def __post_init__(self):
        if type(self.proof) is not PcMiracleProof or not _same(self.proof,replace(self.proof)):
            raise TypeError('Miracle consciousness retains its full actual intervention')
        if not any(row.spec.target_id==self.target_id and row.spec.body_function is not None for row in (*self.proof.recoveries,*self.proof.returns)):
            raise ValueError('Miracle consciousness needs its actual explicit recovered body function')
    @property
    def id(self):return self.proof.id+':consciousness:'+self.target_id
    @property
    def after_step_count(self):return len(self.proof.source.history)
    @property
    def fact(self):
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        recovery=next(row for row in (*self.proof.recoveries,*self.proof.returns) if row.spec.target_id==self.target_id)
        return FaithConsciousnessFact(self.id,self.target_id,recovery.spec.body_function.conscious)


def miracle_recovered_injury(healing):
    from towr.domain.condition_models import Condition
    from towr.domain.injury_models import CharacterInjuryState,WoundConditionEffect
    function=healing.spec.body_function
    injury=healing.after
    if function is None:return injury
    if not function.conscious:return replace(injury,conditions=injury.conditions.with_condition(Condition.DEFENCELESS))
    retained=Condition.DEFENCELESS in healing.independent_conditions or (
        type(injury) is CharacterInjuryState and any(type(row) is WoundConditionEffect
            and row.condition is Condition.DEFENCELESS for row in injury.active_wound_effects))
    return injury if retained else replace(injury,conditions=injury.conditions.without_condition(Condition.DEFENCELESS))


def _repaired_body_facts(body,healing):
    from towr.domain.pc_heavy_wound_models import PcBodyFactKind as K
    from towr.domain.faith_terminal_wound_models import MorrLimb
    selected=set(healing.spec.wound_sequences)
    def keep(fact):
        if fact.wound_sequence not in selected:return True
        if fact.kind in (K.LOST_ARM,K.LOST_LEG):
            limb=MorrLimb(fact.side.value+('_arm' if fact.kind is K.LOST_ARM else '_leg'))
            return limb not in healing.spec.regrown_limbs
        return False
    return tuple(row for row in body.body_facts if keep(row))


def _restored_character_body(body,healing,injury,terminal,intervention_id):
    from towr.domain.faith_morr_miracle_models import MorrTerminalMiracleRestoration
    selected=set(healing.spec.wound_sequences)
    from towr.domain.pc_miracle_life_models import MorrReturnedBodyApplication
    retained=[]
    for row in terminal:
        if type(row) is MorrReturnedBodyApplication:
            retained.append(replace(row,healing_history=(*row.healing_history,(intervention_id,healing)))
                if healing.spec.body_function is not None else row)
        elif row.wound_sequence in selected:
            retained.append(replace(row,restoration=MorrTerminalMiracleRestoration(row.facts,healing,row.wound_sequence,
                previous_restoration=row.restoration)))
        else:retained.append(row)
    terminal=tuple(retained)
    result=replace(body,injury=injury,body_facts=_repaired_body_facts(body,healing),
        timed_wounds=tuple(row for row in body.timed_wounds if row.effect in injury.active_wound_effects),
        terminal_body=terminal)
    function=healing.spec.body_function
    if function is not None and not terminal:
        from towr.domain.pc_heavy_wound_models import usable_hands
        from towr.domain.weapon_inventory_models import WeaponGrip
        hands=tuple(WeaponGrip(hand.value) for hand in usable_hands(result))
        if (set(function.usable_hands)!=set(hands)
                or function.voluntary_actions_allowed!=function.conscious
                or function.voluntary_movement_allowed!=function.conscious):
            raise ValueError('nonterminal recovered function must match its actual repaired anatomy and consciousness')
    return result


def apply_pc_miracle(before,proof,updates):
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body,pc_actor_npc_update
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_miracle_models import MorrMiracleHealing
    if type(proof) is not PcMiracleProof or proof.source is not before or not _same(proof,replace(proof)):
        raise ValueError('Miracle replaced its complete actual preceding source or derived result')
    actor=proof.actor_id
    bank=list(updates['morr_protections'])
    for index,ledger in enumerate(bank):
        if ledger.target_id==actor and proof.offer.cost is MiracleCost.ACTION and type(ledger.state) is CharacterInjuryState:
            bank[index]=append_morr_mortality(ledger,MorrBodyUse(proof.id+':body-use',actor,ledger.state,
                MorrBodyUseKind.MIRACLE,(),pc_actor_character_body(before,actor).body_facts))
    updates['morr_protections']=tuple(bank)
    put_morr_body(before,updates,actor,injury=proof.actor_injury,
        terminal_body=pc_actor_character_body(before,actor).terminal_body if type(proof.actor_injury) is CharacterInjuryState else ())
    updates['round_state']=proof.round_state
    from towr.domain.pc_reinforcement_models import apply_pc_reinforcements
    apply_pc_reinforcements(before,proof,updates)
    for index,healing in enumerate(proof.recoveries):
        target=healing.spec.target_id
        view=MorrPhysicalView(before,updates)
        injury=miracle_recovered_injury(healing)
        bank=list(updates['morr_protections'])
        protected=next((row for row in bank if row.target_id==target),None)
        if protected is not None:
            protected=append_morr_mortality(protected,MorrMiracleHealing(proof,index))
            bank=[protected if row.target_id==target else row for row in bank]
            injury=protected.state
        updates['morr_protections']=tuple(bank)
        if type(injury) is CharacterInjuryState:
            body=pc_actor_character_body(view,target)
            from towr.domain.pc_terminal_body_models import retain_returned_body
            terminal=(retain_returned_body(body,protected.terminal_wounds)
                if protected is not None else body.terminal_body)
            body=_restored_character_body(body,healing,injury,terminal,proof.id)
            if target in before.source.pc_activation_order:
                updates['party']=tuple(body if row.actor_id==target else row for row in view.party)
            else:
                from towr.domain.pc_npc_champion_models import npc_champion_updates
                updates.update(npc_champion_updates(view,target,body=body))
        else:updates.update(pc_actor_npc_update(view,target,injury=injury))
    from towr.domain.pc_miracle_life_models import apply_morr_returns
    apply_morr_returns(before,proof,updates)
    from towr.domain.pc_faith_models import fold_pc_faith_actors
    updates['faith_actors']=fold_pc_faith_actors(before.source,(*before.history,proof))

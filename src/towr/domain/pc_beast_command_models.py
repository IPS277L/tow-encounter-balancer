"""Actual accepted beast commands; execution remains on the beast's own turn.

Queries retain the paid source and its declared finite goal. Replacing or
ending a command never reactivates an older order, and no query changes sides.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_beast_goal_models import BeastCommandBinding,BeastGoalKind
from towr.domain.faith_world_models import world_id,world_source
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeOutcome,PcCriticalProof
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.turn_models import CombatTurnEndResult
    from towr.domain.pc_profile_critical_models import PcProfileCriticalProof


def _world(state):
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    return None if context is None else context.world


def validate_beast_arrival_offers(scene,actor_ids):
    world=None if scene.faith_context is None else scene.faith_context.world
    if world is None:return
    for offer in world.beast_orders:
        selectors=(offer.beast_arrival_source,*(goal.target_arrival_source for goal in
            (offer.combat_goal,offer.misunderstood_goal) if goal is not None))
        for selector in selectors:
            if selector is not None:selector.validate_scene(scene,actor_ids)


def bound_beast_offer(state,offer):
    """Resolve the actual physical occurrence before any action or Test."""
    selector=offer.beast_arrival_source
    goals=(offer.combat_goal,offer.misunderstood_goal)
    if selector is None and not any(goal is not None and goal.target_arrival_source is not None for goal in goals):
        return offer
    beast=offer.beast_id if selector is None else selector.actor(state)
    if beast is None:return None
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    live=set(pc_combatant_actor_ids(state))
    if beast not in live:return None
    resolved=[]
    for goal in goals:
        if goal is not None:
            target_selector=goal.target_arrival_source
            target=goal.target_id if target_selector is None else target_selector.actor(state)
            if target_selector is not None:
                if target not in live or target==beast:return None
                goal=replace(goal,target_id=target,target_arrival_source=None)
            if target is not None and target==beast:return None
            if target is not None and target not in live:return None
        resolved.append(goal)
    return replace(offer,beast_id=beast,beast_arrival_source=None,
        combat_goal=resolved[0],misunderstood_goal=resolved[1])


def validate_pc_beast_offer(state,offer):
    """Admit actual combat actors/Zones before a Willpower Test is rolled."""
    from towr.domain.faith_world_context_models import BeastCommandOffer
    world_source(offer,BeastCommandOffer)
    offer=bound_beast_offer(state,offer)
    if offer is None:raise ValueError('beast command requires its actual arrived and available bodies')
    if offer.combat_goal is None:return
    from towr.domain.pc_actor_models import pc_active_actor_ids
    actors=(*state.source.pc_activation_order,*state.source.npc_activation_order,*pc_active_actor_ids(state))
    from towr.domain.pc_actor_models import pc_companion
    if (offer.beast_id not in actors and pc_companion(state,offer.beast_id) is None) or state.battlefield is None:
        raise ValueError('combat beast goal requires an actual initial combatant or known mount body and battlefield')
    zones=state.battlefield.spatial.graph.zone_ids
    for goal in (offer.combat_goal,offer.misunderstood_goal):
        if goal is None:continue
        if goal.target_id is not None and goal.target_id not in actors:
            raise ValueError('beast goal requires its actual combat actor')
        zone=goal.zone_id if goal.exit is None else goal.exit.zone_id
        if zone is not None and zone not in zones:
            raise ValueError('beast goal needs a declared existing scene Zone or exit')
        if goal.exit is not None:
            from towr.domain.faith_beast_goal_models import validate_beast_exit_path
            validate_beast_exit_path(goal.exit,state.source.battlefield.faith_context.portal_scene)


def available_beast_offers(state, actor):
    """Only unambiguous resolved declarations may spend this actor's Prayer."""
    world = _world(state)
    if world is None:
        return ()
    offers = tuple((row, bound) for row in world.beast_orders if actor in row.accessible_actor_ids
        and (bound := bound_beast_offer(state, row)) is not None)
    keys = [(row.beast_id, row.intended_order_id) for _,row in offers]
    if len(set(keys)) != len(keys):
        raise ValueError('beast orders resolve to duplicate actual body and order identity')
    return offers


def _beast_offer_pair(state,result):
    """Bind the actual original declaration at its recorded paid boundary."""
    world=_world(state)
    if world is None:raise ValueError('beast command lost its actual declared world source')
    if result.source.activation.battle_id!=state.source.id:
        raise ValueError('beast command belongs to another actual native battle')
    order=result.order
    actor=result.source.activation.actor_id
    offers=tuple((declared,row) for declared,row in available_beast_offers(state, actor)
        if row.intended_order_id==order.intended_order_id and row.beast_id==order.beast_id)
    if len(offers)!=1:raise ValueError('beast command needs its unique actual declared offer')
    BeastCommandBinding(result,offers[0][1])
    return offers[0]


def pc_beast_offer(state,result):
    return _beast_offer_pair(state,result)[1]


def declared_beast_offer(state,result):
    return _beast_offer_pair(state,result)[0]


def _latest(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect
    from towr.domain.faith_world_prayer_models import LordOfTheWildResult
    latest={}
    for proof in state.history:
        if (type(proof) is PcPrayerEffectProof and type(proof.effect) is PcWorldPrayerEffect
                and type(proof.effect.effect) is LordOfTheWildResult):
            result=proof.effect.effect
            if result.accepted_order_id is not None:
                binding=BeastCommandBinding(result,pc_beast_offer(proof.action.source_request.source,result))
                latest[binding.beast_id]=binding
    return latest


def _still_lawful(state,binding):
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind
    original=binding.result.source.observance
    owner=actor_faith(state,original.source.actor_id)
    if owner is None:raise ValueError('beast command lost its actual paid Faith owner')
    current=owner.observance
    if current.source!=original.source or not _same(current.entries[:len(original.entries)],original.entries):
        raise ValueError('beast command replaced its actual paid observance prefix')
    return current.benefits_active and not any(type(row) is FaithObservanceEvent
        and row.kind in (FaithObservanceKind.BREACH,FaithObservanceKind.PERMANENT_LOSS)
        for row in current.entries[len(original.entries):])


def _spectral_body_ended(state, binding, actor):
    scene = state.source.battlefield
    if scene is None or not scene.spectral_steeds:
        return False
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    for proof in reversed(state.history):
        if (type(proof) is PcPrayerEffectProof
                and proof.action.prayer.source_request.activation.instance_id == binding.instance_id):
            return False
        if (type(proof) is PcSpectralEnd and proof.disappears
                and proof.arrival.companion.snapshot.state.actor_id == actor):
            return True
    return False


def beast_goal_target_present(state, binding):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    return (binding.goal.target_id in pc_combatant_actor_ids(state)
        and not _spectral_body_ended(state, binding, binding.goal.target_id))


def pc_beast_commands(state)->tuple[BeastCommandBinding,...]:
    ended={proof.instance_id for proof in state.history if type(proof) is PcBeastCommandCompletionProof}
    if any(type(proof) is PcBeastBattleEndProof for proof in state.history):return ()
    return tuple(binding for binding in _latest(state).values()
        if binding.goal is not None and binding.instance_id not in ended
        and not _spectral_body_ended(state, binding, binding.beast_id)
        and _still_lawful(state,binding))


def pc_beast_command(state,beast_id)->BeastCommandBinding|None:
    world_id(beast_id,'actual commanded beast')
    return next((row for row in pc_beast_commands(state) if row.beast_id==beast_id),None)


def _fulfilled(state,binding):
    goal=binding.goal
    if goal is None:return False
    if goal.kind is BeastGoalKind.MOVE:
        return any(row.entity_id == binding.beast_id and row.zone_id == goal.zone_id
            for row in state.battlefield.spatial.placements)
    if goal.kind is BeastGoalKind.ATTACK:
        return not beast_goal_target_present(state, binding)
    if goal.kind is BeastGoalKind.LEAVE:
        return binding.beast_id in pc_beast_departed_actor_ids(state)
    return False


@dataclass(frozen=True,slots=True)
class PcBeastCommandCompletionProof:
    source:'PcMeleeState'
    beast_id:str
    instance_id:str
    binding:BeastCommandBinding=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        if type(self.source) is not PcMeleeState:
            raise TypeError('beast goal completion requires its complete actual native frame')
        validate_pc_melee_state_source(self.source)
        world_id(self.beast_id,'completed beast goal actor');world_id(self.instance_id,'completed beast goal source')
        binding=pc_beast_command(self.source,self.beast_id)
        if binding is None or binding.instance_id!=self.instance_id or not _fulfilled(self.source,binding):
            raise ValueError('beast goal was not actually fulfilled by this current command')
        object.__setattr__(self,'binding',binding)

    @property
    def id(self):return self.instance_id+':beast-goal-complete'


def expected_beast_command_completion(state,beast_id):
    binding=pc_beast_command(state,beast_id)
    return (PcBeastCommandCompletionProof(state,beast_id,binding.instance_id)
        if binding is not None and _fulfilled(state,binding) else None)


@dataclass(frozen=True,slots=True)
class PcBeastBattleEndProof:
    source:'PcMeleeState'
    outcome:'PcMeleeOutcome'

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeOutcome,validate_pc_melee_state_source
        if type(self.source) is not PcMeleeState:
            raise TypeError('beast battle end requires its actual complete native frame')
        validate_pc_melee_state_source(self.source)
        if type(self.outcome) is not PcMeleeOutcome or self.outcome not in (
                PcMeleeOutcome.OBJECTIVE_ACHIEVED,PcMeleeOutcome.PARTY_DEFEATED):
            raise ValueError('round limits and unsupported paths do not end beast commands')
        if self.outcome is PcMeleeOutcome.PARTY_DEFEATED:
            valid=not self.source.live_party
        else:valid=bool(self.source.live_party) and not self.source.live_enemies
        if not valid or not _latest(self.source) or any(type(row) is PcBeastBattleEndProof for row in self.source.history):
            raise ValueError('beast command battle end needs its actual first combat outcome')
        from towr.domain.pc_melee_result_models import validate_pc_melee_terminal
        validate_pc_melee_terminal(self.source,self.outcome,None,_settling_prayers=True,
            _settling_summons=True,_settling_miracles=True,_settling_reinforcements=True)

    @property
    def id(self):return self.source.source.id+':beast-battle-end'


@dataclass(frozen=True,slots=True)
class PcBeastAttackCommand:
    source:'PcMeleeState'
    actor_id:str
    target_id:str
    binding:BeastCommandBinding=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        if type(self.source) is not PcMeleeState:
            raise TypeError('commanded Attack requires its complete actual native source')
        validate_pc_melee_state_source(self.source)
        world_id(self.actor_id,'commanded attacker');world_id(self.target_id,'commanded target')
        binding=pc_beast_command(self.source,self.actor_id)
        if (binding is None or binding.goal.kind is not BeastGoalKind.ATTACK
                or binding.goal.target_id!=self.target_id or _fulfilled(self.source,binding)):
            raise ValueError('Attack cannot borrow another beast command or choose another target')
        turn=self.source.round_state.active_turn
        if turn is None or turn.actor_id!=self.actor_id:
            raise ValueError('a beast command grants no out-of-turn Attack')
        object.__setattr__(self,'binding',binding)


def pc_beast_attack_command(state,beast_id,target_id):
    binding=pc_beast_command(state,beast_id)
    if (binding is None or binding.goal.kind is not BeastGoalKind.ATTACK
            or binding.goal.target_id!=target_id or _fulfilled(state,binding)):return None
    return PcBeastAttackCommand(state,beast_id,target_id)


def beast_charge_proposal(state):
    """An actual opposing Attack command can use the retained animal's own Charge."""
    turn=state.round_state.active_turn
    if turn is None or state.battlefield is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    from towr.domain.pc_actor_models import pc_companion,pc_actor_injury
    from towr.domain.pc_battlefield_movement_models import _enemies,pc_battlefield_attack_available
    body=pc_companion(state,turn.actor_id)
    if body is None or body.retained_since_round is None:return None
    binding=pc_beast_command(state,turn.actor_id)
    if binding is None or binding.goal.kind is not BeastGoalKind.ATTACK:return None
    actor,target=turn.actor_id,binding.goal.target_id
    if target not in _enemies(state,actor):return None
    from towr.domain.condition_models import Condition
    if any(pc_actor_injury(state,actor).conditions.has(row) for row in (
            Condition.PRONE,Condition.STAGGERED,Condition.BROKEN,Condition.BURDENED,Condition.DEFENCELESS)):
        return None
    from towr.domain.turn_models import CombatActionKind,ManoeuvreKind
    if turn.action_slots and (len(turn.action_slots)!=1 or turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.MANOEUVRE
            or turn.action_slots[-1].declaration.manoeuvre is not ManoeuvreKind.CHARGE):return None
    from towr.domain.pc_battlefield_manoeuvre_models import (_charge_route,_began_close,_has_athletics_source,
        PcBattlefieldManoeuvreProposal,current_pc_charge)
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_portal_prayer_models import pc_portal_failed_voluntary_intent
    if (current_pc_charge(state,actor) is not None or pc_portal_failed_voluntary_intent(state,actor) is not None
            or _began_close(state,actor) or pc_battlefield_attack_available(state,actor,target)):
        return None
    distance=battlefield_range(state.battlefield,actor,target)
    free_available=actor not in state.battlefield.spatial.free_move_used_entity_ids
    if distance not in (RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM) and not (
            distance is RangedWeaponRange.LONG and not free_available and _has_athletics_source(state,actor)):
        return None
    if _charge_route(state,actor,target) is None:return None
    return PcBattlefieldManoeuvreProposal(actor,target,ManoeuvreKind.CHARGE)


def pc_beast_selected_action(state):
    """Ordinary legal action towards the current goal, without extra turns."""
    turn=state.round_state.active_turn
    if turn is None:return None
    binding=pc_beast_command(state,turn.actor_id)
    if binding is None:return None
    from towr.domain.turn_models import CombatActionKind
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion
    from towr.domain.condition_models import Condition
    if turn.action_slots and not turn.action_slots[-1].closed:return turn.action_slots[-1].declaration.kind
    injury=pc_actor_injury(state,turn.actor_id)
    if injury.conditions.has(Condition.BROKEN):
        from towr.domain.pc_broken_battlefield_models import rally_recover_selected
        if rally_recover_selected(state, turn.actor_id):
            return CombatActionKind.RECOVER
    if any(injury.conditions.has(row) for row in (Condition.PRONE,Condition.STAGGERED,Condition.DEFENCELESS)):
        return CombatActionKind.RECOVER
    if beast_charge_proposal(state) is not None:return CombatActionKind.MANOEUVRE
    if binding.goal.kind is BeastGoalKind.ATTACK and not _fulfilled(state,binding):
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
        from towr.domain.pc_oath_models import oath_allows_attack
        from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile
        actor=turn.actor_id
        is_pc=actor in state.source.pc_activation_order
        if is_pc:
            from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
            use=pc_attack_weapon_use(state,actor,binding.goal.target_id)
            if use is None:return CombatActionKind.RECOVER
            skill=use.skill
        else:
            from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
            profile=pc_selected_npc_attack_profile(state,actor)
            use=None if pc_companion(state,actor) is not None else npc_attack_weapon_use(state,actor,binding.goal.target_id)
            if use is None and profile.hands is not None:return CombatActionKind.RECOVER
            skill=profile.skill if use is None else use.skill
        if (pc_battlefield_attack_available(state,actor,binding.goal.target_id)
                and oath_allows_attack(state,actor,skill)):
            from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
            from towr.domain.pc_weapon_inventory import pc_member_ranged
            from towr.domain.reload_models import ranged_weapon_is_loaded
            ranged=(pc_member_ranged(state.participant(actor)) if actor in state.source.pc_activation_order
                else None if pc_companion(state,actor) is not None else pc_npc_ranged_weapon(state,actor))
            if ranged is not None and not ranged_weapon_is_loaded(ranged):
                if is_pc:
                    from towr.domain.pc_medical_models import medical_effective_body
                    from towr.domain.pc_heavy_wound_models import usable_hands
                    from towr.domain.weapon_inventory_models import WeaponItemLocation
                    member=medical_effective_body(state,actor)
                    if (len(usable_hands(member))!=2 or member.tool_inventory.occupied_hands
                            or member.shield is not None and member.shield.hand is not None
                            or any(item.location is WeaponItemLocation.HELD and item.id!=ranged.weapon_instance_id
                                for item in member.weapon_inventory.items)):
                        return CombatActionKind.RECOVER
                else:
                    from towr.domain.pc_npc_ranged_models import npc_ranged_hands_available
                    if not npc_ranged_hands_available(state,actor,reload=True):return CombatActionKind.RECOVER
                return CombatActionKind.IMPROVISE
            return CombatActionKind.ATTACK
    from towr.domain.pc_beast_movement_models import beast_movement_choice
    return CombatActionKind.MANOEUVRE if beast_movement_choice(state,run=True) is not None else CombatActionKind.RECOVER


def pc_beast_departed_actor_ids(state):
    return tuple(row.actor_id for row in state.history if type(row) is PcBeastDepartureProof)


@dataclass(frozen=True,slots=True)
class PcBeastDepartureIntentProof:
    source:'PcMeleeState'
    actor_id:str
    binding:BeastCommandBinding=field(init=False)
    battlefield:PcBattlefieldState=field(init=False)

    def __post_init__(self):
        from dataclasses import replace
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_actor_models import pc_actor_injury,pc_combatant_actor_ids
        from towr.domain.condition_models import Condition
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        if type(self.source) is not PcMeleeState:raise TypeError('beast departure keeps its full actual native source')
        state=self.source;binding=pc_beast_command(state,self.actor_id);turn=state.round_state.active_turn
        if (binding is None or binding.goal.kind is not BeastGoalKind.LEAVE or turn is None
                or turn.actor_id!=self.actor_id or turn.action_slots or self.actor_id not in pc_combatant_actor_ids(state)
                or self.actor_id in pc_beast_departed_actor_ids(state)
                or pending_beast_departure(state,self.actor_id) is not None):
            raise ValueError('beast departure requires its active actual own-turn exit command')
        field=state.battlefield;origin=field.spatial.placement_for(self.actor_id).zone_id
        if origin!=binding.goal.exit.zone_id or not battlefield_path_available(state,self.actor_id,()):
            raise ValueError('beast must actually reach the declared exit before leaving')
        if binding.goal.exit.portal_path_id is not None:
            from towr.domain.pc_beast_movement_models import beast_exit_path_completed
            if not beast_exit_path_completed(state,self.actor_id,binding):
                raise ValueError('beast must actually traverse the declared local Portal exit path')
        if any(pc_actor_injury(state,self.actor_id).conditions.has(row) for row in (
                Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN)):
            raise ValueError('incapacitated beast cannot walk through its exit')
        # Crossing the declared boundary is the final within-Zone part of
        # actual free movement, not an invented Zone or ordinary action.
        spatial=field.spatial
        if self.actor_id not in spatial.free_move_used_entity_ids:
            spatial=replace(spatial,free_move_used_entity_ids=(*spatial.free_move_used_entity_ids,self.actor_id))
        after=replace(with_actor_placement(field,self.actor_id,origin),spatial=spatial)
        object.__setattr__(self,'binding',binding);object.__setattr__(self,'battlefield',after)

    @property
    def id(self):
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        return pc_melee_action_id(self.source,self.actor_id)+':beast-departure-intent'


def pending_beast_departure(state,actor_id=None):
    closed={row.intent.id for row in state.history if type(row) in (PcBeastDepartureProof,PcBeastDepartureCancelledProof)}
    for row in reversed(state.history):
        if type(row) is PcBeastDepartureIntentProof and (actor_id is None or row.actor_id==actor_id):
            if row.id in closed:return None
            if row.source.round_state.round_number!=state.round_state.round_number:return None
            turn=state.round_state.active_turn
            if turn is not None and turn.actor_id!=row.actor_id:return None
            if turn is None:
                # Only the actual just-closed attempt may cross the boundary.
                # A later action, resurrection or clock transition cannot turn
                # an old failed departure into a fresh permission.
                from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
                after=state.history[state.history.index(row)+1:]
                ends=tuple(i for i,proof in enumerate(after) if type(proof) is PcBeastTurnEndProof
                    and proof.intent==row)
                if len(ends)==1:
                    trailing=after[ends[0]+1:]
                else:
                    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
                    from towr.domain.injury_models import injury_is_defeated
                    hazards=tuple(i for i,proof in enumerate(after) if type(proof) is PcWeaponHazardProof
                        and proof.request.actor_id==row.actor_id and injury_is_defeated(proof.result.state))
                    if (len(ends) or len(hazards)!=1
                            or row.actor_id not in state.round_state.excluded_turn_entity_ids):return None
                    trailing=after[hazards[0]+1:]
                if any(type(proof) is not PcNpcDistractionExpiredProof for proof in trailing):return None
            command=pc_beast_command(state,row.actor_id)
            return row if command is not None and command.instance_id==row.binding.instance_id else None
    return None


@dataclass(frozen=True,slots=True)
class PcBeastTurnEndProof:
    source:'PcMeleeState'
    result:CombatTurnEndResult
    critical:PcCriticalProof|PcProfileCriticalProof|None=None
    intent:PcBeastDepartureIntentProof=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.turn_models import CombatTurnEndResult
        if type(self.source) is not PcMeleeState or type(self.result) is not CombatTurnEndResult:
            raise TypeError('beast departure end retains its exact native source and actual closed clock')
        turn=self.source.round_state.active_turn
        intent=None if turn is None else pending_beast_departure(self.source,turn.actor_id)
        if intent is None or turn.action_slots:
            raise ValueError('voluntary actionless turn end requires its actual departure intent')
        object.__setattr__(self,'intent',intent)

    @property
    def fate_decline(self):return None
    @property
    def id(self):return self.result.request_id


@dataclass(frozen=True,slots=True)
class PcBeastDepartureProof:
    source:'PcMeleeState'
    actor_id:str
    intent:PcBeastDepartureIntentProof=field(init=False)
    binding:BeastCommandBinding=field(init=False)
    battlefield:PcBattlefieldState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_actor_models import pc_combatant_actor_ids
        if type(self.source) is not PcMeleeState:raise TypeError('beast exit retains its full actual native source')
        state=self.source;intent=pending_beast_departure(state,self.actor_id)
        ends=tuple(row for row in state.history if type(row) is PcBeastTurnEndProof
            and row.intent==intent)
        if (intent is None or len(ends)!=1 or state.round_state.active_turn is not None
                or ends[0].result.state!=state.round_state or self.actor_id not in pc_combatant_actor_ids(state)
                or state.battlefield.spatial.placement_for(self.actor_id).zone_id!=intent.binding.goal.exit.zone_id):
            raise ValueError('beast exit requires its completed actual end phase and surviving body at the real exit')
        object.__setattr__(self,'intent',intent);object.__setattr__(self,'binding',intent.binding)
        object.__setattr__(self,'battlefield',state.battlefield)

    @property
    def id(self):return self.binding.instance_id+':beast-departure'


@dataclass(frozen=True,slots=True)
class PcBeastDepartureCancelledProof:
    source:'PcMeleeState'
    intent:PcBeastDepartureIntentProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_actor_models import pc_combatant_actor_ids
        if type(self.source) is not PcMeleeState or type(self.intent) is not PcBeastDepartureIntentProof:
            raise TypeError('cancelled departure retains its actual native source and pending attempt')
        state=self.source
        if pending_beast_departure(state,self.intent.actor_id)!=self.intent:
            raise ValueError('cancelled departure lost its actual unresolved attempt')
        ends=tuple(row for row in state.history if type(row) is PcBeastTurnEndProof and row.intent==self.intent)
        excluded=(self.intent.actor_id in state.round_state.excluded_turn_entity_ids and not ends)
        if (state.round_state.active_turn is not None or self.intent.actor_id in pc_combatant_actor_ids(state)
                or not excluded and (len(ends)!=1 or ends[0].result.state!=state.round_state)):
            raise ValueError('departure cancellation requires the actual ended turn and unavailable body')

    @property
    def id(self):return self.intent.id+':cancelled'


def expected_beast_departure(state):
    turn=state.round_state.active_turn
    if turn is None:
        intent=pending_beast_departure(state)
        if intent is None:return None
        try:return PcBeastDepartureProof(state,intent.actor_id)
        except ValueError:
            try:return PcBeastDepartureCancelledProof(state,intent)
            except ValueError:return None
    if turn.action_slots:return None
    binding=pc_beast_command(state,turn.actor_id)
    if binding is None or binding.goal.kind is not BeastGoalKind.LEAVE:return None
    if state.battlefield.spatial.placement_for(turn.actor_id).zone_id!=binding.goal.exit.zone_id:return None
    try:return PcBeastDepartureIntentProof(state,turn.actor_id)
    except ValueError:return None


def project_pc_beast_step(state,proof):
    """Finite command history and physical movement projection for its owner."""
    from dataclasses import replace
    from towr.domain.pc_beast_movement_models import PcBeastMovementProof
    kinds=(PcBeastMovementProof,PcBeastDepartureIntentProof,PcBeastDepartureProof,PcBeastDepartureCancelledProof,
        PcBeastCommandCompletionProof,PcBeastBattleEndProof)
    if type(proof) not in kinds:return None
    if not _same(proof.source,state) or not _same(proof,replace(proof)):
        raise ValueError('beast continuation replaced its actual preceding native source')
    updates={}
    from towr.domain.turn_models import CombatActionKind
    if type(proof) is PcBeastMovementProof:
        updates['battlefield']=proof.state
        if proof.intent.run:updates['round_state']=proof.result.round_state
        action=CombatActionKind.MANOEUVRE if proof.intent.run else None
    elif type(proof) is PcBeastDepartureIntentProof:
        updates['battlefield']=proof.battlefield;action=None
    elif type(proof) is PcBeastDepartureProof:return updates
    else:return updates
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    actor=proof.actor_id;injury=pc_injury_after_hand_use(state,actor,action,())
    if injury!=pc_actor_injury(state,actor):
        if actor in state.source.pc_activation_order:
            from towr.domain.pc_weapon_inventory import replace_pc_member
            updates['party']=tuple(replace_pc_member(row,injury=injury) if row.actor_id==actor else row for row in state.party)
        else:updates.update(pc_actor_npc_update(state,actor,injury=injury))
    return updates

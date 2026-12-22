"""Actual dropped Gauntlet, compelled duel and paid retrieval (GM1.1 VI89)."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.enchanted_item_models import GauntletChallenge, GauntletPickup
from towr.domain.pc_battlefield_models import PcBattlefieldState, battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverActionExecutionResult
from towr.domain.test_models import QualityModifier, TestQuality
from towr.domain.turn_models import CombatActionKind
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState

GAUNTLET_RULE_ID = 'RULE-MAGIC-ITEM-007:gauntlet-of-the-duel'


@dataclass(frozen=True, slots=True)
class PcGauntletChallengeProof:
    id: str
    declaration: GauntletChallenge
    owner_id: str
    actor_id: str
    actor_body_id: str
    target_id: str
    target_body_id: str
    zone_id: str
    entry_history_index: int | None
    hand: WeaponGrip
    before: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState

    @property
    def applied_rule_ids(self):
        return (GAUNTLET_RULE_ID,)


@dataclass(frozen=True, slots=True)
class PcGauntletEndProof:
    id: str
    challenge_id: str
    defeated_body_ids: tuple[str, ...]

    @property
    def applied_rule_ids(self):
        return (GAUNTLET_RULE_ID,)


@dataclass(frozen=True, slots=True)
class PcGauntletPickupProof:
    id: str
    declaration: GauntletPickup
    actor_id: str
    body_id: str
    challenge_id: str
    hand: WeaponGrip
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    before: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState

    @property
    def applied_rule_ids(self):
        return (*self.result.applied_rule_ids, GAUNTLET_RULE_ID)


def _events(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    for row in state.history:
        proof = pc_melee_proof_event(row)
        if type(proof) in (PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof):
            yield proof


def _has_gauntlet_sources(state):
    return (any(member.enchanted_items.gauntlet for member in state.source.party)
        or any(getattr(getattr(row.definition.generated_components,'enchanted_items',None),'gauntlet',False)
            for row in state.source.npc_sources)
        or any(getattr(getattr(row.source.npc,'enchanted_items',None),'gauntlet',False)
            for row in state.reinforcements))


def _initial_owners(state):
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    return tuple(actor for actor in (*state.source.pc_activation_order,*pc_npc_actor_ids(state))
        if actor_enchanted_items(state,actor).gauntlet)


def _stock(state, events):
    held={actor:actor for actor in _initial_owners(state)}
    dropped={}
    for event in events:
        if type(event) is PcGauntletChallengeProof:
            held.pop(event.owner_id)
            dropped[event.owner_id]=event
        elif type(event) is PcGauntletPickupProof:
            held[event.declaration.owner_id]=event.actor_id
            dropped.pop(event.declaration.owner_id)
    return held,dropped


def _placement(state, actor, body_id):
    from towr.domain.pc_bilocation_combat import bilocation_body_targets, portal_physical_body_id
    bodies=bilocation_body_targets(state,actor)
    if bodies:
        return next((placement for placement,body in bodies.items() if body.body_id==body_id),None)
    return actor if portal_physical_body_id(state,actor)==body_id else None


def _body_alive(state, actor, body_id):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    if actor not in pc_combatant_actor_ids(state):
        return False
    return _placement(state,actor,body_id) is not None


def _raw_duels(events):
    ended={event.challenge_id for event in events if type(event) is PcGauntletEndProof}
    return tuple(event for event in events
        if type(event) is PcGauntletChallengeProof and event.id not in ended)


def active_gauntlet_duels(state):
    if not _has_gauntlet_sources(state):
        return ()
    return tuple(duel for duel in _raw_duels(tuple(_events(state)))
        if _body_alive(state,duel.actor_id,duel.actor_body_id)
        and _body_alive(state,duel.target_id,duel.target_body_id))


def _placements(state,duel):
    return (_placement(state,duel.actor_id,duel.actor_body_id),
        _placement(state,duel.target_id,duel.target_body_id))


def gauntlet_pair_active(state, actor, target):
    return any({actor,target}==set(_placements(state,duel))
        for duel in active_gauntlet_duels(state))


def gauntlet_movement_keeps_close(state, actor, after):
    """A temporary forced separation does not end the duel; voluntary escape is barred."""
    if state.battlefield is None:
        return True
    for duel in active_gauntlet_duels(state):
        first,second=_placements(state,duel)
        if actor in (first,second) and battlefield_range(state.battlefield,first,second) is RangedWeaponRange.CLOSE:
            if battlefield_range(after,first,second) is not RangedWeaponRange.CLOSE:
                return False
    return True


def gauntlet_attack_test(state,actor,target,test,*,affected_target_ids=()):
    """Preserve the normal Grim/Glorious combination and Drained restriction."""
    duels=tuple(set(_placements(state,duel)) for duel in active_gauntlet_duels(state))
    if not duels:
        return test
    from towr.domain.pc_actor_models import pc_actor_injury
    pair={actor,target}
    quality=tuple(test.quality_modifiers)
    if any(pair==duel for duel in duels) and not pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        quality=(*quality,QualityModifier(GAUNTLET_RULE_ID,TestQuality.GLORIOUS))
    targets={target,*affected_target_ids}
    if any(targets.intersection(duel) and actor not in duel for duel in duels):
        quality=(*quality,QualityModifier(GAUNTLET_RULE_ID,TestQuality.GRIM))
    return replace(test,quality_modifiers=tuple(dict.fromkeys(quality)))


def gauntlet_interference_test(state,actor,target_ids,test):
    """Only an actual third-party Test aimed at a participant is interference."""
    if not target_ids:
        return test
    targets=set(target_ids)
    if any(actor not in pair and targets.intersection(pair)
            for duel in active_gauntlet_duels(state) if (pair:=set(_placements(state,duel)))):
        return replace(test,quality_modifiers=tuple(dict.fromkeys(
            (*test.quality_modifiers,QualityModifier(GAUNTLET_RULE_ID,TestQuality.GRIM)))))
    return test


def _movement_before_after(proof):
    """Read the actual completed movement source exposed by the native owners."""
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    from towr.domain.pc_brawn_displacement_models import PcBrawnShoveProof
    from towr.domain.pc_give_ground_models import PcGiveGroundProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_beast_movement_models import PcBeastMovementProof
    from towr.domain.pc_weighted_net_models import PcNetApproachProof
    from towr.domain.pc_back_in_saddle_models import PcBackInSaddleMoveProof
    if type(proof) in (PcBattlefieldMoveProof,*BATTLEFIELD_MANOEUVRE_PROOFS,
            PcBrawnShoveProof,PcGiveGroundProof,PcBrokenMoveProof,PcBrokenRunProof,PcNetApproachProof):
        return proof.previous,proof.state
    if type(proof) is PcBackInSaddleMoveProof:
        return proof.previous_battlefield,proof.battlefield
    if type(proof) is PcFaithFreeMoveResult:
        return proof.request.source.battlefield,proof.battlefield
    if type(proof) in (PcPortalMovementProof,PcPortalDismountMovementProof):
        return proof.source.battlefield,proof.result.updates.get('battlefield',proof.source.battlefield)
    if type(proof) in (PcPortalManoeuvreProof,PcWaterManoeuvreCompletionProof,PcWaterRouteContinuationProof,
            PcPortalForcedMovementProof):
        return proof.source.battlefield,proof.updates.get('battlefield',proof.source.battlefield)
    if type(proof) is PcPortalGiveGroundProof:
        return proof.source.battlefield,proof.battlefield
    if type(proof) is PcBeastMovementProof:
        return proof.source.battlefield,proof.state
    return None


def _entry(state,actor,target):
    """An entry must be the current turn's actual transition to Close."""
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_short_opening_models import PcNpcApproachProof
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    from towr.domain.pc_daemon_rift_models import PcDaemonArrival
    from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
    from towr.domain.pc_miracle_models import PcMiracleProof
    for index in range(len(state.history)-1,-1,-1):
        proof=pc_melee_proof_event(state.history[index])
        # A paid arrival can bring its wearer directly into an explicit
        # Close pair without a preceding placement or a movement request.
        arrivals=(proof.reinforcements if type(proof) is PcMiracleProof else
            proof.arrivals if type(proof) is PcWhistleblowerArrivalProof else
            (proof,) if type(proof) is PcDaemonArrival else ())
        if any(arrival.actor_id in (actor,target) and
                {actor,target}<={row.entity_id for row in arrival.battlefield_after.spatial.placements} and
                battlefield_range(arrival.battlefield_after,actor,target) is RangedWeaponRange.CLOSE
                for arrival in arrivals):
            return index
        if pc_turn_start_evidence(proof) is not None:
            break
        if type(proof) is PcNpcApproachProof:
            if (proof.actor_id==actor and target in proof.party_actor_ids
                    or proof.actor_id==target and actor in proof.party_actor_ids):
                return index
        fields=_movement_before_after(proof)
        if fields is None:
            continue
        before,after=fields
        if (type(before) is not PcBattlefieldState or type(after) is not PcBattlefieldState
                or before.close_pairs==after.close_pairs
                or not {actor,target}<={row.entity_id for row in before.spatial.placements}
                or not {actor,target}<={row.entity_id for row in after.spatial.placements}):
            continue
        if battlefield_range(after,actor,target) is RangedWeaponRange.CLOSE:
            if battlefield_range(before,actor,target) is not RangedWeaponRange.CLOSE:
                return index
        else:
            return None
    return None


def _initial_close(state,actor,target):
    if (state.round_state.round_number!=1 or state.round_state.active_turn.actor_id!=actor
            or state.round_state.active_turn.action_slots):
        return False
    from towr.domain.pc_battlefield_models import build_pc_initial_battlefield
    if state.battlefield is None:
        return state.source.short_range_opening is None
    initial=build_pc_initial_battlefield(state.source)
    placements={row.entity_id for row in initial.spatial.placements}
    return {actor,target}<=placements and (
        battlefield_range(initial,actor,target) is RangedWeaponRange.CLOSE)


def _quiet(state):
    return (state.round_state.active_turn is not None and not state.pending
        and state.pending_wound is None and state.magic_pending is None
        and state.casting_window is None and state.ongoing_dispel_window is None
        and not state.interceptions)


def expected_gauntlet_challenge(state):
    if not _has_gauntlet_sources(state):
        return None
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_side,pc_combatant_actor_ids
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement,portal_physical_body_id
    from towr.domain.pc_npc_champion_models import is_npc_champion
    from towr.domain.pc_enchanted_drinks_models import _available_item_hand
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_short_opening_models import pc_enemy_range
    if state.pending or state.pending_wound is not None or state.magic_pending is not None or state.interceptions:
        return None
    events=tuple(_events(state))
    for duel in _raw_duels(events):
        defeated=tuple(body for actor,body in ((duel.actor_id,duel.actor_body_id),(duel.target_id,duel.target_body_id))
            if not _body_alive(state,actor,body))
        if defeated:
            return PcGauntletEndProof(duel.id+':end',duel.id,defeated)
    if not _quiet(state):
        return None
    turn=state.round_state.active_turn
    owners,dropped=_stock(state,events)
    if not owners:
        return None
    held=tuple(owner for owner,holder in owners.items() if holder==turn.actor_id)
    # Actual entry may be caused by either opponent during the current turn.
    # A reaction belongs to the wearer even on the enemy's turn.
    candidates=tuple(dict.fromkeys((*held,*owners)))
    live=tuple(pc_combatant_actor_ids(state))
    for owner in candidates:
        actor=owners.get(owner)
        if actor not in live:
            continue
        hand=_available_item_hand(state,actor)
        if hand is None:
            continue
        for declaration in actor_enchanted_items(state,actor).gauntlet_challenges:
            if declaration.round_number!=state.round_state.round_number or any(
                    type(event) is PcGauntletChallengeProof and event.actor_id==actor
                    and event.declaration==declaration for event in events):
                continue
            target=declaration.target_id
            if (target not in live or actor==target or pc_actor_side(state,actor) is pc_actor_side(state,target)
                    or target not in state.source.pc_activation_order and not is_npc_champion(state,target)):
                continue
            acting=declared_bilocation_placement(state,actor,declaration.body)
            target_placement=declared_bilocation_placement(state,target,declaration.target_body)
            if acting!=actor or target_placement is None:
                continue
            band=(pc_enemy_range(state,actor,target) if state.battlefield is None
                else battlefield_range(state.battlefield,actor,target_placement))
            if band is not RangedWeaponRange.CLOSE:
                continue
            if state.battlefield is not None:
                from towr.domain.pc_battlefield_models import battlefield_is_midair
                if battlefield_is_midair(state.battlefield,actor):
                    continue
            if any({actor,target_placement}.intersection(_placements(state,duel))
                    for duel in active_gauntlet_duels(state)):
                continue
            entry=_entry(state,actor,target_placement)
            if entry is None and not _initial_close(state,actor,target_placement):
                continue
            body=portal_physical_body_id(state,actor)
            from towr.domain.pc_bilocation_combat import bilocation_body_targets
            target_fact=bilocation_body_targets(state,target).get(target_placement)
            target_body=target_fact.body_id if target_fact is not None else portal_physical_body_id(state,target)
            zone=state.source.facts.zone_id if state.battlefield is None else state.battlefield.spatial.placement_for(actor).zone_id
            injury=pc_actor_injury(state,actor)
            return PcGauntletChallengeProof(pc_melee_action_id(state,actor)+':gauntlet:'+declaration.id,
                declaration,owner,actor,body,target,target_body,zone,entry,hand,injury,
                pc_injury_after_hand_use(state,actor,None,(hand,)))
    return None


def selected_gauntlet_pickup(state):
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items,_available_item_hand,_body_bound
    if not _quiet(state):
        return None
    turn=state.round_state.active_turn
    if turn.action_slots and (turn.action_slots[-1].closed or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER):
        return None
    actor=turn.actor_id
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import pc_broken_must_leave_zone,pc_broken_turn_blocked
    from towr.domain.pc_justice_models import pc_justice_empty_turn
    if (pc_justice_empty_turn(state) or pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)
            and (pc_broken_must_leave_zone(state,actor) or pc_broken_turn_blocked(state))):
        return None
    declarations=actor_enchanted_items(state,actor).gauntlet_pickups
    if not declarations or _available_item_hand(state,actor) is None:
        return None
    events=tuple(_events(state))
    _,dropped=_stock(state,events)
    zone=state.source.facts.zone_id if state.battlefield is None else state.battlefield.spatial.placement_for(actor).zone_id
    return next((row for row in declarations if row.round_number==state.round_state.round_number
        and _body_bound(state,actor,row) and row.owner_id in dropped and dropped[row.owner_id].zone_id==zone
        and not any(type(event) is PcGauntletPickupProof and event.actor_id==actor
            and event.declaration==row for event in events)),None)


def build_gauntlet_pickup(state):
    from towr.domain.pc_enchanted_drinks_models import _available_item_hand
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover,pc_recover_removable
    from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_heavy_wound_models import add_critical,restriction_sources
    from towr.domain.injury_models import WoundRestriction
    from towr.domain.pc_magic_actor_models import actor_magic_state,actor_magic_capable
    from towr.domain.magic_models import WizardMagicState
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.recover_models import RecoverConditionTarget,RecoverObjectInteractionFollowUp,RecoverStandardChoice,RecoverMode
    declaration=selected_gauntlet_pickup(state)
    turn=state.round_state.active_turn
    if declaration is None or not turn.action_slots:
        raise ValueError('Gauntlet pickup requires its actual dropped object and paid Recover')
    actor=turn.actor_id
    _,dropped=_stock(state,tuple(_events(state)))
    challenge=dropped[declaration.owner_id]
    before=pc_actor_injury(state,actor)
    def target(condition):
        if not before.conditions.has(condition):
            return None
        if type(before) is CharacterInjuryState and not pc_recover_removable(
                pc_actor_character_body(state,actor),condition,state=state):
            return None
        return RecoverConditionTarget(actor,before.conditions,None)
    magic=actor_magic_state(state,actor) if actor_magic_capable(state,actor) else WizardMagicState()
    identifier=pc_melee_action_id(state,actor)+':gauntlet-pickup'
    choice=RecoverStandardChoice(magic,staggered_target=target(Condition.STAGGERED),
        prone_target=dwellers_prone_target(state,target(Condition.PRONE)),
        object_interaction=RecoverObjectInteractionFollowUp(identifier+':collect',actor,
            challenge.owner_id+':gauntlet',True))
    occupied,valour=recover_enemy_zone_source(state,actor,before.conditions,pc_has_close_enemy(state,actor))
    request=RecoverActionExecutionRequest(identifier,state.round_state,actor,before.conditions,occupied,1,
        RecoverMode.STANDARD,choice,valour=valour)
    result=expected_pc_standard_recover(request)
    hand=_available_item_hand(state,actor)
    after=battlefield_recovered_injury(before,result)
    hand_price=pc_injury_after_hand_use(state,actor,CombatActionKind.RECOVER,(hand,))
    if type(before) is CharacterInjuryState:
        effects=tuple(effect for effect in hand_price.active_wound_effects if effect not in before.active_wound_effects)
        if effects:
            after=replace(after,active_wound_effects=(*after.active_wound_effects,*effects),
                conditions=after.conditions.with_condition(Condition.CRITICALLY_INJURED))
        if choice.prone_target is not None:
            after=add_critical(after,restriction_sources(before,WoundRestriction.REMOVING_PRONE_CAUSES_CRITICAL))
    return PcGauntletPickupProof(identifier,declaration,actor,portal_physical_body_id(state,actor),
        challenge.id,hand,request,result,before,after)


def project_gauntlet(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_actor_models import actor_magic_capable,actor_magic_update
    if type(proof) in (PcGauntletChallengeProof,PcGauntletEndProof):
        _same(proof,expected_gauntlet_challenge(state),'Gauntlet changed the actual entry, wearer or defeat')
        updates={}
        if type(proof) is PcGauntletChallengeProof and proof.before!=proof.injury:
            _put_injury(state,updates,proof.actor_id,proof.injury)
        return updates
    if type(proof) is not PcGauntletPickupProof:
        raise TypeError('Gauntlet requires its actual typed proof')
    _same(proof,build_gauntlet_pickup(state),'Gauntlet pickup changed the actual dropped object or Recover')
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates={'round_state':proof.result.round_state,
        'magic_modifiers':consume_magic_modifiers(state.magic_modifiers,proof)}
    if proof.before!=proof.injury:
        _put_injury(state,updates,proof.actor_id,proof.injury)
    if actor_magic_capable(state,proof.actor_id):
        updates.update(actor_magic_update(state,proof.actor_id,proof.result.resolution.magic_state))
    return updates

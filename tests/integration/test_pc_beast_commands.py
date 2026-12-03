"""Paid commands drive actual own-turn movement/actions, without side changes."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_world_prayers import initial
from tests.integration.test_pc_morr_combat import finish_turn,Constant
from tests.support.faith_prayers import declined_prayer_effect
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_beast_goal_models import BeastGoalKind,BeastCombatGoal,beast_order_for_offer
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.faith_world_prayer_models import LordOfTheWildResult
from towr.domain.pc_beast_command_models import (pc_beast_command,expected_beast_command_completion,
    PcBeastCommandCompletionProof)
from towr.domain.pc_beast_movement_models import PcBeastMovementProof
from towr.domain.pc_melee_result_models import (prepare_pc_melee_state,PcMeleeStep,PcMeleeState,
    pc_melee_action_id,pc_melee_action_declaration)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect,pc_world_prayer_test_request
from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant,CombatActionKind
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_beast_execution import resolve_pc_beast_preparation
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_melee_runner import complete_pc_melee_step
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
from towr.rules.test_resolution import resolve_test


def commit(state,proof):return complete_pc_melee_step(state,proof).state


def command_scene(kind,*,same_side=False,two_pc=False):
    before,_=initial(PrayerId.LORD_OF_THE_WILD)
    source=before.source
    beast='beast:pc' if two_pc else 'minion1'
    target='pc'
    if same_side:
        creature=replace(source.enemies[0].definition.generated_components,toughness=20)
        other=creature.participant('minion2')
        member=source.party[0]
        member=replace(member,target_priority=('minion1','minion2'),defeat_decisions=(
            member.defeat_decisions[0],replace(member.defeat_decisions[0],target_id='minion2')))
        source=replace(source,party=(member,),enemies=(*source.enemies,other),enemy_activation_order=('minion1','minion2'))
        target='minion2'
    if two_pc:
        from towr.domain.pc_melee_models import PcGloriousPolicy,PcFatePolicy
        from towr.domain.test_models import Skill
        member=source.party[0]
        strategy=PcGloriousPolicy((Skill.MELEE,Skill.DEFENCE,Skill.ATHLETICS),0,0)
        member=replace(member,fate_policy=PcFatePolicy.CONFIGURED,glorious_policy=strategy)
        animal=replace(member,actor_id=beast,pc=replace(member.pc,id='actual:beast-pc-profile'),
            fate=replace(member.fate,actor_id=beast),talents=(),faith=None,talent_facts=None,
            defeat_decisions=tuple(replace(row,attacker_id=beast) for row in member.defeat_decisions))
        source=replace(source,party=(member,animal),pc_activation_order=('pc',beast),enemy_target_priority=('pc',beast))
    context=source.battlefield.faith_context
    world=context.world
    known=tuple(dict.fromkeys((*world.actor_ids,*source.pc_activation_order,*source.npc_activation_order)))
    from towr.domain.pc_battlefield_movement_models import _zone_distance
    origin=before.battlefield.spatial.placement_for('minion1').zone_id
    zone=next(zone for zone in before.battlefield.spatial.graph.zone_ids
        if _zone_distance(before.battlefield.spatial.graph,origin,zone)==2)
    goal=(BeastCombatGoal(kind,target_id=target) if kind in (BeastGoalKind.ATTACK,BeastGoalKind.FOLLOW)
        else BeastCombatGoal(kind,zone_id=zone) if kind is BeastGoalKind.MOVE else BeastCombatGoal(kind))
    offer=replace(world.beast_orders[0],beast_id=beast,combat_goal=goal)
    world=replace(world,actor_ids=known,beast_orders=(offer,))
    source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,world=world)))
    return prepare_pc_melee_state(source),offer


def pay_command(before,offer):
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.LORD_OF_THE_WILD,(offer.beast_id,)))
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    request=pc_world_prayer_test_request(before,action)
    test=PrayerTestResult(request,resolve_test(request.test,Constant(1)))
    result=LordOfTheWildResult(source,beast_order_for_offer(offer,test),test)
    proof=declined_prayer_effect(action,PcWorldPrayerEffect(result))
    return PcMeleeStep(before,proof).state


def beast_turn(state,beast):
    state=finish_turn(state)
    return commit(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,beast)+':start',state.round_state,beast)))


def reserve(state):
    actor=state.round_state.active_turn.actor_id
    return commit(state,reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,actor)+':reserve',
        state.round_state,actor,pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))


def ready_command(state):
    preparation=resolve_pc_beast_preparation(state,SequenceRandom(()),_Decisions())
    return reserve(state if preparation is None else commit(state,preparation))


def portal_exit_command(*,mindless=False):
    from tests.support.portal_manoeuvre_scenarios import portal_manoeuvre_source
    from towr.domain.faith_beast_goal_models import BeastCommandExit
    from towr.domain.faith_undead_prayer_models import UndeadMind,FaithUndeadCreatureFact
    from towr.domain.faith_scene_models import FaithCreatureFact,FaithConsciousnessFact
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.faith_portal_scene_models import PortalActorSideFact
    from towr.domain.faith_undead_prayer_models import PortalSide
    before,offer=command_scene(BeastGoalKind.HOLD)
    source=portal_manoeuvre_source(mover='pc',distance=RangedWeaponRange.CLOSE)
    source=replace(source,party=before.source.party)
    preview=prepare_pc_melee_state(source)
    zone=preview.battlefield.spatial.placement_for('minion1').zone_id
    context=source.battlefield.faith_context;portal=context.portal_scene
    portal=replace(portal,undead_minds=(FaithUndeadCreatureFact('gm:actual-beast-undead','minion1',
        UndeadMind.MINDLESS if mindless else UndeadMind.SENTIENT),),initial_sides=(
        PortalActorSideFact('actual:beast-side','gm:beast-side',portal.boundaries[0].shape.boundary_id,
            'minion1',zone,PortalSide.FIRST),))
    offer=replace(offer,combat_goal=BeastCombatGoal(BeastGoalKind.LEAVE,
        exit=BeastCommandExit('gm:real-exit',zone,portal_path_id='actual:local-step')))
    world=replace(before.source.battlefield.faith_context.world,
        gm_confirmation_id=context.gm_confirmation_id,actor_ids=('ally','pc','minion1','beast'),beast_orders=(offer,))
    context=replace(context,portal_scene=portal,world=world,
        consciousness=(*context.consciousness,FaithConsciousnessFact('gm:taal-awake','pc',True)),
        creatures=(FaithCreatureFact('pc',False),FaithCreatureFact('ally',False),FaithCreatureFact('minion1',True)))
    source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
    state=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'ally',PrayerId.PORTALS_THRESHOLD,
        (portal.boundaries[0].shape.boundary_id,)))
    state=commit(state,PcPrayerEffectProof(action,prepare_pc_portal_effect(state,action)))
    state=finish_turn(state)
    state=pay_command(state,offer)
    return beast_turn(state,'minion1'),offer


def burning_exit_command():
    """An actual earlier Oil hit, then a different PC's paid Taal command."""
    from tests.integration.test_throwing_weapon_execution import battle
    from tests.integration.test_pc_morr_combat import start_attack
    from towr.domain.faith_beast_goal_models import BeastCommandExit
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
    before,offer=command_scene(BeastGoalKind.HOLD)
    oil=battle('oil_flask',distance='short').party[0]
    oil=replace(oil,actor_id='oil:pc',fate=replace(oil.fate,actor_id='oil:pc'),
        target_priority=('minion1',),defeat_decisions=(replace(before.source.party[0].defeat_decisions[0],attacker_id='oil:pc'),))
    beast=replace(before.source.enemies[0].definition.generated_components,endurance=4).participant('minion1')
    source=replace(before.source,party=(oil,before.source.party[0]),pc_activation_order=('oil:pc','pc'),
        enemies=(beast,),
        enemy_target_priority=('oil:pc','pc'),battlefield=replace(before.source.battlefield,initial_range=RangedWeaponRange.SHORT),
        facts=replace(before.source.facts,all_opponents_close=False))
    preview=prepare_pc_melee_state(source)
    zone=preview.battlefield.spatial.placement_for('minion1').zone_id
    offer=replace(offer,combat_goal=BeastCombatGoal(BeastGoalKind.LEAVE,exit=BeastCommandExit('gm:real-exit',zone)))
    context=source.battlefield.faith_context
    source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
        world=replace(context.world,actor_ids=(*context.world.actor_ids,'oil:pc'),beast_orders=(offer,)))))
    state=start_attack(prepare_pc_melee_state(source))
    from towr.domain.pc_melee_result_models import build_pc_melee_attack
    from towr.domain.test_models import _expected_initial_roll_parameters
    request,_=build_pc_melee_attack(state)
    attack=request.kernel_request.attack
    a=_expected_initial_roll_parameters(attack.attacker_test)[5]
    d=_expected_initial_roll_parameters(attack.defender_test)[5]
    state=commit(state,resolve_reserved_pc_step(state,SequenceRandom((*([1]*a),*([10]*d))),_Decisions()))
    for _ in range(10):
        follow=resolve_pc_reaction_step(state,Constant(1),_Decisions())
        if follow is None:break
        state=commit(state,follow)
    else:raise AssertionError('the real Oil impact did not settle')
    state=finish_turn(state)
    return beast_turn(pay_command(state,offer),'minion1'),offer


class PcBeastCommandTests(TestCase):
    def test_actual_pc_beast_exit_preserves_its_body_fate_and_side_but_leaves_the_queue(self):
        from towr.domain.faith_beast_goal_models import BeastCommandExit
        from towr.domain.pc_beast_command_models import expected_beast_departure
        from towr.domain.pc_actor_models import pc_combatant_actor_ids
        from towr.engine.pc_turn_completion import resolve_pc_turn_end
        before,offer=command_scene(BeastGoalKind.HOLD,two_pc=True)
        zone=before.battlefield.spatial.placement_for(offer.beast_id).zone_id
        offer=replace(offer,combat_goal=BeastCombatGoal(BeastGoalKind.LEAVE,
            exit=BeastCommandExit('gm:real-pc-exit',zone)))
        context=before.source.battlefield.faith_context
        source=replace(before.source,battlefield=replace(before.source.battlefield,
            faith_context=replace(context,world=replace(context.world,beast_orders=(offer,)))))
        state=beast_turn(pay_command(prepare_pc_melee_state(source),offer),offer.beast_id)
        actual=state.participant(offer.beast_id)
        state=commit(state,expected_beast_departure(state))
        state=commit(state,resolve_pc_turn_end(state,SequenceRandom(()),_Decisions()))
        state=commit(state,expected_beast_departure(state))
        self.assertNotIn(offer.beast_id,pc_combatant_actor_ids(state))
        self.assertNotIn(offer.beast_id,tuple(row.actor_id for row in state.live_party))
        self.assertEqual(state.exited_npc_ids,())
        self.assertEqual(state.participant(offer.beast_id),actual)
        self.assertEqual(replace(state),state)

    def test_command_movement_retains_the_real_mandatory_terrain_test_and_budget(self):
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof,expected_pc_terrain_traversal
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        before,offer=command_scene(BeastGoalKind.MOVE)
        source=replace(before.source,battlefield=replace(before.source.battlefield,
            zone_features=(PcZoneFeatures(-1,difficult_terrain=True),)))
        state=beast_turn(pay_command(prepare_pc_melee_state(source),offer),offer.beast_id)
        movement=resolve_pc_beast_preparation(state,SequenceRandom(()),_Decisions())
        state=commit(state,movement)
        request=expected_pc_terrain_traversal(state)
        self.assertEqual(request.movement,movement)
        self.assertIn('arena:zone:-1',request.crossed_zone_ids)
        terrain=resolve_pc_reaction_step(state,Constant(1),_Decisions())
        self.assertIs(type(terrain),PcTerrainTraversalProof)
        after=commit(state,terrain)
        self.assertEqual(after.round_state,state.round_state)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,(offer.beast_id,))
        self.assertIsNone(expected_pc_terrain_traversal(after))
        self.assertEqual(replace(after),after)

    def test_fatal_ablaze_resolves_before_exit_and_irreversibly_cancels_the_attempt(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_beast_command_models import (expected_beast_departure,
            PcBeastDepartureIntentProof,PcBeastDepartureCancelledProof,pc_beast_departed_actor_ids,pending_beast_departure)
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,expected_ablaze_hazard
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        state,offer=burning_exit_command()
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        self.assertIsNone(expected_ablaze_hazard(state))  # Not an ordinary ended turn.
        intent=resolve_pc_beast_preparation(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(intent),PcBeastDepartureIntentProof)
        state=commit(state,intent)
        self.assertIsNotNone(expected_ablaze_hazard(state))
        hazard=resolve_pc_reaction_step(state,Constant(10),_Decisions())
        self.assertIs(type(hazard),PcWeaponHazardProof)
        state=commit(state,hazard)
        self.assertTrue(state.enemy('minion1').state.injury.defeated)
        cancellation=expected_beast_departure(state)
        self.assertIs(type(cancellation),PcBeastDepartureCancelledProof)
        state=commit(state,cancellation)
        self.assertIsNone(pending_beast_departure(state))
        self.assertEqual(pc_beast_departed_actor_ids(state),())
        self.assertEqual(replace(state),state)

    def test_exit_executes_the_actual_local_portal_path_before_departure(self):
        from towr.domain.pc_beast_command_models import expected_beast_departure,PcBeastDepartureIntentProof
        from towr.domain.pc_portal_prayer_models import PcPortalMovementProof,pc_portal_histories
        state,offer=portal_exit_command()
        proof=resolve_pc_beast_preparation(state,SequenceRandom((1,1,1,10,10,10)),_Decisions())
        self.assertIs(type(proof),PcPortalMovementProof)
        self.assertEqual(proof.request.intent.path_id,offer.combat_goal.exit.portal_path_id)
        self.assertFalse(proof.result.blocked)
        self.assertEqual(len(proof.result.crossings),1)
        state=commit(state,proof)
        self.assertEqual(len(pc_portal_histories(state)[0].drained_causes),1)
        self.assertIs(type(expected_beast_departure(state)),PcBeastDepartureIntentProof)
        forged=deepcopy(proof);object.__setattr__(forged.request.intent,'path_id','not-the-actual-path')
        with self.assertRaises((ValueError,TypeError)):commit(proof.request.source,forged)
        self.assertEqual(replace(state),state)

    def test_refused_portal_exit_preserves_body_and_never_grants_departure_or_a_retry(self):
        from towr.domain.pc_beast_command_models import expected_beast_departure,pc_beast_departed_actor_ids
        from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
        state,offer=portal_exit_command(mindless=True)
        proof=resolve_pc_beast_preparation(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(proof),PcPortalMovementProof)
        self.assertTrue(proof.result.blocked)
        self.assertIsNone(proof.result.crossings[0].creature_test)
        self.assertIsNone(proof.result.crossings[0].caster_test)
        after=commit(state,proof)
        self.assertIsNone(expected_beast_departure(after))
        self.assertIsNone(resolve_pc_beast_preparation(after,SequenceRandom(()),_Decisions()))
        self.assertEqual(pc_beast_departed_actor_ids(after),())
        self.assertEqual(after.enemy(offer.beast_id).state,state.enemy(offer.beast_id).state)
        self.assertEqual(replace(after),after)

    def test_leave_closes_its_actual_turn_before_departing_and_completes_once(self):
        from towr.domain.faith_beast_goal_models import BeastCommandExit
        from towr.domain.pc_beast_command_models import (expected_beast_departure,
            PcBeastDepartureIntentProof,PcBeastDepartureProof,PcBeastTurnEndProof)
        from towr.domain.pc_actor_models import pc_combatant_actor_ids
        from towr.engine.pc_turn_completion import resolve_pc_turn_end
        before,offer=command_scene(BeastGoalKind.HOLD)
        zone=before.battlefield.spatial.placement_for(offer.beast_id).zone_id
        offer=replace(offer,combat_goal=BeastCombatGoal(BeastGoalKind.LEAVE,
            exit=BeastCommandExit('gm:real-exit',zone)))
        context=before.source.battlefield.faith_context
        source=replace(before.source,battlefield=replace(before.source.battlefield,
            faith_context=replace(context,world=replace(context.world,beast_orders=(offer,)))))
        before=prepare_pc_melee_state(source)
        state=beast_turn(pay_command(before,offer),offer.beast_id)
        intent=resolve_pc_beast_preparation(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(intent),PcBeastDepartureIntentProof)
        state=commit(state,intent)
        self.assertIn(offer.beast_id,pc_combatant_actor_ids(state))
        end=resolve_pc_turn_end(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(end),PcBeastTurnEndProof)
        from towr.domain.pc_prayer_condition_models import pc_prayer_clock_boundaries
        from towr.domain.faith_prayer_duration_models import PrayerCommandTurnEndEvidence
        from towr.domain.pc_ongoing_lifetime_models import _clock_boundary
        boundaries=pc_prayer_clock_boundaries(state,end)
        self.assertIs(type(boundaries[0]),PrayerCommandTurnEndEvidence)
        self.assertEqual(boundaries[0].result,end.result)
        self.assertEqual(_clock_boundary(end),(end.result.state,'minion1'))
        state=commit(state,end)
        final=expected_beast_departure(state)
        self.assertIs(type(final),PcBeastDepartureProof)
        state=commit(state,final)
        self.assertNotIn(offer.beast_id,pc_combatant_actor_ids(state))
        self.assertIsNone(state.round_state.active_turn)
        self.assertEqual(state.enemy(offer.beast_id).state,before.enemy(offer.beast_id).state)
        state=commit(state,expected_beast_command_completion(state,offer.beast_id))
        self.assertIsNone(pc_beast_command(state,offer.beast_id))
        self.assertEqual(replace(state),state)

    def test_follow_establishes_real_close_to_the_actual_named_actor_and_remains_active(self):
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_battlefield_models import battlefield_range
        before,offer=command_scene(BeastGoalKind.FOLLOW)
        source=replace(before.source,battlefield=replace(before.source.battlefield,initial_range=RangedWeaponRange.SHORT),
            facts=replace(before.source.facts,all_opponents_close=False))
        before=prepare_pc_melee_state(source)
        state=beast_turn(pay_command(before,offer),offer.beast_id)
        move=resolve_pc_beast_preparation(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(move),PcBeastMovementProof)
        state=commit(state,move)
        self.assertIs(battlefield_range(state.battlefield,offer.beast_id,'pc'),RangedWeaponRange.CLOSE)
        self.assertIn(offer.beast_id,state.battlefield.spatial.free_move_used_entity_ids)
        self.assertIsNotNone(pc_beast_command(state,offer.beast_id))
        self.assertIsNone(expected_beast_command_completion(state,offer.beast_id))
        self.assertEqual(replace(state),state)

    def test_cease_does_not_attack_retarget_or_change_side(self):
        before,offer=command_scene(BeastGoalKind.CEASE)
        state=reserve(beast_turn(pay_command(before,offer),offer.beast_id))
        proof=resolve_reserved_pc_step(state,SequenceRandom(()),_Decisions())
        after=commit(state,proof)
        self.assertIs(state.round_state.active_turn.action_slots[-1].declaration.kind,CombatActionKind.RECOVER)
        self.assertIsNotNone(pc_beast_command(after,offer.beast_id))
        self.assertEqual(after.enemy(offer.beast_id).state.side,before.enemy(offer.beast_id).state.side)
        self.assertEqual(after.participant('pc').injury,before.participant('pc').injury)

    def test_fulfilled_replacement_never_reactivates_the_previous_hold_command(self):
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.domain.pc_melee_result_models import pc_melee_round_participants
        from towr.rules.turn_resolution import advance_combat_round
        before,first=command_scene(BeastGoalKind.HOLD)
        zone=before.battlefield.spatial.placement_for(first.beast_id).zone_id
        second=replace(first,intended_order_id='actual:replacement',combat_goal=BeastCombatGoal(BeastGoalKind.MOVE,zone_id=zone))
        context=before.source.battlefield.faith_context
        source=replace(before.source,battlefield=replace(before.source.battlefield,
            faith_context=replace(context,world=replace(context.world,beast_orders=(first,second)))))
        state=beast_turn(pay_command(prepare_pc_melee_state(source),first),first.beast_id)
        state=reserve(state)
        state=commit(state,resolve_reserved_pc_step(state,SequenceRandom(()),_Decisions()))
        state=finish_turn(state)
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',state.round_state,
            pc_melee_round_participants(state))))
        state=pay_command(state,second)
        completion=expected_beast_command_completion(state,first.beast_id)
        state=commit(state,completion)
        self.assertIsNone(pc_beast_command(state,first.beast_id))
        from towr.domain.pc_prayer_world_models import pc_prayer_world_context
        self.assertEqual(pc_prayer_world_context(state).active_commands,())
        self.assertEqual(replace(state),state)

    def test_hold_spends_a_real_self_recover_on_its_ordinary_turn(self):
        before,offer=command_scene(BeastGoalKind.HOLD)
        active=pay_command(before,offer)
        turn=beast_turn(active,offer.beast_id)
        self.assertIsNone(resolve_pc_beast_preparation(turn,SequenceRandom(()),_Decisions()))
        reserved=reserve(turn)
        proof=resolve_reserved_pc_step(reserved,SequenceRandom(()),_Decisions())
        after=commit(reserved,proof)
        self.assertEqual(proof.request.mode.value,'standard')
        self.assertIs(after.round_state.active_turn.action_slots[-1].declaration.kind,CombatActionKind.RECOVER)
        self.assertTrue(after.round_state.active_turn.action_slots[-1].closed)
        self.assertEqual(after.enemy(offer.beast_id).state.side,before.enemy(offer.beast_id).state.side)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(replace(after),after)

    def test_move_uses_real_free_movement_then_paid_run_and_completes_once(self):
        before,offer=command_scene(BeastGoalKind.MOVE)
        state=beast_turn(pay_command(before,offer),offer.beast_id)
        free=resolve_pc_beast_preparation(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(free),PcBeastMovementProof)
        state=commit(state,free)
        self.assertIn(offer.beast_id,state.battlefield.spatial.free_move_used_entity_ids)
        if expected_beast_command_completion(state,offer.beast_id) is None:
            state=reserve(state)
            run=resolve_reserved_pc_step(state,SequenceRandom(()),_Decisions())
            self.assertTrue(run.intent.run)
            state=commit(state,run)
            self.assertTrue(state.round_state.active_turn.action_slots[-1].closed)
        completion=expected_beast_command_completion(state,offer.beast_id)
        self.assertIs(type(completion),PcBeastCommandCompletionProof)
        state=commit(state,completion)
        self.assertIsNone(pc_beast_command(state,offer.beast_id))
        with self.assertRaises((TypeError,ValueError)):commit(state,completion)
        self.assertEqual(state.battlefield.spatial.placement_for(offer.beast_id).zone_id,offer.combat_goal.zone_id)
        self.assertEqual(replace(state),state)

    def test_same_side_npc_attack_uses_named_target_and_keeps_both_real_sides(self):
        before,offer=command_scene(BeastGoalKind.ATTACK,same_side=True)
        state=ready_command(beast_turn(pay_command(before,offer),offer.beast_id))
        proof=resolve_reserved_pc_step(state,Constant(1),_Decisions())
        after=commit(state,proof)
        self.assertEqual(proof.request.target_id,'minion2')
        self.assertEqual(after.enemy('minion1').state.side,after.enemy('minion2').state.side)
        self.assertEqual(after.party,state.party)
        self.assertEqual(replace(after),after)

    def test_same_side_pc_attack_retains_both_independent_actual_fate_windows(self):
        from towr.domain.test_models import _expected_initial_roll_parameters
        from towr.domain.pc_melee_result_models import build_pc_melee_attack
        before,offer=command_scene(BeastGoalKind.ATTACK,two_pc=True)
        state=ready_command(beast_turn(pay_command(before,offer),offer.beast_id))
        request,_=build_pc_melee_attack(state)
        attack=request.kernel_request.attack
        a=_expected_initial_roll_parameters(attack.attacker_test)[5]
        d=_expected_initial_roll_parameters(attack.defender_test)[5]
        rng=SequenceRandom((*([10]*a),*([1]*a),*([10]*d),*([1]*d),1))
        proof=resolve_reserved_pc_step(state,rng,_Decisions())
        self.assertIsNotNone(proof.glorious)
        self.assertIsNotNone(proof.defender_glorious)
        self.assertEqual(proof.glorious.previous_state.actor_id,offer.beast_id)
        self.assertEqual(proof.defender_glorious.previous_state.actor_id,'pc')
        after=commit(state,proof)
        self.assertEqual(after.participant(offer.beast_id).fate.remaining_spends,state.participant(offer.beast_id).fate.remaining_spends-1)
        self.assertEqual(after.participant('pc').fate.remaining_spends,state.participant('pc').fate.remaining_spends-1)
        self.assertEqual(replace(after),after)
        forged=deepcopy(proof);object.__setattr__(forged,'defender_glorious',proof.glorious)
        with self.assertRaises((TypeError,ValueError)):commit(state,forged)

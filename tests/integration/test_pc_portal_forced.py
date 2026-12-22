"""Real flight, incoming Wound, dismount, Portal fall and Hazard journals."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.portal_mounts import mounted_portal_scene
from tests.integration.test_pc_morr_combat import Constant,commit,finish_turn,start_attack,strike
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import PortalRouteFact,PortalRouteRelation
from towr.domain.faith_portal_forced_models import PortalForcedPhase,PortalForcedRouteOutcome
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.pc_battlefield_models import PcAirspaceSpec,battlefield_is_midair
from towr.domain.pc_faith_movement_models import PcFaithFreeMoveRequest
from towr.domain.pc_falling_models import (
    expected_pc_falling_request,PcFallingProof,falling_hazard_request,build_pc_falling_acknowledgement,
)
from towr.domain.pc_melee_result_models import (
    prepare_pc_melee_state,PcMeleeState,PcMeleeStep,PcFateDecline,PcWoundCompletionProof,
    pc_melee_action_id,build_pc_wound_completion,
)
from towr.domain.pc_mount_models import CombatMount,expected_pc_dismount
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
from towr.domain.pc_portal_prayer_models import (
    prepare_pc_portal_effect,build_pc_portal_movement,execute_pc_portal_movement,
)
from towr.domain.pc_portal_forced_movement_models import (
    expected_pc_portal_forced_movement,execute_pc_portal_forced_movement,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def scene(*,undead=False,outcome=True,landing=False,forced_hazard=None,acro=False):
    from tests.integration.test_pc_falling_native import falling_source
    from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
    source=mounted_portal_scene(mount=CombatMount.PEGASUS,mind=None,rider_undead=undead)
    enemy=falling_source().enemies[0].definition.generated_components
    enemy=replace(enemy,reason=3,willpower=4)
    context=source.battlefield.faith_context;portal=context.portal_scene;offer=portal.boundaries[0]
    ground=offer.shape.zone_ids[0];air=ground+':air'
    # Match the scene owner's actual air identifier, not a new floating Zone.
    from towr.domain.pc_battlefield_models import build_pc_battlefield
    spec=replace(source.battlefield,initial_range=RangedWeaponRange.SHORT,airspace=PcAirspaceSpec())
    graph=build_pc_battlefield(spec,source.pc_activation_order,source.npc_activation_order,source.facts.zone_id)
    air=next(zone for zone,below in graph.air_to_ground if below==ground)
    up=PortalRouteFact('actual:flight-up','gm:flight',ground,air,PortalRouteRelation.CLEAR)
    down=PortalRouteFact('actual:fall-route','gm:fall',air,ground,PortalRouteRelation.CROSSING,
        ground,PortalSide.FIRST,PortalSide.SECOND,1)
    safe=PortalRouteFact('actual:safe-landing','gm:safe',air,ground,PortalRouteRelation.CLEAR)
    fallback=PortalForcedRouteOutcome('actual:fall-fallback','gm:fall-outcome',offer.shape.boundary_id,down.id,
        PortalForcedPhase.FALL,air,(ground,),(safe.id,),forced_hazard)
    portal=replace(portal,boundaries=(replace(offer,routes=(up,down,safe)),),
        forced_outcomes=(fallback,) if outcome else ())
    member=source.party[0]
    from tests.support.talent_sources import free_talent
    from towr.domain.talent_catalog import TalentId
    member=replace(member,talents=(*member.talents,free_talent(TalentId.BACK_IN_THE_SADDLE)))
    if acro:member=replace(member,talents=(*member.talents,free_talent(TalentId.ACROBATIC)))
    enemies=(enemy.participant('minion1'),)
    if landing:
        from tests.support.talent_sources import free_talent
        from tests.unit.test_faith_sources import faith_talents
        from tests.support.generated_weapon_sources import initial_generated_weapons
        from towr.domain.generated_npc_models import GeneratedWeapon
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
        from towr.domain.faith_undead_prayer_models import FaithUndeadCreatureFact,UndeadMind
        from towr.domain.pc_mount_models import RiderKind
        from towr.domain.talent_models import DeityId
        priest=replace(enemy,weapons=initial_generated_weapons(GeneratedWeapon.STAFF),ranged=None,
            talents=faith_talents(2,deity=DeityId.MORR),talent_facts=member.talent_facts,faith=FaithBattleSource('gm:second-priest',True,0),
            mount=CombatMount.PEGASUS,rider_kind=RiderKind.HUMAN,endurance=4,reason=3,willpower=5)
        enemies=(*enemies,priest.participant('priest'))
        context=replace(context,consciousness=(*context.consciousness,FaithConsciousnessFact('gm:priest-awake','priest',True)),
            creatures=(*context.creatures,FaithCreatureFact('priest',False)))
        portal=replace(portal,undead_minds=(*portal.undead_minds,
            FaithUndeadCreatureFact('gm:actual-undead-pegasus','pc:mount',UndeadMind.MINDLESS)),
            forced_outcomes=(*portal.forced_outcomes,replace(fallback,id='actual:landing-fallback',
                phase=PortalForcedPhase.COMPULSORY_LANDING)))
        member=replace(member,target_priority=('minion1','priest'),defeat_decisions=(*member.defeat_decisions,
            replace(member.defeat_decisions[0],target_id='priest')))
    return replace(source,party=(member,),enemies=enemies,enemy_activation_order=tuple(row.state.actor_id for row in enemies),
        facts=replace(source.facts,all_opponents_close=False),
        npc_ranged_policies=(pc_npc_ranged_policy_for_generated(enemy,'minion1'),),
        battlefield=replace(spec,faith_context=replace(context,portal_scene=portal)))


def falling_prefix(**kwargs):
    state=prepare_pc_melee_state(scene(**kwargs))
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.PORTALS_THRESHOLD,('actual:mounted-line',)))
    state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_portal_effect(state,action))).state
    ground=state.battlefield.spatial.placement_for('pc').zone_id
    air=next(zone for zone,below in state.battlefield.air_to_ground if below==ground)
    intent=PcFaithFreeMoveRequest(pc_melee_action_id(state,'pc')+':faith:free-move',state,'pc',(air,))
    state=PcMeleeStep(state,execute_pc_portal_movement(build_pc_portal_movement(state,intent),SequenceRandom(()))).state
    state=incoming_shot(start_attack(finish_turn(state)))
    completion=complete_character_wound_lifecycle(build_pc_wound_completion(state))
    decline=PcFateDecline('pc',state.pending_wound.request_id,'wound',state.source.participant('pc').fate_policy)
    state=commit(state,PcWoundCompletionProof(completion,decline))
    dismount=expected_pc_dismount(state)
    if dismount is None:raise AssertionError('the real Wound must actually force this airborne rider to dismount')
    state=commit(state,dismount)
    retention=expected_pc_mount_retention(state)
    if retention is not None:state=commit(state,retention)
    return state


def incoming_shot(state):
    """One concrete loaded Handgun attack with its real inventory receipt."""
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    from towr.domain.pc_melee_result_models import build_pc_melee_attack,PcAttackProof
    from towr.rules.attack_resolution import _resolve_attack_after_tests
    from towr.rules.kernel import _resolve_kernel_attack_after_test
    from towr.rules.attack_action_execution import _complete_attack_action
    from towr.rules.protection_preparation import prepare_protection
    from towr.domain.pc_npc_ranged_models import complete_pc_npc_ranged_shot
    from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    from towr.engine.pc_melee_runner import _Decisions
    intent=build_pc_attack_weapon_intent(state)
    request,protection=build_pc_melee_attack(state,weapon_intent=intent)
    raw=request.kernel_request.attack
    attacker=resolve_test(raw.attacker_test,Constant(1))
    defender=None if raw.defender_test is None else resolve_test(raw.defender_test,Constant(10))
    attack=_resolve_attack_after_tests(raw,attacker,defender)
    resolution=_resolve_kernel_attack_after_test(request.kernel_request,attack,SequenceRandom((9,)),
        decisions=pc_attack_decisions(state,request,_Decisions()))
    execution=_complete_attack_action(request,resolution)
    decline=(None if raw.defender_test is None else PcFateDecline('pc',raw.defender_test.id,'test',
        state.source.participant('pc').fate_policy))
    proof=PcAttackProof(request,prepare_protection(protection),execution,decline,weapon_intent=intent,
        npc_ranged_shot=complete_pc_npc_ranged_shot(state,request,request,execution))
    proof=replace(proof,magic_weapon=prepare_magic_weapon_attack(state,request,execution,intent))
    return commit(state,proof)


class PortalForcedNativeTests(TestCase):
    def test_explicit_mount_undeath_belongs_only_to_the_confirmed_body(self):
        from towr.domain.pc_summon_registry_models import pc_creature_undead_status
        from towr.domain.pc_last_rites_models import _undead_fact

        ordinary = prepare_pc_melee_state(scene())
        self.assertIs(pc_creature_undead_status(ordinary, 'pc:mount'), False)
        with self.assertRaisesRegex(ValueError, 'confirmed non-undead'):
            _undead_fact(ordinary, 'pc:mount')
        declared = prepare_pc_melee_state(scene(landing=True))
        self.assertIs(pc_creature_undead_status(declared, 'pc:mount'), True)
        self.assertIs(pc_creature_undead_status(declared, 'pc'), False)
        self.assertIs(pc_creature_undead_status(declared, 'priest:mount'), False)

    def test_explicit_environmental_outcome_keeps_its_real_hazard_without_an_extra_wound(self):
        from towr.domain.faith_portal_forced_models import PortalForcedHazardFact,PortalForcedHazardKind
        concrete=PortalForcedHazardFact('actual:stumble-on-safe-landing','gm:landing-stumble',
            PortalForcedHazardKind.ENVIRONMENTAL,1,False,(Condition.PRONE,))
        state=falling_prefix(undead=True,forced_hazard=concrete,acro=True)
        proof=execute_pc_portal_forced_movement(expected_pc_portal_forced_movement(state),
            SequenceRandom((10,10,10,1,1,1)))
        landed=PcMeleeStep(state,proof).state
        request=expected_pc_falling_request(landed)
        self.assertIs(request.forced_movement,proof)
        self.assertEqual(request.exposure.rule_id,concrete.id)
        self.assertEqual(request.exposure.rating,1)
        self.assertFalse(request.exposure.inflicts_wound)
        self.assertIsNone(request.exposure.acrobatic_fall)
        test=resolve_test(request.avoidance_test,Constant(10))
        result=resolve_hazard(falling_hazard_request(request,test),SequenceRandom(()))
        decline=PcFateDecline('pc',request.avoidance_test.id,'test',landed.source.participant('pc').fate_policy)
        after=commit(landed,PcFallingProof(request,test,result,decline))
        self.assertFalse(result.avoided)
        self.assertIsNone(result.character_wound)
        self.assertIsNone(after.pending_wound)
        self.assertEqual(after.participant('pc').injury.wounds,state.participant('pc').injury.wounds)
        self.assertEqual(result.failure_conditions,(Condition.PRONE,))
        self.assertEqual(result.condition_applications[0].source_rule_id,concrete.id)
        self.assertEqual(after.round_state,state.round_state)

    def test_actual_retained_pegasus_wound_requires_next_turn_landing_with_one_free_move(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.movement_models import FreeMovementRequest
        from towr.rules.free_movement_resolution import resolve_free_movement
        from towr.domain.turn_models import (CombatTurnStartRequest,CombatRoundAdvanceRequest,
            CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant)
        from towr.rules.turn_resolution import start_combat_turn,advance_combat_round,reserve_combat_action_slot
        from towr.domain.pc_last_rites_models import execute_pc_last_rites_effect,expected_pc_last_rites_ack
        from towr.domain.pc_melee_result_models import (pc_melee_round_participants,build_pc_melee_recover,
            pc_melee_action_declaration,PcRecoverProof)
        from towr.rules.recover_resolution import execute_recover_action
        state=falling_prefix(landing=True)
        moved=execute_pc_portal_forced_movement(expected_pc_portal_forced_movement(state),SequenceRandom(()))
        state=PcMeleeStep(state,moved).state
        hazard=expected_pc_falling_request(state)
        test=resolve_test(hazard.avoidance_test,Constant(1))
        avoided=resolve_hazard(falling_hazard_request(hazard,test),SequenceRandom(()))
        state=commit(state,PcFallingProof(hazard,test,avoided,
            PcFateDecline('pc',hazard.avoidance_test.id,'test',state.source.participant('pc').fate_policy)))
        state=finish_turn(state)
        state=commit(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'priest')+':start',
            state.round_state,'priest')))
        actor='priest';body='pc:mount'
        air=state.battlefield.spatial.placement_for(body).zone_id
        identifier=pc_melee_action_id(state,actor)+':approach-animal'
        conditions=pc_actor_injury(state,actor).conditions;speed=pc_battlefield_actor_speed(state,actor)
        request=FreeMovementRequest(identifier,state.round_state,state.battlefield.spatial,actor,speed,conditions,(air,))
        result=resolve_free_movement(request)
        field=replace(with_actor_placement(state.battlefield,actor,air,close_to_ids=(body,)),spatial=result.state)
        intent=PcBattlefieldMoveProof(actor,identifier,body,state.round_state,state.battlefield,conditions,speed,
            (body,),request,result,field)
        state=PcMeleeStep(state,execute_pc_portal_movement(build_pc_portal_movement(state,intent),SequenceRandom(()))).state
        action=execute_pc_prayer_action(build_pc_prayer_action(state,actor,PrayerId.LAST_RITES,(body,)))
        effect=execute_pc_last_rites_effect(state,action,SequenceRandom(()))
        state=PcMeleeStep(state,PcPrayerEffectProof(action,effect)).state
        state=PcMeleeStep(state,expected_pc_last_rites_ack(state)).state
        self.assertEqual(pc_actor_injury(state,body).wounds,1)
        state=finish_turn(state)
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(state.source.id+':r1:advance',
            state.round_state,pc_melee_round_participants(state))))
        state=commit(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'pc')+':start',
            state.round_state,'pc')))
        declaration=pc_melee_action_declaration(state)
        self.assertIs(declaration.kind,CombatActionKind.RECOVER)
        state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,'pc')+':reserve',
            state.round_state,'pc',declaration,ActionSlotGrant.STANDARD)))
        recover=execute_recover_action(build_pc_melee_recover(state),SequenceRandom(()))
        state=commit(state,PcRecoverProof(recover));state=finish_turn(state)
        state=commit(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,body)+':start',
            state.round_state,body)))
        actual=expected_pc_portal_forced_movement(state)
        self.assertIs(actual.phase,PortalForcedPhase.COMPULSORY_LANDING)
        proof=execute_pc_portal_forced_movement(actual,SequenceRandom(()))
        after=PcMeleeStep(state,proof).state
        self.assertTrue(proof.segments[0].blocked)
        self.assertEqual(proof.outcome.id,'actual:landing-fallback')
        self.assertFalse(battlefield_is_midair(after.battlefield,body))
        self.assertEqual(pc_actor_injury(after,body),pc_actor_injury(state,body))
        self.assertIn(body,after.battlefield.spatial.free_move_used_entity_ids)
        self.assertEqual(after.round_state,state.round_state)
        self.assertIsNone(expected_pc_falling_request(after))
        self.assertIsNone(expected_pc_portal_forced_movement(after))
        forged=replace(proof)
        forged.updates['battlefield']=state.battlefield
        with self.assertRaisesRegex(ValueError,'canonical prices/field'):PcMeleeStep(state,forged)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)

    def test_actual_living_fall_keeps_original_hazard_wound_and_retained_body(self):
        state=falling_prefix()
        request=expected_pc_portal_forced_movement(state)
        proof=execute_pc_portal_forced_movement(request,SequenceRandom(()))
        landed=PcMeleeStep(state,proof).state
        self.assertTrue(battlefield_is_midair(state.battlefield,'pc'))
        self.assertFalse(battlefield_is_midair(landed.battlefield,'pc'))
        self.assertTrue(battlefield_is_midair(landed.battlefield,'pc:mount'))
        self.assertEqual(landed.companions,state.companions)
        self.assertEqual(landed.round_state,state.round_state)
        self.assertEqual(proof.segments[0].crossings,())
        hazard=expected_pc_falling_request(landed)
        self.assertIs(hazard.forced_movement,proof)
        self.assertEqual(hazard.exposure.rating,2)
        test=resolve_test(hazard.avoidance_test,Constant(10))
        result=resolve_hazard(falling_hazard_request(hazard,test),Constant(1))
        self.assertEqual(result.shortfall,2)
        decline=PcFateDecline('pc',hazard.avoidance_test.id,'test',landed.source.participant('pc').fate_policy)
        wounded=commit(landed,PcFallingProof(hazard,test,result,decline))
        self.assertIsNotNone(wounded.pending_wound)
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
        decline=PcFateDecline('pc',wounded.pending_wound.request_id,'wound',wounded.source.participant('pc').fate_policy)
        completed=commit(wounded,PcWoundCompletionProof(completion,decline))
        acknowledged=commit(completed,build_pc_falling_acknowledgement(completed))
        self.assertTrue(acknowledged.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertEqual(len(acknowledged.participant('pc').injury.wounds),2)
        self.assertEqual(replace(deepcopy(acknowledged)),acknowledged)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(landed,proof)

    def test_refused_sentient_fall_uses_only_actual_gm_clear_landing_and_preserves_wound(self):
        state=falling_prefix(undead=True)
        request=expected_pc_portal_forced_movement(state)
        proof=execute_pc_portal_forced_movement(request,SequenceRandom((10,10,10,1,1,1)))
        landed=PcMeleeStep(state,proof).state
        self.assertTrue(proof.segments[0].blocked)
        self.assertEqual(len(proof.segments),2)
        self.assertEqual(proof.outcome.id,'actual:fall-fallback')
        self.assertEqual(proof.segments[-1].crossings,())
        self.assertFalse(battlefield_is_midair(landed.battlefield,'pc'))
        self.assertEqual(landed.participant('pc').injury.wounds,state.participant('pc').injury.wounds)
        self.assertEqual(landed.participant('pc').fate,state.participant('pc').fate)
        self.assertIs(expected_pc_falling_request(landed).forced_movement,proof)

    def test_missing_blocked_outcome_refuses_preparation_before_any_portal_roll(self):
        state=falling_prefix(undead=True,outcome=False)
        with self.assertRaisesRegex(ValueError,'before any Test'):
            expected_pc_portal_forced_movement(state)

"""Short real world-Prayer journals; no Monte Carlo or whole-Faith admission."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from tests.support.faith_prayers import declined_prayer_effect

from tests.helpers import SequenceRandom
from tests.integration.test_pc_initial_morr_prayer import source,allied_source
from tests.integration.test_pc_morr_combat import start_attack,strike,finish_turn,commit
from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_catalog import PrayerId,prayer_definition
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.faith_world_context_models import FaithWorldContext,BeastCommandOffer
from towr.domain.faith_world_models import (
    BeastOrderFacts,NaturalShelterOffer,NaturalShelterKind,ShelterDeparture,
    HarvestOffer,HarvestFood,HarvestFoodKind,HarvestFoodDisposition,FoodDispositionKind,
    LivingIndividual,LivingCensus,ShipFacts,ShipSight,ShipBecalmingRelease,
    SocialSetting,GazeFact,SpeechKind,EagleViewFact,
)
from towr.domain.faith_world_prayer_models import (
    LordOfTheWildResult,RhyaShelterResult,RhyaHarvestResult,RhyaChildrenResult,
    WindsPrayerResult,WindsMode,RichManPrayerResult,ShacklesTruthResult,EaglesEyesResult,
)
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,pc_melee_round_participants,PcAttackerStaggerProof
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_prayer_world_models import (
    PcWorldPrayerEffect,PcWorldObservationProof,pc_prayer_world_context,pc_world_prayer_test_request,
)
from towr.domain.turn_models import CombatSide,CombatRoundAdvanceRequest
from towr.domain.resolution_models import AttackerStaggerRequest
from towr.rules.turn_resolution import advance_combat_round
from towr.rules.test_resolution import resolve_test


PAID=(PrayerId.LORD_OF_THE_WILD,PrayerId.RHYAS_SHELTER,PrayerId.RHYAS_HARVEST,
    PrayerId.RHYAS_CHILDREN,PrayerId.WINDS_FAIR_AND_FOUL,PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF,
    PrayerId.SHACKLES_OF_TRUTH,PrayerId.EAGLES_EYES)


def initial(prayer,*,role='pc'):
    deity=prayer_definition(prayer).deity
    if role=='pc':
        scene=source(held=True,rank=3,deity=deity);actor='pc'
        member=scene.party[0]
        scene=replace(scene,party=(replace(member,pc=replace(member.pc,reason=3,willpower=5)),))
    else:
        scene=allied_source();actor='ally' if role=='ally' else 'minion1'
        priest=scene.npc_allies[0].definition.generated_components
        priest=replace(priest,talents=faith_talents(3,deity=deity),reason=3,willpower=5)
        context=scene.battlefield.faith_context
        if role=='ally':
            scene=replace(scene,npc_allies=(priest.participant(actor,side=CombatSide.PLAYERS_AND_ALLIES),))
        else:
            plain=source(held=True)
            member=plain.party[0]
            member=replace(member,talents=(),faith=None,talent_facts=None)
            scene=replace(plain,party=(member,),enemies=(priest.participant(actor),),
                battlefield=replace(plain.battlefield,faith_context=replace(context,
                    consciousness=(FaithConsciousnessFact('gm:enemy-awake',actor,True),))))
    scene=replace(scene,max_rounds=3)
    prepared=prepare_pc_melee_state(scene)
    field=prepared.battlefield
    ids=tuple(row.entity_id for row in field.spatial.placements)
    target='minion1' if actor!='minion1' else 'pc'
    zone=field.spatial.placement_for(actor).zone_id
    food=lambda batch:HarvestOffer('gm:food',batch,actor,'actual:soil',(actor,),
        'gm:handful',(HarvestFood(batch+':fruit',HarvestFoodKind.FRUIT,2),))
    world=FaithWorldContext(scene.battlefield.faith_context.gm_confirmation_id,(*ids,'beast'),
        beast_orders=(BeastCommandOffer('gm:beast','beast','guard',True,False,False,(actor,)),),
        shelter_offers=(NaturalShelterOffer('gm:shelter','refuge',actor,'road','refuge:location','north',
            NaturalShelterKind.CAVE,35,('firewood','flint'),True),),
        harvest_offers=(food('food:1'),food('food:2')),
        living_census=LivingCensus('gm:census',field.spatial.graph.zone_ids,(
            LivingIndividual('beast','wolf',zone,'actual:den'),)),
        ships=(ShipFacts('gm:ship','ship','harbour','voyage',True,(actor,)),),
        ship_sights=(ShipSight('ship:visible','gm:sight',actor,'ship',True),),
        social_settings=(SocialSetting('gm:setting','setting','hall','formal:attire'),),
        gazes=(GazeFact('gaze:held','gm:gaze','gaze:connection',actor,target,True),),
        eagle_views=(EagleViewFact('gm:eagle','eagle',actor,'vantage','eagle:location',True,('seen:gate',)),))
    scene=replace(scene,battlefield=replace(scene.battlefield,
        faith_context=replace(scene.battlefield.faith_context,world=world)))
    before=prepare_pc_melee_state(scene)
    if role=='enemy':
        before=miss_turn(before)
    return before,actor


def paid(before,actor,prayer,*,foul=False,batch=0,willpower=True):
    world=before.source.battlefield.faith_context.world
    targets=((world.beast_orders[0].beast_id,) if prayer is PrayerId.LORD_OF_THE_WILD else
        (world.ships[0].ship_id,) if prayer is PrayerId.WINDS_FAIR_AND_FOUL else
        (world.gazes[0].target_id,) if prayer is PrayerId.SHACKLES_OF_TRUTH else (actor,))
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,prayer,targets))
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    test=None
    if prayer is PrayerId.LORD_OF_THE_WILD or willpower and prayer in (
            PrayerId.RHYAS_CHILDREN,PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF):
        request=pc_world_prayer_test_request(before,action)
        test=PrayerTestResult(request,resolve_test(request.test,SequenceRandom((1,1,1))))
    if prayer is PrayerId.LORD_OF_THE_WILD:
        offer=world.beast_orders[0]
        result=LordOfTheWildResult(source,BeastOrderFacts(offer.gm_confirmation_id,offer.beast_id,
            offer.intended_order_id,offer.intended_order_id,offer.within_understanding,
            offer.great_danger,offer.far_from_hunting_grounds,False),test)
    elif prayer is PrayerId.RHYAS_SHELTER:result=RhyaShelterResult(source,world.shelter_offers[0])
    elif prayer is PrayerId.RHYAS_HARVEST:result=RhyaHarvestResult(source,world.harvest_offers[batch])
    elif prayer is PrayerId.RHYAS_CHILDREN:result=RhyaChildrenResult(source,world.living_census,test)
    elif prayer is PrayerId.WINDS_FAIR_AND_FOUL:
        result=WindsPrayerResult(source,world.ships[0],WindsMode.FOUL if foul else WindsMode.FAIR,
            world.ship_sights[0] if foul else None)
    elif prayer is PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF:result=RichManPrayerResult(source,world.social_settings[0],(),test)
    elif prayer is PrayerId.SHACKLES_OF_TRUTH:result=ShacklesTruthResult(source,world.gazes[0])
    else:result=EaglesEyesResult(source,world.eagle_views[0])
    proof=declined_prayer_effect(action,PcWorldPrayerEffect(result))
    return PcMeleeStep(before,proof).state,proof


def observe(before,instance,event,identifier=None):
    proof=PcWorldObservationProof(identifier or event.id,before,instance,event)
    return PcMeleeStep(before,proof).state,proof


def next_pc_round(before):
    ended=miss_turn(finish_turn(before))
    return commit(ended,advance_combat_round(CombatRoundAdvanceRequest(ended.source.id+':r1:advance',
        ended.round_state,pc_melee_round_participants(ended))))


def miss_turn(before):
    attacked=strike(start_attack(before),attacker_value=10)
    # A real Close miss has a mandatory acknowledgement even when both Tests
    # fail. Resolve that actual request before ending the turn.
    for request in attacked.pending:
        if type(request) is not AttackerStaggerRequest:raise AssertionError('unexpected test consequence')
        attacked=commit(attacked,PcAttackerStaggerProof(request))
    return finish_turn(attacked)


class PcWorldPrayerTests(TestCase):
    def test_combat_beast_order_cannot_be_recorded_while_its_controller_ignores_it(self):
        before,actor=initial(PrayerId.LORD_OF_THE_WILD)
        scene=before.source
        context=scene.battlefield.faith_context
        offer=replace(context.world.beast_orders[0],beast_id='minion1')
        world=replace(context.world,beast_orders=(offer,))
        before=prepare_pc_melee_state(replace(scene,battlefield=replace(scene.battlefield,
            faith_context=replace(context,world=world))))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.LORD_OF_THE_WILD,('minion1',)))
        source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        test_request=pc_world_prayer_test_request(before,action)
        test=PrayerTestResult(test_request,resolve_test(test_request.test,SequenceRandom((1,1,1))))
        effect=LordOfTheWildResult(source,BeastOrderFacts(offer.gm_confirmation_id,'minion1',
            offer.intended_order_id,offer.intended_order_id,True,False,False,False),test)
        with self.assertRaisesRegex(ValueError,'combat beast command'):
            PcPrayerEffectProof(action,PcWorldPrayerEffect(effect))
        self.assertEqual(before.history,())

    def test_eight_world_actions_have_real_paid_pc_ally_and_enemy_journals(self):
        for role in ('pc','ally','enemy'):
            for prayer in PAID:
                with self.subTest(role=role,prayer=prayer):
                    before,actor=initial(prayer,role=role)
                    after,proof=paid(before,actor,prayer)
                    self.assertEqual(after.history[-1],proof)
                    self.assertEqual(after.round_state,proof.action.prayer.round_state)
                    self.assertEqual(after.battlefield,before.battlefield)
                    self.assertEqual(tuple(row.entity_id for row in after.round_state.participants),
                        tuple(row.entity_id for row in before.round_state.participants))
                    self.assertNotIn('beast',tuple(row.entity_id for row in after.round_state.participants))
                    view=pc_prayer_world_context(after)
                    self.assertEqual(view.invocations.results,(proof.effect.effect,))
                    if role!='pc':self.assertIsNone(proof.action.actor_fate)
                    self.assertEqual(replace(deepcopy(after)),after)

    def test_harvest_tracks_real_food_disposal_before_a_later_paid_batch(self):
        before,actor=initial(PrayerId.RHYAS_HARVEST)
        first,proof=paid(before,actor,PrayerId.RHYAS_HARVEST)
        view=pc_prayer_world_context(first)
        self.assertFalse(view.harvests[0].may_invoke_again)
        disposition=HarvestFoodDisposition('eat','gm:eat','food:1','food:1:fruit',2,FoodDispositionKind.CONSUMED)
        eaten,event=observe(first,proof.effect.source.activation.instance_id,disposition)
        self.assertEqual(eaten.round_state,first.round_state)
        self.assertEqual(eaten.party,first.party)
        self.assertTrue(pc_prayer_world_context(eaten).harvests[0].may_invoke_again)
        next_turn=next_pc_round(eaten)
        second,_=paid(next_turn,actor,PrayerId.RHYAS_HARVEST,batch=1)
        self.assertEqual(tuple(stock.remaining for stock in pc_prayer_world_context(second).harvests[0].stock),(0,2))
        with self.assertRaises(ValueError):PcMeleeStep(eaten,event)
        with self.assertRaises(ValueError):observe(eaten,proof.effect.source.activation.instance_id,disposition)

    def test_shelter_departure_is_world_only_and_the_same_refuge_cannot_reappear(self):
        before,actor=initial(PrayerId.RHYAS_SHELTER)
        after,proof=paid(before,actor,PrayerId.RHYAS_SHELTER)
        instance=proof.effect.source.activation.instance_id
        departed,_=observe(after,instance,ShelterDeparture('leave','gm:leave',actor,'refuge','road:next'))
        self.assertFalse(pc_prayer_world_context(departed).shelters[0].rediscoverable)
        self.assertEqual(departed.battlefield,after.battlefield)
        later=next_pc_round(departed)
        with self.assertRaisesRegex(ValueError,'cannot be found again'):paid(later,actor,PrayerId.RHYAS_SHELTER)

    def test_foul_winds_keep_actual_latest_sight_loss_until_explicit_hour_boundary(self):
        before,actor=initial(PrayerId.WINDS_FAIR_AND_FOUL)
        after,proof=paid(before,actor,PrayerId.WINDS_FAIR_AND_FOUL,foul=True)
        instance=proof.effect.source.activation.instance_id
        unseen,_=observe(after,instance,ShipSight('lost','gm:lost',actor,'ship',False))
        self.assertTrue(pc_prayer_world_context(unseen).winds[0].all_propulsion_blocked_by_prayer)
        released,_=observe(unseen,instance,ShipBecalmingRelease('released','gm:release','ship','lost',75))
        self.assertFalse(pc_prayer_world_context(released).winds[0].active)
        self.assertEqual(released.round_state,after.round_state)
        with self.assertRaises(ValueError):ShipBecalmingRelease('too:early','gm:release','ship','lost',59)

    def test_gaze_break_and_eagle_view_updates_do_not_force_answers_or_apply_blinded(self):
        before,actor=initial(PrayerId.SHACKLES_OF_TRUTH)
        after,proof=paid(before,actor,PrayerId.SHACKLES_OF_TRUTH)
        view=pc_prayer_world_context(after).truths[0]
        self.assertFalse(view.permits_speech(SpeechKind.DIRECT_FALSEHOOD))
        self.assertTrue(view.permits_speech(SpeechKind.SILENCE))
        released,_=observe(after,proof.effect.source.activation.instance_id,
            replace(proof.effect.effect.gaze,id='gaze:broken',held=False))
        self.assertTrue(pc_prayer_world_context(released).truths[0].permits_speech(SpeechKind.DIRECT_FALSEHOOD))
        before,actor=initial(PrayerId.EAGLES_EYES)
        after,proof=paid(before,actor,PrayerId.EAGLES_EYES)
        changed,_=observe(after,proof.effect.source.activation.instance_id,
            replace(proof.effect.effect.initial_view,eagle_location_id='eagle:new',viewed_object_ids=('seen:bridge',)),
            'actual:eagle:view')
        self.assertEqual(pc_prayer_world_context(changed).eagles[0].viewed_object_ids,('seen:bridge',))
        self.assertTrue(pc_prayer_world_context(changed).eagles[0].local_vision_replaced)
        self.assertEqual(changed.party,after.party)

    def test_foreign_offer_wrong_test_cold_mutation_and_replay_fail_closed(self):
        before,actor=initial(PrayerId.LORD_OF_THE_WILD)
        after,proof=paid(before,actor,PrayerId.LORD_OF_THE_WILD)
        with self.assertRaises(ValueError):PcMeleeStep(after,proof)
        wrong=replace(proof.effect.effect,order=replace(proof.effect.effect.order,gm_confirmation_id='unconfirmed:offer'))
        with self.assertRaises(ValueError):PcPrayerEffectProof(proof.action,PcWorldPrayerEffect(wrong))
        test=proof.effect.effect.willpower
        foreign=replace(test.source,test=replace(test.source.test,id='borrowed:test'))
        fake=PrayerTestResult(foreign,resolve_test(foreign.test,SequenceRandom((1,1,1))))
        with self.assertRaisesRegex(ValueError,'actual Willpower Test'):
            PcPrayerEffectProof(proof.action,PcWorldPrayerEffect(replace(proof.effect.effect,willpower=fake)))
        damaged=deepcopy(proof)
        object.__setattr__(damaged.effect.effect,'accepted_order_id','different:order')
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(before,damaged)

    def test_world_registry_does_not_invent_short_range_positions_for_shackles(self):
        before,actor=initial(PrayerId.SHACKLES_OF_TRUTH)
        world=before.source.battlefield.faith_context.world
        self.assertIn('beast',world.actor_ids)
        self.assertNotIn('beast',tuple(row.entity_id for row in before.battlefield.spatial.placements))
        gaze=replace(world.gazes[0],target_id='beast')
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.SHACKLES_OF_TRUTH,('beast',)))
        source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        with self.assertRaises(ValueError):ShacklesTruthResult(source,gaze)

    def test_current_census_observation_updates_perception_without_new_test_or_combat_position(self):
        before,actor=initial(PrayerId.RHYAS_CHILDREN)
        after,proof=paid(before,actor,PrayerId.RHYAS_CHILDREN,willpower=False)
        original=proof.effect.effect
        other=next(zone for zone in after.battlefield.spatial.graph.zone_ids
            if zone!=original.census.individuals[0].zone_id)
        census=replace(original.census,gm_confirmation_id='gm:current-census',
            individuals=(replace(original.census.individuals[0],zone_id=other,location_id='actual:new:den'),))
        changed,event=observe(after,proof.effect.source.activation.instance_id,census,'actual:census:update')
        view=pc_prayer_world_context(changed)
        self.assertEqual(view.current_senses[0].knowledge,())
        self.assertEqual(view.senses[0],original)
        self.assertEqual(view.senses[0].knowledge[0].location_id,'actual:den')
        self.assertEqual(changed.battlefield,after.battlefield)
        self.assertEqual(changed.party,after.party)
        self.assertEqual(changed.round_state,after.round_state)
        forged=replace(census,individuals=(LivingIndividual('minion1','human',other,'false:position'),))
        with self.assertRaisesRegex(ValueError,'actual known current position'):
            observe(changed,proof.effect.source.activation.instance_id,forged,'false:census')
        with self.assertRaises(ValueError):PcMeleeStep(changed,event)

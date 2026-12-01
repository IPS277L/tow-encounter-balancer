"""Concrete world facts and state for all nine narrative Prayers; no combat."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_prayer_action import started
from tests.unit.test_faith_prayer_catalog_actions import prepared_prayer
from tests.unit.test_faith_favour_components import favour
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_observance_models import FaithObservanceLedger,FaithObservanceEvent,FaithObservanceKind
from towr.domain.faith_prayer_action_models import execute_faith_prayer,faith_prayer_declaration
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult
from towr.domain.faith_undead_prayer_models import FaithCorpseFact
from towr.domain.faith_world_models import (
    BeastOrderFacts,NaturalShelterKind,NaturalShelterOffer,ShelterDeparture,
    HarvestFoodKind,HarvestFood,HarvestOffer,FoodDispositionKind,HarvestFoodDisposition,
    LivingIndividual,LivingCensus,ShipFacts,ShipSight,ShipVoyageCompletion,ShipBecalmingRelease,
    SocialSetting,GazeFact,SpeechKind,EagleViewFact,WorldSessionStart,RanaldGameFact,RanaldGameOutcome,
)
from towr.domain.faith_world_prayer_models import (
    LordOfTheWildResult,RhyaShelterResult,RhyaShelterState,RhyaHarvestResult,RhyaHarvestHistory,
    RhyaChildrenResult,WindsMode,WindsPrayerResult,WindsPrayerState,RichManPrayerResult,
    ShacklesTruthResult,ShacklesTruthState,EaglesEyesResult,EaglesEyesState,
    RanaldLuckResult,RanaldLuckHistory,WorldPrayerInvocations,
)
from towr.domain.faith_world_favour_models import (
    RhyaMealFact,RhyaWelcomeFact,TaalFollowingFact,MorrMortalityFact,MorrCorpseAgeFact,
    WorldPenaltyCause,WorldPenaltyFact,WildWolfFact,WolfRecognition,RanaldGamblingFact,RanaldWitnessFact,
    VerenaSpeechFact,VerenaReferenceFact,ManannWaterFacts,rhya_meal_satisfies_day,rhya_welcoming_home,
    taal_knows_followed,morr_knows_near_death,morr_corpse_age,narrative_penalty_prevented,
    ulric_wolf_recognition,ranald_gambling_opportunity,ranald_witnesses_cannot_agree,
    verena_credible_to,verena_reference,manann_water_protection,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill,TestRequest,TestProfile
from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import reserve_combat_action_slot


def paid(prayer,targets=None,*,actor='pc',round_number=1,ally_zone='near',npc_zone='near'):
    request=prepared_prayer(prayer,actor=actor)
    start=started(actor,round=round_number)
    clock=reserve_combat_action_slot(CombatActionSlotRequest('reserve',start.state,actor,
        faith_prayer_declaration(prayer),ActionSlotGrant.STANDARD)).state
    action=prayer.value+':'+str(round_number)+':'+actor
    activation=replace(request.activation,instance_id=action+':instance',activation_action_id=action,
        activation_round=round_number,activation_turn_id=start.request_id,target_ids=targets or (actor,))
    request=replace(request,id=action,round_state=clock,turn_start=start,activation=activation)
    payment=execute_faith_prayer(request)
    graph=ZoneGraph(('near','adjacent','far'),(ZoneConnection('near','adjacent'),ZoneConnection('adjacent','far')))
    field=PcBattlefieldState(SpatialBattleState(graph,(
        SpatialEntityPlacement('pc','allies','near'),SpatialEntityPlacement('ally','allies',ally_zone),
        SpatialEntityPlacement('npc','enemies',npc_zone)),round_number=round_number),())
    return PaidPrayerEffectSource(payment,payment.observance,field)


def wp(actor='pc',values=(1,),identifier='willpower'):
    source=PrayerTestRequest(actor,Skill.WILLPOWER,TestRequest(identifier,TestProfile(len(values),5)))
    return PrayerTestResult(source,resolve_test(source.test,SequenceRandom(values)))


def suspended(source):
    actor=source.activation.actor_id
    breach=FaithObservanceEvent('breach',actor,'battle',FaithObservanceKind.BREACH,'actual:breach')
    return replace(source,observance=replace(source.observance,entries=(*source.observance.entries,breach)))


def harvest_offer(label='one'):
    return HarvestOffer('gm:harvest',label,'pc','soil',('pc','ally'),'gm:handful',(
        HarvestFood(label+':fruit',HarvestFoodKind.FRUIT,2),
        HarvestFood(label+':vegetables',HarvestFoodKind.VEGETABLE,1)))


class FaithWorldPrayerTests(TestCase):
    def test_lord_of_the_wild_needs_actual_willpower_understanding_and_safe_order(self):
        source=paid(PrayerId.LORD_OF_THE_WILD,('beast',))
        order=BeastOrderFacts('gm:beast','beast','guard','guard',True,False,False,False)
        result=LordOfTheWildResult(source,order,wp())
        self.assertEqual(result.accepted_order_id,'guard')
        self.assertFalse(hasattr(result,'side_id'));self.assertFalse(hasattr(result,'extra_action'))
        for changes in ({'within_understanding':False},{'great_danger':True},{'far_from_hunting_grounds':True}):
            self.assertIsNone(LordOfTheWildResult(source,replace(order,**changes),wp()).accepted_order_id)
        self.assertIsNone(LordOfTheWildResult(source,order,wp(values=(10,))).accepted_order_id)
        misunderstood=replace(order,complication_applied=True,interpreted_order_id='guard:misunderstood',complication_test_id='willpower')
        self.assertEqual(LordOfTheWildResult(source,misunderstood,wp()).accepted_order_id,'guard:misunderstood')
        with self.assertRaises(ValueError):replace(order,interpreted_order_id='other')
        with self.assertRaises(ValueError):LordOfTheWildResult(source,order,wp(actor='npc'))

    def test_rhya_natural_shelter_lasts_while_resting_then_cannot_be_found_again(self):
        source=paid(PrayerId.RHYAS_SHELTER)
        offer=NaturalShelterOffer('gm:shelter','cave','pc','road','cave:site','north',
            NaturalShelterKind.CAVE,35,('dry:wood','flint'),True)
        prayer=RhyaShelterResult(source,offer)
        state=RhyaShelterState(prayer)
        self.assertTrue(state.available_for_rest)
        departure=ShelterDeparture('leave','gm:leave','pc','cave','road:next')
        after=replace(state,departures=(departure,))
        self.assertFalse(after.available_for_rest);self.assertFalse(after.rediscoverable)
        self.assertEqual(prayer.offer.fire_material_ids,('dry:wood','flint'))
        with self.assertRaises(ValueError):replace(offer,walk_seconds=60)
        with self.assertRaises(ValueError):RhyaShelterResult(source,replace(offer,in_wilderness=False))
        with self.assertRaises(ValueError):replace(after,departures=(departure,departure))

    def test_harvest_actual_food_prevents_reinvocation_until_all_consumed_or_returned(self):
        first=RhyaHarvestResult(paid(PrayerId.RHYAS_HARVEST),harvest_offer())
        second=RhyaHarvestResult(paid(PrayerId.RHYAS_HARVEST,round_number=2),harvest_offer('two'))
        state=RhyaHarvestHistory('pc',(first,))
        self.assertFalse(state.may_invoke_again)
        with self.assertRaises(ValueError):replace(state,events=(first,second))
        eaten=HarvestFoodDisposition('eat','gm:eat','one','one:fruit',1,FoodDispositionKind.CONSUMED)
        returned=HarvestFoodDisposition('return','gm:return','one','one:fruit',1,FoodDispositionKind.RETURNED_TO_EARTH)
        vegetables=HarvestFoodDisposition('eat:veg','gm:eat','one','one:vegetables',1,FoodDispositionKind.CONSUMED)
        cleared=replace(state,events=(first,eaten,returned,vegetables))
        self.assertTrue(cleared.may_invoke_again)
        self.assertTrue(all(item.remaining==0 for item in cleared.stock))
        self.assertFalse(replace(cleared,events=(*cleared.events,second)).may_invoke_again)
        with self.assertRaises(ValueError):replace(state,events=(first,replace(eaten,quantity=3)))
        with self.assertRaises(ValueError):replace(state,events=(first,eaten,eaten))
        with self.assertRaises(ValueError):replace(state,events=(first,replace(eaten,batch_id='unknown')))

    def test_children_learns_real_count_species_locations_with_optional_zone_extension(self):
        source=paid(PrayerId.RHYAS_CHILDREN,ally_zone='adjacent')
        census=LivingCensus('gm:life',('near','adjacent','far'),(
            LivingIndividual('pc','human','near','road:pc'),LivingIndividual('npc','goblin','near','road:npc'),
            LivingIndividual('ally','human','adjacent','wood:ally'),LivingIndividual('fern','fern','far','hill:fern')))
        base=RhyaChildrenResult(source,census)
        self.assertEqual(tuple(row.id for row in base.sensed),('pc','npc'))
        extended=RhyaChildrenResult(source,census,wp(values=(1,1)))
        self.assertEqual(extended.sensed,census.individuals)
        self.assertEqual(extended.sensed[-1].location_id,'hill:fern')
        self.assertEqual(len(extended.knowledge),4)
        self.assertFalse(hasattr(extended.knowledge[0],'id'))
        self.assertFalse(hasattr(extended,'thoughts'));self.assertFalse(hasattr(extended,'intentions'))
        incomplete=LivingCensus('gm:incomplete',('near',),census.individuals[:2])
        with self.assertRaises(ValueError):RhyaChildrenResult(source,incomplete,wp(values=(1,1)))
        with self.assertRaises(ValueError):replace(census,individuals=(*census.individuals,census.individuals[0]))

    def test_fair_winds_covers_actual_next_voyage_natural_events_without_pirate_immunity(self):
        source=paid(PrayerId.WINDS_FAIR_AND_FOUL,('ship',))
        ship=ShipFacts('gm:ship','ship','harbour','next-voyage',True,('pc',))
        result=WindsPrayerResult(source,ship,WindsMode.FAIR)
        state=WindsPrayerState(result,source)
        self.assertTrue(state.natural_events_protected)
        self.assertTrue(state.natural_voyage_prompt)
        self.assertFalse(hasattr(state,'pirates_cannot_attack'))
        completion=ShipVoyageCompletion('finish','gm:voyage','ship','next-voyage')
        self.assertFalse(replace(state,events=(completion,)).active)
        with self.assertRaises(ValueError):replace(state,events=(replace(completion,voyage_id='other-voyage'),))
        with self.assertRaises(ValueError):WindsPrayerResult(source,replace(ship,blessing_access_actor_ids=()),WindsMode.FAIR)

    def test_foul_winds_uses_real_sight_loss_and_gm_release_after_minimum_hour(self):
        source=paid(PrayerId.WINDS_FAIR_AND_FOUL,('ship',))
        ship=ShipFacts('gm:ship','ship','sea','next-voyage',True,())
        sight=ShipSight('seen','gm:sight','pc','ship',True)
        result=WindsPrayerResult(source,ship,WindsMode.FOUL,sight)
        state=WindsPrayerState(result,source)
        self.assertTrue(state.wind_travel_blocked_by_prayer);self.assertTrue(state.all_propulsion_blocked_by_prayer)
        lost=replace(sight,id='lost',visible=False)
        state=replace(state,events=(lost,))
        self.assertTrue(state.active)  # No automatic one-hour expiry is fabricated.
        for elapsed in (60,90):
            released=ShipBecalmingRelease('release','gm:expiry','ship','lost',elapsed)
            self.assertFalse(replace(state,events=(lost,released)).active)
        with self.assertRaises(ValueError):ShipBecalmingRelease('early','gm:expiry','ship','lost',59)
        with self.assertRaises(ValueError):replace(state,events=(lost,ShipBecalmingRelease('r','gm','ship','foreign-loss',90)))
        hybrid=replace(result,ship=replace(ship,purely_wind_driven=False))
        self.assertFalse(WindsPrayerState(hybrid,source).all_propulsion_blocked_by_prayer)
        with self.assertRaises(ValueError):replace(result,sight=replace(sight,visible=False))

    def test_social_disguise_extends_to_real_short_allies_without_changing_their_side_or_status(self):
        source=paid(PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF)
        setting=SocialSetting('gm:ball','ball','manor','courtly-appearance')
        result=RichManPrayerResult(source,setting,('ally',),wp())
        self.assertEqual(result.appearance_actor_ids,('pc','ally'))
        self.assertFalse(hasattr(result,'unaware'));self.assertFalse(hasattr(result,'status'))
        self.assertEqual(source.activation_battlefield.spatial.placement_for('ally').side_id,'allies')
        self.assertEqual(RichManPrayerResult(source,setting).appearance_actor_ids,('pc',))
        with self.assertRaises(ValueError):RichManPrayerResult(source,setting,('ally',))
        with self.assertRaises(ValueError):RichManPrayerResult(source,setting,('npc',),wp())
        far=paid(PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF,ally_zone='far')
        with self.assertRaises(ValueError):RichManPrayerResult(far,setting,('ally',),wp())

    def test_shackles_forbids_only_direct_lies_while_actual_gaze_remains_unbroken(self):
        source=paid(PrayerId.SHACKLES_OF_TRUTH,('npc',))
        gaze=GazeFact('look','gm:gaze','eyecontact','pc','npc',True)
        prayer=ShacklesTruthResult(source,gaze)
        state=ShacklesTruthState(prayer,source)
        self.assertFalse(state.permits_speech(SpeechKind.DIRECT_FALSEHOOD))
        for kind in (SpeechKind.SILENCE,SpeechKind.OMISSION,SpeechKind.VERBAL_TRICKERY,SpeechKind.TRUTH):
            self.assertTrue(state.permits_speech(kind))
        broken=replace(gaze,id='look-away',held=False)
        restored=replace(gaze,id='look-back')
        after=replace(state,gaze_events=(broken,restored))
        self.assertFalse(after.active);self.assertTrue(after.permits_speech(SpeechKind.DIRECT_FALSEHOOD))
        self.assertFalse(replace(state,current_source=suspended(source)).active)
        far=paid(PrayerId.SHACKLES_OF_TRUTH,('npc',),npc_zone='far')
        with self.assertRaises(ValueError):ShacklesTruthResult(far,gaze)

    def test_eagle_is_current_actual_remote_view_instead_of_local_sight_not_blinded(self):
        source=paid(PrayerId.EAGLES_EYES)
        view=EagleViewFact('gm:mile','eagle','pc','forest','pine',True,('tower','road'))
        prayer=EaglesEyesResult(source,view)
        state=EaglesEyesState(prayer,source,view)
        self.assertTrue(state.local_vision_replaced);self.assertEqual(state.viewed_object_ids,('tower','road'))
        self.assertFalse(hasattr(state,'blinded'))
        moved=replace(view,gm_confirmation_id='gm:new-mile',owner_location_id='village',eagle_location_id='hill')
        self.assertEqual(replace(state,view=moved).view,moved)
        with self.assertRaises(ValueError):replace(state,view=replace(moved,within_mile_confirmed=False))
        inactive=replace(state,current_source=suspended(source))
        self.assertFalse(inactive.local_vision_replaced);self.assertEqual(inactive.viewed_object_ids,())

    def test_ranald_luck_uses_actual_session_start_game_and_one_spend_only_pc_grant(self):
        source=FaithObservanceLedger(favour(DeityId.RANALD,actor='pc'))
        session=WorldSessionStart('start','gm:session','session',('pc',))
        game=RanaldGameFact('game','gm:game','start','session','pc',RanaldGameOutcome.WON)
        result=RanaldLuckResult(source,session,game)
        self.assertEqual(result.grant.amount,1);self.assertFalse(result.grant.burn_allowed)
        self.assertFalse(hasattr(result,'fate_state'))
        for outcome in (RanaldGameOutcome.LOST,RanaldGameOutcome.DRAW):
            self.assertIsNone(RanaldLuckResult(source,session,replace(game,outcome=outcome)).grant)
        with self.assertRaises(ValueError):RanaldLuckHistory((result,replace(result,game=replace(game,id='alias'))))
        npc=FaithObservanceLedger(favour(DeityId.RANALD,actor='npc'))
        with self.assertRaises(ValueError):RanaldLuckResult(npc,session,replace(game,actor_id='npc'))
        with self.assertRaises(ValueError):RanaldLuckResult(source,session,replace(game,session_start_id='late'))

    def test_world_results_retain_real_payment_and_reject_alias_or_cold_source_tampering(self):
        source=paid(PrayerId.RHYAS_HARVEST)
        result=RhyaHarvestResult(source,harvest_offer())
        self.assertEqual(WorldPrayerInvocations((result,)).results,(result,))
        with self.assertRaises(ValueError):WorldPrayerInvocations((result,deepcopy(result)))
        corrupted=deepcopy(result)
        object.__setattr__(corrupted.offer.food[0],'quantity',True)
        with self.assertRaises((TypeError,ValueError)):WorldPrayerInvocations((corrupted,))
        with self.assertRaises(ValueError):RhyaHarvestResult(paid(PrayerId.RHYAS_SHELTER),harvest_offer())

    def test_all_eight_ordinary_world_prayers_use_the_same_actual_npc_sources(self):
        actor='npc'
        lord=paid(PrayerId.LORD_OF_THE_WILD,('beast',),actor=actor)
        shelter=paid(PrayerId.RHYAS_SHELTER,actor=actor)
        harvest=paid(PrayerId.RHYAS_HARVEST,actor=actor)
        children=paid(PrayerId.RHYAS_CHILDREN,actor=actor)
        winds=paid(PrayerId.WINDS_FAIR_AND_FOUL,('ship',),actor=actor)
        disguise=paid(PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF,actor=actor)
        truth=paid(PrayerId.SHACKLES_OF_TRUTH,('pc',),actor=actor)
        eagle=paid(PrayerId.EAGLES_EYES,actor=actor)
        results=(
            LordOfTheWildResult(lord,BeastOrderFacts('gm','beast','guard','guard',True,False,False,False),wp(actor=actor)),
            RhyaShelterResult(shelter,NaturalShelterOffer('gm','tree','npc','wood','tree:site','east',
                NaturalShelterKind.FALLEN_TREE,20,('wood',),True)),
            RhyaHarvestResult(harvest,replace(harvest_offer(),actor_id='npc',fed_actor_ids=('npc',))),
            RhyaChildrenResult(children,LivingCensus('gm',('near',),(LivingIndividual('npc','human','near','path'),))),
            WindsPrayerResult(winds,ShipFacts('gm','ship','port','voyage',True,('npc',)),WindsMode.FAIR),
            RichManPrayerResult(disguise,SocialSetting('gm','camp','camp:site','soldier')),
            ShacklesTruthResult(truth,GazeFact('look','gm','gaze','npc','pc',True)),
            EaglesEyesResult(eagle,EagleViewFact('gm','eagle','npc','camp','pine',True,('road',))),
        )
        for result in results:
            with self.subTest(prayer=result.source.activation.prayer_id):
                self.assertEqual(WorldPrayerInvocations((result,)).results,(result,))
                self.assertEqual(result.source.activation.actor_id,'npc')


class NarrativeFavourTests(TestCase):
    def source(self,deity,active=True):
        return FaithObservanceLedger(favour(deity,actor='pc',active=active))

    def test_rhya_real_modest_meal_and_most_welcoming_existing_home(self):
        meal=RhyaMealFact('gm','pc','bread',True)
        home=RhyaWelcomeFact('gm','pc','village','home:host',('ally',))
        self.assertTrue(rhya_meal_satisfies_day(self.source(DeityId.RHYA),meal))
        self.assertEqual(rhya_welcoming_home(self.source(DeityId.RHYA),home),'home:host')
        self.assertFalse(rhya_meal_satisfies_day(self.source(DeityId.RHYA,False),meal))
        self.assertFalse(rhya_meal_satisfies_day(self.source(DeityId.RHYA),replace(meal,modest_or_better=False)))

    def test_taal_following_knows_fact_without_revealing_stalker_or_thoughts(self):
        fact=TaalFollowingFact('gm','pc',True,True)
        self.assertTrue(taal_knows_followed(self.source(DeityId.TAAL),fact))
        self.assertFalse(taal_knows_followed(self.source(DeityId.TAAL),replace(fact,being_followed=False)))
        self.assertIsNone(taal_knows_followed(self.source(DeityId.TAAL),replace(fact,in_wilderness=False)))
        self.assertFalse(hasattr(fact,'stalker_id'))

    def test_morr_real_conversation_and_touched_corpse_age_do_not_infer_death_from_hp(self):
        mortality=MorrMortalityFact('gm','pc','person',True,True)
        corpse=FaithCorpseFact('body','near','gm:body','gm:dead',('pc',))
        age=MorrCorpseAgeFact('gm:age','pc',corpse,True,120)
        self.assertTrue(morr_knows_near_death(self.source(DeityId.MORR),mortality))
        self.assertEqual(morr_corpse_age(self.source(DeityId.MORR),age),120)
        self.assertIsNone(morr_corpse_age(self.source(DeityId.MORR),replace(age,touching=False)))
        self.assertIsNone(morr_knows_near_death(self.source(DeityId.MORR),replace(mortality,currently_speaking_with=False)))

    def test_ulric_cold_wolf_and_morr_death_unnerving_are_specific_source_permissions(self):
        cold=WorldPenaltyFact('gm','pc','penalty:cold',WorldPenaltyCause.COLD)
        death=replace(cold,source_id='penalty:death',cause=WorldPenaltyCause.UNNERVED_BY_DEATH)
        other=replace(cold,cause=WorldPenaltyCause.OTHER)
        self.assertTrue(narrative_penalty_prevented(self.source(DeityId.ULRIC),cold))
        self.assertFalse(narrative_penalty_prevented(self.source(DeityId.ULRIC),death))
        self.assertTrue(narrative_penalty_prevented(self.source(DeityId.MORR),death))
        self.assertFalse(narrative_penalty_prevented(self.source(DeityId.MORR),other))
        wolf=WildWolfFact('gm','pc','wolf',True)
        self.assertIs(ulric_wolf_recognition(self.source(DeityId.ULRIC),wolf),WolfRecognition.FELLOW_HUNTER_AND_POTENTIAL_RIVAL)
        self.assertIsNone(ulric_wolf_recognition(self.source(DeityId.ULRIC),replace(wolf,actual_wild_wolf=False)))

    def test_ranald_real_gambling_and_disagreeing_witnesses_do_not_invent_win_or_invisibility(self):
        gamble=RanaldGamblingFact('gm','pc','prison','dice-game')
        witnesses=RanaldWitnessFact('gm','pc','incident',True,('watchman','merchant'))
        self.assertEqual(ranald_gambling_opportunity(self.source(DeityId.RANALD),gamble),'dice-game')
        self.assertTrue(ranald_witnesses_cannot_agree(self.source(DeityId.RANALD),witnesses))
        self.assertFalse(ranald_witnesses_cannot_agree(self.source(DeityId.RANALD),replace(witnesses,caught_in_nefarious_activity=False)))
        self.assertFalse(hasattr(gamble,'win_probability'))

    def test_verena_truthful_credibility_and_real_library_reference_leave_conclusions_alone(self):
        speech=VerenaSpeechFact('gm','pc','utterance',False,('listener',))
        reference=VerenaReferenceFact('gm','pc','library','query','shelf:book')
        self.assertEqual(verena_credible_to(self.source(DeityId.VERENA),speech),('listener',))
        self.assertEqual(verena_credible_to(self.source(DeityId.VERENA),replace(speech,contains_direct_falsehood=True)),())
        self.assertEqual(verena_reference(self.source(DeityId.VERENA),reference),'shelf:book')
        self.assertFalse(hasattr(speech,'listener_conclusions'))

    def test_manann_real_open_water_rescue_and_fishing_not_spell_drowning_or_extra_penalties(self):
        facts=ManannWaterFacts('gm','pc','sea',True,True,True,'boat:nearest',True,('no-net','no-rod'))
        result=manann_water_protection(self.source(DeityId.MANANN),facts)
        self.assertTrue(result.prevents_seasickness);self.assertTrue(result.prevents_open_water_drowning)
        self.assertEqual(result.eventual_rescue_destination_id,'boat:nearest')
        self.assertEqual(result.ignored_fishing_gear_penalty_ids,('no-net','no-rod'))
        spell=replace(facts,fallen_into_open_water=False,cast_adrift=False,nearest_rescue_destination_id=None)
        self.assertFalse(manann_water_protection(self.source(DeityId.MANANN),spell).prevents_open_water_drowning)
        self.assertFalse(manann_water_protection(self.source(DeityId.MANANN,False),facts).prevents_seasickness)
        with self.assertRaises(ValueError):replace(result,prevents_open_water_drowning=False)

    def test_narrative_favours_require_current_owner_and_complete_actual_gm_types(self):
        fact=RhyaMealFact('gm','pc','meal',True)
        with self.assertRaises(ValueError):rhya_meal_satisfies_day(self.source(DeityId.RHYA),replace(fact,actor_id='npc'))
        with self.assertRaises(TypeError):rhya_meal_satisfies_day(self.source(DeityId.RHYA),True)
        self.assertFalse(rhya_meal_satisfies_day(self.source(DeityId.MORR),fact))
        bad=deepcopy(fact);object.__setattr__(bad,'modest_or_better',1)
        with self.assertRaises((TypeError,ValueError)):rhya_meal_satisfies_day(self.source(DeityId.RHYA),bad)

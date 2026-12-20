"""Initial Faith world sources, strict offline schema and lossless references."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from jsonschema import ValidationError
from towr.adapters._faith_world_json import (
    parse_faith_world_context,faith_world_context_document,validate_faith_world_document,
)
from towr.adapters.ranged_json_errors import RangedInputError
from towr.domain.faith_undead_prayer_models import FaithCorpseFact
from towr.domain.faith_world_context_models import FaithWorldContext,BeastCommandOffer
from towr.domain.faith_object_prayer_models import FaithFastenerState,FaithFastenerKind,FaithDeceptionFact,FaithDeceptionKind
from towr.domain.faith_world_models import (
    NaturalShelterKind,NaturalShelterOffer,HarvestFoodKind,HarvestFood,HarvestOffer,
    LivingCensus,LivingIndividual,ShipFacts,ShipSight,SocialSetting,GazeFact,EagleViewFact,
    WorldSessionStart,RanaldGameFact,RanaldGameOutcome,
)
from towr.domain.faith_world_favour_models import (
    RhyaMealFact,RhyaWelcomeFact,TaalFollowingFact,MorrMortalityFact,MorrCorpseAgeFact,
    WorldPenaltyFact,WorldPenaltyCause,WildWolfFact,RanaldGamblingFact,RanaldWitnessFact,
    VerenaSpeechFact,VerenaReferenceFact,ManannWaterFacts,
)


def context():
    actors=('pc','ally','npc','beast','wolf','witness')
    return FaithWorldContext('gm:scene',actors,
        beast_orders=(BeastCommandOffer('gm:beast','beast','guard',True,False,False,('pc','npc')),
            BeastCommandOffer('gm:beast','beast','follow',True,False,False,('pc',))),
        shelter_offers=(NaturalShelterOffer('gm:shelter','cave','pc','road','cave:site','north',
            NaturalShelterKind.CAVE,30,('wood','flint'),True),),
        harvest_offers=(HarvestOffer('gm:harvest','batch','pc','soil',('pc','ally'),'gm:handful',
            (HarvestFood('fruit',HarvestFoodKind.FRUIT,3),)),),
        living_census=LivingCensus('gm:census',('near','far'),(
            LivingIndividual('pc','human','near','road'),LivingIndividual('beast','boar','far','forest'),
            LivingIndividual('fern','fern','far','forest:fern'))),
        ships=(ShipFacts('gm:ship','ship','sea','next-voyage',True,('pc',)),),
        ship_sights=(ShipSight('sight:pc','gm:sight','pc','ship',True),
            ShipSight('sight:npc','gm:sight','npc','ship',False)),
        social_settings=(SocialSetting('gm:setting','ball','manor','courtly'),),
        gazes=(GazeFact('gaze','gm:gaze','connection','pc','npc',True),),
        eagle_views=(EagleViewFact('gm:mile','eagle','pc','road','hill',True,('ship','cave')),),
        session_start=WorldSessionStart('start','gm:start','session',('pc','ally')),
        ranald_games=(RanaldGameFact('game','gm:game','start','session','pc',RanaldGameOutcome.WON),),
        rhya_meals=(RhyaMealFact('gm:meal','pc','bread',True),),
        rhya_homes=(RhyaWelcomeFact('gm:home','pc','town','home',('ally',)),),
        taal_following=(TaalFollowingFact('gm:tracking','pc',True,True),),
        morr_mortality=(MorrMortalityFact('gm:mortality','pc','npc',True,True),),
        morr_corpse_ages=(MorrCorpseAgeFact('gm:age','pc',
            FaithCorpseFact('corpse','near','gm:corpse','gm:death',('pc',)),True,3600),),
        penalties=(WorldPenaltyFact('gm:weather','pc','penalty:cold',WorldPenaltyCause.COLD),),
        wild_wolves=(WildWolfFact('gm:wolf','pc','wolf',True),),
        gambling_opportunities=(RanaldGamblingFact('gm:gamble','pc','ball','dice-table'),),
        ranald_witnesses=(RanaldWitnessFact('gm:incident','pc','incident',True,('witness','npc')),),
        verena_speech=(VerenaSpeechFact('gm:speech','pc','utterance',False,('ally','npc')),),
        verena_references=(VerenaReferenceFact('gm:reference','pc','library','question','shelf:book'),),
        manann_water=(ManannWaterFacts('gm:water','pc','water',True,True,True,'ship',True,('no-rod',)),))


class FaithWorldContextTests(TestCase):
    def test_initial_criminal_judgement_has_no_future_battle_or_wound_receipt(self):
        from towr.domain.faith_world_context_models import SwordJusticeJudgementFact
        from towr.domain.faith_weapon_prayer_models import SwordJusticeOutcome
        fact=SwordJusticeJudgementFact('gm:criminal','npc',SwordJusticeOutcome.DEFEATED)
        source=replace(context(),justice_judgements=(fact,))
        wire=faith_world_context_document(source)
        validate_faith_world_document(wire)
        self.assertEqual(parse_faith_world_context(wire),source)
        self.assertNotIn('battle_id',wire['justice_judgements'][0])
        self.assertNotIn('wound',wire['justice_judgements'][0])
        for rows in ((fact,fact),(replace(fact,target_id='unknown'),)):
            with self.assertRaises(ValueError):replace(source,justice_judgements=rows)
        bad=deepcopy(wire);bad['justice_judgements'][0]['battle_id']='future'
        with self.assertRaises(ValidationError):validate_faith_world_document(bad)

    def test_existing_objects_deceptions_and_corpses_round_trip_without_future_effects(self):
        from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone
        corpse=context().morr_corpse_ages[0].corpse
        source=replace(context(),corpses=(corpse,),
            vegetation=(VegetatedPrayerZone('gm:vegetation','near',True),),
            fasteners=(FaithFastenerState('latch','near','gm:latch',FaithFastenerKind.LATCH,True,('ward:glyph',)),),
            deceptions=(FaithDeceptionFact('spoken-lie','gm:lie',FaithDeceptionKind.SPEECH,True,('pc','npc')),))
        wire=faith_world_context_document(source)
        validate_faith_world_document(wire)
        self.assertEqual(parse_faith_world_context(wire),source)
        self.assertTrue(wire['fasteners'][0]['secured'])
        self.assertEqual(wire['fasteners'][0]['magical_ward_ids'],['ward:glyph'])
        self.assertNotIn('detected_ids',wire['deceptions'][0])
        self.assertNotIn('consecrated',wire['corpses'][0])
        self.assertEqual(wire['vegetation'][0]['vegetation_present'],True)
        with self.assertRaises(ValueError):source.validate_scene('gm:scene',source.actor_ids,('far',))

    def test_object_sources_reject_foreign_access_duplicate_ids_and_live_corpse_conflicts(self):
        base=context();corpse=base.morr_corpse_ages[0].corpse
        cases=(dict(corpses=(replace(corpse,ritual_access_actor_ids=('absent',)),)),
            dict(corpses=(corpse,corpse)),
            dict(corpses=(replace(corpse,death_confirmation_id='contradictory-death'),)),
            dict(deceptions=(FaithDeceptionFact('lie','gm:lie',FaithDeceptionKind.SPEECH,True,('absent',)),)),
            dict(fasteners=(FaithFastenerState('pc','near','gm:lock',FaithFastenerKind.LOCK,True),)))
        for fields in cases:
            with self.subTest(fields=fields),self.assertRaises(ValueError):replace(base,**fields)

    def test_complete_current_source_round_trips_all_concrete_families(self):
        source=context()
        wire=faith_world_context_document(source)
        validate_faith_world_document(wire)
        self.assertEqual(parse_faith_world_context(json.loads(json.dumps(wire))),source)
        self.assertEqual(wire['actor_ids'],list(source.actor_ids))
        self.assertEqual([row['intended_order_id'] for row in wire['beast_orders']],['guard','follow'])
        self.assertEqual(wire['ranald_games'][0]['outcome'],'won')
        self.assertIs(type(wire['shelter_offers'][0]['kind']),str)
        self.assertEqual(wire['morr_corpse_ages'][0]['corpse']['death_confirmation_id'],'gm:death')

    def test_empty_and_optional_context_do_not_invent_actors_or_world_facts(self):
        self.assertIsNone(parse_faith_world_context(None))
        self.assertIsNone(faith_world_context_document(None))
        validate_faith_world_document(None)
        raw={'gm_confirmation_id':'gm:empty','actor_ids':[]}
        validate_faith_world_document(raw)
        empty=parse_faith_world_context(raw)
        self.assertEqual(empty,FaithWorldContext('gm:empty',()))
        self.assertEqual(empty.beast_orders,())
        self.assertIsNone(empty.session_start)

    def test_noncombatant_registry_binding_is_separate_from_combat_membership(self):
        source=context()
        source.validate_scene('gm:scene',source.actor_ids,('near','far'))
        self.assertFalse(hasattr(source,'side_id'));self.assertFalse(hasattr(source,'turns'))
        with self.assertRaises(ValueError):source.validate_scene('other:gm',source.actor_ids,('near','far'))
        with self.assertRaises(ValueError):source.validate_scene('gm:scene',('pc','npc'),('near','far'))
        with self.assertRaises(ValueError):source.validate_scene('gm:scene',source.actor_ids,('near',))
        self.assertIn('beast',source.actor_ids)

    def test_existing_beast_ship_and_shelter_references_are_not_new_physical_objects(self):
        source=context()
        self.assertEqual(source.beast_orders[0].beast_id,source.beast_orders[1].beast_id)
        self.assertEqual(source.ship_sights[0].ship_id,source.ship_sights[1].ship_id)
        another=replace(source.shelter_offers[0],actor_id='npc',chosen_direction_id='south',gm_confirmation_id='gm:other-offer')
        source=replace(source,shelter_offers=(*source.shelter_offers,another))
        self.assertEqual(parse_faith_world_context(faith_world_context_document(source)),source)
        with self.assertRaises(ValueError):
            replace(source,shelter_offers=(*source.shelter_offers,replace(another,origin_location_id='elsewhere',location_id='different-cave')))

    def test_new_food_batch_ship_eagle_and_actor_identities_cannot_alias(self):
        source=context()
        for changes in (
            {'ships':(replace(source.ships[0],ship_id='pc'),)},
            {'harvest_offers':(replace(source.harvest_offers[0],batch_id='ship'),)},
            {'harvest_offers':(replace(source.harvest_offers[0],food=(replace(source.harvest_offers[0].food[0],id='wolf'),)),)},
            {'eagle_views':(replace(source.eagle_views[0],eagle_id='ship'),)},
        ):
            with self.subTest(changes=changes),self.assertRaises(ValueError):replace(source,**changes)
        with self.assertRaises(ValueError):replace(source,ships=(*source.ships,*source.ships))
        with self.assertRaises(ValueError):replace(source,beast_orders=(*source.beast_orders,source.beast_orders[0]))
        home=replace(source.rhya_homes[0],companion_ids=('ally','npc'))
        with self.assertRaises(ValueError):
            replace(source,rhya_homes=(home,replace(home,companion_ids=('npc','ally'))))

    def test_missing_actor_ship_and_session_references_are_rejected_without_repair(self):
        source=context()
        for changes in (
            {'beast_orders':(replace(source.beast_orders[0],accessible_actor_ids=('unknown',)),)},
            {'ship_sights':(replace(source.ship_sights[0],ship_id='unknown'),)},
            {'gazes':(replace(source.gazes[0],target_id='unknown'),)},
            {'ranald_games':(replace(source.ranald_games[0],session_start_id='future-start'),)},
            {'session_start':None},
            {'ranald_games':(replace(source.ranald_games[0],actor_id='npc'),)},
        ):
            with self.subTest(changes=changes),self.assertRaises(ValueError):replace(source,**changes)

    def test_actual_game_outcomes_are_explicit_and_cannot_be_repeated_as_fresh_chances(self):
        source=context()
        for outcome in RanaldGameOutcome:
            changed=replace(source,ranald_games=(replace(source.ranald_games[0],outcome=outcome),))
            self.assertEqual(parse_faith_world_context(faith_world_context_document(changed)),changed)
        with self.assertRaises(ValueError):
            replace(source,ranald_games=(*source.ranald_games,replace(source.ranald_games[0],id='second-game')))

    def test_future_paid_tests_receipts_and_complication_outcomes_are_not_initial_facts(self):
        original=faith_world_context_document(context())
        mutations=(
            lambda raw:raw.update(paid_prayers=[]),
            lambda raw:raw.update(food_dispositions=[]),
            lambda raw:raw.update(voyage_completions=[]),
            lambda raw:raw.update(becalming_releases=[]),
            lambda raw:raw['beast_orders'][0].update(complication_applied=True),
            lambda raw:raw['beast_orders'][0].update(willpower_test={'successes':3}),
            lambda raw:raw['ranald_games'][0].update(win_probability=50),
        )
        for mutate in mutations:
            raw=deepcopy(original);mutate(raw)
            with self.subTest(raw=raw.keys()),self.assertRaises(ValidationError):validate_faith_world_document(raw)
            with self.assertRaises(RangedInputError):parse_faith_world_context(raw)
        self.assertEqual(original,faith_world_context_document(context()))

    def test_wrong_enums_numbers_arrays_unknown_fields_and_blank_gm_sources_fail_strictly(self):
        original=faith_world_context_document(context())
        mutations=(
            lambda raw:raw.update(gm_confirmation_id='  '),
            lambda raw:raw.update(actor_ids=True),
            lambda raw:raw['ships'][0].update(purely_wind_driven=1),
            lambda raw:raw['shelter_offers'][0].update(kind='magic-palace'),
            lambda raw:raw['shelter_offers'][0].update(walk_seconds=60),
            lambda raw:raw['harvest_offers'][0]['food'][0].update(quantity=0),
            lambda raw:raw['ranald_games'][0].update(outcome='guaranteed'),
        )
        for mutate in mutations:
            raw=deepcopy(original);mutate(raw)
            with self.assertRaises(ValidationError):validate_faith_world_document(raw)
            with self.assertRaises(RangedInputError):parse_faith_world_context(raw)

    def test_cold_source_readmission_keeps_nested_types_and_inputs_immutable(self):
        source=context();before=deepcopy(source)
        corrupted=deepcopy(source)
        object.__setattr__(corrupted.beast_orders[0],'within_understanding',1)
        with self.assertRaises((TypeError,ValueError)):faith_world_context_document(corrupted)
        corrupted=deepcopy(source)
        object.__setattr__(corrupted,'ship_sights',list(corrupted.ship_sights))
        with self.assertRaises((TypeError,ValueError)):faith_world_context_document(corrupted)
        self.assertEqual(source,before)

    def test_every_offline_schema_reference_is_local_and_resolves(self):
        schema=json.loads(Path('src/towr/adapters/schemas/faith-world-common.schema.json').read_text(encoding='utf-8'))
        self.assertEqual(schema['$id'],'urn:towr:faith-world:common:1')
        from referencing import Registry, Resource
        documents = [json.loads(path.read_text(encoding='utf-8'))
            for path in Path('src/towr/adapters/schemas').glob('*.schema.json')]
        registry = Registry().with_resources((doc['$id'],Resource.from_contents(doc)) for doc in documents)
        def walk(value):
            if type(value) is dict:
                if '$ref' in value:
                    reference=value['$ref']
                    self.assertTrue(reference.startswith(('#/','urn:towr:')))
                    registry.resolver(base_uri=schema['$id']).lookup(reference)
                for child in value.values():walk(child)
            elif type(value) is list:
                for child in value:walk(child)
        walk(schema)
        validate_faith_world_document(faith_world_context_document(context()))

"""Concrete exposure provenance, truthful source codec and symptom acquisition."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from towr.adapters._ingestion_json import parse_toxin_exposures,toxin_exposures_document
from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError as InputError
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind,FaithAilmentState,FaithAilmentHistory
from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
from towr.domain.ingestion_models import ToxinExposure,ToxinExposurePhase,AilmentExposureResult,validate_toxin_exposures
from towr.domain.iron_gut_models import IngestionKind
from towr.domain.test_models import Skill


def exposure(identifier='ale',target='pc1',kind=IngestionKind.ALCOHOL,**changes):
    values=dict(id=identifier,gm_confirmation_id='gm:actual-exposure',round_number=1,
        phase=ToxinExposurePhase.BEFORE_TURN,anchor_actor_id='pc1',target_id=target,kind=kind,
        avoidance_skill=Skill.ENDURANCE,rating=2,failure_causes_wound=False,
        failure_conditions=(Condition.BURDENED,))
    values.update(changes)
    return ToxinExposure(**values)


class IngestionSourceTests(TestCase):
    def test_treatment_availability_binds_initial_or_actual_declared_exposure_ids(self):
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.faith_ailment_prayer_models import FaithBitterTreatmentFacts
        from towr.domain.ingestion_models import validate_scene_ailment_sources
        ailment=FaithAilment('new:dose','gm:dose',FaithAilmentKind.POISON)
        context=FaithSceneContext('gm:scene',(),(),ailment_treatments=(
            FaithBitterTreatmentFacts('gm:cure','gm:treatment','healer','pc1',(ailment.id,),()),))
        actual=exposure(acquired_ailment=ailment)
        validate_scene_ailment_sources(context,(actual,))
        with self.assertRaises(ValueError):validate_scene_ailment_sources(context,())
        with self.assertRaises(ValueError):validate_scene_ailment_sources(context,(replace(actual,target_id='other'),))
        self.assertEqual(context.ailments,())

    def test_exact_complete_source_roundtrip_and_typed_future_target(self):
        actual=exposure(target=None,target_source=MiraclePatientSource(
            MiraclePatientKind.MIRACLE_REINFORCEMENT,False,'pc1','gm:reinforcement','actual:body'),
            acquired_ailment=FaithAilment('ale-dose','gm:ale',FaithAilmentKind.POISON,
                frozenset((Condition.BURDENED,))),environmental=False)
        wire=toxin_exposures_document((actual,))
        self.assertEqual(parse_toxin_exposures(wire,path='/toxins',error_type=InputError),(actual,))
        self.assertIs(wire[0]['environmental'],False)
        self.assertEqual(wire[0]['target_source']['reinforcement_id'],'actual:body')

    def test_one_exposure_deduplicates_its_physical_and_ongoing_symptom(self):
        actual=exposure(acquired_ailment=FaithAilment('dose','gm:dose',FaithAilmentKind.POISON,
            frozenset((Condition.BURDENED,Condition.DRAINED))))
        self.assertEqual(actual.all_failure_conditions,(Condition.BURDENED,Condition.DRAINED))
        previous=FaithAilmentState('actual',(
            FaithAilment('unrelated','gm:old',FaithAilmentKind.DISEASE,frozenset((Condition.DRAINED,))),))
        acquisition=AilmentExposureResult('event:acquire','battle','event',previous,actual.acquired_ailment)
        history=FaithAilmentHistory((previous,),(acquisition,))
        self.assertEqual(history.current[0].conditions,frozenset((Condition.BURDENED,Condition.DRAINED)))
        self.assertEqual(history.current[0].ailments,(previous.ailments[0],actual.acquired_ailment))
        with self.assertRaises(ValueError):FaithAilmentHistory((previous,),(acquisition,acquisition))

    def test_new_actual_body_can_acquire_without_becoming_a_fake_initial_participant(self):
        previous=FaithAilmentState('arrived:actual')
        symptom=FaithAilment('dose','gm:poison',FaithAilmentKind.POISON)
        acquisition=AilmentExposureResult('e:acquire','battle','e',previous,symptom)
        history=FaithAilmentHistory((FaithAilmentState('initial'),),(acquisition,))
        self.assertEqual(tuple(row.actor_id for row in history.current),('initial','arrived:actual'))
        self.assertEqual(history.initial,(FaithAilmentState('initial'),))

    def test_exact_categories_duplicate_ids_and_no_silent_source_repair(self):
        actual=exposure()
        for changes in (dict(round_number=True),dict(rating=True),dict(rating=0),dict(environmental=0),
                dict(failure_causes_wound=1),dict(target_id=None),dict(kind='alcohol'),
                dict(failure_conditions=(Condition.BURDENED,Condition.BURDENED))):
            with self.subTest(changes=changes),self.assertRaises((ValueError,TypeError)):
                replace(actual,**changes)
        for rows in ([actual],(actual,actual)):
            with self.assertRaises((ValueError,TypeError)):validate_toxin_exposures(rows)
        forged=deepcopy(actual);object.__setattr__(forged,'environmental',1)
        with self.assertRaises((ValueError,TypeError)):toxin_exposures_document((forged,))
        wire=toxin_exposures_document((actual,));wire[0]['unknown']=True
        with self.assertRaises(InputError):parse_toxin_exposures(wire,path='/toxins',error_type=InputError)
        wire=toxin_exposures_document((actual,))
        with self.assertRaises(InputError):parse_toxin_exposures(wire*2,path='/toxins',error_type=InputError)
        with self.assertRaises(ValueError):toxin_exposures_document((actual,actual))
        with self.assertRaisesRegex(ValueError,'consequence or acquired ailment'):
            exposure(failure_conditions=())
        latent=exposure(failure_conditions=(),acquired_ailment=FaithAilment(
            'actual:latent','gm:latent',FaithAilmentKind.POISON))
        self.assertFalse(latent.has_physical_hazard)

    def test_disease_classification_does_not_convert_poison_into_illness_immunity(self):
        disease=FaithAilment('ill','gm:ill',FaithAilmentKind.DISEASE)
        for kind in (IngestionKind.INGESTED_POISON,IngestionKind.ALCOHOL,IngestionKind.OTHER_POISON):
            with self.subTest(kind=kind),self.assertRaises(ValueError):exposure(kind=kind,acquired_ailment=disease)
        for kind in (IngestionKind.FOOD_WATER_ILLNESS,IngestionKind.OTHER_ILLNESS):
            self.assertEqual(exposure(kind=kind,acquired_ailment=disease).acquired_ailment,disease)

"""Explicit GM scene facts and their strict JSON codec, without native actions."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import json
import pickle
from unittest import TestCase

from tests.support.faith_terminal_facts import terminal_facts
from towr.adapters._faith_json import parse_faith_scene_context,faith_scene_context_document
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact,FaithSceneContext
from towr.domain.faith_terminal_wound_models import MorrLimb,MorrTorsoOutcome,FaithTerminalRestorationOutcome
from towr.domain.injury_models import WoundEntryId
from towr.domain.weapon_inventory_models import WeaponGrip


def source():
    return FaithSceneContext('gm:scene',(FaithConsciousnessFact('gm:priest-conscious','priest',True),
        FaithConsciousnessFact('gm:hero-unconscious','hero',False)),terminal_facts('hero'))


class FaithSceneSourceTests(TestCase):
    def test_initial_ailments_roundtrip_only_actual_symptoms_not_future_transfers(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentState,FaithAilmentKind,FaithAilmentPenalty,FaithBitterTreatmentFacts
        from towr.domain.condition_models import Condition
        from towr.domain.test_models import Skill
        illness=FaithAilment('fever','gm:fever',FaithAilmentKind.DISEASE,
            frozenset((Condition.DRAINED,)),(FaithAilmentPenalty(Skill.ENDURANCE,-2),))
        treatment=FaithBitterTreatmentFacts('treatment','gm:treatment','priest','hero',('fever',),(0,1))
        actual=replace(source(),ailments=(FaithAilmentState('hero',(illness,)),),ailment_treatments=(treatment,))
        wire=faith_scene_context_document(actual)
        self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(wire))),actual)
        self.assertNotIn('transferred',wire['ailments'][0])
        self.assertEqual(wire['ailment_treatments'][0]['complication_on_success_counts'],[0,1])
        self.assertNotIn('complication',wire['ailment_treatments'][0])
        self.assertIsNone(wire['ailment_treatments'][0]['priest_defeat_disposition'])
        wrong=deepcopy(wire);wrong['ailments'][0]['transferred']=[]
        with self.assertRaises(ValueError):parse_faith_scene_context(wrong)
        wrong=deepcopy(wire);wrong['ailments'][0]['ailments'][0]['penalties'][0]['amount']=True
        with self.assertRaises(TypeError):parse_faith_scene_context(wrong)
        wrong=deepcopy(wire);wrong['ailments'][0]['ailments'][0]['conditions']=['drained','drained']
        with self.assertRaises(ValueError):parse_faith_scene_context(wrong)
        with self.assertRaises(ValueError):actual.validate_actors(('priest','other'))
        for counts in ([True],[0,0],[-1]):
            wrong=deepcopy(wire);wrong['ailment_treatments'][0]['complication_on_success_counts']=counts
            with self.subTest(counts=counts),self.assertRaises(TypeError):parse_faith_scene_context(wrong)
        wrong=deepcopy(wire);wrong['ailment_treatments'][0]['available_ailment_ids']=['absent']
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        with self.assertRaises(ValueError):
            PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
                faith_context=parse_faith_scene_context(wrong))

    def test_world_context_remains_explicit_gm_world_without_inventing_native_combatants(self):
        from towr.domain.faith_world_context_models import FaithWorldContext,BeastCommandOffer
        world=FaithWorldContext('gm:scene',('priest','deer'),beast_orders=(
            BeastCommandOffer('gm:deer','deer','wait',True,False,False,('priest',)),))
        context=replace(source(),world=world)
        context.validate_actors(('priest','hero'))
        self.assertEqual(parse_faith_scene_context(faith_scene_context_document(context)),context)
        self.assertNotIn('deer',{row.actor_id for row in context.creatures})
        with self.assertRaises(ValueError):replace(context,gm_confirmation_id='another:scene')
        malformed=faith_scene_context_document(context)
        malformed['world']['future_prayer_result']={}
        with self.assertRaises(ValueError):parse_faith_scene_context(malformed)

    def test_world_zone_binding_uses_the_real_battlefield_without_adding_world_actors(self):
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_models import LivingCensus,LivingIndividual
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec,build_pc_battlefield
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        world=FaithWorldContext('gm:scene',('priest','deer'),living_census=LivingCensus('gm:census',
            ('actual:zone:0',),(LivingIndividual('deer','deer','actual:zone:0','near-oak'),)))
        spec=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,faith_context=replace(source(),world=world))
        field=build_pc_battlefield(spec,('priest','hero'),('enemy',),'actual')
        self.assertNotIn('deer',{row.entity_id for row in field.spatial.placements})
        with self.assertRaisesRegex(ValueError,'unknown actual scene Zones'):
            build_pc_battlefield(spec,('priest','hero'),('enemy',),'other')

    def test_terminal_recovery_is_explicit_input_bound_to_original_damage_not_an_actual_healing(self):
        outcome=FaithTerminalRestorationOutcome('restore:hero','gm:recovery','hero',WoundEntryId.APPALLING_STRIKE,
            True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,False)
        context=replace(source(),terminal_restorations=(outcome,))
        wire=faith_scene_context_document(context)
        self.assertEqual(wire['terminal_restorations'][0]['usable_hands'],['left','right'])
        self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(wire))),context)
        self.assertEqual(context.terminal_wounds,source().terminal_wounds)
        self.assertNotIn('healed',wire['terminal_restorations'][0])
        for values in ((outcome,replace(outcome,id='alias')),):
            with self.assertRaises(ValueError):replace(source(),terminal_restorations=values)
        with self.assertRaises(ValueError):replace(context,terminal_wounds=())
        with self.assertRaises(ValueError):replace(context,terminal_restorations=(replace(outcome,id=context.consciousness[0].id),))
        arm=replace(context.terminal_wounds[0],severed_limbs=(MorrLimb.RIGHT_ARM,),usable_hands=())
        with self.assertRaisesRegex(ValueError,'severed arm'):
            replace(context,terminal_wounds=(arm,*context.terminal_wounds[1:]))
        for field,value in (('conscious',1),('usable_hands',True),('voluntary_actions_allowed',None)):
            malformed=deepcopy(wire);malformed['terminal_restorations'][0][field]=value
            with self.subTest(field=field),self.assertRaises(TypeError):parse_faith_scene_context(malformed)

    def test_creature_facts_roundtrip_distinguishes_undead_living_and_unknown(self):
        context=replace(source(),creatures=(FaithCreatureFact('hero',False),FaithCreatureFact('other',True)))
        context.validate_actors(('priest','hero','other'))
        document=faith_scene_context_document(context)
        self.assertEqual(document['creatures'],[
            {'actor_id':'hero','undead':False},{'actor_id':'other','undead':True}])
        self.assertNotIn('priest',{fact.actor_id for fact in context.creatures})
        self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(document))),context)
        self.assertEqual(pickle.loads(pickle.dumps(context)),context)
        with self.assertRaises(FrozenInstanceError):context.creatures[0].undead=True
        self.assertEqual(parse_faith_scene_context(faith_scene_context_document(source())).creatures,())
        empty=faith_scene_context_document(source());empty['creatures']=[]
        self.assertEqual(parse_faith_scene_context(empty),source())
        with self.assertRaises(ValueError):context.validate_actors(('priest','hero'))

    def test_creature_facts_require_exact_booleans_unique_actors_and_declared_fields(self):
        for args in (('',True),('hero',1),('hero',0),('hero',None),('hero','false')):
            with self.subTest(args=args),self.assertRaises(TypeError):FaithCreatureFact(*args)
        for creatures in ([],({'actor_id':'hero','undead':True},)):
            with self.subTest(creatures=creatures),self.assertRaises(TypeError):
                replace(source(),creatures=creatures)
        for second in (True,False):
            with self.subTest(second=second),self.assertRaises(ValueError):
                replace(source(),creatures=(FaithCreatureFact('hero',True),FaithCreatureFact('hero',second)))
        for row in ({'actor_id':'hero'},{'undead':True},{'actor_id':'hero','undead':True,'invented':1}):
            wire=faith_scene_context_document(source());wire['creatures']=[row]
            with self.subTest(row=row),self.assertRaises(ValueError):parse_faith_scene_context(wire)
        for values in (None,(),True,[{'actor_id':'hero','undead':1}]):
            wire=faith_scene_context_document(source());wire['creatures']=values
            with self.subTest(values=values),self.assertRaises(TypeError):parse_faith_scene_context(wire)

    def test_forged_creature_fact_is_rechecked_by_output_and_actor_validation(self):
        context=replace(source(),creatures=(FaithCreatureFact('hero',True),))
        for field,value in (('actor_id',''),('undead',1)):
            forged=deepcopy(context);object.__setattr__(forged.creatures[0],field,value)
            for operation in (lambda:faith_scene_context_document(forged),
                    lambda:forged.validate_actors(('priest','hero'))):
                with self.subTest(field=field),self.assertRaises(TypeError):operation()

    def test_sources_preserve_explicit_opposite_consciousness_and_terminal_facts(self):
        context=source()
        context.validate_actors(('priest','hero','other'))
        self.assertTrue(context.consciousness[0].conscious)
        self.assertFalse(context.consciousness[1].conscious)
        self.assertEqual(context.terminal_wounds,terminal_facts('hero'))
        # Missing facts remain missing; no consciousness or anatomy is inferred.
        empty=FaithSceneContext('gm:empty',(),())
        empty.validate_actors(('other',))
        self.assertEqual(empty.consciousness,())
        self.assertEqual(empty.terminal_wounds,())
        self.assertEqual(pickle.loads(pickle.dumps(context)),context)
        with self.assertRaises(FrozenInstanceError):context.consciousness=()
        with self.assertRaises(FrozenInstanceError):context.consciousness[0].conscious=False

    def test_actor_membership_and_roster_are_exact(self):
        context=source()
        for actors in (('priest',),('hero',),(),('priest','hero','hero')):
            with self.subTest(actors=actors),self.assertRaises(ValueError):context.validate_actors(actors)
        for actors in (['priest','hero'],('priest',False),('priest','')):
            with self.subTest(actors=actors),self.assertRaises(TypeError):context.validate_actors(actors)

    def test_all_fields_mandatory_and_exact_without_implicit_defaults(self):
        for args in ((),('gm',),('gm',())):
            with self.subTest(args=args),self.assertRaises(TypeError):FaithSceneContext(*args)
        for args in ((),('id',),('id','actor')):
            with self.subTest(args=args),self.assertRaises(TypeError):FaithConsciousnessFact(*args)
        for field,value in (('id',False),('id',''),('actor_id',' '),('conscious',1),('conscious',None)):
            with self.subTest(field=field,value=value),self.assertRaises(TypeError):
                replace(source().consciousness[0],**{field:value})
        for changes in ({'gm_confirmation_id':True},{'consciousness':[]},{'terminal_wounds':[]},
                {'consciousness':({'id':'x'},)},{'terminal_wounds':('invented',)}):
            with self.subTest(changes=changes),self.assertRaises(TypeError):replace(source(),**changes)

    def test_duplicate_fact_ids_actors_and_target_outcomes_cannot_alias(self):
        context=source();first=context.consciousness[0];terminal=context.terminal_wounds[0]
        changes=(dict(consciousness=(first,replace(first,actor_id='other'))),
            dict(consciousness=(first,replace(first,id='different'))),
            dict(terminal_wounds=(terminal,replace(terminal,id='different'))),
            dict(terminal_wounds=(terminal,replace(context.terminal_wounds[1],id=terminal.id))),
            dict(consciousness=(replace(first,id=terminal.id),)),
            dict(terminal_wounds=(terminal,replace(terminal,target_id='other'))))
        for change in changes:
            with self.subTest(change=change),self.assertRaises(ValueError):replace(context,**change)
        other=replace(terminal,id='other-target:appalling',target_id='other')
        combined=replace(context,terminal_wounds=(*context.terminal_wounds,other))
        combined.validate_actors(('priest','hero','other'))

    def test_json_roundtrip_retains_every_terminal_field_and_only_wire_primitives(self):
        context=source()
        wire=faith_scene_context_document(context)
        self.assertEqual(set(wire),{'gm_confirmation_id','consciousness','terminal_wounds'})
        terminal=wire['terminal_wounds'][0]
        self.assertEqual(set(terminal),{'id','gm_confirmation_id','target_id','entry_id','crushed_limbs',
            'severed_limbs','torso','conscious','usable_hands','voluntary_actions_allowed',
            'voluntary_movement_allowed','body_destroyed'})
        self.assertEqual(terminal['entry_id'],'appalling_strike')
        self.assertEqual(terminal['crushed_limbs'],['left_arm'])
        self.assertEqual(terminal['severed_limbs'],['right_leg'])
        self.assertEqual(terminal['usable_hands'],['right'])
        self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(wire))),context)
        self.assertIsNone(parse_faith_scene_context(None))
        self.assertIsNone(faith_scene_context_document(None))

    def test_wire_objects_require_exact_fields_at_every_level(self):
        wire=faith_scene_context_document(source())
        for path in ((),('consciousness',0),('terminal_wounds',0)):
            for operation in ('extra','missing'):
                malformed=deepcopy(wire);row=malformed
                for part in path:row=row[part]
                if operation=='extra':row['invented']=True
                else:row.pop(next(iter(row)))
                with self.subTest(path=path,operation=operation),self.assertRaises(ValueError):
                    parse_faith_scene_context(malformed)
        for raw in (True,[],(),source()):
            with self.subTest(raw=raw),self.assertRaises(TypeError):parse_faith_scene_context(raw)

    def test_wire_arrays_and_enum_strings_are_exact(self):
        wire=faith_scene_context_document(source())
        for field,value in (('entry_id',WoundEntryId.APPALLING_STRIKE),('entry_id',1),
                ('crushed_limbs',(MorrLimb.LEFT_ARM,)),('crushed_limbs',[MorrLimb.LEFT_ARM]),
                ('severed_limbs',[True]),('torso',MorrTorsoOutcome.NONE),
                ('usable_hands',(WeaponGrip.RIGHT,)),('usable_hands',[WeaponGrip.RIGHT])):
            malformed=deepcopy(wire);malformed['terminal_wounds'][0][field]=value
            with self.subTest(field=field,value=value),self.assertRaises((TypeError,ValueError)):
                parse_faith_scene_context(malformed)
        for field in ('consciousness','terminal_wounds'):
            malformed=deepcopy(wire);malformed[field]=tuple(malformed[field])
            with self.subTest(field=field),self.assertRaises(TypeError):parse_faith_scene_context(malformed)
        for field,value in (('entry_id','unknown'),('torso','unknown'),('usable_hands',['both'])):
            malformed=deepcopy(wire);malformed['terminal_wounds'][0][field]=value
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):
                parse_faith_scene_context(malformed)

    def test_wire_booleans_never_accept_numbers_or_truthy_strings(self):
        wire=faith_scene_context_document(source())
        for field in ('conscious','voluntary_actions_allowed','voluntary_movement_allowed','body_destroyed'):
            for value in (0,1,'false',None):
                malformed=deepcopy(wire);malformed['terminal_wounds'][0][field]=value
                with self.subTest(field=field,value=value),self.assertRaises(TypeError):
                    parse_faith_scene_context(malformed)
        for value in (0,1,'false',None):
            malformed=deepcopy(wire);malformed['consciousness'][0]['conscious']=value
            with self.subTest(value=value),self.assertRaises(TypeError):parse_faith_scene_context(malformed)

    def test_output_and_actor_admission_readmit_forged_nested_facts(self):
        context=source()
        for field,value in (('conscious',1),('actor_id','')):
            malformed=deepcopy(context)
            object.__setattr__(malformed.consciousness[0],field,value)
            for operation in (lambda:faith_scene_context_document(malformed),
                    lambda:malformed.validate_actors(('priest','hero'))):
                with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):operation()
        for field,value in (('conscious',1),('usable_hands',[WeaponGrip.RIGHT]),('entry_id','appalling_strike')):
            malformed=deepcopy(context)
            object.__setattr__(malformed.terminal_wounds[0],field,value)
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):
                faith_scene_context_document(malformed)
        with self.assertRaises(TypeError):faith_scene_context_document(faith_scene_context_document(context))

    def test_all_explicit_body_destruction_flags_survive_roundtrip(self):
        context=source();bisection=context.terminal_wounds[1]
        destroyed=replace(bisection,torso=MorrTorsoOutcome.CRUSHED_BONES,conscious=False,
            usable_hands=(),voluntary_actions_allowed=False,voluntary_movement_allowed=False,body_destroyed=True)
        context=replace(context,terminal_wounds=(destroyed,))
        self.assertEqual(parse_faith_scene_context(faith_scene_context_document(context)),context)
        self.assertTrue(context.terminal_wounds[0].body_destroyed)

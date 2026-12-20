from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description,profile_priest_scene
from tests.unit.test_faith_ailment_prayers import ailment
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilmentState,FaithBitterTreatmentFacts
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.weapon_inventory_models import WeaponGrip


def ailments(source,actor,disease):
    treatments=((FaithBitterTreatmentFacts('actual:treatment','gm:treatment','pc',actor,(disease.id,),()),)
        if actor!='pc' else ())
    context=replace(source.battlefield.faith_context,ailments=(FaithAilmentState(actor,(disease,)),),ailment_treatments=treatments)
    return replace(source,battlefield=replace(source.battlefield,faith_context=context))


class PcBitterSourceTests(TestCase):
    def test_defenceless_blocks_voluntary_prayer_without_claiming_unconsciousness(self):
        scene=profile_priest_scene()
        disease=replace(ailment('actual:illness'),conditions=frozenset((Condition.DEFENCELESS,)))
        before=prepare_pc_melee_state(ailments(scene,'ally',disease))
        self.assertTrue(before.faith_actors[0].current_consciousness.conscious)
        with self.assertRaisesRegex(ValueError,'Defenceless prohibits'):
            build_pc_prayer_action(before,'ally',PrayerId.STAGS_LEAP,('ally',))

    def test_selected_ailment_and_real_free_touching_hand_are_required_before_test(self):
        scene=ailments(description(PrayerId.BITTER_CARTHASIS),'minion1',ailment('actual:poison'))
        before=prepare_pc_melee_state(scene)
        for kwargs in (dict(),dict(touch_hand=WeaponGrip.BOTH,ailment_ids=('actual:poison',)),
                dict(touch_hand=WeaponGrip.LEFT,ailment_ids=('absent',))):
            with self.subTest(kwargs=kwargs),self.assertRaises((ValueError,TypeError)):
                build_pc_prayer_action(before,'pc',PrayerId.BITTER_CARTHASIS,('minion1',),**kwargs)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.BITTER_CARTHASIS,
            ('minion1',),touch_hand=WeaponGrip.LEFT,ailment_ids=('actual:poison',),bitter_treatment_id='actual:treatment'))
        self.assertTrue(action.prayer.slot.executed)
        self.assertEqual(action.source_request.ailment_ids,('actual:poison',))

    def test_staggering_treatment_is_committed_before_any_test_or_transfer(self):
        disease=replace(ailment('actual:staggering-poison'),conditions=frozenset((Condition.STAGGERED,)))
        before=prepare_pc_melee_state(ailments(description(PrayerId.BITTER_CARTHASIS),'minion1',disease))
        request=build_pc_prayer_action(before,'pc',PrayerId.BITTER_CARTHASIS,('minion1',),
            touch_hand=WeaponGrip.LEFT,ailment_ids=(disease.id,),bitter_treatment_id='actual:treatment')
        self.assertEqual(request.ailment_ids,(disease.id,))
        self.assertIsNone(before.round_state.active_turn)
        self.assertEqual(before.history,())

    def test_potential_npc_self_defeat_requires_its_actual_gm_fact_before_test(self):
        from towr.domain.talent_models import DeityId
        scene=profile_priest_scene(deity=DeityId.SHALLYA)
        disease=replace(ailment('actual:staggering-poison'),conditions=frozenset((Condition.STAGGERED,)))
        context=replace(scene.battlefield.faith_context,ailments=(FaithAilmentState('pc',(disease,)),),ailment_treatments=(
            FaithBitterTreatmentFacts('actual:treatment','gm:treatment','ally','pc',(disease.id,),(0,)),))
        before=prepare_pc_melee_state(replace(scene,battlefield=replace(scene.battlefield,faith_context=context)))
        with self.assertRaisesRegex(ValueError,'GM self-harm disposition before RNG'):
            build_pc_prayer_action(before,'ally',PrayerId.BITTER_CARTHASIS,('pc',),touch_hand=WeaponGrip.LEFT,
                ailment_ids=(disease.id,),bitter_treatment_id='actual:treatment')
        self.assertEqual(before.history,())

    def test_initial_mandatory_end_phase_uses_a_real_npc_profile(self):
        from towr.domain.pc_ailment_prayer_models import validate_pc_initial_ailments
        from tests.unit.test_talent_actor_source import npc
        disease=replace(ailment('actual:dangerous-poison'),conditions=frozenset((Condition.CRITICALLY_INJURED,)))
        source=ailments(description(PrayerId.BITTER_CARTHASIS),'minion1',disease)
        no_profile=replace(source,enemies=(replace(npc(),endurance=None).participant('minion1'),))
        with self.assertRaisesRegex(ValueError,'initial ailment consequence requires actual endurance profile'):
            validate_pc_initial_ailments(no_profile)
        supplied=replace(source,enemies=(replace(npc(),endurance=4).participant('minion1'),))
        validate_pc_initial_ailments(supplied)

    def test_preparing_a_touch_really_stows_the_two_handed_item_and_retains_its_resources(self):
        from tests.integration.test_pc_initial_morr_prayer import source
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcTwoHandedGrip
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.domain.pc_bitter_hand_models import prepare_pc_bitter_hands
        from towr.domain.talent_models import DeityId
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.rules.turn_resolution import start_combat_turn
        scene=source(held=True,deity=DeityId.SHALLYA)
        member=scene.party[0]
        member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.GREATAXE),initial_weapon_hand=PcTwoHandedGrip.BOTH)
        disease=replace(ailment('actual:illness'),conditions=frozenset())
        before=prepare_pc_melee_state(ailments(replace(scene,party=(member,)),'minion1',disease))
        started=commit(before,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(before,'pc')+':start',before.round_state,'pc')))
        proof=prepare_pc_bitter_hands(started,'pc','minion1',(disease.id,),WeaponGrip.LEFT)
        old=proof.equipment.previous_weapons.active
        new=proof.equipment.weapons.active
        self.assertIs(old.location,WeaponItemLocation.HELD)
        self.assertIs(new.location,WeaponItemLocation.CARRIED)
        self.assertIsNone(new.grip)
        self.assertEqual(replace(new,location=old.location,grip=old.grip),old)
        self.assertEqual(proof.equipment.round_state,started.round_state)
        self.assertEqual(proof.used_hands,(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        with self.assertRaises(ValueError):replace(proof,target_id='pc')

    def test_independent_condition_query_distinguishes_a_real_wound_from_the_same_raw_symptom(self):
        from tests.unit.test_faith_healing_prayers import injury
        from towr.domain.pc_ailment_prayer_models import pc_ailment_independent_conditions
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        disease=ailment('actual:poison')
        before=prepare_pc_melee_state(ailments(description(PrayerId.BITTER_CARTHASIS),'pc',disease))
        self.assertTrue(before.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertNotIn(Condition.DRAINED,pc_ailment_independent_conditions(before,'pc'))
        # A query-only component view uses a real Wound/table-effect source;
        # it is not admitted as a fabricated native battle frame.
        actual=replace(before.participant('pc'),injury=injury(10))
        view=MorrPhysicalView(before,{'party':(actual,)})
        self.assertIn(Condition.DRAINED,pc_ailment_independent_conditions(view,'pc'))

    def test_existing_alt_recover_cannot_extinguish_a_persistent_ailment_source(self):
        from towr.domain.pc_extinguish_models import _can_extinguish
        disease=replace(ailment('actual:burning-illness'),conditions=frozenset((Condition.ABLAZE,)))
        scene=description(PrayerId.BITTER_CARTHASIS)
        from tests.unit.test_talent_actor_source import npc
        scene=replace(scene,enemies=(replace(npc(),endurance=4).participant('minion1'),))
        for actor in ('pc','minion1'):
            with self.subTest(actor=actor):
                before=prepare_pc_melee_state(ailments(scene,actor,disease))
                self.assertFalse(_can_extinguish(before,actor))
                self.assertEqual(before.history,())
                self.assertIsNone(before.round_state.active_turn)

    def test_calendar_admission_preserves_full_actual_source_and_rejects_a_boolean_clock_alias(self):
        from copy import copy
        from towr.domain.pc_melee_result_models import PcMeleeStep
        from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof
        from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
        before=prepare_pc_melee_state(description(PrayerId.BITTER_CARTHASIS))
        actual=FaithHealingBoundary('actual:dawn','gm:dawn',before.source.day_id,'period:next',FaithHealingMoment.DAWN)
        source_id=before.source.battlefield.faith_context.gm_confirmation_id
        proof=PcFaithHealingBoundaryProof(before,actual,source_id)
        after=PcMeleeStep(before,proof).state
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(after.party,before.party);self.assertEqual(after.enemies,before.enemies)
        malformed=copy(before);clock=copy(before.round_state)
        object.__setattr__(clock,'round_number',True);object.__setattr__(malformed,'round_state',clock)
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(malformed,PcFaithHealingBoundaryProof(malformed,actual,source_id))
        with self.assertRaisesRegex(ValueError,'owning GM scene'):
            PcFaithHealingBoundaryProof(before,actual,'gm:another-scene')

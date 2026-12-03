"""Automatic Faith queries retain real sources, availability and finite intent."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from tests.integration.test_pc_world_prayers import initial as world_initial,PAID
from tests.integration.test_pc_object_prayers import initial as object_initial
from towr.domain.faith_catalog import PrayerId as P
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_faith_tactics import (
    PRAYER_PRIORITY,choose_pc_faith_prayer,choose_pc_faith_miracle,_prayer_choice,_living,
)


def direct(state,prayer,actor='pc'):
    return _prayer_choice(state,actor,prayer,_living(state,actor,allied=True),_living(state,actor,allied=False))


def prepared(prayer,*,source=None):
    source=description(prayer) if source is None else source
    member=source.party[0]
    source=replace(source,party=(replace(member,pc=replace(member.pc,reason=3,willpower=5)),))
    return prepare_pc_melee_state(source)


class PcFaithTacticsTests(TestCase):
    def test_numeric_prayers_do_not_require_optional_world_facts(self):
        for prayer in (P.SHIELD_OF_MYRMIDIA,P.WINTERS_BITE):
            source=description(prayer)
            source=replace(source,battlefield=replace(source.battlefield,faith_context=None))
            state=prepared(prayer,source=source)
            self.assertIsNotNone(direct(state,prayer))
            if prayer is P.SHIELD_OF_MYRMIDIA:
                self.assertIs(choose_pc_faith_prayer(state).prayer_id,prayer)
            self.assertEqual(state.history,())

    def test_waterwalk_sees_the_actual_water_passage_without_world_favour_facts(self):
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact
        source=description(P.WATERWALK)
        source=replace(source,facts=replace(source.facts,all_opponents_close=False),
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM,faith_context=None))
        state=prepared(P.WATERWALK,source=source)
        origin=state.battlefield.spatial.placement_for('pc').zone_id
        destination=state.battlefield.spatial.placement_for('minion1').zone_id
        water=WaterScene((WaterZoneFact('river','gm:river',destination,True),),(
            WaterPassageFact('enter','gm:enter',origin,destination,destination,False,None),))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        actual=prepared(P.WATERWALK,source=source)
        self.assertIs(choose_pc_faith_prayer(actual).prayer_id,P.WATERWALK)
        self.assertEqual(actual.history,())

    def test_bitter_and_morr_choose_actual_allied_patients_and_keep_hand_intent(self):
        from tests.unit.test_pc_prayer_action import profile_priest_scene
        from tests.unit.test_faith_ailment_prayers import ailment
        from towr.domain.faith_ailment_prayer_models import FaithAilmentState,FaithBitterTreatmentFacts
        from towr.domain.talent_models import DeityId
        from towr.domain.condition_models import Condition
        from towr.domain.pc_ailment_prayer_models import pc_ailment_state
        source=profile_priest_scene(deity=DeityId.SHALLYA)
        illness=ailment('actual:patient-illness')
        context=replace(source.battlefield.faith_context,ailments=(FaithAilmentState('pc',(illness,)),),
            ailment_treatments=(FaithBitterTreatmentFacts('gm:cure','gm:permission','ally','pc',(illness.id,),()),))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
        state=prepare_pc_melee_state(source)
        choice=choose_pc_faith_prayer(state)
        self.assertIs(choice.prayer_id,P.BITTER_CARTHASIS)
        self.assertEqual(choice.target_ids,('pc',))
        self.assertEqual(choice.ailment_ids,tuple(row.id for row in pc_ailment_state(state,'pc').ailments))
        self.assertEqual(choice.bitter_treatment_id,'gm:cure')
        self.assertIsNotNone(choice.touch_hand)
        source=profile_priest_scene(deity=DeityId.MORR)
        illness=replace(illness,conditions=frozenset((Condition.CRITICALLY_INJURED,)))
        context=replace(source.battlefield.faith_context,ailments=(FaithAilmentState('pc',(illness,)),))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
        choice=choose_pc_faith_prayer(prepare_pc_melee_state(source))
        self.assertIs(choice.prayer_id,P.STAY_MORRS_HAND)
        self.assertEqual(choice.target_ids,('pc',))

    def test_last_actual_contact_is_retained_until_mortal_source_is_cleared_or_contact_ends(self):
        from copy import deepcopy
        from types import SimpleNamespace
        from tests.unit.test_faith_morr_death import protection,fixed_wound
        from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
        from towr.domain.faith_morr_contact_models import observe_morr_contact
        from towr.domain.pc_faith_tactics import pc_faith_contact_must_continue
        ward=protection()
        threatened=append_morr_mortality(ward,MorrFixedCharacterWound(fixed_wound(26)))
        # A ledger query view, not a constructed or trusted native battle frame.
        self.assertTrue(pc_faith_contact_must_continue(SimpleNamespace(morr_protections=(threatened,)),'priest'))
        self.assertFalse(pc_faith_contact_must_continue(SimpleNamespace(morr_protections=(threatened,)),'other'))
        forged=deepcopy(threatened)
        object.__setattr__(forged,'pending_causes',())
        with self.assertRaises((TypeError,ValueError)):
            pc_faith_contact_must_continue(SimpleNamespace(morr_protections=(forged,)),'priest')
        contact=observe_morr_contact(threatened.current_contact,replace(threatened.current_contact.latest,
            observation_id='actual:break',touching_confirmed=False,contact_source_id='actual:break'))
        ended=append_morr_mortality(threatened,contact)
        self.assertFalse(pc_faith_contact_must_continue(SimpleNamespace(morr_protections=(ended,)),'priest'))

    def test_miracle_cost_filter_keeps_real_whole_offer_and_does_not_spend_while_querying(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.faith_miracle_models import MiracleCost
        from towr.domain.pc_miracle_models import select_pc_miracle
        source=reinforcement_source();state=prepare_pc_melee_state(source)
        selected=choose_pc_faith_miracle(state,free_only=True)
        self.assertIsNotNone(selected)
        self.assertEqual(selected.source,state)
        self.assertEqual(state.faith_actors[0].observance.miracles.uses,())
        context=source.battlefield.faith_context
        offer=replace(context.miracle_offers[0],cost=MiracleCost.ACTION)
        source=replace(source,battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        state=prepare_pc_melee_state(source)
        self.assertIsNone(choose_pc_faith_miracle(state,free_only=True))
        self.assertEqual(choose_pc_faith_miracle(state).offer,offer)
        source=replace(source,battlefield=replace(source.battlefield,faith_context=None))
        self.assertIsNone(select_pc_miracle(prepare_pc_melee_state(source),'pc'))

    def test_action_catalog_is_closed_complete_and_session_start_is_separate(self):
        self.assertEqual(len(PRAYER_PRIORITY),29)
        self.assertEqual(set(PRAYER_PRIORITY),set(P)-{P.RANALDS_LUCK})
        for prayer in PRAYER_PRIORITY:
            with self.subTest(prayer=prayer):
                state=prepared(prayer)
                choice=direct(state,prayer)
                if choice is not None:
                    self.assertIs(choice.prayer_id,prayer)
                    self.assertEqual(choice.actor_id,'pc')
                self.assertEqual(state.history,())
        with self.assertRaises(ValueError):direct(prepared(P.SHIELD_OF_MYRMIDIA),P.RANALDS_LUCK)

    def test_real_world_offers_and_object_queries_choose_their_exact_subjects(self):
        for prayer in PAID:
            with self.subTest(prayer=prayer):
                state,actor=world_initial(prayer)
                choice=direct(state,prayer,actor)
                self.assertIsNotNone(choice)
                self.assertIs(choice.prayer_id,prayer)
                self.assertEqual(state.history,())
        for prayer in (P.AN_INVITATION,P.TRUTH_WILL_OUT):
            with self.subTest(prayer=prayer):
                state,actor=object_initial(prayer)
                self.assertIs(direct(state,prayer,actor).prayer_id,prayer)

    def test_known_combat_sources_weapons_geometry_and_no_opaque_endurance_guess(self):
        from tests.integration.test_pc_heed_casting import warded_scene
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_favour_models import ManannWaterFacts
        from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        for prayer in (P.HOARFROSTS_CHILL,P.SHIELD_OF_MYRMIDIA,P.WINTERS_BITE,P.HAMMER_OF_SIGMAR,P.SWORD_OF_JUSTICE,P.BLAZING_SUN):
            with self.subTest(prayer=prayer):self.assertIsNotNone(direct(prepared(prayer),prayer))
        self.assertIsNotNone(direct(prepare_pc_melee_state(warded_scene()),P.HEED_NOT_THE_WITCH))
        source=description(P.HOWL_OF_THE_WOLF)
        context=replace(source.battlefield.faith_context,summon_defeat_disposition=NpcDefeatDisposition.KILLED)
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
        self.assertIsNotNone(direct(prepared(P.HOWL_OF_THE_WOLF,source=source),P.HOWL_OF_THE_WOLF))
        source=description(P.STAGS_LEAP)
        source=replace(source,battlefield=replace(source.battlefield,initial_range=R.SHORT),
            facts=replace(source.facts,all_opponents_close=False))
        self.assertIsNotNone(direct(prepared(P.STAGS_LEAP,source=source),P.STAGS_LEAP))
        source=description(P.WATERWALK);context=source.battlefield.faith_context
        world=FaithWorldContext(context.gm_confirmation_id,('pc','minion1'),manann_water=(
            ManannWaterFacts('gm:water','pc','water:actual',True,False,False,None,False),))
        context=replace(context,world=world)
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
        self.assertIsNotNone(direct(prepared(P.WATERWALK,source=source),P.WATERWALK))
        state=prepared(P.TANGLEFOOT);source=state.source;context=source.battlefield.faith_context
        zone=state.battlefield.spatial.placement_for('minion1').zone_id
        context=replace(context,world=FaithWorldContext(context.gm_confirmation_id,('pc','minion1'),
            vegetation=(VegetatedPrayerZone('gm:actual-vegetation',zone,True),)))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
        self.assertIsNotNone(direct(prepared(P.TANGLEFOOT,source=source),P.TANGLEFOOT))
        state=prepared(P.DROWNED_MANS_FACE)
        self.assertIsNone(direct(state,P.DROWNED_MANS_FACE))
        source=state.source;enemy=source.enemies[0]
        source=replace(source,enemies=(replace(enemy.definition.generated_components,endurance=3).participant('minion1'),))
        self.assertIsNotNone(direct(prepared(P.DROWNED_MANS_FACE,source=source),P.DROWNED_MANS_FACE))

    def test_portal_and_last_rites_require_the_actual_scene_permissions(self):
        from tests.unit.test_pc_portal_prayer import preparation
        from tests.unit.test_pc_last_rites_sources import scene
        state,_,_=preparation()
        self.assertEqual(direct(state,P.PORTALS_THRESHOLD).target_ids,('actual:circle',))
        source=scene()
        self.assertIsNotNone(direct(prepare_pc_melee_state(source),P.LAST_RITES))

    def test_manual_policy_rank_consciousness_and_absent_world_never_gain_actions(self):
        from towr.domain.pc_melee_models import PcMeleePolicy
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.talent_models import DeityId
        state=prepared(P.SHIELD_OF_MYRMIDIA)
        self.assertIs(choose_pc_faith_prayer(state).prayer_id,P.SHIELD_OF_MYRMIDIA)
        source=state.source;member=source.party[0]
        # Manual ordinary scenarios retain their existing non-battlefield
        # contract; automatic Faith must not manufacture a scene for them.
        manual=replace(source,party=(replace(member,policy=PcMeleePolicy.ATTACK_OR_RECOVER_SELF,
            talents=(),faith=None,talent_facts=None),),battlefield=None,
            facts=replace(source.facts,can_leave_zone=False))
        self.assertIsNone(choose_pc_faith_prayer(prepare_pc_melee_state(manual)))
        rank1=replace(source,party=(replace(member,talents=faith_talents(1,deity=DeityId.MYRMIDIA)),))
        self.assertIsNone(choose_pc_faith_prayer(prepare_pc_melee_state(rank1)))
        context=source.battlefield.faith_context
        asleep=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
            consciousness=tuple(replace(row,conscious=False) for row in context.consciousness))))
        self.assertIsNone(choose_pc_faith_prayer(prepare_pc_melee_state(asleep)))
        self.assertIsNone(choose_pc_faith_miracle(state))
        for prayer in PAID:
            self.assertIsNone(direct(prepared(prayer),prayer))

    def test_foul_wind_without_access_requires_actual_visible_ship(self):
        from towr.domain.faith_world_prayer_models import WindsMode
        state,actor=world_initial(P.WINDS_FAIR_AND_FOUL)
        source=state.source;context=source.battlefield.faith_context;world=context.world
        world=replace(world,ships=tuple(replace(row,blessing_access_actor_ids=()) for row in world.ships))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,world=world)))
        choice=direct(prepare_pc_melee_state(source),P.WINDS_FAIR_AND_FOUL)
        self.assertIs(choice.winds_mode,WindsMode.FOUL)
        self.assertEqual(choice.subject_id,'ship:visible')
        world=replace(world,ship_sights=tuple(replace(row,visible=False) for row in world.ship_sights))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,world=world)))
        self.assertIsNone(direct(prepare_pc_melee_state(source),P.WINDS_FAIR_AND_FOUL))

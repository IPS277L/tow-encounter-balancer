"""Generic native payment has actual actor, slots, body prices and prepared Tests."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as native_source,allied_source
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PRAYER_DEFINITIONS,PrayerId,PrayerTiming,PrayerEffect
from towr.domain.faith_favour_models import FaithFavourTestPurpose
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_melee_models import PcMeleeWeapon,PcTwoHandedGrip
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_prayer_action_models import (build_pc_prayer_action,execute_pc_prayer_action,
    pc_prayer_test_request,pc_prayer_action_id)
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill,TestProfile,TestQuality
from towr.domain.turn_models import CombatActionKind


def description(prayer):
    row=next(row for row in PRAYER_DEFINITIONS if row.id is prayer)
    result=native_source(deity=row.deity,held=row.effect_category is PrayerEffect.WEAPON_BLESSING)
    if row.effect_category is PrayerEffect.WEAPON_BLESSING:
        kind={PrayerId.WINTERS_BITE:PcMeleeWeapon.AXE,PrayerId.HAMMER_OF_SIGMAR:PcMeleeWeapon.WARHAMMER,
            PrayerId.SWORD_OF_JUSTICE:PcMeleeWeapon.SWORD}[prayer]
        member=result.party[0]
        enemies=result.enemies
        if prayer is PrayerId.HAMMER_OF_SIGMAR:
            enemies=tuple(replace(row.definition.generated_components,endurance=4).participant(row.state.actor_id,
                side=row.state.side) for row in enemies)
        result=replace(result,party=(replace(member,pc=replace(member.pc,weapon=kind)),),enemies=enemies)
    return result


def generic(prayer):
    source=description(prayer)
    if prayer is PrayerId.BITTER_CARTHASIS:
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentState,FaithAilmentKind,FaithBitterTreatmentFacts
        context=replace(source.battlefield.faith_context,ailments=(FaithAilmentState('minion1',(
            FaithAilment('actual:illness','gm:illness',FaithAilmentKind.DISEASE),)),),ailment_treatments=(
                FaithBitterTreatmentFacts('actual:treatment','gm:treatment','pc','minion1',('actual:illness',),()),))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
    state=prepare_pc_melee_state(source)
    row=next(row for row in PRAYER_DEFINITIONS if row.id is prayer)
    target=('pc',) if prayer in (PrayerId.SHIELD_OF_MYRMIDIA,PrayerId.STAGS_LEAP) else ('actual:effect-target',)
    contact=None
    if row.effect_category is PrayerEffect.WEAPON_BLESSING:
        target=(state.participant('pc').weapon_inventory.active_item_id,)
    elif prayer is PrayerId.STAY_MORRS_HAND:
        target=('minion1',)
        contact=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','minion1')).contact.initial
    elif prayer is PrayerId.BITTER_CARTHASIS:target=('minion1',)
    from towr.domain.pc_hand_use_models import pc_actor_free_hands
    touch=pc_actor_free_hands(state,'pc')[0] if prayer is PrayerId.BITTER_CARTHASIS else None
    request=build_pc_prayer_action(state,'pc',prayer,target,morr_contact=contact,touch_hand=touch,
        ailment_ids=('actual:illness',) if prayer is PrayerId.BITTER_CARTHASIS else None,
        bitter_treatment_id='actual:treatment' if prayer is PrayerId.BITTER_CARTHASIS else None)
    return state,execute_pc_prayer_action(request)


def profile_priest_scene(*,deity=DeityId.TAAL,champion=False):
    result=allied_source(champion=champion)
    original=result.npc_allies[0].definition.generated_components
    priest=replace(original,talents=faith_talents(2,deity=deity),reason=4,willpower=6,endurance=5)
    return replace(result,npc_allies=(priest.participant('ally',side=result.npc_allies[0].state.side),))


class PcPrayerActionTests(TestCase):
    def test_all_29_action_prayers_have_real_source_bound_native_payment_without_world_effect_admission(self):
        for row in PRAYER_DEFINITIONS:
            if row.timing is not PrayerTiming.ACTION:continue
            with self.subTest(prayer=row.id):
                state,result=generic(row.id)
                self.assertIs(result.source_request.source,state)
                self.assertTrue(result.prayer.slot.executed)
                self.assertEqual(result.prayer.slot.execution.actor_id,'pc')
                self.assertEqual(result.actor_fate,state.participant('pc').fate)
                self.assertEqual(result.actor_injury,state.participant('pc').injury)
                self.assertEqual(state.history,())
                self.assertEqual(result.prayer.source_request.previous_prayers,())
                self.assertFalse(hasattr(result,'state'))

    def test_meditation_needs_no_free_hand_and_a_weapon_prayer_uses_actual_held_primary(self):
        result=native_source(held=True,deity=DeityId.TAAL)
        member=result.party[0]
        member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.GREATAXE),initial_weapon_hand=PcTwoHandedGrip.BOTH)
        state=prepare_pc_melee_state(replace(result,party=(member,)))
        prayer=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.STAGS_LEAP,('pc',)))
        self.assertEqual(prayer.actor_injury,state.participant('pc').injury)
        self.assertIsNone(prayer.prayer.source_request.activation.weapon_use)
        state,blessing=generic(PrayerId.WINTERS_BITE)
        use=blessing.prayer.source_request.activation.weapon_use
        self.assertEqual(use.inventory,state.participant('pc').weapon_inventory)
        self.assertEqual(use.primary_item_id,blessing.source_request.target_ids[0])
        with self.assertRaises(ValueError):execute_pc_prayer_action(replace(blessing.source_request,target_ids=('local:axe',)))

    def test_generic_morr_uses_supplied_current_contact_and_preserves_the_old_result(self):
        state=prepare_pc_melee_state(native_source())
        old=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','minion1'))
        result=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.STAY_MORRS_HAND,('minion1',),morr_contact=old.contact.initial))
        for name in ('turn_start','reservation','prayer','contact','actor_injury','actor_fate'):
            self.assertEqual(getattr(result,name),getattr(old,name))
        with self.assertRaises(TypeError):build_pc_prayer_action(state,'pc',PrayerId.STAY_MORRS_HAND,('minion1',))
        with self.assertRaises(ValueError):replace(result.source_request,morr_contact=replace(old.contact.initial,consciousness_source_id='different'))

    def test_second_prayer_does_not_invent_gm_permission_for_repeated_improvise(self):
        from towr.domain.fate_models import FateSecondActionSpendRequest
        from towr.domain.faith_prayer_action_models import faith_prayer_declaration
        from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.fate_resolution import spend_fate_for_second_action
        initial=prepare_pc_melee_state(native_source())
        first=execute_pc_morr_prayer(build_pc_morr_prayer(initial,'pc','pc'))
        state=PcMeleeStep(initial,first).state
        slot=CombatActionSlotRequest(pc_prayer_action_id(state,'pc')+':reserve',state.round_state,'pc',
            faith_prayer_declaration(PrayerId.LAST_RITES),ActionSlotGrant.FATE)
        with self.assertRaisesRegex(ValueError,'second Improvise requires explicit GM allowance'):
            spend_fate_for_second_action(FateSecondActionSpendRequest('actual:generic-second',state.participant('pc').fate,slot))

    def test_non_morr_can_meditate_without_an_extra_gm_consciousness_requirement(self):
        result=description(PrayerId.STAGS_LEAP)
        result=replace(result,battlefield=replace(result.battlefield,
            faith_context=replace(result.battlefield.faith_context,consciousness=())))
        state=prepare_pc_melee_state(result)
        self.assertTrue(execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.STAGS_LEAP,('pc',))).prayer.slot.executed)
        with self.assertRaises(ValueError):build_pc_prayer_action(prepare_pc_melee_state(native_source(conscious=False,deity=DeityId.TAAL)),
            'pc',PrayerId.STAGS_LEAP,('pc',))

    def test_profile_and_champion_allied_priests_pay_an_actual_action_without_fate_or_wizard(self):
        for champion in (False,True):
            with self.subTest(champion=champion):
                state=prepare_pc_melee_state(profile_priest_scene(champion=champion))
                result=execute_pc_prayer_action(build_pc_prayer_action(state,'ally',PrayerId.STAGS_LEAP,('ally',)))
                self.assertTrue(result.prayer.slot.executed)
                self.assertIsNone(result.actor_fate)
                self.assertEqual(result.actor_injury,state.enemy('ally').state.injury)
                self.assertIsNone(state.enemy('ally').definition.generated_components.wizard)
                with self.assertRaises(ValueError):build_pc_prayer_action(state,'pc',PrayerId.STAGS_LEAP,('pc',))

    def test_actual_profiles_bind_willpower_and_endurance_for_pc_and_profile_champion_npcs(self):
        result=description(PrayerId.SHALLYAS_TEARS)
        member=result.party[0]
        result=replace(result,party=(replace(member,pc=replace(member.pc,reason=4,willpower=6,endurance=5)),))
        state=prepare_pc_melee_state(result)
        will=pc_prayer_test_request(state,'pc','actual:willpower',Skill.WILLPOWER)
        end=pc_prayer_test_request(state,'pc','actual:endurance',Skill.ENDURANCE)
        self.assertEqual(will.test.profile,TestProfile(4,6))
        self.assertEqual(end.test.profile,TestProfile(3,5))
        healing=pc_prayer_test_request(state,'pc','actual:healing',Skill.WILLPOWER,
            purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
        self.assertTrue(any(row.quality is TestQuality.GLORIOUS for row in healing.test.quality_modifiers))
        self.assertEqual(will.test.quality_modifiers,())
        for champion in (False,True):
            state=prepare_pc_melee_state(profile_priest_scene(champion=champion))
            actual=pc_prayer_test_request(state,'ally','actual:npc-willpower',Skill.WILLPOWER)
            self.assertEqual(actual.test.profile,TestProfile(4,6))
            end=pc_prayer_test_request(state,'ally','actual:npc-endurance',Skill.ENDURANCE)
            self.assertEqual((end.test.profile.base_dice,end.test.profile.threshold),(3,5))
        with self.assertRaises(ValueError):pc_prayer_test_request(prepare_pc_melee_state(native_source()),'pc','missing:willpower',Skill.WILLPOWER)
        with self.assertRaises(ValueError):pc_prayer_test_request(state,'ally','not:prayer',Skill.SHOOTING)

    def test_bare_payment_is_not_a_native_effect_and_inputs_results_and_priorities_cannot_be_forged(self):
        state,result=generic(PrayerId.STAGS_LEAP)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,result)
        with self.assertRaises(ValueError):replace(result.source_request,id='alias')
        with self.assertRaises(TypeError):replace(result.source_request,target_ids=['pc'])
        with self.assertRaises(ValueError):replace(result,actor_fate=None)
        with self.assertRaises(ValueError):replace(result,actor_injury=replace(result.actor_injury,dead=True))
        with self.assertRaises(ValueError):replace(result,turn_start=None)
        with self.assertRaises(ValueError):build_pc_prayer_action(state,'minion1',PrayerId.STAGS_LEAP,('minion1',))
        with self.assertRaises(ValueError):build_pc_prayer_action(prepare_pc_melee_state(native_source(deity=DeityId.RANALD)),
            'pc',PrayerId.RANALDS_LUCK,('pc',))
        forged=deepcopy(result)
        object.__setattr__(forged.reservation.slot,'execution',result.prayer.slot.execution)
        with self.assertRaises(ValueError):replace(forged)


class PcPrayerBodyPriceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.integration.test_pc_morr_recover import description,next_patient_turn
        from tests.integration.test_pc_morr_combat import paid_patient,incoming_attack,complete_wound,strike,start_attack,finish_turn
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.talent_models import TalentOwnerFacts
        result=description()
        patient=result.participant('patient')
        patient=replace(patient,talents=faith_talents(2,deity=DeityId.MORR),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),faith=FaithBattleSource('gm:patient-faith',True,0))
        result=replace(result,party=tuple(patient if row.actor_id=='patient' else row for row in result.party))
        context=result.battlefield.faith_context
        result=replace(result,battlefield=replace(result.battlefield,faith_context=replace(context,
            consciousness=(*context.consciousness,FaithConsciousnessFact('gm:patient-awake','patient',True)))))
        first=complete_wound(incoming_attack(paid_patient(result),(2,)))
        cls.pending=strike(start_attack(finish_turn(first)),(7,7))
        second=complete_wound(cls.pending)
        third=complete_wound(strike(start_attack(finish_turn(second)),(1,1,1)))
        cls.patient=next_patient_turn(finish_turn(third))

    def test_zero_hand_meditation_still_pays_the_real_non_recover_wound_price(self):
        state=self.patient
        before=state.participant('patient').injury
        self.assertEqual(tuple(row.table_total for row in before.wounds),(2,14,3))
        self.assertFalse(before.conditions.has(Condition.CRITICALLY_INJURED))
        result=execute_pc_prayer_action(build_pc_prayer_action(state,'patient',PrayerId.LAST_RITES,('actual:corpse',)))
        self.assertTrue(result.actor_injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(result.actor_injury.wounds,before.wounds)
        self.assertIsNone(result.prayer.source_request.activation.weapon_use)
        self.assertEqual(result.prayer.slot.declaration.kind,CombatActionKind.IMPROVISE)
        self.assertEqual(result.source_request.id,pc_prayer_action_id(state,'patient'))

    def test_pending_actual_wound_blocks_a_new_prayer_before_any_new_action_can_be_paid(self):
        with self.assertRaisesRegex(ValueError,'mandatory PC continuation'):
            build_pc_prayer_action(self.pending,'patient',PrayerId.LAST_RITES,('actual:corpse',))

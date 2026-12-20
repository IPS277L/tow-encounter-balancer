"""Actual enchanted drink events, finite Recover and physical conditions."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_battlefield_movement import Misses
from tests.integration.test_ingestion_native import ingestion_battle
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.enchanted_item_models import (
    EnchantedItems, TankardEvent, TankardEventKind, WhisperBreath, WhisperBreathKind, WhisperUse,
)
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_enchanted_drinks_models import (
    PcWhisperRecoverProof, PcEnchantedDrinkProof, whisper_holds_breath, whisper_conditions,
)
from towr.domain.pc_ingestion_models import PcIngestionProof
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def events(result, kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


def whisper_items():
    return EnchantedItems(whisper_uses=(WhisperUse('bottle',1),),
        whisper_breaths=(WhisperBreath('exhale',2,WhisperBreathKind.EXHALE,'gm:exhale'),
            WhisperBreath('air',2,WhisperBreathKind.BREATHE,'gm:air')))


class EnchantedDrinkNativeTests(PcPreparedAssertions, TestCase):
    def test_paid_pc_whisper_and_breath_cold_admission(self):
        source = automatic_source(pc_count=1,rounds=2)
        source = replace(source,party=(replace(source.party[0],enchanted_items=whisper_items()),))
        result = run_pc_melee_scenario(source,Misses())
        use, = events(result,PcWhisperRecoverProof)
        exhale,breath = events(result,PcEnchantedDrinkProof)
        self.assertTrue(use.state.round_state.active_turn.action_slots[-1].closed)
        self.assertTrue(whisper_holds_breath(use.state,'pc1'))
        self.assertTrue(pc_actor_injury(use.state,'pc1').conditions.has(Condition.DRAINED))
        self.assertFalse(whisper_holds_breath(exhale.state,'pc1'))
        self.assertEqual(whisper_conditions(exhale.state,'pc1'),frozenset((Condition.DRAINED,)))
        self.assertFalse(pc_actor_injury(breath.state,'pc1').conditions.has(Condition.DRAINED))
        self.assertEqual(PcMeleeStep(use.source,use.proof).state,use.state)
        from towr.domain.pc_melee_result_models import PcRecoverProof,build_pc_melee_recover
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        ordinary = PcRecoverProof(expected_pc_standard_recover(build_pc_melee_recover(use.source)))
        with self.assertRaisesRegex(ValueError,'chosen Whisper'):
            PcMeleeStep(use.source,ordinary)
        with self.assertRaises(ValueError):
            PcMeleeStep(use.state,use.proof)
        with self.assertRaises(ValueError):
            PcMeleeStep(exhale.source,replace(exhale.proof,body_id='forged'))

    def test_npc_actual_own_use(self):
        source = automatic_source(pc_count=1,rounds=2)
        creature = replace(npc(),enchanted_items=whisper_items())
        source = replace(source,enemies=(creature.participant('minion1'),))
        result = run_pc_melee_scenario(source,Misses())
        use, = events(result,PcWhisperRecoverProof)
        self.assertEqual(use.proof.actor_id,'minion1')
        self.assertTrue(whisper_holds_breath(use.state,'minion1'))
        self.assertFalse(hasattr(use.state.enemy('minion1').state,'fate'))

    def test_tankard_fill_drink_pour_and_link_actual_alcohol_test(self):
        source = ingestion_battle()
        rows = (TankardEvent('fill',1,TankardEventKind.FILL,'gm:fill','water',True),
            TankardEvent('drink',1,TankardEventKind.DRINK,'gm:drink',alcohol_exposure_id='ale'),
            TankardEvent('fill2',1,TankardEventKind.FILL,'gm:fill2','juice',True),
            TankardEvent('pour',1,TankardEventKind.POUR_OUT,'gm:pour'))
        source = replace(source,party=(replace(source.party[0],enchanted_items=EnchantedItems(True,rows)),))
        result = run_pc_melee_scenario(source,Misses())
        fill,drink,fill2,pour = events(result,PcEnchantedDrinkProof)
        self.assertTrue(fill.proof.liquid_after.is_ale)
        self.assertTrue(drink.proof.drunk_as_ale)
        self.assertEqual(pour.proof.liquid_before.id,'juice')
        self.assertIsNone(pour.proof.liquid_after)
        toxin, = events(result,PcIngestionProof)
        self.assertEqual(toxin.proof.request.fact.id,'ale')
        self.assertIn(drink.proof,toxin.source.history)

    def test_whisper_is_mortality_bound_in_faith_combat(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn
        from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
        source = patient_scene(enemy_count=1)
        source = replace(source,party=tuple(replace(member,enchanted_items=EnchantedItems(whisper_uses=(WhisperUse('bottle',1),)))
            if member.actor_id == 'patient' else member for member in source.party))
        before = finish_turn(paid_patient(source))
        class Reached(Exception): pass
        captured = []
        def consume(state,proof):
            step = complete_pc_melee_step(state,proof)
            if type(pc_melee_proof_event(step.proof)) is PcWhisperRecoverProof:
                captured.append(step)
                raise Reached
            return step.state
        def terminal(state,reason): raise AssertionError(reason)
        with self.assertRaises(Reached):
            _run_pc_melee_loop(before,Misses(),consume,terminal)
        use, = captured
        ledger = next(row for row in use.state.morr_protections if row.target_id=='patient')
        self.assertEqual(ledger.state,use.state.participant('patient').injury)
        self.assertTrue(ledger.state.conditions.has(Condition.DRAINED))
        self.assertEqual(PcMeleeStep(use.source,use.proof).state,use.state)

    def test_pure_drowning_is_suppressed_but_other_water_hazards_remain(self):
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        from towr.domain.test_models import Skill
        from towr.domain.water_scene_models import (
            WaterScene, WaterZoneFact, WaterHazardFact, WaterHazardKind, WaterHazardScope, WaterHazardFrequency,
        )
        source = automatic_source(pc_count=1,rounds=1)
        source = replace(source,enemies=(replace(npc(),endurance=4).participant('minion1'),),
            party=(replace(source.party[0],enchanted_items=EnchantedItems(
            whisper_uses=(WhisperUse('bottle',1),))),),facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG))
        zone = prepare_pc_melee_state(source).battlefield.spatial.placement_for('pc1').zone_id
        def hazard(identifier,kind):
            return WaterHazardFact(identifier,'gm:'+identifier,zone,kind,WaterHazardScope.IMMERSION,
                WaterHazardFrequency.END_OWN_TURN,Skill.ENDURANCE,1,False,(Condition.DRAINED,))
        water = WaterScene((WaterZoneFact('river','gm:river',zone,True),),(),(
            hazard('drowning',WaterHazardKind.PURE_DROWNING),hazard('cold',WaterHazardKind.OTHER_WATER)))
        source = replace(source,battlefield=replace(source.battlefield,water=water))
        result = run_pc_melee_scenario(source,Misses())
        proofs = tuple(pc_melee_proof_event(step.proof) for step in events(result,PcWaterHazardProof))
        pc_hazards = {row.request.fact.id:row for row in proofs if row.actor_id == 'pc1'}
        self.assertTrue(pc_hazards['drowning'].request.suppressed)
        self.assertIsNone(pc_hazards['drowning'].test)
        self.assertFalse(pc_hazards['cold'].request.suppressed)
        self.assertIsNotNone(pc_hazards['cold'].test)

    def test_actual_speech_exhales_before_golden_voice_without_recovering_drained(self):
        from tests.integration.test_golden_voice_native import voice_battle
        from towr.domain.golden_voice_models import GoldenVoiceCost
        from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
        source = voice_battle(music=True)
        owner = source.party[0]
        opportunities = tuple(row for row in owner.voice.opportunities if row.cost is GoldenVoiceCost.IMPROVISE)
        owner = replace(owner,voice=replace(owner.voice,opportunities=opportunities),
            enchanted_items=EnchantedItems(whisper_uses=(WhisperUse('bottle',1),)))
        result = run_pc_melee_scenario(replace(source,party=(owner,)),Misses())
        exhale, = events(result,PcEnchantedDrinkProof)
        self.assertEqual(pc_melee_proof_event(exhale.proof).speech,'golden_paid')
        self.assertFalse(whisper_holds_breath(exhale.state,'pc1'))
        self.assertEqual(whisper_conditions(exhale.state,'pc1'),frozenset((Condition.DRAINED,)))
        voice = next(step for step in events(result,PcGoldenVoiceProof) if step.proof.actor_id == 'pc1')
        self.assertIn(exhale.proof,voice.source.history)
        with self.assertRaisesRegex(ValueError,'exhaling'):
            PcMeleeStep(exhale.source,voice.proof)

    def test_normal_breath_retains_actual_independent_ailment_drained(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind
        source = ingestion_battle(immune=False,acquired=True)
        fact = source.battlefield.toxin_exposures[0]
        ailment = FaithAilment('independent','gm:independent',FaithAilmentKind.POISON,
            frozenset((Condition.DRAINED,)))
        source = replace(source,max_rounds=2,party=(replace(source.party[0],enchanted_items=whisper_items()),),
            battlefield=replace(source.battlefield,toxin_exposures=(replace(fact,acquired_ailment=ailment),)))
        result = run_pc_melee_scenario(source,Misses())
        breath = next(step for step in events(result,PcEnchantedDrinkProof)
            if pc_melee_proof_event(step.proof).event.kind is WhisperBreathKind.BREATHE)
        self.assertEqual(whisper_conditions(breath.state,'pc1'),frozenset())
        self.assertTrue(pc_actor_injury(breath.state,'pc1').conditions.has(Condition.DRAINED))

    def test_second_bilocation_body_owns_borrowed_breath_not_other_body(self):
        from tests.integration.test_initial_bilocation import seed,with_spells,unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario
        from towr.domain.pc_bilocation_models import BilocationBody, PcBilocationTurn
        from towr.domain.pc_bilocation_combat import bilocation_body_targets
        source = unmemorised(scenario(RangedWeaponRange.CLOSE,damage=1))
        fact, = source.battlefield.bilocations
        fact = replace(fact,second_zone_id='arena:zone:0',turns=(PcBilocationTurn(1,BilocationBody.SECOND),))
        owner, = source.party
        owner = replace(owner,enchanted_items=EnchantedItems(whisper_uses=(WhisperUse('bottle',1,BilocationBody.SECOND),)))
        source = with_spells(replace(source,party=(owner,),battlefield=replace(source.battlefield,bilocations=(fact,))),seed())
        result = run_pc_melee_scenario(source,Misses())
        use, = events(result,PcWhisperRecoverProof)
        proof = pc_melee_proof_event(use.proof)
        first,second = sorted(bilocation_body_targets(use.state,'pc1').values(),key=lambda body:body.body_id!='pc1')
        self.assertEqual(proof.body_id,second.body_id)
        self.assertEqual(whisper_conditions(use.state,'pc1',body=first),frozenset())
        self.assertEqual(whisper_conditions(use.state,'pc1',body=second),frozenset((Condition.DRAINED,)))

    def test_hammerhand_chant_exhales_but_thrown_voice_is_mental(self):
        from tests.integration.test_hammerhand_lifetime_native import hammerhand_scene
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_voice_and_apparition_spells import (
            command_for,scenario_for,VOICE,VOICE_FACT)
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_countercasting_models import PcCastingCommitProof
        items=EnchantedItems(whisper_uses=(WhisperUse('bottle',1),))
        source=hammerhand_scene(rounds=5,reason=6,willpower=10)
        source=replace(source,party=(replace(source.party[0],enchanted_items=items),))
        result=run_pc_melee_scenario(source,PrefixDice((1,10,10,10,10)))
        exhale,=events(result,PcEnchantedDrinkProof)
        self.assertEqual(exhale.proof.speech,'hammerhand')
        cast,=events(result,PcCastingCommitProof)
        self.assertIn(exhale.proof,cast.source.history)
        with self.assertRaises(ValueError):
            PcMeleeStep(exhale.source,cast.proof)
        source=scenario_for(command_for(VOICE,count=1,initial_range='close',throw_voices=[VOICE_FACT]))
        source=replace(source,max_rounds=5,party=(replace(source.party[0],enchanted_items=items),))
        result=run_pc_melee_scenario(source,Constant(1))
        from towr.domain.pc_magic_models import PcMagicEffectProof
        delivery=next(step for step in events(result,PcMagicEffectProof) if step.proof.task.kind is PcMagicTaskKind.THROW_VOICE)
        self.assertTrue(whisper_holds_breath(delivery.state,'pc'))

    def test_whisper_prepared_native_parity(self):
        source = automatic_source(pc_count=1,rounds=2)
        source = replace(source,party=(replace(source.party[0],enchanted_items=whisper_items()),))
        self.assert_same(source,lambda _:Misses())

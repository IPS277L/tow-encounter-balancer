from dataclasses import replace
import unittest
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.talisman_models import TalismanKind,TalismanSource
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class TalismanProtectionNativeTests(unittest.TestCase):
    def test_pc_free_pre_table_roll_and_daily_wound(self):
        base=make_pc_melee_scenario(max_rounds=1)
        source=replace(base,party=(replace(base.party[0],talisman=TalismanSource(TalismanKind.PROTECTION)),))
        for face,extra,expected in ((1,[],0),(8,[1],1)):
            with self.subTest(face=face):
                rng=ScriptedD10([10,10,10,1,1,1,1,10,10,10,face,*extra])
                result=run_pc_melee_scenario(source,rng)
                rng.assert_exhausted()
                member=result.state.participant('pc')
                impact=next(step.proof.execution.resolution for step in result.steps
                    if type(step.proof) is PcAttackProof and step.proof.request.target_id=='pc')
                self.assertEqual(impact.talisman_protection.values,(face,))
                self.assertEqual(member.daily_wounds.wound_count,expected)
                self.assertEqual(len(member.injury.wounds),expected)
                self.assertEqual(member.fate,source.party[0].fate)
                from towr.domain.pc_melee_result_models import PcMeleeStep
                from copy import deepcopy
                step=next(step for step in result.steps if type(step.proof) is PcAttackProof
                    and step.proof.request.target_id=='pc')
                forged=deepcopy(step.proof)
                object.__setattr__(forged.execution.resolution,'talisman_protection',None)
                with self.assertRaises((ValueError,TypeError)):
                    PcMeleeStep(step.source,forged)
                forged=deepcopy(step.proof)
                object.__setattr__(forged.execution.resolution.talisman_protection,'target_id','minion1')
                with self.assertRaises((ValueError,TypeError)):
                    PcMeleeStep(step.source,forged)

    def test_generated_minion_protection_native_and_prepared(self):
        from tests.support.magic_weapon_battles import magic_battle
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        source=magic_battle('staff',pc_strength=10,npc_toughness=2)
        npc=source.enemies[0]
        npc=replace(npc.definition.generated_components,talisman=TalismanSource(TalismanKind.PROTECTION)).participant(npc.state.actor_id,side=npc.state.side)
        source=replace(source,enemies=(npc,))
        class Ones:
            def __init__(self,seed=0):pass
            def randint(self,a,b):return a
        result=run_pc_melee_scenario(source,Ones())
        resolutions=[step.proof.execution.resolution for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.target_id==npc.state.actor_id]
        self.assertTrue(any(row.profile_wound and row.profile_wound.talisman_protection.values==(1,)
            for row in resolutions))
        self.assertFalse(result.state.enemy(npc.state.actor_id).state.injury.defeated)
        class Assertions(PcPreparedAssertions,unittest.TestCase):pass
        Assertions().assert_same(source,Ones)

    def test_fixed_ears_champion_protection_consumes_no_table_or_daily_wound(self):
        from tests.integration.test_c26_npc_magic_native import scene
        from tests.helpers import SequenceRandom
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_npc_champion_models import npc_champion_body
        source=scene(champion=True)
        npc=replace(source.enemies[0].definition.generated_components,reason=4,talisman=TalismanSource(TalismanKind.PROTECTION))
        source=replace(source,enemies=(npc.participant('minion1'),))
        for face,extra,expected in ((1,0,0),(8,10,1)):
            with self.subTest(face=face):
                rng=SequenceRandom((1,1,9,9,9,9,8,9,9,9,*([1]*10),face,*([1]*extra)))
                result=run_pc_melee_scenario(source,rng)
                proof=next(step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof
                    and step.proof.task.target_id=='minion1' and step.proof.task.kind is PcMagicTaskKind.FIXED_EARS)
                self.assertEqual(proof.result is None,expected==0)
                self.assertEqual(proof.talisman_protection.values,(face,))
                self.assertEqual(len(npc_champion_body(result.state,'minion1').daily_wounds.receipts),expected)
                with self.assertRaises(StopIteration):rng.randint(1,10)

    def test_bilocation_protected_body_does_not_reveal(self):
        from tests.integration.test_pc_bilocation_combat import scenario, steps
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_bilocation_combat import PcBilocationAppearance,PcBilocationRevealProof
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source=scenario(RangedWeaponRange.CLOSE)
        source=replace(source,party=(replace(source.party[0],talisman=TalismanSource(TalismanKind.PROTECTION)),))
        result=run_pc_melee_scenario(source,Constant(1))
        self.assertTrue(steps(result,PcBilocationAppearance))
        self.assertFalse(steps(result,PcBilocationRevealProof))
        self.assertTrue(any(step.proof.execution.resolution.talisman_protection is not None
            for step in steps(result,PcAttackProof)))

    def test_martyr_recipient_uses_own_ward_before_table(self):
        from tests.integration.test_pc_martyr_native import scene,incoming
        from tests.helpers import SequenceRandom
        from towr.domain.pc_martyr_models import execute_pc_martyr_wound,PcMartyrReturnProof
        from towr.domain.pc_melee_result_models import PcMeleeStep
        from towr.engine.pc_melee_runner import _Decisions
        source=scene()
        source=replace(source,party=(replace(source.party[0],talisman=TalismanSource(TalismanKind.PROTECTION)),source.party[1]))
        state=incoming(source)
        transfer=execute_pc_martyr_wound(state,SequenceRandom((1,)),_Decisions())
        self.assertIsNone(transfer.result)
        self.assertEqual(transfer.talisman_protection.values,(1,))
        state=PcMeleeStep(state,transfer).state
        state=PcMeleeStep(state,PcMartyrReturnProof(state,transfer.id)).state
        self.assertFalse(state.participant('pc').injury.wounds)
        self.assertFalse(state.participant('patient').injury.wounds)
        self.assertFalse(state.pending)

    def test_falling_ward_preserves_original_leg_wound_and_prevents_only_fall_wound(self):
        from tests.integration.test_pc_falling_native import falling_source
        from towr.domain.pc_falling_models import PcFallingProof
        source=falling_source()
        source=replace(source,party=(replace(source.party[0],talisman=TalismanSource(TalismanKind.PROTECTION)),))
        rng=ScriptedD10([10,10]+[1]*6+[10,8,9,1,1])
        result=run_pc_melee_scenario(source,rng)
        rng.assert_exhausted()
        fall=next(step.proof for step in result.steps if type(step.proof) is PcFallingProof)
        self.assertEqual(fall.result.talisman_protection.values,(1,))
        self.assertFalse(fall.result.avoided)
        self.assertIsNone(fall.result.pending_character_wound)
        self.assertEqual(tuple(w.table_total for w in result.state.party[0].injury.wounds),(9,))

    def test_morr_protected_patient_retains_no_new_mortality_cause_on_ward_success(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,incoming_attack,complete_wound
        source=patient_scene(enemy_count=1)
        source=replace(source,party=(source.party[0],replace(source.party[1],talisman=TalismanSource(TalismanKind.PROTECTION))))
        paid=paid_patient(source)
        protected=incoming_attack(paid,(1,))
        self.assertIsNone(protected.pending_wound)
        self.assertFalse(protected.participant('patient').injury.wounds)
        self.assertFalse(protected.morr_protections[0].pending_causes)
        unprotected=complete_wound(incoming_attack(paid,(8,1)))
        self.assertEqual(len(unprotected.participant('patient').daily_wounds.receipts),1)

    def test_paid_last_rites_ward_on_champion(self):
        from tests.unit.test_pc_last_rites_sources import scene
        from tests.integration.test_pc_last_rites import pray
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        source=scene(policy=TargetInjuryPolicy.CHAMPION)
        npc=replace(source.enemies[0].definition.generated_components,talisman=TalismanSource(TalismanKind.PROTECTION))
        source=replace(source,enemies=(npc.participant('minion1'),))
        before=prepare_pc_melee_state(source)
        after,proof=pray(before,dice=(1,))
        self.assertIsNone(proof.effect.effect.result)
        self.assertEqual(proof.effect.effect.talisman_protection.values,(1,))
        self.assertFalse(after.enemy('minion1').state.injury.wounds)
        self.assertIsNone(after.pending_wound)

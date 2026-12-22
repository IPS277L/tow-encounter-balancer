"""Real Nehekharan Wounds and Curse on accepted defeat (GM1.1 VII171/173)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import EffectClassification
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_necropolis_curse_models import NECROPOLIS_CURSE_RULE_ID
from towr.domain.pc_nehekharan_models import NEHEKHARAN_IMMORTAL_RULE_ID,nehekharan_fearsome_effects
from towr.domain.pc_melee_result_models import PcAttackProof,PcWoundCompletionProof,initial_pc_melee_state,pc_melee_proof_event
from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities,undead_physiological_immunity
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponAreaEndProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill


def nehekharan_battle(*,king=True,rounds=1):
    source=magic_battle('sword',rounds=rounds,pc_strength=20,pc_toughness=20,npc_toughness=1,
        pc_ws=6,npc_ws=1)
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,reason=3,willpower=4))
    original=source.enemies[0]
    npc=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,
        defence=2,agility=1,athletics=2,support=NpcSupportSource('gm:immortal',
            my_will_be_done=king,nehekharan_immortal=True))
    return replace(source,party=(member,),enemies=(npc.participant(original.state.actor_id),))


def king_defeat_battle(*,willpower=4):
    from tests.support.magic_weapon_battles import pc_after_horse_charge_source
    source=pc_after_horse_charge_source()
    original=source.enemies[0]
    npc=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,
        support=NpcSupportSource('gm:tomb-king',my_will_be_done=True),reason=3,willpower=3)
    party=tuple(replace(member,pc=replace(member.pc,reason=3,willpower=willpower)) for member in source.party)
    return replace(source,party=party,enemies=(npc.participant(original.state.actor_id),))


class NehekharanTests(PcPreparedAssertions, TestCase):
    def test_king_admission_requires_actual_opponent_willpower(self):
        source=king_defeat_battle()
        member=source.party[1]
        missing=replace(member,pc=replace(member.pc,reason=None,willpower=None))
        with self.assertRaisesRegex(ValueError,'Curse of the Necropolis.*willpower'):
            replace(source,party=(source.party[0],missing))

    def test_immortal_both_types_keep_physiology_and_fearsome(self):
        for king in (False,True):
            with self.subTest(king=king):
                source=nehekharan_battle(king=king)
                actor=source.enemy_activation_order[0]
                state=initial_pc_melee_state(source)
                immunity,=pc_undead_psychological_immunities(state,actor)
                self.assertIs(immunity.classification,EffectClassification.PSYCHOLOGICAL)
                self.assertTrue(undead_physiological_immunity(state,actor))
                self.assertTrue(nehekharan_fearsome_effects(state,actor,Skill.MELEE))
                self.assertTrue(nehekharan_fearsome_effects(state,actor,Skill.BRAWN))
                self.assertFalse(nehekharan_fearsome_effects(state,actor,Skill.SHOOTING))

    def test_actual_wound_modifiers_have_minimum_one_and_no_curse_for_liche(self):
        source=nehekharan_battle(king=False)
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,PrefixDice((1,1,1,1,1,1,10,1)))
        hit=next(pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcAttackProof
            and pc_melee_proof_event(step.proof).request.target_id==actor)
        modifier,=hit.request.kernel_request.wound_dice_modifiers
        self.assertEqual((modifier.rule_id,modifier.amount),(NEHEKHARAN_IMMORTAL_RULE_ID,-1))
        self.assertEqual(hit.execution.resolution.character_wound.table_roll.dice,1)
        self.assertFalse(result.state.necropolis_curses)

    def test_actual_king_defeat_casts_one_willpower_hazard_and_settles_before_stop(self):
        source=king_defeat_battle()
        result=run_native(self,source,Constant(3))
        curse,=result.state.necropolis_curses
        hazards=tuple(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcWeaponHazardProof
            and proof.request.exposure.rule_id==NECROPOLIS_CURSE_RULE_ID)
        step,=hazards
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(curse.king_id,source.enemy_activation_order[0])
        self.assertEqual(curse.enemy_id,source.pc_activation_order[1])
        self.assertEqual(proof.request.actor_id,curse.enemy_id)
        self.assertIs(proof.request.exposure.avoidance_skill,Skill.WILLPOWER)
        self.assertEqual(proof.request.exposure.rating,3)
        self.assertTrue(proof.result.avoided)
        self.assertTrue(any(type(row) is PcWeaponAreaEndProof and row.action_id==curse.id for row in result.state.history))
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.state,step.proof)
        forged=replace(proof,request=replace(proof.request,
            exposure=replace(proof.request.exposure,rating=1)))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source,forged)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_failed_necropolis_hazard_uses_actual_shortfall_and_wound_once(self):
        source=king_defeat_battle(willpower=1)
        result=run_native(self,source,Constant(3))
        curse,=result.state.necropolis_curses
        hazard,=(pc_melee_proof_event(step.proof) for step in result.steps
            if type(proof:=pc_melee_proof_event(step.proof)) is PcWeaponHazardProof
            and proof.request.exposure.rule_id==NECROPOLIS_CURSE_RULE_ID)
        self.assertFalse(hazard.result.avoided)
        self.assertEqual(hazard.result.shortfall,3)
        self.assertEqual(hazard.result.character_wound.table_roll.values,(3,3,3))
        completion,=(row.completion for row in result.state.history if type(row) is PcWoundCompletionProof
            and row.completion.source_request.roll==hazard.result.pending_character_wound)
        self.assertEqual(completion.source_request.roll.source_request.target_id,curse.enemy_id)
        self.assertEqual(result.state.participant(curse.enemy_id).daily_wounds.wound_count,1)
        self.assertEqual(result.state.participant(curse.enemy_id).injury.wounds[-1].table_total,9)

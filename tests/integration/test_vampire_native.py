"""Vampire source-bound bite, Dark Arts and Lahmia weaknesses (GM1.1 VII170)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition,EffectClassification
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof,initial_pc_melee_state,pc_melee_proof_event
from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities,undead_physiological_immunity
from towr.domain.pc_vampire_models import (PcVampireFeedingProof,DARK_ARTS_RULE_ID,VAMPIRE_FANGS_RULE_ID,
    vampire_fearsome_effects,available_dark_arts)
from towr.domain.pc_vampire_weakness_models import (VampireSunlight,VampireWeaknessKind,VampireWeaknessExposure,
    VampireDarkMasterChoice,LAHMIA_HAZARD_RULE_PREFIX)
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import complete_pc_melee_step


def vampire_battle(*,wounded=False,rounds=1,paraphernalia=False,willpower=5):
    source=magic_battle('sword',rounds=rounds,pc_strength=7 if wounded else 1,pc_toughness=1,
        npc_toughness=1 if wounded else 20,pc_ws=6 if wounded else 1,npc_ws=1 if wounded else 3)
    original=source.enemies[0]
    npc=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,
        strength=6,brawn=5,defence=2 if wounded else 3,agility=1 if wounded else 3,
        athletics=2 if wounded else 3,reason=3,willpower=willpower,
        support=NpcSupportSource('gm:Vampire',spellcasting=NpcSpellcastingKind.VAMPIRE,
            arcane_paraphernalia=paraphernalia))
    return replace(source,enemies=(npc.participant(original.state.actor_id),))


class VampireNativeTests(PcPreparedAssertions, TestCase):
    def test_actual_living_bite_heals_one_real_wound_and_cannot_repeat(self):
        source=vampire_battle(wounded=True)
        actor=source.enemy_activation_order[0]
        state=initial_pc_melee_state(source)
        immunity,=pc_undead_psychological_immunities(state,actor)
        self.assertIs(immunity.classification,EffectClassification.PSYCHOLOGICAL)
        self.assertTrue(undead_physiological_immunity(state,actor))
        self.assertTrue(vampire_fearsome_effects(state,actor,Skill.BRAWN))
        self.assertTrue(vampire_fearsome_effects(state,actor,Skill.MELEE))
        self.assertFalse(vampire_fearsome_effects(state,actor,Skill.SHOOTING))
        result=run_native(self,source,Constant(3))
        bite,=(row for row in result.state.history if type(row) is PcAttackProof
            and row.weapon_intent.natural_attack is not None and row.weapon_intent.natural_attack.source_rule_id==VAMPIRE_FANGS_RULE_ID)
        step,=(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcVampireFeedingProof)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.wound.attack_id,bite.request.id)
        self.assertEqual(proof.sequence,1)
        self.assertFalse(proof.before.wounds[0].healed)
        self.assertTrue(proof.injury.wounds[0].healed)
        self.assertTrue(available_dark_arts(result.state,actor))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.state,step.proof)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_sunlight_and_dark_master_use_real_hazard_and_next_casting_bonus(self):
        source=vampire_battle(rounds=2,paraphernalia=True)
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,
            vampire_sunlight=(VampireSunlight(actor,'gm:sun',(0,),(1,2)),),
            vampire_dark_master_choices=(VampireDarkMasterChoice(actor,2,VampireWeaknessKind.SUNLIGHT,'gm:cloud'),)))
        result=run_native(self,source,Constant(3))
        exposure,=(row for row in result.state.history if type(row) is PcWeaponHazardProof
            and row.request.exposure.rule_id==LAHMIA_HAZARD_RULE_PREFIX+'sunlight')
        self.assertIn(':r1:',exposure.request.event_id)
        self.assertIs(exposure.request.exposure.avoidance_skill,Skill.WILLPOWER)
        self.assertEqual(exposure.request.exposure.rating,2)
        self.assertEqual(exposure.request.exposure.failure_conditions,(Condition.ABLAZE,))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.NIGHTS_DARK_MASTER)
        self.assertEqual(tuple(row.amount for row in cast.request.casting_request.test.dice_modifiers
            if row.rule_id==DARK_ARTS_RULE_ID),(1,))
        self.assertFalse(available_dark_arts(result.state,actor))
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_failed_sunlight_applies_ablaze_and_independent_confirmed_garlic(self):
        source=vampire_battle(willpower=1)
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,
            vampire_sunlight=(VampireSunlight(actor,'gm:sun',(0,),(1,)),),
            vampire_weaknesses=(VampireWeaknessExposure(actor,'gm:garlic',VampireWeaknessKind.GARLIC,1,'garlic:actual'),)))
        result=run_native(self,source,Constant(3))
        exposures=tuple(row for row in result.state.history if type(row) is PcWeaponHazardProof
            and row.request.exposure.rule_id.startswith(LAHMIA_HAZARD_RULE_PREFIX))
        self.assertEqual(tuple(row.request.exposure.rule_id for row in exposures),tuple(
            LAHMIA_HAZARD_RULE_PREFIX+kind for kind in ('sunlight','garlic')))
        self.assertTrue(all(row.request.exposure.avoidance_skill is Skill.WILLPOWER for row in exposures))
        self.assertTrue(all(row.result.shortfall==2 for row in exposures))
        self.assertTrue(result.state.enemy(actor).state.injury.conditions.has(Condition.ABLAZE))

    def test_existing_ambient_fire_uses_actual_vampire_willpower(self):
        from towr.domain.pc_formal_spell_scene_models import PcFireZone
        from towr.domain.pc_improvised_spell_models import PettyHazard,PettyHazardTrigger
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_fire_spell_models import MUNDANE_FIRE_HAZARD_RULE_ID
        source=vampire_battle()
        actor=source.enemy_activation_order[0]
        fire=PcFireZone('fire',0,'gm:fire',PettyHazard(Skill.ENDURANCE,2,True,(),
            (PettyHazardTrigger.TURN_END,),NpcDefeatDisposition.KILLED))
        source=replace(source,battlefield=replace(source.battlefield,fire_zones=(fire,)))
        result=run_native(self,source,Constant(3))
        step,=(row for row in result.steps if type(proof:=pc_melee_proof_event(row.proof)) is PcMagicEffectProof
            and proof.task.target_id==actor and proof.task.kind is PcMagicTaskKind.SPELL_HAZARD
            and proof.task.hazard_rule_id==MUNDANE_FIRE_HAZARD_RULE_ID)
        from towr.domain.pc_magic_models import magic_hazard_test
        self.assertEqual(magic_hazard_test(step.source,pc_melee_proof_event(step.proof).task).profile.base_dice,3)
        self.assertEqual(magic_hazard_test(step.source,pc_melee_proof_event(step.proof).task).profile.threshold,5)

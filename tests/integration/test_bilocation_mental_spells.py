"""Physical target and consequence order for formal psychological spells."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_initial_bilocation import seed
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_pc_bilocation_combat import hostile_spell_scenario, steps
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_casting_window_native import PrefixDice
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.pc_bilocation_combat import (
    PcBilocationRevealProof, bilocation_body_targets, bilocation_body_view,
)
from towr.domain.pc_countercasting_models import PcCastingCommitProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def mental_scene(spell, lore, *, second_zone=1, toughness=10, reason=3):
    source = unmemorised(hostile_spell_scenario(spell,lore,second_zone=second_zone,toughness=toughness))
    caster, = source.party
    caster = replace(caster,pc=replace(caster.pc,willpower=5))
    enemy = replace(source.enemies[0].definition.generated_components,reason=reason)
    source = replace(source,party=(caster,),enemies=(enemy.participant('minion1'),),
        facts=replace(source.facts,no_ambush=False),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
    return with_spells(source,seed())


class BilocationMentalSpellTests(PcPreparedAssertions, TestCase):
    def test_razor_resistance_and_stagger_belong_to_the_same_body(self):
        source = mental_scene(PcSpellId.MIND_RAZOR,'illusion')
        result = run_pc_melee_scenario(source,PrefixDice((1,)*3))
        damage, resistance = steps(result,PcMagicEffectProof)
        self.assertEqual(damage.proof.task.bilocation_target,resistance.proof.task.bilocation_target)
        self.assertNotEqual(resistance.proof.task.bilocation_target.body_id,'pc1')
        for target in bilocation_body_targets(resistance.state,'pc1').values():
            conditions = bilocation_body_view(resistance.state,target).participant('pc1').injury.conditions
            for condition in (Condition.STAGGERED,Condition.BROKEN):
                self.assertEqual(conditions.has(condition),target == resistance.proof.task.bilocation_target)
        self.assert_same(source,factory=lambda _:PrefixDice((1,)*3))

    def test_razor_does_not_transfer_resistance_after_revelation(self):
        source = mental_scene(PcSpellId.MIND_RAZOR,'illusion',toughness=3)
        result = run_pc_melee_scenario(source,Constant(1))
        damage, resistance = (step for step in steps(result,PcMagicEffectProof)
            if step.proof.task.kind in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.MIND_RAZOR_RESISTANCE))
        reveal, = steps(result,PcBilocationRevealProof)
        self.assertEqual(damage.proof.task.bilocation_target,reveal.proof.impact.target)
        self.assertEqual(resistance.proof.task.bilocation_target,reveal.proof.impact.target)
        self.assertIsNone(resistance.proof.result)
        self.assertFalse(resistance.state.participant('pc1').injury.conditions.has(Condition.BROKEN))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_curse_moves_both_bodies_before_either_resistance(self):
        source = mental_scene(PcSpellId.CURSE_OF_COWARDLY_FLIGHT,'battle_magic',second_zone=0)
        result = run_pc_melee_scenario(source,PrefixDice((1,)*3))
        checks = steps(result,PcMagicEffectProof)
        retreats = [step for step in checks if step.proof.task.kind is PcMagicTaskKind.CURSE_RETREAT]
        tests = [step for step in checks if step.proof.task.kind is PcMagicTaskKind.CURSE_RESISTANCE]
        self.assertEqual(len(retreats),2)
        paid = steps(result,PcPortalGiveGroundProof)
        self.assertEqual(len(paid),2)
        self.assertEqual(len(tests),2)
        self.assertEqual(tuple(step.proof.task.bilocation_target for step in retreats),
            tuple(step.proof.task.bilocation_target for step in tests))
        self.assertEqual(len({step.proof.task.bilocation_target for step in tests}),2)
        self.assertLess(result.steps.index(paid[-1]),result.steps.index(tests[0]))
        self.assertTrue(all(step.proof.result is not None for step in tests))
        for step in tests:
            self.assertTrue(step.state.participant('pc1').injury.conditions.has(Condition.BROKEN))
        self.assert_same(source,factory=lambda _:PrefixDice((1,)*3))

    def test_confirmed_undead_minion_blocks_both_psychological_spells(self):
        from towr.domain.pc_magic_source_models import pc_spell_definition
        from towr.domain.pc_illusion_spell_models import mind_razor_tasks
        from towr.domain.pc_cowardly_flight_models import cowardly_flight_tasks
        from towr.domain.magic_models import SpellEffectApplicationRequest
        from towr.domain.undead_creature_models import UndeadForm, UndeadCreature
        from towr.domain.faith_undead_prayer_models import UndeadMind

        source = mental_scene(PcSpellId.MIND_RAZOR,'illusion')
        # A confirmed Skeleton also has the Undead Minion psychological immunity.
        fact = UndeadCreature('pc1','gm:skeleton',UndeadMind.MINDLESS,form=UndeadForm.SKELETON)
        source = replace(source,battlefield=replace(source.battlefield,undead_creatures=(fact,)))
        result = run_pc_melee_scenario(source,Constant(1))
        state = result.steps[0].state
        parked, = (placement for placement in bilocation_body_targets(state,'pc1') if placement != 'pc1')
        for spell, planner in ((PcSpellId.MIND_RAZOR,mind_razor_tasks),
                (PcSpellId.CURSE_OF_COWARDLY_FLIGHT,cowardly_flight_tasks)):
            definition = pc_spell_definition(spell)
            for target in ('pc1',parked):
                effect = SpellEffectApplicationRequest('immune:effect','immune:cast','minion1',
                    definition.rule_id,definition.lore_id,target,3,definition.rule_id)
                self.assertEqual(planner(state,(effect,)),())

    def test_curse_affects_only_bodies_in_selected_zone(self):
        source = mental_scene(PcSpellId.CURSE_OF_COWARDLY_FLIGHT,'battle_magic',second_zone=1)
        result = run_pc_melee_scenario(source,PrefixDice((1,)*3))
        cast, = steps(result,PcCastingCommitProof)
        self.assertEqual(len(cast.proof.casting.targets.follow_ups),1)
        test, = (step for step in steps(result,PcMagicEffectProof) if step.proof.task.kind is PcMagicTaskKind.CURSE_RESISTANCE)
        for target in bilocation_body_targets(test.state,'pc1').values():
            view = bilocation_body_view(test.state,target)
            self.assertEqual(view.participant('pc1').injury.conditions.has(Condition.BROKEN),
                target == test.proof.task.bilocation_target)
        self.assert_same(source,factory=lambda _:PrefixDice((1,)*3))

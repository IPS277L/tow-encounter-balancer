"""Preparatory native Dispeller admission; real Tests, clocks and full replay.

Only the unfinished Talent's executable admission is opened in this fixture.
No controller, source validator, magical result or continuation is replaced.
"""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_magic_scenarios import magic_scenario
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from towr.domain import talent_actor_models as admission
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent,TalentAcquisition,TalentAcquisitionPhase,TalentFunding
from towr.domain.pc_countercasting_models import (
    PcCastingTestProof,PcCastingCommitProof,PcCountercastingProof,PcCountercastingMiscastProof,
    next_pc_countercasting_request,build_pc_casting_commit,
)
from towr.domain.pc_magic_models import PcMiscastRollProof,PcMagicCleanupProof
from towr.domain.pc_magic_actor_models import actor_magic_state
from towr.domain.pc_melee_result_models import PcMeleeStep,initial_pc_melee_state
from towr.engine.pc_melee_runner import run_pc_melee_scenario,apply_pc_melee_step


def free_dispeller():
    return AcquiredTalent(TalentId.DISPELLER,(TalentAcquisition(
        TalentAcquisitionPhase.CREATION,TalentFunding.FREE),))


def counter_scene(*,level=4,enemies=2):
    source=magic_scenario(reason=3,willpower=5,level=level,enemies=enemies)
    reactor=replace(mage(),wizard=None,talents=(free_dispeller(),),willpower=6)
    return replace(source,enemies=tuple(reactor.participant(enemy.state.actor_id) for enemy in source.enemies))


class CountercastingNativeTests(TestCase):
    def setUp(self):
        for name in ('PC_EXECUTABLE_TALENTS','NPC_EXECUTABLE_TALENTS'):
            self.enterContext(patch.object(admission,name,getattr(admission,name)|{TalentId.DISPELLER}))

    def execute(self,source,prefix):
        result=run_pc_melee_scenario(source,PrefixDice(prefix))
        self.assertIsNone(result.unsupported)
        state=initial_pc_melee_state(source)
        for step in result.steps: state=apply_pc_melee_step(state,step)
        self.assertEqual(state,result.state)
        return result

    def test_reactor_miscast_finishes_before_next_reactor_and_keeps_original_receipt(self):
        result=self.execute(counter_scene(),(1,1,1,9,10,10,1,1,10,10))
        reactions=[s for s in result.steps if type(s.proof) is PcCountercastingProof]
        self.assertEqual([s.proof.actor_id for s in reactions],['minion1','minion2'])
        first,second=reactions
        self.assertEqual(first.proof.result.source.wizard_level,0)
        self.assertIsNotNone(first.proof.result.roll_request)
        self.assertIsNotNone(second.proof.comparison.source.reactions[0].willpower.roll_request)
        cleanup=next(s for s in result.steps if type(s.proof) is PcMagicCleanupProof
            and s.proof.source_id==first.proof.request.id)
        self.assertLess(result.steps.index(first),result.steps.index(cleanup))
        self.assertLess(result.steps.index(cleanup),result.steps.index(second))
        self.assertEqual(actor_magic_state(second.source,'minion1').miscast_dice,0)
        commit=next(s for s in result.steps if type(s.proof) is PcCastingCommitProof)
        self.assertEqual(commit.proof.casting.execution.casting.latest_roll_successes,3)
        self.assertEqual(second.proof.comparison.contribution,2)
        self.assertEqual(commit.proof.casting.targets.targets[0].potency.effective_potency,3)
        self.assertEqual(first.state.round_state,first.source.round_state)
        with self.assertRaises(ValueError): build_pc_casting_commit(first.state)
        with self.assertRaises(ValueError): PcMeleeStep(first.state,second.proof)

    def test_both_overflows_dispatch_caster_then_reactor_without_second_countercaster(self):
        result=self.execute(counter_scene(level=1),(9,9,9,9,9,1,1,1,1,1,1,1))
        reactions=[s for s in result.steps if type(s.proof) is PcCountercastingProof]
        self.assertEqual(len(reactions),1)
        rolls=[s for s in result.steps if type(s.proof) is PcMiscastRollProof]
        self.assertEqual([s.proof.actor_id for s in rolls],['pc1','minion1'])
        self.assertEqual([s.proof.request.pool_dice_count for s in rolls],[4,2])
        commit=next(s for s in result.steps if type(s.proof) is PcCastingCommitProof)
        self.assertLess(result.steps.index(commit),result.steps.index(rolls[0]))
        self.assertEqual(actor_magic_state(result.state,'pc1').miscast_dice,0)
        self.assertEqual(actor_magic_state(result.state,'minion1').miscast_dice,0)

    def test_typed_comparison_or_request_cannot_replace_the_actual_source(self):
        result=self.execute(counter_scene(enemies=1),(1,1,1,1,10,10))
        reaction=next(s for s in result.steps if type(s.proof) is PcCountercastingProof)
        with self.assertRaises(ValueError): PcMeleeStep(reaction.state,reaction.proof)
        forged=deepcopy(reaction.proof)
        object.__setattr__(forged.comparison,'contribution',True)
        with self.assertRaises((TypeError,ValueError)): PcMeleeStep(reaction.source,forged)
        forged=replace(reaction.proof,request=replace(reaction.proof.request,actor_id='pc1'))
        with self.assertRaises(ValueError): PcMeleeStep(reaction.source,forged)

    def test_actual_talent_ownership_is_required(self):
        source=magic_scenario(reason=3,willpower=5,level=4,enemies=1)
        result=self.execute(replace(source,enemies=(mage().participant('minion1'),)),(1,1,1))
        self.assertFalse(any(type(s.proof) is PcCountercastingProof for s in result.steps))

    def test_outsider_reaction_interrupts_a_duel_even_when_no_spell_is_released(self):
        from towr.domain.pc_single_combat_models import PcSingleCombatPair,single_combat_active
        source=counter_scene()
        first=replace(source.enemies[0].definition.generated_components,talents=())
        source=replace(source,enemies=(first.participant('minion1'),source.enemies[1]),
            single_combat_pairs=(PcSingleCombatPair('pc1','minion1'),))
        self.assertTrue(single_combat_active(initial_pc_melee_state(source),'pc1','minion1'))
        result=self.execute(source,(1,)*6)
        reaction=next(s for s in result.steps if type(s.proof) is PcCountercastingProof)
        self.assertEqual(reaction.proof.actor_id,'minion2')
        self.assertFalse(single_combat_active(reaction.state,'pc1','minion1'))
        commit=next(s for s in result.steps if type(s.proof) is PcCastingCommitProof)
        self.assertIsNone(commit.proof.casting.targets)

    def test_non_wizard_reaction_observations_have_no_casting_budget(self):
        from towr.simulation.pc_melee_models import PcMagicCount,validate_magic_counts
        source=counter_scene(enemies=1)
        counts=(PcMagicCount('pc1',0,0,0,0),PcMagicCount('minion1',0,0,1,0))
        def validate(rows):
            return validate_magic_counts(rows,source,trials=1,actions=1,started_rounds=1,unsupported_trials=0)
        validate(counts)
        with self.assertRaises(ValueError): validate((counts[0],replace(counts[1],miscasts=2)))
        with self.assertRaises(ValueError): validate((counts[0],replace(counts[1],casting_actions=1)))

    def test_allied_npc_caster_and_enemy_reactor_keep_both_magic_banks(self):
        from tests.integration.test_c26_npc_magic_native import scene
        source=scene(ally=True)
        reactor=replace(mage(),wizard=None,talents=(free_dispeller(),),willpower=6)
        source=replace(source,enemies=(reactor.participant('minion1'),))
        result=self.execute(source,(1,)*40)
        reaction,=(s for s in result.steps if type(s.proof) is PcCountercastingProof)
        self.assertEqual(reaction.proof.actor_id,'minion1')
        self.assertEqual(reaction.proof.comparison.source.casting_source.caster_id,'ally:mage')
        self.assertGreater(actor_magic_state(reaction.state,'ally:mage').casting_successes,0)
        self.assertEqual(actor_magic_state(reaction.state,'ally:mage'),reaction.proof.comparison.state)
        self.assertEqual(actor_magic_state(reaction.state,'minion1'),reaction.proof.result.state)
        self.assertEqual(actor_magic_state(result.state,'ally:mage').miscast_dice,0)
        self.assertEqual(actor_magic_state(result.state,'minion1').miscast_dice,0)
        self.assertIsNone(reaction.proof.fate_decline)
        self.assertIsNone(reaction.proof.glorious)

    def test_pc_reaction_fate_is_paid_once_outside_its_turn(self):
        from tests.integration.test_c26_npc_magic_native import scene
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        from towr.domain.test_models import Skill
        source=scene()
        pc=replace(source.party[0],talents=(free_dispeller(),),
            pc=replace(source.party[0].pc,reason=2,willpower=7),
            fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),minimum_remaining_spends=0,maximum_initial_successes=0))
        # PC Melee6d/Protection1d, NPC Casting3d, reaction2d+rereoll2d.
        result=self.execute(replace(source,party=(pc,)),(*((10,)*7),1,1,1,10,10,1,1))
        reaction,=(s for s in result.steps if type(s.proof) is PcCountercastingProof)
        self.assertEqual(reaction.proof.actor_id,'pc1')
        self.assertIsNotNone(reaction.proof.glorious)
        self.assertEqual(reaction.proof.result.test.trace.final_values,(1,1))
        self.assertEqual(reaction.state.participant('pc1').fate,reaction.proof.glorious.state)
        self.assertEqual(reaction.source.round_state,reaction.state.round_state)
        commit=next(s for s in result.steps if type(s.proof) is PcCastingCommitProof)
        self.assertEqual(commit.state.participant('pc1').fate,reaction.state.participant('pc1').fate)

    def test_once_per_round_covers_different_actual_casters(self):
        source=magic_scenario(reason=3,willpower=5,level=4,enemies=1,pc_count=2)
        first,second=source.party
        second=replace(second,pc=replace(second.pc,reason=3,willpower=5,weapon_skill=1,melee=1),
            talents=first.talents,wizard=first.wizard)
        reactor=replace(mage(),wizard=None,talents=(free_dispeller(),),willpower=6)
        result=self.execute(replace(source,party=(first,second),enemies=(reactor.participant('minion1'),)),(1,)*9)
        starts=[s for s in result.steps if type(s.proof) is PcCastingTestProof]
        self.assertEqual([s.proof.actor_id for s in starts],['pc1','pc2'])
        reactions=[s for s in result.steps if type(s.proof) is PcCountercastingProof]
        self.assertEqual(len(reactions),1)
        self.assertIsNone(next_pc_countercasting_request(starts[1].state))

    def test_dead_reactor_still_finishes_its_already_triggered_miscast_before_terminal(self):
        source=counter_scene(level=1,enemies=1)
        first=replace(source.party[0],pc=replace(source.party[0].pc,reason=5))
        # Two successes + three nines: actual desperate spell, then caster's
        # 3+1 dice give Ear Damage36. That defeats the profile reactor before
        # its previously triggered three-nine Miscast may be rolled/cleared.
        result=self.execute(replace(source,party=(first,)),
            (1,1,9,9,9,9,9,9,9,9,9,9,1,1,1))
        rolls=[s for s in result.steps if type(s.proof) is PcMiscastRollProof]
        self.assertEqual([s.proof.actor_id for s in rolls],['pc1','minion1'])
        self.assertEqual(rolls[0].proof.result.total,36)
        self.assertTrue(rolls[1].source.enemy('minion1').state.injury.defeated)
        self.assertEqual(rolls[1].proof.request.pool_dice_count,3)
        self.assertEqual(actor_magic_state(result.state,'minion1').miscast_dice,0)
        self.assertIsNone(result.state.magic_pending)
        self.assertFalse(result.state.live_enemies)

    def test_next_reactor_uses_and_consumes_real_miscast_test_penalty(self):
        from towr.domain.pc_magic_models import PcMagicTaskKind
        source=counter_scene()
        second=replace(mage(),wizard=None,talents=(free_dispeller(),),willpower=7)
        source=replace(source,enemies=(source.enemies[0],second.participant('minion2')))
        # First reactor's actual two-nine Miscast totals13: Hideous Stench.
        # The next actor then has two actual dice, rather than its original3.
        result=self.execute(source,(1,1,1,9,9,10,6,7,1,1))
        second=next(s for s in result.steps if type(s.proof) is PcCountercastingProof
            and s.proof.actor_id=='minion2')
        self.assertEqual(second.proof.result.test.trace.initial_values,(1,1))
        penalties=lambda state,target:tuple(m for m in state.magic_modifiers
            if m.kind is PcMagicTaskKind.NEXT_TEST_PENALTY and m.target_id==target)
        self.assertEqual(len(penalties(second.source,'minion2')),1)
        self.assertFalse(penalties(second.state,'minion2'))
        self.assertEqual(penalties(second.source,'pc1'),penalties(second.state,'pc1'))


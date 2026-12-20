"""Feared Foe Illusion through actual Miscast, perception and battle expiry."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import scenario as bilocation_scenario
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.perception_sources import PerceptionCost, PerceptionKind, perception_source
from tests.support.talent_sources import free_talent
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import ResilienceProfile
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
from towr.domain.pc_feared_foe_models import PcFearedFoe, observed_feared_foe, pc_feared_foe
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcMeleeOutcome
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
from towr.domain.pc_perception_models import PcPerceptionProof
from towr.domain.pc_scene_feature_models import PcVisibilityFact
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


KIND = PcMagicTaskKind.FEARED_FOE_ILLUSION
FOE = 'fear:red-knight'


def observation_scene(*, informed=False, blocked=False, declared=True):
    source = magic_scenario(reason=3,willpower=10,enemies=1,pc_count=2,spells=(PcSpellId.LIGHTNING_BLAST,))
    caster,observer = source.party
    observer = replace(observer,pc=replace(observer.pc,initiative=2,awareness=5),
        talents=(free_talent(TalentId.KEEN_EYED),),
        perception=perception_source('pc1',kind=PerceptionKind.LIP_READING,cost=PerceptionCost.INCIDENTAL,
            opposed=False,test_required=False))
    fact = PcFearedFoe('pc1',FOE,'gm:appearance',('pc2',) if informed else ())
    return replace(source,party=(caster,observer),facts=replace(source.facts,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,feared_foes=(fact,) if declared else (),
            visibility=(PcVisibilityFact('pc2','pc1',False),) if blocked else ()))


class FearedFoeTests(PcPreparedAssertions, TestCase):
    def test_actual_observation_retains_the_appearance_by_observer(self):
        for informed,blocked in ((False,False),(True,False),(False,True)):
            with self.subTest(informed=informed,blocked=blocked):
                result = run_pc_melee_scenario(observation_scene(informed=informed,blocked=blocked),
                    BattleDice((7,7,7,8)))
                step, = effects(result,KIND)
                self.assertEqual(step.source.party,step.state.party)
                self.assertEqual(step.source.enemies,step.state.enemies)
                self.assertEqual(step.source.battlefield,step.state.battlefield)
                self.assertIsNone(observed_feared_foe(step.state,'pc1','pc1'))
                apparent = None if informed or blocked else FOE
                self.assertEqual(observed_feared_foe(step.state,'pc2','pc1'),apparent)
                observers = tuple(row for row in result.steps if type(row.proof) is PcPerceptionProof)
                if blocked:
                    self.assertEqual(observers,())
                else:
                    observed, = observers
                    self.assertEqual(observed.proof.apparent_foe_reference_id,apparent)
                    with self.assertRaises(ValueError):
                        complete_pc_melee_step(observed.source,
                            replace(observed.proof,apparent_foe_reference_id='other:appearance'))

    def test_missing_gm_appearance_leaves_a_receipt_without_an_apparent_foe(self):
        result = run_pc_melee_scenario(observation_scene(declared=False),BattleDice((7,7,8,8)))
        effect, = effects(result,KIND)
        self.assertIsNone(effect.proof.result)
        self.assertIsNone(pc_feared_foe(effect.state,'pc1'))
        self.assertEqual(result.state.party[0].magic.miscast_dice,0)
        self.assertIsNone(result.unsupported)

    def test_battle_end_expires_the_actual_appearance_but_round_limit_does_not(self):
        source = observation_scene()
        limited = run_pc_melee_scenario(source,BattleDice((7,7,7,8)))
        self.assertIs(limited.outcome,PcMeleeOutcome.ROUND_LIMIT)
        self.assertIsNotNone(pc_feared_foe(limited.state,'pc1'))
        enemy, = source.enemies
        resilience = ResilienceProfile(20)
        enemy = replace(enemy,definition=replace(enemy.definition,resilience=resilience),
            state=replace(enemy.state,current_resilience=resilience))
        source = replace(source,enemies=(enemy,),max_rounds=3)
        result = run_pc_melee_scenario(source,PrefixDice([9,9,9,7,7,7,8]+[1]*20))
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        appearance, = effects(result,KIND)
        ending, = (step for step in result.steps if type(step.proof) is PcOngoingBattleEndProof)
        self.assertEqual(ending.proof.feared_foe_task_ids,(appearance.proof.task.id,))
        self.assertIsNotNone(pc_feared_foe(ending.source,'pc1'))
        self.assertIsNone(pc_feared_foe(result.state,'pc1'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(ending.source,replace(ending.proof,feared_foe_task_ids=()))

    def test_bilocation_shows_each_body_and_keeps_only_the_surviving_effect(self):
        source = bilocation_scenario(Range.CLOSE,reason=7)
        source = replace(source,battlefield=replace(source.battlefield,
            feared_foes=(PcFearedFoe('pc1',FOE,'gm:fear'),)))
        dice = [1]*5+[9,9]+[10,10,9]
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first,second = effects(result,KIND)
        for placement,body in bilocation_targets_by_placement(first.state).items():
            self.assertEqual(pc_feared_foe(first.state,placement) is not None,body==first.proof.task.bilocation_target)
        for placement in bilocation_targets_by_placement(second.state):
            self.assertEqual(observed_feared_foe(second.state,'minion1',placement),FOE)
        self.assertIsNotNone(pc_feared_foe(result.state,'pc1'))
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_both_json1_families_require_confirmed_actor_ids(self):
        declaration = dict(caster_id='pc',feared_foe_reference_id=FOE,gm_confirmation_id='gm:fear',
            informed_observer_ids=['generated-npc:1'])
        request = command_for(PcSpellId.LIGHTNING_BLAST,count=1,initial_range='close',feared_foes=[declaration])
        source = scenario_for(request)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        with self.assertRaisesRegex(ValueError,'present in every admitted scene'):
            command_for(PcSpellId.LIGHTNING_BLAST,count=1,initial_range='close',
                feared_foes=[dict(declaration,informed_observer_ids=['generated-npc:2'])])

    def test_hostile_generated_wizard_uses_the_same_appearance(self):
        source = scene()
        member, = source.party
        enemy = mage(champion=True)
        talent, = enemy.talents
        enemy = replace(enemy,reason=3,willpower=10,wizard=replace(enemy.wizard,wizard_level=1),
            talents=(replace(talent,acquisitions=talent.acquisitions[:1]),))
        declaration = PcFearedFoe('minion1',FOE,'gm:fear')
        source = replace(source,party=(replace(member,wizard=None,talents=()),),
            enemies=(enemy.participant('minion1'),),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,feared_foes=(declaration,)))
        step, = effects(run_pc_melee_scenario(source,BattleDice((7,7,7,8))),KIND)
        self.assertEqual(step.proof.result.declaration,declaration)
        self.assertEqual(observed_feared_foe(step.state,'pc1','minion1'),FOE)
        self.assertEqual(step.state.enemies,step.source.enemies)

    def test_seeded_process_execution_preserves_the_miscast(self):
        document = native_document(observation_scene())
        document['simulation']['master_seed'] = '6665'
        request = parse_pc_melee_simulation_request(json.dumps(document)).request
        result = run_pc_melee_scenario(request.scenario,Random(request.seed_for(0)))
        self.assertTrue(effects(result,KIND))
        sequential = run_pc_melee_simulation(request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))

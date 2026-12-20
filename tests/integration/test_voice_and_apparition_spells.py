"""Thrown speech and a delusion through the actual combat clock and journals."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.condition_models import Condition
from towr.domain.pc_apparition_models import (
    APPARITION, APPARITION_RULE_ID, PcApparition, PcApparitionHelp, ApparitionReaction,
    PcApparitionDiscovery, PcApparitionReassurance, REASSURE, active_apparitions,
)
from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_throw_voice_models import throw_voice_plan
from towr.domain.test_models import QualityModifier, TestQuality
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


VOICE = PcSpellId.THROW_VOICE
ENEMY = 'generated-npc:1'
APPARITION_FACT = dict(caster_id='pc',target_id=ENEMY,reaction='continue',gm_confirmation_id='gm:apparition')
VOICE_FACT = dict(caster_id='pc',zone=3,words='Who goes there?',apparent_voice='watchman',
    listener_ids=[ENEMY],gm_confirmation_id='gm:voice')


def steps(battle,proof_type):
    return [step for step in battle.steps if type(step.proof) is proof_type]


def effect(battle,kind):
    step, = [step for step in steps(battle,PcMagicEffectProof) if step.proof.task.kind is kind]
    return step


class VoiceAndApparitionTests(PcPreparedAssertions, TestCase):
    def test_voice_potency_extends_range_and_the_actual_origin_controls_hearing(self):
        source = scenario_for(command_for(VOICE,count=1,initial_range='close',throw_voices=[VOICE_FACT]))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        state = tactical_snapshot(restored,'pc')
        self.assertIsNone(throw_voice_plan(state,'pc',None,1).spell)
        self.assertIs(throw_voice_plan(state,'pc',None,2).spell,VOICE)
        for blockers,heard_by in (((),(ENEMY,)),((('zone:3','zone:0'),),())):
            with self.subTest(blockers=blockers):
                source = replace(restored,music_acoustics=BattlefieldMusicAcoustics(True,blockers))
                battle = run_pc_melee_scenario(source,Constant(1))
                delivery = effect(battle,PcMagicTaskKind.THROW_VOICE)
                self.assertEqual(delivery.proof.result.heard_by,heard_by)
                self.assertEqual(delivery.proof.result.source_zone_id,'arena:zone:3')
                self.assertEqual(delivery.state.party,delivery.source.party)
                self.assertEqual(delivery.state.enemies,delivery.source.enemies)
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(delivery.source,replace(delivery.proof,
                        result=replace(delivery.proof.result,source_zone_id='arena:zone:0')))
        self.assert_same(restored,factory=lambda seed:Constant(1))

    def test_npc_cast_creates_a_fatal_imagined_wound_and_no_physical_damage(self):
        source = scenario_for(command_for(VOICE,count=1,initial_range='close'))
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,willpower=5),talent_facts=None)
        enemy = mage(champion=True)
        enemy = replace(enemy,reason=3,willpower=10,
            wizard=replace(enemy.wizard,lores=('illusion',),memorised_spells=(APPARITION,)))
        scene = replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,
            apparitions=(PcApparition(ENEMY,'pc',ApparitionReaction.CONTINUE,'gm:vision'),))
        source = replace(source,battlefield=scene,facts=replace(source.facts,no_ambush=False),
            enemies=(enemy.participant(ENEMY),),party=(caster,))
        battle = run_pc_melee_scenario(source,PrefixDice((1,1,1,10,10,10)))
        appearance = effect(battle,PcMagicTaskKind.APPARITION)
        imagined = appearance.proof.result.imagined_wound
        self.assertEqual(imagined.values,(10,10,10))
        self.assertTrue(imagined.entry.lethal)
        self.assertEqual(appearance.state.party,appearance.source.party)
        recovery, = steps(battle,PcApparitionDiscovery)
        self.assertEqual(recovery.proof.actor_id,'pc')
        self.assertIn(QualityModifier(APPARITION_RULE_ID,TestQuality.GLORIOUS),recovery.proof.test.quality_modifiers)
        self.assertFalse(recovery.proof.ended)
        self.assertTrue(active_apparitions(battle.state,'pc'))
        self.assert_same(source,factory=lambda seed:PrefixDice((1,1,1,10,10,10)))

    def test_npc_falls_or_flees_and_resists_without_pc_fate(self):
        for reaction in ('fall','flee'):
            with self.subTest(reaction=reaction):
                source = scenario_for(command_for(APPARITION,count=1,initial_range='close',
                    apparitions=[dict(APPARITION_FACT,reaction=reaction)]))
                npc = replace(source.enemies[0].definition.generated_components,reason=4,willpower=5,talents=(),talent_facts=None)
                source = replace(source,enemies=(npc.participant(ENEMY),))
                battle = run_pc_melee_scenario(source,Constant(1))
                appearance = effect(battle,PcMagicTaskKind.APPARITION)
                self.assertIsNone(appearance.proof.result.imagined_wound)
                observed = effect(battle,PcMagicTaskKind.SPELL_CONDITION) if reaction == 'fall' else appearance
                injury = observed.state.enemy(ENEMY).state.injury
                self.assertEqual(injury.wounds,appearance.source.enemy(ENEMY).state.injury.wounds)
                self.assertEqual(injury.conditions.has(Condition.PRONE),reaction == 'fall')
                self.assertFalse(injury.conditions.has(Condition.BROKEN))
                moves = steps(battle,PcBrokenMoveProof)
                self.assertEqual(len(moves),int(reaction == 'flee'))
                check, = steps(battle,PcApparitionDiscovery)
                self.assertTrue(check.proof.ended)
                self.assertIsNone(check.proof.glorious)
                self.assertFalse(active_apparitions(check.state,ENEMY))

    def test_close_heard_leadership_spends_the_ally_action_and_meets_potency(self):
        ally = 'ally:1'
        source = scenario_for(command_for(APPARITION,count=1,allies=1,initial_range='close',
            apparitions=[dict(APPARITION_FACT,target_id='pc')]))
        caster,helper = source.party
        caster = replace(caster,pc=replace(caster.pc,willpower=5),talent_facts=None)
        helper = replace(helper,pc=replace(helper.pc,fellowship=4,leadership=5),talent_facts=None)
        scene = replace(source.battlefield,apparition_help=(PcApparitionHelp(ally,'pc',1,'gm:encouragement'),))
        source = replace(source,party=(caster,helper),battlefield=scene)
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        for audible in (True,False):
            with self.subTest(audible=audible):
                battle = run_pc_melee_scenario(replace(source,music_acoustics=BattlefieldMusicAcoustics(audible)),
                    PrefixDice((1,1,1,10,10,10,10,10,10,10,10,10,1,1,1,1)))
                checks = steps(battle,PcApparitionReassurance)
                self.assertEqual(len(checks),int(audible))
                if audible:
                    check, = checks
                    self.assertTrue(check.proof.ended)
                    self.assertEqual(check.proof.execution.slot.declaration,REASSURE)
                    self.assertFalse(active_apparitions(check.state,'pc'))
                    with self.assertRaises(ValueError):
                        complete_pc_melee_step(check.source,replace(check.proof,potency=check.proof.potency+1))

    def test_dispel_ends_an_active_apparition(self):
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_formal_spell_scene_models import PcRuntimeDispelAccess
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        source = scenario_for(command_for(APPARITION,count=1,initial_range='close',apparitions=[APPARITION_FACT]))
        npc = mage(champion=True)
        npc = replace(npc,reason=6,willpower=8,wizard=replace(npc.wizard,memorised_spells=()),
            talents=(*npc.talents,free_dispeller()))
        access = PcRuntimeDispelAccess('pc',APPARITION,(ENEMY,),'gm:dispel')
        source = replace(source,enemies=(npc.participant(ENEMY),),
            battlefield=replace(source.battlefield,runtime_dispel_access=(access,)))
        battle = run_pc_melee_scenario(source,PrefixDice((1,)*3+(10,)*6+(1,)*30))
        dispel, = steps(battle,PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(active_apparitions(dispel.source,ENEMY))
        self.assertFalse(active_apparitions(dispel.state,ENEMY))
        self.assertFalse(steps(battle,PcApparitionDiscovery))

    def test_apparition_discovery_is_admitted_by_the_faith_journal(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof

        source = scenario_for(command_for(APPARITION,count=1,initial_range='close',apparitions=[APPARITION_FACT]))
        ailment = FaithAilment('sickness','gm:sickness',FaithAilmentKind.DISEASE)
        context = FaithSceneContext('gm:scene',(),(),ailments=(FaithAilmentState(ENEMY,(ailment,)),))
        battle = run_pc_melee_scenario(replace(source,battlefield=replace(source.battlefield,faith_context=context)),
            Constant(1))
        check, = [step for step in battle.steps if type(pc_melee_proof_event(step.proof)) is PcApparitionDiscovery]
        self.assertIs(type(check.proof),PcFaithCombatProof)
        self.assertIn(pc_melee_proof_event(check.proof),check.state.history)

    def test_dynamic_search_replay_preserves_the_voice_source_in_process(self):
        from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result, execute_dynamic_encounter
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(VOICE,count=1,initial_range='close',throw_voices=[VOICE_FACT])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.throw_voices,command.request.battlefield.throw_voices)
        self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))

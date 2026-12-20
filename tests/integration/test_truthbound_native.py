"""Truthbound alters declared speech through real native Miscast and actions."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_corpse_spells import corpse
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.integration.test_voice_and_apparition_spells import VOICE, VOICE_FACT
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary, FaithHealingMoment
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.pc_arcane_observation_models import ArcaneObservationKind, PcArcaneObservation, PcSpite, SpiteBargain
from towr.domain.pc_investigation_models import PcInvestigationProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof, pc_prayer_current_period
from towr.domain.pc_truthbound_models import PcSpeechIntent, allowed_spoken_words, pc_truthbound
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


KIND = PcMagicTaskKind.TRUTHBOUND
SEANCE = PcSpellId.SEANCE_OF_THE_STOLEN_VOICE


class TruthboundTests(PcPreparedAssertions, TestCase):
    def test_false_spoken_bargain_is_skipped_or_delivers_the_declared_replacement(self):
        source = scene()
        member, = source.party
        member = replace(member,talents=(*member.talents,paid_talent(TalentId.SPITESEER)),
            pc=replace(member.pc,fellowship=3,charm=5),talent_facts=TalentOwnerFacts(origin=TalentOrigin.WOOD_ELF),
            wizard=replace(member.wizard,origin='wood_elf'))
        for replacement in (None,'The house is in danger.'):
            with self.subTest(replacement=replacement):
                intent = PcSpeechIntent('gm:belief',False,replacement)
                bargain = SpiteBargain('The house has burned.','a coin','find the key',True,speech_intent=intent)
                offer = PcArcaneObservation('bargain','pc1',2,ArcaneObservationKind.BARGAIN,'spirit',
                    'gm:bargain',Skill.CHARM,bargain)
                battlefield = replace(source.battlefield,spites=(PcSpite('spirit',0),),arcane_observations=(offer,))
                scenario = replace(source,max_rounds=2,party=(member,),battlefield=battlefield)
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(scenario))).request.scenario
                self.assertEqual(restored,scenario)
                battle = run_pc_melee_scenario(restored,BattleDice((6,6,6,7),follow_up=1))
                self.assertTrue(pc_truthbound(battle.state,'pc1'))
                speeches = tuple(step for step in battle.steps if type(step.proof) is PcInvestigationProof
                    and step.proof.opportunity.kind is ArcaneObservationKind.BARGAIN)
                if replacement is None:
                    self.assertEqual(speeches,())
                else:
                    accepted, = speeches
                    self.assertEqual(accepted.proof.spoken_reason,replacement)
                    self.assertEqual(accepted.proof.secured_help,'find the key')
                    with self.assertRaises(ValueError):
                        complete_pc_melee_step(accepted.source,replace(accepted.proof,spoken_reason=bargain.reason))

    def test_seance_keeps_only_spoken_questions_and_their_own_answers(self):
        corpses = [corpse('body')]
        base = scenario_for(command_for(SEANCE,count=1,allies=1,initial_range='close',necromancy_corpses=corpses))
        item = initial_pc_melee_state(base).party[0].weapon_inventory.items[0].id
        offer = dict(id='seance',caster_id='pc',corpse_id='body',spirit_name='Farmer',item_id=item,
            familiarity_confirmation_id='gm:name',recently_departed_confirmation_id='gm:recent',
            valued_item_confirmation_id='gm:keepsake',gm_confirmation_id='gm:seance',theft_at_question=1,
            questions=[
                dict(speaker_id='ally:1',question='I found your key. Where is the lock?',answer='In the well.',
                    speech_intent=dict(believes_true=False,gm_confirmation_id='gm:false-first')),
                dict(speaker_id='ally:1',question='I own the land. Who saw you?',answer='An old answer.',
                    speech_intent=dict(believes_true=False,gm_confirmation_id='gm:false-second',
                        truthful_replacement='Who witnessed the theft?'),replacement_answer='A guard.'),
                dict(speaker_id='ally:1',question='What did he see?',answer='The cart.'),
            ])
        source = scenario_for(command_for(SEANCE,count=1,allies=1,initial_range='close',
            necromancy_corpses=corpses,seances=[offer]))
        caster,ally = source.party
        wizard = magic_scenario(spells=(PcSpellId.LIGHTNING_BLAST,)).party[0]
        caster = replace(caster,pc=replace(caster.pc,reason=6),talent_facts=None)
        ally = replace(ally,wizard=wizard.wizard,talents=wizard.talents,
            pc=replace(ally.pc,reason=3,willpower=10),talent_facts=None)
        enemy, = source.enemies
        enemy = replace(enemy.definition.generated_components,toughness=10,agility=3,athletics=5).participant(enemy.state.actor_id)
        source = replace(source,party=(caster,ally),enemies=(enemy,),
            pc_activation_order=('ally:1','pc'),player_side_activation_order=('ally:1','pc'))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        dice = [9,9,9,6,6,6,7]+[1]*18
        result = run_pc_melee_scenario(restored,PrefixDice(dice))
        miscast, = effects(result,KIND)
        self.assertTrue(pc_truthbound(miscast.state,'ally:1'))
        self.assertFalse(pc_truthbound(miscast.state,'pc'))
        dialogue, = effects(result,PcMagicTaskKind.SEANCE)
        self.assertEqual(tuple((q.question,q.answer) for q in dialogue.proof.result.questions),
            (('Who witnessed the theft?','A guard.'),('What did he see?','The cart.')))
        self.assertFalse(dialogue.proof.result.voice_stolen)
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_thought_speech_can_still_be_delivered_by_throw_voice(self):
        source = scenario_for(command_for(VOICE,count=1,initial_range='close',
            throw_voices=[dict(VOICE_FACT,zone=1)]))
        member, = source.party
        talent, = member.talents
        member = replace(member,wizard=replace(member.wizard,wizard_level=1),
            talents=(replace(talent,acquisitions=talent.acquisitions[:1]),),
            talent_facts=None,pc=replace(member.pc,reason=3,willpower=10))
        source = replace(source,party=(member,),max_rounds=2)
        result = run_pc_melee_scenario(source,PrefixDice([9,9,9,6,6,6,7,10,10]+[1]*12))
        miscast, = effects(result,KIND)
        self.assertTrue(pc_truthbound(miscast.state,'pc'))
        first,second = effects(result,PcMagicTaskKind.THROW_VOICE)
        self.assertFalse(pc_truthbound(first.source,'pc'))
        self.assertTrue(pc_truthbound(second.source,'pc'))
        self.assertEqual(second.proof.result.fact.words,VOICE_FACT['words'])
        self.assertEqual(second.proof.result.heard_by,tuple(VOICE_FACT['listener_ids']))

    def test_hostile_generated_wizard_uses_the_same_speech_limit(self):
        source = scene()
        member, = source.party
        enemy = mage(champion=True)
        talent, = enemy.talents
        enemy = replace(enemy,reason=3,willpower=10,wizard=replace(enemy.wizard,wizard_level=1),
            talents=(replace(talent,acquisitions=talent.acquisitions[:1]),))
        source = replace(source,party=(replace(member,wizard=None,talents=()),),
            enemies=(enemy.participant('minion1'),),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        step, = effects(run_pc_melee_scenario(source,BattleDice((6,6,6,7))),KIND)
        intent = PcSpeechIntent('gm:falsehood',False)
        self.assertIsNone(allowed_spoken_words(step.state,'minion1','I own the land.',intent))
        self.assertEqual(allowed_spoken_words(step.state,'pc1','I own the land.',intent),'I own the land.')

    def test_only_confirmed_downtime_ends_the_restriction(self):
        source = scene()
        scene_context = FaithSceneContext('gm:scene',(),())
        source = replace(source,battlefield=replace(source.battlefield,faith_context=scene_context))
        active = run_pc_melee_scenario(source,BattleDice((6,6,7,7))).state
        intent = PcSpeechIntent('gm:falsehood',False)
        self.assertTrue(pc_truthbound(active,'pc1'))
        self.assertEqual(allowed_spoken_words(active,'pc1','Guard the door.',None),'Guard the door.')
        self.assertIsNone(allowed_spoken_words(active,'pc1','I own the land.',intent))
        for moment in (FaithHealingMoment.NIGHT,FaithHealingMoment.DOWNTIME):
            boundary = FaithHealingBoundary(f'period:{moment.value}','gm:period',
                pc_prayer_current_period(active),f'after:{moment.value}',moment)
            active = complete_pc_melee_step(active,
                PcFaithHealingBoundaryProof(active,boundary,scene_context.gm_confirmation_id)).state
            expected = None if moment is FaithHealingMoment.NIGHT else 'I own the land.'
            self.assertEqual(allowed_spoken_words(active,'pc1','I own the land.',intent),expected)

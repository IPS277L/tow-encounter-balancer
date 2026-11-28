"""Native PG159 Ear Damage registers the real NPC Champion's daily Wound."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_c26_npc_magic_native import scene
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import CharacterWoundType,WoundEntryId
from towr.domain.magic_models import MiscastTableEntryId
from towr.domain.pc_magic_actor_models import actor_magic_state
from towr.domain.pc_magic_models import PcMagicEffectProof,PcMiscastRollProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_npc_champion_models import npc_champion_body,validate_npc_champions
from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleCompletionResult
from towr.engine.pc_melee_runner import run_pc_melee_scenario,apply_pc_melee_step


class ChampionMagicEarNativeTests(TestCase):
    def test_actual_35_and_36_register_champion_daily_once_and_replay(self):
        source=scene(champion=True)
        npc=replace(source.enemies[0].definition.generated_components,reason=4)
        source=replace(source,enemies=(npc.participant('minion1'),))
        for values in ((8,9,9,9),(9,9,9,9)):
            with self.subTest(total=sum(values)):
                # The healthy PC's real Attack/Protection precedes four actual
                # Casting nines and the four committed Miscast dice.
                # Each real Ears ringing consequence then requires its owner's
                # ten-die Endurance Test (PC first, NPC Champion second).
                rng=SequenceRandom((1,1,9,9,9,9,*values,*([1]*20)))
                result=run_pc_melee_scenario(source,rng)
                self.assertIsNone(result.unsupported)
                roll=next(step.proof for step in result.steps if type(step.proof) is PcMiscastRollProof)
                self.assertIs(roll.result.entry.id,MiscastTableEntryId.EAR_DAMAGE)
                proof=next(step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof
                    and step.proof.task.target_id=='minion1' and step.proof.task.kind is PcMagicTaskKind.FIXED_EARS)
                self.assertIs(type(proof.result),FixedCharacterWoundLifecycleCompletionResult)
                self.assertIs(proof.result.wound_result.subject_type,CharacterWoundType.CHAMPION)
                self.assertIs(proof.result.wound_result.entry.id,WoundEntryId.EARS_RINGING)
                body=npc_champion_body(result.state,'minion1')
                self.assertEqual(len(body.injury.wounds),1)
                self.assertEqual(len(body.daily_wounds.receipts),1)
                self.assertEqual(body.daily_wounds,proof.result.daily_wounds)
                self.assertEqual(proof.result.previous_daily_wounds,DailyWoundState(source.day_id,'minion1'))
                self.assertEqual(actor_magic_state(result.state,'minion1').miscast_dice,0)
                self.assertIsNone(getattr(proof,'fate_decline',None))
                current=initial_pc_melee_state(source)
                for step in result.steps:
                    current=apply_pc_melee_step(current,step)
                self.assertEqual(current,result.state)
                with self.assertRaises(StopIteration):rng.randint(1,10)
                # Cached evidence must not redirect this actual registration to
                # the other Character, even though that PC was also affected.
                tampered=deepcopy(result.state)
                altered=next(p.result for p in tampered.history if type(p) is PcMagicEffectProof
                    and p.task.target_id=='minion1' and type(p.result) is FixedCharacterWoundLifecycleCompletionResult)
                object.__setattr__(altered.source_request,'daily_wounds',DailyWoundState(source.day_id,'pc1'))
                with self.assertRaises((TypeError,ValueError)):
                    validate_npc_champions(tampered)

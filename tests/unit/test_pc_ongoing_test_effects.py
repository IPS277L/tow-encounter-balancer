"""Independent symptom sources reach the actual PC and NPC Test preparation."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description,profile_priest_scene
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind,FaithAilmentState,FaithAilmentPenalty
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import pc_prayer_test_request
from towr.domain.test_models import Skill


class PcOngoingTestEffectsTests(TestCase):
    def test_symptom_penalty_reaches_real_endurance_preparation_for_each_body_role(self):
        for role in ('pc','ally','enemy'):
            with self.subTest(role=role):
                scene=profile_priest_scene() if role=='ally' else description(PrayerId.BITTER_CARTHASIS)
                actor={'pc':'pc','ally':'ally','enemy':'minion1'}[role]
                if role=='pc':
                    member=scene.party[0]
                    scene=replace(scene,party=(replace(member,pc=replace(member.pc,reason=3,willpower=4)),))
                if role=='enemy':
                    from tests.unit.test_talent_actor_source import npc
                    scene=replace(scene,enemies=(replace(npc(),reason=3,willpower=4,endurance=4).participant(actor),))
                disease=FaithAilment('fever','gm:fever',FaithAilmentKind.DISEASE,
                    frozenset((Condition.DRAINED,)),(FaithAilmentPenalty(Skill.ENDURANCE,-2),))
                context=replace(scene.battlefield.faith_context,ailments=(FaithAilmentState(actor,(disease,)),))
                state=prepare_pc_melee_state(replace(scene,battlefield=replace(scene.battlefield,faith_context=context)))
                test=pc_prayer_test_request(state,actor,'actual:endurance',Skill.ENDURANCE).test
                actual=tuple(row for row in test.dice_modifiers if 'ailment:fever:' in row.rule_id)
                self.assertEqual(len(actual),1)
                self.assertEqual(actual[0].amount,-2)
                other=pc_prayer_test_request(state,actor,'actual:willpower',Skill.WILLPOWER).test
                self.assertFalse(any('ailment:fever:' in row.rule_id for row in other.dice_modifiers))

    def test_empty_scene_does_not_invent_test_sources(self):
        scene=description(PrayerId.BITTER_CARTHASIS)
        state=prepare_pc_melee_state(scene)
        test=pc_prayer_test_request(state,'pc','actual:endurance',Skill.ENDURANCE).test
        self.assertFalse(any('ailment:' in row.rule_id for row in test.dice_modifiers))

    def test_source_can_preview_initial_symptoms_but_ordinary_runner_cannot_skip_retention(self):
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        scene=description(PrayerId.BITTER_CARTHASIS)
        member=replace(scene.party[0],talents=(),faith=None,talent_facts=None)
        disease=FaithAilment('fever','gm:fever',FaithAilmentKind.DISEASE,frozenset((Condition.DRAINED,)))
        scene=replace(scene,party=(member,),battlefield=replace(scene.battlefield,
            faith_context=replace(scene.battlefield.faith_context,ailments=(FaithAilmentState('pc',(disease,)),))))
        self.assertTrue(prepare_pc_melee_state(scene).participant('pc').injury.conditions.has(Condition.DRAINED))
        with self.assertRaisesRegex(ValueError,'ordinary battle admission remains closed'):
            initial_pc_melee_state(scene)

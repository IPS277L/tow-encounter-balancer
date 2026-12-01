"""Native narrative knowledge from actual acquisitions and GM sources."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from towr.domain.faith_world_context_models import FaithWorldContext
from towr.domain.faith_world_favour_models import RhyaMealFact,RhyaWelcomeFact,ManannWaterFacts,WorldPenaltyFact,WorldPenaltyCause
from towr.domain.pc_faith_world_favour_models import pc_faith_world_favours,pc_faith_ignored_penalties
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.talent_models import DeityId


def state(deity,**facts):
    scene=source(held=True,deity=deity)
    world=FaithWorldContext(scene.battlefield.faith_context.gm_confirmation_id,('pc','minion1'),**facts)
    return prepare_pc_melee_state(replace(scene,battlefield=replace(scene.battlefield,
        faith_context=replace(scene.battlefield.faith_context,world=world))))


class PcFaithWorldFavourTests(TestCase):
    def test_native_rhya_knowledge_retains_actual_meal_and_home_without_creating_them(self):
        before=state(DeityId.RHYA,rhya_meals=(RhyaMealFact('gm:meal','pc','meal',True),),
            rhya_homes=(RhyaWelcomeFact('gm:home','pc','village','actual:home',('minion1',)),))
        result=pc_faith_world_favours(before,'pc')
        self.assertTrue(result.meals[0][1])
        self.assertEqual(result.homes[0][1],'actual:home')
        self.assertEqual(before.history,())
        self.assertIsNone(before.round_state.active_turn)
        self.assertEqual(pc_faith_world_favours(before,'minion1').meals,())
        self.assertEqual(pc_faith_world_favours(before,'minion1').homes,())

    def test_manann_rescue_is_a_permission_and_keeps_real_fishing_penalty_ids(self):
        before=state(DeityId.MANANN,manann_water=(ManannWaterFacts('gm:water','pc','sea',True,True,
            True,'actual:shore',True,('missing:rod',)),))
        result=pc_faith_world_favours(before,'pc')
        protection=result.water[0]
        self.assertTrue(protection.prevents_open_water_drowning)
        self.assertTrue(protection.prevents_seasickness)
        self.assertEqual(protection.eventual_rescue_destination_id,'actual:shore')
        self.assertEqual(result.ignored_penalty_ids,('missing:rod',))
        self.assertEqual(before.history,())
        self.assertNotEqual(before.battlefield.spatial.placement_for('pc').zone_id,'actual:shore')

    def test_exact_penalty_classification_does_not_grant_general_psychology_immunity(self):
        facts=(WorldPenaltyFact('gm:cold','pc','actual:cold',WorldPenaltyCause.COLD),
            WorldPenaltyFact('gm:death','pc','actual:death',WorldPenaltyCause.UNNERVED_BY_DEATH),
            WorldPenaltyFact('gm:other','pc','actual:other',WorldPenaltyCause.OTHER))
        self.assertEqual(pc_faith_ignored_penalties(state(DeityId.ULRIC,penalties=facts),'pc'),('actual:cold',))
        self.assertEqual(pc_faith_ignored_penalties(state(DeityId.MORR,penalties=facts),'pc'),('actual:death',))
        self.assertEqual(pc_faith_ignored_penalties(state(DeityId.RHYA,penalties=facts),'pc'),())

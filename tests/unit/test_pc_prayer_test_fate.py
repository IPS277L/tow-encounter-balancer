"""Prepared/effective sources use the actual shared PC Test/Fate mechanism."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_melee_models import PcFatePolicy, PcGloriousPolicy
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_prayer_action_models import pc_prayer_test_request
from towr.domain.pc_prayer_test_fate_models import validate_pc_prayer_test_fate
from towr.domain.test_models import Skill, TestQuality
from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
from towr.rules.test_resolution import KeepAllFailures


def prepared(*, glorious=False):
    scene = description(PrayerId.SHALLYAS_TEARS)
    member = scene.party[0]
    member = replace(member, pc=replace(member.pc, reason=3, willpower=5))
    if glorious:
        member = replace(member, fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,), 0, 0))
    enemy = replace(scene.enemies[0].definition.generated_components, endurance=4).participant('minion1')
    state = prepare_pc_melee_state(replace(scene, party=(member,), enemies=(enemy,)))
    return state, pc_prayer_test_request(state, 'pc', 'actual:prayer-test', Skill.WILLPOWER)


class PrayerTestFateTests(TestCase):
    def test_actual_glorious_preserves_base_effective_profile_and_spends_exactly_once(self):
        state, base = prepared(glorious=True)
        receipt = resolve_pc_prayer_test(state, base, SequenceRandom((10, 10, 10, 1, 1, 1)), KeepAllFailures())
        fate = validate_pc_prayer_test_fate(state, receipt)
        self.assertIs(receipt.base, base)
        self.assertEqual(receipt.result.test.effective_successes, 3)
        self.assertFalse(base.test.quality_modifiers)
        self.assertTrue(any(row.quality is TestQuality.GLORIOUS for row in receipt.result.source.test.quality_modifiers))
        self.assertEqual(fate.remaining_spends, state.participant('pc').fate.remaining_spends - 1)
        self.assertEqual(fate.rating, state.participant('pc').fate.rating)
        after = MorrPhysicalView(state, {'party': (replace(state.participant('pc'), fate=fate),)})
        with self.assertRaises(ValueError):
            validate_pc_prayer_test_fate(after, receipt)
        with self.assertRaises((ValueError, TypeError)):
            validate_pc_prayer_test_fate(state, replace(receipt, glorious=None))

    def test_explicit_decline_is_bound_to_the_actual_test_and_policy(self):
        state, base = prepared()
        receipt = resolve_pc_prayer_test(state, base, SequenceRandom((1, 1, 1)), KeepAllFailures())
        self.assertIsNone(receipt.glorious)
        self.assertEqual(validate_pc_prayer_test_fate(state, receipt), state.participant('pc').fate)
        with self.assertRaises(TypeError):
            validate_pc_prayer_test_fate(state, replace(receipt, decline=None))
        with self.assertRaises(ValueError):
            validate_pc_prayer_test_fate(state, replace(receipt,
                decline=replace(receipt.decline, source_id='foreign:test')))
        with self.assertRaises(ValueError):
            replace(receipt, base=replace(base, skill=Skill.ENDURANCE))

    def test_npc_cannot_borrow_a_pc_decline_or_fate_bank(self):
        state, base = prepared()
        npc_base = pc_prayer_test_request(state, 'minion1', 'actual:npc-test', Skill.ENDURANCE)
        npc = resolve_pc_prayer_test(state, npc_base, SequenceRandom((1,) * 12), KeepAllFailures())
        self.assertIsNone(validate_pc_prayer_test_fate(state, npc))
        pc = resolve_pc_prayer_test(state, base, SequenceRandom((1, 1, 1)), KeepAllFailures())
        with self.assertRaisesRegex(ValueError, 'NPC Prayer Test'):
            validate_pc_prayer_test_fate(state, replace(npc, decline=pc.decline))

    def test_later_test_uses_the_preceding_real_spend_instead_of_the_old_bank(self):
        state, base = prepared(glorious=True)
        first = resolve_pc_prayer_test(state, base, SequenceRandom((10, 10, 10, 1, 1, 1)), KeepAllFailures())
        fate = validate_pc_prayer_test_fate(state, first)
        after = MorrPhysicalView(state, {'party': (replace(state.participant('pc'), fate=fate),)})
        second_base = replace(base, test=replace(base.test, id='actual:next-test'))
        second = resolve_pc_prayer_test(after, second_base, SequenceRandom((10, 10, 10, 1, 1, 1)), KeepAllFailures())
        final = validate_pc_prayer_test_fate(after, second)
        self.assertEqual(final.remaining_spends, state.participant('pc').fate.remaining_spends - 2)
        with self.assertRaises(ValueError):
            validate_pc_prayer_test_fate(state, second)

    def test_actual_crushed_rib_price_is_consumed_with_the_effective_fate_request_without_healing(self):
        from tests.unit.test_faith_healing_prayers import injury
        from towr.domain.pc_prayer_projection import consume_pc_prayer_test
        from towr.domain.pc_magic_actor_models import actor_willpower_test
        from towr.domain.faith_prayer_test_models import PrayerTestRequest
        from towr.domain.injury_models import WoundRestrictionEffect,WoundRestriction
        state,_=prepared(glorious=True)
        member=state.source.party[0]
        scene=replace(state.source,party=(replace(member,
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),3,0)),))
        state=prepare_pc_melee_state(scene)
        body=replace(state.participant('pc'),injury=injury(10))
        # A component query uses a real accepted table Wound. It does not
        # manufacture a native battle frame or bypass its daily owner.
        view=MorrPhysicalView(state,{'party':(body,)})
        base=PrayerTestRequest('pc',Skill.WILLPOWER,actor_willpower_test(view,'pc','actual:crushed-rib-prayer'))
        receipt=resolve_pc_prayer_test(view,base,SequenceRandom((1,1,1)),KeepAllFailures())
        fate=validate_pc_prayer_test_fate(view,receipt)
        self.assertIsNotNone(receipt.glorious)
        self.assertEqual(fate.remaining_spends,state.participant('pc').fate.remaining_spends-1)
        updates={'party':view.party,'morr_protections':()}
        consume_pc_prayer_test(view,updates,receipt.result)
        after=updates['party'][0]
        self.assertFalse(any(type(row) is WoundRestrictionEffect
            and row.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for row in after.injury.active_wound_effects))
        self.assertEqual(after.injury.wounds,body.injury.wounds)
        self.assertEqual(after.daily_wounds,body.daily_wounds)

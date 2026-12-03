"""Real sequential threshold Tests and Hoarfrost loss of a Lady blessing."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.support.oath_sources import honour,context,lady
from towr.domain.pc_melee_result_models import PcMeleeStep
from towr.domain.pc_oath_models import actor_oath
from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID


class FaithReactionOathTests(TestCase):
    def test_paid_portal_outcome_keeps_raw_failure_and_the_next_opposition_uses_the_spent_bank(self):
        from tests.integration.test_pc_portal_prayer import scene,local
        from tests.support.oath_sources import with_native_outcome_owner
        from towr.engine.pc_melee_runner import _Decisions
        def acquire(source):
            member=source.party[0]
            source=replace(source,party=(replace(member,pc=replace(member.pc,reason=2,willpower=2)),))
            return with_native_outcome_owner(source,fate=2)
        before=scene(source_transform=acquire)
        proof=local(before,dice=(10,10,10,10),decisions=_Decisions())
        first,second=proof.result.test_fates
        self.assertEqual(first.result.test.successes,0)
        self.assertEqual(first.result.test.effective_successes,2)
        self.assertIsNotNone(first.result.test.honour_bound)
        self.assertIsNone(second.result.test.honour_bound)
        self.assertEqual(first.result.test.trace.initial_values,(10,10))
        after=PcMeleeStep(before,proof).state
        self.assertEqual(len(actor_oath(after,'pc').honour_uses),1)
        self.assertEqual(after.participant('pc').fate.remaining_spends,
            before.participant('pc').fate.remaining_spends-1)
        self.assertEqual(after.participant('pc').fate.burns,())
        self.assertEqual(replace(after),after)

    def test_actual_hoarfrost_broken_loses_the_prebattle_lady_blessing(self):
        from tests.integration.test_pc_hoarfrost_prayer import ready
        from tests.integration.test_pc_morr_combat import strike,Constant
        from towr.domain.oath_context_models import OathBattleContext
        from towr.domain.condition_models import Condition
        from towr.engine.pc_hoarfrost_execution import execute_pc_hoarfrost_reaction
        from towr.engine.pc_melee_runner import _Decisions
        def acquire(source):
            member=source.party[0]
            return replace(source,party=(replace(member,talents=(*member.talents,lady(free=True)),
                oath_context=OathBattleContext('gm:lady-vows',True,lady_prayer_before_battle_confirmed=True)),))
        before,target=ready('enemy',source_transform=acquire)
        self.assertEqual(target,'pc')
        self.assertTrue(actor_oath(before,target).lady.available)
        staggered=strike(before,test_decisions=_Decisions())
        proof=execute_pc_hoarfrost_reaction(staggered,Constant(10),_Decisions())
        after=PcMeleeStep(staggered,proof).state
        self.assertTrue(after.participant(target).injury.conditions.has(Condition.BROKEN))
        self.assertFalse(actor_oath(after,target).lady.available)
        self.assertEqual(replace(after),after)
        forged=copy(after);object.__setattr__(forged,'oaths',staggered.oaths)
        with self.assertRaises((ValueError,TypeError)):replace(forged)

    def test_two_actual_portal_tests_consume_one_oath_and_saved_profile_has_no_reserved_use(self):
        from tests.integration.test_pc_portal_prayer import scene,local
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        def acquire(source):
            member=source.party[0]
            return replace(source,party=(replace(member,talents=(*member.talents,honour()),oath_context=context()),))
        before=scene(source_transform=acquire)
        saved=pc_portal_histories(before)[0].threshold.activation_willpower
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in saved.test.quality_modifiers))
        from towr.engine.pc_melee_runner import _Decisions
        proof=local(before,decisions=_Decisions())
        first,second=proof.result.test_fates
        self.assertTrue(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in first.base.test.quality_modifiers))
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in second.base.test.quality_modifiers))
        after=PcMeleeStep(before,proof).state
        self.assertEqual(len(actor_oath(after,'pc').honour_uses),1)
        self.assertFalse(actor_oath(after,'pc').honour.available)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(replace(after),after)
        forged=copy(after);object.__setattr__(forged,'oaths',before.oaths)
        with self.assertRaises((ValueError,TypeError)):replace(forged)

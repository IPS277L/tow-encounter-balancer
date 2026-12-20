"""Longbeard adds a die to Tests made to remove a Condition (PG III78)."""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier

LONGBEARD_RECOVERY_RULE_ID = 'RULE-TALENT-002:longbeard-recovery'


def longbeard_recovery_test(state, actor, test, *, can_remove=True):
    """Apply at the condition-removal Test owner, with a removable cause."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.talent_actor_models import actor_has_talent
    if (not can_remove or not actor_has_talent(state,actor,TalentId.LONGBEARD)
            or pc_actor_injury(state,actor).conditions.has(Condition.DRAINED)):
        return test
    if any(modifier.rule_id == LONGBEARD_RECOVERY_RULE_ID for modifier in test.dice_modifiers):
        raise ValueError('Longbeard cannot add the same recovery die twice')
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,replace(test,dice_modifiers=(*test.dice_modifiers,DiceModifier(LONGBEARD_RECOVERY_RULE_ID,1))))

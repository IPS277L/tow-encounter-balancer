"""Innate offensive abilities from GM1.1 VII101,124,164."""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import WoundDiceModifier
from towr.domain.test_models import QualityModifier, Skill, TestQuality

FOR_THE_ORDER_RULE_ID = 'RULE-PROFILE-TALABEC-010:for-the-order'
PASS_SENTENCE_RULE_ID = 'BOOK-GM-GUIDE:1.1:p124:witch-hunter:pass-sentence'
FIGHT_DIRTY_RULE_ID = 'BOOK-GM-GUIDE:1.1:p164:goblin-boss:fight-dirty'


def offensive_command_test(state, actor, test, skill, *, charging=False):
    """Apply the attacker's actual printed charge or outnumbering substitution."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    source = actor_npc_support(state, actor)
    if source is None:
        return test
    conditions = pc_actor_injury(state, actor).conditions
    if conditions.has(Condition.DRAINED):
        return test
    qualities = test.quality_modifiers
    modifiers = test.dice_modifiers
    if source.for_the_order and charging and not conditions.has(Condition.STAGGERED):
        qualities = (*qualities, QualityModifier(FOR_THE_ORDER_RULE_ID, TestQuality.GLORIOUS))
    if source.fight_dirty and skill is Skill.MELEE and any(
            row.rule_id == 'RULE-COMBAT-007:outnumbering' and row.amount == 1 for row in modifiers):
        modifiers = tuple(row for row in modifiers if row.rule_id != 'RULE-COMBAT-007:outnumbering')
        qualities = (*qualities, QualityModifier(FIGHT_DIRTY_RULE_ID, TestQuality.GLORIOUS))
    return replace(test,dice_modifiers=modifiers,quality_modifiers=tuple(dict.fromkeys(qualities)))


def pass_sentence_wound_modifiers(state, actor):
    """Only Wounds inflicted by the actual unstaggered Witch Hunter."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    source = actor_npc_support(state,actor)
    if source is None or not source.pass_sentence or pc_actor_injury(state,actor).conditions.has(Condition.STAGGERED):
        return ()
    return (WoundDiceModifier(PASS_SENTENCE_RULE_ID,1),)


def innate_magic_resistance(source):
    if source is None or not source.magic_resistance:
        return ()
    from towr.rules.stone_troll import magic_resistance_spell_potency_modifier
    return (magic_resistance_spell_potency_modifier(),)

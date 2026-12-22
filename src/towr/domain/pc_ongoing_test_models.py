"""Current non-equipment Test effects, retaining each actual source owner."""


def pc_ongoing_test_modifiers(state,actor,skill):
    from towr.domain.pc_magic_models import magic_test_modifiers
    from towr.domain.pc_ailment_prayer_models import pc_ailment_test_modifiers
    from towr.domain.pc_faith_world_favour_models import pc_faith_ignored_penalties
    dice,qualities=magic_test_modifiers(state,actor,skill)
    from towr.domain.test_models import Skill, QualityModifier, TestQuality
    from towr.domain.pc_talisman_models import actor_has_talisman
    from towr.domain.talisman_models import TalismanKind, GLAMOURWEAVE_RULE_ID
    if skill is Skill.STEALTH and actor_has_talisman(state, actor, TalismanKind.GLAMOURWEAVE):
        qualities = (*qualities, QualityModifier(GLAMOURWEAVE_RULE_ID, TestQuality.GRIM))
    if skill is Skill.MELEE:
        from towr.domain.pc_generated_talents import generated_attack_quality
        qualities=(*qualities,*generated_attack_quality(state,actor))
    from towr.domain.pc_troll_stupidity_models import stupidity_modifiers
    from towr.domain.pc_troll_hag_models import troll_brainz_dice
    distraction=troll_brainz_dice(state,actor) or stupidity_modifiers(state,actor)
    dice=(*dice,*pc_ailment_test_modifiers(state,actor,skill),*distraction)
    ignored=pc_faith_ignored_penalties(state,actor)
    if ignored:
        dice=tuple(row for row in dice if row.amount>=0 or row.rule_id not in ignored)
        qualities=tuple(row for row in qualities if row.quality is not TestQuality.GRIM or row.rule_id not in ignored)
    return dice,qualities

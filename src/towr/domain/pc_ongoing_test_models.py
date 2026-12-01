"""Current non-equipment Test effects, retaining each actual source owner."""


def pc_ongoing_test_modifiers(state,actor,skill):
    from towr.domain.pc_magic_models import magic_test_modifiers
    from towr.domain.pc_ailment_prayer_models import pc_ailment_test_modifiers
    from towr.domain.pc_faith_world_favour_models import pc_faith_ignored_penalties
    dice,qualities=magic_test_modifiers(state,actor,skill)
    from towr.domain.test_models import Skill
    if skill is Skill.MELEE:
        from towr.domain.pc_generated_talents import generated_attack_quality
        qualities=(*qualities,*generated_attack_quality(state,actor))
    dice=(*dice,*pc_ailment_test_modifiers(state,actor,skill))
    ignored=pc_faith_ignored_penalties(state,actor)
    if ignored:
        from towr.domain.test_models import TestQuality
        dice=tuple(row for row in dice if row.amount>=0 or row.rule_id not in ignored)
        qualities=tuple(row for row in qualities if row.quality is not TestQuality.GRIM or row.rule_id not in ignored)
    return dice,qualities

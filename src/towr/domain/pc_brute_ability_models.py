"""Shared, confirmed innate abilities of Brutes (GM1.1 VII148,169,182)."""
from towr.domain.brute_wound_models import brute_wound_source
from towr.domain.attack_models import ConditionAfterGiveGroundSpec
from towr.domain.condition_models import Condition, EffectClassification
from towr.domain.test_models import Skill


BRUTE_FEARSOME_RULE_ID = 'RULE-NPC-003:fearsome'
UNDEAD_WARLORD_RULE_ID = 'RULE-PROFILE-UNDEAD-002:undead-warlord'


def actor_brute_source(state, actor):
    for row in state.source.npc_sources:
        if row.state.actor_id == actor:
            if row.definition.brute_wounds is not None and getattr(state.source.battlefield, 'changelings', ()):
                from towr.domain.pc_npc_source_registry import pc_npc_current_source
                row = pc_npc_current_source(state, actor)
            return brute_wound_source(row.definition)
    for row in getattr(state,'reinforcements',()):
        if row.source.actor_id == actor:
            return brute_wound_source(row.source.initial_snapshot.definition)
    return None


def actor_is_undead_warlord(state,actor):
    source = actor_brute_source(state,actor)
    return source is not None and source.undead_warlord


def brute_fearsome_effects(state, actor, target, skill, *, mounted_attack=False):
    source = actor_brute_source(state,actor)
    if not mounted_attack and actor not in state.source.pc_activation_order:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        from towr.domain.npc_natural_combat_models import natural_combat_source
        natural=natural_combat_source(pc_actor_npc_snapshot(state,actor).definition)
        if natural is not None and natural.fearsome:
            from towr.domain.ogre_models import ogre_source
            if ogre_source(pc_actor_npc_snapshot(state,actor).definition) and skill is not Skill.MELEE:return ()
            return (ConditionAfterGiveGroundSpec(Condition.BROKEN,BRUTE_FEARSOME_RULE_ID,
                EffectClassification.PSYCHOLOGICAL),)
    if source is None or not source.fearsome or mounted_attack:
        return ()
    if source.undead_warlord and skill is not Skill.MELEE:
        return ()
    return (ConditionAfterGiveGroundSpec(Condition.BROKEN,BRUTE_FEARSOME_RULE_ID,
        EffectClassification.PSYCHOLOGICAL),)


def brute_spell_potency_modifiers(definition):
    source = brute_wound_source(definition)
    if source is not None and source.stone_troll:
        from towr.rules.stone_troll import stone_troll_spell_potency_modifier
        return (stone_troll_spell_potency_modifier(),)
    return ()

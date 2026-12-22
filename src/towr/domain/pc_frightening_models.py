"""PG1.4 III76 Frightening, kept distinct from a creature's Fearsome Ability.

This prepares one real conditional effect. The existing Give Ground owner
applies it only after physical retreat; this module grants no movement.
"""
from dataclasses import replace
from functools import lru_cache

from towr.domain.attack_models import ConditionAfterGiveGroundSpec
from towr.domain.condition_models import Condition,EffectClassification
from towr.domain.faith_prayer_test_models import _same
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import has_talent
from towr.domain.test_models import Skill


FRIGHTENING_RULE_ID='RULE-TALENT-002:frightening'


@lru_cache(maxsize=1)
def _book_fearsome_definitions():
    """Retain complete canonical sources, never infer an Ability from Damage."""
    from towr.domain.pc_npc_catalog import PcBookNpcProfile,get_pc_book_npc_entry
    result={}
    for profile in PcBookNpcProfile:
        entry=get_pc_book_npc_entry(profile)
        if any(ability.name=='Fearsome' for ability in (*entry.active_abilities,*entry.inactive_abilities)):
            result[entry.definition.id]=entry.definition
    return result


def pc_actor_fearsome(state,actor_id):
    """Only a genuine creature/mount source supplies Fearsome immunity.

    Frightening acquisitions and arbitrary post-retreat Broken effects do
    not make their owner Fearsome. Opaque authored profiles stay opaque.
    """
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_npc_snapshot,pc_companion
    from towr.domain.pc_mount_models import _active_mount,CombatMount
    pc_actor_side(state,actor_id)
    companion=pc_companion(state,actor_id)
    if companion is not None:
        from towr.domain.pc_companion_effect_models import companion_profile
        return companion_profile(state,actor_id).fearsome
    from towr.domain.pc_summon_registry_models import pc_summon
    summon=pc_summon(state,actor_id)
    if summon is not None:
        return summon.source.abilities.fearsome_rule_id is not None
    if _active_mount(state,actor_id) in (CombatMount.DEMIGRYPH,CombatMount.GREAT_STAG):return True
    if actor_id in state.source.pc_activation_order:return False
    from towr.domain.pc_raise_dead_models import raised_skeleton
    if raised_skeleton(state,actor_id) is not None:return True
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    creature=pc_npc_creature_source(state,actor_id)
    if type(creature) is FullCreatureSource and creature.white_wolf_abilities is not None:
        return True
    definition=pc_actor_npc_snapshot(state,actor_id).definition
    from towr.domain.npc_natural_combat_models import natural_combat_source
    natural=natural_combat_source(definition)
    if natural is not None and natural.fearsome:return True
    from towr.domain.brute_wound_models import brute_wound_source
    bands=brute_wound_source(definition)
    if bands is not None and bands.fearsome:return True
    canonical=_book_fearsome_definitions().get(definition.id)
    if canonical is None:return False
    # Additional acquired Talents do not erase a printed innate Ability;
    # every actual numeric/weapon/protection/source field still must match.
    described=replace(definition,talents=(),talent_facts=None)
    return _same(described,canonical)


def pc_frightening_attack_effects(state,actor_id,target_id,skill):
    """PG76 applies to Melee/Brawn, including a real unarmed Brawn attack."""
    if type(skill) is not Skill:raise TypeError('Frightening requires the exact actual Attack Skill')
    from towr.domain.pc_actor_models import pc_actor_side
    if actor_id==target_id or pc_actor_side(state,actor_id) is pc_actor_side(state,target_id):
        raise ValueError('Frightening requires its actual hostile Attack pair')
    if skill not in (Skill.MELEE,Skill.BRAWN):return ()
    from towr.domain.talent_actor_models import actor_acquired_talents
    if not has_talent(actor_acquired_talents(state,actor_id),TalentId.FRIGHTENING):return ()
    if pc_actor_fearsome(state,target_id):return ()
    return (ConditionAfterGiveGroundSpec(Condition.BROKEN,FRIGHTENING_RULE_ID,
        EffectClassification.PSYCHOLOGICAL),)

"""Talent effects apply to a creature's current, actually inflicted distraction."""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.distraction_models import SNAKE_CHARMER_RULE_ID, TAUNTER_RULE_ID, SnakeCharmerProtection
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import QualityModifier, Skill, TestQuality


def beast_or_monster(state, actor):
    spec = state.source.battlefield
    if spec is not None and actor in spec.beasts_and_monsters:
        return True
    from towr.domain.pc_actor_models import pc_companion, pc_actor_npc_snapshot
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor) is not None:
        return True
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival
    arrival = pc_reinforcement(state,actor)
    if arrival is not None and type(arrival.source.arrival) is MiracleReinforcementArrival and (
            arrival.source.abilities is not None or arrival.source.arrival.spec.beast_or_monster is True):
        return True
    if pc_companion(state,actor) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile
        from towr.domain.pc_mount_models import CombatMount
        return companion_profile(state,actor).kind is not CombatMount.SKELETAL_STEED
    if actor in state.source.pc_activation_order:
        return False
    from towr.domain.pc_book_npc_test_sources import book_beast_or_monster
    return book_beast_or_monster(pc_actor_npc_snapshot(state,actor).definition)


def snake_charmer_permission(state,attacker,defender):
    from towr.domain.pc_distraction_models import active_distract_source
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.talent_actor_models import actor_acquired_talents
    source = active_distract_source(state,attacker)
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    if (source is None or type(source) is PcWyvernStenchProof or source.actor_id != defender
            or pc_actor_injury(state,defender).conditions.has(Condition.DEFENCELESS)):
        return None
    talent = next((row for row in actor_acquired_talents(state,defender)
        if row.id is TalentId.SNAKE_CHARMER), None)
    return None if talent is None else SnakeCharmerProtection(talent,source.offer)


def snake_charmer_alternative(state,permission,identifier):
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_actor_models import pc_actor_injury
    offer = permission.opportunity
    if permission != snake_charmer_permission(state,offer.target_id,offer.actor_id):
        raise ValueError('the Snake Charmer must own the current distraction')
    alternate = _social_test(state,offer.actor_id,identifier,offer.skill,offer.target_id,
        sight_required=offer.skill not in (Skill.CHARM,Skill.LEADERSHIP))
    from towr.domain.pc_greenskin_magic_models import greenskin_protection_modifiers
    alternate=replace(alternate,dice_modifiers=(*alternate.dice_modifiers,*greenskin_protection_modifiers(state,offer.actor_id)))
    if (not pc_actor_injury(state,offer.actor_id).conditions.has(Condition.DRAINED)
            and beast_or_monster(state,offer.target_id)):
        alternate = replace(alternate,quality_modifiers=(*alternate.quality_modifiers,
            QualityModifier(SNAKE_CHARMER_RULE_ID,TestQuality.GLORIOUS)))
    return alternate


def preferred_snake_charmer_test(alternate,ordinary):
    from towr.domain.pc_tactical_models import _distribution

    def expected(test):
        return sum(successes*chance for successes,chance in enumerate(_distribution(test)))

    return expected(alternate) >= expected(ordinary)


def select_snake_charmer_test(state,attacker,defender,ordinary_test):
    if ordinary_test is None:
        return None,None
    permission = snake_charmer_permission(state,attacker,defender)
    if permission is not None:
        alternate = snake_charmer_alternative(state,permission,ordinary_test.id)
        if preferred_snake_charmer_test(alternate,ordinary_test):
            return permission,alternate
    return None,ordinary_test


def taunter_attack_test(state,actor,target,test):
    from towr.domain.pc_distraction_models import active_distract_source
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.talent_actor_models import actor_has_talent
    source = active_distract_source(state,actor)
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    if (source is None or type(source) is PcWyvernStenchProof or source.actor_id == target
            or pc_actor_side(state,actor) is pc_actor_side(state,source.actor_id)
            or not actor_has_talent(state,source.actor_id,TalentId.TAUNTER)):
        return test
    return replace(test,quality_modifiers=(*test.quality_modifiers,
        QualityModifier(TAUNTER_RULE_ID,TestQuality.GRIM)))

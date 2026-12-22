"""Prepared Close Protection and bounded shooting-mode advice (ADR-0124).

Only present source facts enter this finite forecast. No RNG, resource spends,
proofs or replacement runtime states are created while comparing alternatives.
"""
from dataclasses import replace
from functools import lru_cache

from towr.domain.condition_models import Condition
from towr.domain.ranged_weapon_profiles import (
    RangedWeaponId, REPEATER_SHOOTING_BONUS_RULE_ID, ranged_weapon_combat_profile,
    ranged_weapon_reload_profile,RangedReloadTrigger,RangedWeaponRange,
)
from towr.domain.test_models import DiceModifier, Skill, TestRequest


def pc_shooting_protection(state, target_id, attacker_id, test_id, *,
        conditions=None, extra_dice=0, enhancement=None,attack_skill=Skill.SHOOTING):
    """Choose a legal actual prepared Test; ties prefer Defence, Melee, Athletics.

    The prospective arguments support Recover/Help/potion advice only. They do
    not modify the owner, its hand facts or a previously bound Help receipt.
    """
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    from towr.domain.pc_heavy_wound_models import usable_weapon_hand
    from towr.domain.pc_help_models import build_pc_test_help
    from towr.domain.pc_melee_result_models import _pc_test
    from towr.domain.pc_potion_models import pc_effective_definition, enhance_pc_definition
    from towr.domain.pc_shield_models import pc_has_working_shield
    from towr.domain.pc_talent_advice import pc_test_distribution
    from towr.domain.pc_weapon_models import pc_weapon_test_modifiers
    from towr.domain.pc_short_opening_models import pc_enemy_range

    member = state.participant(target_id)
    actual_conditions = member.injury.conditions
    conditions = actual_conditions if conditions is None else conditions
    close = pc_enemy_range(state,attacker_id,target_id) is RangedWeaponRange.CLOSE
    if type(attack_skill) is not Skill or attack_skill not in (Skill.SHOOTING,Skill.THROWING):
        raise ValueError('ranged Protection requires its actual Shooting/Throwing Skill')
    incoming_skill=attack_skill
    skills = (((Skill.DEFENCE,) if pc_has_working_shield(member) else ())
        + ((Skill.MELEE,) if close else ()) + (Skill.ATHLETICS,))
    candidates = []
    for skill in skills:
        modifiers = (DiceModifier('tactics:prospective-help', extra_dice),) if extra_dice else ()
        request = _pc_test(state, target_id, test_id, skill, modifiers,oppose_attack=True,
            incoming_attack_skill=incoming_skill,focus_actor_id=attacker_id)
        if conditions != actual_conditions and usable_weapon_hand(member) is not None:
            weapon = pc_active_weapon(state, target_id)
            from towr.domain.pc_weapon_inventory import pc_protection_weapon_use
            from towr.domain.weapon_effect_preparation import weapon_test_modifiers
            talents=state.source.participant(target_id).talents
            use=pc_protection_weapon_use(member,skill,incoming_skill,talents=talents)
            old=(pc_weapon_test_modifiers(weapon,skill,actual_conditions) if use is None else
                weapon_test_modifiers(use,actual_conditions,talents=talents).modifiers)
            new=(pc_weapon_test_modifiers(weapon,skill,conditions) if use is None else
                weapon_test_modifiers(use,conditions,talents=talents).modifiers)
            old_ids = {modifier.rule_id for modifier in old}
            request = replace(request, dice_modifiers=tuple(m for m in request.dice_modifiers
                if m.rule_id not in old_ids) + new)
        if conditions.has(Condition.DRAINED):
            request = replace(request, dice_modifiers=tuple(m for m in request.dice_modifiers if m.amount <= 0))
        if enhancement is not None:
            pc = pc_effective_definition(state, target_id)
            pc = enhance_pc_definition(pc, enhancement)
            from towr.domain.pc_armour_models import pc_effective_armour_ratings
            pc=pc_effective_armour_ratings(state.source.participant(target_id),pc)
            profile = {Skill.DEFENCE: pc.defence_profile, Skill.MELEE: pc.melee_profile,
                Skill.ATHLETICS: pc.athletics_profile}[skill]
            request = replace(request, profile=profile)
        request, _ = build_pc_test_help(state, target_id, skill, request)
        from towr.domain.pc_luckstone_models import prepare_luckstone_test
        request = prepare_luckstone_test(state,target_id,request)
        distribution = pc_test_distribution(state, target_id, skill, request, include_policy=True)
        mean = sum(successes*chance for successes, chance in enumerate(distribution))
        candidates.append((mean, skill, request))
    best = candidates[0]
    for candidate in candidates[1:]:
        if candidate[0] > best[0]+1e-12:
            best = candidate
    return best[1], best[2]


def pc_close_shooting_protection(state, target_id, attacker_id, test_id, **prospective):
    """Existing callers share the actual distance-aware Protection choice."""
    return pc_shooting_protection(state,target_id,attacker_id,test_id,**prospective)


def pc_brawn_protection(state,target_id,test_id):
    """PG69: choose the actual Endurance/Athletics Test before any dice."""
    from towr.domain.pc_melee_result_models import _pc_test
    from towr.domain.pc_help_models import build_pc_test_help
    from towr.domain.pc_talent_advice import pc_test_distribution
    candidates=[]
    for skill in (Skill.ENDURANCE,Skill.ATHLETICS):
        request=_pc_test(state,target_id,test_id,skill,oppose_attack=True,
            incoming_attack_skill=Skill.BRAWN,weapon_use=None)
        request,_=build_pc_test_help(state,target_id,skill,request)
        distribution=pc_test_distribution(state,target_id,skill,request,include_policy=True)
        candidates.append((sum(successes*chance for successes,chance in enumerate(distribution)),skill,request))
    _,skill,request=max(candidates,key=lambda option:option[0])
    return skill,request


def pc_reflex_melee_protection(state, target, attacker, test_id):
    from towr.domain.pc_melee_result_models import _pc_test
    from towr.domain.pc_help_models import build_pc_test_help
    from towr.domain.pc_talent_advice import pc_test_distribution

    def value(skill):
        test = _pc_test(state, target, test_id, skill, oppose_attack=True,
            incoming_attack_skill=Skill.MELEE, focus_actor_id=attacker)
        test, _ = build_pc_test_help(state, target, skill, test)
        distribution = pc_test_distribution(state, target, skill, test, include_policy=True)
        return sum(successes * chance for successes, chance in enumerate(distribution))

    return max((Skill.DEFENCE, Skill.ATHLETICS), key=value)


@lru_cache(maxsize=4096)
def _repeater_choice(ordinary_value, bonus_value, reload_distribution, horizon,
        required_successes=3, rapid_reload=False, future_ordinary_value=None, future_bonus_value=None,
        aim_required=False, can_aim=True):
    """Finite action-cost forecast with the actual required reload successes.

    loaded=0; positive values are remaining Exacting successes. On a loaded turn
    the actor may choose anew. Rapid Reload can add one shot after a successful
    completed reload in that same turn; partial/zero work grants no shot.
    Mandatory Aim consumes its real action; future Awareness bonus dice are
    not predicted as guaranteed utility.
    """
    future_ordinary_value=ordinary_value if future_ordinary_value is None else future_ordinary_value
    future_bonus_value=bonus_value if future_bonus_value is None else future_bonus_value
    @lru_cache(maxsize=None)
    def value(turns, remaining, aimed=False):
        if turns <= 0:
            return 0.0
        if remaining:
            def after_reload(successes):
                if not rapid_reload or successes<=0 or successes<remaining:
                    return value(turns-1,max(0,remaining-successes))
                if aim_required:
                    return value(turns-1,0,True) if can_aim else value(turns-1,0)
                return max(future_ordinary_value+value(turns-1,0),
                    future_bonus_value+value(turns-1,required_successes))
            return sum(chance*after_reload(successes)
                for successes,chance in enumerate(reload_distribution))
        if aim_required and not aimed:
            return value(turns-1,0,True) if can_aim else 0.0
        return max(future_ordinary_value+value(turns-1,0),
            future_bonus_value+value(turns-1,required_successes))
    ordinary = ordinary_value+value(horizon-1,0)
    bonus = bonus_value+value(horizon-1,required_successes)
    return bonus > ordinary+1e-12


def npc_repeater_bonus(state, actor_id, attacker: TestRequest,
        defender: TestRequest | None, target_id, *, target_conditions=None, resilience=None,
        defender_skill=None):
    """Select the optional mode before dice using the real prepared shot.

    ``attacker`` is the ordinary request, before the repeater bonus. Caller
    retains the returned mode in the actual source-bound preparation proof.
    """
    from towr.domain.pc_npc_ranged_models import npc_ranged_reload_test
    from towr.domain.pc_shield_models import pc_shield_resilience
    from towr.domain.pc_talent_advice import pc_test_distribution
    from towr.domain.pc_tactical_models import _distribution, _impact_value
    from towr.domain.pc_rapid_reload_models import pending_rapid_reload
    from towr.domain.pc_musician_effect_models import special_attack_defender_wins_tie
    rapid = pending_rapid_reload(state)
    if rapid is not None and rapid.actor_id == actor_id:
        return rapid.ranged_bonus

    enemy = state.enemy(actor_id)
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    components = pc_npc_creature_source(state,actor_id)
    if components is None or components.ranged is None:
        return False
    if type(components) is FullCreatureSource:
        strength=components.characteristics.strength
        can_aim=components.characteristic_for_skill(Skill.AWARENESS)>0
    else:
        strength=components.strength
        can_aim=components.awareness is not None
    from towr.domain.pc_npc_potion_models import npc_potion_bonus
    strength+=npc_potion_bonus(state,actor_id,'strength')
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
    actual=pc_npc_ranged_weapon(state,actor_id)
    if actual is None:return False
    weapon_id = actual.weapon_id
    reload_profile = ranged_weapon_reload_profile(weapon_id)
    if reload_profile.trigger is not RangedReloadTrigger.AFTER_OPTIONAL_BONUS:
        return False
    if enemy.state.injury.conditions.has(Condition.DRAINED):
        return False
    bonus_dice = reload_profile.optional_shooting_bonus_dice
    boosted = replace(attacker,dice_modifiers=(*attacker.dice_modifiers,
        DiceModifier(REPEATER_SHOOTING_BONUS_RULE_ID,bonus_dice)))
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    attacker = prepare_luckstone_test(state,actor_id,attacker)
    boosted = prepare_luckstone_test(state,actor_id,boosted)
    is_pc=target_id in state.source.pc_activation_order
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions = pc_actor_injury(state,target_id).conditions if target_conditions is None else target_conditions
    if resilience is None:
        if is_pc:
            resilience=pc_shield_resilience(state,target_id)
        else:
            from towr.domain.pc_npc_resilience_models import npc_current_resilience
            resilience=npc_current_resilience(state,target_id)
    profile = ranged_weapon_combat_profile(weapon_id)
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
    from towr.domain.pc_rust_models import rust_weapon_impact
    from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
    from towr.domain.weapon_effect_preparation import weapon_damage_preparation
    from towr.domain.attack_models import DamageImpactSpec,effective_damage_modifiers,effective_ignores_armour
    use=npc_attack_weapon_use(state,actor_id,target_id)
    if use is None:return False
    prepared=weapon_damage_preparation(use,strength,resilience,
        enchanted_item_ids=pc_prayer_enchanted_item_ids(state,use))
    impact=pc_faith_weapon_impact(state,use,target_id,DamageImpactSpec(prepared.damage,resilience,
        ignores_armour=prepared.ignores_armour,damage_modifiers=prepared.modifiers,
        magical_source=prepared.magical_source))
    impact=rust_weapon_impact(state,use,impact)
    resistance = resilience.without_armour if effective_ignores_armour(impact) else resilience.total
    protection = ((1.0,) if defender is None else _distribution(defender) if defender_skill is None or not is_pc
        else pc_test_distribution(state,target_id,defender_skill,defender,include_policy=True))
    from towr.domain.swarm_models import is_swarm_injury,swarm_progress_value
    target_injury=pc_actor_injury(state,target_id)
    def utility(request):
        if is_swarm_injury(target_injury):
            return swarm_progress_value(target_injury,_distribution(request))
        damage = impact.damage.base+sum(row.amount for row in effective_damage_modifiers(impact))
        return _impact_value(_distribution(request),protection,damage,
            resistance,impact.damage.success_multiplier,
            conditions.has(Condition.STAGGERED),conditions.has(Condition.DEFENCELESS),
            defender_wins_ties=special_attack_defender_wins_tie(state,target_id))
    reload = npc_ranged_reload_test(state,actor_id,'tactics:reload')
    unavailable = (*state.round_state.completed_turn_entity_ids,*state.round_state.excluded_turn_entity_ids)
    horizon = min(3,max(0,state.source.max_rounds-state.round_state.round_number+1
        - int(actor_id in unavailable)))
    if not horizon:
        return False
    from towr.domain.pc_rapid_reload_models import rapid_reload_forecast_eligible
    rapid=rapid_reload_forecast_eligible(state,actor_id,future_turn=True)
    # The future Reload consumes an older Aim; guns which require another Aim
    # cannot use a third action to shoot in that same turn.
    from towr.domain.pc_short_opening_models import pc_enemy_range
    aim_required=profile.requires_aim_before_attack or pc_enemy_range(state,actor_id,target_id) is RangedWeaponRange.EXTREME
    from towr.domain.aim_models import AIM_FOLLOW_UP_RULE_ID
    future_attacker=replace(attacker,dice_modifiers=tuple(modifier for modifier in attacker.dice_modifiers
        if modifier.rule_id!=AIM_FOLLOW_UP_RULE_ID),luckstone=None)
    future_boosted=replace(boosted,dice_modifiers=tuple(modifier for modifier in boosted.dice_modifiers
        if modifier.rule_id!=AIM_FOLLOW_UP_RULE_ID),luckstone=None)
    return _repeater_choice(utility(attacker),utility(boosted),_distribution(reload),horizon,
        reload_profile.required_successes,rapid,utility(future_attacker),utility(future_boosted),
        aim_required,can_aim)

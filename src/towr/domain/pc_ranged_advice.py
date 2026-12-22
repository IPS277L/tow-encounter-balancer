"""Finite automatic PC weapon and reload advice (ADR-0125).

Prepared views are comparisons only. No rolls, proof receipts or real Fate spends
are created here. A finite Fate budget follows every forecast Test branch.
"""
from towr.domain.injury_models import injury_is_defeated
from towr.domain.reload_models import ranged_weapon_is_loaded
from towr.domain.reload_models import ReloadableWeaponState
from dataclasses import replace
from functools import lru_cache
from collections import defaultdict

from towr.domain.condition_models import Condition
from towr.domain.test_models import Skill,DiceModifier,TestQuality,_expected_initial_roll_parameters
from towr.domain.turn_models import CombatActionKind
from towr.domain.pc_actor_models import pc_actor_npc_snapshot
from towr.domain.ranged_weapon_profiles import (
    RangedWeaponId,ranged_weapon_reload_profile,RangedReloadTrigger,ranged_weapon_combat_profile,
)


def initial_fate_budget(state,actor):
    fate=state.participant(actor).fate
    return fate.remaining_spends+fate.remaining_temporary_spends,fate.lucky_free_spend_available


def pc_fate_branches(state,actor,skill,request,budget):
    """Exact (successes, remaining-budget, probability) for one future Test."""
    from towr.domain.pc_tactical_models import _binomial,_distribution
    from towr.domain.pc_melee_models import PcFatePolicy
    source=state.source.participant(actor);policy=source.glorious_policy
    grim=any(m.quality is TestQuality.GRIM for m in request.quality_modifiers)
    glorious=any(m.quality is TestQuality.GLORIOUS for m in request.quality_modifiers)
    if (source.fate_policy is not PcFatePolicy.CONFIGURED or policy is None or skill not in policy.skills
            or glorious or request.reroll_locks or not (budget[0] or budget[1])):
        return tuple((successes,budget,chance) for successes,chance in enumerate(_distribution(request)) if chance)
    parameters=_expected_initial_roll_parameters(request);dice,threshold=parameters[5:7]
    delta=sum(m.amount for m in request.success_modifiers)
    values=defaultdict(float)
    for successes,chance in enumerate(_binomial(dice,threshold*10)):
        useful=successes>0 if grim else successes<dice
        cost=0 if budget[1] else 1
        spend=(useful and successes<=policy.maximum_initial_successes
            and budget[0]-cost>=policy.minimum_remaining_spends)
        after=(budget[0]-cost,False) if spend else budget
        if grim:
            outcomes=((successes,1.0),) if spend else enumerate(_binomial(successes,threshold*10))
        elif spend:
            outcomes=((successes+n,p) for n,p in enumerate(_binomial(dice-successes,threshold*10)))
        else:outcomes=((successes,1.0),)
        for final,probability in outcomes:
            values[max(0,final+delta),after]+=chance*probability
    return tuple((successes,after,chance) for (successes,after),chance in values.items() if chance)


def pc_attack_value(state,actor,*,extra=0,enhancement=None,wild=False,bonus=False,target_id=None,allow_empty=False,ignore_aim=False,automatic_help=None):
    """Expected immediate actual prepared Attack, including its best target."""
    from towr.domain.pc_tactical_models import _distribution,_impact_value
    from towr.domain.pc_melee_models import PC_RANGED_WEAPONS, PC_THROWING_WEAPONS
    from towr.domain.pc_melee_result_models import _pc_test,pc_melee_action_id
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    from towr.domain.pc_potion_models import pc_effective_definition, enhance_pc_definition
    from towr.domain.pc_help_models import build_pc_test_help
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use,pc_weapon_target_modifiers
    from towr.domain.weapon_effect_preparation import weapon_damage_preparation
    from towr.domain.attack_models import DamageImpactSpec,effective_damage_modifiers,effective_ignores_armour
    from towr.domain.pc_generated_equipment import npc_protection_test
    from towr.domain.pc_npc_ability_models import pc_npc_allows_enemy_higher_ground
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_talent_advice import pc_test_distribution,pc_wild_test_variant
    from towr.domain.pc_generated_talents import actor_stagger_removable, has_generated_talent
    from towr.domain.generated_npc_models import TalentId
    from towr.domain.pc_musician_effect_models import special_attack_defender_wins_tie
    member=state.participant(actor)
    initial_use=pc_attack_weapon_use(state,actor)
    if initial_use is None:return 0.0,None
    weapon=initial_use.kind
    shooting=weapon in PC_RANGED_WEAPONS;throwing=weapon in PC_THROWING_WEAPONS
    skill=initial_use.skill
    pc=pc_effective_definition(state,actor)
    if enhancement is not None:
        pc=enhance_pc_definition(pc, enhancement)
        from towr.domain.pc_armour_models import pc_effective_armour_ratings
        pc=pc_effective_armour_ratings(state.source.participant(actor), pc)
    from towr.domain.pc_heavy_wound_models import usable_weapon_hand
    if weapon.value=='weighted_net':
        from towr.domain.pc_weighted_net_models import weighted_net_for_actor,PcNetLocation
        item=weighted_net_for_actor(state,actor)
        if item is None or item.location not in (PcNetLocation.HELD,PcNetLocation.CARRIED):return 0.0,None
    if shooting and (member.ranged is None or (not ranged_weapon_is_loaded(member.ranged) and not allow_empty)):return 0.0,None
    best=(0.0,None)
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available,pc_battlefield_allows_outnumbering
    from towr.domain.pc_battlefield_movement_models import _enemies
    targets=(target_id,) if target_id is not None else _enemies(state, actor)
    for target in targets:
        enemy=pc_actor_npc_snapshot(state,target)
        if injury_is_defeated(enemy.state.injury) or target in state.exited_npc_ids:continue
        if not pc_battlefield_attack_available(state,actor,target):continue
        use=pc_attack_weapon_use(state,actor,target)
        if use is None:continue
        if skill is Skill.BRAWN and not any(option.skill in (Skill.ATHLETICS,Skill.ENDURANCE)
                for option in enemy.definition.protection):continue
        modifiers=[]
        if shooting:
            from towr.domain.pc_ranged_models import pc_ranged_profile_modifiers
            modifiers.extend(pc_ranged_profile_modifiers(state,actor,target,require_loaded=False,prospective_strength=pc.strength))
            if enemy.state.injury.conditions.has(Condition.PRONE):modifiers.append(DiceModifier('RULE-HEALTH-008:prone-shooting',-1))
            if bonus and not member.injury.conditions.has(Condition.DRAINED):
                modifiers.append(ranged_weapon_reload_profile(RangedWeaponId(weapon.value)).optional_bonus_modifier())
        elif not throwing:
            if pc_battlefield_allows_outnumbering(state,actor,target_id=target):
                modifiers.append(DiceModifier('RULE-COMBAT-007:outnumbering',1))
            if enemy.state.injury.conditions.has(Condition.PRONE) and pc_npc_allows_enemy_higher_ground(enemy.definition):modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground',1))
        if (shooting or throwing) and not ignore_aim:
            from towr.domain.pc_aim_models import pc_aim_attack_modifiers
            modifiers.extend(pc_aim_attack_modifiers(state,actor,target))
        modifiers.extend(pc_weapon_target_modifiers(use,enemy.state.injury.conditions,
            target_mounted=pc_is_mounted(state,target)))
        if extra:modifiers.append(DiceModifier('tactics:prospective-help',extra))
        request=_pc_test(state,actor,pc_melee_action_id(state,actor)+':attack',skill,tuple(modifiers),weapon_use=use,attack=True,focus_actor_id=target)
        if enhancement is not None:
            profile = (pc.ranged.shooting_profile if shooting else
                pc.throwing_profile if throwing else
                pc.brawn_profile if skill is Skill.BRAWN else pc.melee_profile)
            request=replace(request,profile=profile)
        request,_=build_pc_test_help(state,actor,skill,request)
        from towr.domain.pc_npc_help_models import forecast_automatic_help
        request=forecast_automatic_help(state,actor,skill,request,automatic_help)
        from towr.domain.pc_night_dweller_models import night_dweller_forecast_test
        request=night_dweller_forecast_test(state,actor,target,skill,request,member.injury.conditions)
        if wild and not shooting:request=pc_wild_test_variant(request,weapon,member.injury.conditions)
        protection_profile,protection=npc_protection_test(state,target,actor,'tactics:protection',attack_skill=skill)
        defenceless=enemy.state.injury.conditions.has(Condition.DEFENCELESS)
        from towr.domain.pc_hammerhand_models import selected_hammerhand_effect,hammerhand_impact
        hammerhand=selected_hammerhand_effect(state,actor,use)
        from towr.domain.swarm_models import is_swarm_injury,swarm_progress_value
        if is_swarm_injury(enemy.state.injury):
            from towr.domain.weapon_catalog import WeaponKind,weapon_printed_damage
            damaging=hammerhand is not None or weapon_printed_damage(use.kind,strength=pc.strength) is not None
            if damaging:
                value=swarm_progress_value(enemy.state.injury,
                    pc_test_distribution(state,actor,skill,request,include_policy=True))
                if best[1] is None or value>best[0]+1e-12:best=value,target
                continue
            if use.kind is not WeaponKind.BLASTING_CHARGE:
                if best[1] is None:best=0.0,target
                continue
        if use.primary is None and hammerhand is None:
            from towr.domain.pc_tactical_models import stagger_attack_value
            value=stagger_attack_value(pc_test_distribution(state,actor,skill,request,include_policy=True),
                (1.0,) if defenceless else _distribution(protection),enemy.state.injury.conditions.has(Condition.STAGGERED),
                defender_wins_ties=special_attack_defender_wins_tie(state,target))
            from towr.domain.pc_bash_advice import bash_follow_up_value
            value+=bash_follow_up_value(state,actor,target,
                pc_test_distribution(state,actor,skill,request,include_policy=True),
                (1.0,) if defenceless else _distribution(protection))
            if best[1] is None or value>best[0]+1e-12:best=value,target
            continue
        if throwing:
            protection_values=(1.0,) if defenceless else _distribution(protection)
            attack_values=pc_test_distribution(state,actor,skill,request,include_policy=True)
            from towr.domain.pc_weapon_area_models import throwing_special_value
            value=throwing_special_value(state,actor,target,use.kind,attack_values,protection_values)
            if value is not None:
                if best[1] is None or value>best[0]+1e-12:best=value,target
                continue
        if hammerhand is not None:
            impact=hammerhand_impact(hammerhand,actor,use,pc.strength,enemy.state.current_resilience)
            damage=impact.damage
        else:
            from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
            prepared=weapon_damage_preparation(use,pc.strength,enemy.state.current_resilience,
                actor_mounted=pc_is_mounted(state,actor),
                enchanted_item_ids=pc_prayer_enchanted_item_ids(state,use))
            damage=prepared.damage
            if damage is None:continue
            impact=DamageImpactSpec(damage,enemy.state.current_resilience,
                prepared.ignores_armour,prepared.modifiers,magical_source=prepared.magical_source)
        from towr.domain.pc_rust_models import rust_weapon_impact
        from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
        impact=pc_faith_weapon_impact(state,use,target,impact)
        impact=rust_weapon_impact(state,use,impact)
        base=damage.base+sum(m.amount for m in effective_damage_modifiers(impact))
        ignores=effective_ignores_armour(impact)
        resistance=enemy.state.current_resilience.without_armour if ignores else enemy.state.current_resilience.total
        stance=(skill is Skill.MELEE and not defenceless and protection_profile.skill is Skill.DEFENCE
            and not wild
            and not member.injury.conditions.has(Condition.STAGGERED)
            and has_generated_talent(enemy.definition,TalentId.DEFENSIVE_STANCE)
            and actor_stagger_removable(state,target))
        value=_impact_value(pc_test_distribution(state,actor,skill,request,include_policy=state.source.participant(actor).pc.ranged is not None),
            (1.0,) if defenceless else _distribution(protection),base,resistance,damage.success_multiplier,
            enemy.state.injury.conditions.has(Condition.STAGGERED),defenceless,stance,
            defender_wins_ties=special_attack_defender_wins_tie(state,target))
        if skill is Skill.BRAWN:
            from towr.domain.pc_bash_advice import bash_follow_up_value
            value+=bash_follow_up_value(state,actor,target,pc_test_distribution(state,actor,skill,request),
                (1.0,) if defenceless else _distribution(protection),
                parent_damage=(base,damage.success_multiplier,resistance))
        if best[1] is None or value>best[0]+1e-12:best=value,target
    return best


def net_inventory_action_choices(state,actor,*,incoming_risk=None):
    """Compare the actual carried backup with a held Net, without spending it."""
    from towr.domain.pc_tactical_models import PcTacticalChoice
    from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view,pc_weapon_swap_used
    from towr.domain.pc_combat_equipment_models import PcItemLocation
    member=state.participant(actor)
    if member.weapon_inventory is None:return ()
    from towr.domain.pc_weighted_net_models import weighted_net_for_actor,PcNetLocation
    from towr.domain.pc_melee_models import PcMeleeWeapon
    actual_net=weighted_net_for_actor(state,actor)
    result=[]
    current_risk=incoming_risk(state) if incoming_risk is not None else 0.0
    for item in member.weapon_inventory.items:
        if item.location not in (PcItemLocation.HELD,PcItemLocation.CARRIED):continue
        if (pc_weapon_swap_used(state,actor) and item.id!=member.weapon_inventory.active_item_id
                and item.location is not PcItemLocation.HELD):continue
        view=pc_weapon_inventory_view(state,actor,item.id)
        if view is None:continue
        from towr.domain.pc_careful_aim_advice import player_careful_aim_value
        aim=player_careful_aim_value(view,actor)
        if aim is not None:
            aimed_target,aim_value=aim
            if item.id!=member.weapon_inventory.active_item_id and incoming_risk is not None:
                aim_value-=max(0.0,incoming_risk(view)-current_risk)
            result.append(PcTacticalChoice(actor,CombatActionKind.AIM,aimed_target,None,aim_value,
                'careful_aim_and_next_throw',weapon_item_id=item.id))
        value,target=pc_attack_value(view,actor)
        if target is None:
            if (state.battlefield is not None and actual_net is not None
                    and actual_net.location not in (PcNetLocation.HELD,PcNetLocation.CARRIED)
                    and item.weapon is not PcMeleeWeapon.WEIGHTED_NET
                    and item.id!=member.weapon_inventory.active_item_id):
                # Draw the available backup even before its melee target is in
                # reach. Subsequent real positioning owns movement/Charge; a
                # spent Net must not trap a healthy armed actor in Recover.
                result.append(PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,.05,
                    'prepare_backup_after_deployed_net',weapon_item_id=item.id))
            continue
        if item.id!=member.weapon_inventory.active_item_id and incoming_risk is not None:
            value-=max(0.0,incoming_risk(view)-current_risk)
        result.append(PcTacticalChoice(actor,CombatActionKind.ATTACK,target,None,value,
            'net_or_carried_melee_attack',weapon_item_id=item.id))
    return tuple(result)


def _distribution_request_value(state,actor,request,skill,target,*,budget):
    """Separate final successes from Fate budget to value a future shot."""
    from towr.domain.pc_tactical_models import _distribution,_impact_value
    from towr.domain.pc_generated_equipment import npc_protection_test
    from towr.domain.pc_potion_models import pc_effective_definition
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
    from towr.domain.weapon_effect_preparation import weapon_damage_preparation
    from towr.domain.attack_models import DamageImpactSpec,effective_damage_modifiers,effective_ignores_armour
    from towr.domain.pc_musician_effect_models import special_attack_defender_wins_tie,pc_attack_success_wins
    enemy=pc_actor_npc_snapshot(state,target)
    from towr.domain.swarm_models import is_swarm_injury
    if is_swarm_injury(enemy.state.injury) and skill is not Skill.THROWING:
        progress=enemy.state.injury.swarm_progress
        remaining=progress.required_successes-progress.accumulated_successes
        return tuple((min(remaining,successes)/progress.required_successes,after,chance)
            for successes,after,chance in pc_fate_branches(state,actor,skill,request,budget))
    selected,protection=npc_protection_test(state,target,actor,'tactics:protection',attack_skill=skill)
    defenceless=enemy.state.injury.conditions.has(Condition.DEFENCELESS)
    if skill is Skill.THROWING:
        protection_values=(1.0,) if defenceless else _distribution(protection)
        burdened=enemy.state.injury.conditions.has(Condition.BURDENED)
        return tuple((0.0 if burdened else .2*sum(other for opposed,other in enumerate(protection_values)
            if pc_attack_success_wins(state,actor,target,successes,opposed)),after,chance)
            for successes,after,chance in pc_fate_branches(state,actor,skill,request,budget))
    use=pc_attack_weapon_use(state,actor,target)
    if use is None:return ()
    from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
    from towr.domain.pc_mount_models import pc_is_mounted
    prepared=weapon_damage_preparation(use,pc_effective_definition(state,actor).strength,
        enemy.state.current_resilience,actor_mounted=pc_is_mounted(state,actor),
        enchanted_item_ids=pc_prayer_enchanted_item_ids(state,use))
    damage=prepared.damage
    if damage is None:return ()
    impact=DamageImpactSpec(damage,enemy.state.current_resilience,
        prepared.ignores_armour,prepared.modifiers,magical_source=prepared.magical_source)
    from towr.domain.pc_rust_models import rust_weapon_impact
    from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
    impact=pc_faith_weapon_impact(state,use,target,impact)
    impact=rust_weapon_impact(state,use,impact)
    base=damage.base+sum(m.amount for m in effective_damage_modifiers(impact))
    ignores=effective_ignores_armour(impact)
    resilience=enemy.state.current_resilience.without_armour if ignores else enemy.state.current_resilience.total
    distribution=(1.0,) if defenceless else _distribution(protection)
    from towr.domain.pc_generated_talents import actor_stagger_removable, has_generated_talent
    from towr.domain.generated_npc_models import TalentId
    stance=(skill is Skill.MELEE and selected.skill is Skill.DEFENCE and not defenceless
        and not state.participant(actor).injury.conditions.has(Condition.STAGGERED)
        and not any(m.quality is TestQuality.GLORIOUS and m.rule_id=='RULE-TALENT-002:wild-attack' for m in request.quality_modifiers)
        and has_generated_talent(enemy.definition,TalentId.DEFENSIVE_STANCE)
        and actor_stagger_removable(state,target))
    rows=[]
    for successes,after,chance in pc_fate_branches(state,actor,skill,request,budget):
        literal=(0.0,)*successes+(1.0,)
        rows.append((_impact_value(literal,distribution,base,resilience,damage.success_multiplier,
            enemy.state.injury.conditions.has(Condition.STAGGERED),defenceless,stance,
            defender_wins_ties=special_attack_defender_wins_tie(state,target)),after,chance))
    return tuple(rows)


def _ranged_remaining(member):
    """Forecast counters keyed by real units; actual K1 histories stay untouched."""
    from towr.domain.weapon_catalog import WeaponGroup,weapon_profile
    return tuple((item.id,0 if item.reload is None or item.reload.loaded else
        max(1,item.reload.required_successes-item.reload.exacting.accumulated_successes))
        for item in member.weapon_inventory.items if weapon_profile(item.kind).group is WeaponGroup.SHOOTING)


def _remaining_for(remaining,item_id):
    return next((left for identifier,left in remaining if identifier==item_id),0)


def _remaining_after(remaining,item_id,value):
    return tuple((identifier,value if identifier==item_id else left) for identifier,left in remaining)


def ranged_action_choices(state,actor,*,incoming_risk=None,_budget=None,_remaining=None,_horizon=None,
        _future_turn=False,_rapid_follow_up=False):
    """Comparable immediate choices with a finite continuation per Fate branch."""
    from towr.domain.pc_tactical_models import PcTacticalChoice
    from towr.domain.pc_melee_result_models import _pc_test,pc_melee_action_id
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    from towr.domain.pc_melee_models import PC_RANGED_WEAPONS
    from towr.domain.pc_weapon_inventory import (
        pc_weapon_inventory_view,pc_weapon_pickup_view,pc_attack_weapon_use,pc_weapon_target_modifiers,
    )
    from towr.domain.pc_combat_equipment_models import PcItemLocation
    from towr.domain.pc_heavy_wound_models import usable_hands,usable_weapon_hand
    from towr.domain.pc_shield_models import PcShieldLocation
    from towr.domain.pc_help_models import build_pc_test_help
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available,pc_battlefield_allows_outnumbering
    member=state.participant(actor);inventory=member.weapon_inventory
    if inventory is None:return ()
    horizon=min(3,max(1,state.source.max_rounds-state.round_state.round_number+1)) if _horizon is None else _horizon
    if horizon<=0:return ()
    views={};current_views={}
    for item in inventory.items:
        if item.location not in (PcItemLocation.HELD,PcItemLocation.CARRIED):continue
        current=pc_weapon_inventory_view(state,actor,item.id,future_turn=_future_turn)
        if current is not None:current_views[item.id]=current
        view=pc_weapon_inventory_view(state,actor,item.id,future_turn=True)
        if view is not None and usable_weapon_hand(view.participant(actor)) is not None:views[item.id]=view
    remaining=_ranged_remaining(member) if _remaining is None else _remaining
    from towr.domain.pc_battlefield_movement_models import _enemies
    targets=_enemies(state, actor)
    budget=initial_fate_budget(state,actor) if _budget is None else _budget
    shot_rows={}
    for item_id,view in views.items():
        weapon=pc_active_weapon(view,actor)
        base_use=pc_attack_weapon_use(view,actor)
        if base_use is None:continue
        skill=base_use.skill
        modes=(False,True) if (skill is Skill.SHOOTING and ranged_weapon_reload_profile(RangedWeaponId(weapon.value)).trigger is RangedReloadTrigger.AFTER_OPTIONAL_BONUS
            and not member.injury.conditions.has(Condition.DRAINED)) else (False,)
        for bonus in modes:
            target=pc_attack_value(view,actor,bonus=bonus,allow_empty=True)[1]
            # A hypothetical empty gun can still be valued AFTER an exact future Reload.
            if target is None and skill is Skill.SHOOTING:
                target=next((target for target in targets if pc_battlefield_attack_available(view,actor,target)),None)
            if target is None:continue
            use=pc_attack_weapon_use(view,actor,target)
            if use is None:continue
            modifiers=[]
            if skill is Skill.SHOOTING:
                from towr.domain.pc_ranged_models import pc_ranged_profile_modifiers
                modifiers.extend(pc_ranged_profile_modifiers(view,actor,target,require_loaded=False))
            if skill in (Skill.SHOOTING, Skill.THROWING):
                from towr.domain.pc_aim_models import pc_aim_attack_modifiers
                modifiers.extend(pc_aim_attack_modifiers(view,actor,target))
            if skill is Skill.SHOOTING and pc_actor_npc_snapshot(state,target).state.injury.conditions.has(Condition.PRONE):modifiers.append(DiceModifier('RULE-HEALTH-008:prone-shooting',-1))
            if bonus:modifiers.append(ranged_weapon_reload_profile(RangedWeaponId(weapon.value)).optional_bonus_modifier())
            if skill is Skill.MELEE:
                if pc_battlefield_allows_outnumbering(view,actor,target_id=target):modifiers.append(DiceModifier('RULE-COMBAT-007:outnumbering',1))
                from towr.domain.pc_npc_ability_models import pc_npc_allows_enemy_higher_ground
                if (pc_actor_npc_snapshot(state,target).state.injury.conditions.has(Condition.PRONE)
                        and pc_npc_allows_enemy_higher_ground(pc_actor_npc_snapshot(state,target).definition)):
                    modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground',1))
            from towr.domain.pc_mount_models import pc_is_mounted
            modifiers.extend(pc_weapon_target_modifiers(use,pc_actor_npc_snapshot(state,target).state.injury.conditions,
                target_mounted=pc_is_mounted(view,target)))
            request=_pc_test(view,actor,pc_melee_action_id(view,actor)+':attack',skill,tuple(modifiers),weapon_use=use,attack=True,focus_actor_id=target)
            request,_=build_pc_test_help(view,actor,skill,request)
            shot_rows[item_id,bonus]=request,skill,target
    reload_views={};reload_tests={};current_reload_ids=set()
    assisted_reload_tests={}
    scene=state.source.battlefield
    assist_current = not _future_turn and scene is not None and bool(scene.reload_help)
    if len(usable_hands(member))==2:
        for item in inventory.items:
            if item.id not in views or type(item.reload) is not ReloadableWeaponState:continue
            if pc_weapon_inventory_view(state,actor,item.id,for_reload=True,future_turn=_future_turn) is not None:
                current_reload_ids.add(item.id)
            view=pc_weapon_inventory_view(state,actor,item.id,for_reload=True,future_turn=True)
            if view is not None:
                reload_views[item.id]=view
                reload_tests[item.id]=_pc_test(view,actor,'tactics:pc-reload:'+item.id,Skill.DEXTERITY)
                if assist_current and not item.reload.loaded:
                    from towr.domain.pc_reload_help_models import reload_test_id
                    assisted_reload_tests[item.id]=_pc_test(view,actor,reload_test_id(view,actor,item.reload),
                        Skill.DEXTERITY,reload_help=True)
    source_shield=state.source.participant(actor).shield is not None
    held_shield=member.shield is not None and member.shield.location is PcShieldLocation.HELD
    from towr.domain.weapon_inventory_models import WeaponGrip
    can_restore={item_id:source_shield and len(usable_hands(member))==2
        and view.participant(actor).weapon_inventory.active.grip is not WeaponGrip.BOTH
        for item_id,view in views.items()}
    can_keep_shield={item_id:view.participant(actor).weapon_inventory.active.grip is not WeaponGrip.BOTH
        for item_id,view in views.items()}
    from towr.domain.pc_rapid_reload_models import rapid_reload_forecast_eligible
    turn=state.round_state.active_turn
    rapid_future=rapid_reload_forecast_eligible(state,actor,future_turn=True)
    rapid_now=rapid_reload_forecast_eligible(state,actor,
        future_turn=_future_turn or turn is None or turn.actor_id!=actor)
    @lru_cache(maxsize=None)
    def attack_rows(item_id,bonus,remaining_budget,*,without_aim=False):
        request,skill,target=shot_rows[item_id,bonus]
        if without_aim:
            from towr.domain.aim_models import AIM_FOLLOW_UP_RULE_ID
            request=replace(request,dice_modifiers=tuple(modifier for modifier in request.dice_modifiers
                if modifier.rule_id!=AIM_FOLLOW_UP_RULE_ID))
        return _distribution_request_value(views[item_id],actor,request,skill,target,budget=remaining_budget)
    @lru_cache(maxsize=None)
    def reload_rows(item_id,remaining_budget,*,current=False):
        request = assisted_reload_tests.get(item_id,reload_tests[item_id]) if current else reload_tests[item_id]
        return pc_fate_branches(reload_views[item_id],actor,Skill.DEXTERITY,request,remaining_budget)
    def can_aim(item_id):
        from towr.domain.pc_heavy_wound_models import restriction_sources
        from towr.domain.injury_models import WoundRestriction
        from towr.domain.pc_short_opening_models import pc_has_close_enemy
        view=views[item_id]
        from towr.domain.pc_aim_source_models import actor_can_aim
        return actor_can_aim(view, actor)
    def needs_aim(item_id,target):
        from towr.domain.pc_short_opening_models import pc_enemy_range
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        profile=ranged_weapon_combat_profile(RangedWeaponId(pc_active_weapon(views[item_id],actor).value))
        return profile.requires_aim_before_attack or pc_enemy_range(state,actor,target) is RangedWeaponRange.EXTREME
    def after_reload(turns,remaining,item_id,left,successes,remaining_budget,rapid):
        following=_remaining_after(remaining,item_id,max(0,left-successes))
        ordinary=continuation(turns-1,following,item_id,False,remaining_budget)
        if not rapid or successes<=0 or successes<left:
            return ordinary
        weapon=pc_active_weapon(views[item_id],actor)
        profile=ranged_weapon_combat_profile(RangedWeaponId(weapon.value))
        # A Reload consumes an older Aim. Mandatory new Aim is legal as the
        # second action but cannot manufacture a same-turn third-action shot.
        choices=[ordinary]
        for bonus in (False,True):
            spec=shot_rows.get((item_id,bonus))
            if spec is None:continue
            _,_,target=spec
            if needs_aim(item_id,target):
                if can_aim(item_id):
                    choices.append(continuation(turns-1,following,item_id,False,remaining_budget,target))
                continue
            next_remaining=(_remaining_after(following,item_id,profile.reload.required_successes)
                if bonus or profile.reload.trigger is RangedReloadTrigger.AFTER_EVERY_SHOT else following)
            choices.append(sum(chance*(utility+continuation(turns-1,next_remaining,item_id,False,after))
                for utility,after,chance in attack_rows(item_id,bonus,remaining_budget,without_aim=True)))
        return max(choices)
    @lru_cache(maxsize=None)
    def continuation(turns,remaining,active,shield,remaining_budget,aimed_target=None):
        if turns<=0:return 0.0
        options=[]
        for item_id,view in views.items():
            weapon=pc_active_weapon(view,actor);shooting=weapon in PC_RANGED_WEAPONS
            left=_remaining_for(remaining,item_id)
            if shooting and left:
                if item_id in reload_tests:
                    value=sum(chance*after_reload(turns,remaining,item_id,left,successes,after,rapid_future)
                        for successes,after,chance in reload_rows(item_id,remaining_budget))
                    options.append(value)
                continue
            if not shield and can_restore[item_id]:
                options.append(continuation(turns-1,remaining,item_id,True,remaining_budget));continue
            for bonus in (False,True):
                spec=shot_rows.get((item_id,bonus))
                if spec is None:continue
                request,skill,target=spec
                profile=ranged_weapon_reload_profile(RangedWeaponId(weapon.value)) if shooting else None
                if shooting and needs_aim(item_id,target) and aimed_target!=target:
                    if can_aim(item_id):
                        options.append(continuation(turns-1,remaining,item_id,shield,remaining_budget,target))
                    continue
                next_remaining=(_remaining_after(remaining,item_id,profile.required_successes)
                    if shooting and (bonus or profile.trigger is RangedReloadTrigger.AFTER_EVERY_SHOT) else remaining)
                value=sum(chance*(utility+continuation(turns-1,next_remaining,item_id,
                        shield and can_keep_shield[item_id],after))
                    for utility,after,chance in attack_rows(item_id,bonus,remaining_budget,without_aim=True))
                options.append(value)
        return max(options,default=0.0)
    result=[]
    current_risk=incoming_risk(state) if incoming_risk is not None else 0.0
    for item_id,view in views.items():
        if item_id not in current_views:continue
        weapon=pc_active_weapon(view,actor);shooting=weapon in PC_RANGED_WEAPONS
        viewed_member=view.participant(actor)
        switch=item_id!=inventory.active_item_id
        cost=(max(0.0,incoming_risk(view)-current_risk) if incoming_risk is not None and switch else 0.0)
        if not _rapid_follow_up:
            from towr.domain.pc_careful_aim_advice import player_careful_aim_value
            aim = player_careful_aim_value(view, actor, assisted=not _future_turn)
            if aim is not None:
                target, value = aim
                result.append(PcTacticalChoice(actor,CombatActionKind.AIM,target,None,value-cost,
                    'careful_aim_and_next_attack',weapon_item_id=item_id))
        left=_remaining_for(remaining,item_id)
        if shooting and left:
            if item_id in current_reload_ids:
                reload_cost=(max(0.0,incoming_risk(reload_views[item_id])-current_risk)
                    if incoming_risk is not None else 0.0)
                value=sum(chance*after_reload(horizon,remaining,item_id,left,successes,after,rapid_now)
                    for successes,after,chance in reload_rows(item_id,budget,current=True))/horizon-reload_cost
                result.append(PcTacticalChoice(actor,CombatActionKind.IMPROVISE,actor,None,value,'reload_selected_weapon',weapon_item_id=item_id,ranged_reload=True))
            continue
        if (not _rapid_follow_up and viewed_member.shield is not None
                and viewed_member.shield.location is PcShieldLocation.DROPPED and can_restore[item_id]):
            value=continuation(horizon-1,remaining,item_id,True,budget)/horizon-cost
            result.append(PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,value,'restore_selected_weapon_shield',weapon_item_id=item_id));continue
        for bonus in (False,True):
            spec=shot_rows.get((item_id,bonus))
            if spec is None:continue
            request,skill,target=spec
            if shooting:
                from towr.domain.pc_aim_models import pc_ranged_needs_aim,pc_aim_target
                if pc_ranged_needs_aim(view,actor,target):
                    from towr.domain.pc_heavy_wound_models import restriction_sources
                    from towr.domain.injury_models import WoundRestriction
                    source=view.source.participant(actor).pc
                    if (source.awareness is not None and pc_aim_target(view,actor) == target
                            and not restriction_sources(viewed_member.injury,WoundRestriction.CANNOT_AIM)):
                        value=0.01+pc_attack_value(view,actor,target_id=target)[0]/2-cost
                        result.append(PcTacticalChoice(actor,CombatActionKind.AIM,target,None,value,
                            'aim_required_before_shot',weapon_item_id=item_id))
                    continue
            profile=ranged_weapon_reload_profile(RangedWeaponId(weapon.value)) if shooting else None
            next_remaining=(_remaining_after(remaining,item_id,profile.required_successes)
                if shooting and (bonus or profile.trigger is RangedReloadTrigger.AFTER_EVERY_SHOT) else remaining)
            value=sum(chance*(utility+continuation(horizon-1,next_remaining,item_id,
                    held_shield and can_keep_shield[item_id],after))
                for utility,after,chance in attack_rows(item_id,bonus,budget))/horizon-cost
            result.append(PcTacticalChoice(actor,CombatActionKind.ATTACK,target,None,value,'best_prepared_weapon_attack',weapon_item_id=item_id,ranged_bonus=bonus))
            if skill is Skill.MELEE and not bonus:
                from towr.domain.pc_talent_advice import pc_wild_eligible,pc_wild_test_variant
                if pc_wild_eligible(view,actor):
                    wild_request=pc_wild_test_variant(request,weapon,viewed_member.injury.conditions)
                    staggered=replace(viewed_member,injury=replace(viewed_member.injury,
                        conditions=viewed_member.injury.conditions.with_condition(Condition.STAGGERED)))
                    from towr.domain._pc_runtime_frame import pc_forecast_frame
                    after_price=pc_forecast_frame(view,party=tuple(staggered if m.actor_id==actor else m for m in view.party))
                    penalty=(max(0.0,incoming_risk(after_price)-incoming_risk(view)) if incoming_risk is not None else 0.0)
                    future={}
                    wild_value=0.0
                    for utility,after,chance in _distribution_request_value(view,actor,wild_request,skill,target,budget=budget):
                        if after not in future:
                            choices=ranged_action_choices(after_price,actor,_budget=after,_remaining=remaining,
                                _horizon=horizon-1,_future_turn=True)
                            future[after]=max((c.utility for c in choices),default=0.0)*(horizon-1)
                        wild_value+=chance*(utility+future[after])
                    wild_value=wild_value/horizon-cost-penalty
                    result.append(PcTacticalChoice(actor,CombatActionKind.ATTACK,target,None,wild_value,
                        'wild_prepared_weapon_attack',wild_attack=True,weapon_item_id=item_id))
    for item in inventory.items:
        if item.location is not PcItemLocation.DROPPED:continue
        view=pc_weapon_pickup_view(state,actor,item.id)
        if view is None:continue
        future=ranged_action_choices(view,actor,_budget=budget,_remaining=remaining,
            _horizon=horizon-1,_future_turn=True)
        score=max((choice.utility for choice in future),default=0.0)*(horizon-1)/horizon
        if incoming_risk is not None:score-=max(0.0,incoming_risk(view)-current_risk)
        result.append(PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,score,'recover_selected_weapon',weapon_item_id=inventory.active_item_id,pickup_item_id=item.id))
    # A ready Attack wins an exactly equal forecast against buying Reload
    # first. Otherwise source order would reload gun A while gun B is ready.
    return tuple(sorted(result,key=lambda choice:choice.ranged_reload))


def pc_help_mode_values(state,actor,skill,request,benefit,*,future_cache=None):
    """Value Help plus finite own continuation, charging only a chosen Trait.

    Ordinary Help is not a shot. An optional repeater bonus belongs to a
    Shooting Test, so its price is Reload3 even when that Test was Help.
    """
    from towr.domain.pc_melee_models import PC_RANGED_WEAPONS
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    from towr.domain.pc_heavy_wound_models import usable_weapon_hand
    member=state.participant(actor);weapon=pc_active_weapon(state,actor)
    if usable_weapon_hand(member) is None:return ()
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    if skill in (Skill.SHOOTING,Skill.THROWING) and actor_bound_to_chivalric_combat(state,actor):return ()
    if skill is Skill.SHOOTING and (weapon not in PC_RANGED_WEAPONS or member.ranged is None or not ranged_weapon_is_loaded(member.ranged)):return ()
    modes=(False,)
    if (skill is Skill.SHOOTING and not member.injury.conditions.has(Condition.DRAINED)
            and ranged_weapon_reload_profile(RangedWeaponId(weapon.value)).trigger is RangedReloadTrigger.AFTER_OPTIONAL_BONUS):modes=(False,True)
    horizon=min(3,max(1,state.source.max_rounds-state.round_state.round_number+1))
    remaining=_ranged_remaining(member)
    budget=initial_fate_budget(state,actor)
    cache={} if future_cache is None else future_cache
    def future(remaining,after):
        key=(actor,member.weapon_inventory.active_item_id,remaining,after,horizon-1,
            member.injury.conditions,member.weapon_hand,member.shield.location if member.shield is not None else None)
        if key not in cache:
            choices=ranged_action_choices(state,actor,_budget=after,_remaining=remaining,
                _horizon=horizon-1,_future_turn=True)
            cache[key]=max((choice.utility for choice in choices),default=0.0)*(horizon-1)
        return cache[key]
    values=[]
    for bonus in modes:
        test=request
        if bonus:
            modifier=ranged_weapon_reload_profile(RangedWeaponId(weapon.value)).optional_bonus_modifier()
            test=replace(test,dice_modifiers=(*test.dice_modifiers,modifier))
        after_test=(_remaining_after(remaining,member.weapon_inventory.active_item_id,
            ranged_weapon_reload_profile(RangedWeaponId(weapon.value)).required_successes) if bonus else remaining)
        value=sum(chance*(benefit(successes)+future(after_test,after))
            for successes,after,chance in pc_fate_branches(state,actor,skill,test,budget))/horizon
        values.append((bonus,value))
    return tuple(values)

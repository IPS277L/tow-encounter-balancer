"""Bounded, deterministic melee advice from public current battle facts.

Scores are simulator heuristics, not tabletop rules or extra Monte Carlo trials.
One defeated Minion is worth 1, a first Staggered is worth 0.5. Future wounds,
Fate rolls and other hidden outcomes are never inspected.
"""
from __future__ import annotations
from towr.domain.injury_models import injury_wound_count

from towr.domain.reload_models import ranged_weapon_is_loaded
from dataclasses import dataclass, field, replace
from functools import lru_cache
from math import comb
from typing import TYPE_CHECKING

from towr.domain.pc_medical_models import medical_effective_body
from towr.domain.condition_models import Condition
from towr.domain.test_models import DiceModifier, Skill, TestQuality, TestRequest, _expected_initial_roll_parameters
from towr.domain.turn_models import CombatActionKind, ManoeuvreKind
from towr.domain.pc_actor_models import pc_actor_npc_snapshot, _actor_query_operation, _actor_query_tactics

if TYPE_CHECKING:
    from towr.domain.pc_melee_models import PcHelpPolicy, PcMeleeScenario
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_potion_models import PcPotionSelection
    from towr.domain.pc_scarab_recover_models import PcScarabHealingSelection

SuccessDistribution = tuple[float, ...]


class _IncomingRiskMemo:
    """Reuse exact forecast evaluations during one selector invocation only.

    Forecast identity retains every state fact without hashing a whole journal.
    Strong references prevent Python from reusing a discarded forecast's ID.
    Distinct prepared states are intentionally not merged by selected fields.
    """

    def __init__(self, calculate):
        self._calculate = calculate
        self._forecasts = {}
        self._values = {}

    def __call__(self, forecast, target, protection_bonus=0, prone_removed=False,
                 stagger_removed=False, enhancement=None, stagger_added=False):
        key = (id(forecast), target, protection_bonus, prone_removed,
               stagger_removed, enhancement, stagger_added)
        if key not in self._values:
            self._forecasts[id(forecast)] = forecast
            self._values[key] = self._calculate(forecast, target, protection_bonus,
                prone_removed, stagger_removed, enhancement, stagger_added)
        return self._values[key]


@dataclass(frozen=True, slots=True)
class PcTacticalChoice:
    actor_id: str
    action: CombatActionKind
    target_id: str | None
    help_policy: PcHelpPolicy | None
    utility: float
    reason: str
    potion: PcPotionSelection | None = None
    wild_attack: bool = field(default=False,kw_only=True)
    weapon_item_id: str | None = field(default=None,kw_only=True)
    ranged_bonus: bool = field(default=False,kw_only=True)
    ranged_reload: bool = field(default=False,kw_only=True)
    pickup_item_id: str | None = field(default=None,kw_only=True)
    manoeuvre: ManoeuvreKind | None = field(default=None,kw_only=True)
    net_item_id: str | None = field(default=None,kw_only=True)
    net_release_target_id: str | None = field(default=None,kw_only=True)
    mount_attack: bool = field(default=False,kw_only=True)
    unarmed_attack: bool = field(default=False,kw_only=True)
    scarab_heal: PcScarabHealingSelection | None = field(default=None,kw_only=True)
    hammer_item_id: str | None = field(default=None,kw_only=True)
    music_item_id: str | None = field(default=None,kw_only=True)
    music_pickup: bool = field(default=False,kw_only=True)
    dispel_instance_id: str | None = field(default=None,kw_only=True)


@lru_cache(maxsize=4096)
def _binomial(dice: int, numerator: int) -> SuccessDistribution:
    p = numerator / 100
    return tuple(comb(dice, i) * p**i * (1-p)**(dice-i) for i in range(dice+1))


def _distribution(request: TestRequest) -> SuccessDistribution:
    if request.automatic_failure_rule_id is not None:
        return (1.0,)
    parameters = _expected_initial_roll_parameters(request)
    dice, threshold = parameters[5:7]
    grim = any(item.quality is TestQuality.GRIM for item in request.quality_modifiers)
    glorious = any(item.quality is TestQuality.GLORIOUS for item in request.quality_modifiers)
    locked = {lock.value for lock in request.reroll_locks}
    numerator = (threshold**2 if grim and not glorious else
        100-(10-threshold)**2 if glorious and not grim else threshold*10)
    if grim and not glorious:
        numerator += sum(value <= threshold for value in locked)*(10-threshold)
    elif glorious and not grim:
        numerator -= sum(value > threshold for value in locked)*threshold
    raw = _binomial(dice, numerator)
    if request.luckstone is not None:
        # A final lucky 10 spoils every rolled success. When no lucky die
        # shows 10, each die retains its ordinary final-face distribution.
        lucky = request.luckstone.count
        final_ten = 10
        if grim and not glorious:
            final_ten += sum(value not in locked for value in range(1, threshold+1))
            if threshold == 10 and 10 not in locked:
                final_ten -= 10
        elif glorious and not grim:
            final_ten += sum(value not in locked for value in range(threshold+1, 11))
            if threshold < 10 and 10 not in locked:
                final_ten -= 10
        good = numerator - (final_ten if threshold == 10 else 0)
        safe_failure = 100 - final_ten - good
        ordinary = _binomial(dice-lucky, numerator)
        safe_lucky = tuple(comb(lucky, index) * (good/100)**index
            * (safe_failure/100)**(lucky-index) for index in range(lucky+1))
        combined = [0.0] * (dice+1)
        combined[0] = 1 - ((100-final_ten)/100)**lucky
        for ordinary_successes, probability in enumerate(ordinary):
            for lucky_successes, safe_probability in enumerate(safe_lucky):
                combined[ordinary_successes+lucky_successes] += probability*safe_probability
        raw = tuple(combined)
    delta = sum(item.amount for item in request.success_modifiers)
    if not delta:
        return raw
    values = [0.0] * (max(0, dice+delta)+1)
    for successes, probability in enumerate(raw):
        values[max(0, successes+delta)] += probability
    return tuple(values)


@lru_cache(maxsize=8192)
def _impact_value(attack: SuccessDistribution, protection: SuccessDistribution,
                  damage: int, resilience: int, multiplier: int,
                  staggered: bool, defenceless: bool = False, defensive_stance: bool = False,
                  defender_wins_ties: bool = False) -> float:
    """Expected immediate Minion progress, or Wound pressure for defence advice."""
    total = 0.0
    if defensive_stance:
        total -= .5*sum(probability*sum(protection[
            successes if defender_wins_ties and successes else successes+1:])
            for successes,probability in enumerate(attack))
    for successes, probability in enumerate(attack):
        if not successes:
            continue
        for opposed, other in enumerate(protection):
            if opposed > successes or defender_wins_ties and opposed == successes:
                break
            wound = defenceless or damage+(successes-opposed)*multiplier > resilience
            total += probability*other*(1.0 if wound or staggered else 0.5)
    return total


def stagger_attack_value(attack: SuccessDistribution, protection: SuccessDistribution,
        staggered: bool, defender_wins_ties: bool = False) -> float:
    """An Unarmed hit keeps its special impact, including against Defenceless."""
    return (1.0 if staggered else .5)*sum(probability*sum(protection[:successes+int(not defender_wins_ties)])
        for successes,probability in enumerate(attack) if successes)


def validate_automatic_combat_scenario(scenario: PcMeleeScenario) -> None:
    from towr.domain.pc_melee_models import PcMeleePolicy, PC_RANGED_WEAPONS
    from towr.domain.resolution_models import TargetInjuryPolicy
    if not any(member.policy is PcMeleePolicy.AUTOMATIC_COMBAT for member in scenario.party):
        return
    from towr.domain.pc_melee_models import PcMeleeWeapon
    supported=(PcMeleeWeapon.PISTOL,PcMeleeWeapon.REPEATER_PISTOL,PcMeleeWeapon.REPEATER_HANDBOW)
    if scenario.battlefield is None and (not scenario.facts.all_opponents_close or scenario.short_range_opening is not None
            or any(member.pc.weapon in PC_RANGED_WEAPONS and member.pc.weapon not in supported for member in scenario.party)):
        raise ValueError('automatic combat requires all-Close melee or supported one-handed ranged weapons')
    def protection_count(definition):
        source=definition.generated_components
        natural=getattr(definition,'natural_combat',None)
        if source is None or natural is not None and not natural.usable_hands:return 1
        return 2+int(source.endurance is not None)+int(source.support is not None and source.support.now_you_see_me)

    from towr.domain.pc_book_npc_test_sources import book_theft_weapon_source
    if any(enemy.definition.injury_policy not in (TargetInjuryPolicy.MINION,TargetInjuryPolicy.BRUTE,
                TargetInjuryPolicy.MONSTROSITY,TargetInjuryPolicy.CHAMPION)
            or enemy.definition.injury_policy is TargetInjuryPolicy.CHAMPION
                and enemy.definition.generated_components is None
            or enemy.definition.generated_components is None and len(enemy.definition.attacks) != 1
            or (enemy.definition.attacks[0].skill not in (Skill.MELEE,Skill.BRAWN)
                and not (enemy.definition.attacks[0].skill is Skill.SHOOTING
                    and enemy.definition.generated_components is not None
                    and enemy.definition.generated_components.ranged is not None)
                and not (enemy.definition.attacks[0].skill is Skill.THROWING
                    and enemy.definition.generated_components is not None
                    and enemy.definition.generated_components.throwing is not None))
            or len(enemy.definition.protection) != protection_count(enemy.definition)
            or enemy.definition.protection[0].skill not in (Skill.ATHLETICS, Skill.DEFENCE, Skill.MELEE)
            for enemy in scenario.npc_sources
            if book_theft_weapon_source(scenario,enemy.state.actor_id,enemy.definition) is None):
        raise ValueError('automatic tactics require ordinary single-Attack Profile NPCs or complete generated NPC sources')
    if any(member.wizard is not None for member in scenario.party):
        if scenario.facts.daylight_confirmed is not True or (scenario.facts.can_leave_zone and scenario.battlefield is None) or any(not enemy.definition.source_rule_id.startswith('authored:')
                for enemy in scenario.npc_sources):
            raise ValueError('PC magic requires the closed numeric/generated Minion scene')


def _select_pc_tactic_without_music(state: PcMeleeState, actor_id: str | None = None) -> PcTacticalChoice:
    """Reevaluate Attack, standard Recover and exact-Test Help, without RNG.

    Later allies are considered only from present facts. A forward-only memoized
    plan avoids intentionally sending Attack Help to an ally currently planning
    Help/Recover. Actual future changes may still leave the bonus unused.
    """
    from towr.domain.pc_melee_models import PcMeleePolicy, PcHelpPolicy, PcHelpTarget
    from towr.domain.pc_melee_result_models import (
        _pc_test, _pc_recover_needed, pc_melee_action_id, pc_protection_skill,
    )
    from towr.domain.pc_help_models import eligible_pc_help_beneficiary, build_pc_test_help
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
    from towr.domain.pc_ally_recover_models import pc_recover_removable
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    from towr.domain.pc_weapon_models import pc_weapon_damage, pc_weapon_attack_modifiers, pc_weapon_test_modifiers
    from towr.domain.pc_armour_models import advised_weapon_damage_modifiers as pc_weapon_damage_modifiers
    from towr.domain.pc_npc_ability_models import (pc_npc_allows_enemy_higher_ground,
        pc_npc_attack_modifiers, pc_npc_damage_modifiers, pc_npc_damage_profile, pc_npc_outnumbering_modifier)
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    from towr.domain.pc_npc_grudge_models import pc_npc_grudge_melee_modifiers
    from towr.domain.pc_shield_models import pc_shield_resilience
    from towr.domain.injury_models import WoundRestriction
    from towr.domain.pc_heavy_wound_models import restriction_sources
    from towr.domain.pc_potion_models import (pc_effective_definition, potion_options, enhance_pc_definition,
        pc_potion_horizon, pc_potion_skill_gain)
    from towr.domain.potion_models import ConsumableKind
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_battlefield_movement_models import (
        pc_battlefield_attack_available, pc_battlefield_allows_outnumbering,
    )

    actor_id = actor_id or state.round_state.active_turn.actor_id
    from towr.domain.pc_rapid_reload_models import rapid_reload_committed_tactic
    rapid = rapid_reload_committed_tactic(state, actor_id)
    if rapid is not None:
        return rapid
    from towr.domain.pc_weapon_inventory import pending_pc_weapon_swap
    swap=pending_pc_weapon_swap(state,actor_id)
    if swap is not None:
        return swap.intent
    from towr.domain.pc_generated_talents import pending_wild_attack
    committed = pending_wild_attack(state)
    if committed is not None and committed.actor_id == actor_id and committed.intent is not None:
        return committed.intent
    from towr.domain.pc_talent_advice import (pc_has_combat_talent,pc_wild_eligible,
        pc_wild_test_variant,pc_test_distribution)
    from towr.domain.pc_musician_effect_models import pc_attack_defender_wins_tie
    unavailable = (*state.round_state.completed_turn_entity_ids, *state.round_state.excluded_turn_entity_ids)
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.turn_models import CombatSide
    enemies = pc_combatant_actor_ids(state, CombatSide.OPPOSITION)
    plans: dict[str, PcTacticalChoice] = {}
    attacks: dict[tuple[str, int, str | None, bool, str | None, bool], tuple[float, str | None]] = {}
    help_continuations={}

    def test(actor: str, skill: Skill, focus=None) -> TestRequest:
        return _pc_test(state, actor, pc_melee_action_id(state, actor)+':attack', skill,focus_actor_id=focus)

    def best_attack(actor: str, extra: int = 0, enhancement: str | None = None,
                    wild: bool = False, weapon_item_id=None, ranged_bonus=False) -> tuple[float, str | None]:
        from towr.domain.pc_mount_attack_models import pc_mount_primary_needed
        if weapon_item_id is None and pc_mount_primary_needed(state,actor):
            return 0.0,None  # The unavailable rider weapon supplies no imaginary Attack.
        from towr.domain.pc_ranged_advice import pc_attack_value
        from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
        inventory=medical_effective_body(state,actor).weapon_inventory
        item_key=(inventory.active_item_id if weapon_item_id is None and inventory is not None
            else weapon_item_id)
        key = (actor, extra, enhancement, wild, item_key, ranged_bonus)
        if key in attacks:
            return attacks[key]
        view=state
        if weapon_item_id is not None:
            view=pc_weapon_inventory_view(state,actor,weapon_item_id)
            if view is None:
                attacks[key]=(0.0,None)
                return attacks[key]
        from towr.domain.pc_melee_models import PC_THROWING_WEAPONS
        from towr.domain.pc_melee_result_models import pc_attack_skill
        if (pc_attack_skill(view,actor) in (Skill.BRAWN,Skill.THROWING) or state.source.participant(actor).pc.ranged is not None
                or state.source.participant(actor).pc.weapon in PC_THROWING_WEAPONS):
            attacks[key]=pc_attack_value(view,actor,extra=extra,enhancement=enhancement,
                wild=wild,bonus=ranged_bonus)
            return attacks[key]
        pc, member = pc_effective_definition(view, actor), view.participant(actor)
        if enhancement is not None:
            pc = enhance_pc_definition(pc, enhancement)
            from towr.domain.pc_armour_models import pc_effective_armour_ratings
            pc=pc_effective_armour_ratings(state.source.participant(actor),pc)
        weapon = pc_active_weapon(view, actor)
        from towr.domain.pc_weapon_inventory import pc_attack_weapon_use,pc_weapon_target_modifiers
        from towr.domain.weapon_effect_preparation import weapon_damage_preparation
        from towr.domain.attack_models import DamageImpactSpec,effective_damage_modifiers,effective_ignores_armour
        best = (0.0, None)
        from towr.domain.pc_battlefield_movement_models import _enemies
        for enemy_id in _enemies(state, actor):
            if enemy_id not in enemies or not pc_battlefield_attack_available(state,actor,enemy_id):
                continue
            enemy = pc_actor_npc_snapshot(state, enemy_id)
            modifiers = []
            if pc_battlefield_allows_outnumbering(state,actor,target_id=enemy_id):
                modifiers.append(DiceModifier('RULE-COMBAT-007:outnumbering', 1))
            if enemy.state.injury.conditions.has(Condition.PRONE) and pc_npc_allows_enemy_higher_ground(enemy.definition):
                modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground', 1))
            use=pc_attack_weapon_use(view,actor,enemy_id)
            if use is None:
                continue
            modifiers.extend(pc_weapon_target_modifiers(use,enemy.state.injury.conditions,
                target_mounted=pc_is_mounted(view,enemy_id)))
            if extra:
                modifiers.append(DiceModifier('tactics:prospective-help', extra))
            request = _pc_test(view, actor, pc_melee_action_id(view, actor)+':attack', Skill.MELEE, tuple(modifiers),weapon_use=use,attack=True,focus_actor_id=enemy_id)
            if enhancement is not None:
                request = replace(request, profile=pc.melee_profile)
            request, _ = build_pc_test_help(state, actor, Skill.MELEE, request)
            from towr.domain.pc_night_dweller_models import night_dweller_forecast_test
            request = night_dweller_forecast_test(view,actor,enemy_id,Skill.MELEE,request,member.injury.conditions)
            from towr.domain.pc_necromancy_models import vanhel_melee_test
            request = vanhel_melee_test(view, actor, request)
            from towr.domain.pc_my_will_be_done_models import my_will_melee_test
            request=my_will_melee_test(view,actor,request)
            if wild:
                request = pc_wild_test_variant(request,weapon,member.injury.conditions,
                    weapon_use=use,talents=state.source.participant(actor).talents)
            from towr.domain.swarm_models import is_swarm_injury,swarm_progress_value
            if is_swarm_injury(enemy.state.injury):
                value=swarm_progress_value(enemy.state.injury,pc_test_distribution(state,actor,Skill.MELEE,request))
                if best[1] is None or value > best[0]+1e-12:
                    best = (value,enemy_id)
                continue
            from towr.domain.pc_generated_equipment import npc_protection_test
            profile,protection = npc_protection_test(state,enemy_id,actor,'tactics:protection')
            from towr.domain.pc_melee_models import PcTwoHandedGrip
            damage = pc_weapon_damage(weapon, pc.strength,
                two_handed=member.weapon_hand is PcTwoHandedGrip.BOTH)
            from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
            prepared=weapon_damage_preparation(use,pc.strength,enemy.state.current_resilience,
                actor_mounted=pc_is_mounted(view,actor),
                enchanted_item_ids=pc_prayer_enchanted_item_ids(view,use))
            impact=DamageImpactSpec(prepared.damage,enemy.state.current_resilience,
                ignores_armour=prepared.ignores_armour,
                damage_modifiers=prepared.modifiers,magical_source=prepared.magical_source)
            from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
            impact=pc_faith_weapon_impact(view,use,enemy_id,impact)
            from towr.domain.pc_rust_models import rust_weapon_impact
            impact=rust_weapon_impact(view,use,impact)
            base=damage.base+sum(mod.amount for mod in effective_damage_modifiers(impact))
            resistance=(impact.resilience.without_armour if effective_ignores_armour(impact)
                else impact.resilience.total)
            defenceless = enemy.state.injury.conditions.has(Condition.DEFENCELESS)
            from towr.domain.pc_generated_talents import actor_stagger_removable, has_generated_talent
            from towr.domain.generated_npc_models import TalentId
            stance = (not defenceless and profile.skill is Skill.DEFENCE
                and not wild and not member.injury.conditions.has(Condition.STAGGERED)
                and has_generated_talent(enemy.definition,TalentId.DEFENSIVE_STANCE)
                and actor_stagger_removable(view,enemy_id))
            value = _impact_value(pc_test_distribution(state,actor,Skill.MELEE,request), (1.0,) if defenceless else _distribution(protection),
                base, resistance, damage.success_multiplier,
                enemy.state.injury.conditions.has(Condition.STAGGERED), defenceless,stance,
                defender_wins_ties=pc_attack_defender_wins_tie(view,actor,enemy_id,Skill.MELEE,profile.skill))
            if best[1] is None or value > best[0]+1e-12:
                best = (value, enemy_id)
        attacks[key] = best
        return best

    def calculate_incoming_risk(forecast, target: str, protection_bonus: int,
                      prone_removed: bool, stagger_removed: bool,
                      enhancement: str | None, stagger_added: bool) -> float:
        # NPC target order is a source fact. Future deaths/target changes are not
        # anticipated. Prospective Protection Help applies to ONE exact Test.
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.injury_models import injury_is_defeated
        first = next((actor for actor in forecast.source.enemy_target_priority
            if not injury_is_defeated(pc_actor_injury(forecast,actor))), None)
        if target != first:
            return 0.0
        member = forecast.participant(target)
        target_conditions = member.injury.conditions
        if stagger_added:
            target_conditions = target_conditions.with_condition(Condition.STAGGERED)
        if stagger_removed:
            target_conditions = target_conditions.without_condition(Condition.STAGGERED)
        if prone_removed:
            target_conditions = target_conditions.without_condition(Condition.PRONE)
        value = 0.0
        from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
        from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile
        incoming = tuple(enemy for enemy in enemies if enemy not in unavailable
            and (pc_selected_npc_attack_profile(forecast,enemy).skill is not Skill.SHOOTING
                or (pc_npc_ranged_weapon(forecast,enemy) is not None
                    and ranged_weapon_is_loaded(pc_npc_ranged_weapon(forecast,enemy)))))
        for enemy_id in incoming:
            if not pc_battlefield_attack_available(forecast,enemy_id,target):
                continue
            enemy = pc_actor_npc_snapshot(forecast, enemy_id)
            attack = pc_selected_npc_attack_profile(forecast,enemy_id)
            from towr.domain.pc_npc_source_registry import pc_npc_creature_source
            creature = pc_npc_creature_source(forecast,enemy_id)
            from towr.domain.pc_npc_weapon_inventory import _source_strength
            if attack.skill is Skill.SHOOTING:
                from towr.domain.pc_generated_ranged_advice import (
                    pc_close_shooting_protection,npc_repeater_bonus)
                from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
                from towr.domain.ranged_weapon_profiles import (RangedWeaponId,
                    ranged_weapon_reload_profile,REPEATER_SHOOTING_BONUS_RULE_ID)
                modifiers = list(pc_npc_attack_modifiers(enemy.definition,enemy.state.injury.conditions,
                    target_conditions=target_conditions,attacker_wounds=injury_wound_count(enemy.state.injury),skill=Skill.SHOOTING))
                if target_conditions.has(Condition.PRONE):
                    modifiers.append(DiceModifier('RULE-HEALTH-008:prone-shooting',-1))
                modifiers.extend(pc_npc_distraction_test_modifiers(forecast,enemy_id,target))
                dice,qualities=pc_ongoing_test_modifiers(forecast,enemy_id,Skill.SHOOTING)
                from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
                body_dice,body_quality=npc_champion_test_modifiers(forecast,enemy_id,Skill.SHOOTING,attack=True)
                modifiers.extend(dice)
                modifiers.extend(body_dice)
                qualities=tuple(dict.fromkeys((*qualities,*body_quality)))
                if enemy.state.injury.conditions.has(Condition.DRAINED):
                    modifiers=[m for m in modifiers if m.amount <= 0]
                from towr.domain.pc_npc_potion_models import npc_enhanced_profile,npc_potion_bonus
                attacker=TestRequest('tactics:incoming-shooting',npc_enhanced_profile(forecast,enemy_id,attack.skill,attack.test_profile),
                    tuple(modifiers),qualities)
                from towr.domain.pc_arcane_sight_models import arcane_sight_ranged_test
                attacker = arcane_sight_ranged_test(forecast,enemy_id,attacker)
                bonus=protection_bonus if enemy_id==incoming[0] else 0
                skill,defender=pc_close_shooting_protection(forecast,target,enemy_id,
                    pc_melee_action_id(forecast,enemy_id)+':protection',conditions=target_conditions,
                    extra_dice=bonus,enhancement=enhancement)
                resilience=pc_shield_resilience(forecast,target)
                if enhancement=='toughness':
                    resilience=replace(resilience,toughness=resilience.toughness+1)
                defenceless=target_conditions.has(Condition.DEFENCELESS)
                if npc_repeater_bonus(forecast,enemy_id,attacker,None if defenceless else defender,target,
                        target_conditions=target_conditions,resilience=resilience,defender_skill=skill):
                    profile=ranged_weapon_reload_profile(pc_npc_ranged_weapon(forecast,enemy_id).weapon_id)
                    attacker=replace(attacker,dice_modifiers=(*attacker.dice_modifiers,
                        DiceModifier(REPEATER_SHOOTING_BONUS_RULE_ID,profile.optional_shooting_bonus_dice)))
                from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
                from towr.domain.weapon_effect_preparation import weapon_damage_preparation
                from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
                from towr.domain.pc_rust_models import rust_weapon_impact
                from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
                from towr.domain.attack_models import DamageImpactSpec,effective_damage_modifiers,effective_ignores_armour
                use=(npc_attack_weapon_use(forecast,enemy_id,target) if creature is not None else None)
                if use is None:
                    impact=DamageImpactSpec(attack.damage,resilience,ignores_armour=attack.ignores_armour)
                else:
                    prepared=weapon_damage_preparation(use,_source_strength(creature,forecast,enemy_id),resilience,
                        actor_mounted=pc_is_mounted(forecast,enemy_id),
                        enchanted_item_ids=pc_prayer_enchanted_item_ids(forecast,use))
                    impact=DamageImpactSpec(prepared.damage,resilience,ignores_armour=prepared.ignores_armour,
                        damage_modifiers=prepared.modifiers,magical_source=prepared.magical_source)
                impact=pc_faith_weapon_impact(forecast,use,target,impact)
                impact=rust_weapon_impact(forecast,use,impact)
                resistance=resilience.without_armour if effective_ignores_armour(impact) else resilience.total
                base=impact.damage.base+sum(row.amount for row in effective_damage_modifiers(impact))
                value+=_impact_value(_distribution(attacker),(1.0,) if defenceless else
                    pc_test_distribution(forecast,target,skill,defender,include_policy=True),
                    base,resistance,impact.damage.success_multiplier,
                    target_conditions.has(Condition.STAGGERED),defenceless,
                    defender_wins_ties=pc_attack_defender_wins_tie(forecast,enemy_id,target,attack.skill,skill))
                continue
            from towr.domain.pc_generated_talents import wild_attack_available,WILD_ATTACK_RULE_ID
            from towr.domain.test_models import QualityModifier
            wild = attack.skill is Skill.MELEE and wild_attack_available(enemy.definition,enemy.state.injury.conditions)
            attack_conditions = (enemy.state.injury.conditions.with_condition(Condition.STAGGERED)
                if wild else enemy.state.injury.conditions)
            modifiers = []
            if attack.skill is not Skill.THROWING and target_conditions.has(Condition.PRONE):
                modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground', 1))
            if attack.skill is not Skill.THROWING and pc_battlefield_allows_outnumbering(forecast,enemy_id,target_id=target):
                modifiers.append(pc_npc_outnumbering_modifier(enemy.definition))
            modifiers.extend(pc_npc_attack_modifiers(enemy.definition, attack_conditions,
                target_conditions=target_conditions, attacker_wounds=injury_wound_count(enemy.state.injury),skill=attack.skill))
            from towr.domain.pc_generated_equipment import generated_attack_modifiers
            from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
            npc_use=(npc_attack_weapon_use(forecast,enemy_id,target) if creature is not None else None)
            modifiers.extend(generated_attack_modifiers(enemy.definition,attack_conditions,
                target_conditions,target_mounted=pc_is_mounted(forecast,target),weapon_use=npc_use))
            modifiers.extend(pc_npc_grudge_melee_modifiers(forecast, enemy_id, target))
            from towr.domain.pc_hatred_models import pc_hatred_melee_modifiers
            modifiers.extend(pc_hatred_melee_modifiers(forecast,enemy_id,target,attack.skill))
            modifiers.extend(pc_npc_distraction_test_modifiers(forecast, enemy_id, target))
            if enemy.state.injury.conditions.has(Condition.DRAINED):
                modifiers = [modifier for modifier in modifiers if modifier.amount <= 0]
            from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
            from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
            body_dice,body_quality=npc_champion_test_modifiers(forecast,enemy_id,attack.skill,attack=True)
            from towr.domain.pc_npc_potion_models import npc_enhanced_profile,npc_potion_bonus
            attacker = TestRequest('tactics:incoming', npc_enhanced_profile(forecast,enemy_id,attack.skill,attack.test_profile),
                (*modifiers,*pc_ongoing_test_modifiers(forecast,enemy_id,attack.skill)[0],*body_dice),
                (*((QualityModifier(WILD_ATTACK_RULE_ID,TestQuality.GLORIOUS),) if wild else ()),*body_quality))
            if attack.skill is Skill.THROWING:
                from towr.domain.pc_arcane_sight_models import arcane_sight_ranged_test
                attacker = arcane_sight_ranged_test(forecast,enemy_id,attacker)
            if attack.skill is Skill.BRAWN and forecast.source.participant(target).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
                from towr.domain.pc_generated_ranged_advice import pc_brawn_protection
                skill,_=pc_brawn_protection(forecast,target,pc_melee_action_id(forecast,enemy_id)+':protection')
            else:
                skill = pc_protection_skill(member, attack.skill)
            bonus = protection_bonus if enemy_id == incoming[0] else 0
            defender = _pc_test(forecast, target, pc_melee_action_id(forecast, enemy_id)+':protection', skill,
                (DiceModifier('tactics:prospective-help', bonus),) if bonus else (),oppose_attack=True,
                incoming_attack_skill=attack.skill,focus_actor_id=enemy_id)
            if enhancement is not None:
                pc = pc_effective_definition(forecast, target)
                pc = enhance_pc_definition(pc, enhancement)
                from towr.domain.pc_armour_models import pc_effective_armour_ratings
                pc=pc_effective_armour_ratings(forecast.source.participant(target),pc)
                profile = {Skill.MELEE: pc.melee_profile, Skill.DEFENCE: pc.defence_profile,
                    Skill.ATHLETICS: pc.athletics_profile, Skill.ENDURANCE: pc.endurance_profile}[skill]
                defender = replace(defender, profile=profile)
            defender, _ = build_pc_test_help(forecast, target, skill, defender)
            if stagger_removed or stagger_added:
                weapon = pc_active_weapon(forecast, target)
                old = pc_weapon_test_modifiers(weapon, skill, member.injury.conditions)
                new = pc_weapon_test_modifiers(weapon, skill, target_conditions)
                if member.injury.conditions.has(Condition.DRAINED):
                    new = tuple(modifier for modifier in new if modifier.amount <= 0)
                defender = replace(defender, dice_modifiers=tuple(modifier for modifier in defender.dice_modifiers
                    if modifier.rule_id not in {item.rule_id for item in old})+new)
            damage = attack.damage if creature is not None else pc_npc_damage_profile(enemy.definition, unopposed=False)
            from towr.domain.pc_hammerhand_models import selected_hammerhand_effect,hammerhand_impact
            hammerhand=selected_hammerhand_effect(forecast,enemy_id,npc_use)
            if hammerhand is not None:
                resilience=pc_shield_resilience(forecast,target)
                impact=hammerhand_impact(hammerhand,enemy_id,npc_use,
                    _source_strength(creature,forecast,enemy_id),resilience)
                from towr.domain.pc_rust_models import rust_weapon_impact
                from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
                from towr.domain.attack_models import effective_damage_modifiers
                impact=pc_faith_weapon_impact(forecast,npc_use,target,impact)
                impact=rust_weapon_impact(forecast,npc_use,impact)
                value+=_impact_value(_distribution(attacker),
                    (1.0,) if target_conditions.has(Condition.DEFENCELESS) else pc_test_distribution(forecast,target,skill,defender),
                    impact.damage.base+sum(row.amount for row in effective_damage_modifiers(impact)),
                    resilience.total+int(enhancement=='toughness'),impact.damage.success_multiplier,
                    target_conditions.has(Condition.STAGGERED),target_conditions.has(Condition.DEFENCELESS),
                    defender_wins_ties=pc_attack_defender_wins_tie(forecast,enemy_id,target,attack.skill,skill))
                continue
            if damage is None:
                if attack.skill is Skill.THROWING and npc_use is not None:
                    from towr.domain.pc_weapon_area_models import throwing_special_value
                    special=throwing_special_value(forecast,enemy_id,target,npc_use.kind,_distribution(attacker),
                        (1.0,) if target_conditions.has(Condition.DEFENCELESS) else pc_test_distribution(forecast,target,skill,defender))
                    if special is not None:
                        value+=max(0.0,special)
                    continue
                if attack.condition_impact is not None and attack.condition_impact.condition is Condition.STAGGERED:
                    value+=stagger_attack_value(_distribution(attacker),
                        (1.0,) if target_conditions.has(Condition.DEFENCELESS) else pc_test_distribution(forecast,target,skill,defender),
                        target_conditions.has(Condition.STAGGERED),
                        defender_wins_ties=pc_attack_defender_wins_tie(forecast,enemy_id,target,attack.skill,skill))
                continue
            resilience=pc_shield_resilience(forecast,target)
            from towr.domain.attack_models import DamageImpactSpec,effective_damage_modifiers,effective_ignores_armour
            if npc_use is None:
                impact=DamageImpactSpec(damage,resilience,ignores_armour=attack.ignores_armour,
                    damage_modifiers=pc_npc_damage_modifiers(enemy.definition))
            else:
                from towr.domain.weapon_effect_preparation import weapon_damage_preparation
                from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
                prepared=weapon_damage_preparation(npc_use,_source_strength(creature,forecast,enemy_id),resilience,
                    actor_mounted=pc_is_mounted(forecast,enemy_id),
                    enchanted_item_ids=pc_prayer_enchanted_item_ids(forecast,npc_use))
                impact=DamageImpactSpec(prepared.damage,resilience,ignores_armour=prepared.ignores_armour,
                    damage_modifiers=prepared.modifiers,magical_source=prepared.magical_source)
            from towr.domain.pc_rust_models import rust_weapon_impact
            from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
            impact=pc_faith_weapon_impact(forecast,npc_use,target,impact)
            impact=rust_weapon_impact(forecast,npc_use,impact)
            base=impact.damage.base+sum(row.amount for row in effective_damage_modifiers(impact))
            resistance=resilience.without_armour if effective_ignores_armour(impact) else resilience.total
            from towr.domain.generated_npc_models import TalentId
            from towr.domain.pc_heavy_wound_models import has_ongoing_condition
            from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
            stance = (attack.skill is Skill.MELEE and skill is Skill.DEFENCE and target_conditions.has(Condition.STAGGERED)
                and not has_ongoing_condition(member.injury,Condition.STAGGERED)
                and not attack_conditions.has(Condition.STAGGERED)
                and pc_has_combat_talent(forecast,target,TalentId.DEFENSIVE_STANCE)
                and Condition.STAGGERED not in pc_prayer_ongoing_conditions(forecast,target))
            value += _impact_value(_distribution(attacker), pc_test_distribution(forecast,target,skill,defender), base,
                resistance+int(enhancement == 'toughness'), impact.damage.success_multiplier,
                target_conditions.has(Condition.STAGGERED), defensive_stance=stance,
                defender_wins_ties=pc_attack_defender_wins_tie(forecast,enemy_id,target,attack.skill,skill))
        return value

    risk_memo = _IncomingRiskMemo(calculate_incoming_risk)

    def incoming_risk(target: str, protection_bonus: int = 0,
                      prone_removed: bool = False, stagger_removed: bool = False,
                      enhancement: str | None = None, stagger_added: bool = False, view=None) -> float:
        return risk_memo(state if view is None else view,target,protection_bonus,
            prone_removed,stagger_removed,enhancement,stagger_added)

    def plan(actor: str) -> PcTacticalChoice:
        if actor in plans:
            return plans[actor]
        member = medical_effective_body(state,actor)
        if state.battlefield is not None and member.injury.conditions.has(Condition.BROKEN):
            from towr.domain.pc_broken_battlefield_models import pc_broken_must_leave_zone
            unsafe=pc_broken_must_leave_zone(state,actor)
            choice=PcTacticalChoice(actor,CombatActionKind.MANOEUVRE if unsafe else CombatActionKind.RECOVER,
                actor,None,0.0,'broken_move_to_safety' if unsafe else 'broken_recover_in_safe_zone',
                manoeuvre=ManoeuvreKind.RUN if unsafe else None)
            plans[actor]=choice
            return choice
        from towr.domain.pc_heavy_wound_models import usable_weapon_hand,usable_hands
        from towr.domain.pc_backup_weapon_models import pc_preferred_weapon_hand
        from towr.domain.pc_magic_models import magic_hand
        casting_with_unusable_weapon = (state.source.participant(actor).wizard is not None
            and magic_hand(state,actor) is not None and usable_weapon_hand(member) is None
            and pc_preferred_weapon_hand(state,actor) is None)
        from towr.domain.pc_mount_attack_models import pc_mount_primary_needed
        mount_needed=pc_mount_primary_needed(state,actor)
        from towr.domain.pc_weapon_inventory import pc_weapon_swap_hand
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        alternative_available = (usable_weapon_hand(member) is None
            and any(item.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED)
                and item.id != member.weapon_inventory.active_item_id
                and pc_weapon_swap_hand(state,actor,item.id) is not None
                for item in member.weapon_inventory.items))
        needs_recover = _pc_recover_needed(member,
            unarmed_available=state.source.participant(actor).pc.brawn is not None or alternative_available
            ) and not casting_with_unusable_weapon and not mount_needed
        active=member.weapon_inventory.active
        if (active is not None and active.location is WeaponItemLocation.CARRIED
                and not any(member.injury.conditions.has(condition) for condition in (Condition.PRONE,Condition.STAGGERED))):
            if pc_weapon_swap_hand(state,actor,active.id) is not None:
                needs_recover=False  # Drawing a carried implement is not paid pickup.
        ranged_actor=state.source.participant(actor).pc.ranged is not None
        from towr.domain.pc_melee_models import PC_THROWING_WEAPONS
        net_actor=state.source.participant(actor).pc.weapon in PC_THROWING_WEAPONS
        from towr.domain.pc_mount_attack_models import pc_best_mount_attack,available_pc_attack_mount
        mount_value,mount_target=pc_best_mount_attack(state,actor)
        if casting_with_unusable_weapon:
            choice = PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,0.0,'weapon_grip_unavailable')
        elif needs_recover:
            choice = PcTacticalChoice(actor, CombatActionKind.RECOVER, actor, None, 1.0, 'restore_own_combat_readiness')
        else:
            score, target = best_attack(actor)
            choice = (PcTacticalChoice(actor, CombatActionKind.ATTACK, target, None, score, 'best_immediate_attack')
                if target is not None else PcTacticalChoice(actor, CombatActionKind.RECOVER,actor,None,0.0,'no_available_attack'))

        def choose_mount():
            nonlocal choice
            if mount_target is None:
                return
            from towr.domain.pc_mount_models import CombatMount
            rider_value=choice.utility
            if choice.action is CombatActionKind.ATTACK and not choice.mount_attack:
                from towr.domain.pc_fight_as_one_models import pc_fight_as_one_advice_value
                followup=pc_fight_as_one_advice_value(state,actor,choice.target_id)
                if followup is not None:rider_value+=followup
                elif available_pc_attack_mount(state,actor).mount is CombatMount.DEMIGRYPH:
                    rider_value += pc_best_mount_attack(state,actor,grim=True)[0]
            unavailable=(usable_weapon_hand(member) is None and pc_preferred_weapon_hand(state,actor) is None)
            if (mount_value > rider_value+1e-12 or unavailable and choice.action is CombatActionKind.RECOVER
                    and choice.potion is None and choice.pickup_item_id is None):
                choice=PcTacticalChoice(actor,CombatActionKind.ATTACK,mount_target,None,mount_value,
                    'use_actual_mount_ability',mount_attack=True)

        choose_mount()
        from towr.domain.pc_oath_models import oath_allows_pc_choice
        if not oath_allows_pc_choice(state, actor, choice):
            choice = PcTacticalChoice(actor, CombatActionKind.RECOVER, actor, None, 0.0, 'respect_oath')

        if net_actor and needs_recover and not member.injury.conditions.has(Condition.PRONE):
            # A deployed physical Net is not a dropped held weapon. Ordinary
            # Recover cannot return it from a distant target or a binding.
            choice=PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,0.0,
                'recover_without_available_net')

        if ranged_actor:
            # Weapon/reload candidates below carry their true finite action cost;
            # a naked immediate Shoot value must not bypass that comparison.
            # Retain unavailable action boundaries unless the agreed no-hand
            # Recover fallback below keeps the rest of the battle running.
            unloaded=not ranged_weapon_is_loaded(member.ranged)
            choice=PcTacticalChoice(actor,CombatActionKind.IMPROVISE if unloaded else CombatActionKind.ATTACK,
                actor if unloaded else next(iter(enemies),None),None,-1.0,'unavailable_prepared_weapon_action',
                weapon_item_id=member.weapon_inventory.active_item_id,ranged_reload=unloaded)
            if state.source.battlefield is not None or not usable_hands(member):
                # A real standard action keeps allies and mandatory end-phase
                # effects running; it never restores an unavailable weapon hand.
                choice=PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,0.0,
                    'recover_without_usable_hands')

        if state.source.battlefield is not None and not needs_recover:
            from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre
            proposal=proposed_pc_battlefield_manoeuvre(state)
            if proposal is not None and proposal.actor_id == actor and proposal.quick_throw:
                choice = PcTacticalChoice(actor, CombatActionKind.MANOEUVRE, proposal.target_id, None,
                    choice.utility, 'quick_throw_charge', manoeuvre=proposal.kind)
                plans[actor] = choice
                return choice
            if proposal is not None and proposal.actor_id == actor and choice.action is CombatActionKind.RECOVER:
                choice=PcTacticalChoice(actor,CombatActionKind.MANOEUVRE,proposal.target_id,None,0.1,
                    'advance_to_usable_weapon_range',manoeuvre=proposal.kind)

        for option in potion_options(member):
            item = next(item for item in member.potions if item.id == option.item_id)
            if item.kind is ConsumableKind.HEALING:
                wound = member.injury.wounds[option.wound_sequence-1]
                effects = tuple(effect for effect in member.injury.active_wound_effects
                    if effect.wound_sequence == option.wound_sequence)
                value = 0.2+min(0.5, wound.table_total*0.025)+min(0.6, len(effects)*0.2)
                if any(getattr(effect, 'condition', None) is Condition.CRITICALLY_INJURED for effect in effects):
                    value += 1.0
                if member.injury.conditions.has(Condition.DEFENCELESS):
                    value += 3.0
                if needs_recover:
                    value += 1.0
                reason = 'heal_actual_wound'
            else:
                horizon = pc_potion_horizon(state)
                value = horizon*(max(0.0, best_attack(actor, enhancement=item.characteristic)[0]-best_attack(actor)[0])
                    +min(1.0, max(0.0, incoming_risk(actor)-incoming_risk(actor, enhancement=item.characteristic)))
                    +pc_potion_skill_gain(state, actor, item.characteristic))
                if needs_recover and value > 0:
                    value += 1.0
                reason = 'enhance_for_remaining_turns'
            if value > choice.utility+1e-12:
                choice = PcTacticalChoice(actor, CombatActionKind.RECOVER, actor, None, value, reason, option)
        from towr.domain.pc_scarab_recover_models import scarab_healing_options
        for option in scarab_healing_options(state,actor):
            wound=member.injury.wounds[option.wound_sequence-1]
            effects=tuple(effect for effect in member.injury.active_wound_effects
                if effect.wound_sequence==option.wound_sequence)
            value=0.2+min(0.5,wound.table_total*.025)+min(.6,len(effects)*.2)+float(needs_recover)
            if any(getattr(effect,'condition',None) is Condition.CRITICALLY_INJURED for effect in effects):
                value+=1
            if value>choice.utility+1e-12:
                choice=PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,value,
                    'scarab_heal_actual_wound',scarab_heal=option)
        from towr.domain.pc_hammer_recover_models import hammer_retrieval_option,_test as hammer_test
        hammer=hammer_retrieval_option(state,actor)
        if hammer is not None:
            chance=1-_distribution(hammer_test(state,actor,pc_melee_action_id(state,actor)+':hammer-advice'))[0]
            horizon=min(2,state.source.max_rounds-state.round_state.round_number)
            value=chance*horizon
            if value>choice.utility+1e-12:
                choice=PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,value,
                    'retrieve_actual_stuck_hammer',hammer_item_id=hammer)
        if (needs_recover and not (ranged_actor or net_actor)) or member.injury.conditions.has(Condition.DEFENCELESS):
            from towr.domain.pc_extinguish_models import extinguish_value
            fire_value=extinguish_value(state,actor)
            if fire_value>choice.utility+1e-12:
                choice=PcTacticalChoice(actor,CombatActionKind.RECOVER,actor,None,fire_value,'extinguish_ablaze')
            choose_mount()
            plans[actor] = choice
            return choice

        def consider(action: CombatActionKind, target: str | None, utility: float,
                     reason: str, help_policy: PcHelpPolicy | None = None, wild: bool = False,
                     weapon_item_id=None,ranged_bonus=False,ranged_reload=False,pickup_item_id=None,
                     net_item_id=None,net_release_target_id=None,unarmed_attack=False) -> None:
            nonlocal choice
            if state.oaths:
                candidate = PcTacticalChoice(actor, action, target, help_policy, utility, reason,
                    weapon_item_id=weapon_item_id, unarmed_attack=unarmed_attack)
                if not oath_allows_pc_choice(state, actor, candidate):
                    return
            if action is CombatActionKind.HELP and help_policy is not None:
                from towr.domain.pc_allies_in_arms_models import allies_in_arms_choice
                removal,benefit=allies_in_arms_choice(state,actor,help_policy.beneficiary_id,
                    helper_stagger_added=wild)
                utility+=benefit
                if wild and removal==actor:
                    utility+=wild_risk
            if (utility > choice.utility+1e-12 or
                    (abs(utility-choice.utility) <= 1e-12 and choice.wild_attack and not wild)):
                choice = PcTacticalChoice(actor, action, target, help_policy, utility, reason,wild_attack=wild,
                    weapon_item_id=weapon_item_id,ranged_bonus=ranged_bonus,ranged_reload=ranged_reload,pickup_item_id=pickup_item_id,
                    net_item_id=net_item_id,net_release_target_id=net_release_target_id,unarmed_attack=unarmed_attack)

        from towr.domain.pc_extinguish_models import extinguish_value
        fire_value=extinguish_value(state,actor)
        if fire_value>0:
            consider(CombatActionKind.RECOVER,actor,fire_value,'extinguish_ablaze')

        if net_actor or (not ranged_actor and (len(member.weapon_inventory.items)>1
                or member.weapon_inventory.active is not None
                    and member.weapon_inventory.active.location is WeaponItemLocation.CARRIED
                or member.weapon_inventory.active is None and member.weapon_inventory.items)):
            from towr.domain.pc_ranged_advice import net_inventory_action_choices
            for option in net_inventory_action_choices(state,actor,
                    incoming_risk=lambda prepared:incoming_risk(actor,view=prepared)):
                consider(option.action,option.target_id,option.utility,option.reason,
                    weapon_item_id=option.weapon_item_id)

        from towr.domain.pc_weighted_net_models import selected_weighted_net_recovery,PcNetRecoverKind
        net_recovery=selected_weighted_net_recovery(state,actor)
        if net_recovery is not None:
            if net_recovery.kind is PcNetRecoverKind.RELEASE:
                consider(CombatActionKind.RECOVER,actor,.3,'release_movement_blocking_net',
                    net_item_id=net_recovery.item_id,net_release_target_id=net_recovery.target_id)
            elif net_actor:
                consider(CombatActionKind.RECOVER,actor,.15,'recover_physical_net',
                    net_item_id=net_recovery.item_id)

        if ranged_actor:
            from towr.domain.pc_ranged_advice import ranged_action_choices
            if member.injury.conditions.has(Condition.PRONE):
                consider(CombatActionKind.RECOVER,actor,1.0,'restore_own_combat_readiness')
            for option in ranged_action_choices(state,actor,incoming_risk=lambda prepared:incoming_risk(actor,view=prepared)):
                consider(option.action,option.target_id,option.utility,option.reason,option.help_policy,option.wild_attack,
                    option.weapon_item_id,option.ranged_bonus,option.ranged_reload,option.pickup_item_id)

        if state.source.participant(actor).pc.brawn is not None and not needs_recover:
            from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
            from towr.domain.pc_ranged_advice import pc_attack_value
            unarmed_view=pc_weapon_inventory_view(state,actor,None)
            if unarmed_view is not None:
                value,target=pc_attack_value(unarmed_view,actor)
                if target is not None:
                    consider(CombatActionKind.ATTACK,target,value,'use_actual_unarmed_attack',unarmed_attack=True)

        choose_mount()

        from towr.domain.pc_melee_result_models import pc_attack_skill
        wild_eligible = (not ranged_actor and pc_wild_eligible(state,actor)
            and pc_attack_skill(state,actor) is Skill.MELEE)
        wild_risk = (max(0.0,incoming_risk(actor,stagger_added=True)-incoming_risk(actor))
            if wild_eligible else 0.0)
        if wild_eligible:
            score,target = best_attack(actor,wild=True)
            if target is not None:
                consider(CombatActionKind.ATTACK,target,score-wild_risk,'wild_attack_after_risk',wild=True)

        for ally in state.party:
            if ally.injury.dead or ally.injury.conditions.has(Condition.DEFENCELESS):
                continue
            stagger = pc_recover_removable(ally, Condition.STAGGERED,state=state)
            prone = pc_recover_removable(ally, Condition.PRONE,state=state)
            if not (stagger or prone):
                continue
            if prone and restriction_sources(ally.injury, WoundRestriction.REMOVING_PRONE_CAUSES_CRITICAL):
                continue
            value = min(1.0, max(0.0, incoming_risk(ally.actor_id)-incoming_risk(
                ally.actor_id, prone_removed=prone, stagger_removed=stagger)))
            if prone:
                if ally.actor_id not in unavailable and ally.actor_id != actor:
                    value += best_attack(ally.actor_id)[0]
            if ally.actor_id != actor and pc_recover_removable(member, Condition.STAGGERED,state=state) and not stagger:
                value += min(1.0, max(0.0, incoming_risk(actor)-incoming_risk(actor, stagger_removed=True)))
            consider(CombatActionKind.RECOVER, ally.actor_id, value, 'restore_useful_ally_or_remove_stagger')

        player_order = state.source.player_activation_order
        actor_position = player_order.index(actor)
        for ally_id in state.source.pc_activation_order:
            if ally_id == actor:
                continue
            for kind in (PcHelpTarget.ATTACK, PcHelpTarget.FIRST_INCOMING_PROTECTION):
                intended=None
                if kind is PcHelpTarget.ATTACK:
                    if player_order.index(ally_id) <= actor_position:
                        continue
                    source=state.source.participant(ally_id)
                    intended=plan(ally_id) if source.policy is PcMeleePolicy.AUTOMATIC_COMBAT else None
                    if intended is not None:
                        if intended.action is not CombatActionKind.ATTACK:continue
                        view=state
                        if intended.weapon_item_id is not None or intended.unarmed_attack:
                            from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
                            view=pc_weapon_inventory_view(state,ally_id,intended.weapon_item_id)
                            if view is None:continue
                        skill=pc_attack_skill(view,ally_id)
                    else:skill=pc_attack_skill(state,ally_id)
                else:
                    from towr.domain.pc_help_models import pc_help_incoming_actor
                    incoming=pc_help_incoming_actor(state,PcHelpPolicy(ally_id,kind,Skill.ATHLETICS))
                    if incoming is None:
                        continue
                    from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile
                    attack_skill=pc_selected_npc_attack_profile(state,incoming).skill
                    if attack_skill in (Skill.SHOOTING,Skill.THROWING):
                        from towr.domain.pc_generated_ranged_advice import pc_close_shooting_protection
                        skill,_=pc_close_shooting_protection(state,ally_id,incoming,
                            pc_melee_action_id(state,incoming)+':protection')
                    elif attack_skill is Skill.BRAWN and state.source.participant(ally_id).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
                        from towr.domain.pc_generated_ranged_advice import pc_brawn_protection
                        skill,_=pc_brawn_protection(state,ally_id,pc_melee_action_id(state,incoming)+':protection')
                    else:
                        skill=pc_protection_skill(medical_effective_body(state,ally_id),attack_skill)
                policy = PcHelpPolicy(ally_id, kind, skill)
                eligibility_state=state
                if intended is not None and (intended.weapon_item_id is not None or intended.unarmed_attack):
                    from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
                    eligibility_state=pc_weapon_inventory_view(state,ally_id,intended.weapon_item_id)
                    if eligibility_state is None:continue
                if skill is Skill.SHOOTING and state.source.participant(actor).pc.ranged is None:
                    continue
                if skill is Skill.BRAWN and state.source.participant(actor).pc.brawn is None:
                    continue
                if not ranged_actor and eligible_pc_help_beneficiary(eligibility_state, policy, actor,planned_choice=intended) is None:
                    continue
                if kind is PcHelpTarget.ATTACK:
                    if source.policy not in (PcMeleePolicy.AUTOMATIC_COMBAT, PcMeleePolicy.ATTACK_OR_RECOVER_SELF):
                        continue
                    ally_wild = intended is not None and intended.wild_attack
                    ally_item=intended.weapon_item_id if intended is not None else None
                    ally_bonus=intended.ranged_bonus if intended is not None else False
                    before = best_attack(ally_id,wild=ally_wild,weapon_item_id=ally_item,ranged_bonus=ally_bonus)[0]
                    if ranged_actor:
                        from towr.domain.pc_ranged_advice import pc_help_mode_values
                        from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view,pc_weapon_swap_used
                        inventory=member.weapon_inventory
                        for item in inventory.items:
                            if pc_weapon_swap_used(state,actor) and item.id!=inventory.active_item_id:continue
                            view=pc_weapon_inventory_view(eligibility_state,actor,item.id)
                            if view is None or eligible_pc_help_beneficiary(view,policy,actor,planned_choice=intended) is None:continue
                            help_test=_pc_test(view,actor,pc_melee_action_id(view,actor)+':help:test',skill,focus_actor_id=ally_id)
                            benefit=lambda successes:max(0.0,best_attack(ally_id,successes,wild=ally_wild,weapon_item_id=ally_item,ranged_bonus=ally_bonus)[0]-before)
                            price=max(0.0,incoming_risk(actor,view=view)-incoming_risk(actor)) if item.id!=inventory.active_item_id else 0.0
                            for bonus,value in pc_help_mode_values(view,actor,skill,help_test,benefit,future_cache=help_continuations):
                                consider(CombatActionKind.HELP,ally_id,value-price,'improve_exact_upcoming_test',policy,
                                    weapon_item_id=item.id,ranged_bonus=bonus)
                            if skill is Skill.MELEE and pc_wild_eligible(view,actor):
                                prepared=pc_wild_test_variant(help_test,pc_active_weapon(view,actor),view.participant(actor).injury.conditions,
                                    weapon_use=pc_attack_weapon_use(view,actor),talents=view.source.participant(actor).talents)
                                values=pc_help_mode_values(view,actor,skill,prepared,benefit,future_cache=help_continuations)
                                penalty=max(0.0,incoming_risk(actor,stagger_added=True,view=view)-incoming_risk(actor,view=view))
                                for _,value in values:
                                    consider(CombatActionKind.HELP,ally_id,value-price-penalty,'wild_melee_help_after_risk',policy,
                                        wild=True,weapon_item_id=item.id)
                        continue
                    help_test = test(actor,skill,ally_id)
                    value = sum(probability*max(0.0, best_attack(ally_id, successes,wild=ally_wild,weapon_item_id=ally_item,ranged_bonus=ally_bonus)[0]-before)
                        for successes, probability in enumerate(pc_test_distribution(state,actor,skill,help_test)))
                    if wild_eligible and skill is Skill.MELEE:
                        prepared = pc_wild_test_variant(help_test,pc_active_weapon(state,actor),member.injury.conditions,
                            weapon_use=pc_attack_weapon_use(state,actor),talents=state.source.participant(actor).talents)
                        wild_value = sum(probability*max(0.0,best_attack(ally_id,successes,wild=ally_wild,weapon_item_id=ally_item,ranged_bonus=ally_bonus)[0]-before)
                            for successes,probability in enumerate(pc_test_distribution(state,actor,skill,prepared)))
                        consider(CombatActionKind.HELP,ally_id,wild_value-wild_risk,
                            'wild_melee_help_after_risk',policy,wild=True)
                else:
                    if ranged_actor and eligible_pc_help_beneficiary(eligibility_state,policy,actor,planned_choice=intended) is None:
                        continue
                    before = incoming_risk(ally_id)
                    value = sum(probability*max(0.0, before-incoming_risk(ally_id, successes))
                        for successes, probability in enumerate(pc_test_distribution(state,actor,skill,test(actor,skill,ally_id))))
                consider(CombatActionKind.HELP, ally_id, value, 'improve_exact_upcoming_test', policy)
        # Fixed allied NPCs use the same finite expected benefit as other Help
        # recipients; their profile role never creates a PC resource owner.
        from towr.domain.pc_help_models import help_recipient_attack,help_side_order
        from towr.domain.pc_npc_weapon_inventory import _utility as npc_attack_value
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
        npc_ids=pc_npc_actor_ids(state)
        order=help_side_order(state,actor)
        for ally_id in order:
            if ally_id not in npc_ids:continue
            if ally_id in unavailable or order.index(ally_id)<=order.index(actor):continue
            prepared=help_recipient_attack(state,ally_id)
            if prepared is None:continue
            view,skill,_,_=prepared
            policy=PcHelpPolicy(ally_id,PcHelpTarget.ATTACK,skill)
            if eligible_pc_help_beneficiary(view,policy,actor) is None:continue
            try:help_test=test(actor,skill,ally_id)
            except (KeyError,ValueError):continue
            before=npc_attack_value(view,ally_id)
            value=sum(probability*max(0.0,npc_attack_value(view,ally_id,help_successes=successes)-before)
                for successes,probability in enumerate(pc_test_distribution(state,actor,skill,help_test)))
            consider(CombatActionKind.HELP,ally_id,value,'help_allied_npc_attack',policy)
        wizard = state.source.participant(actor).wizard
        from towr.domain.pc_improvised_spell_models import actor_improvised_spells, casting_spells
        if wizard is not None or actor_improvised_spells(state,actor):
            from towr.domain.pc_magic_models import magic_hand,casting_lore_choice
            from towr.domain.pc_casting_intent_models import prepare_casting_intent,casting_choice_value
            from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
            from towr.domain.pc_magic_actor_models import actor_wizard_level
            level = actor_wizard_level(state,actor)
            if (casting_spells(state,actor,preparable=True)
                    and magic_hand(state,actor) is not None and not actor_bound_to_chivalric_combat(state,actor)):
                request = _pc_test(state,actor,pc_melee_action_id(state,actor)+':willpower',Skill.WILLPOWER,casting=True)
                from towr.domain.pc_casting_choice_models import apply_mixing_winds
                request = apply_mixing_winds(state,actor,request)
                lore=casting_lore_choice(state,actor)
                intent,request=prepare_casting_intent(state,actor,lore,request,preparable=True)
                from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
                request = replace(request,reroll_locks=(*request.reroll_locks,rule_of_nine_reroll_lock()))
                distribution = _distribution(request)
                value=casting_choice_value(state,actor,distribution,lore,intent=intent,preparable=True)
                value *= 1-min(0.4,member.magic.miscast_dice/(level+1)*0.2)
                consider(CombatActionKind.IMPROVISE, actor, value, 'cast_best_available_elemental_spell')
            if member.magic.casting_lore_id is None and member.magic.miscast_dice:
                consider(CombatActionKind.RECOVER,actor,
                    0.2+0.25*member.magic.miscast_dice/max(1,level),'dispose_residual_magic')
        if not oath_allows_pc_choice(state, actor, choice):
            choice = PcTacticalChoice(actor, CombatActionKind.RECOVER, actor, None, 0.0, 'respect_oath')
        plans[actor] = choice
        return choice

    return plan(actor_id)


@_actor_query_operation
def select_pc_tactic(state: PcMeleeState, actor_id: str | None = None) -> PcTacticalChoice:
    actor_id = actor_id or state.round_state.active_turn.actor_id
    from towr.domain._pc_runtime_frame import pc_owned_query
    return pc_owned_query(state,'pc-tactic',(actor_id,),lambda:_pc_tactic_in_operation(state,actor_id))


def _pc_tactic_in_operation(state, actor_id):
    memo = _actor_query_tactics.get()
    key = (id(state), actor_id)
    if memo is not None and key in memo:
        actual, choice = memo[key]
        if actual is state:
            return choice
    choice = _calculate_pc_tactic(state, actor_id)
    if memo is not None:
        memo[key] = (state, choice)
    return choice


def _calculate_pc_tactic(state, actor_id):
    actor = actor_id or state.round_state.active_turn.actor_id
    from towr.domain.pc_bound_object_models import selected_bound_weapon_instance
    if (state.round_state.active_turn is not None and state.round_state.active_turn.actor_id==actor
            and selected_bound_weapon_instance(state) is not None):
        return PcTacticalChoice(actor,CombatActionKind.IMPROVISE,None,None,1.,'destroy_bound_object')
    from towr.domain.pc_oath_models import lady_prayer_selected
    if state.round_state.active_turn is not None and state.round_state.active_turn.actor_id == actor and lady_prayer_selected(state):
        return PcTacticalChoice(actor, CombatActionKind.IMPROVISE, None, None, 0.0, 'seek_lady_blessing')
    from towr.domain.pc_medical_tactics import current_medical_choice,MedicalActionKind
    medical=(current_medical_choice(state) if state.round_state.active_turn is not None
        and state.round_state.active_turn.actor_id==actor else None)
    if medical is not None:
        kind=(CombatActionKind.IMPROVISE if medical.kind is MedicalActionKind.SURGERY
            and not medical.pickup_tool else CombatActionKind.RECOVER)
        return PcTacticalChoice(actor,kind,medical.target_id,None,float(medical.utility),
            'recover_medical_kit' if medical.pickup_tool else 'combat_surgery' if medical.kind is MedicalActionKind.SURGERY
            else 'treat_actual_wound')
    from towr.domain.pc_musician_tactics import (
        committed_musician_intent, music_cleanup_view, best_music_option, music_tactical_choice,
    )
    committed = committed_musician_intent(state, actor)
    if committed is not None:
        return committed.choice
    turn = state.round_state.active_turn
    current = turn is not None and turn.actor_id == actor
    # Ordinary actions compare their real tool-stow price before a later
    # weapon choice. Prepared views remain outside the native journal.
    view = music_cleanup_view(state, actor) if current else state
    ordinary = _select_pc_tactic_without_music(view, actor)
    option = best_music_option(state, actor) if current and not turn.action_slots else None
    choice=music_tactical_choice(option) if option is not None and option.utility > ordinary.utility+1e-12 else ordinary
    if current and not turn.action_slots:
        from towr.domain.pc_ongoing_spell_models import choose_ongoing_dispel
        dispel=choose_ongoing_dispel(state,actor)
        if dispel is not None and (dispel.scroll_requested or dispel.utility>choice.utility+1e-12):
            return PcTacticalChoice(actor,CombatActionKind.IMPROVISE,None,None,dispel.utility,
                'dispel_actual_protection',dispel_instance_id=dispel.instance_id)
    return choice

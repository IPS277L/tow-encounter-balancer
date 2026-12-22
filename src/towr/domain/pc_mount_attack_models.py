"""Source-bound mount Abilities for a rider's ordinary paid Attack (PG124)."""
from __future__ import annotations
from towr.domain.injury_models import injury_wound_count

from towr.domain.injury_models import injury_is_defeated
from dataclasses import dataclass, replace, field
from towr.domain.pc_musician_effect_models import special_attack_defender_wins_tie
from enum import Enum

from towr.domain.attack_models import AttackRequest, DamageImpactSpec, DamageProfile
from towr.domain.condition_models import Condition
from towr.domain.pc_mount_models import (CombatMount, MONSTROSITY_MOUNTS,GREENSKIN_MOUNTS,
    PcMountedState, pc_mounted_attack_effects,GIANT_BOAR_TUSKS_RULE_ID)
from towr.domain.protection_models import (
    halfling_stealth_permission, ProtectionPreparationRequest,
    ProtectionTestOption, _expected_protection,
)
from towr.domain.resolution_models import KernelAttackRequest, TargetInjuryPolicy
from towr.domain.test_models import DiceModifier, InlineProfile, QualityModifier, Skill, TestQuality, TestRequest
from towr.domain.turn_models import CombatActionKind, CombatRoundState, ManoeuvreKind


class PcMountAttackAbility(str, Enum):
    HOOVES = 'hooves'
    WICKED_CLAWS = 'wicked_claws'
    ANTLERS = 'antlers'
    TRAMPLE = 'trample'
    SERRATED_MAW = 'serrated_maw'
    STOMP_ATTACK = 'stomp_attack'
    RANCID_BITE = 'rancid_bite'
    VENOMOUS_TAIL = 'venomous_tail'
    CLAMPING_JAWS = 'clamping_jaws'
    POISONOUS_FANGS = 'poisonous_fangs'
    GORING_TUSKS = 'goring_tusks'


class PcMountedAttackMode(str, Enum):
    RIDER = 'rider'
    MOUNT = 'mount'


def pc_mount_attack_abilities(mount):
    if type(mount) is not CombatMount:raise TypeError('natural abilities require the exact actual mount type')
    if mount in (*MONSTROSITY_MOUNTS,*GREENSKIN_MOUNTS):
        from towr.domain.pc_mount_companion_sources import mount_companion_profile
        return tuple(PcMountAttackAbility(attack.id) for attack in mount_companion_profile(mount).definition.attacks)
    return ((PcMountAttackAbility.ANTLERS,PcMountAttackAbility.TRAMPLE) if mount is CombatMount.GREAT_STAG
        else (PcMountAttackAbility.WICKED_CLAWS,) if mount is CombatMount.DEMIGRYPH
        else (PcMountAttackAbility.HOOVES,))


def pc_mount_attack_profile(mount: CombatMount, ability=None):
    if type(mount) is not CombatMount:
        raise TypeError('mount Attack requires its exact actual mount type')
    ability=ability or pc_mount_attack_abilities(mount)[0]
    if type(ability) is not PcMountAttackAbility:raise TypeError('natural weapon requires its exact ability enum')
    if ability not in pc_mount_attack_abilities(mount):raise ValueError('natural weapon does not belong to this mount')
    if mount in (*MONSTROSITY_MOUNTS,*GREENSKIN_MOUNTS):
        from towr.domain.pc_mount_companion_sources import mount_companion_profile
        attack = next(row for row in mount_companion_profile(mount).definition.attacks if row.id == ability.value)
        return ability, attack.test_profile, attack.damage
    if mount is CombatMount.GREAT_STAG:
        return ((ability,InlineProfile(5,3,10),DamageProfile(5)) if ability is PcMountAttackAbility.TRAMPLE
            else (ability,InlineProfile(4,3,8),DamageProfile(6)))
    return ((PcMountAttackAbility.WICKED_CLAWS, InlineProfile(4, 4, 8), DamageProfile(5))
        if mount is CombatMount.DEMIGRYPH else
        (PcMountAttackAbility.HOOVES, InlineProfile(3, 3, 6), DamageProfile(3)))


def available_pc_attack_mount(state, actor):
    """A composite live rider can use only their current actual ridden mount."""
    from towr.domain.pc_pit_of_despair_models import pit_burial
    burial = pit_burial(state,actor)
    if burial is not None and not burial.monstrosity:
        return None
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.pc_actor_models import pc_companion
    if pc_summon(state,actor) is not None or pc_companion(state,actor) is not None:return None
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if actor not in (*state.source.pc_activation_order, *pc_npc_actor_ids(state)):
        raise ValueError('mount Attack actor must belong to the complete encounter')
    from towr.domain.pc_oath_models import oath_allows_attack
    if not oath_allows_attack(state,actor,Skill.MELEE):
        return None
    mount = next((item for item in state.mounts if item.actor_id == actor and item.mounted), None)
    from towr.domain.pc_mount_models import CarpetMount
    if mount is None or mount.mount is CarpetMount.FLYING_CARPET:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    injury = pc_actor_injury(state,actor)
    unavailable = injury_is_defeated(injury)
    if unavailable or any(injury.conditions.has(condition) for condition in (Condition.PRONE, Condition.DEFENCELESS)):
        return None
    body,_ = _mounted_body(state,actor)
    return None if injury_is_defeated(body.snapshot.state.injury) or any(body.snapshot.state.injury.conditions.has(condition)
        for condition in (Condition.PRONE,Condition.DEFENCELESS)) else mount


def _mounted_body(state, actor):
    """Readmit the current animal's complete source; never manufacture a fresh body."""
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_companion_models import mount_companion_actor_id
    from towr.domain.pc_companion_effect_models import companion_profile
    body=pc_companion(state,mount_companion_actor_id(actor))
    if body is None:
        raise ValueError('mounted natural Attack lost its actual independent animal body')
    profile=companion_profile(state,body.snapshot.state.actor_id)
    if body.retained_since_round is not None:
        raise ValueError('a separately retained animal cannot simultaneously make its rider\'s mount Attack')
    return body,profile


def pc_mount_weapon_skill(ability):
    if type(ability) is not PcMountAttackAbility:raise TypeError('natural Skill requires its exact mount weapon')
    return Skill.BRAWN if ability in (PcMountAttackAbility.TRAMPLE,PcMountAttackAbility.STOMP_ATTACK,
        PcMountAttackAbility.VENOMOUS_TAIL) else Skill.MELEE


def mounted_monster_natural_available(state, actor, target, attack, *, body=None):
    """Use the animal's current source and the actual movement owner."""
    if body is None:
        body = _mounted_body(state,actor)[0]
    if attack is None:
        return False
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_platter_models import platter_prevents_violence
    source = next((row for row in body.snapshot.definition.monstrosity.natural_attacks if row.id==attack.id),None)
    injury = body.snapshot.state.injury
    return (source is not None and attack in body.snapshot.definition.attacks
        and attack.id in body.snapshot.state.available_attack_ids
        and not injury_is_defeated(injury)
        and not any(injury.conditions.has(row) for row in (Condition.PRONE,Condition.DEFENCELESS))
        and (source.disabled_from_wounds is None or injury.wounds < source.disabled_from_wounds)
        and pc_enemy_range(state,actor,target) is RangedWeaponRange.CLOSE
        and (not source.prone_only or pc_actor_injury(state,target).conditions.has(Condition.PRONE))
        and not scene_attack_visibility(state,actor,target,attack.skill).column_blocks_attack
        and oath_allows_attack(state,actor,attack.skill)
        and not platter_prevents_violence(state,actor,target))


def selected_pc_mount_weapon(state,actor,target):
    from towr.domain.pc_fight_as_one_models import pending_mounted_extra
    grant=pending_mounted_extra(state,actor)
    if grant is not None:return grant.mount_weapon
    mount=available_pc_attack_mount(state,actor)
    if mount is None:raise ValueError('no actual mount weapon is available')
    if mount.mount in MONSTROSITY_MOUNTS:
        body,_ = _mounted_body(state,actor)
        attack = next((attack for attack in body.snapshot.definition.attacks
                if mounted_monster_natural_available(state,actor,target,attack,body=body)),None)
        if attack is None:
            raise ValueError('no usable natural Monstrosity Attack against this target')
        return PcMountAttackAbility(attack.id)
    abilities=pc_mount_attack_abilities(mount.mount)
    if len(abilities)==1:return abilities[0]
    from towr.domain.pc_actor_models import pc_actor_injury
    allowed=tuple(ability for ability in abilities if ability is not PcMountAttackAbility.TRAMPLE
        or pc_actor_injury(state,target).conditions.has(Condition.PRONE))
    return max(allowed,key=lambda ability:_mount_weapon_utility(state,actor,target,ability))


def _mount_weapon_utility(state,actor,target,ability):
    from towr.domain.pc_tactical_models import _distribution,_impact_value
    kernel,_=prepare_pc_mounted_attack(state,actor,target,'tactics:mount-weapon:'+actor,mount_weapon=ability)
    attack=kernel.attack
    helpless=kernel.target_state.conditions.has(Condition.DEFENCELESS)
    return _impact_value(_distribution(attack.attacker_test),
        (1.0,) if attack.defender_test is None else _distribution(attack.defender_test),
        attack.impact_spec.damage.base,attack.impact_spec.resilience.total,attack.impact_spec.damage.success_multiplier,
        kernel.target_state.conditions.has(Condition.STAGGERED),helpless,
        defender_wins_ties=special_attack_defender_wins_tie(state,target))


def pc_mount_primary_needed(state, actor):
    """Position for the actual mount when the rider has no usable weapon grip."""
    if available_pc_attack_mount(state, actor) is None:
        return False
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_heavy_wound_models import usable_weapon_hand
        from towr.domain.pc_backup_weapon_models import pc_preferred_weapon_hand
        from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
        use=pc_attack_weapon_use(state,actor)
        if use is not None:
            return False
        return (state.source.participant(actor).policy is PcMeleePolicy.AUTOMATIC_COMBAT
            and usable_weapon_hand(state.participant(actor)) is None and pc_preferred_weapon_hand(state, actor) is None)
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    return not state.enemy(actor).state.wields_weapon and npc_attack_weapon_use(state,actor) is None


@dataclass(frozen=True, slots=True)
class PcMountedAttackIntent:
    actor_id: str
    source_round: CombatRoundState
    source_mount: PcMountedState
    target_id: str
    mode: PcMountedAttackMode
    natural_weapon: PcMountAttackAbility|None=field(default=None,kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id, self.target_id)):
            raise TypeError('mounted Attack requires exact actor and target identifiers')
        if (type(self.source_round) is not CombatRoundState or type(self.source_mount) is not PcMountedState
                or type(self.mode) is not PcMountedAttackMode):
            raise TypeError('mounted Attack intent requires its exact clock, mount and Ability')
        replace(self.source_round); replace(self.source_mount)
        if self.natural_weapon is not None and (type(self.natural_weapon) is not PcMountAttackAbility
                or self.natural_weapon not in pc_mount_attack_abilities(self.source_mount.mount)
                or self.mode is not PcMountedAttackMode.MOUNT):
            raise ValueError('mounted intent changed the actual mount natural weapon')
        turn = self.source_round.active_turn
        if (self.actor_id == self.target_id or turn is None or turn.actor_id != self.actor_id
                or self.source_mount.actor_id != self.actor_id or not self.source_mount.mounted):
            raise ValueError('mounted Attack intent changed its actual rider, mount or natural Ability')
        if turn.action_slots:
            slot = turn.action_slots[-1]
            if slot.closed or not (slot.declaration.kind is CombatActionKind.ATTACK
                    or slot.declaration.kind is CombatActionKind.MANOEUVRE
                    and slot.declaration.manoeuvre is ManoeuvreKind.CHARGE):
                raise ValueError('mounted primary Attack requires its own unused Attack or actual Charge slot')
            grant=slot.fight_as_one or slot.crown_of_antlers
            if grant is not None and hasattr(grant,'mount_weapon') and self.natural_weapon is not None and self.natural_weapon is not grant.mount_weapon:
                raise ValueError('mounted intent changed the natural weapon fixed by its actual action grant')

    @property
    def ability(self):
        if self.mode is not PcMountedAttackMode.MOUNT:return None
        turn=self.source_round.active_turn
        slot=turn.action_slots[-1] if turn.action_slots else None
        grant=None if slot is None else slot.fight_as_one or slot.crown_of_antlers
        return grant.mount_weapon if grant is not None and hasattr(grant,'mount_weapon') else self.natural_weapon or pc_mount_attack_profile(self.source_mount.mount)[0]

    @property
    def weapon_instance_id(self):
        if self.mode is not PcMountedAttackMode.MOUNT:
            raise ValueError('a rider-mode choice does not invent a natural mount weapon')
        return self.actor_id + ':mount:' + self.source_mount.mount.value + ':' + self.ability.value

    @property
    def slot_index(self):
        return len(self.source_round.active_turn.action_slots) or 1


def build_pc_mounted_attack_intent(state, actor, target, *, mode=PcMountedAttackMode.MOUNT,mount_weapon=None):
    mount = available_pc_attack_mount(state, actor)
    if mount is None:
        raise ValueError('no current ridden mount can make this primary Attack')
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_actor_models import pc_attack_target_ids
    targets = pc_attack_target_ids(state,actor)
    if (target not in targets or pc_enemy_range(state, actor, target) is not RangedWeaponRange.CLOSE
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):
        raise ValueError('mount Attack requires its actual live Close enemy after all pending work')
    if mount_weapon is not None and (mode is not PcMountedAttackMode.MOUNT
            or mount_weapon is not selected_pc_mount_weapon(state,actor,target)):
        raise ValueError('mounted primary intent requires its selected natural weapon')
    return PcMountedAttackIntent(actor, state.round_state, mount, target, mode,
        natural_weapon=(mount_weapon or selected_pc_mount_weapon(state,actor,target)) if mode is PcMountedAttackMode.MOUNT else None)


def pc_mounted_attack_test(state, actor, target, identifier, *, extra_qualities=(), is_charge=False, mount_weapon=None, retained=False):
    if type(retained) is not bool:raise TypeError('natural Attack requires its exact retained-body context')
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_companion_effect_models import companion_profile
    mount = None if retained else available_pc_attack_mount(state, actor)
    own=pc_companion(state,actor) if retained else None
    if retained and (own is None or own.retained_since_round is None):raise ValueError('own natural Attack needs the actual retained animal')
    if mount is None and not retained:
        raise ValueError('mount Test requires the actual available mount Ability')
    if type(extra_qualities) is not tuple or any(type(item) is not QualityModifier for item in extra_qualities):
        raise TypeError('mount Test qualities require their exact typed source tuple')
    if type(is_charge) is not bool:
        raise TypeError('mount Test requires its actual Charge context')
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_allows_outnumbering
    from towr.domain.pc_npc_ability_models import pc_npc_allows_enemy_higher_ground
    from towr.domain.pc_battlefield_manoeuvre_models import pc_charge_attack_modifiers
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_companion_effect_models import companion_test_request
    body=own if retained else _mounted_body(state,actor)[0]
    injury=body.snapshot.state.injury
    ability=mount_weapon or selected_pc_mount_weapon(state,actor,target)
    attack_skill=pc_mount_weapon_skill(ability)
    kind=companion_profile(state,actor).kind if retained else mount.mount
    profile=pc_mount_attack_profile(kind,ability)[1]
    actual=companion_test_request(state,body.snapshot.state.actor_id,identifier,attack_skill,attack=True)
    actual=replace(actual,profile=profile)
    target_injury=pc_actor_injury(state,target)
    from towr.domain.pc_distraction_models import distract_test_modifiers
    distraction = distract_test_modifiers(state,body.snapshot.state.actor_id,target) if retained or kind in MONSTROSITY_MOUNTS else None
    if is_charge and kind in MONSTROSITY_MOUNTS:
        from towr.rules.charge_action_execution import CHARGE_MELEE_BONUS_RULE_ID
        charge_modifiers = (DiceModifier(CHARGE_MELEE_BONUS_RULE_ID,1),) if attack_skill is Skill.MELEE else ()
    else:
        charge_modifiers = pc_charge_attack_modifiers(state,actor,target) if is_charge else ()
    modifiers = [*actual.dice_modifiers,*(distraction or ()),
        *charge_modifiers]
    if is_charge and kind is CombatMount.GIANT_BOAR:
        modifiers.append(DiceModifier(GIANT_BOAR_TUSKS_RULE_ID,1))
    if state.source.facts.outnumbering_bonus_approved and pc_battlefield_allows_outnumbering(state, actor,target_id=target):
        modifiers.append(DiceModifier('RULE-COMBAT-007:outnumbering', 1))
    if (kind not in MONSTROSITY_MOUNTS or attack_skill is Skill.MELEE) and target_injury.conditions.has(Condition.PRONE) and (target in state.source.pc_activation_order
            or pc_npc_allows_enemy_higher_ground(pc_actor_npc_snapshot(state,target).definition)):
        modifiers.append(DiceModifier('RULE-COMBAT-007:higher-ground', 1))
    if injury.conditions.has(Condition.DRAINED):
        modifiers = [item for item in modifiers if item.amount <= 0]
    qualities = (*actual.quality_modifiers,*extra_qualities)
    from towr.domain.pc_oath_models import honour_quality_modifiers, filter_honour_test, prepare_pc_honour_test
    if not injury.conditions.has(Condition.DRAINED):
        qualities = (*qualities, *honour_quality_modifiers(state, actor))
    # No rider ratings, weapon Traits, Agilulf overrides, hand Critical or
    # already-consumed rider Attack Help are a mount's printed Abilities.
    test = TestRequest(identifier, actual.profile, tuple(modifiers), qualities)
    if attack_skill is Skill.MELEE:
        from towr.domain.pc_necromancy_models import vanhel_melee_test
        test = vanhel_melee_test(state, body.snapshot.state.actor_id, test)
        from towr.domain.pc_greenskin_magic_models import greenskin_attack_modifiers
        test=replace(test,dice_modifiers=(*test.dice_modifiers,*greenskin_attack_modifiers(state,body.snapshot.state.actor_id,attack_skill)))
        from towr.domain.pc_daemonologist_magic_models import daemon_vessel_attack_quality
        test=replace(test,quality_modifiers=(*test.quality_modifiers,*daemon_vessel_attack_quality(state,body.snapshot.state.actor_id,attack_skill)))
        from towr.domain.pc_my_will_be_done_models import my_will_melee_test
        test=my_will_melee_test(state,body.snapshot.state.actor_id,test)
    if not injury.conditions.has(Condition.DRAINED):
        from towr.domain.pc_battle_howl_models import battle_howl_quality
        test=battle_howl_quality(state,actor,test,charge=is_charge)
    from towr.domain.pc_waaagh_models import waaagh_attack_test
    test=waaagh_attack_test(state,actor,test,attack_skill,physical_body=body.snapshot.state.actor_id)
    from towr.domain.pc_gauntlet_models import gauntlet_attack_test
    test=gauntlet_attack_test(state,actor,target,test)
    from towr.domain.pc_platter_models import platter_attack_test
    test = platter_attack_test(state,actor,target,test)
    from towr.domain.pc_npc_psychology_models import npc_psychology_attack_test
    test = npc_psychology_attack_test(state,target,test)
    test = filter_honour_test(test)
    return prepare_pc_honour_test(state, actor, test) if actor in state.source.pc_activation_order else test


def prepare_pc_mounted_attack(state, actor, target, identifier, *, extra_qualities=(), is_charge=False,
        weapon_intent=None,mount_weapon=None,retained=False):
    """Shared real K1 source for a primary mount Attack or Demigryph follow-up."""
    if type(retained) is not bool:raise TypeError('natural Attack requires its exact retained-body context')
    from towr.domain.pc_oath_models import oath_allows_attack
    ability=mount_weapon or (None if weapon_intent is None else weapon_intent.mount_weapon) or selected_pc_mount_weapon(state,actor,target)
    attack_skill=pc_mount_weapon_skill(ability)
    if not retained and not oath_allows_attack(state,actor,attack_skill):
        raise ValueError('mounted Melee Attack violates the actual GM-confirmed oath')
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_companion_effect_models import companion_profile
    own=pc_companion(state,actor) if retained else None
    if retained and (own is None or own.retained_since_round is None or injury_is_defeated(own.snapshot.state.injury)):
        raise ValueError('own natural Attack needs its actual living retained animal')
    mount = None if retained else available_pc_attack_mount(state, actor)
    kind=companion_profile(state,actor).kind if retained else None if mount is None else mount.mount
    if mount is None and not retained:
        raise ValueError('mount Attack requires its current actual available source')
    from towr.domain.pc_actor_models import pc_attack_target_ids
    from towr.domain.pc_beast_command_models import pc_beast_attack_command
    if target not in pc_attack_target_ids(state,actor) and not (retained and pc_beast_attack_command(state,actor,target) is not None):
        raise ValueError('mount Attack requires its actual live opposing target or actual beast command')
    if weapon_intent is not None:
        from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
        if type(weapon_intent) is not PcAttackWeaponIntent:
            raise TypeError('mount Attack requires its exact frozen weapon intent')
        replace(weapon_intent)
        if (weapon_intent.action_id != identifier or weapon_intent.actor_id != actor
                or weapon_intent.target_id != target or weapon_intent.mount_attack is retained
                or weapon_intent.attack_skill is not attack_skill or weapon_intent.attack_use is not None):
            raise ValueError('mount Attack changed its actual committed natural source')
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_pit_of_despair_models import pit_burial
    trapped = pit_burial(state,actor)
    if trapped is not None and not trapped.monstrosity:
        raise ValueError('burial prevents a physical mounted Attack')
    if state.source.battlefield is not None and state.source.battlefield.crystal_columns:
        from towr.domain.pc_scene_feature_models import scene_attack_visibility
        if scene_attack_visibility(state,actor,target,attack_skill).column_blocks_attack:
            raise ValueError('Crystal Column blocks the selected mounted Attack')
    if ability is PcMountAttackAbility.TRAMPLE and not pc_actor_injury(state,target).conditions.has(Condition.PRONE):
        raise ValueError('Trample only attacks a real Prone enemy')
    body=own if retained else _mounted_body(state,actor)[0]
    if kind in MONSTROSITY_MOUNTS:
        natural = next((row for row in body.snapshot.definition.attacks if row.id==ability.value),None)
        if natural is None or not mounted_monster_natural_available(state,actor,target,natural,body=body):
            raise ValueError('mounted Monstrosity Attack requires its actual available natural weapon and target')
        if weapon_intent is not None and not retained and weapon_intent.mount_weapon is not ability:
            raise ValueError('mounted Monstrosity Attack changed its committed ability')
        if weapon_intent is not None and retained and weapon_intent.natural_attack != natural:
            raise ValueError('retained Monstrosity Attack changed its committed ability')
    else:
        natural = None
    attacker = pc_mounted_attack_test(state, actor, target, identifier+':attack',
        extra_qualities=extra_qualities, is_charge=is_charge,mount_weapon=ability,retained=retained)
    from towr.domain.pc_distraction_talent_models import snake_charmer_alternative, taunter_attack_test
    if retained:
        attacker = taunter_attack_test(state,actor,target,attacker)
    from towr.domain.pc_crystal_ball_models import crystal_ball_attack_test
    attacker=crystal_ball_attack_test(state,actor,target,attacker)
    snake = None if weapon_intent is None else weapon_intent.snake_charmer
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_companion
    from towr.domain.pc_opening_models import pc_attack_surprises, pc_reflex_athletics
    conditions = pc_actor_injury(state, target).conditions
    surprised = pc_attack_surprises(state, actor, target)
    reflex = pc_reflex_athletics(state, target, conditions)
    burial = pit_burial(state,target)
    buried = burial is not None and not burial.monstrosity
    from towr.domain.swarm_models import swarm_paid_attack,SwarmExterminationImpactSpec,SWARM_EXTERMINATION_RULE_ID
    extermination=swarm_paid_attack(state,actor,target,identifier)
    cannot_oppose = extermination or conditions.has(Condition.DEFENCELESS) or surprised and not reflex or buried
    target_is_pc = target in state.source.pc_activation_order
    immunities=()
    if not target_is_pc:
        from towr.domain.pc_generated_equipment import npc_protection_test, npc_reflex_athletics_profile
        from towr.domain.pc_npc_ability_models import pc_npc_stagger_defeat_spec
        from towr.domain.pc_flagellant_models import pc_flagellant_first_stagger_spec
        enemy = pc_actor_npc_snapshot(state,target)
        if cannot_oppose or weapon_intent is not None and weapon_intent.protection_skill is None:
            if not cannot_oppose:
                raise ValueError('a living capable defender cannot lose its committed Protection')
            skill, defender = None, None
        elif snake is not None:
            skill = snake.opportunity.skill
            defender = snake_charmer_alternative(state,snake,identifier+':protection')
        elif weapon_intent is None:
            profile = npc_reflex_athletics_profile(state, target) if surprised else None
            profile, defender = npc_protection_test(state, target, actor, identifier+':protection',
                profile, attack_skill=attack_skill)
            skill = profile.skill
        else:
            profile, defender = npc_protection_test(state, target, actor, identifier+':protection',
                weapon_intent.npc_protection, attack_skill=attack_skill,
                weapon_use=weapon_intent.protection_use)
            skill = weapon_intent.protection_skill
            if profile.skill is not skill:
                raise ValueError('mount target changed its frozen Protection profile')
        target_injury, resilience = enemy.state.injury, enemy.state.current_resilience
        armed, shield = enemy.state.wields_weapon, enemy.state.holds_shield
        policy = enemy.definition.injury_policy
        if pc_companion(state,target) is not None:
            from towr.domain.pc_undead_minion_models import pc_undead_minion_source
            from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec,undead_minion_effect_immunities
            undead=pc_undead_minion_source(state,target)
            minion_defeat=undead_minion_stagger_defeat_spec(undead,target)
            immunities=undead_minion_effect_immunities(undead,target)
            first_stagger=None
        else:
            minion_defeat, first_stagger = pc_npc_stagger_defeat_spec(enemy.definition), pc_flagellant_first_stagger_spec(state, target)
        permission = halfling_stealth_permission(state,target,enemy.definition) if skill is Skill.STEALTH else None
    else:
        from towr.domain.pc_melee_result_models import _pc_test, pc_protection_skill, pc_after_test
        from towr.domain.pc_heavy_wound_models import critical_for_hand, usable_weapon_hand
        from towr.domain.pc_shield_models import pc_has_working_shield, pc_protection_hand, pc_shield_resilience
        from towr.domain.pc_help_models import build_pc_test_help
        member = state.participant(target)
        if weapon_intent is not None:
            skill = weapon_intent.protection_skill
        elif cannot_oppose:
            skill = None
        elif surprised:
            skill = Skill.ATHLETICS
        else:
            skill = pc_protection_skill(member, attack_skill)
        if skill is None:
            if not cannot_oppose:
                raise ValueError('a living capable defender cannot lose its committed Protection')
            defender = None
        elif snake is not None:
            defender = snake_charmer_alternative(state,snake,identifier+':protection')
        else:
            options = {} if weapon_intent is None else {'weapon_use': weapon_intent.protection_use}
            defender = _pc_test(state, target, identifier+':protection', skill, oppose_attack=True,
                incoming_attack_skill=attack_skill, focus_actor_id=actor, **options)
        if defender is not None and not member.injury.conditions.has(Condition.DEFENCELESS):
            defender, _ = build_pc_test_help(state, target, skill, defender)
        from towr.domain.pc_weapon_intent_models import weapon_use_hand
        hand = None if skill is None else (pc_protection_hand(member, attack_skill, skill)
            if weapon_intent is None else weapon_use_hand(weapon_intent.protection_use))
        target_injury = (member.injury if defender is None or member.injury.conditions.has(Condition.DEFENCELESS)
            else pc_after_test(state, target, critical_for_hand(member, hand)))
        resilience = pc_shield_resilience(state, target)
        from towr.domain.pc_weapon_inventory import pc_protection_weapon_use
        defence_use=pc_protection_weapon_use(member,Skill.DEFENCE,attack_skill)
        armed, shield = defence_use is not None and bool(defence_use.item_ids), pc_has_working_shield(member)
        policy, minion_defeat, first_stagger, permission = TargetInjuryPolicy.PLAYER, None, None, None
    actor_injury = body.snapshot.state.injury
    if defender is not None:
        from towr.domain.pc_luckstone_models import prepare_luckstone_test
        defender = prepare_luckstone_test(state,target,defender)
    from towr.domain.pc_musician_effect_models import pc_attack_tie_break
    if retained:
        from towr.domain.pc_frightening_models import pc_actor_fearsome
        from towr.domain.attack_models import ConditionAfterGiveGroundSpec
        from towr.domain.condition_models import EffectClassification
        effects=((ConditionAfterGiveGroundSpec(Condition.BROKEN,('BOOK-GM-GUIDE:1.1:p176:great-stag-knights:fearsome' if kind is CombatMount.GREAT_STAG else 'BOOK-GM-GUIDE:1.1:p175:demigryph-knights:fearsome'),
            EffectClassification.PSYCHOLOGICAL),) if kind in (CombatMount.GREAT_STAG,CombatMount.DEMIGRYPH) and not pc_actor_fearsome(state,target) else ())
    else:effects=pc_mounted_attack_effects(state, actor, target, is_charge=is_charge, attack_skill=attack_skill,using_mount_attack=True)
    if retained and kind is CombatMount.GIANT_SPIDER:
        from towr.domain.attack_models import ConditionOnHitSpec
        from towr.domain.condition_models import EffectClassification
        effects=(ConditionOnHitSpec(Condition.DRAINED,'BOOK-GM-GUIDE:1.1:p137:poisonous-fangs',
            EffectClassification.UNCLASSIFIED),)
    if natural is not None:
        from towr.domain.pc_monstrosity_models import terrifying_attack_effects
        effects=tuple(dict.fromkeys((*natural.secondary_effects,*effects,*terrifying_attack_effects(state,actor))))
    from towr.domain.attack_models import DamageModifier
    boar_damage=(DamageModifier(GIANT_BOAR_TUSKS_RULE_ID,1),) if kind is CombatMount.GIANT_BOAR and is_charge else ()
    attack = AttackRequest(identifier+':attack-request', attacker, None,
        DamageImpactSpec(pc_mount_attack_profile(kind,ability)[2], resilience,damage_modifiers=boar_damage), True,
        actor_injury.conditions.has(Condition.STAGGERED),
        close_miss_stagger_immunity_rule_id=('RULE-NPC-005' if natural is not None and attack_skill is Skill.MELEE else None),
        tie_break=pc_attack_tie_break(state,actor,target,attack_skill=attack_skill,protection_skill=skill),
        secondary_effects=effects)
    if extermination:
        attack=replace(attack,impact_spec=SwarmExterminationImpactSpec(actor,target),secondary_effects=(),tie_break=None)
    defenceless = target_injury.conditions.has(Condition.DEFENCELESS)
    from towr.domain.pc_opening_models import pc_protection_aware
    aware = pc_protection_aware(state, actor, target, skill)
    opposed = aware and not defenceless and not buried and not extermination
    protection = ProtectionPreparationRequest(identifier+':prepare-protection', target, attack,
        attack_skill, aware, defenceless, armed, shield, skill if opposed else None,
        (ProtectionTestOption(target, skill, defender),) if opposed else (),
        halfling_stealth_permission=permission,snake_charmer=None if extermination else snake,buried=buried,
        unopposed_rule_id=SWARM_EXTERMINATION_RULE_ID if extermination else None)
    from towr.domain.pc_briarroot_models import briarroot_allows_give_ground
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    ground=pc_give_ground_context(state,target,actor)
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    from towr.domain.pc_monstrosity_models import monstrosity_reaction_spec,mounted_reaction_source
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    immunities=tuple(dict.fromkeys((*immunities,*pc_undead_psychological_immunities(state,target))))
    from towr.domain.pc_npc_wound_models import brute_must_choose_wound
    from towr.domain.pc_trained_pet_models import dog_prevents_give_ground
    kernel = KernelAttackRequest(identifier+':kernel', target, _expected_protection(protection)[0],
        policy, target_injury, ground.can_leave and briarroot_allows_give_ground(state,target)
            and kind is not CombatMount.GIANT_WOLF and not dog_prevents_give_ground(state,actor,attack_skill),
        ground.given_this_round, physical_attack=True,
        must_choose_wound=brute_must_choose_wound(state,target),
        wound_dice_modifiers=(actor_wound_dice_modifiers(state,target,actor_acquired_talents(state,target))
            if policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION) else ()),
        minion_stagger_defeat=minion_defeat, first_stagger_wound=first_stagger,
        target_effect_immunities=immunities, wound_negation_options=pc_oath_wound_options(state,target),
        bilocation_target=current_bilocation_target(state,target),
        monstrosity_reaction=monstrosity_reaction_spec(state,target),mounted_monstrosity=mounted_reaction_source(state,target))
    return kernel, protection


def pc_best_mount_attack(state, actor, *, grim=False,exclude_target=None):
    """Immediate public-fact utility; no future rolls, new RNG or action slot."""
    if type(grim) is not bool:
        raise TypeError('prospective mount Grim requires an exact bool')
    if available_pc_attack_mount(state, actor) is None:
        return 0.0, None
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_tactical_models import _distribution, _impact_value
    from towr.domain.pc_talent_advice import pc_test_distribution
    is_pc = actor in state.source.pc_activation_order
    priority = state.source.participant(actor).target_priority if is_pc else state.source.enemy_target_priority
    from towr.domain.pc_actor_models import pc_opponent_ids
    targets=pc_opponent_ids(state,actor)
    priority=tuple(target for target in priority if target in targets)+tuple(target for target in targets if target not in priority)
    best = 0.0, None
    for target in priority:
        if target==exclude_target or target not in targets or pc_enemy_range(state, actor, target) is not RangedWeaponRange.CLOSE:
            continue
        mount = available_pc_attack_mount(state,actor)
        if mount.mount in MONSTROSITY_MOUNTS:
            body,_ = _mounted_body(state,actor)
            if not any(mounted_monster_natural_available(state,actor,target,attack,body=body)
                    for attack in body.snapshot.definition.attacks):
                continue
        if state.source.battlefield is not None and state.source.battlefield.crystal_columns:
            from towr.domain.pc_scene_feature_models import scene_attack_visibility
            if scene_attack_visibility(state,actor,target,Skill.MELEE).column_blocks_attack:
                continue
        qualities = (QualityModifier('tactics:mount-grim', TestQuality.GRIM),) if grim else ()
        kernel, _ = prepare_pc_mounted_attack(state, actor, target, 'tactics:mount:'+actor,
            extra_qualities=qualities)
        attack = kernel.attack
        defenceless = kernel.target_state.conditions.has(Condition.DEFENCELESS)
        distribution = (pc_test_distribution(state, actor, pc_mount_weapon_skill(selected_pc_mount_weapon(state,actor,target)), attack.attacker_test)
            if is_pc else _distribution(attack.attacker_test))
        utility = _impact_value(distribution,
            (1.0,) if attack.defender_test is None else _distribution(attack.defender_test),
            attack.impact_spec.damage.base, attack.impact_spec.resilience.total,
            attack.impact_spec.damage.success_multiplier, kernel.target_state.conditions.has(Condition.STAGGERED), defenceless,
            defender_wins_ties=special_attack_defender_wins_tie(state,target))
        if best[1] is None or utility > best[0] + 1e-12:
            best = utility, target
    return best


def pc_npc_mount_primary_selected(state, actor):
    """Prefer the natural mount attack when a held weapon cannot act or is weaker."""
    mount_value, target = pc_best_mount_attack(state, actor)
    if target is None:
        return False
    from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
    from towr.domain.reload_models import ranged_weapon_is_loaded
    enemy = state.enemy(actor)
    profile = pc_selected_npc_attack_profile(state, actor)
    if profile.damage is None:
        if enemy.definition.generated_components is not None:
            from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use,_utility
            if (npc_attack_weapon_use(state,actor,target) is not None
                    and pc_battlefield_attack_available(state,actor,target)):
                return mount_value>_utility(state,actor)+1e-12
        return True
    if (not enemy.state.wields_weapon and profile.hands is not None
            or not pc_battlefield_attack_available(state, actor, target)):
        return True
    weapon = pc_npc_ranged_weapon(state, actor)
    if weapon is not None and not ranged_weapon_is_loaded(weapon):
        return True
    from towr.domain.pc_tactical_models import _distribution, _impact_value
    from towr.domain.pc_npc_ability_models import pc_npc_attack_modifiers
    from towr.domain.pc_generated_equipment import generated_attack_modifiers, generated_damage_modifiers
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    from towr.domain.attack_models import effective_damage_modifiers, effective_ignores_armour
    kernel, _ = prepare_pc_mounted_attack(state, actor, target, 'tactics:mount-compare:'+actor)
    from towr.domain.pc_actor_models import pc_actor_injury
    target_injury = pc_actor_injury(state,target)
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    npc_use=(npc_attack_weapon_use(state,actor,target) if enemy.definition.generated_components is not None else None)
    modifiers = (*pc_npc_attack_modifiers(enemy.definition, enemy.state.injury.conditions,
        target_conditions=target_injury.conditions, attacker_wounds=injury_wound_count(enemy.state.injury),skill=profile.skill),
        *generated_attack_modifiers(enemy.definition, enemy.state.injury.conditions, target_injury.conditions,weapon_use=npc_use),
        *pc_npc_distraction_test_modifiers(state, actor, target), *pc_ongoing_test_modifiers(state, actor, profile.skill)[0])
    if enemy.state.injury.conditions.has(Condition.DRAINED):
        modifiers = tuple(item for item in modifiers if item.amount <= 0)
    from towr.domain.pc_npc_potion_models import npc_enhanced_profile
    prepared = TestRequest('tactics:rider:'+actor, npc_enhanced_profile(state,actor,profile.skill,profile.test_profile), modifiers,
        pc_ongoing_test_modifiers(state, actor, profile.skill)[1])
    impact = DamageImpactSpec(profile.damage, kernel.attack.impact_spec.resilience,
        ignores_armour=profile.ignores_armour,
        damage_modifiers=generated_damage_modifiers(enemy.definition, kernel.attack.impact_spec.resilience,weapon_use=npc_use))
    from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
    impact=pc_faith_weapon_impact(state,npc_use,target,impact)
    rider_value = _impact_value(_distribution(prepared), (1.0,) if kernel.attack.defender_test is None
        else _distribution(kernel.attack.defender_test),
        profile.damage.base + sum(item.amount for item in effective_damage_modifiers(impact)),
        impact.resilience.without_armour if effective_ignores_armour(impact) else impact.resilience.total,
        profile.damage.success_multiplier, target_injury.conditions.has(Condition.STAGGERED),
        target_injury.conditions.has(Condition.DEFENCELESS),
        defender_wins_ties=special_attack_defender_wins_tie(state,target))
    from towr.domain.pc_fight_as_one_models import pc_fight_as_one_advice_value
    followup=pc_fight_as_one_advice_value(state,actor,target)
    if followup is not None:rider_value+=followup
    elif available_pc_attack_mount(state, actor).mount is CombatMount.DEMIGRYPH:
        rider_value += pc_best_mount_attack(state, actor, grim=True)[0]
    return mount_value > rider_value + 1e-12


def pc_uses_mount_attack(state, actor=None):
    turn = state.round_state.active_turn
    actor = actor or (None if turn is None else turn.actor_id)
    if (turn is not None and actor == turn.actor_id and turn.action_slots
            and not turn.action_slots[-1].closed and turn.action_slots[-1].quick_throw is not None):
        return False
    from towr.domain.pc_actor_models import pc_companion
    if actor is not None and pc_companion(state,actor) is not None:return False
    if actor is None or available_pc_attack_mount(state, actor) is None:
        return False
    from towr.domain.pc_fight_as_one_models import pending_mounted_extra
    if pending_mounted_extra(state,actor) is not None:return True
    from towr.domain.pc_generated_talents import pending_wild_attack
    paid=pending_wild_attack(state)
    if paid is not None and paid.actor_id==actor:
        if paid.mount_intent is not None:
            return paid.mount_intent.mode is PcMountedAttackMode.MOUNT
        if paid.intent is not None:
            return paid.intent.mount_attack
    from towr.domain.pc_demigryph_models import current_pc_demigryph_intent
    if current_pc_demigryph_intent(state) is not None:
        return False
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        if state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:
            return False
        from towr.domain.pc_tactical_models import select_pc_tactic
        return select_pc_tactic(state, actor).mount_attack
    return pc_npc_mount_primary_selected(state, actor)



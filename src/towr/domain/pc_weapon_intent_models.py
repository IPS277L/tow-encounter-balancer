"""Physical Attack/Protection choices committed before prices and dice.

Only the choices are frozen. Test modifiers still use the current Conditions
after paying a price; a price never licenses selecting different implements.
"""
from towr.domain.injury_models import injury_is_defeated
from towr.domain.distraction_models import SnakeCharmerProtection
from dataclasses import dataclass, replace, field
from towr.domain.pc_mount_attack_models import PcMountAttackAbility

from towr.domain.npc_roster_models import NpcProtectionProfile
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.test_models import Skill
from towr.domain.weapon_use_models import WeaponUse, WeaponProtectionUse
from towr.domain.weapon_quality_preparation import WeaponAttackQualityContext
from towr.domain.brawn_impact_models import BrawnAttackEffect
from towr.domain.magic_models import SpellEffectApplicationRequest
from towr.domain.enchanted_item_models import HailArrowUse,HailArrowWindow


@dataclass(frozen=True, slots=True)
class PcAttackWeaponIntent:
    action_id: str
    actor_id: str
    target_id: str
    attack_skill: Skill
    attack_use: WeaponUse | None
    protection_skill: Skill | None
    protection_use: WeaponProtectionUse | None
    npc_protection: NpcProtectionProfile | None = None
    mount_attack: bool = False
    magic_context: WeaponAttackQualityContext | None = field(default=None,kw_only=True)
    dragon_fire: bool = field(default=False,kw_only=True)
    brawn_effect: BrawnAttackEffect = field(default=BrawnAttackEffect.STAGGER,kw_only=True)
    hammerhand_effect: SpellEffectApplicationRequest | None = field(default=None,kw_only=True)
    natural_attack: NpcAttackProfile | None = field(default=None,kw_only=True)
    snake_charmer: SnakeCharmerProtection | None = field(default=None,kw_only=True)
    hail_arrow: HailArrowUse | None = field(default=None,kw_only=True)
    mount_weapon: PcMountAttackAbility | None = field(default=None,kw_only=True)
    vehicle_ram: str | None = field(default=None,kw_only=True)
    vehicle_animal: 'PcVehicleAnimalAttack|None' = field(default=None,kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip()
                for value in (self.action_id, self.actor_id, self.target_id)):
            raise TypeError('weapon intent needs exact action/actor/target identifiers')
        if self.actor_id == self.target_id:
            raise ValueError('Attack cannot target its own actor')
        if type(self.attack_skill) is not Skill or type(self.mount_attack) is not bool:
            raise TypeError('weapon intent requires an exact Skill and mount choice')
        if self.vehicle_ram is not None:
            if (type(self.vehicle_ram) is not str or not self.vehicle_ram.strip() or self.attack_skill is not Skill.DEXTERITY
                    or self.attack_use is not None or self.mount_attack or self.natural_attack is not None or self.magic_context is not None):
                raise ValueError('Ram requires its actual vehicle without a fabricated held weapon')
        elif self.attack_skill is Skill.DEXTERITY:
            raise ValueError('Dexterity Attack requires its actual vehicle Ram')
        if self.vehicle_animal is not None:
            from towr.domain.pc_vehicle_traction_models import PcVehicleAnimalAttack
            row=self.vehicle_animal
            if (type(row) is not PcVehicleAnimalAttack or row.driver_id!=self.actor_id or row.target_id!=self.target_id
                    or self.attack_skill is not Skill.MELEE or self.attack_use is not None or self.mount_attack
                    or self.natural_attack is None or self.vehicle_ram is not None):
                raise ValueError('traction Attack requires one actual declared animal and its own natural profile')
            replace(row)
        if self.mount_attack:
            from towr.domain.pc_mount_attack_models import pc_mount_weapon_skill
            if type(self.mount_weapon) is not PcMountAttackAbility or pc_mount_weapon_skill(
                    self.mount_weapon) is not self.attack_skill:
                raise ValueError('mount Attack intent requires its exact natural weapon and Skill')
        elif self.mount_weapon is not None:
            raise ValueError('only a mount Attack intent retains a mount weapon')
        if self.protection_skill is not None and type(self.protection_skill) is not Skill:
            raise TypeError('Protection choice requires its exact Skill')
        for use, expected, actor in ((self.attack_use, WeaponUse, self.actor_id),
                (self.protection_use, WeaponProtectionUse, self.target_id)):
            if use is not None:
                if type(use) is not expected or use.actor_id != actor:
                    raise TypeError('weapon intent changed its exact actor-owned use')
                replace(use)
        if self.attack_use is not None and (self.mount_attack or self.attack_use.skill is not self.attack_skill):
            raise ValueError('a rider weapon cannot supply a mount or another Skill')
        if self.protection_use is not None and self.protection_use.skill is not self.protection_skill:
            raise ValueError('Protection implements belong to a different Test')
        if self.npc_protection is not None:
            if type(self.npc_protection) is not NpcProtectionProfile:
                raise TypeError('NPC Protection requires its complete typed profile')
            replace(self.npc_protection)
            if self.protection_skill is not None and self.npc_protection.skill is not self.protection_skill:
                raise ValueError('NPC Protection profile changed its selected Skill')
        if self.snake_charmer is not None:
            if type(self.snake_charmer) is not SnakeCharmerProtection:
                raise TypeError('weapon intent requires an exact Snake Charmer permission')
            replace(self.snake_charmer)
            offer = self.snake_charmer.opportunity
            if ((offer.actor_id, offer.target_id, offer.skill) != (
                    self.target_id, self.actor_id, self.protection_skill)
                    or self.protection_use is not None or self.npc_protection is not None):
                raise ValueError('Snake Charmer Protection belongs to its actual distracting Skill')
        if self.natural_attack is not None:
            from towr.domain.npc_attack_preparation_models import NpcAttackProfile
            if (type(self.natural_attack) is not NpcAttackProfile or self.natural_attack.skill not in (Skill.MELEE,Skill.BRAWN) or self.natural_attack.skill is not self.attack_skill
                    or self.natural_attack.hands is not None or self.attack_use is not None or self.mount_attack):
                raise ValueError('an explicit natural intent retains its genuine NPC profile')
            replace(self.natural_attack)
        from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS, WeaponKind
        magical = self.attack_use is not None and any(
            self.attack_use.inventory.item(item).kind in MAGIC_WEAPON_KINDS
            for item in self.attack_use.item_ids)
        if magical != (self.magic_context is not None):
            raise ValueError('Magic Weapon intent requires its actual context')
        if self.magic_context is not None:
            if type(self.magic_context) is not WeaponAttackQualityContext:
                raise TypeError('Magic Weapon context must retain its exact type')
            replace(self.magic_context)
        if type(self.dragon_fire) is not bool or (self.dragon_fire and (
                self.attack_use is None or self.attack_use.kind is not WeaponKind.DRAGON_BOW
                or self.attack_use.primary.dragon_arrow_used)):
            raise ValueError('fire-arrow intent requires this unused Dragon Bow')
        if self.hail_arrow is not None:
            from towr.domain.pc_hail_arrow_models import hail_bow_eligible
            if (type(self.hail_arrow) is not HailArrowUse or self.attack_use is None
                    or self.attack_use.primary is None or self.attack_skill is not Skill.SHOOTING
                    or self.hail_arrow.weapon_source_id != self.attack_use.primary.source_item_id
                    or self.hail_arrow.target_id != self.target_id
                    or not hail_bow_eligible(self.attack_use.kind,self.hail_arrow)
                    or self.dragon_fire or self.protection_skill is not None or self.protection_use is not None
                    or self.npc_protection is not None or self.snake_charmer is not None):
                raise ValueError('Hail of Doom intent requires its finite declared arrow and no opposition')
            replace(self.hail_arrow)
        if type(self.brawn_effect) is not BrawnAttackEffect:
            raise TypeError('Brawn intent requires its exact selected alternative')
        if self.brawn_effect is not BrawnAttackEffect.STAGGER and (
                self.attack_use is None or self.attack_use.kind is not WeaponKind.UNARMED
                or self.attack_use.skill is not Skill.BRAWN or self.attack_use.item_ids):
            raise ValueError('Brawn displacement requires the real itemless Unarmed intent')
        if self.hammerhand_effect is not None:
            from towr.domain.pc_hammerhand_models import validate_hammerhand_effect
            validate_hammerhand_effect(self.hammerhand_effect,self.actor_id,self.attack_use)
            if self.mount_attack or self.brawn_effect is not BrawnAttackEffect.STAGGER:
                raise ValueError('Hammerhand cannot replace a mount or Brawn displacement impact')


def pc_attack_selection(state):
    """The existing target/mount policy, shared by commitment and execution."""
    from towr.domain.pc_melee_result_models import current_pc_charge
    from towr.domain.pc_mount_attack_models import pc_uses_mount_attack, pc_best_mount_attack
    from towr.domain.pc_melee_models import PcMeleePolicy
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    turn = state.round_state.active_turn
    actor = turn.actor_id
    from towr.domain.pc_gullet_models import gullet_containment
    swallowed=gullet_containment(state,actor)
    if swallowed is not None:return actor,swallowed.captor_id,False
    from towr.domain.pc_giant_models import giant_selected_target
    giant_target=giant_selected_target(state,actor)
    if giant_target is not None:return actor,giant_target,False
    from towr.domain.pc_quick_throw_models import pending_quick_throw
    quick_throw = pending_quick_throw(state)
    if quick_throw is not None:
        return actor, quick_throw.target_id, False
    from towr.domain.pc_beast_command_models import pc_beast_command
    from towr.domain.faith_beast_goal_models import BeastGoalKind
    command=pc_beast_command(state,actor)
    if command is not None and command.goal.kind is BeastGoalKind.ATTACK:
        return actor,command.goal.target_id,pc_uses_mount_attack(state,actor)
    from towr.domain.pc_fight_as_one_models import pending_mounted_extra
    fight=pending_mounted_extra(state,actor)
    if fight is not None:return actor,fight.target_id,not getattr(fight,'is_companion',False)
    from towr.domain.pc_rapid_reload_models import pending_rapid_reload
    rapid = pending_rapid_reload(state)
    if rapid is not None:
        return actor, rapid.target_id, False
    furious = turn.action_slots[-1].furious_charge if turn.action_slots else None
    if furious is not None:
        return actor,furious.target_id,furious.mount_attack
    charge = current_pc_charge(state, actor)
    mounted = pc_uses_mount_attack(state, actor)
    pc_attacks = actor in state.source.pc_activation_order
    grant = ((turn.action_slots[-1].enduring_strength or turn.action_slots[-1].crown_of_antlers
        or turn.action_slots[-1].duellist_blades or turn.action_slots[-1].pin_and_tear)
        if turn.action_slots else None)
    if grant is not None and turn.action_slots[-1].duellist_blades is not None:
        return actor,grant.target_id,False
    from towr.domain.pc_hail_arrow_models import hail_attack_target
    hail_target = hail_attack_target(state) if charge is None and grant is None else None
    if hail_target is not None:
        return actor,hail_target,False
    if mounted:
        if pc_attacks:
            from towr.domain.pc_tactical_models import select_pc_tactic
            target = select_pc_tactic(state, actor).target_id
        else:
            target = pc_best_mount_attack(state, actor)[1]
    elif pc_attacks:
        from towr.domain.pc_battlefield_movement_models import _enemies
        target=next(iter(_enemies(state,actor)))
        if charge is None and state.source.participant(actor).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
            from towr.domain.pc_tactical_models import select_pc_tactic
            target = select_pc_tactic(state, actor).target_id
    else:
        from towr.domain.pc_battlefield_movement_models import _enemies
        candidates = _enemies(state, actor)
        target = grant.target_id if grant is not None else next(iter(candidates))
        if state.battlefield is not None and grant is None and charge is None:
            target = next((a for a in candidates if pc_battlefield_attack_available(state, actor, a)), target)
    if charge is None and grant is None:
        from towr.domain.pc_battlefield_movement_models import _enemies
        from towr.domain.pc_shallya_target_models import pc_shallya_preferred_targets
        legal=tuple(candidate for candidate in _enemies(state,actor)
            if pc_battlefield_attack_available(state,actor,candidate))
        if target in legal:
            preferred=pc_shallya_preferred_targets(state,actor,legal)
            if target not in preferred:target=preferred[0]
    from towr.domain.pc_mounted_monster_target_models import declared_mounted_monster_target,declared_mounted_monster_rider
    declared=declared_mounted_monster_rider(state,actor)
    if charge is None and grant is None and declared is not None and pc_battlefield_attack_available(state,actor,declared):
        from towr.domain.pc_shallya_target_models import pc_shallya_preferred_targets
        if declared in pc_shallya_preferred_targets(state,actor,legal):
            target=declared
    target = declared_mounted_monster_target(state,actor,charge.target_id if charge is not None else target)
    return actor, target, mounted


def build_pc_attack_weapon_intent(state):
    from towr.domain.pc_vehicle_models import current_vehicle_ram,build_vehicle_ram_intent
    turn=state.round_state.active_turn
    if turn is not None and current_vehicle_ram(state,turn.actor_id) is not None:
        return build_vehicle_ram_intent(state,turn.actor_id)
    from towr.domain.pc_glamourweave_models import pending_glamourweave, GlamourAttackKind
    glamour = pending_glamourweave(state)
    if glamour is not None and glamour.kind is GlamourAttackKind.ORDINARY:
        return glamour.intent
    from towr.domain.pc_vehicle_traction_models import build_vehicle_animal_intent,selected_vehicle_animal_attack
    animal=selected_vehicle_animal_attack(state,paid=bool(turn and turn.action_slots))
    if animal is not None:return build_vehicle_animal_intent(state,animal)
    from towr.domain.pc_waaagh_models import pending_waaagh
    cry = pending_waaagh(state)
    if cry is not None:
        return cry.attack_intent
    from towr.domain.pc_generated_talents import pending_wild_attack
    paid = pending_wild_attack(state)
    if paid is not None and paid.attack_weapon_intent is not None:
        return paid.attack_weapon_intent
    from towr.domain.pc_bestigor_models import pending_blood_rage
    rage = pending_blood_rage(state)
    if rage is not None:
        return rage.weapon_intent
    actor, target, mounted = pc_attack_selection(state)
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    slot = len(state.round_state.active_turn.action_slots) or 1
    action_id = pc_melee_action_id(state, actor) + (f':attack{slot}' if slot>1 else '')
    from towr.domain.pc_ogre_combat_models import OgreChargeGrant
    turn=state.round_state.active_turn
    ogre=turn.action_slots[-1].furious_charge if turn.action_slots else None
    if type(ogre) is OgreChargeGrant:
        return build_pc_explicit_attack_weapon_intent(state,actor,target,action_id,weapon_use=ogre.weapon)
    from towr.domain.pc_quick_throw_models import pending_quick_throw
    quick_throw = pending_quick_throw(state)
    if quick_throw is not None:
        from towr.domain.pc_magic_weapon_models import actor_inventory
        use = replace(quick_throw.selection.use, inventory=actor_inventory(state, actor))
        return build_pc_explicit_attack_weapon_intent(state, actor, target, action_id, weapon_use=use)
    from towr.domain.pc_monstrosity_attack_models import selected_natural_primary
    natural = None if mounted or actor in state.source.pc_activation_order else selected_natural_primary(state,actor)
    return build_pc_explicit_attack_weapon_intent(state, actor, target, action_id, mount_attack=mounted,natural_attack=natural)


_SELECT_EXPLICIT_USE = object()


def build_pc_explicit_attack_weapon_intent(state, actor, target, action_id, *, mount_attack=False,
        weapon_use=_SELECT_EXPLICIT_USE,natural_attack=None,mount_weapon=None,hail_window=None):
    """Prepare one already chosen attack, also used by natural follow-ups."""
    from towr.domain.pc_glamourweave_models import committed_glamour_intent
    committed = committed_glamour_intent(state,actor,target,action_id)
    if committed is not None:
        return committed
    from towr.domain.pc_melee_result_models import pc_attack_skill, pc_selected_npc_attack_profile
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use, pc_protection_weapon_use
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use, npc_protection_weapon_use
    from towr.domain.condition_models import Condition
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.pc_melee_models import PcMeleePolicy
    mounted = mount_attack
    pc_attacks = actor in state.source.pc_activation_order
    from towr.domain.pc_mount_attack_models import selected_pc_mount_weapon,pc_mount_weapon_skill
    if mounted:
        mount_weapon = mount_weapon or selected_pc_mount_weapon(state,actor,target)
    elif mount_weapon is not None:
        raise ValueError('only a mount Attack may select a mount weapon')
    skill = (pc_mount_weapon_skill(mount_weapon) if mounted else pc_attack_skill(state, actor) if pc_attacks
        else pc_selected_npc_attack_profile(state, actor).skill)
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    companion = pc_companion(state,actor)
    if natural_attack is None and not mounted and companion is not None and companion.snapshot.definition.monstrosity is not None:
        natural_attack=pc_selected_npc_attack_profile(state,actor)
    use = (None if mounted or pc_companion(state,actor) is not None or pc_summon(state,actor) is not None
        else pc_attack_weapon_use(state, actor, target) if pc_attacks
        else npc_attack_weapon_use(state, actor, target)
        if pc_npc_creature_source(state,actor) is not None else None)
    if weapon_use is not _SELECT_EXPLICIT_USE:
        from towr.domain.pc_magic_weapon_models import actor_inventory
        if mounted or type(weapon_use) is not WeaponUse:
            raise TypeError('an explicit physical strike requires its exact actual WeaponUse')
        replace(weapon_use)
        if weapon_use.actor_id!=actor or weapon_use.inventory!=actor_inventory(state,actor):
            raise ValueError('explicit strike implements differ from the actual actor inventory')
        use,skill=weapon_use,weapon_use.skill
    if natural_attack is not None:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
        if (pc_attacks or mounted or type(natural_attack) is not NpcAttackProfile
                or natural_attack.skill not in (Skill.MELEE,Skill.BRAWN) or natural_attack.hands is not None
                or natural_attack not in pc_actor_npc_snapshot(state,actor).definition.attacks
                or not monster_attack_enabled(state,actor,natural_attack)
                or weapon_use is not _SELECT_EXPLICIT_USE):
            raise ValueError('explicit natural strike requires its actual creature-owned ready profile')
        replace(natural_attack)
        use,skill=None,natural_attack.skill
    from towr.domain.pc_hail_arrow_models import selected_hail_arrow
    hail = selected_hail_arrow(state,actor,target,use,window=hail_window or HailArrowWindow.ORDINARY) if (
        weapon_use is _SELECT_EXPLICIT_USE or hail_window is not None) else None
    if hail is not None:
        from towr.domain.pc_magic_weapon_models import magic_weapon_intent_facts
        context,_=magic_weapon_intent_facts(state,actor,target,use)
        return PcAttackWeaponIntent(action_id,actor,target,skill,use,None,None,
            magic_context=context,hail_arrow=hail)
    from towr.domain.pc_opening_models import pc_attack_surprises, pc_reflex_athletics
    from towr.domain.pc_actor_models import pc_actor_injury
    body = pc_actor_injury(state, target)
    from towr.domain.swarm_models import swarm_paid_attack
    from towr.domain.weapon_catalog import WeaponDamageKind,weapon_profile
    from towr.domain.pc_hammerhand_models import selected_hammerhand_effect
    swarm_unopposed = swarm_paid_attack(state,actor,target,action_id) and (
        mounted or use is not None and (weapon_profile(use.kind).damage_kind is not WeaponDamageKind.NONE
            or selected_hammerhand_effect(state,actor,use) is not None)
        or use is None and not pc_attacks and pc_selected_npc_attack_profile(state,actor).damage is not None)
    surprised = pc_attack_surprises(state, actor, target)
    reflex = pc_reflex_athletics(state, target, body.conditions)
    profile = None
    from towr.domain.pc_pit_of_despair_models import pit_burial
    burial = pit_burial(state,target)
    from towr.domain.pc_gullet_models import gullet_inward_attack
    if (swarm_unopposed or gullet_inward_attack(state,actor,target)
            or body.conditions.has(Condition.DEFENCELESS) or surprised and not reflex
            or burial is not None and not burial.monstrosity):
        protection_skill, protection_use = None, None
    elif target not in state.source.pc_activation_order:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        target_snapshot = pc_actor_npc_snapshot(state, target)
        from towr.domain.pc_generated_equipment import npc_protection_test, npc_reflex_athletics_profile
        policy = (next((p for p in (state.source.npc_close_shooting_protection_policies or ())
            if p.actor_id == target), None) if skill is Skill.SHOOTING
            and pc_enemy_range(state, actor, target).value == 'close' else None)
        if surprised and reflex:
            profile = npc_reflex_athletics_profile(state, target)
        elif policy is not None:
            from towr.domain.pc_npc_close_shooting_models import pc_close_shooting_protection_profile
            profile = pc_close_shooting_protection_profile(target_snapshot.definition, policy.skill)
        profile, _ = npc_protection_test(state, target, actor, action_id+':protection', profile, attack_skill=skill)
        protection_skill = profile.skill
        protection_use = (npc_protection_weapon_use(state, target, protection_skill, skill)
            if pc_companion(state,target) is None and pc_summon(state,target) is None
            and pc_npc_creature_source(state,target) is not None else None)
    else:
        from towr.domain.pc_melee_result_models import pc_protection_skill
        member = state.participant(target)
        if surprised and reflex:
            protection_skill = Skill.ATHLETICS
        elif skill is Skill.BRAWN and state.source.participant(target).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
            from towr.domain.pc_generated_ranged_advice import pc_brawn_protection
            protection_skill,_=pc_brawn_protection(state,target,action_id+':protection')
        elif skill in (Skill.SHOOTING, Skill.THROWING) and state.source.participant(target).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
            from towr.domain.pc_generated_ranged_advice import pc_shooting_protection
            protection_skill, _ = pc_shooting_protection(state, target, actor, action_id+':protection',attack_skill=skill)
        else:
            protection_skill = pc_protection_skill(member, skill,
                state.source.participant(target).close_shooting_protection_skill
                if pc_enemy_range(state, actor, target).value == 'close' else None)
            if skill is Skill.MELEE and reflex and protection_skill is Skill.DEFENCE:
                from towr.domain.pc_generated_ranged_advice import pc_reflex_melee_protection
                protection_skill = pc_reflex_melee_protection(state, target, actor, action_id+':protection')
        protection_use = pc_protection_weapon_use(member, protection_skill, skill)
    from towr.domain.pc_distraction_talent_models import (snake_charmer_permission,
        snake_charmer_alternative, preferred_snake_charmer_test)
    snake = snake_charmer_permission(state,actor,target) if (
        not surprised and not mounted and not swarm_unopposed and not gullet_inward_attack(state,actor,target)) else None
    if snake is not None:
        identifier = action_id+':protection'
        if target in state.source.pc_activation_order:
            from towr.domain.pc_melee_result_models import _pc_test
            normal = _pc_test(state,target,identifier,protection_skill,oppose_attack=True,
                weapon_use=protection_use,incoming_attack_skill=skill,focus_actor_id=actor)
        else:
            _,normal = npc_protection_test(state,target,actor,identifier,profile,
                attack_skill=skill,weapon_use=protection_use)
        alternate = snake_charmer_alternative(state,snake,identifier)
        if preferred_snake_charmer_test(alternate,normal):
            protection_skill,protection_use,profile = snake.opportunity.skill,None,None
        else:
            snake = None
    from towr.domain.pc_magic_weapon_models import magic_weapon_intent_facts
    context, dragon_fire = magic_weapon_intent_facts(state,actor,target,use)
    from towr.domain.pc_brawn_displacement_models import selected_brawn_effect
    brawn=selected_brawn_effect(state,actor,target,use)
    from towr.domain.pc_hammerhand_models import selected_hammerhand_effect
    hammerhand=selected_hammerhand_effect(state,actor,use,brawn_effect=brawn)
    return PcAttackWeaponIntent(action_id, actor, target, skill, use,
        protection_skill, protection_use, profile, mounted,
        magic_context=context,dragon_fire=dragon_fire,brawn_effect=brawn,hammerhand_effect=hammerhand,
        natural_attack=natural_attack,snake_charmer=snake,mount_weapon=mount_weapon)


def weapon_use_hand(use):
    """Actual used PC hands, including Shield and additional implements."""
    from towr.domain.pc_weapon_inventory import pc_hand
    from towr.domain.weapon_inventory_models import WeaponGrip
    hands = () if use is None else use.used_hands
    return pc_hand(WeaponGrip.BOTH) if len(hands) == 2 else pc_hand(hands[0]) if hands else None

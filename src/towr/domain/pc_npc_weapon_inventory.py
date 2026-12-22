"""Generated NPC equipment choices and source-bound incidental transitions."""
from towr.domain.injury_models import injury_is_defeated
from dataclasses import dataclass,replace
from towr.domain.pc_actor_models import _actor_query_operation
from towr.domain.pc_musician_effect_models import special_attack_defender_wins_tie

from towr.domain.condition_models import Condition
from towr.domain.weapon_catalog import WeaponGroup,WeaponKind,weapon_profile
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
from towr.domain.weapon_equip_models import WeaponEquipTransition,plan_weapon_equip
from towr.domain.weapon_use_models import build_weapon_use,build_weapon_protection_use
from towr.domain.test_models import Skill


def _creature_source(state,actor):
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    return pc_npc_creature_source(state,actor)


def _source_strength(source, state, actor):
    from towr.domain.faith_creature_source_models import FullCreatureSource
    from towr.domain.pc_npc_potion_models import npc_potion_bonus
    return (source.characteristics.strength if type(source) is FullCreatureSource else source.strength)+npc_potion_bonus(state,actor,'strength')


def _has_unarmed(source):
    from towr.domain.faith_creature_source_models import FullCreatureSource
    # Full natural attacks retain their own declared primary impact. They
    # are not the generated humanoid Unarmed WeaponUse.
    natural=getattr(source,'natural_combat',None)
    return (type(source) is not FullCreatureSource and source.brawn is not None
        and (natural is None or natural.usable_hands))


def _has_natural(source):
    from towr.domain.faith_creature_source_models import FullCreatureSource
    return (any(profile.hands is None for profile in source.definition.attacks) if type(source) is FullCreatureSource
        else _has_unarmed(source) or getattr(source,'natural_combat',None) is not None
            or bool((source.monstrosity or source.brute_wounds) and (source.monstrosity or source.brute_wounds).natural_attacks))


def npc_equipped_attack_profile(source,item_id,grip,*,foreign_item=None):
    """Bind physical items to existing typed combat mechanics, never a fake NPC.

    A full creature retains its declared profile identity and secondary effects.
    Its physical weapon's primary mechanics must match the canonical item.
    Natural attacks have no physical hands and cannot satisfy this binding.
    """
    from towr.domain.generated_npc_models import GeneratedNpc,generated_weapon_attack_profile
    from towr.domain.faith_creature_source_models import FullCreatureSource,validate_creature_source
    from towr.domain.faith_prayer_test_models import _same
    validate_creature_source(source)
    if foreign_item is not None:
        from towr.domain.weapon_inventory_models import WeaponUnitState
        if type(foreign_item) is not WeaponUnitState or foreign_item.id!=item_id:
            raise ValueError('transferred Attack requires its exact physical unit')
        replace(foreign_item)
        _validate_transferred_weapon_capability(source,foreign_item,grip)
    if type(source) is GeneratedNpc:
        if foreign_item is None:return generated_weapon_attack_profile(source,item_id,grip)
        from towr.domain.generated_npc_models import _generated_weapon_attack
        profile=_generated_weapon_attack(source,foreign_item.source,grip)
        return replace(profile,id='transferred:'+foreign_item.id+':'+grip.value)
    if type(source) is not FullCreatureSource:raise TypeError('equipped Attack requires its complete actual creature source')
    if type(grip) is not WeaponGrip:raise TypeError('equipped Attack requires its exact physical WeaponGrip')
    required=(WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH else (grip,)
    if any(hand not in source.usable_hands for hand in required):
        raise ValueError('equipped Attack requires its actual source-declared usable hands')
    item=(foreign_item.source if foreign_item is not None else
        next((item for item in source.weapons if item.id==item_id),None))
    if item is None:raise ValueError('equipped Attack cannot borrow a foreign physical item')
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile
    from towr.domain.attack_models import DamageProfile,ConditionImpactSpec,HazardImpactSpec
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands,RangedWeaponRange,RangedWeaponId,ranged_weapon_combat_profile
    from towr.domain.test_models import InlineProfile
    from towr.domain.weapon_catalog import weapon_printed_damage
    from towr.domain.weapon_range_models import weapon_optimum_range
    from towr.domain.weapon_impact_preparation import ROCK_IMPACT_RULE_ID,OIL_IMPACT_RULE_ID,BLAST_IMPACT_RULE_ID
    weapon=weapon_profile(item.kind)
    if grip is WeaponGrip.BOTH and not (weapon.variable_grip or weapon.hands is RangedWeaponHands.TWO_HANDED):
        raise ValueError('equipped Attack cannot invent a two-handed weapon grip')
    if weapon.hands is RangedWeaponHands.TWO_HANDED and grip is not WeaponGrip.BOTH:
        raise ValueError('a printed two-handed weapon requires Both hands')
    strength=source.characteristics.strength
    if item.kind is WeaponKind.WEIGHTED_NET:
        from towr.domain.pc_weighted_net_models import weighted_net_profile
        expected=weighted_net_profile(source.characteristics.ballistic_skill,source.skills.throwing,strength)
    elif weapon.group is WeaponGroup.SHOOTING:
        if source.ranged is None:raise ValueError('physical Shooting needs its actual ammunition and trait permissions')
        printed=ranged_weapon_combat_profile(RangedWeaponId(item.kind.value))
        expected=NpcAttackProfile('physical:binding','RULE-EQUIPMENT-004:'+item.kind.value,Skill.SHOOTING,
            InlineProfile(source.characteristics.ballistic_skill,source.skills.shooting),
            DamageProfile(weapon_printed_damage(item.kind,strength=strength)),
            printed.optimum_range_min,printed.optimum_range_max,printed.hands,ignores_armour=printed.ignores_armour)
    elif weapon.group is WeaponGroup.THROWING:
        minimum,maximum=weapon_optimum_range(item.kind,strength=strength)
        condition={WeaponKind.ROCK:ConditionImpactSpec(Condition.STAGGERED,ROCK_IMPACT_RULE_ID),
            WeaponKind.OIL_FLASK:ConditionImpactSpec(Condition.ABLAZE,OIL_IMPACT_RULE_ID)}.get(item.kind)
        hazard=HazardImpactSpec(3,Skill.ENDURANCE,BLAST_IMPACT_RULE_ID) if item.kind is WeaponKind.BLASTING_CHARGE else None
        damage=weapon_printed_damage(item.kind,strength=strength)
        expected=NpcAttackProfile('physical:binding','RULE-EQUIPMENT-005:'+item.kind.value,Skill.THROWING,
            InlineProfile(source.characteristics.ballistic_skill,source.skills.throwing),
            None if damage is None else DamageProfile(damage),minimum,maximum,RangedWeaponHands.ONE_HANDED,
            condition_impact=condition,hazard_impact=hazard)
    else:
        hands=RangedWeaponHands.TWO_HANDED if grip is WeaponGrip.BOTH else RangedWeaponHands.ONE_HANDED
        rule=('RULE-MAGIC-ITEM-003:' if foreign_item is not None and weapon.magical else 'RULE-EQUIPMENT-003:')+item.kind.value
        expected=NpcAttackProfile('physical:binding',rule,weapon.skill,
            InlineProfile(source.characteristic_for_skill(weapon.skill),source.skill_rating(weapon.skill)),
            DamageProfile(weapon_printed_damage(item.kind,strength=strength,two_handed=hands is RangedWeaponHands.TWO_HANDED)),
            RangedWeaponRange.CLOSE,weapon.maximum_range,hands)
        from towr.domain.ogre_models import ogre_greathammer_profile
        printed=ogre_greathammer_profile(source.definition)
        if item.kind is WeaponKind.GREATHAMMER and printed is not None:
            expected=replace(expected,test_profile=printed.test_profile)
    if foreign_item is not None:
        if item.kind is WeaponKind.DRAGON_BOW:
            expected=replace(expected,source_rule_id='RULE-MAGIC-ITEM-003:'+item.kind.value)
        return replace(expected,id='transferred:'+foreign_item.id+':'+grip.value)
    def matches(profile):
        if profile.hands is None:return False
        if (profile.test_profile.base_dice,profile.test_profile.threshold,profile.test_profile.maximum_dice)!=(
                expected.test_profile.base_dice,expected.test_profile.threshold,expected.test_profile.maximum_dice):return False
        return all(_same(getattr(profile,name),getattr(expected,name)) for name in (
            'skill','damage','range_min','range_max','hands','ignores_armour','condition_impact','hazard_impact'))
    candidates=tuple(profile for profile in source.definition.attacks if matches(profile))
    if len(candidates)!=1:
        raise ValueError('physical creature item needs exactly one declared Attack with its canonical primary mechanics')
    return candidates[0]


def _validate_transferred_weapon_capability(source,item,grip):
    """The holder's real skills/preparation authorize use of the acquired unit."""
    from towr.domain.generated_npc_models import GeneratedNpc
    from towr.domain.weapon_inventory_models import weapon_reload_target
    from towr.domain.weapon_capability_models import weapon_ranged_requirements
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    profile=weapon_profile(item.kind)
    if item.kind is WeaponKind.OGRE_PISTOL:
        raise ValueError('transferred Ogre Pistol needs new holder fit confirmation')
    if item.kind is WeaponKind.HOCHLAND_SHARPSHOOTER_RIFLE:
        from towr.domain.npc_support_models import npc_support_source
        support=source.support if type(source) is GeneratedNpc else npc_support_source(source.definition)
        if support is None or not (support.rapid_reload and support.snipers_nest):
            raise ValueError('Sharpshooter rifle requires its confirmed holder capabilities')
    if type(source) is GeneratedNpc:
        if profile.skill is Skill.BRAWN and source.brawn is None:
            raise ValueError('transferred Brawn weapon requires actual Brawn')
        if profile.group is WeaponGroup.THROWING and (source.throwing is None or (source.ballistic_skill is None and source.ranged is None)):
            raise ValueError('transferred throwing weapon requires actual Throwing and Ballistic Skill')
    if profile.group is not WeaponGroup.SHOOTING:return
    requirements=weapon_ranged_requirements((item.kind,))
    facts=source.ranged
    if facts is None or not facts.ammunition_supply_confirmed:
        raise ValueError('transferred shooting weapon requires actual ammunition supply')
    if requirements.firearm and not (facts.has_blackpowder_lore and facts.has_blackpowder_kit):
        raise ValueError('transferred firearm requires actual Blackpowder Lore and Kit')
    if type(source) is GeneratedNpc:
        if weapon_reload_target(item.kind) is not None and (source.initiative is None or source.dexterity is None):
            raise ValueError('transferred Exacting weapon requires actual Dexterity')
        if profile.hands is RangedWeaponHands.TWO_HANDED and (source.initiative is None or source.awareness is None):
            raise ValueError('transferred two-handed Shooting requires actual Awareness')


def npc_unit_attack_profile(state,actor,item,grip):
    """Select mechanics from the holder, with the original unit as witness."""
    source=_creature_source(state,actor)
    if source is None:raise ValueError('physical NPC attack requires its complete actual source')
    if item.initial_actor_id==actor:
        return npc_equipped_attack_profile(source,item.source_item_id,grip)
    return npc_equipped_attack_profile(source,item.id,grip,foreign_item=item)


def npc_selected_weapon_profile(state,actor):
    enemy=state.enemy(actor)
    source=_creature_source(state,actor)
    if source is None:return None
    from towr.domain.pc_monstrosity_attack_models import selected_natural_primary
    natural=selected_natural_primary(state,actor)
    if natural is not None:return natural
    from towr.domain.faith_creature_source_models import FullCreatureSource
    if type(source) is FullCreatureSource:
        inventory=enemy.state.weapon_inventory
        item=None if inventory is None else inventory.active
        if item is None or item.location is not WeaponItemLocation.HELD:
            from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
            return next((profile for profile in source.definition.attacks
                if profile.hands is None and profile.id in enemy.state.available_attack_ids
                and monster_attack_enabled(state,actor,profile)),None)
        return npc_unit_attack_profile(state,actor,item,item.grip)
    # Admission independently rederives/binds every item/grip profile. Query
    # the actual stored profile instead of rebuilding its complete source for
    # every range/risk calculation. Constructors keep their full validation.
    from towr.domain.pc_actor_models import _readmit_actor_snapshot, _actor_query_admissions
    from towr.domain._pc_runtime_frame import owned_pc_runtime_frame
    prepared = owned_pc_runtime_frame(state)
    query_scope = prepared is not None or _actor_query_admissions.get() is not None
    if query_scope and prepared is None:
        _readmit_actor_snapshot(enemy)
    inventory=enemy.state.weapon_inventory
    item=None if inventory is None else inventory.active
    if item is None or item.location is not WeaponItemLocation.HELD:
        if _has_unarmed(source):
            if not query_scope:
                from towr.domain.generated_npc_models import generated_unarmed_attack_profile
                return generated_unarmed_attack_profile(source)
            return next(profile for profile in enemy.definition.attacks if profile.id=='generated:unarmed')
        if item is None:return None
    from towr.domain.generated_npc_models import generated_weapon_attack_id
    grip=item.grip or item.source.initial_grip
    if grip is None:
        from towr.domain.ranged_weapon_profiles import RangedWeaponHands
        grip=(WeaponGrip.BOTH if weapon_profile(item.kind).hands is RangedWeaponHands.TWO_HANDED else WeaponGrip.LEFT)
    if item.initial_actor_id!=actor:
        return npc_unit_attack_profile(state,actor,item,grip)
    if not query_scope:
        from towr.domain.generated_npc_models import generated_weapon_attack_profile
        return generated_weapon_attack_profile(source,item.source_item_id,grip)
    identifier=generated_weapon_attack_id(item.source_item_id,grip)
    selected=next((profile for profile in enemy.definition.attacks if profile.id==identifier),None)
    if selected is None:
        raise ValueError('selected NPC item/grip has no actual generated Attack profile')
    return selected


def _usable_npc_grips(state,enemy):
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    available=pc_actor_usable_hands(state,enemy.state.actor_id)
    return tuple(hand for hand in available
        if hand not in enemy.state.tool_inventory.occupied_hands)


def npc_has_working_shield(state,actor):
    enemy=state.enemy(actor)
    if not enemy.state.holds_shield:
        return False
    from towr.domain.injury_models import CharacterInjuryState
    inventory=enemy.state.weapon_inventory
    if type(enemy.state.injury) is not CharacterInjuryState and inventory is None:
        # A numeric authored profile has no source-owned Shield hand. Keep
        # its existing declaration unless a restored body actually limits it.
        from towr.domain.pc_miracle_life_models import returned_profile_function
        function=returned_profile_function(state,actor)
        return function is None or len(function.usable_hands)==2
    return inventory is not None and inventory.shield_hand in _usable_npc_grips(state,enemy)


def npc_attack_weapon_use(state,actor,target=None):
    from towr.domain._pc_runtime_frame import pc_owned_query
    return pc_owned_query(state,'npc-attack-weapon',(actor,target),
        lambda:_npc_attack_weapon_use(state,actor,target))


def _npc_attack_weapon_use(state,actor,target):
    enemy=state.enemy(actor)
    source=_creature_source(state,actor)
    if source is None:return None
    inventory=enemy.state.weapon_inventory
    primary=None if inventory is None else inventory.active
    if primary is None or primary.location is not WeaponItemLocation.HELD:
        from towr.domain.pc_monstrosity_attack_models import selected_natural_primary
        if selected_natural_primary(state,actor) is not None:return None
        return build_weapon_use(actor,inventory,None,usable_hands=_usable_npc_grips(state,enemy)) if _has_unarmed(source) else None
    # Validate the selected physical item before constructing its K1 use.
    npc_unit_attack_profile(state,actor,primary,primary.grip)
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    if (weapon_profile(primary.kind).group in (WeaponGroup.SHOOTING,WeaponGroup.THROWING)
            and actor_bound_to_chivalric_combat(state,actor)):
        return None
    try:base=build_weapon_use(actor,inventory,primary.id,usable_hands=_usable_npc_grips(state,enemy))
    except ValueError:return None
    from towr.domain.weapon_effect_preparation import weapon_test_modifiers,weapon_damage_preparation
    from towr.domain.pc_shield_models import pc_shield_resilience
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_medical_models import effective_medical_injury
    conditions=None if target is None else effective_medical_injury(state,target).conditions
    actor_conditions=effective_medical_injury(state,actor).conditions
    resilience=(None if target is None else pc_shield_resilience(state,target)
        if target in state.source.pc_activation_order else pc_actor_npc_snapshot(state,target).state.current_resilience)
    def value(use):
        mods=weapon_test_modifiers(use,actor_conditions,target_conditions=conditions,
            target_mounted=target is not None and pc_is_mounted(state,target),
            talents=enemy.definition.talents).modifiers
        from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
        prepared=None if resilience is None else weapon_damage_preparation(use,
            _source_strength(source,state,actor),resilience,
            actor_mounted=pc_is_mounted(state,actor),
            enchanted_item_ids=pc_prayer_enchanted_item_ids(state,use))
        damage=()
        ignored=0
        if prepared is not None and prepared.damage is not None:
            from towr.domain.attack_models import DamageImpactSpec,effective_damage_modifiers,effective_ignores_armour
            from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
            impact=pc_faith_weapon_impact(state,use,target,DamageImpactSpec(prepared.damage,resilience,
                ignores_armour=prepared.ignores_armour,damage_modifiers=prepared.modifiers,
                magical_source=prepared.magical_source))
            damage=effective_damage_modifiers(impact)
            ignored=resilience.total-resilience.without_armour if effective_ignores_armour(impact) else 0
        from towr.domain.pc_magic_weapon_models import magic_contributor_value
        return sum(mod.amount for mod in mods if mod.amount<0 or not actor_conditions.has(Condition.DRAINED))*.25+(
            sum(mod.amount for mod in damage)+ignored)+(
                0 if target is None else magic_contributor_value(state,use,target))
    best,score=base,value(base)
    for item in inventory.items:
        if item.id==primary.id or item.location is not WeaponItemLocation.HELD:continue
        try:use=build_weapon_use(actor,inventory,primary.id,(item.id,),_usable_npc_grips(state,enemy))
        except ValueError:continue
        candidate=value(use)
        if candidate>score+1e-12:best,score=use,candidate
    return best


def npc_protection_weapon_use(state,actor,skill,attack_skill=Skill.MELEE):
    from towr.domain._pc_runtime_frame import pc_owned_query
    return pc_owned_query(state,'npc-protection-weapon',(actor,skill,attack_skill),
        lambda:_npc_protection_weapon_use(state,actor,skill,attack_skill))


def _npc_protection_weapon_use(state,actor,skill,attack_skill):
    enemy=state.enemy(actor);inventory=enemy.state.weapon_inventory
    from towr.domain.pc_medical_models import effective_medical_injury
    actor_conditions=effective_medical_injury(state,actor).conditions
    if inventory is None or skill not in (Skill.DEFENCE,Skill.MELEE):return None
    held=tuple(item.id for item in inventory.items if item.location is WeaponItemLocation.HELD)
    shield=npc_has_working_shield(state,actor)
    if skill is Skill.DEFENCE and attack_skill in (Skill.SHOOTING,Skill.THROWING):
        if not shield:return None
    candidates=(held, *((identifier,) for identifier in held), ())
    from towr.domain.weapon_effect_preparation import weapon_test_modifiers
    best=None;score=float('-inf')
    for ids in candidates:
        try:use=build_weapon_protection_use(actor,inventory,skill,ids,shield,_usable_npc_grips(state,enemy))
        except ValueError:continue
        mods=weapon_test_modifiers(use,actor_conditions,
            talents=enemy.definition.talents).modifiers
        value=sum(mod.amount for mod in mods if mod.amount<0 or not actor_conditions.has(Condition.DRAINED))
        if value>score:best,score=use,value
    return best


@dataclass(frozen=True,slots=True)
class _NpcInventoryView:
    previous: object
    updates: dict
    def __post_init__(self):
        if type(self.updates) is not dict or any(type(name) is not str for name in self.updates):
            raise TypeError('NPC inventory proposal requires its exact named body-bank updates')
    def __getattr__(self,name):return self.updates[name] if name in self.updates else getattr(self.previous,name)
    def enemy(self,actor):
        original=next((enemy for enemy in self.enemies if enemy.state.actor_id==actor),None)
        if original is not None:return original
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        return MorrPhysicalView(self.previous,self.updates).enemy(actor)
    @property
    def live_enemies(self):
        from towr.domain.pc_actor_models import pc_combatant_actor_ids
        from towr.domain.turn_models import CombatSide
        return tuple(self.enemy(actor) for actor in pc_combatant_actor_ids(self,CombatSide.OPPOSITION))


def _view(state,actor,inventory):
    enemy=state.enemy(actor)
    armed=any(item.location is WeaponItemLocation.HELD for item in inventory.items)
    changed=replace(enemy,state=replace(enemy.state,weapon_inventory=inventory,wields_weapon=armed,
        holds_shield=inventory.shield_hand is not None,
        available_attack_ids=npc_inventory_attack_ids(enemy.definition,inventory)))
    from towr.domain.pc_actor_models import pc_actor_npc_update
    return _NpcInventoryView(state,pc_actor_npc_update(state,actor,snapshot=changed))


def npc_inventory_attack_ids(definition,inventory):
    held=inventory is not None and any(item.location is WeaponItemLocation.HELD for item in inventory.items)
    return tuple(profile.id for profile in definition.attacks if held or profile.hands is None)


def _plan(state,actor,item,grip,*,reload=False):
    inventory=state.enemy(actor).state.weapon_inventory
    usable=_usable_npc_grips(state,state.enemy(actor))
    if reload and len(usable)!=2:
        raise ValueError('Reload cannot use a hand occupied by an actual instrument')
    needed={WeaponGrip.LEFT,WeaponGrip.RIGHT} if grip is WeaponGrip.BOTH else {grip}
    held=tuple((other.id,other.grip) for other in inventory.items
        if not reload and other.id!=item.id and other.location is WeaponItemLocation.HELD
        and not needed.intersection((WeaponGrip.LEFT,WeaponGrip.RIGHT)
            if other.grip is WeaponGrip.BOTH else (other.grip,)))
    if ((item.id,grip),*held)==tuple((other.id,other.grip) for other in inventory.items
            if other.location is WeaponItemLocation.HELD) and inventory.active_item_id==item.id:
        return None
    transition=plan_weapon_equip(actor,state.round_state.round_number,inventory,
        held_items=((item.id,grip),*held),active_item_id=item.id,
        usable_hands=usable)
    for binding in state.briarroot_bindings:
        from towr.domain.pc_briarroot_models import BriarrootWeaponKind
        if (binding.attacker_id==actor and binding.kind is BriarrootWeaponKind.HELD
                and transition.after.item(binding.weapon_id).location is not WeaponItemLocation.HELD):
            raise ValueError('an NPC cannot stow its actually Briarroot-bound weapon')
    return transition


def _utility(view,actor,*,help_successes=0,aim_bonus=0,ignore_aim=False,automatic_help=None):
    from towr.domain.pc_oath_models import npc_oath_attack_blocked
    if npc_oath_attack_blocked(view, actor):
        return -1.0
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
    from towr.domain.reload_models import ranged_weapon_is_loaded
    from towr.domain.pc_tactical_models import _distribution,_impact_value
    from towr.domain.pc_generated_ranged_advice import pc_shooting_protection
    from towr.domain.pc_melee_result_models import _pc_test,pc_protection_skill
    from towr.domain.pc_shield_models import pc_shield_resilience
    from towr.domain.weapon_effect_preparation import weapon_test_modifiers,weapon_damage_preparation
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.test_models import TestRequest, DiceModifier
    profile=npc_selected_weapon_profile(view,actor)
    from towr.domain.pc_battlefield_movement_models import _enemies
    target=next(iter(_enemies(view,actor)),None)
    if profile is None or target is None:return -1.0
    use=npc_attack_weapon_use(view,actor,target)
    from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID
    if getattr(profile.condition_impact,'rule_id',None)==OGRE_SHOVE_RULE_ID:use=None
    if use is None and profile.hands is not None:return -1.0
    # Movement is a genuine subsequent transition. A melee approach is useful;
    # a Close-forbidden shot cannot be manufactured in the stationary scene.
    available=pc_battlefield_attack_available(view,actor,target)
    if not available and (profile.skill not in (Skill.MELEE,Skill.BRAWN,Skill.THROWING) or view.battlefield is None):return -1.0
    from towr.domain.pc_medical_models import effective_medical_injury,medical_effective_body
    enemy=view.enemy(actor);member=medical_effective_body(view,target)
    actor_conditions=effective_medical_injury(view,actor).conditions
    source=_creature_source(view,actor)
    mods=() if use is None else weapon_test_modifiers(use,actor_conditions,
        target_conditions=member.injury.conditions,target_mounted=pc_is_mounted(view,target),
        talents=enemy.definition.talents).modifiers
    from towr.domain.pc_hatred_models import pc_hatred_melee_modifiers
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    from towr.domain.pc_troll_stupidity_models import stupidity_modifiers
    mods=(*mods,*stupidity_modifiers(view,actor),*pc_hatred_melee_modifiers(view,actor,target,profile.skill),
        *pc_npc_distraction_test_modifiers(view,actor,target))
    if profile.skill is Skill.MELEE:
        from towr.domain.pc_npc_grudge_models import pc_npc_grudge_melee_modifiers
        mods=(*mods,*pc_npc_grudge_melee_modifiers(view,actor,target))
    if actor_conditions.has(Condition.DRAINED):mods=tuple(mod for mod in mods if mod.amount<=0)
    if help_successes and not actor_conditions.has(Condition.DRAINED):
        from towr.domain.help_models import HELP_BONUS_RULE_ID
        mods=(*mods,DiceModifier(HELP_BONUS_RULE_ID,help_successes))
    if profile.skill in (Skill.SHOOTING, Skill.THROWING) and not actor_conditions.has(Condition.DRAINED):
        from towr.domain.aim_models import AIM_FOLLOW_UP_RULE_ID
        from towr.domain.pc_npc_aim_models import npc_aim_attack_modifiers
        if aim_bonus:
            mods = (*mods, DiceModifier(AIM_FOLLOW_UP_RULE_ID, aim_bonus))
        elif not ignore_aim:
            mods = (*mods, *npc_aim_attack_modifiers(view, actor, target))
    from towr.domain.pc_npc_potion_models import npc_enhanced_profile
    attacker=TestRequest('tactics:npc-inventory',npc_enhanced_profile(view,actor,profile.skill,profile.test_profile),mods)
    if use is not None and use.kind is WeaponKind.HOCHLAND_SHARPSHOOTER_RIFLE:
        from towr.domain.pc_npc_aim_models import current_npc_aim
        from towr.domain.ranged_weapon_attack_preparation_models import SHARPSHOOTER_UNAIMED_RULE_ID
        from towr.domain.test_models import QualityModifier, TestQuality
        aim = None if ignore_aim else current_npc_aim(view, actor)
        if not aim_bonus and (aim is None or aim.bonus.target_id != target):
            attacker = replace(attacker, quality_modifiers=(*attacker.quality_modifiers,
                QualityModifier(SHARPSHOOTER_UNAIMED_RULE_ID, TestQuality.GRIM)))
    from towr.domain.pc_npc_help_models import forecast_automatic_help
    attacker=forecast_automatic_help(view,actor,profile.skill,attacker,automatic_help)
    if profile.skill is Skill.MELEE:
        from towr.domain.pc_necromancy_models import vanhel_melee_test
        attacker=vanhel_melee_test(view,actor,attacker)
        from towr.domain.pc_greenskin_magic_models import greenskin_attack_modifiers
        attacker=replace(attacker,dice_modifiers=(*attacker.dice_modifiers,*greenskin_attack_modifiers(view,actor,profile.skill)))
        from towr.domain.pc_my_will_be_done_models import my_will_melee_test
        attacker=my_will_melee_test(view,actor,attacker)
    from towr.domain.pc_npc_command_models import offensive_command_test
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_allows_outnumbering
    if profile.skill is Skill.MELEE and (view.source.facts.outnumbering_bonus_approved or enemy.definition.swarm is not None) and pc_battlefield_allows_outnumbering(view,actor,target_id=target) and not actor_conditions.has(Condition.DRAINED):
        from towr.domain.pc_npc_ability_models import pc_npc_outnumbering_modifier
        attacker=replace(attacker,dice_modifiers=(*attacker.dice_modifiers,pc_npc_outnumbering_modifier(enemy.definition)))
    attacker=offensive_command_test(view,actor,attacker,profile.skill,charging=current_pc_charge(view,actor) is not None)
    from towr.domain.pc_professional_pride_models import weapon_pride_test
    attacker=weapon_pride_test(view,actor,attacker,use)
    from towr.domain.pc_night_dweller_models import night_dweller_forecast_test
    attacker=night_dweller_forecast_test(view,actor,target,profile.skill,attacker,actor_conditions)
    target_is_pc=target in view.source.pc_activation_order
    if not target_is_pc:
        from towr.domain.pc_generated_equipment import npc_protection_test
        _,protection=npc_protection_test(view,target,actor,'tactics:npc-inventory:defence',attack_skill=profile.skill)
    elif profile.skill in (Skill.SHOOTING,Skill.THROWING):
        _,protection=pc_shooting_protection(view,target,actor,'tactics:npc-inventory:defence',attack_skill=profile.skill)
    elif profile.skill is Skill.BRAWN and view.source.participant(target).policy.value=='automatic_combat':
        from towr.domain.pc_generated_ranged_advice import pc_brawn_protection
        _,protection=pc_brawn_protection(view,target,'tactics:npc-inventory:defence')
    else:
        skill=pc_protection_skill(member,profile.skill)
        protection=_pc_test(view,target,'tactics:npc-inventory:defence',skill,oppose_attack=True,
            incoming_attack_skill=profile.skill,focus_actor_id=actor)
    opposed=(1.0,) if member.injury.conditions.has(Condition.DEFENCELESS) else _distribution(protection)
    from towr.domain.pc_hammerhand_models import selected_hammerhand_effect,hammerhand_impact
    hammerhand=None if use is None else selected_hammerhand_effect(view,actor,use)
    from towr.domain.swarm_models import is_swarm_injury,swarm_progress_value
    swarm_target=is_swarm_injury(member.injury)
    if swarm_target and hammerhand is None and profile.damage is None and (
            use is None or use.kind is not WeaponKind.BLASTING_CHARGE):
        return 0.0
    from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID
    if getattr(profile.condition_impact,'rule_id',None)==OGRE_SHOVE_RULE_ID:
        from towr.domain.pc_tactical_models import stagger_attack_value
        return stagger_attack_value(_distribution(attacker),opposed,member.injury.conditions.has(Condition.STAGGERED),
            defender_wins_ties=special_attack_defender_wins_tie(view,target))*(1 if available else .5)
    if (use is not None and use.kind is WeaponKind.UNARMED or use is None
            and profile.condition_impact is not None and profile.condition_impact.condition is Condition.STAGGERED) and hammerhand is None:
        from towr.domain.pc_tactical_models import stagger_attack_value
        from towr.domain.pc_bash_advice import bash_follow_up_value
        return (stagger_attack_value(_distribution(attacker),opposed,
            member.injury.conditions.has(Condition.STAGGERED),
            defender_wins_ties=special_attack_defender_wins_tie(view,target))
            +(bash_follow_up_value(view,actor,target,_distribution(attacker),opposed) if use is not None else 0))*(1 if available else .5)
    if profile.skill is Skill.THROWING and use is not None:
        from towr.domain.pc_weapon_area_models import throwing_special_value
        special=throwing_special_value(view,actor,target,use.kind,_distribution(attacker),opposed)
        if special is not None:return special
    resilience=(pc_shield_resilience(view,target) if target_is_pc else view.enemy(target).state.current_resilience)
    if use is None:
        if profile.damage is None:return -1.0
        from towr.domain.attack_models import DamageImpactSpec
        impact=DamageImpactSpec(profile.damage,resilience,ignores_armour=profile.ignores_armour)
    elif hammerhand is not None:
        impact=hammerhand_impact(hammerhand,actor,use,_source_strength(source,view,actor),resilience)
    else:
        from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
        from towr.domain.attack_models import DamageImpactSpec
        damage=weapon_damage_preparation(use,_source_strength(source,view,actor),resilience,
            actor_mounted=pc_is_mounted(view,actor),
            enchanted_item_ids=pc_prayer_enchanted_item_ids(view,use))
        impact=DamageImpactSpec(damage.damage,resilience,ignores_armour=damage.ignores_armour,
            damage_modifiers=damage.modifiers,magical_source=damage.magical_source)
    from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
    from towr.domain.attack_models import effective_damage_modifiers,effective_ignores_armour
    impact=pc_faith_weapon_impact(view,use,target,impact)
    damage_profile=impact.damage
    base=damage_profile.base+sum(mod.amount for mod in effective_damage_modifiers(impact))
    resistance=resilience.without_armour if effective_ignores_armour(impact) else resilience.total
    value=swarm_progress_value(member.injury,_distribution(attacker)) if swarm_target else _impact_value(_distribution(attacker),opposed,
        base,resistance,
        damage_profile.success_multiplier,member.injury.conditions.has(Condition.STAGGERED),
        member.injury.conditions.has(Condition.DEFENCELESS),
        defender_wins_ties=special_attack_defender_wins_tie(view,target))
    if profile.skill is Skill.BRAWN and use is not None and not swarm_target:
        from towr.domain.pc_bash_advice import bash_follow_up_value
        value+=bash_follow_up_value(view,actor,target,_distribution(attacker),opposed,
            parent_damage=(base,damage_profile.success_multiplier,resilience.total))
    if profile.skill is Skill.SHOOTING:
        weapon=pc_npc_ranged_weapon(view,actor)
        if not ranged_weapon_is_loaded(weapon):
            from towr.domain.pc_npc_ranged_models import pc_active_npc_ranged_profile
            facts=pc_active_npc_ranged_profile(view,actor).dexterity_profile
            remaining=max(1,weapon.required_successes-weapon.exacting.accumulated_successes)
            mean=facts.base_dice*facts.threshold/10
            scene = view.source.battlefield
            if scene is not None and scene.reload_help:
                from towr.domain.pc_npc_ranged_models import npc_ranged_reload_test
                from towr.domain.pc_reload_help_models import reload_test_id
                request = npc_ranged_reload_test(view,actor,reload_test_id(view,actor,weapon),assisted=True)
                from towr.domain.help_models import HELP_BONUS_RULE_ID
                if any(mod.rule_id == HELP_BONUS_RULE_ID for mod in request.dice_modifiers):
                    mean = sum(successes * chance for successes,chance in enumerate(_distribution(request)))
            value/=1+remaining/max(mean,.1)
    return value if available else value*.5


@dataclass(frozen=True,slots=True)
class PcNpcWeaponEquipProof:
    transition: WeaponEquipTransition
    @property
    def actor_id(self):return self.transition.actor_id
    def __post_init__(self):
        if type(self.transition) is not WeaponEquipTransition:raise TypeError('NPC equip needs its exact transition')
        replace(self.transition)


@_actor_query_operation
def expected_npc_weapon_equip(state):
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:
        return None  # The first phase operates on the shared, already ready equipment.
    from towr.domain.pc_apparition_models import apparition_restricts_preparation
    if apparition_restricts_preparation(state):
        return None
    from towr.domain.pc_pit_of_despair_models import pit_restricts_preparation
    turn = state.round_state.active_turn
    if turn is not None and pit_restricts_preparation(state,turn.actor_id):
        return None
    from towr.domain.pc_bound_object_models import selected_bound_weapon_instance
    if selected_bound_weapon_instance(state) is not None:return None
    from towr.domain.pc_medical_tactics import committed_medical_intent
    if committed_medical_intent(state) is not None:return None
    from towr.domain.pc_bash_attack_models import expected_bash_npc_equip
    bash=expected_bash_npc_equip(state)
    if bash is not None:return bash
    from towr.domain.pc_quick_throw_models import expected_quick_throw_npc_equip
    quick_throw = expected_quick_throw_npc_equip(state)
    if quick_throw is not None:
        return quick_throw
    turn=state.round_state.active_turn
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if (turn is None or turn.actor_id not in pc_npc_actor_ids(state) or turn.action_slots
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):return None
    from towr.domain.pc_earth_spirit_models import selected_earth_spirit_order
    from towr.domain.pc_spatial_illusion_models import selected_beast_action
    from towr.domain.pc_screaming_skull_models import selected_skull_strike
    from towr.domain.pc_vitae_models import selected_vitae
    if (selected_beast_action(state,paid=True) is not None or selected_earth_spirit_order(state,paid=True) is not None
            or selected_skull_strike(state) is not None or selected_vitae(state) is not None):
        return None  # These actions use the currently ready equipment, if any.
    actor=turn.actor_id;enemy=state.enemy(actor);inventory=enemy.state.weapon_inventory
    from towr.domain.pc_help_models import selected_scene_help
    if selected_scene_help(state) is not None:
        return None
    from towr.domain.pc_npc_help_models import pc_npc_help_beneficiary
    if pc_npc_help_beneficiary(state) is not None:
        return None
    source=_creature_source(state,actor)
    from towr.domain.pc_medical_models import effective_medical_injury
    actor_conditions=effective_medical_injury(state,actor).conditions
    if actor_conditions.has(Condition.BROKEN):
        return None
    if (source is None or inventory is None or injury_is_defeated(enemy.state.injury)
            or any(actor_conditions.has(condition) for condition in (Condition.DEFENCELESS,Condition.BROKEN))):return None
    if (len(inventory.items)==1 and inventory.active is not None
            and inventory.active.location is WeaponItemLocation.HELD
            and not weapon_profile(inventory.active.kind).variable_grip
            and not _has_natural(source)):
        return None  # No alternative item or grip can require an equip transition.
    from towr.domain.turn_models import CombatTurnStartResult
    for proof in reversed(state.history):
        if type(proof) is CombatTurnStartResult:break
        if type(proof) is PcNpcWeaponEquipProof and proof.actor_id==actor:return None
    # Source order and current selection break exact utility ties.
    best=None;value=_utility(state,actor)
    if _has_natural(source) and inventory.active_item_id is not None:
        unarmed=replace(inventory,active_item_id=None)
        candidate=_utility(_view(state,actor,unarmed),actor)
        if candidate>value+1e-12:
            best=WeaponEquipTransition(actor,state.round_state.round_number,inventory,unarmed)
            value=candidate
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    for item in inventory.items:
        if item.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):continue
        profile=weapon_profile(item.kind)
        grips=((WeaponGrip.BOTH,WeaponGrip.LEFT,WeaponGrip.RIGHT) if profile.variable_grip else
            (WeaponGrip.BOTH,) if profile.hands is RangedWeaponHands.TWO_HANDED else
            (item.grip,WeaponGrip.LEFT,WeaponGrip.RIGHT) if item.grip is not None else (WeaponGrip.LEFT,WeaponGrip.RIGHT))
        for grip in dict.fromkeys(grips):
            empty=item.reload is not None and not item.reload.loaded
            try:plan=_plan(state,actor,item,grip,reload=empty)
            except ValueError:continue
            if plan is None:continue
            try:npc_unit_attack_profile(state,actor,item,grip)
            except ValueError:continue
            candidate=_utility(_view(state,actor,plan.after),actor)
            # Reload really needs a free other hand even at an equal score.
            prepare_reload=(item.id==inventory.active_item_id and empty and plan.changes_equipment)
            if candidate>value+1e-12 or prepare_reload and candidate>=value-1e-12:
                best,value=plan,candidate
    return None if best is None else PcNpcWeaponEquipProof(best)


def apply_npc_weapon_equip(state,proof):
    if proof.actor_id not in state.source.npc_activation_order:
        raise ValueError('arrived NPC equipment requires its actual owner-bank update dictionary')
    return npc_weapon_equip_updates(state,proof).get('enemies',state.enemies)


def npc_weapon_equip_updates(state,proof):
    expected=expected_npc_weapon_equip(state)
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if expected is None or proof!=expected:raise ValueError('NPC equip changed its actual selected source/turn')
    validate_pc_melee_source_types(proof,expected)
    return _view(state,proof.actor_id,proof.transition.after).updates


def npc_shield_release_weapon(state):
    """Propose a weapon-first release; its physical receipt belongs to Shield."""
    turn=state.round_state.active_turn
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if turn is None or turn.actor_id not in pc_npc_actor_ids(state):return None
    actor=turn.actor_id;enemy=state.enemy(actor);inventory=enemy.state.weapon_inventory
    if inventory is None or not enemy.state.holds_shield:return None
    without=_view(state,actor,replace(inventory,shield_hand=None))
    proposed=expected_npc_weapon_equip(without)
    if proposed is None:return None
    selected=proposed.transition.after.active
    if selected is None or selected.grip is not WeaponGrip.BOTH:return None
    if _utility(_view(without,actor,proposed.transition.after),actor)<=_utility(state,actor)+1e-12:return None
    return inventory.item(selected.id)

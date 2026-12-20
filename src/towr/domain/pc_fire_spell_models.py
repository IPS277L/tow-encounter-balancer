"""Fiery Aegis and Flaming Sword, PG1.4 VIII165."""
from towr.domain.attack_models import ConditionOnGiveGroundOrWoundSpec
from towr.domain.condition_models import Condition, EffectClassification, EffectImmunity
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
from towr.domain.weapon_catalog import WeaponGroup, WeaponKind, weapon_profile
from towr.domain.weapon_inventory_models import WeaponItemLocation


FIERY_AEGIS_RULE_ID = 'RULE-SPELL-003:fiery-aegis'
FLAMING_SWORD_RULE_ID = 'RULE-SPELL-003:flaming-sword'
MUNDANE_FIRE_HAZARD_RULE_ID = 'RULE-ENV-001:mundane-fire'
FLAMING_SWORD_ABLAZE = ConditionOnGiveGroundOrWoundSpec(
    Condition.ABLAZE,FLAMING_SWORD_RULE_ID,also_when_staggered=True)


def fire_ward_potency(state,actor):
    from towr.domain.pc_formal_buff_models import active_formal_effects
    return max((effect.potency for effect in active_formal_effects(state,PcSpellId.FIERY_AEGIS,actor)),default=0)


def fire_immunities(state,actor):
    return ((EffectImmunity(EffectClassification.MUNDANE_FIRE,FIERY_AEGIS_RULE_ID),)
        if fire_ward_potency(state,actor) else ())


def exposed_fire_rating(state,actor,conditions):
    if not conditions.ordinary_fire_rating:
        return conditions.magical_fire_hazard_rating
    return conditions.magical_fire_hazard_rating if fire_ward_potency(state,actor) else conditions.ablaze_rating


def spell_damage_after_fire_ward(state,spell,actor,damage):
    if spell in (PcSpellId.FIREBALL,PcSpellId.FIRE_BREATH,PcSpellId.SCREAMING_SKULL) or type(spell) is PcImprovisedSpell and spell.fire:
        return max(0,damage-fire_ward_potency(state,actor))
    return damage


def flaming_sword_effects(state,use,target):
    if use is None or use.primary is None or weapon_profile(use.kind).group is not WeaponGroup.MELEE:
        return ()
    from towr.domain.pc_formal_buff_models import active_formal_effects
    if not active_formal_effects(state,PcSpellId.FLAMING_SWORD,use.primary_item_id):
        return ()
    from towr.domain.pc_actor_models import pc_actor_side
    return (FLAMING_SWORD_ABLAZE,) if pc_actor_side(state,use.actor_id) is not pc_actor_side(state,target) else ()


def _flaming_items(inventory):
    return () if inventory is None else tuple(item for item in inventory.items
        if item.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED)
        and item.kind is not WeaponKind.UNARMED and weapon_profile(item.kind).group is WeaponGroup.MELEE)


def flaming_sword_plan(state,caster,targets,*,recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_inventory, pc_actor_side
    from towr.domain.pc_bilocation_combat import shared_spell_target_placements
    from towr.domain.pc_formal_buff_models import active_formal_effects
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    best = SpellChoice()

    side = None if recast else pc_actor_side(state, caster)
    for actor in pc_active_actor_ids(state, side):
        if not shared_spell_target_placements(state,caster,actor,
                (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT)):
            continue
        for item in _flaming_items(pc_actor_inventory(state,actor)):
            if (targets is not None and item.id not in targets
                    or not recast and active_formal_effects(state,PcSpellId.FLAMING_SWORD,item.id)):
                continue
            utility = .9 if item.location is WeaponItemLocation.HELD else .2
            if utility > best.value:
                best = SpellChoice(PcSpellId.FLAMING_SWORD,(item.id,),utility)
    return best


def fiery_aegis_plan(state,caster,potency,targets,*,recast=False):
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_magic_actor_models import actor_wizard
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency
    from towr.domain.pc_magic_source_models import pc_spell_definition, wizard_knows_spell
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_water_movement_models import water_physical_subjects

    spell = PcSpellId.FIERY_AEGIS
    side = pc_actor_side(state,caster)
    threat = any(wizard_knows_spell(actor_wizard(state,actor),harm)
        for actor in pc_active_actor_ids(state) if pc_actor_side(state,actor) is not side
        for harm in (PcSpellId.FIREBALL,PcSpellId.FIRE_BREATH,PcSpellId.IGNITE_MISSILES))
    best = SpellChoice()
    scene = state.source.battlefield
    fire_zones = frozenset(ground_zone_id(state,row.zone) for row in scene.fire_zones) if scene else frozenset()
    from towr.domain.pc_bilocation_combat import physical_spell_targets, bilocation_targets_by_placement, bilocation_body_view
    bodies = bilocation_targets_by_placement(state)
    subjects = ((placement,placement if subject == anchor else anchor) for anchor in pc_active_actor_ids(state,None if recast else side)
        for subject in water_physical_subjects(state,anchor)
        for placement in physical_spell_targets(state,(subject,)))
    for actor, anchor in subjects:
        if (targets is not None and actor not in targets or state.battlefield is not None
                and battlefield_range(state.battlefield,caster,anchor) is not RangedWeaponRange.CLOSE):
            continue
        body = bodies.get(actor)
        recipient = actor if body is None else body.effect.caster_id
        view = state if body is None else bilocation_body_view(state,body)
        injury = pc_actor_injury(view,recipient)
        if injury_is_defeated(injury):
            continue
        current = fire_ward_potency(view,recipient)
        effective = spell_effect_potency(view,recipient,pc_spell_definition(spell),potency)
        if effective <= current and not recast:
            continue
        exposed = injury.conditions.ordinary_fire_rating or (fire_zones
            and state.battlefield.spatial.placement_for(anchor).zone_id in fire_zones)
        utility = (.75 if exposed and not current else .12) + (.2 * (effective-current) if threat else 0)
        if utility > best.value or recast and best.spell is None:
            best = SpellChoice(spell,(actor,),utility)
    return best


def live_flaming_weapon_holders(state, weapon_ids, alive):
    from towr.domain.pc_actor_models import pc_actor_inventory

    return {actor for actor in alive if any(item.id in weapon_ids
        for item in _flaming_items(pc_actor_inventory(state,actor)))}

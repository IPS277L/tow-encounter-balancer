"""Item-scoped Plague of Rust damage and the GM's next-battle equipment facts."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.armour_models import BodyArmour, HelmetKind, ShieldKind, MUNDANE_BODY_ARMOUR
from towr.domain.weapon_inventory_models import WeaponItemLocation, weapon_unit_id

RUST_RULE_ID = 'RULE-SPELL-003:plague-of-rust'


class RustObjectKind(str, Enum):
    WEAPON = 'weapon'
    BODY_ARMOUR = 'body_armour'
    HELMET = 'helmet'
    SHIELD = 'shield'
    BARDING = 'barding'
    MECHANISM = 'mechanism'
    OBJECT = 'object'


@dataclass(frozen=True, slots=True)
class PcRustObject:
    id: str
    kind: RustObjectKind
    gm_confirmation_id: str
    zone: int | None = None
    owner_id: str | None = None
    weapon_source_id: str | None = None
    unit_index: int = 0
    initially_rusted: bool = False
    repair_confirmation_id: str | None = None
    initially_destroyed: bool = False

    def __post_init__(self):
        ids = (self.id,self.gm_confirmation_id,self.owner_id,self.weapon_source_id,self.repair_confirmation_id)
        if any(value is not None and (type(value) is not str or not value.strip()) for value in ids):
            raise TypeError('rust targets require exact nonempty source IDs')
        if self.id is None or self.gm_confirmation_id is None or type(self.kind) is not RustObjectKind:
            raise TypeError('rust targets require their exact identity, kind and GM confirmation')
        if type(self.initially_rusted) is not bool or self.repair_confirmation_id is not None and not self.initially_rusted:
            raise ValueError('between-battle repair requires prior rust and its GM confirmation')
        if type(self.initially_destroyed) is not bool or self.initially_destroyed and (self.initially_rusted or self.repair_confirmation_id is not None):
            raise ValueError('initial destruction is a separate irreversible material outcome')
        if type(self.unit_index) is not int or self.unit_index < 0:
            raise ValueError('rust weapon unit index must identify an actual unit')
        if self.kind in (RustObjectKind.MECHANISM,RustObjectKind.OBJECT):
            if type(self.zone) is not int or self.owner_id is not None:
                raise ValueError('rust scene object requires an actual Zone')
        elif self.zone is not None or self.owner_id is None:
            raise ValueError('rust equipment requires an actual owner')
        if (self.kind is RustObjectKind.WEAPON) != (self.weapon_source_id is not None):
            raise ValueError('rust weapon requires its actual source item ID')
        if self.kind is not RustObjectKind.WEAPON and self.unit_index:
            raise ValueError('only a rust weapon target can select a weapon unit')

    @property
    def weapon_id(self):
        return None if self.weapon_source_id is None else weapon_unit_id(self.owner_id,self.weapon_source_id,self.unit_index)

    @property
    def physical_key(self):
        return self.owner_id,self.kind,self.weapon_id if self.weapon_id is not None else (
            self.id if self.owner_id is None else None)


class RustDamage(str, Enum):
    RUSTED = 'rusted'
    DESTROYED = 'destroyed'


@dataclass(frozen=True, slots=True)
class PcRustEffect:
    object_id: str
    damage: RustDamage

    def __post_init__(self):
        if type(self.object_id) is not str or not self.object_id.strip() or type(self.damage) is not RustDamage:
            raise TypeError('rust damage retains its exact object and typed outcome')


@dataclass(frozen=True, slots=True)
class PcInitialRustDestruction:
    result: PcRustEffect

    @property
    def id(self):
        return self.result.object_id + ':initial-rust-destruction'


def validate_rust_objects(rows, maximum_zone):
    if type(rows) is not tuple or any(type(row) is not PcRustObject for row in rows):
        raise TypeError('rust requires immutable GM object facts')
    for row in rows:
        replace(row)
        if row.zone is not None and not -3 <= row.zone <= maximum_zone:
            raise ValueError('rust scene object references an absent Zone')
    if len({row.id for row in rows}) != len(rows) or len({row.physical_key for row in rows}) != len(rows):
        raise ValueError('rust requires one declaration per actual object')


def rust_rows(state):
    scene = state.source.battlefield
    return () if scene is None else scene.rust_objects


def rust_damage(state, *, history=None):
    rows = rust_rows(state)
    damage = {row.id:RustDamage.RUSTED for row in rows if row.initially_rusted and row.repair_confirmation_id is None}
    if rows:
        from towr.domain.pc_magic_models import PcMagicEffectProof
        damage.update((proof.result.object_id,proof.result.damage) for proof in (state.history if history is None else history)
            if type(proof) in (PcMagicEffectProof, PcInitialRustDestruction) and type(proof.result) is PcRustEffect)
    return damage


def rust_object_disabled(state, object_id):
    states = rust_damage(state)
    if states.get(object_id) is RustDamage.DESTROYED:
        return True
    return states.get(object_id) is RustDamage.RUSTED and any(
        row.id == object_id and row.kind is RustObjectKind.MECHANISM for row in rust_rows(state))


def armour_rust_damage(state, actor, kind, *, history=None):
    row = next((row for row in rust_rows(state) if row.owner_id == actor and row.kind is kind),None)
    return None if row is None else rust_damage(state,history=history).get(row.id)


def rusted_armour(state, actor, loadout, *, history=None):
    if loadout is None or not rust_rows(state):
        return loadout
    body = loadout.body
    if armour_rust_damage(state,actor,RustObjectKind.BODY_ARMOUR,history=history) is RustDamage.DESTROYED:
        body = tuple(piece for piece in body if piece not in MUNDANE_BODY_ARMOUR)
    helmet = None if armour_rust_damage(state,actor,RustObjectKind.HELMET,history=history) is RustDamage.DESTROYED else loadout.helmet
    shield = None if armour_rust_damage(state,actor,RustObjectKind.SHIELD,history=history) is RustDamage.DESTROYED else loadout.shield
    benefit = loadout.benefit if loadout.benefit in body else next(iter(body),None)
    barding = loadout.barding and armour_rust_damage(
        state,actor,RustObjectKind.BARDING,history=history) is not RustDamage.DESTROYED
    return replace(loadout,body=body,benefit=benefit,helmet=helmet,shield=shield,barding=barding)


def npc_rust_armour_witness(state,actor,definition,*,history=None):
    source = definition.generated_components
    from towr.domain.pc_changeling_models import changeling_dropped_armour
    if source is not None and changeling_dropped_armour(state,actor,history=history):
        from towr.domain.armour_models import ArmourLoadout
        return dict(armour=ArmourLoadout(),rusted_shield=armour_rust_damage(state,actor,RustObjectKind.SHIELD,history=history) is RustDamage.RUSTED)
    if source is None or not rust_rows(state):
        return {}
    armour = rusted_armour(state,actor,source.armour,history=history)
    body = armour_rust_damage(state,actor,RustObjectKind.BODY_ARMOUR,history=history) is RustDamage.RUSTED
    shield = armour_rust_damage(state,actor,RustObjectKind.SHIELD,history=history) is RustDamage.RUSTED
    barding = armour_rust_damage(state,actor,RustObjectKind.BARDING,history=history) is RustDamage.RUSTED
    if armour == source.armour and not body and not shield and not barding:
        return {}
    return dict(armour=armour,rusted_body=body,rusted_shield=shield,rusted_barding=barding)


def rust_resilience_loss(state, actor, loadout, shield_held):
    body_rusted = (loadout is not None and loadout.benefit in MUNDANE_BODY_ARMOUR
        and armour_rust_damage(state,actor,RustObjectKind.BODY_ARMOUR) is RustDamage.RUSTED)
    shield_rusted = shield_held and armour_rust_damage(state,actor,RustObjectKind.SHIELD) is RustDamage.RUSTED
    # The ordinary Helmet has zero Resilience. Its injury benefit lasts until destruction.
    return int(body_rusted) + int(shield_rusted)


def rust_weapon_modifier(state, use):
    if use is None or use.primary_item_id is None:
        return ()
    row = next((row for row in rust_rows(state) if row.weapon_id == use.primary_item_id),None)
    if row is None or rust_damage(state).get(row.id) is not RustDamage.RUSTED:
        return ()
    from towr.domain.attack_models import DamageModifier
    return (DamageModifier(RUST_RULE_ID,-1),)


def rust_weapon_impact(state,use,impact):
    modifiers = rust_weapon_modifier(state,use)
    return replace(impact,damage_modifiers=(*impact.damage_modifiers,*modifiers)) if modifiers else impact


def _current_zones(state,row):
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_bilocation_combat import physical_spell_targets
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_smash_models import weapon_temporarily_magical
    from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS

    field = state.battlefield.spatial
    if row.owner_id is None:
        if row.kind is RustObjectKind.MECHANISM:
            crossing = next((row_link for row_link in state.source.battlefield.chariot_crossings
                if row_link.id == row.id),None)
            if crossing is not None:
                from towr.domain.pc_chariot_models import PcChariotControlProof
                movement = next((proof for proof in reversed(state.history) if type(proof) is PcChariotControlProof
                    and proof.crossing.id == row.id and proof.result.succeeded),None)
                if movement is not None:
                    return (ground_zone_id(state,movement.crossing.to_zone),)
        return (ground_zone_id(state,row.zone),)
    from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
    owner=physical_weapon_custodian(state,row.owner_id,row.weapon_id) if row.kind is RustObjectKind.WEAPON else row.owner_id
    owners = physical_spell_targets(state,(owner,))
    if row.kind is RustObjectKind.WEAPON:
        inventory = pc_actor_inventory(state,owner)
        item = next((item for item in inventory.items if item.id == row.weapon_id),None) if inventory else None
        from towr.domain.pc_arcane_casting_models import is_staff_of_power
        if item is None or item.kind in MAGIC_WEAPON_KINDS or is_staff_of_power(state,item) or weapon_temporarily_magical(state,row.weapon_id):
            return ()
        if item.location is WeaponItemLocation.DROPPED:
            from towr.domain.pc_briarroot_weapon_models import briarroot_weapon_on_ground
            landing = briarroot_weapon_on_ground(state,owner,row.weapon_id)
            return () if landing is None else (landing.ground.zone_id,)
        if item.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):
            return ()
    elif row.kind is RustObjectKind.SHIELD:
        from towr.domain.pc_shield_models import PcShieldLocation
        if row.owner_id in state.source.pc_activation_order:
            shield = state.participant(row.owner_id).shield
            if shield is None or shield.location is PcShieldLocation.DESTROYED:
                return ()
            if shield.location is PcShieldLocation.DROPPED:
                return () if shield.ground is None else (shield.ground.zone_id,)
        else:
            from towr.domain.pc_npc_shield_models import npc_shield_item, NpcShieldLocation
            shield = npc_shield_item(state,row.owner_id)
            if shield is None or shield.location is NpcShieldLocation.DESTROYED:
                return ()
            if shield.location is NpcShieldLocation.DROPPED:
                return (shield.ground.zone_id,)
    elif row.kind in (RustObjectKind.BODY_ARMOUR,RustObjectKind.HELMET):
        from towr.domain.pc_changeling_models import changeling_armour_ground_zone
        dropped_zone=changeling_armour_ground_zone(state,row.owner_id)
        if dropped_zone is not None:return (dropped_zone,)
    elif row.kind is RustObjectKind.BARDING:
        from towr.domain.pc_companion_models import mount_companion_actor_id
        if not any(mount.actor_id == row.owner_id and mount.mounted for mount in state.mounts):
            companion = mount_companion_actor_id(row.owner_id)
            return tuple(placement.zone_id for placement in field.placements
                if placement.entity_id == companion)
        owners = (row.owner_id,)
    return tuple(dict.fromkeys(placement.zone_id for placement in field.placements
        if placement.entity_id in owners))


def rust_plan(state,actor,potency,targets,zone_id,maximum_targets):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.pc_magic_source_models import PcSpellId
    from towr.domain.pc_smash_models import blocked_scene_objects

    if not rust_rows(state):
        return SpellChoice()
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    damage = rust_damage(state)
    destroyed = blocked_scene_objects(state)
    quota = potency if maximum_targets is None else min(potency,maximum_targets)
    side = pc_actor_side(state,actor)
    chariot_drivers = {row.id:row.driver_id for row in state.source.battlefield.chariot_crossings}
    candidates = {}
    for row in rust_rows(state):
        if (targets is not None and row.id not in targets or row.id in destroyed
                or damage.get(row.id) is RustDamage.DESTROYED):
            continue
        from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
        owner = physical_weapon_custodian(state,row.owner_id,row.weapon_id) if row.kind is RustObjectKind.WEAPON else row.owner_id or chariot_drivers.get(row.id)
        from towr.domain.pc_platter_models import platter_prevents_violence
        if platter_prevents_violence(state,actor,owner):
            continue
        if owner is not None and pc_actor_side(state,owner) is side and targets is None:
            # The current holder may have taken a hostile spell's physical
            # binding. Destroying that specific unit is still useful.
            from towr.domain.pc_ongoing_spell_models import _spell_ended_ids,_affected_by_dispel
            from towr.domain.pc_actor_models import pc_active_actor_ids
            ended=_spell_ended_ids(state.source,state.history)
            alive=set(pc_active_actor_ids(state))
            if row.weapon_id is None or not any(spell.bound_object is not None
                    and spell.instance.bound_object.item_id==row.weapon_id and spell.instance.id not in ended
                    and _affected_by_dispel(state,spell,actor,alive) for spell in state.source.ongoing_spells):continue
        value = (1.4 if row.kind is RustObjectKind.WEAPON else .9 if row.owner_id is not None else .3)
        if row.id in damage:
            value += .2
        for zone in _current_zones(state,row):
            if (zone_id is None or zone == zone_id) and _zone_distance(spatial.graph,origin,zone) <= 2:
                candidates.setdefault(zone,[]).append((value,row.id))
    best = SpellChoice()
    for zone, rows in candidates.items():
        selected = sorted(rows,key=lambda pair:-pair[0])[:quota]
        value = sum(weight for weight,_ in selected)
        if value > best.value:
            best = SpellChoice(PcSpellId.PLAGUE_OF_RUST,tuple(identifier for _,identifier in selected),value,zone_id=zone)
    return best


def resolve_rust_effect(state,task):
    row = next(row for row in rust_rows(state) if row.id == task.target_id)
    previous = rust_damage(state).get(row.id)
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    phase = state.magic_pending
    cast = next((cast for cast in reversed(completed_casting_proofs(state.history))
        if cast.source_id == phase.spell_source_id),None)
    if (previous is RustDamage.DESTROYED or cast is None or cast.targets is None
            or cast.targets.spell_rule_id != RUST_RULE_ID
            or cast.targets.selected_target_id not in _current_zones(state,row)):
        raise ValueError('rust requires the actual available mundane object')
    return PcRustEffect(row.id,RustDamage.DESTROYED if previous is RustDamage.RUSTED else RustDamage.RUSTED)


def destroyed_rust_object(source,proof):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    if (type(proof) in (PcMagicEffectProof, PcInitialRustDestruction) and type(proof.result) is PcRustEffect
            and proof.result.damage is RustDamage.DESTROYED and source.battlefield is not None):
        return next((row for row in source.battlefield.rust_objects if row.id == proof.result.object_id),None)
    return None


def field_after_rust(state,field,proof,*,history=None):
    row = destroyed_rust_object(state.source,proof)
    if row is None or row.kind not in (RustObjectKind.SHIELD,RustObjectKind.WEAPON):
        return field
    if row.kind is RustObjectKind.WEAPON:
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon
        from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
        owner=physical_weapon_custodian(state,row.owner_id,row.weapon_id,history=history)
        marker = PcBriarrootDroppedWeapon(owner,row.weapon_id,None).marker_id
    elif row.owner_id in state.source.pc_activation_order:
        from towr.domain.pc_shield_models import _shield_marker_id
        marker = _shield_marker_id(row.owner_id)
    else:
        marker = row.owner_id+':shield:ground'
    if not any(item.entity_id == marker for item in field.spatial.placements):
        return field
    return replace(field,spatial=replace(field.spatial,placements=tuple(
        item for item in field.spatial.placements if item.entity_id != marker)),
        close_pairs=tuple(pair for pair in field.close_pairs if marker not in pair))


def validate_rust_sources(source):
    rows = () if source.battlefield is None else source.battlefield.rust_objects
    if not rows:
        return
    from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS

    pcs = {member.actor_id:member for member in source.party}
    npcs = {row.state.actor_id:row for row in initial_pc_npc_weapon_inventories(source)}
    crossings = {row.id:row for row in source.battlefield.chariot_crossings}
    for row in rows:
        if row.id in pcs or row.id in npcs:
            raise ValueError('rust item ID cannot alias an actual actor')
        if row.owner_id is None:
            crossing = crossings.get(row.id)
            if crossing is not None and (row.kind is not RustObjectKind.MECHANISM or row.zone != crossing.from_zone):
                raise ValueError('rust chariot mechanism requires its actual initial crossing Zone')
            continue
        member = pcs.get(row.owner_id)
        npc = npcs.get(row.owner_id)
        if member is None and npc is None:
            raise ValueError('rust equipment requires an actual initial participant')
        description = member if member is not None else npc.definition.generated_components
        armour = None if description is None else description.armour
        if row.kind is RustObjectKind.WEAPON:
            inventory = initial_pc_weapon_inventory(member) if member is not None else npc.state.weapon_inventory
            wizard = getattr(description, "wizard", None)
            staff_id = None if wizard is None else wizard.arcane_items.staff_of_power
            if inventory is None or not any(unit.id == row.weapon_id
                    and unit.kind not in MAGIC_WEAPON_KINDS and unit.source_item_id != staff_id for unit in inventory.items):
                raise ValueError('rust weapon requires its actual mundane equipment unit')
        else:
            shield = (armour.shield if armour is not None else
                ShieldKind.SHIELD if member is not None and member.shield is not None else None)
            valid = {
                RustObjectKind.BODY_ARMOUR: armour is not None and bool(MUNDANE_BODY_ARMOUR.intersection(armour.body)),
                RustObjectKind.HELMET: armour is not None and armour.helmet is HelmetKind.HELMET,
                RustObjectKind.SHIELD: shield is ShieldKind.SHIELD,
                RustObjectKind.BARDING: armour is not None and armour.barding
                    and getattr(description,'mount',None) is not None,
            }
            if not valid[row.kind]:
                raise ValueError('rust armour requires the actual mundane piece')


def rust_effect_updates(state, proof):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_inventory, pc_actor_npc_update
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.pc_inventory_conditions import reconcile_pc_inventory_burden, reconcile_npc_inventory_burden
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience

    row = next(row for row in rust_rows(state) if row.id == proof.result.object_id)
    from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
    actor = physical_weapon_custodian(state,row.owner_id,row.weapon_id) if row.kind is RustObjectKind.WEAPON else row.owner_id
    if actor is None:
        return {}
    updates = {}
    view = MorrPhysicalView(state,{'history':(*state.history,proof)})
    is_pc = actor in state.source.pc_activation_order
    if proof.result.damage is RustDamage.DESTROYED:
        field = field_after_rust(state,state.battlefield,proof)
        if row.kind is RustObjectKind.WEAPON:
            from towr.domain.pc_smash_models import disable_held_or_carried_weapon
            updates = disable_held_or_carried_weapon(state,actor,row.weapon_id)
            if is_pc:
                member = MorrPhysicalView(state,updates).participant(actor)
                after = reconcile_pc_inventory_burden(state,member)
                updates['party'] = tuple(after if old.actor_id == actor else old for old in updates['party'])
            else:
                enemy = reconcile_npc_inventory_burden(state,MorrPhysicalView(state,updates).enemy(actor))
                updates.update(pc_actor_npc_update(state,actor,snapshot=enemy))
            from towr.domain.pc_briarroot_weapon_models import _bank, _set_item, briarroot_weapon_on_ground
            landing = briarroot_weapon_on_ground(state,actor,row.weapon_id)
            if landing is not None:
                updates['briarroot_dropped_weapons'] = _set_item(_bank(state),replace(landing,ground=None))
        elif row.kind is RustObjectKind.SHIELD:
            if is_pc:
                from towr.domain.pc_shield_models import PcShieldLocation,PcShieldState
                from towr.domain.pc_weapon_inventory import replace_pc_member
                member = replace_pc_member(state.participant(actor),shield=PcShieldState(PcShieldLocation.DESTROYED,None))
                updates['party'] = tuple(member if old.actor_id == actor else old for old in state.party)
            else:
                from towr.domain.pc_npc_weapon_inventory import npc_inventory_attack_ids
                from towr.domain.pc_npc_shield_models import NpcShieldLocation
                enemy = state.enemy(actor)
                inventory = replace(pc_actor_inventory(state,actor),shield_hand=None)
                changed = replace(enemy,state=replace(enemy.state,weapon_inventory=inventory,holds_shield=False,
                    available_attack_ids=npc_inventory_attack_ids(enemy.definition,inventory)))
                updates = pc_actor_npc_update(state,actor,snapshot=changed)
                updates['npc_shields'] = tuple(replace(item,location=NpcShieldLocation.DESTROYED,ground=None)
                    if item.actor_id == actor else item for item in state.npc_shields)
        elif row.kind is RustObjectKind.BODY_ARMOUR:
            from towr.domain.condition_models import Condition
            from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions, pc_ailment_independent_conditions
            if (Condition.BURDENED in external_armour_conditions(state,actor)
                    and Condition.BURDENED not in (pc_ailment_independent_conditions(view,actor)
                        | pc_ailment_conditions(view,actor))):
                from towr.domain.pc_drowned_prayer_models import _put_injury
                injury = pc_actor_injury(state,actor)
                _put_injury(state,updates,actor,replace(injury,conditions=injury.conditions.without_condition(Condition.BURDENED)))
        if field is not state.battlefield:
            updates['battlefield'] = field
    if not is_pc and row.kind is not RustObjectKind.WEAPON:
        physical = MorrPhysicalView(view,updates)
        enemy = physical.enemy(actor)
        resilience = npc_current_resilience(physical,actor)
        updates.update(pc_actor_npc_update(physical,actor,snapshot=replace(enemy,
            state=replace(enemy.state,current_resilience=resilience))))
    if row.kind is RustObjectKind.BARDING:
        refresh_rusted_mount_bodies(view,updates,{actor})
    return updates


def initial_rusted_npc_resilience(source,values):
    rows = () if source.battlefield is None else source.battlefield.rust_objects
    affected = {row.owner_id for row in rows if row.initially_rusted and row.repair_confirmation_id is None
        and row.kind in (RustObjectKind.BODY_ARMOUR,RustObjectKind.SHIELD,RustObjectKind.BARDING)}
    if not affected:
        return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view = MorrPhysicalView(None,dict(values,history=(),reinforcements=(),summons=(),morr_protections=(),
        magic_modifiers=(),faith_combat_steps=(),medical_states=(),armour_bane=()))
    values['enemies'] = tuple(replace(enemy,state=replace(enemy.state,
        current_resilience=npc_current_resilience(view,enemy.state.actor_id)))
        if enemy.state.actor_id in affected else enemy for enemy in values['enemies'])
    refresh_rusted_mount_bodies(view,values,affected)


def refresh_rusted_mount_bodies(state,updates,riders):
    companions = updates.get('companions',state.companions)
    if not any(row.rider_id in riders for row in companions):
        return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view = MorrPhysicalView(state,updates)
    updates['companions'] = tuple(replace(row,snapshot=replace(row.snapshot,
        state=replace(row.snapshot.state,current_resilience=npc_current_resilience(view,row.snapshot.state.actor_id))))
        if row.rider_id in riders else row for row in companions)

"""Finite enchanted arrows and bolts, PG1.4 VIII163."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.attack_models import ConditionOnGiveGroundOrWoundSpec, DamageImpactSpec, DamageModifier
from towr.domain.condition_models import Condition
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponItemLocation


IGNITE_MISSILES_RULE_ID = 'RULE-SPELL-002:ignite-missiles'
IGNITE_MISSILES_ABLAZE = ConditionOnGiveGroundOrWoundSpec(
    Condition.ABLAZE, IGNITE_MISSILES_RULE_ID, also_when_staggered=True)


class PcAmmunitionKind(str, Enum):
    ARROWS = 'arrows'
    BOLTS = 'bolts'


_AMMUNITION_BY_WEAPON = {
    WeaponKind.SHORTBOW: PcAmmunitionKind.ARROWS,
    WeaponKind.WARBOW: PcAmmunitionKind.ARROWS,
    WeaponKind.LONGBOW: PcAmmunitionKind.ARROWS,
    WeaponKind.DRAGON_BOW: PcAmmunitionKind.ARROWS,
    WeaponKind.CROSSBOW: PcAmmunitionKind.BOLTS,
    WeaponKind.REPEATER_CROSSBOW: PcAmmunitionKind.BOLTS,
    WeaponKind.REPEATER_HANDBOW: PcAmmunitionKind.BOLTS,
}


def ammunition_weapon_kinds(ammunition: PcAmmunitionKind) -> frozenset[WeaponKind]:
    return frozenset(kind for kind, allowed in _AMMUNITION_BY_WEAPON.items() if allowed is ammunition)


@dataclass(frozen=True, slots=True)
class PcIgniteMissilesBatch:
    id: str
    recipient_id: str
    ammunition: PcAmmunitionKind
    shot_count: int
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip()
                for value in (self.id, self.recipient_id, self.gm_confirmation_id)):
            raise TypeError('Ignite Missiles requires explicit batch, recipient and confirmation IDs')
        if type(self.ammunition) is not PcAmmunitionKind:
            raise TypeError('Ignite Missiles requires actual arrows or bolts')
        if type(self.shot_count) is not int or self.shot_count < 1:
            raise ValueError('Ignite Missiles requires a positive declared ammunition count')


def ignite_missiles_plan(state, actor, potency, targets):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_inventory, pc_actor_side
    from towr.domain.pc_bilocation_combat import shared_spell_target_placements
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    if state.battlefield is None:
        return SpellChoice()
    batches = state.source.battlefield.ignite_missiles
    if not batches:
        return SpellChoice()
    used = {row.ammunition_batch_id for row in state.source.ongoing_spells if row.ammunition_batch_id is not None}
    used.update(target.target_id for cast in completed_casting_proofs(state.history)
        if cast.spell_id is PcSpellId.IGNITE_MISSILES for target in cast.targets.follow_ups)
    allies = pc_active_actor_ids(state, pc_actor_side(state, actor))
    best = SpellChoice()
    for batch in batches:
        recipient = batch.recipient_id
        if (batch.id in used or targets is not None and batch.id not in targets or recipient not in allies
                or not shared_spell_target_placements(state,actor,recipient,(RangedWeaponRange.CLOSE,))):
            continue
        inventory = pc_actor_inventory(state, recipient)
        if inventory is None or not any(item.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED)
                and _AMMUNITION_BY_WEAPON.get(item.kind) is batch.ammunition
                for item in inventory.items):
            continue
        utility = .65 * min(batch.shot_count, potency)
        if utility > best.value:
            best = SpellChoice(PcSpellId.IGNITE_MISSILES, (batch.id,), utility)
    return best


def ignite_missiles_remaining(state, batch, effect, starting_index):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types

    rule = _shot_source(effect)
    attacks = pc_kernel_attack_types()
    used = 0
    from towr.domain.pc_screaming_skull_models import PcSkullBreakProof
    from towr.domain.pc_spatial_illusion_models import PcShimmeringBeastProof
    from towr.domain.pc_vehicle_models import PcVehicleAttackProof
    for proof in state.history[starting_index + 1:]:
        if type(proof) in (PcShimmeringBeastProof, PcSkullBreakProof,PcVehicleAttackProof) and proof.actor_id == batch.recipient_id and proof.ammunition_rule_id == rule:
            used += 1
            continue
        if type(proof) not in attacks or proof.request.actor_id != batch.recipient_id:
            continue
        impact = proof.request.kernel_request.attack.impact_spec
        if isinstance(impact, DamageImpactSpec) and any(modifier.rule_id == rule for modifier in impact.damage_modifiers):
            used += 1
    return batch.shot_count - used


def _shot_source(effect):
    return f'{IGNITE_MISSILES_RULE_ID}:shot:{effect.resolution_id}'


def prepare_ignited_shot(state, use, impact, target, *, dragon_fire):
    """Debit by the authenticated Attack receipt, even when the shot misses."""
    scene = state.source.battlefield
    if scene is None or not scene.ignite_missiles or use is None or dragon_fire:
        return impact, ()
    ammunition = _AMMUNITION_BY_WEAPON.get(use.kind)
    if ammunition is None:
        return impact, ()
    rule = selected_ignited_shot_rule(state,use)
    if rule is not None:
        damage = DamageModifier(rule, 1, magical_source=True)
        from towr.domain.pc_fire_spell_models import FIERY_AEGIS_RULE_ID, fire_ward_potency
        modifiers = (*impact.damage_modifiers, damage)
        if fire_ward_potency(state,target):
            modifiers = (*modifiers, DamageModifier(FIERY_AEGIS_RULE_ID,-1,magical_source=True))
        return replace(impact,damage_modifiers=modifiers),(IGNITE_MISSILES_ABLAZE,)
    return impact, ()


def selected_ignited_shot_rule(state,use):
    scene = state.source.battlefield
    ammunition = _AMMUNITION_BY_WEAPON.get(use.kind)
    if scene is None or ammunition is None:
        return None
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects, pc_cast_spell_lifetimes
    batches = {batch.id: batch for batch in scene.ignite_missiles
        if batch.recipient_id == use.actor_id and batch.ammunition is ammunition}
    if batches:
        for row in state.source.ongoing_spells:
            batch = batches.get(row.ammunition_batch_id)
            if batch is not None:
                for effect in active_initial_spell_effects(state,row):
                    if ignite_missiles_remaining(state,batch,effect,-1) > 0:
                        return _shot_source(effect)
        for lifetime in pc_cast_spell_lifetimes(state):
            if lifetime.instance.preflight.definition.rule_id != IGNITE_MISSILES_RULE_ID:
                continue
            for effect in lifetime.active_effects:
                batch = batches.get(effect.target_id)
                if batch is not None and ignite_missiles_remaining(state, batch, effect, lifetime.creation_history_index) > 0:
                    return _shot_source(effect)
    return None

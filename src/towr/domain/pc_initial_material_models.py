"""Confirmed material consequences of actual past formal spells (PG VIII163/166)."""
from dataclasses import dataclass, replace

from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.condition_models import Condition, ConditionApplicationResult
from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
from towr.domain.pc_rust_models import PcInitialRustDestruction, PcRustEffect, RustDamage
from towr.domain.pc_smash_models import PcInitialSmash, PcSmashDamage, PcSmashEffect, _damage


@dataclass(frozen=True, slots=True)
class PcInitialBurningActor:
    actor_id: str
    potency: int
    gm_confirmation_id: str
    body: BilocationBody | None = None

    def __post_init__(self):
        if self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('initial magical fire requires an exact physical body')
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.gm_confirmation_id)):
            raise ValueError('initial magical fire requires an actual target and confirmation')
        if type(self.potency) is not int or self.potency < 1:
            raise ValueError('initial magical fire requires positive effective Potency')


@dataclass(frozen=True, slots=True)
class PcInitialCombustion:
    fact: PcInitialBurningActor
    task: PcMagicTask
    result: ConditionApplicationResult

    @property
    def id(self):
        return self.task.id


INITIAL_MATERIAL_PROOFS = (PcInitialRustDestruction, PcInitialSmash, PcInitialCombustion)


def validate_initial_burning_actors(rows):
    if type(rows) is not tuple or any(type(row) is not PcInitialBurningActor for row in rows):
        raise TypeError('initial fire requires immutable actor declarations')
    for row in rows:
        replace(row)
    if len({(row.actor_id,row.body) for row in rows}) != len(rows):
        raise ValueError('initial magical fire declares one effective maximum per physical body')


def validate_initial_material_sources(source):
    scene = source.battlefield
    if scene is None:
        return
    from towr.domain.pc_magic_source_models import PcSpellId
    from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
    from towr.domain.weapon_inventory_models import weapon_unit_id

    smashed = tuple(row for row in scene.smash_objects if row.initial_potency is not None)
    destroyed = tuple(row for row in scene.rust_objects if row.initially_destroyed)
    weapon_targets = tuple(row for row in smashed if row.weapon_id is not None)
    if weapon_targets:
        inventories = {row.actor_id:initial_pc_weapon_inventory(row) for row in source.party}
        inventories.update((row.state.actor_id,row.state.weapon_inventory)
            for row in initial_pc_npc_weapon_inventories(source))
        for row in weapon_targets:
            inventory = inventories.get(row.owner_id)
            from towr.domain.pc_magic_actor_models import source_actor_wizard
            wizard = source_actor_wizard(source,row.owner_id)
            staff_id = None if wizard is None else wizard.arcane_items.staff_of_power
            if inventory is None or not any(unit.id == row.weapon_id and unit.kind not in MAGIC_WEAPON_KINDS
                    and unit.source_item_id != staff_id for unit in inventory.items):
                raise ValueError('initial Smash requires its actual mundane physical weapon unit')
    unavailable = {row.weapon_id for row in (*smashed,*destroyed) if row.weapon_id is not None}
    if len(unavailable) != sum(row.weapon_id is not None for row in (*smashed,*destroyed)):
        raise ValueError('initial material destruction cannot claim the same physical weapon twice')
    destroyed_ids = {row.id for row in destroyed}
    if any(row.id in destroyed_ids for row in smashed):
        raise ValueError('initial material destruction cannot claim the same object twice')
    for row in source.ongoing_spells:
        if row.spell_id is PcSpellId.FLAMING_SWORD and weapon_unit_id(
                row.item_recipient_id,row.weapon_source_item_id,0) in unavailable:
            raise ValueError('initial enchantment requires an intact physical weapon')
        bound = row.bound_object
        if bound is not None and weapon_unit_id(bound.owner_actor_id,bound.source_item_id,bound.unit_index) in unavailable:
            raise ValueError('initial bound object requires an intact physical weapon')
    destroyed_ids.update(row.id for row in smashed if _damage(row,row.initial_potency) is PcSmashDamage.DESTROYED)
    if any(row.initially_burning and row.id in destroyed_ids for row in scene.combustible_objects):
        raise ValueError('initial burning object cannot have been completely destroyed')
    from towr.domain.pc_bilocation_models import validate_initial_body
    for fact in scene.initial_burning_actors:
        validate_initial_body(source,fact.actor_id,fact.body)


def expected_initial_material_effect(state):
    scene = state.source.battlefield
    if scene is None or state.round_state.round_number != 1:
        return None
    if not (scene.initial_burning_actors or any(row.initially_destroyed for row in scene.rust_objects)
            or any(row.initial_potency is not None for row in scene.smash_objects)):
        return None
    from towr.domain.pc_seance_models import initial_necromancy_prefix
    if not initial_necromancy_prefix(state) and type(state.history[-1]) not in INITIAL_MATERIAL_PROOFS:
        return None
    opened = {proof.id for proof in state.history if type(proof) in INITIAL_MATERIAL_PROOFS}
    for row in scene.rust_objects:
        if row.initially_destroyed:
            proof = PcInitialRustDestruction(PcRustEffect(row.id,RustDamage.DESTROYED))
            if proof.id not in opened:
                return proof
    for row in scene.smash_objects:
        if row.initial_potency is not None:
            proof = PcInitialSmash(PcSmashEffect(row,row.initial_potency,_damage(row,row.initial_potency)))
            if proof.id not in opened:
                return proof
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_models import magic_condition_request
    from towr.rules.condition_effect_resolution import resolve_condition_application
    from towr.domain.pc_bilocation_combat import initial_bilocation_target, bilocation_body_view
    for fact in scene.initial_burning_actors:
        target = initial_bilocation_target(state,fact.actor_id,fact.body)
        identifier = fact.actor_id + ':initial-combustion' + ('' if fact.body is None else ':'+fact.body.value)
        task = PcMagicTask(identifier,PcMagicTaskKind.SPELL_CONDITION,fact.actor_id,
            spell_condition=Condition.ABLAZE,spell_condition_rule_id='RULE-SPELL-003:spontaneous-combustion',
            fire_hazard_rating=fact.potency,bilocation_target=target)
        if task.id not in opened:
            view = state if target is None else bilocation_body_view(state,target)
            request = magic_condition_request(view,task,pc_actor_injury(view,fact.actor_id).conditions)
            return PcInitialCombustion(fact,task,resolve_condition_application(request))
    return None


def project_initial_material_effect(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_rust_models import rust_effect_updates
    from towr.domain.pc_smash_models import smash_effect_updates
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury

    _same(proof,expected_initial_material_effect(state),'initial material effect requires its exact confirmed source')
    if type(proof) in (PcInitialRustDestruction, PcInitialSmash):
        updates = (rust_effect_updates(state,proof) if type(proof) is PcInitialRustDestruction
            else smash_effect_updates(state,proof.result))
        from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment
        return weighted_nets_after_equipment(state,proof,updates) if state.weighted_nets else updates
    updates = {}
    actor = proof.fact.actor_id
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    if proof.task.bilocation_target is not None and proof.task.bilocation_target != current_bilocation_target(state,actor):
        return updates
    _put_injury(state,updates,actor,replace(pc_actor_injury(state,actor),conditions=proof.result.state))
    return updates

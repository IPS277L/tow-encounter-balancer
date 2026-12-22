"""Mundane objects and the holder's opposed Athletics, PG1.4 VIII163."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.test_models import OpposedSide, Skill, TestRequest, TestResult, TieBreak
from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS
from towr.domain.weapon_inventory_models import WeaponItemLocation, weapon_unit_id

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline


SMASH_RULE_ID = 'RULE-SPELL-002:smash'


class PcSmashDamage(str, Enum):
    DISABLED = 'disabled'
    DESTROYED = 'destroyed'


@dataclass(frozen=True, slots=True)
class PcSmashThreshold:
    minimum_potency: int
    damage: PcSmashDamage

    def __post_init__(self):
        if type(self.minimum_potency) is not int or self.minimum_potency < 1:
            raise ValueError('Smash requires an explicit positive Potency threshold')
        if type(self.damage) is not PcSmashDamage:
            raise TypeError('Smash damage requires its typed outcome')


@dataclass(frozen=True, slots=True)
class PcSmashObject:
    id: str
    caster_id: str
    touch_confirmed: bool
    gm_confirmation_id: str
    thresholds: tuple[PcSmashThreshold, ...]
    zone: int | None = field(default=None, kw_only=True)
    mundane_confirmed: bool = field(kw_only=True)
    size_or_part_confirmed: bool = field(kw_only=True)
    owner_id: str | None = field(default=None, kw_only=True)
    weapon_source_id: str | None = field(default=None, kw_only=True)
    unit_index: int = field(default=0, kw_only=True)
    initial_potency: int | None = field(default=None, kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip()
                for value in (self.id, self.caster_id, self.gm_confirmation_id)):
            raise TypeError('Smash requires actual scene, caster and confirmation IDs')
        if self.touch_confirmed is not True:
            raise ValueError('Smash requires confirmed touch access')
        if self.zone is None:
            if any(type(value) is not str or not value.strip() for value in (self.owner_id, self.weapon_source_id)):
                raise ValueError('a physical Smash weapon requires its owner and source ID')
        elif type(self.zone) is not int or self.owner_id is not None or self.weapon_source_id is not None:
            raise ValueError('a scene object is located in its actual Zone')
        if self.mundane_confirmed is not True or self.size_or_part_confirmed is not True:
            raise ValueError('Smash requires a confirmed mundane object of legal size or a part of a larger object')
        if type(self.unit_index) is not int or self.unit_index < 0 or self.zone is not None and self.unit_index:
            raise ValueError('Smash unit index must identify its actual weapon')
        if type(self.thresholds) is not tuple or not self.thresholds or any(
                type(row) is not PcSmashThreshold for row in self.thresholds):
            raise TypeError('Smash requires an ordered immutable set of GM outcomes')
        for row in self.thresholds:
            replace(row)
        if len(self.thresholds) > 2 or len(self.thresholds) == 2 and (
                self.thresholds[0].damage is not PcSmashDamage.DISABLED
                or self.thresholds[1].damage is not PcSmashDamage.DESTROYED
                or self.thresholds[0].minimum_potency >= self.thresholds[1].minimum_potency):
            raise ValueError('Smash thresholds must increase from disable to destroy')

        if self.initial_potency is not None and (type(self.initial_potency) is not int
                or self.initial_potency < 1 or _damage(self,self.initial_potency) is None):
            raise ValueError('initial Smash requires its actual effective Potency and declared damage threshold')

    @property
    def weapon_id(self):
        return None if self.owner_id is None else weapon_unit_id(self.owner_id, self.weapon_source_id, self.unit_index)


@dataclass(frozen=True, slots=True)
class PcSmashEffect:
    target: PcSmashObject
    potency: int
    damage: PcSmashDamage

    def __post_init__(self):
        if (type(self.target) is not PcSmashObject or type(self.potency) is not int or self.potency < 1
                or type(self.damage) is not PcSmashDamage or _damage(self.target,self.potency) is not self.damage):
            raise ValueError('Smash retains the approved result for its actual Potency')


def _damage(target, potency):
    return next((row.damage for row in reversed(target.thresholds) if potency >= row.minimum_potency), None)


@dataclass(frozen=True, slots=True)
class PcInitialSmash:
    result: PcSmashEffect

    @property
    def id(self):
        return self.result.target.id + ':initial-smash'


def _prior_damage(state):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    return {row.result.target.id: row.result.damage for row in state.history
        if type(row) in (PcMagicEffectProof, PcInitialSmash) and type(row.result) is PcSmashEffect}


def blocked_scene_objects(state):
    from towr.domain.pc_earth_spirit_models import destroyed_earth_spirit_objects
    destroyed = destroyed_earth_spirit_objects(state)
    if state.source.battlefield.smash_objects:
        destroyed.update(target for target, damage in _prior_damage(state).items()
            if damage is PcSmashDamage.DESTROYED)
    return destroyed


def smash_scene_object_disabled(state, object_id):
    from towr.domain.pc_earth_spirit_models import destroyed_earth_spirit_objects
    return (object_id in destroyed_earth_spirit_objects(state)
        or bool(state.source.battlefield.smash_objects) and object_id in _prior_damage(state))


def _current_holder(state,target):
    from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
    return physical_weapon_custodian(state,target.owner_id,target.weapon_id)


def _reachable_holder_placements(state, target):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import shared_spell_target_placements
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    owner=_current_holder(state,target)
    if owner not in pc_active_actor_ids(state):
        return ()
    return shared_spell_target_placements(state,target.caster_id,owner,(RangedWeaponRange.CLOSE,))


def _reachable(state, target):
    if state.battlefield is None:
        return False
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_inventory
    from towr.domain.pc_rust_models import rust_damage, RustDamage
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id

    if target.caster_id not in pc_active_actor_ids(state):
        return False
    if target.zone is not None:
        spatial = state.battlefield.spatial
        return (rust_damage(state).get(target.id) is not RustDamage.DESTROYED
            and spatial.placement_for(target.caster_id).zone_id == ground_zone_id(state, target.zone))
    if not _reachable_holder_placements(state,target):
        return False
    inventory = pc_actor_inventory(state,_current_holder(state,target))
    from towr.domain.pc_arcane_casting_models import is_staff_of_power
    if inventory is None or not any(item.id == target.weapon_id
        and item.kind not in MAGIC_WEAPON_KINDS and not is_staff_of_power(state,item) and item.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED)
        for item in inventory.items):
        return False
    return not weapon_temporarily_magical(state,target.weapon_id)


def weapon_temporarily_magical(state, weapon_id):
    from towr.domain.pc_formal_buff_models import active_formal_effects
    from towr.domain.pc_magic_source_models import PcSpellId
    if active_formal_effects(state,PcSpellId.FLAMING_SWORD,weapon_id):
        return True
    if any(binding.weapon_id == weapon_id for binding in state.briarroot_bindings):
        return True
    if getattr(state,'faith_actors',()):
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
        if any(source.active and source.activation.prayer_id in (PrayerId.WINTERS_BITE,PrayerId.HAMMER_OF_SIGMAR)
                and source.activation.weapon_use is not None
                and source.activation.weapon_use.primary_item_id == weapon_id
                for source in pc_active_prayer_sources(state)):
            return True
    return False


def smash_plan(state, actor, potency, targets):
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.pc_magic_source_models import PcSpellId
    if state.battlefield is None or not state.source.battlefield.smash_objects:
        return SpellChoice()
    previous = _prior_damage(state)
    destroyed = blocked_scene_objects(state)
    from towr.domain.pc_platter_models import platter_prevents_violence
    for target in state.source.battlefield.smash_objects:
        if platter_prevents_violence(state,actor,_current_holder(state,target)):
            continue
        if (target.caster_id == actor and (targets is None or target.id in targets)
                and target.id not in destroyed
                and _damage(target,potency) not in (None,previous.get(target.id))
                and _reachable(state,target)):
            return SpellChoice(PcSpellId.SMASH,(target.id,),.65 if target.zone is not None else 1.4)
    return SpellChoice()


def resolve_smash_effect(state,task):
    target = next(row for row in state.source.battlefield.smash_objects if row.id == task.target_id)
    damage = _damage(target,task.value)
    if damage is None or not _reachable(state,target):
        raise ValueError('Smash requires the actual reachable target and confirmed damage threshold')
    return PcSmashEffect(target,task.value,damage)


def smash_effect_updates(state,effect):
    if effect.target.weapon_id is None:
        return {}
    from towr.domain._pc_projection_common import _inventory_conditions
    return _inventory_conditions(state, disable_held_or_carried_weapon(state,_current_holder(state,effect.target),effect.target.weapon_id))


def disable_held_or_carried_weapon(state,owner,weapon_id):
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_magic_weapon_models import replace_actor_inventory
    inventory = pc_actor_inventory(state,owner)
    item = inventory.item(weapon_id)
    destroyed = replace(item,location=WeaponItemLocation.SPENT,grip=None)
    inventory = inventory.with_item(destroyed)
    if inventory.active_item_id == item.id:
        active = next((unit.id for unit in inventory.items if unit.location is WeaponItemLocation.HELD),None)
        inventory = replace(inventory,active_item_id=active)
    return replace_actor_inventory(state,owner,inventory,{})


@dataclass(frozen=True, slots=True)
class PcSmashOpposition:
    target: PcSmashObject
    request: TestRequest
    test: TestResult
    tie_break: TieBreak
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None
    holder_id: str | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if (type(self.target) is not PcSmashObject or self.target.weapon_id is None
                or type(self.request) is not TestRequest or type(self.test) is not TestResult
                or type(self.tie_break) is not TieBreak or self.test.trace.request_id != self.request.id):
            raise TypeError('Smash opposition retains the actual holder, Athletics Test and tie break')

    @property
    def actor_id(self):
        return self.holder_id or self.target.owner_id

    def project(self, pool, previous_successes):
        contribution = pool.casting_successes - previous_successes
        if contribution < 0:
            raise ValueError('Smash opposition cannot reduce previously banked Casting progress')
        opposition = self.test.effective_successes
        if contribution == opposition and contribution > 0:
            remaining = int(self.tie_break.winner is OpposedSide.INITIATOR)
        else:
            remaining = max(0,contribution-opposition)
        return replace(pool,casting_successes=previous_successes+remaining,latest_casting_roll_successes=remaining)


def next_smash_opposition(state):
    from towr.domain.pc_magic_source_models import PcSpellId

    window = state.casting_window
    if (window is None or window.opposition is not None or window.start.intent is None
            or window.start.intent.spell_id is not PcSpellId.SMASH):
        return None
    target_id, = window.start.intent.target_priority
    return smash_holder_test(state, target_id, window.start.request.id)


def smash_holder_test(state, target_id, source_id):
    target, view, body = _smash_holder(state,target_id)
    if view is None:
        return None
    from towr.domain.pc_falling_models import prepare_physical_test
    request = prepare_physical_test(view,_current_holder(state,target),source_id+':smash-athletics',Skill.ATHLETICS)
    return target, request


def _smash_holder(state,target_id):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_inventory
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement, bilocation_body_view
    from towr.domain.pc_pit_of_despair_models import pit_burial

    target = next(row for row in state.source.battlefield.smash_objects if row.id == target_id)
    owner = _current_holder(state,target)
    if (owner is None or owner == target.caster_id or not _reachable(state,target)
            or pc_actor_inventory(state,owner).item(target.weapon_id).location is not WeaponItemLocation.HELD):
        return target,None,None
    bodies = bilocation_targets_by_placement(state)
    for placement in _reachable_holder_placements(state,target):
        body = bodies.get(placement)
        view = state if body is None else bilocation_body_view(state,body)
        if pit_burial(view,owner) is None and not pc_actor_injury(view,owner).conditions.has(Condition.DEFENCELESS):
            return target,view,body
    return target,None,None


def expected_smash_bilocation_focus(state):
    """Settle an actual held item's opposition at its reachable physical body."""
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_source_models import PcSpellId

    if state.pending or state.pending_wound is not None:
        return None
    pending = state.magic_pending
    window = state.casting_window
    if pending is not None:
        if not pending.tasks or pending.tasks[0].kind is not PcMagicTaskKind.RECAST_SMASH_RESISTANCE:
            return None
        target_id = pending.tasks[0].target_id
    elif (window is not None and window.opposition is None and window.start.intent is not None
            and window.start.intent.spell_id is PcSpellId.SMASH):
        from towr.domain.pc_countercasting_models import next_pc_countercasting_request, expected_countercasting_miscast
        from towr.domain.pc_investigation_models import select_casting_observation
        if (select_casting_observation(state) is not None or next_pc_countercasting_request(state) is not None
                or expected_countercasting_miscast(state) is not None):
            return None
        target_id, = window.start.intent.target_priority
    else:
        return None
    _,_,body = _smash_holder(state,target_id)
    return focus_for_bilocation_target(state,body)


def recast_smash_holder_test(state, task):
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    if state.magic_pending.active_release_id is None or task.kind is not PcMagicTaskKind.RECAST_SMASH_RESISTANCE:
        return None
    return smash_holder_test(state, task.target_id, task.id)


def project_recast_smash(state, proof):
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_opposed_test_models import pc_opposed_tie_break
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind

    target, test = recast_smash_holder_test(state, proof.task)
    if type(proof.result) is not TestResult or proof.result.honour_bound is not None:
        raise TypeError('a held weapon keeps its actual Athletics opposition to repeated Smash')
    updates = {}
    actor=_current_holder(state,target)
    project_distract_test(state, updates, actor, Skill.ATHLETICS, test, proof.result,
        proof.fate_decline, proof.glorious, allow_honour=False)
    score = proof.result.effective_successes
    if score == 0 or score == 1 and (
            pc_opposed_tie_break(state, target.caster_id, actor).winner is OpposedSide.INITIATOR):
        # Record the same material result as ordinary Smash after the Test.
        return updates, replace(proof.task, id=proof.task.id + ':after-opposition', kind=PcMagicTaskKind.SMASH_OBJECT)
    return updates, None


def complete_smash_opposition(state,test,decline=None,glorious=None):
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_opposed_test_models import pc_opposed_tie_break
    from towr.domain.talent_test_source import validate_completed_talent_test

    next_opposition = next_smash_opposition(state)
    if next_opposition is None:
        raise ValueError('there is no actual pending Smash opposition')
    target,request = next_opposition
    actor=_current_holder(state,target)
    if actor in state.source.pc_activation_order:
        _, fate = validate_pc_test_fate(state,actor,Skill.ATHLETICS,request,test,
            decline,glorious,allow_honour=False)
    else:
        if decline is not None or glorious is not None or test.honour_bound is not None:
            raise ValueError('NPC Athletics cannot use PC Fate')
        validate_completed_talent_test(request,test)
        fate = None
    return PcSmashOpposition(target,request,test,
        pc_opposed_tie_break(state,target.caster_id,actor),decline,glorious,
        holder_id=actor if actor!=target.owner_id else None), fate

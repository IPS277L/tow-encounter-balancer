"""Actual native inventory binding for Dispeller's physical dependency.

The C32 GM source is admitted with the scenario. A receipt alone cannot grant
a permission or end a spell; the native projector rebinds the actual inventory,
committed hands and paid action before admitting it to the journal.
"""
from __future__ import annotations

from dataclasses import dataclass,replace,field
from typing import TYPE_CHECKING

from towr.domain.bound_spell_object_models import (
    BoundSpellObjectDestructionPermission,BoundSpellObjectDestructionResult,
    BoundSpellWeaponObjectSource,_same,_same_permission_binding,
    BoundSpellObjectDestructionRequest,BoundSpellObjectDestructionMethod,
    BOUND_OBJECT_DESTRUCTION_RULE_ID,
)
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.turn_models import CombatRoundState
from towr.domain.weapon_inventory_models import WeaponInventoryState,WeaponGrip,WeaponItemLocation

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    from towr.domain.ongoing_spell_models import OngoingBoundSpellCompletionResult
    from towr.domain.ongoing_spell_models import BoundSpellObjectReference
    from towr.domain.pc_magic_models import PcMagicEffectProof,PcCastingProof,PcMagicInterruptionProof
    from towr.domain.pc_spell_recast_models import PcRecastSpellRelease
    from towr.domain.pc_rust_models import PcRustObject


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('native bound object requires an exact nonempty identifier')


def _require_same(actual,expected):
    if not _same(actual,expected):
        raise ValueError('bound-object proof differs from its actual complete native source')


@dataclass(frozen=True,slots=True)
class PcBoundWeaponDestructionProof:
    instance_id:str
    result:BoundSpellObjectDestructionResult
    request:BoundSpellObjectDestructionRequest | None=field(default=None,kw_only=True)
    hands:tuple[WeaponGrip,...]=field(default=(),kw_only=True)
    fate_decline:PcFateDecline | None=field(default=None,kw_only=True)
    glorious:FateGloriousSpendResult | None=field(default=None,kw_only=True)

    def __post_init__(self):
        _identifier(self.instance_id)
        if type(self.result) is not BoundSpellObjectDestructionResult:
            raise TypeError('bound weapon proof requires its complete physical action result')
        if not _same(self.result,replace(self.result)):
            raise ValueError('bound weapon proof changed its canonical action or inventory result')
        if type(self.result.source.permission.object_source) is not BoundSpellWeaponObjectSource:
            raise TypeError('bound weapon proof cannot substitute a synthetic trapping')
        _hands_source(self.hands)
        if self.request is not None:
            if type(self.request) is not BoundSpellObjectDestructionRequest:
                raise TypeError('native destruction retains its complete original request')
            replace(self.request)

    @property
    def actor_id(self):return self.result.actor_id


def _hands_source(hands):
    if (type(hands) is not tuple or len(set(hands))!=len(hands) or len(hands)>2
            or any(type(hand) is not WeaponGrip or hand is WeaponGrip.BOTH for hand in hands)):
        raise TypeError('bound destruction requires distinct actual Left/Right hands')


@dataclass(frozen=True,slots=True)
class PcBoundWeaponPreparationProof:
    instance_id:str
    actor_id:str
    action_id:str
    hands:tuple[WeaponGrip,...]
    round_state:CombatRoundState
    history_index:int
    equipment:PcMusicianEquipmentProof | None=None

    def __post_init__(self):
        for value in (self.instance_id,self.actor_id,self.action_id):_identifier(value)
        _hands_source(self.hands)
        if type(self.history_index) is not int or self.history_index<0:
            raise ValueError('physical preparation retains its actual journal position')
        if type(self.round_state) is not CombatRoundState:
            raise TypeError('physical preparation retains its exact clock')
        replace(self.round_state)
        turn=self.round_state.active_turn
        if turn is None or turn.actor_id!=self.actor_id or turn.action_slots:
            raise ValueError('bound preparation must precede its own ordinary action')
        if self.equipment is not None:
            from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
            if type(self.equipment) is not PcMusicianEquipmentProof:
                raise TypeError('bound preparation requires its actual physical equipment receipt')
            replace(self.equipment)
            if (self.equipment.actor_id!=self.actor_id or self.equipment.action_id!=self.action_id
                    or self.equipment.history_index!=self.history_index
                    or not _same(self.equipment.round_state,self.round_state) or self.equipment.pickup):
                raise ValueError('bound preparation cannot replace its actor/action or invent a pickup')

    @property
    def changes_equipment(self):return self.equipment is not None


@dataclass(frozen=True,slots=True)
class PcBoundSpellCompletionProof:
    result:OngoingBoundSpellCompletionResult

    def __post_init__(self):
        from towr.domain.ongoing_spell_models import OngoingBoundSpellCompletionResult
        if type(self.result) is not OngoingBoundSpellCompletionResult or not _same(self.result,replace(self.result)):
            raise ValueError('bound cleanup retains its full canonical two-action evidence')


@dataclass(frozen=True,slots=True)
class PcBoundMagicDestruction:
    """An accepted spell effect that physically destroyed the bound unit."""
    battle_id: str
    reference: BoundSpellObjectReference
    release: PcCastingProof|PcMagicInterruptionProof|PcRecastSpellRelease
    effect: PcMagicEffectProof
    rust_object: PcRustObject|None=None

    def __post_init__(self):
        from towr.domain.ongoing_spell_models import BoundSpellObjectReference
        from towr.domain.pc_magic_models import PcMagicEffectProof,PcCastingProof,PcMagicInterruptionProof
        from towr.domain.pc_spell_recast_models import PcRecastSpellRelease
        from towr.domain.pc_smash_models import PcSmashEffect,PcSmashDamage
        from towr.domain.pc_rust_models import PcRustEffect,PcRustObject,RustDamage
        from towr.domain.pc_magic_source_models import PcSpellId
        _identifier(self.battle_id)
        if type(self.reference) is not BoundSpellObjectReference or type(self.effect) is not PcMagicEffectProof or type(self.release) not in (
                PcCastingProof,PcMagicInterruptionProof,PcRecastSpellRelease):
            raise TypeError('magical destruction requires its actual released spell and resolved effect')
        result=self.effect.result
        if type(result) is PcSmashEffect and result.damage is PcSmashDamage.DESTROYED and self.rust_object is None:
            weapon=result.target.weapon_id;spell=PcSpellId.SMASH;target=result.target.id
        elif type(result) is PcRustEffect and result.damage is RustDamage.DESTROYED and type(self.rust_object) is PcRustObject and self.rust_object.id==result.object_id:
            weapon=self.rust_object.weapon_id;spell=PcSpellId.PLAGUE_OF_RUST;target=result.object_id
        else:raise ValueError('bound object must actually be destroyed by the released spell')
        if (weapon!=self.reference.item_id or self.release.spell_id is not spell or self.release.targets is None
                or self.reference.physical_source_id!='bound-physical:'+str(len(weapon))+':'+weapon
                or self.effect.task.target_id!=target
                or not any(row.target_id==target and self.effect.task.id in (row.resolution_id,row.resolution_id+':after-opposition')
                    for row in self.release.targets.follow_ups)):
            raise ValueError('magical destruction changed its physical bound unit or actual spell effect')

    @property
    def id(self):return self.effect.task.id

    @property
    def action(self):
        from towr.domain.pc_magic_models import PcCastingProof
        return self.release.execution.slot.execution if type(self.release) is PcCastingProof else None


@dataclass(frozen=True,slots=True)
class PcBoundWeaponContext:
    """Complete current physical source of one actual active actor."""
    instance_id:str
    history_index:int
    battle_id:str
    permission:BoundSpellObjectDestructionPermission
    inventory:WeaponInventoryState
    round_state:CombatRoundState
    actor_conditions:ConditionState
    spatial:SpatialBattleState
    previous_attempts:tuple[BoundSpellObjectDestructionResult,...]


def bind_pc_bound_weapon_permission(state,permission):
    """Bind the same GM method/origin to this actor's current physical unit.

    This does not authorize a new permission. The caller supplies the admitted
    scenario permission; the native projector must re-read that source rather
    than trusting one supplied by an arbitrary result proof.
    """
    from towr.domain._pc_runtime_frame import readmit_pc_bound_frame
    readmit_pc_bound_frame(state)
    if type(permission) is not BoundSpellObjectDestructionPermission:
        raise TypeError('native binding requires its complete typed GM permission')
    replace(permission)
    original=permission.object_source
    if type(original) is not BoundSpellWeaponObjectSource:
        raise TypeError('native weapon binding requires a real weapon source')
    actor=original.inventory_owner_actor_id
    from towr.domain.pc_magic_weapon_models import actor_inventory
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    if actor in state.source.pc_activation_order:
        initial=initial_pc_weapon_inventory(state.source.participant(actor))
    elif actor in state.source.npc_activation_order:
        from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
        initial=next(row.state.weapon_inventory for row in initial_pc_npc_weapon_inventories(state.source)
            if row.state.actor_id==actor)
    else:
        raise ValueError('bound weapon owner must belong to an actual source actor bank')
    if type(initial) is not WeaponInventoryState:
        raise ValueError('this actor has no actual physical weapon inventory source')
    from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
    holder=physical_weapon_custodian(state,actor,original.weapon.id)
    inventory=actor_inventory(state,holder)
    if type(inventory) is not WeaponInventoryState:
        raise TypeError('native bound weapon requires the complete current actor inventory')
    replace(initial);replace(inventory)
    try:
        unit=inventory.item(original.weapon.id)
        initial_unit=initial.item(unit.id)
    except KeyError as error:
        raise ValueError('bound weapon is absent from the actual actor source/current inventory') from error
    origin=replace(original,weapon=initial_unit)
    current=replace(original,weapon=unit,inventory_owner_actor_id=holder)
    if not _same_permission_binding(permission,replace(permission,object_source=origin)):
        raise ValueError('bound weapon changed its authoritative initial physical origin')
    bound=replace(permission,object_source=current)
    if not _same_permission_binding(replace(permission,object_source=replace(original,inventory_owner_actor_id=holder)),bound):
        raise ValueError('bound weapon changed its actual source membership or GM method')
    return bound


def pc_bound_weapon_context(state,instance_id,permission):
    """Read current custody/clock/Conditions/position; never copy source stock."""
    _identifier(instance_id)
    from towr.domain._pc_runtime_frame import readmit_pc_bound_frame
    readmit_pc_bound_frame(state)
    permission=bind_pc_bound_weapon_permission(state,permission)
    actor=permission.object_source.inventory_owner_actor_id
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor:
        raise ValueError('bound destruction requires the actual owner\'s own active turn')
    from towr.domain.pc_actor_models import pc_actor_injury,pc_active_actor_ids,pc_actor_side
    injury=pc_actor_injury(state,actor)
    if actor not in pc_active_actor_ids(state) or injury.conditions.has(Condition.DEFENCELESS):
        raise ValueError('a dead, departed or Defenceless owner cannot destroy an object')
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        raise ValueError('mandatory consequences must finish before physical object destruction')
    from towr.domain.pc_magic_weapon_models import actor_inventory
    inventory=actor_inventory(state,actor)
    if state.battlefield is not None:
        spatial=state.battlefield.spatial
    else:
        # A nonspatial encounter actually has the one source Zone. This only
        # witnesses the owner's position; it grants no foreign-object reach.
        actors=(*state.source.pc_activation_order,*state.source.npc_activation_order)
        spatial=SpatialBattleState(ZoneGraph((state.source.facts.zone_id,)),tuple(
            SpatialEntityPlacement(value,pc_actor_side(state,value).value,state.source.facts.zone_id)
            for value in actors),round_number=state.round_state.round_number)
    previous=tuple(proof.result for proof in state.history
        if type(proof) is PcBoundWeaponDestructionProof
        and proof.instance_id==instance_id and proof.result.reference==permission.object_source.reference)
    return PcBoundWeaponContext(instance_id,len(state.history),state.source.id,permission,
        inventory,state.round_state,injury.conditions,spatial,previous)


def _row(state,identifier):
    from towr.domain.pc_ongoing_spell_models import _row as ongoing_row
    row=ongoing_row(state,identifier)
    if row.bound_object is None:raise ValueError('spell has no admitted physical binding')
    return row


def bound_weapon_preparation(state):
    turn=state.round_state.active_turn
    if turn is None:return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action=pc_melee_action_id(state,turn.actor_id)
    for proof in reversed(state.history):
        if type(proof) is PcBoundWeaponDestructionProof and proof.result.action.source_request_id==action+':bound-destruction':
            return None
        if type(proof) is PcBoundWeaponPreparationProof and proof.action_id==action:
            return proof
    return None


def _hands_for(state,actor,count):
    from towr.domain.pc_musician_equipment_models import _body,_participant,_hands
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_medical_models import medical_effective_body
    from towr.domain.pc_heavy_wound_models import usable_hands,injured_hands
    body=_participant(_body(state,actor))
    if type(body.injury) is CharacterInjuryState:
        effective=medical_effective_body(state,actor)
        usable=tuple(WeaponGrip(hand.value) for hand in usable_hands(effective))
        injured={WeaponGrip(hand.value) for hand in injured_hands(effective)}
    else:usable=(WeaponGrip.LEFT,WeaponGrip.RIGHT);injured=set()
    if len(usable)<count:return None
    def cost(hand):
        return (hand in injured,hand is body.weapon_inventory.shield_hand,
            sum(hand in _hands(unit.grip) for unit in body.weapon_inventory.items
                if unit.location is WeaponItemLocation.HELD),hand.value)
    hands=tuple(sorted(usable,key=cost)[:count])
    trapped={binding.weapon_id for binding in state.briarroot_bindings if binding.attacker_id==actor}
    if any(unit.id in trapped and unit.location is WeaponItemLocation.HELD
            and set(hands).intersection(_hands(unit.grip)) for unit in body.weapon_inventory.items):return None
    return hands


def selected_bound_weapon_instance(state):
    """Destroy an accessible enemy-effect binding, never an ally's useful ward.

    The owner with Dispeller first attempts its usual dispelling. A different
    owner may prepare destruction before an allied Dispeller's later turn;
    either order retains both independent prices.
    """
    if not state.source.ongoing_spells:return None
    turn=state.round_state.active_turn
    if turn is None:return None
    committed=bound_weapon_preparation(state)
    if committed is not None:return committed.instance_id
    if turn.action_slots:return None
    if turn.actor_id in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        if state.source.participant(turn.actor_id).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:return None
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_side,pc_actor_injury
    from towr.domain.pc_ongoing_spell_models import (
        _spell_ended_ids, _attempts, _affected_by_dispel, choose_ongoing_dispel, ongoing_dispel_access,
    )
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.pc_dispel_scroll_models import future_scroll_for_instance
    actor=turn.actor_id;alive=pc_active_actor_ids(state)
    if actor not in alive or any(pc_actor_injury(state,actor).conditions.has(condition)
            for condition in (Condition.DEFENCELESS,Condition.BROKEN)):return None
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):return None
    ended=_spell_ended_ids(state.source,state.history)
    live=set(alive)
    for row in state.source.ongoing_spells:
        seed=row.bound_object
        if seed is None or row.instance.id in ended:continue
        from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
        permission=seed.bind(state.source,row.instance.id)
        if physical_weapon_custodian(state,seed.owner_actor_id,permission.object_source.weapon.id)!=actor:continue
        if not _affected_by_dispel(state,row,actor,live):continue
        attempts=_attempts(state,row.instance.id)
        dispelled=bool(attempts and attempts[-1].progress.completed)
        if not dispelled:
            access = ongoing_dispel_access(state,row)
            if not any(other in access and pc_actor_side(state,other) is pc_actor_side(state,actor)
                    and (actor_has_talent(state,other,TalentId.DISPELLER)
                        or future_scroll_for_instance(state,other,row.instance.id)) for other in alive):continue
            if choose_ongoing_dispel(state,actor) is not None:continue
        try:bind_pc_bound_weapon_permission(state,seed.bind(state.source,row.instance.id))
        except (ValueError,KeyError):continue
        if seed.method is not BoundSpellObjectDestructionMethod.OBVIOUS:
            try:_brawn(state,actor,row.instance.id+':bound-preview',
                obstacle_confirmed=seed.obstacle_confirmation_id is not None)
            except (ValueError,KeyError):continue
        if _hands_for(state,actor,seed.hands_required) is not None:return row.instance.id
    return None


def expected_bound_weapon_preparation(state):
    if bound_weapon_preparation(state) is not None:return None
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots:return None
    from towr.domain.pc_pit_of_despair_models import pit_restricts_preparation
    if pit_restricts_preparation(state,turn.actor_id):
        return None
    identifier=selected_bound_weapon_instance(state)
    if identifier is None:return None
    row=_row(state,identifier);actor=turn.actor_id
    hands=_hands_for(state,actor,row.bound_object.hands_required)
    if hands is None:raise ValueError('bound destruction lost its actual required usable hands')
    from towr.domain.pc_musician_equipment_models import _body,_participant,_hands
    from towr.domain.pc_medical_equipment_models import build_hand_equipment_proof
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    body=_participant(_body(state,actor));selected=set(hands)
    weapons=replace(body.weapon_inventory,items=tuple(
        replace(unit,location=WeaponItemLocation.CARRIED,grip=None)
        if unit.location is WeaponItemLocation.HELD and selected.intersection(_hands(unit.grip)) else unit
        for unit in body.weapon_inventory.items),
        shield_hand=None if body.weapon_inventory.shield_hand in selected else body.weapon_inventory.shield_hand)
    tools=replace(body.tool_inventory,items=tuple(
        replace(item,location=WeaponItemLocation.CARRIED,grip=None)
        if item.location is WeaponItemLocation.HELD and selected.intersection(item.occupied_hands) else item
        for item in body.tool_inventory.items))
    equipment=None
    if weapons!=body.weapon_inventory or tools!=body.tool_inventory:
        unit=row.bound_object.bind(state.source,identifier).object_source.weapon
        equipment=build_hand_equipment_proof(state,actor,unit.id,weapons,tools)
    return PcBoundWeaponPreparationProof(identifier,actor,pc_melee_action_id(state,actor),hands,
        state.round_state,len(state.history),equipment)


def _brawn(state,actor,identifier,*,obstacle_confirmed=False):
    from towr.domain.test_models import Skill,QualityModifier,TestQuality
    from towr.domain.pc_talisman_models import actor_talisman
    from towr.domain.talisman_models import passkey_obstacle_quality
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions = pc_actor_injury(state,actor).conditions
    passkey = (passkey_obstacle_quality(actor_talisman(state,actor), drained=conditions.has(Condition.DRAINED))
        if obstacle_confirmed else ())
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import _pc_test
        test = _pc_test(state,actor,identifier,Skill.BRAWN,weapon_use=None)
        return replace(test,quality_modifiers=(*test.quality_modifiers,*passkey))
    from towr.domain.pc_weighted_net_models import _brawn_test
    from towr.domain.pc_armour_models import actor_armour_test_modifiers,actor_armour_quality_modifiers
    from towr.domain.pc_oath_models import filter_honour_test
    test=_brawn_test(state,actor,identifier)
    modifiers=(*test.dice_modifiers,*actor_armour_test_modifiers(state,actor,Skill.BRAWN))
    if conditions.has(Condition.DRAINED):modifiers=tuple(value for value in modifiers if value.amount<=0)
    qualities=(*test.quality_modifiers,*actor_armour_quality_modifiers(state,actor),*passkey)
    if conditions.has(Condition.BLINDED) and not any(value.rule_id=='RULE-HEALTH-008:blinded' for value in qualities):
        qualities=(*qualities,QualityModifier('RULE-HEALTH-008:blinded',TestQuality.GRIM))
    if conditions.has(Condition.DRAINED):qualities=tuple(value for value in qualities if value.quality is not TestQuality.GLORIOUS)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,filter_honour_test(replace(test,dice_modifiers=modifiers,quality_modifiers=qualities)))


def build_pc_bound_weapon_destruction(state):
    prep=bound_weapon_preparation(state)
    if prep is None:raise ValueError('bound destruction requires its pre-Test physical commitment')
    row=_row(state,prep.instance_id)
    context=pc_bound_weapon_context(state,prep.instance_id,row.bound_object.bind(state.source,row.instance.id))
    turn=state.round_state.active_turn
    if not turn.action_slots:raise ValueError('bound destruction requires its actually reserved action')
    from towr.domain.pc_musician_equipment_models import _body,_participant,_hands
    body=_participant(_body(state,prep.actor_id))
    from towr.domain.injury_models import CharacterInjuryState
    if type(body.injury) is CharacterInjuryState:
        from towr.domain.pc_medical_models import medical_effective_body
        from towr.domain.pc_heavy_wound_models import usable_hands
        usable={WeaponGrip(hand.value) for hand in usable_hands(medical_effective_body(state,prep.actor_id))}
    else:usable={WeaponGrip.LEFT,WeaponGrip.RIGHT}
    if (len(prep.hands)!=row.bound_object.hands_required
            or not set(prep.hands)<=usable
            or set(prep.hands).intersection(body.tool_inventory.occupied_hands)
            or body.weapon_inventory.shield_hand in prep.hands
            or any(unit.location is WeaponItemLocation.HELD and set(prep.hands).intersection(_hands(unit.grip))
                for unit in body.weapon_inventory.items)):
        raise ValueError('bound destruction requires its actual freed GM-selected hand count')
    identifier=prep.action_id+':bound-destruction'
    test=(None if context.permission.method is BoundSpellObjectDestructionMethod.OBVIOUS else
        _brawn(state,prep.actor_id,identifier+':brawn',
            obstacle_confirmed=row.bound_object.obstacle_confirmation_id is not None))
    return BoundSpellObjectDestructionRequest(identifier,context.battle_id,context.permission,context.inventory,
        context.round_state,len(turn.action_slots),context.actor_conditions,context.spatial,test,context.previous_attempts)


def complete_pc_bound_weapon_destruction(state,test=None,fate_decline=None,glorious=None):
    from towr.domain.pc_melee_result_models import _test_result
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.test_models import Skill
    original=build_pc_bound_weapon_destruction(state);actor=original.round_state.active_turn.actor_id
    effective=original
    if original.test is None:
        if test is not None or fate_decline is not None or glorious is not None:
            raise ValueError('obvious physical destruction cannot invent a Test or Fate window')
    elif actor in state.source.pc_activation_order:
        prepared,_=validate_pc_test_fate(state,actor,Skill.BRAWN,original.test,test,fate_decline,glorious)
        effective=replace(original,test=prepared)
    else:
        if fate_decline is not None or glorious is not None:raise ValueError('NPC destruction cannot use PC Fate')
        _test_result(original.test,test)
    result=BoundSpellObjectDestructionResult(effective,test)
    prep=bound_weapon_preparation(state)
    return PcBoundWeaponDestructionProof(prep.instance_id,result,request=original,hands=prep.hands,
        fate_decline=fate_decline,glorious=glorious)


def project_pc_bound_weapon(state,proof):
    from towr.domain.pc_melee_result_models import _ready,pc_after_test
    _ready(state)
    if type(proof) is PcBoundWeaponPreparationProof:
        _require_same(proof,expected_bound_weapon_preparation(state))
        from towr.domain.pc_medical_equipment_models import _equipment_updates
        return {} if proof.equipment is None else _equipment_updates(state,proof.equipment)
    if type(proof) is not PcBoundWeaponDestructionProof:raise TypeError('unknown physical bound-object proof')
    expected=complete_pc_bound_weapon_destruction(state,proof.result.test_result,proof.fate_decline,proof.glorious)
    _require_same(proof,expected)
    from towr.domain.pc_magic_weapon_models import replace_actor_inventory
    from towr.domain.pc_medical_models import medical_action_injury,MedicalHandUse
    from towr.domain.turn_models import CombatActionKind
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_actor_models import pc_actor_injury
    actor=proof.actor_id
    updates=replace_actor_inventory(state,actor,proof.result.inventory,dict(round_state=proof.result.round_state))
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof)
    injury=pc_actor_injury(state,actor)
    if type(injury) is CharacterInjuryState:
        if proof.hands:
            injury=medical_action_injury(state,actor,MedicalHandUse(actor,proof.hands,None),
                CombatActionKind.IMPROVISE,consume_test=proof.request.test is not None)
        else:
            from towr.domain.pc_medical_models import medical_effective_body
            from towr.domain.pc_heavy_wound_models import critical_for_action,merge_effective_critical_consequences
            injury=merge_effective_critical_consequences(injury,
                critical_for_action(medical_effective_body(state,actor),CombatActionKind.IMPROVISE))
    if actor in state.source.pc_activation_order:
        member=state.participant(actor);fate=member.fate
        if proof.request.test is not None:
            from towr.domain.pc_fate_test_models import validate_pc_test_fate
            from towr.domain.test_models import Skill
            _,fate=validate_pc_test_fate(state,actor,Skill.BRAWN,proof.request.test,proof.result.test_result,
                proof.fate_decline,proof.glorious)
            injury=pc_after_test(state,actor,injury)
        updates['party']=tuple(replace(member,injury=injury,fate=fate) if member.actor_id==actor else member
            for member in updates.get('party',state.party))
    else:
        if type(injury) is CharacterInjuryState and proof.request.test is not None:
            from towr.domain.pc_npc_champion_models import npc_champion_after_test
            injury=npc_champion_after_test(state,actor,injury)
        from towr.domain.pc_actor_models import pc_actor_npc_update
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        updates.update(pc_actor_npc_update(MorrPhysicalView(state,updates),actor,injury=injury))
    return updates


def expected_bound_spell_completion(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    from towr.domain.pc_ongoing_spell_models import _spell_ended_ids,_attempts
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects
    from towr.domain.ongoing_spell_models import (OngoingBoundSpellCompletionRequest,
        OngoingBoundSpellCompletionResult,OngoingSpellLifetimeSnapshot,OngoingSpellStatus)
    ended=_spell_ended_ids(state.source,state.history)
    for row in state.source.ongoing_spells:
        if row.bound_object is None or not active_initial_spell_effects(state,row,ended_ids=ended):continue
        attempts=_attempts(state,row.instance.id)
        if not attempts or not attempts[-1].progress.completed:continue
        physical=next((proof.result for proof in state.history if type(proof) is PcBoundWeaponDestructionProof
            and proof.result.reference==row.instance.bound_object and proof.result.destroyed),None)
        if physical is None:physical=_magic_destruction(state,row.instance.bound_object,state.history)
        if physical is None:continue
        lifetime=OngoingSpellLifetimeSnapshot(row.instance.id+':bound-active',row.instance.id,state.source.id,
            OngoingSpellStatus.ACTIVE)
        return PcBoundSpellCompletionProof(OngoingBoundSpellCompletionResult(OngoingBoundSpellCompletionRequest(
            row.instance.id+':bound-complete',attempts[-1],physical,lifetime)))
    return None


def _magic_destruction(state,reference,history):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_smash_models import PcSmashEffect,PcSmashDamage
    from towr.domain.pc_rust_models import PcRustEffect,RustDamage
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    events=tuple(pc_melee_proof_event(row) for row in history)
    for index,event in enumerate(events):
        if type(event) is not PcMagicEffectProof:continue
        effect=event.result;rust=None
        if type(effect) is PcSmashEffect and effect.damage is PcSmashDamage.DESTROYED:
            weapon=effect.target.weapon_id
        elif type(effect) is PcRustEffect and effect.damage is RustDamage.DESTROYED:
            rust=next((row for row in state.source.battlefield.rust_objects if row.id==effect.object_id),None)
            weapon=None if rust is None else rust.weapon_id
        else:continue
        if weapon!=reference.item_id:continue
        release=next((row for row in completed_casting_proofs(events[:index]) if row.targets is not None and any(
            event.task.id in (task.resolution_id,task.resolution_id+':after-opposition') for task in row.targets.follow_ups)),None)
        if release is not None:return PcBoundMagicDestruction(state.source.id,reference,release,event,rust)
    return None


def project_bound_spell_completion(state,proof):
    _require_same(proof,expected_bound_spell_completion(state))
    from towr.domain.pc_ongoing_spell_models import refresh_ongoing_npc_resilience
    return refresh_ongoing_npc_resilience(state,(*state.history,proof))


def validate_bound_object_history(state):
    """Source membership and one-use witnesses survive immutable reconstruction."""
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
    rows={row.instance.id:row for row in state.source.ongoing_spells}
    preparations={};actions=set();slots=set();dispels=[];physical=[];ended=set()
    for index,proof in enumerate(state.history):
        if type(proof) is PcOngoingDispelCommitProof:dispels.append(proof.result)
        elif type(proof) is PcBoundWeaponPreparationProof:
            replace(proof)
            row=rows.get(proof.instance_id)
            if row is None or row.bound_object is None or proof.instance_id in ended:
                raise ValueError('physical preparation lost its admitted bound instance')
            from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
            seed=row.bound_object.bind(state.source,row.instance.id)
            holder=physical_weapon_custodian(state,row.bound_object.owner_actor_id,seed.object_source.weapon.id,history=state.history[:index])
            if (proof.actor_id!=holder or len(proof.hands)!=row.bound_object.hands_required
                    or proof.history_index!=index or proof.action_id in preparations):
                raise ValueError('physical preparation changed its GM hands/owner or journal prefix')
            preparations[proof.action_id]=proof
        elif type(proof) is PcBoundWeaponDestructionProof:
            replace(proof)
            if proof.request is None:raise ValueError('native physical result lost its original prepared request')
            row=rows.get(proof.instance_id)
            if row is None or row.bound_object is None or proof.instance_id in ended:
                raise ValueError('physical destruction lost its admitted bound instance')
            permission=row.bound_object.bind(state.source,row.instance.id)
            from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
            holder=physical_weapon_custodian(state,row.bound_object.owner_actor_id,permission.object_source.weapon.id,history=state.history[:index])
            permission=replace(permission,object_source=replace(permission.object_source,inventory_owner_actor_id=holder))
            if (proof.actor_id!=holder or proof.request.permission.object_source.inventory_owner_actor_id!=holder
                    or not _same_permission_binding(permission,proof.request.permission)):
                raise ValueError('physical result changed its admitted GM method or item binding')
            prep=preparations.get(proof.request.id.removesuffix(':bound-destruction'))
            if prep is None or prep.instance_id!=proof.instance_id or prep.hands!=proof.hands:
                raise ValueError('physical result lost its actual pre-Test hand commitment')
            action=proof.result.action
            slot=(action.actor_id,action.round_number,action.slot_index)
            if action.id in actions or slot in slots:raise ValueError('physical destruction action was already consumed')
            actions.add(action.id);slots.add(slot);physical.append(proof.result)
        elif type(proof) is PcBoundSpellCompletionProof:
            replace(proof)
            source=proof.result.source;row=rows.get(source.instance.id)
            if row is None or source.instance.id in ended or not _same(row.instance,source.instance):
                raise ValueError('bound cleanup changed its actual source instance or ran twice')
            if not any(_same(source.dispel,value) for value in dispels):
                raise ValueError('bound cleanup lost its actual earlier paid dispelling')
            if not any(_same(source.destruction,value) for value in physical) and not (
                    type(source.destruction) is PcBoundMagicDestruction
                    and _same(source.destruction,_magic_destruction(state,row.instance.bound_object,state.history[:index]))):
                raise ValueError('bound cleanup lost its actual earlier physical destruction')
            ended.add(source.instance.id)

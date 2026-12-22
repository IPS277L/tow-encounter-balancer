"""The Halfling's actual Move Quietly and separate theft contest (GM1.1 VII103)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.npc_support_models import NpcSupportSource,npc_support_source
from towr.domain.test_models import Skill,OpposedTestRequest,OpposedTestResult,OpposedSide
from towr.domain.weapon_inventory_models import WeaponInventoryState,WeaponItemLocation
from towr.domain.tool_inventory_models import ToolInventoryState

if TYPE_CHECKING:
    from towr.domain.pc_platter_models import PlatterArrivalSource
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon
    from towr.domain.pc_weighted_net_models import PcWeightedNetState
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.recover_models import RecoverActionExecutionResult

THIEVING_BLIGHTER_RULE_ID='RULE-PROFILE-PEOPLES-002:thieving-blighter'


class ThievableItemKind(str,Enum):
    TRAPPING='trapping'
    ASSET='asset'
    COIN='coin'


class ThievablePhysicalKind(str,Enum):
    WEAPON='weapon'
    TOOL='tool'


def _ids(*values):
    if any(type(value) is not str or not value.strip() for value in values):
        raise ValueError('Thieving Blighter requires actual actor, item and GM source identifiers')


def _actor_reference(actor,arrival):
    from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
    if (actor is None)==(arrival is None):
        raise ValueError('theft requires one original actor or actual arrival source')
    if actor is not None:_ids(actor)
    elif type(arrival) is not PlatterArrivalSource or arrival.kind not in (
            PlatterArrivalKind.MIRACLE_REINFORCEMENT,PlatterArrivalKind.DAEMON_RIFT,PlatterArrivalKind.RAISED_SKELETON):
        raise ValueError('theft arrival requires a complete NPC inventory source')


@dataclass(frozen=True,slots=True)
class PcThievablePhysicalItem:
    kind: ThievablePhysicalKind
    unit_id: str|None=None
    source_item_id: str|None=None
    unit_index: int=0

    def __post_init__(self):
        if type(self.kind) is not ThievablePhysicalKind:
            raise TypeError('physical trapping requires an exact weapon or tool kind')
        if (self.unit_id is None)==(self.source_item_id is None):
            raise ValueError('physical trapping requires one initial unit or arrival stock source')
        _ids(self.unit_id if self.unit_id is not None else self.source_item_id)
        if type(self.unit_index) is not int or self.unit_index<0 or (self.unit_id is not None or self.kind is ThievablePhysicalKind.TOOL) and self.unit_index:
            raise ValueError('physical trapping requires its actual stock index')

    def bind(self,actor):
        if self.unit_id is not None:return self
        from towr.domain.weapon_inventory_models import weapon_unit_id
        from towr.domain.tool_inventory_models import tool_item_id
        identifier=(weapon_unit_id(actor,self.source_item_id,self.unit_index) if self.kind is ThievablePhysicalKind.WEAPON
            else tool_item_id(actor,self.source_item_id))
        return PcThievablePhysicalItem(self.kind,identifier)


@dataclass(frozen=True,slots=True)
class PcThievableItem:
    id: str
    owner_id: str|None
    kind: ThievableItemKind
    gm_confirmation_id: str
    physical: PcThievablePhysicalItem|None=None
    owner_arrival_source: PlatterArrivalSource|None=None

    def __post_init__(self):
        _ids(self.id,self.gm_confirmation_id)
        _actor_reference(self.owner_id,self.owner_arrival_source)
        if type(self.kind) is not ThievableItemKind:
            raise TypeError('thievable item requires exact trapping, Asset or Coin kind')
        if self.physical is not None:
            if self.kind is not ThievableItemKind.TRAPPING or type(self.physical) is not PcThievablePhysicalItem:
                raise ValueError('physical weapon or tool requires its exact trapping source')
            replace(self.physical)
        if self.owner_arrival_source is not None and (self.physical is None or self.physical.source_item_id is None):
            raise ValueError('arrival trapping needs its actual physical stock source')
        if self.owner_id is not None and self.physical is not None and self.physical.unit_id is None:
            raise ValueError('initial trapping requires its exact physical unit')


@dataclass(frozen=True,slots=True)
class PcThievingBlighterAttempt:
    thief_id: str|None
    owner_id: str|None
    round_number: int
    item_id: str
    gm_confirmation_id: str
    thief_arrival_source: PlatterArrivalSource|None=None
    owner_arrival_source: PlatterArrivalSource|None=None

    def __post_init__(self):
        _ids(self.item_id,self.gm_confirmation_id)
        _actor_reference(self.thief_id,self.thief_arrival_source)
        _actor_reference(self.owner_id,self.owner_arrival_source)
        if (self.thief_id,self.thief_arrival_source)==(self.owner_id,self.owner_arrival_source) or type(self.round_number) is not int or self.round_number<1:
            raise ValueError('theft needs another owner and an actual round')


@dataclass(frozen=True,slots=True)
class PcStolenItemPickup:
    actor_id: str|None
    item_id: str
    round_number: int
    gm_confirmation_id: str
    actor_arrival_source: PlatterArrivalSource|None=None

    def __post_init__(self):
        _ids(self.item_id,self.gm_confirmation_id)
        _actor_reference(self.actor_id,self.actor_arrival_source)
        if type(self.round_number) is not int or self.round_number<1:
            raise ValueError('stolen item pickup requires an actual round')


def _arrival_creature(scene,reference):
    from towr.domain.pc_platter_models import PlatterArrivalKind
    if reference.kind is PlatterArrivalKind.MIRACLE_REINFORCEMENT:
        offer=next(row for row in scene.faith_context.miracle_offers if row.id==reference.source_id)
        return next(row.npc for row in offer.reinforcements if row.id==reference.reinforcement_id)
    if reference.kind is PlatterArrivalKind.DAEMON_RIFT:
        return next(row.npc for row in scene.daemon_rifts if row.caster_id==reference.owner_id)
    from towr.domain.pc_raise_dead_models import skeleton_warrior
    corpse=next(row for row in scene.necromancy_corpses if row.corpse_id==reference.source_id)
    return skeleton_warrior(corpse.raising.weapon)


def _bound_item(state,item):
    if item.owner_arrival_source is None:return item
    actor=item.owner_arrival_source.actor(state,require_present=False)
    if actor is None:return None
    return replace(item,owner_id=actor,owner_arrival_source=None,physical=item.physical.bind(actor))


def _bound_attempt(state,attempt):
    thief=attempt.thief_id if attempt.thief_arrival_source is None else attempt.thief_arrival_source.actor(state)
    owner=attempt.owner_id if attempt.owner_arrival_source is None else attempt.owner_arrival_source.actor(state)
    if thief is None or owner is None or thief==owner:return None
    return replace(attempt,thief_id=thief,owner_id=owner,thief_arrival_source=None,owner_arrival_source=None)


@dataclass(frozen=True,slots=True)
class ThievingBlighterPermission:
    actor_id: str
    source: NpcSupportSource
    zone_id: str
    observer_ids: tuple[str,...]

    def __post_init__(self):
        _ids(self.actor_id,self.zone_id)
        if type(self.source) is not NpcSupportSource or not self.source.thieving_blighter:
            raise ValueError('uncovered hiding requires actual Thieving Blighter source')
        if (type(self.observer_ids) is not tuple or not self.observer_ids
                or self.actor_id in self.observer_ids or len(set(self.observer_ids))!=len(self.observer_ids)):
            raise ValueError('Thieving Blighter requires distinct actual observers')
        _ids(*self.observer_ids)

    @property
    def position_id(self):return 'thieving-blighter:'+self.zone_id


def _thief_source(definition):
    support=npc_support_source(definition)
    return support if getattr(support,'thieving_blighter',False) else None


def potential_thieving_blighter(state):
    def declared(definition):
        return (definition.id=='pc-book-npc:halfling_thief_dagger' if definition.support is None
            else definition.support.thieving_blighter)
    return any(declared(row.definition) for row in (*state.source.npc_sources,
        *(arrival.source.initial_snapshot for arrival in state.reinforcements)))


def thieving_blighter_source(state,actor):
    if not potential_thieving_blighter(state) or actor in state.source.pc_activation_order:return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return _thief_source(pc_actor_npc_snapshot(state,actor).definition)


def available_thieving_blighter(state,actor,source):
    from towr.domain.pc_actor_models import pc_opponent_ids,pc_actor_injury
    from towr.domain.pc_aim_source_models import actor_awareness_profile
    from towr.domain.pc_scene_feature_models import scene_sight_clear
    from towr.domain.pc_short_size_hiding import hidden_from_short_size
    from towr.domain.condition_models import Condition
    spatial=state.battlefield.spatial
    from towr.domain.pc_trained_pet_models import hunting_bird_available
    observers=tuple(enemy for enemy in pc_opponent_ids(state,actor)
        if not pc_actor_injury(state,enemy).conditions.has(Condition.DEFENCELESS)
        and (scene_sight_clear(state,enemy,actor) or hunting_bird_available(state,enemy,actor)))
    if (not observers or any(actor_awareness_profile(state,enemy) is None and not hunting_bird_available(state,enemy,actor) for enemy in observers)
            or any(hidden_from_short_size(state,actor,enemy) for enemy in observers)):
        return None
    return ThievingBlighterPermission(actor,source,spatial.placement_for(actor).zone_id,observers)


def validate_thieving_blighter_scene(scenario):
    scene=scenario.battlefield
    if scene is None:return
    for rows,cls in ((scene.thievable_items,PcThievableItem),(scene.thieving_blighter_attempts,PcThievingBlighterAttempt),
            (scene.stolen_item_pickups,PcStolenItemPickup)):
        if type(rows) is not tuple or any(type(row) is not cls for row in rows):
            raise TypeError('thief declarations require immutable tuples of exact typed facts')
        for row in rows:replace(row)
    descriptions={row.actor_id:row.pc for row in scenario.party}
    definitions={row.state.actor_id:row.definition for row in scenario.npc_sources}
    descriptions.update((actor,row.generated_components) for actor,row in definitions.items())
    items={row.id:row for row in scene.thievable_items}
    if len(items)!=len(scene.thievable_items) or any(row.owner_arrival_source is None and row.owner_id not in descriptions for row in items.values()):
        raise ValueError('thievable items require unique identities and actual original owners')
    physical_units=tuple((item.owner_arrival_source,item.physical) for item in scene.thievable_items if item.physical is not None)
    if len(set(physical_units))!=len(physical_units):
        raise ValueError('one physical unit cannot have multiple theft custody identities')
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    from towr.domain.tool_inventory_models import initial_tool_inventory
    npc_banks=None
    for item in scene.thievable_items:
        if item.owner_arrival_source is not None:
            reference=item.owner_arrival_source
            reference.validate_scene(scene,descriptions)
            source=_arrival_creature(scene,reference)
            stock=source.weapons if item.physical.kind is ThievablePhysicalKind.WEAPON else source.tools
            unit=next((row for row in stock if row.id==item.physical.source_item_id),None)
            if unit is None or item.physical.unit_index>=getattr(unit,'quantity',1):
                raise ValueError('arrival trapping requires actual physical stock and unit index')
            continue
        owner=descriptions[item.owner_id]
        if item.owner_id in scenario.pc_activation_order:
            member=scenario.participant(item.owner_id)
            inventory=initial_pc_weapon_inventory(member)
            consumables=member.consumables
        else:
            if npc_banks is None:
                from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
                npc_banks={row.state.actor_id:row.state.weapon_inventory for row in initial_pc_npc_weapon_inventories(scenario)}
            inventory=npc_banks[item.owner_id]
            consumables=() if owner is None else owner.consumables
        tools=initial_tool_inventory(item.owner_id,() if owner is None else owner.tools)
        tracked={identity for row in (*(() if inventory is None else inventory.items),*tools.items)
            for identity in (row.id,row.source_item_id)}
        tracked.update(row.id for row in consumables)
        if item.physical is not None:
            physical=item.physical
            bank=(() if inventory is None else inventory.items) if physical.kind is ThievablePhysicalKind.WEAPON else tools.items
            if not any(row.id==physical.unit_id for row in bank):
                raise ValueError('physical theft requires the confirmed original weapon/tool unit')
            if item.id in tracked and item.id!=physical.unit_id:
                raise ValueError('physical trapping identity cannot alias another tracked item')
        elif item.id in tracked:
            raise ValueError('thievable GM item cannot duplicate a combat weapon, tool or consumable')
    # Printed opaque profiles have no physical bank unless a complete book
    # source is admitted for this scene. A declaration must not invent one.
    recipients=tuple((row.thief_id,row.item_id) for row in (*scene.thieving_blighter_attempts,*scene.prebattle_pickpockets))
    recipients+=tuple((row.actor_id,row.item_id) for row in scene.stolen_item_pickups)
    for actor,item_id in recipients:
        item=items.get(item_id)
        if (item is None or item.physical is None or item.physical.kind is not ThievablePhysicalKind.WEAPON
                or actor not in definitions):continue
        if npc_banks is None:
            from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
            npc_banks={row.state.actor_id:row.state.weapon_inventory for row in initial_pc_npc_weapon_inventories(scenario)}
        if npc_banks[actor] is None:
            raise ValueError('physical theft requires the recipient complete weapon source')
    if len({(row.thief_id,row.thief_arrival_source,row.round_number) for row in scene.thieving_blighter_attempts})!=len(scene.thieving_blighter_attempts):
        raise ValueError('one explicit theft per Thieving Blighter action')
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.pc_book_npc_test_sources import book_skulking_profile
    for row in scene.thieving_blighter_attempts:
        if row.item_id not in items or row.round_number>scenario.max_rounds:
            raise ValueError('theft requires actual confirmed ability, owner, item and round')
        if row.thief_arrival_source is not None:
            row.thief_arrival_source.validate_scene(scene,descriptions)
            source=_arrival_creature(scene,row.thief_arrival_source)
            from towr.domain.generated_npc_models import GeneratedNpc
            definition=source.participant('theft:admission').definition if type(source) is GeneratedNpc else source.definition
            if _thief_source(definition) is None:raise ValueError('arrival thief needs confirmed Thieving Blighter')
            if type(source) is GeneratedNpc:source.dexterity_profile
        else:
            if row.thief_id not in definitions or _thief_source(definitions[row.thief_id]) is None:
                raise ValueError('theft requires actual confirmed ability')
            distract_skill_profile(descriptions[row.thief_id],Skill.DEXTERITY,definition=definitions[row.thief_id])
        if row.owner_arrival_source is not None:
            row.owner_arrival_source.validate_scene(scene,descriptions)
            source=_arrival_creature(scene,row.owner_arrival_source)
            from towr.domain.generated_npc_models import GeneratedNpc
            if type(source) is GeneratedNpc:source.awareness_profile
        else:
            if row.owner_id not in descriptions:raise ValueError('theft needs its confirmed owner')
            owner=descriptions[row.owner_id]
            if owner is None:
                if book_skulking_profile(definitions[row.owner_id],Skill.AWARENESS) is None:
                    raise ValueError('theft owner requires actual Awareness')
            else:owner.awareness_profile
    keys=set()
    for row in scene.stolen_item_pickups:
        key=(row.actor_id,row.actor_arrival_source,row.round_number,row.item_id)
        if key in keys or row.round_number>scenario.max_rounds or row.item_id not in items or items[row.item_id].physical is None:
            raise ValueError('pickup requires one confirmed physical trapping and actual round')
        keys.add(key)
        if row.actor_arrival_source is not None:
            row.actor_arrival_source.validate_scene(scene,descriptions)
            from towr.domain.turn_models import CombatSide
            source=_arrival_creature(scene,row.actor_arrival_source)
            from towr.domain.generated_npc_models import GeneratedNpc
            snapshot=source.participant('pickup:admission') if type(source) is GeneratedNpc else source.initial_snapshot('pickup:admission',CombatSide.PLAYERS_AND_ALLIES)
            if items[row.item_id].physical.kind is ThievablePhysicalKind.WEAPON and snapshot.state.weapon_inventory is None:
                raise ValueError('arrival pickup requires actual weapon inventory')
        elif row.actor_id not in descriptions:raise ValueError('pickup requires actual actor')


@dataclass(frozen=True,slots=True)
class PcThievingBlighterTheftProof:
    attempt: PcThievingBlighterAttempt
    quiet_id: str
    request: OpposedTestRequest
    result: OpposedTestResult
    owner_decline: "PcFateDecline | None"
    owner_glorious: "FateGloriousSpendResult | None"
    physical_receipt: 'PcPhysicalTheftReceipt|None'=None

    @property
    def id(self):return self.request.id

    @property
    def actor_id(self):return self.attempt.thief_id

    @property
    def successful(self):return self.result.winner is OpposedSide.INITIATOR

    @property
    def tests(self):
        return ((self.actor_id,self.request.initiator,self.result.initiator),
            (self.attempt.owner_id,self.request.opponent if self.owner_glorious is None else self.owner_glorious.test,self.result.opponent))


def thievable_item_owner(state,item_id):
    item=_theft_item(state,item_id)
    if item is None:return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    owner=item.owner_id
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof,PcPrebattlePickpocket
    for wrapped in state.history:
        proof=pc_melee_proof_event(wrapped)
        if type(proof) is PcPrebattlePeopleProof and type(row:=proof.request.opportunity) is PcPrebattlePickpocket and row.item_id==item_id and proof.successful:
            if row.owner_id!=owner:raise ValueError('successful pickpocket changed actual prior item custody')
            owner=row.thief_id
        if type(proof) is PcThievingBlighterTheftProof and proof.attempt.item_id==item_id and proof.successful:
            if proof.attempt.owner_id!=owner:
                raise ValueError('successful theft changed actual prior item custody')
            owner=proof.actor_id
        if type(proof) is PcStolenItemPickupProof and proof.receipt.item.id==item_id:
            if proof.receipt.previous_owner_id!=owner:raise ValueError('pickup changed its actual former custodian')
            owner=proof.receipt.owner_id
    return owner


def physical_weapon_custodian(state,original_actor,unit_id,*,history=None):
    """Resolve the actual holder from the declared identity and transfer history."""
    item=next((row for row in _physical_items(state) if row.physical.unit_id==unit_id),None)
    if item is None:return original_actor
    actor=item.owner_id
    for proof in state.history if history is None else history:
        receipt=physical_theft_proof_receipt(proof)
        if receipt is not None and receipt.item==item:actor=receipt.owner_id
    return actor


def _theft_item(state,item_id):
    scene=state.source.battlefield
    item=next((row for row in scene.thievable_items if row.id==item_id),None) if scene else None
    return None if item is None else _bound_item(state,item)


def _physical_bank(state,item,actor):
    if item.physical.kind is ThievablePhysicalKind.WEAPON:
        from towr.domain.pc_magic_weapon_models import actor_inventory
        return actor_inventory(state,actor)
    from towr.domain.pc_tool_models import actor_tools
    return actor_tools(state,actor)


def thievable_item_available(state,item_id,owner):
    item=_theft_item(state,item_id)
    if item is None or thievable_item_owner(state,item_id)!=owner:
        return False
    if item.physical is None:return True
    bank=_physical_bank(state,item,owner)
    return bank is not None and any(unit.id==item.physical.unit_id
        and unit.location is WeaponItemLocation.CARRIED for unit in bank.items)


def _transferred_banks(item,bank,recipient):
    unit=bank.item(item.physical.unit_id)
    from towr.domain.weapon_catalog import WeaponKind
    net=type(bank) is WeaponInventoryState and unit.kind is WeaponKind.WEIGHTED_NET
    if (unit.location not in (WeaponItemLocation.CARRIED,WeaponItemLocation.DROPPED)
            and not (net and unit.location is WeaponItemLocation.DEPLOYED) or unit.initial_actor_id!=item.owner_id):
        raise ValueError('physical transfer requires its actual unheld source unit')
    if any(row.id==unit.id for row in recipient.items):
        raise ValueError('physical transfer cannot duplicate the item in the recipient bank')
    following=replace(bank,items=tuple(row for row in bank.items if row.id!=unit.id),
        **({'active_item_id':None} if type(bank) is WeaponInventoryState and bank.active_item_id==unit.id else {}))
    if type(bank) is WeaponInventoryState and bank.active_item_id==unit.id:
        held=next((row.id for row in following.items if row.location is WeaponItemLocation.HELD),None)
        following=replace(following,active_item_id=held)
    carried=replace(unit,location=WeaponItemLocation.CARRIED,
        **({'dropped_zone_id':None} if type(bank) is ToolInventoryState else {}))
    return following,replace(recipient,items=(*recipient.items,carried))


@dataclass(frozen=True,slots=True)
class PcPhysicalTheftReceipt:
    item: PcThievableItem
    previous_owner_id: str
    owner_id: str
    before: WeaponInventoryState|ToolInventoryState
    after: WeaponInventoryState|ToolInventoryState
    recipient_before: WeaponInventoryState|ToolInventoryState
    recipient_after: WeaponInventoryState|ToolInventoryState

    def __post_init__(self):
        _ids(self.previous_owner_id,self.owner_id)
        if self.previous_owner_id==self.owner_id or type(self.item) is not PcThievableItem or self.item.physical is None:
            raise ValueError('physical theft receipt requires a real change of confirmed trapping custody')
        replace(self.item)
        expected_type=WeaponInventoryState if self.item.physical.kind is ThievablePhysicalKind.WEAPON else ToolInventoryState
        if any(type(bank) is not expected_type for bank in (self.before,self.after,self.recipient_before,self.recipient_after)):
            raise TypeError('physical theft requires its exact source bank type')
        if (self.after,self.recipient_after)!=_transferred_banks(self.item,self.before,self.recipient_before):
            raise ValueError('physical theft cannot alter the origin, resource or other physical items')


def physical_theft_receipt(state,item_id,previous_owner,owner):
    item=_theft_item(state,item_id)
    if item is None or item.physical is None:return None
    if not thievable_item_available(state,item_id,previous_owner):
        raise ValueError('physical theft requires an actual available unheld source')
    bank=_physical_bank(state,item,previous_owner)
    recipient=_physical_bank(state,item,owner)
    if recipient is None:raise ValueError('physical theft requires an admitted recipient inventory')
    after,recipient_after=_transferred_banks(item,bank,recipient)
    return PcPhysicalTheftReceipt(item,previous_owner,owner,bank,after,recipient,recipient_after)


def _put_physical_bank(state,updates,actor,bank):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update
    view=MorrPhysicalView(state,updates)
    if actor in state.source.pc_activation_order:
        updates['party']=tuple(replace(member,**(
            {'weapon_inventory':bank} if type(bank) is WeaponInventoryState else {'tool_inventory':bank}))
            if member.actor_id==actor else member for member in view.party)
    else:
        enemy=pc_actor_npc_snapshot(view,actor)
        if type(bank) is WeaponInventoryState:
            from towr.domain.pc_npc_weapon_inventory import npc_inventory_attack_ids
            changes=dict(weapon_inventory=bank,available_attack_ids=npc_inventory_attack_ids(enemy.definition,bank),
                wields_weapon=any(unit.location is WeaponItemLocation.HELD for unit in bank.items),
                holds_shield=bank.shield_hand is not None)
        else:changes=dict(tool_inventory=bank)
        updates.update(pc_actor_npc_update(view,actor,snapshot=replace(enemy,state=replace(enemy.state,**changes))))
    return updates


def apply_physical_theft(state,updates,receipt):
    if receipt is None:return updates
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain._pc_projection_common import _inventory_conditions
    view=MorrPhysicalView(state,updates)
    for actor,before,after in ((receipt.previous_owner_id,receipt.before,receipt.after),
            (receipt.owner_id,receipt.recipient_before,receipt.recipient_after)):
        if _physical_bank(view,receipt.item,actor)!=before:
            raise ValueError('physical theft changed the actual custody bank prefix')
        _put_physical_bank(state,updates,actor,after)
    if type(receipt.before) is WeaponInventoryState:
        from towr.domain.pc_briarroot_weapon_models import _bank
        from towr.domain.pc_weighted_net_models import weighted_nets_after_theft
        if state.weighted_nets:updates['weighted_nets']=weighted_nets_after_theft(state.weighted_nets,receipt)
        identifier=receipt.item.physical.unit_id
        stale=tuple(row for row in _bank(state) if row.owner_id==receipt.previous_owner_id and row.weapon_id==identifier and row.ground is None)
        if stale:updates['briarroot_dropped_weapons']=tuple(row for row in _bank(state) if row not in stale)
        updates=_inventory_conditions(state,updates)
        if 'reinforcements' in updates:
            from towr.domain.pc_inventory_conditions import reconcile_npc_inventory_burden
            actors=(receipt.previous_owner_id,receipt.owner_id)
            updates['reinforcements']=tuple(replace(row,snapshot=reconcile_npc_inventory_burden(state,row.snapshot,
                weighted_nets=updates.get('weighted_nets'))) if row.source.actor_id in actors else row
                for row in updates['reinforcements'])
        return updates
    return updates


@dataclass(frozen=True,slots=True)
class PcStolenItemDropProof:
    item: PcThievableItem
    actor_id: str
    before: WeaponInventoryState|ToolInventoryState
    after: WeaponInventoryState|ToolInventoryState
    ground: "PcBriarrootDroppedWeapon|None"
    battlefield: "PcBattlefieldState|None"
    net_before: "PcWeightedNetState|None"=None
    net_after: "PcWeightedNetState|None"=None

    def __post_init__(self):
        if type(self.item) is not PcThievableItem or self.item.physical is None:
            raise TypeError('stolen drop requires its actual physical source')
        replace(self.item)
        kind=WeaponInventoryState if self.item.physical.kind is ThievablePhysicalKind.WEAPON else ToolInventoryState
        if type(self.before) is not kind or type(self.after) is not kind:
            raise TypeError('stolen drop requires its exact holder bank')
        unit=self.before.item(self.item.physical.unit_id)
        following=self.after.item(unit.id)
        if kind is WeaponInventoryState:
            location=WeaponItemLocation.DEPLOYED if self.net_after is not None else WeaponItemLocation.DROPPED
            if following!=replace(unit,location=location,grip=None) or self.after!=self.before.with_item(following):
                raise ValueError('stolen drop must preserve actual weapon resources')
        else:
            if (following!=replace(unit,location=WeaponItemLocation.DROPPED,grip=None,dropped_zone_id=following.dropped_zone_id)
                    or self.after!=self.before.with_item(following)):
                raise ValueError('stolen drop must preserve actual tool origin and other tools')


@dataclass(frozen=True,slots=True)
class PcStolenItemPickupProof:
    receipt: PcPhysicalTheftReceipt
    result: "RecoverActionExecutionResult|None"
    ground: "PcBriarrootDroppedWeapon|None"
    battlefield: "PcBattlefieldState|None"
    net_before: "PcWeightedNetState|None"=None
    net_after: "PcWeightedNetState|None"=None
    declaration: PcStolenItemPickup|None=None

    @property
    def actor_id(self):return self.receipt.owner_id


def physical_theft_proof_receipt(proof):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof
    event=pc_melee_proof_event(proof)
    if type(event) in (PcThievingBlighterTheftProof,PcPrebattlePeopleProof):
        return event.physical_receipt
    if type(event) is PcStolenItemPickupProof:return event.receipt
    return None


def validate_native_physical_theft(state):
    # Source-free fights still reject a fabricated STOLEN location. Complete
    # replay independently verifies each receipt against its actual Test/frame.
    scene=state.source.battlefield
    physical={item.physical.unit_id:item for item in _physical_items(state)}
    custody={identifier:item.owner_id for identifier,item in physical.items()}
    used_pickups=set()
    birth_indices={row.source.actor_id:row.source.history_index for row in state.reinforcements}
    if physical or (scene is not None and (scene.thieving_blighter_attempts or scene.prebattle_pickpockets)):
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.domain.pc_prebattle_people_models import PcPrebattlePickpocket,PcPrebattlePeopleProof
        for index,wrapped in enumerate(state.history):
            event=pc_melee_proof_event(wrapped)
            receipt=physical_theft_proof_receipt(wrapped)
            if receipt is not None and any(birth_indices.get(actor,-1)>=index for actor in (
                    receipt.item.owner_id,receipt.previous_owner_id,receipt.owner_id)):
                raise ValueError('physical transfer cannot precede the actual arrival of an item or actor')
            if type(event) is PcThievingBlighterTheftProof:
                attempt=event.attempt
            elif type(event) is PcPrebattlePeopleProof and type(event.request.opportunity) is PcPrebattlePickpocket:
                attempt=event.request.opportunity
            elif type(event) is PcStolenItemDropProof:
                identifier=event.item.physical.unit_id
                if event.item!=physical.get(identifier) or custody[identifier]!=event.actor_id or event.actor_id==event.item.owner_id:
                    raise ValueError('stolen item drop changed actual custody source')
                replace(event)
                continue
            elif type(event) is PcStolenItemPickupProof:
                identifier=receipt.item.physical.unit_id
                if receipt.item!=physical.get(identifier) or custody[identifier]!=receipt.previous_owner_id:
                    raise ValueError('ground pickup changed its actual custody source')
                if receipt.owner_id!=receipt.item.owner_id and (event.declaration is None or event.declaration not in scene.stolen_item_pickups
                        or event.declaration.item_id!=receipt.item.id):
                    raise ValueError('third-party pickup requires its actual scene declaration')
                if event.declaration is not None:
                    declaration=event.declaration
                    actor=declaration.actor_id if declaration.actor_arrival_source is None else declaration.actor_arrival_source.actor(state,require_present=False)
                    if (declaration not in scene.stolen_item_pickups or actor!=receipt.owner_id or declaration.item_id!=receipt.item.id
                            or declaration in used_pickups):
                        raise ValueError('ground pickup changed its declared actor, item or one-use permission')
                    used_pickups.add(declaration)
                replace(receipt)
                custody[identifier]=receipt.owner_id
                continue
            else:
                if receipt is not None:raise ValueError('only a confirmed theft or ground pickup can transfer custody')
                continue
            item=_theft_item(state,attempt.item_id)
            if not event.successful or item is None or item.physical is None:
                if receipt is not None:raise ValueError('only successful physical theft can change its source bank')
                continue
            identifier=item.physical.unit_id
            if (type(receipt) is not PcPhysicalTheftReceipt or receipt.item!=item
                    or (receipt.previous_owner_id,receipt.owner_id)!=(attempt.owner_id,attempt.thief_id)
                    or custody[identifier]!=attempt.owner_id):
                raise ValueError('physical theft receipt detached from actual custody and successful Test')
            replace(receipt)
            if receipt.before.item(identifier).location is not WeaponItemLocation.CARRIED:
                raise ValueError('successful theft requires a carried physical unit')
            custody[identifier]=attempt.thief_id
    bodies=(*state.party,*(row.state for row in state.enemies),
        *(row.snapshot.state for row in (*state.reinforcements,*state.companions,*state.summons,*state.pets)))
    owners={}
    for body in bodies:
        for bank in (body.weapon_inventory,body.tool_inventory):
            if bank is None:continue
            for unit in bank.items:
                if unit.location is WeaponItemLocation.STOLEN:
                    raise ValueError('physical custody cannot retain a STOLEN placeholder')
                if unit.id in owners:
                    raise ValueError('physical custody cannot duplicate a unit')
                owners[unit.id]=body.actor_id
                if unit.initial_actor_id!=body.actor_id and unit.id not in physical:
                    raise ValueError('foreign unit requires actual declared custody')
    if any(owners.get(identifier)!=owner for identifier,owner in custody.items()):
        raise ValueError('physical unit must retain its actual successful custody history')


def has_physical_weapon_theft(source):
    scene=source.battlefield
    return scene is not None and any(row.physical is not None and row.physical.kind is ThievablePhysicalKind.WEAPON
        for row in scene.thievable_items)


def weapon_custody_membership(state,actor,initial):
    """Fold only authenticated membership transfers; equipment owners handle hands."""
    if not has_physical_weapon_theft(state.source):return initial
    expected=initial
    for proof in state.history:
        receipt=physical_theft_proof_receipt(proof)
        if receipt is None or type(receipt.before) is not WeaponInventoryState:continue
        row=(receipt.after if receipt.previous_owner_id==actor else
            receipt.recipient_after if receipt.owner_id==actor else None)
        if row is not None:expected=row
    return expected


def _physical_items(state):
    scene=state.source.battlefield
    return () if scene is None else tuple(bound for item in scene.thievable_items if item.physical is not None
        and (bound:=_bound_item(state,item)) is not None)


def _holder_incapacitated(state,actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.condition_models import Condition
    from towr.domain.injury_models import ProfileInjuryState,MinionStaggerDefeatOutcome,MinionStaggerDefeatCause
    injury=pc_actor_injury(state,actor)
    if type(injury) is ProfileInjuryState:
        if type(injury.defeat_cause) is MinionStaggerDefeatCause and injury.defeat_cause.outcome is MinionStaggerDefeatOutcome.FLED:
            return False
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    protected=any(row.target_id==actor and not row.dead for row in state.morr_protections)
    return (_confirmed_dead(state,actor,injury) or type(injury) is ProfileInjuryState and injury.defeated and not protected
        or injury.conditions.has(Condition.DEFENCELESS))


def expected_stolen_item_drop(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon,_ground,_add_marker
    from towr.domain.pc_tool_models import actor_tool_ground_zone
    for item in _physical_items(state):
        actor=thievable_item_owner(state,item.id)
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        arrival=pc_reinforcement(state,actor)
        if actor==item.owner_id or actor in state.exited_npc_ids or arrival is not None and arrival.departed or not _holder_incapacitated(state,actor):
            continue
        if state.battlefield is not None and actor not in {row.entity_id for row in state.battlefield.spatial.placements}:
            continue
        bank=_physical_bank(state,item,actor)
        unit=bank.item(item.physical.unit_id)
        if unit.location is WeaponItemLocation.DROPPED and type(bank) is WeaponInventoryState:
            from towr.domain.pc_briarroot_weapon_models import briarroot_weapon_on_ground
            if briarroot_weapon_on_ground(state,actor,unit.id) is not None:continue
        elif unit.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):continue
        battlefield=state.battlefield
        ground=None
        net_before=net_after=None
        from towr.domain.weapon_catalog import WeaponKind
        if type(bank) is WeaponInventoryState and unit.kind is WeaponKind.WEIGHTED_NET:
            from towr.domain.pc_weighted_net_models import weighted_net_drop_for_custody
            net_before,net_after,battlefield=weighted_net_drop_for_custody(state,unit.id,actor)
            after=bank.with_item(replace(unit,location=WeaponItemLocation.DEPLOYED,grip=None))
        elif type(bank) is WeaponInventoryState:
            ground=PcBriarrootDroppedWeapon(actor,unit.id,_ground(state,actor))
            battlefield=_add_marker(battlefield,ground)
            after=bank.with_item(replace(unit,location=WeaponItemLocation.DROPPED,grip=None))
        else:
            after=bank.with_item(replace(unit,location=WeaponItemLocation.DROPPED,grip=None,
                dropped_zone_id=actor_tool_ground_zone(state,actor)))
        return PcStolenItemDropProof(item,actor,bank,after,ground,battlefield,net_before,net_after)
    return None


def _stolen_pickup_candidate(state):
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_injury
    from towr.domain.pc_hand_use_models import pc_actor_free_hands
    from towr.domain.pc_briarroot_weapon_models import briarroot_weapon_on_ground,_ground_weapon_close
    from towr.domain.pc_tool_models import actor_tool_zone
    turn=state.round_state.active_turn
    if state.source.battlefield is None or turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    actor=turn.actor_id
    if actor not in pc_combatant_actor_ids(state):return None
    hands=pc_actor_free_hands(state,actor)
    if (not hands
            or any(pc_actor_injury(state,actor).conditions.has(condition) for condition in (Condition.BROKEN,Condition.DEFENCELESS))):
        return None
    from towr.domain.pc_gullet_models import gullet_containment
    from towr.domain.pc_pit_of_despair_models import pit_burial
    if gullet_containment(state,actor) is not None or pit_burial(state,actor) is not None:return None
    used=tuple(proof.declaration for proof in state.history if type(proof) is PcStolenItemPickupProof)
    declared=tuple(row for row in state.source.battlefield.stolen_item_pickups
        if row.round_number==state.round_state.round_number and (row.actor_id==actor or row.actor_arrival_source is not None
            and row.actor_arrival_source.actor(state)==actor) and row not in used)
    items=_physical_items(state)
    candidates=tuple((item,row) for row in declared for item in items if item.id==row.item_id)
    candidates+=tuple((item,None) for item in items if item.owner_id==actor and all(row.item_id!=item.id for row in declared))
    for item,declaration in candidates:
        previous=thievable_item_owner(state,item.id)
        if previous==actor or previous==item.owner_id:continue
        bank=_physical_bank(state,item,previous)
        unit=bank.item(item.physical.unit_id)
        from towr.domain.weapon_catalog import WeaponKind
        net=type(bank) is WeaponInventoryState and unit.kind is WeaponKind.WEIGHTED_NET
        net_before=net_after=None
        ground=None
        if net:
            from towr.domain.pc_weighted_net_models import weighted_net_item,weighted_net_item_close,PcNetLocation
            net_before=weighted_net_item(state,unit.id)
            if (unit.location is not WeaponItemLocation.DEPLOYED or net_before.location is not PcNetLocation.FREE
                    or not weighted_net_item_close(state,actor,unit.id)):continue
            net_after=replace(net_before,owner_id=actor,location=PcNetLocation.CARRIED,ground=None)
        elif unit.location is not WeaponItemLocation.DROPPED:continue
        elif type(bank) is WeaponInventoryState:
            ground=briarroot_weapon_on_ground(state,previous,unit.id)
            if ground is None or not _ground_weapon_close(state,actor,ground):continue
        elif unit.dropped_zone_id!=actor_tool_zone(state,actor):continue
        recipient=_physical_bank(state,item,actor)
        if recipient is None:continue
        after,received=_transferred_banks(item,bank,recipient)
        return PcPhysicalTheftReceipt(item,previous,actor,bank,after,recipient,received),ground,net_before,net_after,declaration
    return None


def stolen_pickup_recover_selected(state):
    from towr.domain.pc_weighted_net_models import _has_close_enemy
    candidate=_stolen_pickup_candidate(state)
    return candidate is not None and _has_close_enemy(state,candidate[0].owner_id)


def expected_stolen_item_pickup(state,*,paid=False):
    from towr.domain.pc_weighted_net_models import _has_close_enemy
    from towr.domain.pc_briarroot_weapon_models import _remove_marker
    from towr.domain.turn_models import CombatActionKind
    candidate=_stolen_pickup_candidate(state)
    if candidate is None:return None
    receipt,ground,net_before,net_after,declaration=candidate
    actor=receipt.owner_id
    turn=state.round_state.active_turn
    close=_has_close_enemy(state,actor)
    if close!=paid:return None
    result=None
    if paid:
        if not turn.action_slots or turn.action_slots[-1].executed or turn.action_slots[-1].closed or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER:
            return None
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.condition_models import Condition
        from towr.domain.magic_models import WizardMagicState
        from towr.domain.recover_models import (RecoverActionExecutionRequest,RecoverMode,RecoverStandardChoice,
            RecoverObjectInteractionFollowUp,RecoverConditionTarget,_expected_recover_execution)
        from towr.rules.recover_resolution import _resolve_standard
        from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
        from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
        identifier=pc_melee_action_id(state,actor)+':stolen-pickup:'+receipt.item.id
        conditions=pc_actor_injury(state,actor).conditions
        def target(condition):return RecoverConditionTarget(actor,conditions,None) if conditions.has(condition) else None
        occupied,valour=recover_enemy_zone_source(state,actor,conditions,True)
        choice=RecoverStandardChoice(WizardMagicState(),staggered_target=target(Condition.STAGGERED),
            prone_target=dwellers_prone_target(state,target(Condition.PRONE)),
            object_interaction=RecoverObjectInteractionFollowUp(identifier+':object',actor,receipt.item.physical.unit_id,True))
        request=RecoverActionExecutionRequest(identifier,state.round_state,actor,conditions,occupied,len(turn.action_slots),
            RecoverMode.STANDARD,choice,valour=valour)
        result=_expected_recover_execution(request,_resolve_standard(choice))
    elif turn.action_slots:return None
    battlefield=state.battlefield if ground is None else _remove_marker(state.battlefield,ground)
    if net_before is not None:
        from towr.domain.pc_weighted_net_models import _remove_marker as remove_net_marker
        battlefield=remove_net_marker(battlefield,net_before)
    return PcStolenItemPickupProof(receipt,result,ground,battlefield,net_before,net_after,declaration)


def project_stolen_item_step(state,proof):
    from towr.domain._pc_projection_common import _same,_inventory_conditions
    from towr.domain.pc_briarroot_weapon_models import _bank,_set_item
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_npc_update,pc_actor_injury
    if type(proof) is PcStolenItemDropProof:
        _same(proof,expected_stolen_item_drop(state),'stolen item drop changed actual incapacitation or ground')
        updates={'battlefield':proof.battlefield}
        _put_physical_bank(state,updates,proof.actor_id,proof.after)
        if proof.ground is not None:
            updates['briarroot_dropped_weapons']=_set_item(_bank(state),proof.ground)
        if proof.net_after is not None:
            from towr.domain.pc_weighted_net_models import _replace_item
            updates['weighted_nets']=_replace_item(state.weighted_nets,proof.net_after)
        if 'reinforcements' in updates:
            from towr.domain.pc_inventory_conditions import reconcile_npc_inventory_burden
            updates['reinforcements']=tuple(replace(row,snapshot=reconcile_npc_inventory_burden(state,row.snapshot,
                weighted_nets=updates.get('weighted_nets'))) if row.source.actor_id==proof.actor_id else row
                for row in updates['reinforcements'])
        return _inventory_conditions(state,updates)
    _same(proof,expected_stolen_item_pickup(state,paid=proof.result is not None),'stolen item pickup changed its actual ground or action')
    updates=apply_physical_theft(state,{},proof.receipt)
    updates['battlefield']=proof.battlefield
    if proof.ground is not None:
        updates['briarroot_dropped_weapons']=tuple(row for row in _bank(state)
            if (row.owner_id,row.weapon_id)!=(proof.ground.owner_id,proof.ground.weapon_id))
    if proof.result is not None:
        updates['round_state']=proof.result.round_state
        actor=proof.actor_id
        from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
        view=MorrPhysicalView(state,updates)
        injury=battlefield_recovered_injury(pc_actor_injury(view,actor),proof.result)
        if actor in state.source.pc_activation_order:
            updates['party']=tuple(replace(row,injury=injury) if row.actor_id==actor else row for row in view.party)
        else:updates.update(pc_actor_npc_update(view,actor,injury=injury))
    return updates


def expected_thieving_blighter_attempt(state):
    scene=state.source.battlefield
    turn=state.round_state.active_turn
    if scene is None or not scene.thieving_blighter_attempts or turn is None or state.pending or state.pending_wound is not None:
        return None
    attempt=next((bound for row in scene.thieving_blighter_attempts if row.round_number==state.round_state.round_number
        and (bound:=_bound_attempt(state,row)) is not None and bound.thief_id==turn.actor_id),None)
    if attempt is None:return None
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_spatial_actor_id
    if attempt.owner_id not in pc_combatant_actor_ids(state):return None
    if not thievable_item_available(state,attempt.item_id,attempt.owner_id):return None
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if battlefield_range(state.battlefield,attempt.thief_id,pc_spatial_actor_id(state,attempt.owner_id)) is not RangedWeaponRange.CLOSE:
        return None
    for wrapped in reversed(state.history):
        proof=pc_melee_proof_event(wrapped)
        if type(proof) is PcThievingBlighterTheftProof and proof.attempt==attempt:
            return None
        if (type(proof) is PcShortSizeHidingProof and proof.actor_id==attempt.thief_id
                and proof.result.round_state.round_number==attempt.round_number):
            if thieving_blighter_source(state,attempt.thief_id) is not None:
                return attempt,proof.id
            return None
    return None


def build_thieving_blighter_theft(state):
    selected=expected_thieving_blighter_attempt(state)
    if selected is None:return None
    attempt,quiet_id=selected
    from towr.domain.pc_scrutiny_models import _social_test,_scrutiny_tie_break
    from towr.domain.pc_aim_source_models import actor_awareness_profile
    identifier=quiet_id+':thieving-blighter:'+attempt.item_id
    thief=_social_test(state,attempt.thief_id,identifier+':dexterity',Skill.DEXTERITY,attempt.owner_id,
        sight_required=False)
    owner=_social_test(state,attempt.owner_id,identifier+':awareness',Skill.AWARENESS,attempt.thief_id,
        profile_override=actor_awareness_profile(state,attempt.owner_id))
    from towr.domain.pc_prebattle_people_models import streetwise_awareness_test
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    owner=prepare_luckstone_test(state,attempt.owner_id,streetwise_awareness_test(state,attempt.owner_id,owner))
    return OpposedTestRequest(identifier,thief,owner,_scrutiny_tie_break(state,attempt.thief_id,attempt.owner_id,
        initiator_skill=Skill.DEXTERITY,opponent_skill=Skill.AWARENESS))


def complete_thieving_blighter_theft(state,opposed_result,owner_decline=None,owner_glorious=None):
    selected=expected_thieving_blighter_attempt(state)
    if selected is None:raise ValueError('theft requires actual paid Move Quietly')
    attempt,quiet=selected
    receipt=physical_theft_receipt(state,attempt.item_id,attempt.owner_id,attempt.thief_id) if opposed_result.winner is OpposedSide.INITIATOR else None
    return PcThievingBlighterTheftProof(attempt,quiet,build_thieving_blighter_theft(state),opposed_result,
        owner_decline,owner_glorious,receipt)


def project_thieving_blighter_theft(state,proof,finish):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_melee_result_models import _test_result,pc_after_test
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    from towr.domain.pc_npc_champion_models import npc_champion_after_test
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.injury_models import CharacterInjuryState
    from towr.rules.opposed_test import complete_opposed_test
    expected=complete_thieving_blighter_theft(state,proof.result,proof.owner_decline,proof.owner_glorious)
    _same(proof,expected,'Thieving Blighter changed actual Move Quietly, declared custody or Tests')
    _test_result(proof.request.initiator,proof.result.initiator)
    other=proof.attempt.owner_id
    updates={}
    if other in state.source.pc_activation_order:
        effective,fate=validate_pc_test_fate(state,other,Skill.AWARENESS,proof.request.opponent,
            proof.result.opponent,proof.owner_decline,proof.owner_glorious)
        updates['party']=tuple(replace(row,fate=fate,injury=pc_after_test(state,other,row.injury))
            if row.actor_id==other else row for row in state.party)
    else:
        if proof.owner_decline is not None or proof.owner_glorious is not None:
            raise ValueError('NPC theft opposition has no Fate')
        effective=proof.request.opponent
        _test_result(effective,proof.result.opponent)
        injury=pc_actor_injury(state,other)
        if type(injury) is CharacterInjuryState:
            updates.update(pc_actor_npc_update(state,other,injury=npc_champion_after_test(state,other,injury)))
    injury=pc_actor_injury(state,proof.actor_id)
    if type(injury) is CharacterInjuryState:
        view=MorrPhysicalView(state,updates)
        updates.update(pc_actor_npc_update(view,proof.actor_id,injury=npc_champion_after_test(state,proof.actor_id,injury)))
    _same(proof.result,complete_opposed_test(replace(proof.request,opponent=effective),
        proof.result.initiator,proof.result.opponent),'Theft result changed its actual opposed outcome')
    return finish(**apply_physical_theft(state,updates,proof.physical_receipt))

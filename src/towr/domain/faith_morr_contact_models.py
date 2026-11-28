"""C36: actual two-hand contact for Stay Morr's Hand, PG1.4 VII145.

Current consciousness/contact facts retain explicit source IDs. Neither
Defenceless nor proximity alone proves them. The native owner binds snapshots
to its real prefix and pays any injured-hand consequences; this component
does not drop equipment, move a creature, heal, or witness a paid Prayer.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.pc_battlefield_models import PcBattlefieldState,battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection
from towr.domain.tool_inventory_models import ToolInventoryState,validate_tool_equipment_hands
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponInventoryState,WeaponItemLocation


MORR_CONTACT_RULE_ID='RULE-FAITH-003:stay-morrs-hand-contact'
_BOTH=(WeaponGrip.LEFT,WeaponGrip.RIGHT)


class MorrContactBreakReason(str,Enum):
    NOT_CONSCIOUS='not_conscious'
    NO_CONFIRMED_CONTACT='no_confirmed_contact'
    OUT_OF_CLOSE='out_of_close'
    NOT_TWO_USABLE_HANDS='not_two_usable_hands'
    HANDS_OCCUPIED='hands_occupied'


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


def _faith(ledger):
    if type(ledger) is not FaithObservanceLedger:
        raise TypeError('Morr contact requires its exact current Faith ledger')
    if replace(ledger)!=ledger:
        raise ValueError('Morr contact Faith source differs from its canonical receipt prefix')
    if PrayerId.STAY_MORRS_HAND not in ledger.miracles.access.prayers:
        raise ValueError('Morr contact requires actual access to Stay Morr\'s Hand')


def _battlefield(state):
    if type(state) is not PcBattlefieldState or type(state.spatial) is not SpatialBattleState:
        raise TypeError('Morr contact requires the complete actual battlefield')
    spatial=state.spatial
    if type(spatial.graph) is not ZoneGraph:
        raise TypeError('Morr contact retains the actual typed Zone graph')
    if type(spatial.graph.zone_ids) is not tuple or type(spatial.graph.connections) is not tuple:
        raise TypeError('Morr contact Zone graph must remain immutable')
    for connection in spatial.graph.connections:
        if type(connection) is not ZoneConnection:raise TypeError('Morr contact retains typed Zone connections')
        replace(connection)
    if replace(spatial.graph)!=spatial.graph:raise ValueError('Morr contact graph is not canonical')
    if type(spatial.placements) is not tuple:
        raise TypeError('Morr contact requires immutable current placements')
    for row in spatial.placements:
        if type(row) is not SpatialEntityPlacement:raise TypeError('Morr contact retains typed placements')
        replace(row)
    if replace(spatial)!=spatial or replace(state)!=state:
        raise ValueError('Morr contact battlefield differs from its canonical source')


@dataclass(frozen=True,slots=True)
class MorrContactSnapshot:
    observation_id:str
    actor_id:str
    target_id:str
    battlefield:PcBattlefieldState
    inventory:WeaponInventoryState
    tools:ToolInventoryState
    usable_hands:tuple[WeaponGrip,...]
    caster_conscious:bool
    consciousness_source_id:str
    touching_confirmed:bool
    contact_source_id:str
    observance:FaithObservanceLedger
    valid_contact:bool=field(init=False)
    protection_active:bool=field(init=False)
    break_reasons:tuple[MorrContactBreakReason,...]=field(init=False)

    def __post_init__(self):
        for name in ('observation_id','actor_id','target_id','consciousness_source_id','contact_source_id'):
            _id(getattr(self,name),'Morr '+name)
        if type(self.caster_conscious) is not bool or type(self.touching_confirmed) is not bool:
            raise TypeError('Morr consciousness/contact require exact current boolean facts')
        _faith(self.observance)
        if self.actor_id!=self.observance.source.actor_id:
            raise ValueError('Morr contact cannot borrow another actor\'s Faith')
        _battlefield(self.battlefield)
        self.battlefield.spatial.placement_for(self.actor_id)
        self.battlefield.spatial.placement_for(self.target_id)
        if type(self.inventory) is not WeaponInventoryState or type(self.tools) is not ToolInventoryState:
            raise TypeError('Morr contact requires actual weapon/Shield and tool inventories')
        if replace(self.inventory)!=self.inventory or replace(self.tools)!=self.tools:
            raise ValueError('Morr contact equipment changed its canonical source')
        validate_tool_equipment_hands(self.tools,self.inventory)
        if type(self.usable_hands) is not tuple or any(type(hand) is not WeaponGrip for hand in self.usable_hands):
            raise TypeError('Morr contact requires an exact immutable tuple of actual usable hands')
        if WeaponGrip.BOTH in self.usable_hands or len(set(self.usable_hands))!=len(self.usable_hands):
            raise ValueError('usable hands are distinct Left/Right hands, not an item grip')
        occupied=set(self.tools.occupied_hands)
        if self.inventory.shield_hand is not None:occupied.add(self.inventory.shield_hand)
        for item in self.inventory.items:
            if item.location is WeaponItemLocation.HELD:
                occupied.update(_BOTH if item.grip is WeaponGrip.BOTH else (item.grip,))
        reasons=[]
        if not self.caster_conscious:reasons.append(MorrContactBreakReason.NOT_CONSCIOUS)
        if not self.touching_confirmed:reasons.append(MorrContactBreakReason.NO_CONFIRMED_CONTACT)
        if battlefield_range(self.battlefield,self.actor_id,self.target_id) is not RangedWeaponRange.CLOSE:
            reasons.append(MorrContactBreakReason.OUT_OF_CLOSE)
        if set(self.usable_hands)!=set(_BOTH):reasons.append(MorrContactBreakReason.NOT_TWO_USABLE_HANDS)
        if occupied:reasons.append(MorrContactBreakReason.HANDS_OCCUPIED)
        object.__setattr__(self,'break_reasons',tuple(reasons))
        object.__setattr__(self,'valid_contact',not reasons)
        object.__setattr__(self,'protection_active',not reasons and self.observance.benefits_active)

    @property
    def battle_id(self):return self.observance.source.battle_id


def _snapshot(snapshot):
    if type(snapshot) is not MorrContactSnapshot:
        raise TypeError('Morr continuation requires its exact contact snapshot')
    if replace(snapshot)!=snapshot:
        raise ValueError('cached Morr contact differs from its actual facts')


@dataclass(frozen=True,slots=True)
class MorrContactLedger:
    activation:PrayerInstance
    initial:MorrContactSnapshot
    observations:tuple[MorrContactSnapshot,...]=()
    physically_broken:bool=field(init=False)
    active:bool=field(init=False)
    break_observation_id:str|None=field(init=False)

    def __post_init__(self):
        if type(self.activation) is not PrayerInstance or self.activation.prayer_id is not PrayerId.STAY_MORRS_HAND:
            raise TypeError('Morr contact requires its actual typed Prayer activation')
        if replace(self.activation)!=self.activation:raise ValueError('Morr activation changed its source')
        _snapshot(self.initial)
        if (self.activation.actor_id!=self.initial.actor_id
                or self.activation.target_ids!=(self.initial.target_id,)
                or self.activation.battle_id!=self.initial.battle_id
                or self.activation.source!=self.initial.observance.miracles.access
                or self.activation.activation_round!=self.initial.battlefield.spatial.round_number):
            raise ValueError('Morr initial contact differs from its actual activation source')
        if not self.initial.protection_active:
            raise ValueError('Morr protection must begin with lawful contact and active Faith')
        if type(self.observations) is not tuple:
            raise TypeError('Morr contact history remains an immutable source-ordered tuple')
        previous=self.initial
        seen={self.initial.observation_id}
        broken=None
        for current in self.observations:
            _snapshot(current)
            if (current.actor_id!=self.initial.actor_id or current.target_id!=self.initial.target_id
                    or current.observance.source!=self.initial.observance.source):
                raise ValueError('Morr continuation cannot change its actor, target, battle or initial Faith source')
            if current.observation_id in seen:raise ValueError('Morr contact observation cannot be replayed')
            seen.add(current.observation_id)
            old=previous.observance.entries
            if (current.observance.entries[:len(old)]!=old
                    or current.battlefield.spatial.round_number<previous.battlefield.spatial.round_number):
                raise ValueError('Morr continuation cannot rewind Faith history or the combat round')
            if broken is None and not current.valid_contact:broken=current.observation_id
            previous=current
        object.__setattr__(self,'physically_broken',broken is not None)
        object.__setattr__(self,'break_observation_id',broken)
        object.__setattr__(self,'active',broken is None and previous.protection_active)

    @property
    def latest(self):return self.observations[-1] if self.observations else self.initial


def observe_morr_contact(ledger:MorrContactLedger,snapshot:MorrContactSnapshot)->MorrContactLedger:
    if type(ledger) is not MorrContactLedger:raise TypeError('Morr contact update requires its actual ledger')
    if replace(ledger)!=ledger:raise ValueError('cached Morr ledger differs from its actual history')
    return replace(ledger,observations=(*ledger.observations,snapshot))

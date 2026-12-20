"""GM binding of an initial spell to one real actor-owned physical weapon."""
from dataclasses import dataclass,replace

from towr.domain.bound_spell_object_models import (
    BoundSpellObjectDestructionMethod,BoundSpellObjectDestructionPermission,
    BoundSpellWeaponObjectSource,
)
from towr.domain.ongoing_spell_models import BoundSpellObjectReference
from towr.domain.weapon_inventory_models import WeaponInventoryState


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('bound weapon seed requires exact nonempty identifiers')


@dataclass(frozen=True,slots=True)
class PcBoundWeaponSeed:
    owner_actor_id:str
    source_item_id:str
    unit_index:int
    gm_confirmation_id:str
    method:BoundSpellObjectDestructionMethod
    required_successes:int|None
    hands_required:int
    obstacle_confirmation_id:str|None=None

    def __post_init__(self):
        for value in (self.owner_actor_id,self.source_item_id,self.gm_confirmation_id):
            _identifier(value)
        if type(self.unit_index) is not int or self.unit_index<0:
            raise ValueError('bound weapon unit index must be an exact nonnegative integer')
        if type(self.method) is not BoundSpellObjectDestructionMethod:
            raise TypeError('bound weapon requires the actual GM destruction method')
        if self.method is BoundSpellObjectDestructionMethod.OBVIOUS:
            if self.required_successes is not None:
                raise ValueError('obvious destruction has no invented success target')
        elif type(self.required_successes) is not int or self.required_successes<1:
            raise ValueError('Brawn destruction requires an exact positive GM success target')
        if self.obstacle_confirmation_id is not None:
            _identifier(self.obstacle_confirmation_id)
            if self.method is BoundSpellObjectDestructionMethod.OBVIOUS:
                raise ValueError('inanimate obstacle confirmation belongs to an actual Brawn check')
        if type(self.hands_required) is not int or not 0<=self.hands_required<=2:
            raise ValueError('bound weapon destruction requires the explicit GM hand count from zero to two')

    def bind(self,scenario,instance_id)->BoundSpellObjectDestructionPermission:
        """Resolve stock identity once against the actual initial physical bank.

        The runtime owner later binds this same origin to current custody and
        mutable resources. The seed never constructs a replacement weapon.
        """
        replace(self)
        _identifier(instance_id)
        from towr.domain.pc_melee_models import PcMeleeScenario
        if type(scenario) is not PcMeleeScenario:
            raise TypeError('bound weapon seed requires its actual typed initial scenario')
        actor=self.owner_actor_id
        if actor in scenario.pc_activation_order:
            from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
            participant=scenario.participant(actor)
            inventory=initial_pc_weapon_inventory(participant)
            brawn=participant.pc.brawn
        elif actor in scenario.npc_activation_order:
            from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
            inventory=next(row.state.weapon_inventory for row in initial_pc_npc_weapon_inventories(scenario)
                if row.state.actor_id==actor)
            components=scenario.enemy(actor).definition.generated_components
            brawn=None if components is None else components.brawn
        else:
            raise ValueError('bound weapon owner must belong to the actual initial roster')
        if type(inventory) is not WeaponInventoryState:
            raise ValueError('bound weapon owner has no real initial physical weapon inventory')
        if self.method is not BoundSpellObjectDestructionMethod.OBVIOUS and brawn is None:
            raise ValueError('bound weapon destruction requires the owner\'s actual Brawn rating')
        replace(inventory)
        unit=next((unit for unit in inventory.items
            if unit.source_item_id==self.source_item_id and unit.unit_index==self.unit_index),None)
        if unit is None:
            raise ValueError('bound weapon seed names an absent initial physical unit')
        physical_id='bound-physical:'+str(len(unit.id))+':'+unit.id
        physical=BoundSpellWeaponObjectSource(physical_id,BoundSpellObjectReference(unit.id,physical_id),actor,unit)
        return BoundSpellObjectDestructionPermission(instance_id+':bound-destruction',physical,
            self.gm_confirmation_id,self.method,self.required_successes)

"""C39 physical loss changes Carrying, without healing a mortal cause."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,WoundConditionEffect,WoundEffectDuration
from towr.domain.weapon_inventory_models import (
    WeaponInventoryState,WeaponItemLocation,WeaponGrip,carrying_burden_rule_ids,
)
from towr.domain.carrying_condition_models import carrying_conditions_after_change
from towr.domain.faith_morr_recover_models import _readmit_children

if TYPE_CHECKING:
    from towr.domain.faith_morr_death_models import MorrTerminalWoundApplication


@dataclass(frozen=True,slots=True)
class MorrTerminalCarrying:
    target_id:str
    previous_state:CharacterInjuryState
    terminal_wounds:tuple[MorrTerminalWoundApplication,...]
    previous_inventory:WeaponInventoryState
    inventory:WeaponInventoryState
    strength:int
    independent_conditions:frozenset[Condition]=frozenset()
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury,MorrTerminalWoundApplication
        if type(self.target_id) is not str or not self.target_id.strip():
            raise TypeError('terminal Carrying requires its actual target identifier')
        if type(self.previous_state) is not CharacterInjuryState:
            raise TypeError('terminal Carrying requires the actual Character body')
        _injury(self.previous_state)
        if type(self.strength) is not int or self.strength<1:
            raise TypeError('terminal Carrying requires actual positive Strength')
        if (type(self.independent_conditions) is not frozenset
                or any(type(value) is not Condition or value is not Condition.BURDENED
                    for value in self.independent_conditions)):
            raise TypeError('terminal Carrying retains its exact independent Burdened source fact')
        if type(self.terminal_wounds) is not tuple or not self.terminal_wounds:
            raise TypeError('terminal Carrying requires its actual immutable terminal application bank')
        sequences=set()
        for application in self.terminal_wounds:
            if type(application) is not MorrTerminalWoundApplication:
                raise TypeError('terminal Carrying retains actual complete Wound applications')
            _readmit_children(application)
            sequence=application.wound_sequence
            if (application.facts.target_id!=self.target_id or application.source.target_id!=self.target_id
                    or sequence in sequences or not 1<=sequence<=len(self.previous_state.wounds)
                    or not application.facts.matches_wound(self.previous_state.wounds[sequence-1])):
                raise ValueError('terminal Carrying lost its actual target or Wound source')
            sequences.add(sequence)
        for inventory in (self.previous_inventory,self.inventory):
            if type(inventory) is not WeaponInventoryState:
                raise TypeError('terminal Carrying retains exact complete physical inventories')
            _readmit_children(inventory)
        usable=tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT)
            if all(hand in application.current_facts.usable_hands for application in self.terminal_wounds))
        def lost(item):
            hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT) if item.grip is WeaponGrip.BOTH else (item.grip,)
            return item.location is WeaponItemLocation.HELD and any(hand not in usable for hand in hands)
        expected=replace(self.previous_inventory,items=tuple(
            replace(item,location=WeaponItemLocation.DROPPED,grip=None) if lost(item) else item
            for item in self.previous_inventory.items),shield_hand=(self.previous_inventory.shield_hand
                if self.previous_inventory.shield_hand in usable else None))
        if self.inventory!=expected or self.inventory==self.previous_inventory:
            raise ValueError('terminal Carrying requires precisely the actual C39 physical losses')
        # Structural equality alone cannot accept int/enum/bool substitutions.
        from dataclasses import fields,is_dataclass
        def same_types(actual,canonical):
            if type(actual) is not type(canonical):
                raise TypeError('terminal Carrying changed a physical source value type')
            if is_dataclass(canonical):
                for item in fields(canonical):same_types(getattr(actual,item.name),getattr(canonical,item.name))
            elif type(canonical) is tuple:
                for left,right in zip(actual,canonical):same_types(left,right)
        same_types(self.inventory,expected)
        wound_burden=any(type(effect) is WoundConditionEffect and effect.condition is Condition.BURDENED
            and effect.duration in (WoundEffectDuration.UNTIL_TREATED,WoundEffectDuration.UNTIL_HEALED,
                WoundEffectDuration.PERMANENT) for effect in self.previous_state.active_wound_effects)
        conditions=carrying_conditions_after_change(self.previous_state.conditions,
            previously_overloaded=bool(carrying_burden_rule_ids(self.previous_inventory,self.strength)),
            overloaded=bool(carrying_burden_rule_ids(self.inventory,self.strength)),
            independent_burdened=wound_burden or Condition.BURDENED in self.independent_conditions)
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))

    @property
    def source_id(self):return self.terminal_wounds[-1].source.source_id+':terminal-carrying'

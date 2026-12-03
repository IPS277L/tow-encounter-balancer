"""One real Bookrest handoff, reusable by combat and later ritual evidence."""
from dataclasses import dataclass,field,replace

from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_battle_source_models import FamiliarBattleSource
from towr.domain.familiar_models import FamiliarAccess,FamiliarPresence,_id,validate_familiar_facts
from towr.domain.talent_catalog import FamiliarEffect
from towr.domain.tool_inventory_models import ToolInventoryTransition,ToolInventoryTransitionKind,ToolKind
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.domain.wound_expiry_models import _readmit_children


def _holding(inventory,owner,familiar):
    held=tuple(item for item in inventory.items if item.location is WeaponItemLocation.FAMILIAR_HELD)
    if any(item.initial_actor_id!=owner or item.familiar_holder_id!=familiar
            or item.kind is not ToolKind.GRIMOIRE for item in held) or len(held)>1:
        raise ValueError('Bookrest bank retains one actual owner grimoire and its exact Familiar holder')
    return None if not held else held[0].source_item_id


@dataclass(frozen=True,slots=True)
class FamiliarBookHandoffRequest:
    id:str
    owner_id:str
    access:FamiliarAccess
    previous:FamiliarBattleSource
    transition:ToolInventoryTransition

    def __post_init__(self):
        _id(self.id,'actual book handoff');_id(self.owner_id,'book handoff owner')
        for value,kind in ((self.access,FamiliarAccess),(self.previous,FamiliarBattleSource),
                (self.transition,ToolInventoryTransition)):
            if type(value) is not kind:raise TypeError('Bookrest handoff retains exact acquisition, scene and physical transition')
            _readmit_children(value)
        validate_familiar_facts(self.access,self.previous.facts)
        facts=self.previous.facts;transition=self.transition
        if (not facts.alive or facts.presence is FamiliarPresence.HIDDEN
                or FamiliarEffect.BOOKREST not in self.access.effects):
            raise ValueError('book handoff requires its actual live present Bookrest')
        if not self.previous.grimoire_transfer_reachable_confirmed:
            raise ValueError('book handoff requires explicit actual reach')
        if transition.kind not in (ToolInventoryTransitionKind.GIVE_FAMILIAR,ToolInventoryTransitionKind.TAKE_FAMILIAR):
            raise ValueError('Bookrest handoff retains a real give or take, not a free item or loss')
        item=transition.before.item(transition.item_id)
        if (transition.actor_id!=self.owner_id or item.initial_actor_id!=self.owner_id
                or item.kind is not ToolKind.GRIMOIRE or transition.familiar_holder_id!=facts.id):
            raise ValueError('book handoff changed its actual owner, physical source or Familiar holder')
        before=_holding(transition.before,self.owner_id,facts.id)
        after=_holding(transition.after,self.owner_id,facts.id)
        if before!=facts.holding_grimoire_id:
            raise ValueError('book handoff changed the actual preceding held grimoire')
        expected=item.source_item_id if transition.kind is ToolInventoryTransitionKind.GIVE_FAMILIAR else None
        if after!=expected:
            raise ValueError('book handoff did not preserve its actual single physical grimoire')


@dataclass(frozen=True,slots=True)
class FamiliarBookHandoffResult:
    source:FamiliarBookHandoffRequest
    state:FamiliarBattleSource=field(init=False)

    def __post_init__(self):
        if type(self.source) is not FamiliarBookHandoffRequest or not _same(self.source,replace(self.source)):
            raise TypeError('book handoff result retains its exact complete actual request')
        source=self.source
        holding=_holding(source.transition.after,source.owner_id,source.previous.facts.id)
        object.__setattr__(self,'state',replace(source.previous,
            facts=replace(source.previous.facts,holding_grimoire_id=holding)))

    @property
    def id(self):return self.source.id
    @property
    def owner_id(self):return self.source.owner_id
    @property
    def previous(self):return self.source.previous.facts

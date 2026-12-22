"""One confirmed artisan purchase upgrades the next actual Test using its item (GM1.1 VII96)."""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.test_models import ProfessionalPrideUse,PROFESSIONAL_PRIDE_RULE_ID,TestResult
from towr.domain.weapon_inventory_models import WeaponItemLocation


@dataclass(frozen=True,slots=True)
class PcProfessionalPridePurchase:
    id: str
    buyer_id: str
    artisan_id: str
    item_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.id,self.buyer_id,self.artisan_id,self.item_id,self.gm_confirmation_id)) or self.buyer_id==self.artisan_id:
            raise ValueError('Professional Pride requires its confirmed direct creator sale, extra Coin and actual item')


def _original_items(source,actor):
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    from towr.domain.tool_inventory_models import initial_tool_inventory
    if actor in source.pc_activation_order:
        row=source.participant(actor)
        weapons=initial_pc_weapon_inventory(row)
        tools=initial_tool_inventory(actor,row.pc.tools)
    else:
        row=source.npc(actor)
        weapons=row.state.weapon_inventory
        if weapons is None and row.definition.generated_components is not None:
            from towr.domain.generated_npc_models import generated_initial_weapon_inventory
            weapons=generated_initial_weapon_inventory(row.definition.generated_components,actor)
        tools=row.state.tool_inventory
    return (*(() if weapons is None else weapons.items),*tools.items)


def validate_professional_pride(source):
    scene=source.battlefield
    if scene is None:return
    rows=scene.professional_pride_purchases
    if type(rows) is not tuple or any(type(row) is not PcProfessionalPridePurchase for row in rows):
        raise TypeError('Professional Pride purchases require exact immutable confirmed facts')
    if len({row.id for row in rows})!=len(rows) or len({(row.buyer_id,row.item_id) for row in rows})!=len(rows):
        raise ValueError('one confirmed purchase per physical trapping, with distinct source IDs')
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.weapon_inventory_models import WeaponUnitState
    from towr.domain.tool_inventory_models import ToolItemState,ToolKind
    for row in rows:
        replace(row)
        if not getattr(npc_support_source(source.npc(row.artisan_id).definition),'professional_pride',False):
            raise ValueError('Professional Pride requires actual confirmed Artisan creator')
        item=next((item for item in _original_items(source,row.buyer_id) if item.id==row.item_id),None)
        if (type(item) not in (WeaponUnitState,ToolItemState) or type(item) is ToolItemState and item.kind not in
                (ToolKind.PHYSICKERS_KIT,ToolKind.MUSICIANS_GEAR,ToolKind.GRIMOIRE,ToolKind.GROOMING_KIT)):
            raise ValueError('Professional Pride requires actual owned weapon or supported tool identity')


def _spent(state,rule_id):
    from towr.domain.pc_luckstone_models import _evidence
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    for entry in state.history:
        proof=pc_melee_proof_event(entry)
        for row in _evidence(proof):
            if type(row) is TestResult and rule_id in row.trace.applied_rule_ids:return True
    return False


def professional_pride_test(state,actor,test,item_ids):
    """The caller supplies actual Test-specific item use, never arbitrary held gear."""
    scene=state.source.battlefield
    if scene is None or not scene.professional_pride_purchases or not item_ids:return test
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_tool_models import actor_tools
    from towr.domain.pc_medical_models import effective_medical_injury
    available=tuple(row for row in scene.professional_pride_purchases if row.buyer_id==actor and row.item_id in item_ids)
    if not available:return test
    inventory=pc_actor_inventory(state,actor)
    items={row.id:row for row in (*(() if inventory is None else inventory.items),*actor_tools(state,actor).items)}
    drained=effective_medical_injury(state,actor).conditions.has(Condition.DRAINED)
    uses=tuple(ProfessionalPrideUse(row.id,row.item_id,not drained) for row in available
        if row.item_id in items and items[row.item_id].location in (
            WeaponItemLocation.HELD,WeaponItemLocation.CARRIED,WeaponItemLocation.FAMILIAR_HELD)
        and not _spent(state,PROFESSIONAL_PRIDE_RULE_ID+':'+row.id))
    considered={row.id for row in available}
    retained=tuple(row for row in test.professional_pride if row.purchase_id not in considered)
    combined=(*retained,*uses)
    return replace(test,professional_pride=combined) if combined!=test.professional_pride else test


def weapon_pride_test(state,actor,test,use):
    return test if use is None else professional_pride_test(state,actor,test,use.item_ids)

"""C39 involuntary physical losses from accepted C38 terminal anatomy.

This projection neither invents a combat frame nor performs a hand action.
The mortality owner applies its member/state changes atomically and binds
the returned physical receipts to the actual causal journal transition.
"""
from dataclasses import dataclass,replace

from towr.domain.pc_terminal_body_models import validate_terminal_body,terminal_body_hands
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
from towr.domain.tool_inventory_models import ToolInventoryTransition,drop_tool
from towr.domain.pc_briarroot_weapon_models import (
    PcBriarrootDroppedWeapon,_bank,_ground,_set_item,_add_marker,
)
from towr.domain.pc_shield_models import (
    PcShieldState,PcShieldLocation,PcShieldGroundPosition,
    _shield_ground,_shield_actors,_add_shield_marker,
)


@dataclass(frozen=True,slots=True)
class PcTerminalEquipmentProjection:
    member_updates:dict
    state_updates:dict
    tool_drops:tuple[ToolInventoryTransition,...]=()
    weapon_drops:tuple[PcBriarrootDroppedWeapon,...]=()


def _hands(grip):
    if grip is None:return ()
    return ((WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH else (grip,))


def project_terminal_equipment(state,member)->PcTerminalEquipmentProjection:
    """Drop only items actually held by hands made unusable by terminal facts.

    ``member`` contains the new accepted body. ``state`` provides the real
    position and existing ground bank before that same atomic transition.
    Reapplying the projection after its updates produces no further receipts.
    """
    from towr.domain.pc_melee_result_models import PcMeleeParticipantState
    from towr.domain.pc_tool_models import actor_tool_ground_zone
    if type(member) is not PcMeleeParticipantState:
        raise TypeError('terminal equipment requires its actual typed PC body')
    validate_terminal_body(member)
    if not member.terminal_body:
        return PcTerminalEquipmentProjection({},{})
    if member.actor_id not in state.source.pc_activation_order:
        raise ValueError('terminal equipment cannot borrow a foreign source actor')
    usable={WeaponGrip(hand.value) for hand in terminal_body_hands(member)}
    unusable={WeaponGrip.LEFT,WeaponGrip.RIGHT}-usable
    if not unusable:
        return PcTerminalEquipmentProjection({},{})
    member_updates={};state_updates={}
    inventory=member.weapon_inventory
    bank=_bank(state);battlefield=state.battlefield
    dropped=[]
    for item in inventory.items:
        if item.location is not WeaponItemLocation.HELD or not unusable.intersection(_hands(item.grip)):
            continue
        previous=next((row for row in bank if (row.owner_id,row.weapon_id)==(member.actor_id,item.id)),None)
        if previous is not None and previous.ground is not None:
            raise ValueError('a held terminal-loss weapon cannot already occupy the ground')
        inventory=inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
        ground_item=PcBriarrootDroppedWeapon(member.actor_id,item.id,_ground(state,member.actor_id))
        bank=_set_item(bank,ground_item)
        battlefield=_add_marker(battlefield,ground_item)
        dropped.append(ground_item)
    shield=member.shield
    if shield is not None and shield.location is not PcShieldLocation.DROPPED and WeaponGrip(shield.hand.value) in unusable:
        ground=(_shield_ground(state,member.actor_id) if state.battlefield is not None else
            PcShieldGroundPosition(state.source.facts.zone_id,_shield_actors(state)))
        shield=PcShieldState(PcShieldLocation.DROPPED,None,ground=ground)
        inventory=replace(inventory,shield_hand=None)
        battlefield=_add_shield_marker(battlefield,member.actor_id,shield)
        member_updates['shield']=shield
    tools=member.tool_inventory;tool_drops=[]
    for item in tools.items:
        if item.location is WeaponItemLocation.HELD and unusable.intersection(item.occupied_hands):
            receipt=drop_tool(member.actor_id,tools,item.id,
                actor_zone_id=actor_tool_ground_zone(state,member.actor_id))
            tool_drops.append(receipt)
            tools=receipt.after
    if inventory!=member.weapon_inventory:member_updates['weapon_inventory']=inventory
    if tools!=member.tool_inventory:member_updates['tool_inventory']=tools
    if bank!=state.briarroot_dropped_weapons:state_updates['briarroot_dropped_weapons']=bank
    if battlefield!=state.battlefield:state_updates['battlefield']=battlefield
    return PcTerminalEquipmentProjection(member_updates,state_updates,tuple(tool_drops),tuple(dropped))


def native_terminal_equipment_changes(state):
    """Replay C39 receipts at their actual bound Wound-completion indices.

    Physical validators consume these same canonical receipts in history
    order. No late combat frame, extra action or alias loss proof is created.
    Complete before-frame admission belongs to the native Faith journal.
    """
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.faith_morr_death_models import MorrCharacterWound,append_morr_mortality
    changes={}
    for record in state.faith_combat_steps:
        proof=record.proof
        if type(proof) is not PcWoundCompletionProof or not proof.completion.state.dead:
            continue
        before=record.source
        protection=before.morr_protections[0]
        after=append_morr_mortality(protection,MorrCharacterWound(proof.completion))
        if after.terminal_wounds==protection.terminal_wounds:
            continue
        actor=after.target_id
        member=replace(before.participant(actor),injury=after.state,terminal_body=after.terminal_wounds)
        changes[record.after_step_count]=(actor,project_terminal_equipment(before,member))
    return changes

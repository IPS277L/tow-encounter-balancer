"""C39 physical item losses from an explicitly returned Profile body.

A Profile counter is not a Character anatomy record. Only source-owned
finite weapon, Shield and tool items can be dropped; no hand, item or
cartridge is inferred from a numeric attack profile.
"""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_terminal_equipment_models import PcTerminalEquipmentProjection
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,carrying_burden_rule_ids


def _hands(grip):
    return (WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH else (() if grip is None else (grip,))


def _independent_burden(view,target):
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_briarroot_models import external_briarroot_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    from towr.domain.pc_weighted_net_models import weighted_net_condition_sources
    return (bool(weighted_net_condition_sources(view,target))
        or Condition.BURDENED in (external_armour_conditions(view,target)
            |external_magic_conditions(view,target)|external_briarroot_conditions(view,target)
            |pc_prayer_ongoing_conditions(view,target)|pc_ailment_conditions(view,target)))


def _project_profile_equipment(view,target,injury,usable):
    """Project one already-admitted Profile/function pair using actual items."""
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update
    from towr.domain.pc_npc_weapon_inventory import npc_inventory_attack_ids
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    from towr.domain.pc_briarroot_weapon_models import (
        PcBriarrootDroppedWeapon,_bank,_ground,_set_item,_add_marker,
    )
    from towr.domain.pc_npc_shield_models import NpcShieldLocation,_drop_position,_add_marker as shield_marker
    from towr.domain.pc_tool_models import actor_tool_ground_zone
    from towr.domain.tool_inventory_models import drop_tool
    from towr.domain.carrying_condition_models import carrying_conditions_after_change
    before=pc_actor_npc_snapshot(view,target)
    inventory=before.state.weapon_inventory
    old_inventory=inventory
    unusable={WeaponGrip.LEFT,WeaponGrip.RIGHT}-set(usable)
    updates={};bank=_bank(view);battlefield=view.battlefield;weapons=[]
    if inventory is not None:
        for item in inventory.items:
            if item.location is not WeaponItemLocation.HELD or not unusable.intersection(_hands(item.grip)):continue
            previous=next((row for row in bank if (row.owner_id,row.weapon_id)==(target,item.id)),None)
            if previous is not None and previous.ground is not None:
                raise ValueError('a held returned weapon cannot already occupy the ground')
            inventory=inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
            ground=PcBriarrootDroppedWeapon(target,item.id,_ground(view,target),before.state.available_attack_ids)
            bank=_set_item(bank,ground)
            battlefield=_add_marker(battlefield,ground)
            weapons.append(ground)
        if inventory.shield_hand in unusable:
            shield=next((row for row in view.npc_shields if row.actor_id==target),None)
            if shield is None or shield.location is not NpcShieldLocation.HELD:
                raise ValueError('returned Profile Shield loss requires its actual held source-owned item')
            dropped=replace(shield,location=NpcShieldLocation.DROPPED,ground=_drop_position(view,target))
            updates['npc_shields']=tuple(dropped if row.actor_id==target else row for row in view.npc_shields)
            battlefield=shield_marker(battlefield,dropped)
            inventory=replace(inventory,shield_hand=None)
    tools=before.state.tool_inventory;tool_drops=[]
    for tool in tools.items:
        if tool.location is WeaponItemLocation.HELD and unusable.intersection(tool.occupied_hands):
            receipt=drop_tool(target,tools,tool.id,actor_zone_id=actor_tool_ground_zone(view,target))
            tool_drops.append(receipt);tools=receipt.after
    if inventory is not None and inventory!=old_inventory:
        source=before.definition.generated_components
        if source is None:
            raise ValueError('returned Profile Carrying requires its actual generated Strength source')
        from towr.domain.pc_morr_body_models import morr_strength
        strength=morr_strength(view,target)
        injury=replace(injury,conditions=carrying_conditions_after_change(injury.conditions,
            previously_overloaded=bool(carrying_burden_rule_ids(old_inventory,strength,talents=source.talents)),
            overloaded=bool(carrying_burden_rule_ids(inventory,strength,talents=source.talents)),
            independent_burdened=_independent_burden(view,target)))
    physical=dict(injury=injury,tool_inventory=tools)
    if inventory is not None:
        physical.update(weapon_inventory=inventory,
            wields_weapon=any(item.location is WeaponItemLocation.HELD for item in inventory.items),
            holds_shield=inventory.shield_hand is not None,
            available_attack_ids=npc_inventory_attack_ids(before.definition,inventory))
    after=replace(before,state=replace(before.state,**physical))
    updates.update(pc_actor_npc_update(view,target,snapshot=after))
    if bank!=view.briarroot_dropped_weapons:updates['briarroot_dropped_weapons']=bank
    if battlefield!=view.battlefield:updates['battlefield']=battlefield
    resilience=npc_current_resilience(MorrPhysicalView(view,updates),target)
    after=replace(after,state=replace(after.state,current_resilience=resilience))
    updates.update(pc_actor_npc_update(MorrPhysicalView(view,updates),target,snapshot=after))
    return PcTerminalEquipmentProjection({},updates,tuple(tool_drops),tuple(weapons))


def project_returned_profile_equipment(view,proof,index)->PcTerminalEquipmentProjection:
    """Bind physical losses to the full actual paid returned-life outcome.

    The proposed view may still contain the prior dead Profile injury or its
    just-committed returned injury. Equipment is taken from that actual view;
    the restored health/function always comes from the same complete proof.
    """
    from towr.domain.pc_miracle_models import PcMiracleProof,miracle_recovered_injury
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    if type(proof) is not PcMiracleProof or not _same(proof,replace(proof)):
        raise TypeError('returned Profile equipment retains its exact actual paid Miracle')
    if type(index) is not int or not 0<=index<len(proof.returns):
        raise ValueError('returned Profile equipment requires its exact actual outcome position')
    returned=proof.returns[index]
    if type(returned.after) is not ProfileInjuryState:
        raise TypeError('returned Profile equipment cannot fabricate Character anatomy')
    if not _same(view.source,proof.source.source):
        raise ValueError('returned Profile equipment belongs to another actual encounter')
    if not (_same(view.history,proof.source.history) or _same(view.history,(*proof.source.history,proof))):
        raise ValueError('returned Profile equipment lost its actual paid source prefix')
    target=returned.spec.target_id
    current=pc_actor_npc_snapshot(view,target)
    injury=miracle_recovered_injury(returned)
    if not (_same(current.state.injury,returned.before) or _same(current.state.injury,injury)):
        raise ValueError('returned Profile equipment changed its actual preceding or returned injury')
    actual=MorrPhysicalView(view,{'history':(*proof.source.history,proof)})
    return _project_profile_equipment(actual,target,injury,returned.spec.body_function.usable_hands)

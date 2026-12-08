"""C39 losses and W18 continuation from accepted harm or a returned body.

This projection neither invents a combat frame nor performs a hand action.
The mortality owner applies its member/state changes atomically and binds
the returned physical receipts to the actual causal journal transition.
"""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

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

if TYPE_CHECKING:
    from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
    from towr.domain.faith_morr_wound_follow_up_models import MorrTerminalClutch


@dataclass(frozen=True,slots=True)
class PcTerminalEquipmentProjection:
    member_updates:dict
    state_updates:dict
    tool_drops:tuple[ToolInventoryTransition,...]=()
    weapon_drops:tuple[PcBriarrootDroppedWeapon,...]=()
    carrying:MorrTerminalCarrying|None=None
    clutch:MorrTerminalClutch|None=None


def _hands(grip):
    if grip is None:return ()
    return ((WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH else (grip,))


def _terminal_strength(state,member):
    if member.actor_id in state.source.pc_activation_order:
        from towr.domain.pc_potion_models import pc_effective_definition
        return pc_effective_definition(state,member.actor_id).strength
    components=state.source.enemy(member.actor_id).definition.generated_components
    if components is None:
        raise ValueError('Champion terminal equipment requires its actual generated Strength')
    return components.strength


def _independent_burden(state,member):
    if member.actor_id in state.source.pc_activation_order:
        from towr.domain.pc_inventory_conditions import pc_inventory_independent_burden
        return pc_inventory_independent_burden(state,member)
    from towr.domain.condition_models import Condition
    from towr.domain.armour_models import armour_burden_sources
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_briarroot_models import external_briarroot_conditions
    from towr.domain.pc_weighted_net_models import PcNetLocation
    source=state.source.enemy(member.actor_id).definition.generated_components
    present=(armour_burden_sources(source.armour,source.strength)
        or has_ongoing_condition(member.injury,Condition.BURDENED)
        or any(net.location is PcNetLocation.BOUND and net.bound_target_id==member.actor_id
            for net in state.weighted_nets)
        or Condition.BURDENED in (external_magic_conditions(state,member.actor_id)
            |external_briarroot_conditions(state,member.actor_id)))
    return frozenset((Condition.BURDENED,)) if present else frozenset()


def project_terminal_equipment(state,member)->PcTerminalEquipmentProjection:
    """Drop only items actually held by hands made unusable by terminal facts.

    ``member`` contains the new accepted body. ``state`` provides the real
    position and existing ground bank before that same atomic transition.
    Reapplying the projection after its updates produces no further receipts.
    """
    from towr.domain.pc_melee_result_models import PcMeleeParticipantState
    from towr.domain.pc_npc_champion_models import NpcChampionBody,is_npc_champion
    from towr.domain.pc_tool_models import actor_tool_ground_zone
    if type(member) not in (PcMeleeParticipantState,NpcChampionBody):
        raise TypeError('terminal equipment requires its actual typed Character body')
    validate_terminal_body(member)
    if not member.terminal_body:
        return PcTerminalEquipmentProjection({},{})
    pc=type(member) is PcMeleeParticipantState
    if (pc and member.actor_id not in state.source.pc_activation_order
            or not pc and not is_npc_champion(state,member.actor_id)):
        raise ValueError('terminal equipment cannot borrow a foreign source actor')
    usable={WeaponGrip(hand.value) for hand in terminal_body_hands(member)}
    unusable={WeaponGrip.LEFT,WeaponGrip.RIGHT}-usable
    original=member
    member_updates={};state_updates={}
    inventory=member.weapon_inventory
    bank=_bank(state);battlefield=state.battlefield
    def drop_shield(shield):
        nonlocal battlefield
        if pc:
            ground=(_shield_ground(state,member.actor_id) if state.battlefield is not None else
                PcShieldGroundPosition(state.source.facts.zone_id,_shield_actors(state)))
            dropped=PcShieldState(PcShieldLocation.DROPPED,None,ground=ground)
            battlefield=_add_shield_marker(battlefield,member.actor_id,dropped)
            return dropped
        from towr.domain.pc_npc_shield_models import NpcShieldLocation,_drop_position,_add_marker
        items=state_updates.get('npc_shields',state.npc_shields)
        actual=next((item for item in items if item.actor_id==member.actor_id),None)
        if actual is None or actual.location is not NpcShieldLocation.HELD:
            raise ValueError('Champion terminal Shield loss requires its actual held physical item')
        dropped=replace(actual,location=NpcShieldLocation.DROPPED,ground=_drop_position(state,member.actor_id))
        state_updates['npc_shields']=tuple(dropped if item.actor_id==member.actor_id else item for item in items)
        battlefield=_add_marker(battlefield,dropped)
        return PcShieldState(PcShieldLocation.DROPPED,None)
    for item in inventory.items:
        if item.location is not WeaponItemLocation.HELD or not unusable.intersection(_hands(item.grip)):
            continue
        inventory=inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
    shield=member.shield
    if shield is not None and shield.location is not PcShieldLocation.DROPPED and WeaponGrip(shield.hand.value) in unusable:
        shield=drop_shield(shield)
        inventory=replace(inventory,shield_hand=None)
    tools=member.tool_inventory;tool_drops=[]
    for item in tools.items:
        if item.location is WeaponItemLocation.HELD and unusable.intersection(item.occupied_hands):
            receipt=drop_tool(member.actor_id,tools,item.id,
                actor_zone_id=actor_tool_ground_zone(state,member.actor_id))
            tool_drops.append(receipt)
            tools=receipt.after
    member=replace(member,weapon_inventory=inventory,shield=shield,tool_inventory=tools)
    carrying=None;clutch=None
    from towr.domain.talent_actor_models import actor_acquired_talents
    talents = actor_acquired_talents(state, member.actor_id)
    if inventory!=original.weapon_inventory:
        from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
        carrying=MorrTerminalCarrying(member.actor_id,original.injury,member.terminal_body,
            original.weapon_inventory,inventory,_terminal_strength(state,member),
            _independent_burden(state,member), talents=talents)
        member=replace(member,injury=carrying.state)
    from towr.domain._pc_heavy_wound_projection import reconcile_clutch
    if reconcile_clutch(member)!=member:
        from towr.domain.faith_morr_wound_follow_up_models import MorrTerminalClutch
        from towr.domain.pc_heavy_wound_models import PcBodyFactKind
        clutch=MorrTerminalClutch(member,_terminal_strength(state,member),_independent_burden(state,member),talents=talents)
        before=member
        member=clutch.after
        # Ground positions are native physical facts, separate from the
        # automatic health/body continuation retained by the mortality owner.
        shield=member.shield
        if (shield is not None and shield.location is PcShieldLocation.DROPPED
                and shield.ground is None and before.shield is not None
                and before.shield.location is not PcShieldLocation.DROPPED):
            shield=drop_shield(shield)
        newly_used={WeaponGrip(fact.side.value) for fact in member.body_facts
            if fact.kind is PcBodyFactKind.CLUTCH_STOMACH and fact not in before.body_facts}
        tools=member.tool_inventory
        for item in tools.items:
            if item.location is WeaponItemLocation.HELD and newly_used.intersection(item.occupied_hands):
                receipt=drop_tool(member.actor_id,tools,item.id,
                    actor_zone_id=actor_tool_ground_zone(state,member.actor_id))
                tool_drops.append(receipt)
                tools=receipt.after
        member=replace(member,shield=shield,tool_inventory=tools)
    dropped=[]
    for old in original.weapon_inventory.items:
        item=member.weapon_inventory.item(old.id)
        if old.location is not WeaponItemLocation.HELD or item.location is not WeaponItemLocation.DROPPED:
            continue
        previous=next((row for row in bank if (row.owner_id,row.weapon_id)==(member.actor_id,item.id)),None)
        if previous is not None and previous.ground is not None:
            raise ValueError('a held terminal-loss weapon cannot already occupy the ground')
        ground_item=PcBriarrootDroppedWeapon(member.actor_id,item.id,_ground(state,member.actor_id),
            () if pc else state.enemy(member.actor_id).state.available_attack_ids)
        bank=_set_item(bank,ground_item)
        battlefield=_add_marker(battlefield,ground_item)
        dropped.append(ground_item)
    for name in ('injury','body_facts','weapon_inventory','shield','tool_inventory'):
        if getattr(member,name)!=getattr(original,name):member_updates[name]=getattr(member,name)
    if bank!=state.briarroot_dropped_weapons:state_updates['briarroot_dropped_weapons']=bank
    if battlefield!=state.battlefield:state_updates['battlefield']=battlefield
    return PcTerminalEquipmentProjection(member_updates,state_updates,tuple(tool_drops),tuple(dropped),
        carrying=carrying,clutch=clutch)


def native_terminal_equipment_changes(state):
    """Replay C39 receipts at actual Wound-completion or returned-life indices.

    Each index owns an ordered tuple of ``(actor, projection)`` pairs. A paid
    Miracle may restore several bodies in one atomic event. Its projections
    share the proposed ground banks, preserving every physical loss.
    """
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.faith_morr_death_models import MorrCharacterWound,append_morr_mortality
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import CharacterInjuryState
    changes={}
    records={record.after_step_count:record for record in getattr(state,'faith_combat_steps',())}
    for history_index,proof in enumerate(state.history):
        if type(proof) is PcMiracleProof and proof.returns:
            if not _same(proof.source.history,state.history[:history_index]):
                raise ValueError('returned equipment lost its actual paid Miracle history prefix')
            from towr.domain.pc_miracle_life_models import returned_character_body
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            from towr.domain.pc_npc_champion_models import npc_champion_updates
            before=proof.source
            updates={};group=[]
            from towr.domain.pc_reinforcement_models import apply_pc_reinforcements
            apply_pc_reinforcements(before,proof,updates)
            for return_index,returned in enumerate(proof.returns):
                actor=returned.spec.target_id
                view=MorrPhysicalView(before,updates)
                if type(pc_actor_injury(view,actor)) is not CharacterInjuryState:
                    from towr.domain.pc_miracle_equipment_models import project_returned_profile_equipment
                    equipment=project_returned_profile_equipment(view,proof,return_index)
                    group.append((actor,equipment))
                    updates.update(equipment.state_updates)
                    continue
                updates['morr_protections']=tuple(row for row in view.morr_protections if row.target_id!=actor)
                member=returned_character_body(view,proof,return_index)
                equipment=project_terminal_equipment(view,member)
                group.append((actor,equipment))
                member=replace(member,**equipment.member_updates)
                updates.update(equipment.state_updates)
                if actor in before.source.pc_activation_order:
                    updates['party']=tuple(member if row.actor_id==actor else row for row in view.party)
                else:
                    updates.update(npc_champion_updates(view,actor,body=member))
            if group:changes[history_index]=tuple(group)
            continue
        record=records.get(history_index)
        if record is None:continue
        if type(proof) is not PcWoundCompletionProof or not proof.completion.state.dead:
            continue
        before=record.source
        from towr.domain.pc_hit_condition_models import morr_attack_wound_sources
        receipt=MorrCharacterWound(proof.completion,
            **morr_attack_wound_sources(before,proof.completion.source_request.roll))
        protection=next((entry for entry in before.morr_protections if entry.target_id==receipt.target_id),None)
        if protection is None:continue
        after=append_morr_mortality(protection,receipt)
        if after.terminal_wounds==protection.terminal_wounds:
            continue
        actor=after.target_id
        from towr.domain.pc_npc_champion_models import npc_champion_body
        body=(before.participant(actor) if actor in before.source.pc_activation_order else
            npc_champion_body(before,actor))
        from towr.domain.pc_terminal_body_models import retain_returned_body
        member=replace(body,injury=after.state,daily_wounds=after.daily_wounds,
            terminal_body=retain_returned_body(body,after.terminal_wounds))
        changes[history_index]=((actor,project_terminal_equipment(before,member)),)
    return changes

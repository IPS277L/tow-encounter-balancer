"""Actual grimoire availability and physical Bookrest arrangements, PG160.

No source spell becomes available merely because a book is listed. Reading
uses its actual held item or the living Familiar holding that same item.
"""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_models import FamiliarPresence
from towr.domain.talent_catalog import FamiliarEffect
from towr.domain.tool_inventory_models import (
    ToolKind,ToolInventoryState,ToolInventoryTransition,ToolInventoryTransitionKind,
    tool_item_id,give_grimoire_to_familiar,take_grimoire_from_familiar,drop_familiar_tool,
)
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof


def _book_item(state, actor, source_id):
    from towr.domain.pc_tool_models import actor_tools
    item = actor_tools(state, actor).item(tool_item_id(actor, source_id))
    if item.kind is not ToolKind.GRIMOIRE:
        raise ValueError('Wizard book must retain its actual Grimoire tool')
    return item


def grimoire_item(state,actor):
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    return None if wizard is None or wizard.grimoire is None else _book_item(state,actor,wizard.grimoire.tool_source_id)


def ashur_item(state, actor):
    from towr.domain.pc_arcane_casting_models import actor_arcane_items
    items = actor_arcane_items(state, actor)
    return (None if items is None or items.book_of_ashur is None or not items.book_literacy_confirmed
            else _book_item(state, actor, items.book_of_ashur))


def _familiar(state,actor):
    from towr.domain.pc_familiar_models import pc_familiar
    return pc_familiar(state,actor)


def _bookrest(familiar,*,transfer=False):
    return (familiar is not None and familiar.facts.alive
        and familiar.facts.presence is not FamiliarPresence.HIDDEN
        and FamiliarEffect.BOOKREST in familiar.access.effects
        and familiar.readable_grimoire_confirmed
        and (not transfer or familiar.grimoire_transfer_reachable_confirmed))


def _can_retrieve(familiar,item):
    return bool(familiar is not None and familiar.facts.alive
        and familiar.facts.presence is not FamiliarPresence.HIDDEN
        and familiar.grimoire_transfer_reachable_confirmed
        and item.familiar_holder_id==familiar.facts.id
        and familiar.facts.holding_grimoire_id==item.source_item_id)


def _book_readable(state, actor, item):
    if item is None:return False
    if item.location is WeaponItemLocation.HELD:
        from towr.domain.pc_hand_use_models import pc_actor_usable_hands
        return all(hand in pc_actor_usable_hands(state,actor) for hand in item.occupied_hands)
    if item.location is not WeaponItemLocation.FAMILIAR_HELD:return False
    familiar=_familiar(state,actor)
    return bool(_bookrest(familiar) and item.familiar_holder_id==familiar.facts.id
        and familiar.facts.holding_grimoire_id==item.source_item_id)


def _book_available(state, actor, item, *, preparable=False):
    if _book_readable(state, actor, item):return True
    if item is None or not preparable:return False
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    from towr.domain.pc_actor_models import pc_actor_inventory
    familiar=_familiar(state,actor) if item.location is WeaponItemLocation.FAMILIAR_HELD else None
    from towr.domain.pc_tool_models import actor_tool_zone
    local_ground=(item.location is WeaponItemLocation.DROPPED and item.dropped_zone_id==actor_tool_zone(state,actor))
    if local_ground or item.location in (WeaponItemLocation.CARRIED,WeaponItemLocation.HELD) or (
            item.location is WeaponItemLocation.FAMILIAR_HELD and _can_retrieve(familiar,item)):
        inventory=pc_actor_inventory(state,actor)
        trapped={row.weapon_id for row in state.briarroot_bindings if row.attacker_id==actor}
        return any(not any(weapon.id in trapped and weapon.location is WeaponItemLocation.HELD
                and weapon.grip in (hand,WeaponGrip.BOTH) for weapon in inventory.items)
            for hand in pc_actor_usable_hands(state,actor))
    return False


def grimoire_readable(state,actor)->bool:
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    return bool(wizard is not None and wizard.grimoire is not None and wizard.grimoire.literacy_confirmed
                and _book_readable(state,actor,grimoire_item(state,actor)))


def ashur_readable(state, actor, *, preparable=False):
    return _book_available(state,actor,ashur_item(state,actor),preparable=preparable)


def grimoire_available_spells(state,actor,*,preparable=False):
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    if wizard is None:return ()
    result=wizard.memorised_spells
    if wizard.grimoire is None or not wizard.grimoire.literacy_confirmed:return result
    ready=_book_available(state,actor,grimoire_item(state,actor),preparable=preparable)
    return tuple(dict.fromkeys((*result,*wizard.grimoire.spells))) if ready else result


def grimoire_unfamiliar_grim(state,actor,spell)->bool:
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    return bool(wizard is not None and spell not in wizard.memorised_spells and wizard.grimoire is not None
        and spell in wizard.grimoire.spells and not wizard.grimoire.own)


def casting_used_hands(state,actor,intent):
    """The Casting hand plus the hand actually reading the committed book."""
    from towr.domain.pc_magic_actor_models import actor_magic_hand,actor_wizard
    hand=actor_magic_hand(state,actor)
    hands=() if hand is None else (WeaponGrip(hand.value),)
    wizard=actor_wizard(state,actor)
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
    if intent is None or wizard is None:return hands
    if intent.use_ashur:
        item=ashur_item(state,actor)
        if not _book_readable(state,actor,item):
            raise ValueError('committed Book of Ashur needs its actual readable physical source')
    else:
        if (wizard.grimoire is None or type(intent.spell_id) is PcImprovisedSpell
                or intent.spell_id in wizard.memorised_spells):return hands
        if intent.spell_id not in wizard.grimoire.spells or not grimoire_readable(state,actor):
            raise ValueError('committed grimoire reading needs its actual readable physical source')
        item=grimoire_item(state,actor)
    if item.location is WeaponItemLocation.HELD:
        hands=tuple(dict.fromkeys((*hands,*item.occupied_hands)))
    return hands


def grimoire_cast_selected(state,actor=None)->bool:
    """The ordinary automatic advice selected Casting, before reserving it."""
    turn=state.round_state.active_turn
    actor=actor or (None if turn is None else turn.actor_id)
    if actor is None:return False
    from towr.domain.pc_taal_ring_models import selected_taal_ring_cast
    if turn is not None and actor==turn.actor_id and selected_taal_ring_cast(state) is not None:return False
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:return False
    from towr.domain.pc_crystal_ball_models import selected_crystal_ball_study
    if selected_crystal_ball_study(state) is not None:return False
    from towr.domain.pc_magic_actor_models import actor_wizard,npc_magic_tactic
    wizard=actor_wizard(state,actor)
    if wizard is None or wizard.grimoire is None and ashur_item(state,actor) is None:return False
    from towr.domain.turn_models import CombatActionKind
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        if state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:return False
        from towr.domain.pc_tactical_models import select_pc_tactic
        return select_pc_tactic(state,actor).reason=='cast_best_available_elemental_spell'
    # These committed/mandatory actions precede the NPC's ordinary magical
    # forecast. Preparing a book must not interrupt their actual decision.
    from towr.domain.pc_bound_object_models import selected_bound_weapon_instance
    from towr.domain.pc_beast_command_models import pc_beast_command
    from towr.domain.pc_medical_tactics import current_medical_choice
    from towr.domain.pc_musician_tactics import committed_musician_intent
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.condition_models import Condition
    if (selected_bound_weapon_instance(state) is not None or pc_beast_command(state,actor) is not None
            or current_medical_choice(state) is not None or committed_musician_intent(state,actor) is not None
            or pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)):
        return False
    return npc_magic_tactic(state,actor) is CombatActionKind.IMPROVISE


def selected_casting_book(state,actor):
    """Select the actual book needed by the pre-roll casting tactic."""
    from towr.domain.pc_magic_actor_models import actor_wizard, actor_willpower_test
    from towr.domain.pc_magic_models import casting_lore_choice
    from towr.domain.pc_magic_source_models import pc_spell_definition
    from towr.domain.pc_improvised_spell_models import casting_spells
    wizard=actor_wizard(state,actor)
    if wizard is None:return None
    ordinary=grimoire_item(state,actor)
    ashur=ashur_item(state,actor)
    if ashur is None:
        if wizard.grimoire is None:return None
        available=casting_spells(state,actor,preparable=True)
        book_spells=tuple(spell for spell in wizard.grimoire.spells
            if spell not in wizard.memorised_spells and spell in available)
        if not book_spells:return None
        lore=casting_lore_choice(state,actor)
        return ordinary if any(pc_spell_definition(spell).lore_id==lore for spell in book_spells) else None
    from towr.domain.pc_casting_intent_models import prepare_casting_intent
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    if not casting_spells(state,actor,preparable=True):return None
    lore=casting_lore_choice(state,actor)
    test=actor_willpower_test(state,actor,pc_melee_action_id(state,actor)+':willpower',casting=True)
    intent,_=prepare_casting_intent(state,actor,lore,test,preparable=True)
    if intent is None:return None
    if intent.use_ashur:return ashur
    if wizard.grimoire is not None and intent.spell_id in wizard.grimoire.spells and intent.spell_id not in wizard.memorised_spells:
        return ordinary
    return None


def grimoire_uses_selected_lore(state,actor):
    return selected_casting_book(state,actor) is not None


def grimoire_pickup_selected(state,actor=None)->bool:
    turn=state.round_state.active_turn
    actor=actor or (None if turn is None else turn.actor_id)
    if actor is None:return False
    item=selected_casting_book(state,actor)
    return bool(item is not None and item.location is WeaponItemLocation.DROPPED
        and grimoire_cast_selected(state,actor)
        and expected_grimoire_preparation(state,actor,pickup=True) is not None)


@dataclass(frozen=True,slots=True)
class PcGrimoireEquipmentProof:
    source:PcMeleeState
    actor_id:str
    equipment:PcMusicianEquipmentProof
    transition:ToolInventoryTransition|None=None

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
        if type(self.source) is not PcMeleeState or type(self.equipment) is not PcMusicianEquipmentProof:
            raise TypeError('grimoire preparation retains its actual full frame and physical equipment receipt')
        if self.equipment.actor_id!=self.actor_id or self.equipment.history_index!=len(self.source.history):
            raise ValueError('grimoire preparation changed its actual actor or before prefix')
        if self.transition is not None and (type(self.transition) is not ToolInventoryTransition
                or self.transition.kind not in (ToolInventoryTransitionKind.GIVE_FAMILIAR,ToolInventoryTransitionKind.TAKE_FAMILIAR)):
            raise TypeError('grimoire preparation retains only its actual Familiar handoff')

    @property
    def id(self):return self.equipment.action_id+':grimoire-equipment'
    @property
    def previous_tools(self):return self.equipment.previous_tools
    @property
    def tools(self):return self.transition.after if self.transition is not None else self.equipment.tools
    @property
    def round_number(self):return self.equipment.round_state.round_number
    @property
    def changes_equipment(self):return self.equipment.changes_equipment


def expected_grimoire_preparation(state,actor=None,*,pickup=False,allow_handoff=True):
    """Arrange one real book; ground pickup is reserved for paid Recover."""
    from towr.domain.pc_magic_actor_models import actor_wizard
    from towr.domain.pc_musician_equipment_models import plan_musician_equipment,_body,_participant,_usable
    from towr.domain.pc_medical_equipment_models import build_hand_equipment_proof
    turn=state.round_state.active_turn
    actor=actor or (None if turn is None else turn.actor_id)
    if actor is None or turn is None or turn.actor_id!=actor:return None
    wizard=actor_wizard(state,actor)
    if wizard is None:return None
    if ashur_item(state,actor) is None:
        if wizard.grimoire is None or not wizard.grimoire.literacy_confirmed:return None
        if set(wizard.grimoire.spells)<=set(wizard.memorised_spells):return None
        item=grimoire_item(state,actor)
    else:
        item=selected_casting_book(state,actor)
    if item is None:return None
    if item.location is WeaponItemLocation.UNAVAILABLE:return None
    if not pickup and item.location is WeaponItemLocation.DROPPED:return None
    familiar=_familiar(state,actor)
    want_familiar=allow_handoff and _bookrest(familiar,transfer=True)
    if item.location is WeaponItemLocation.FAMILIAR_HELD:
        if _book_readable(state,actor,item):return None
        if not allow_handoff or not _can_retrieve(familiar,item):return None
    elif item.location is WeaponItemLocation.HELD and not want_familiar and _book_readable(state,actor,item):
        return None
    equipment=plan_musician_equipment(state,actor,item.id,pickup=pickup)
    before=_participant(_body(state,actor));usable,_=_usable(state,_body(state,actor))
    if not usable:return None
    transition=None
    if want_familiar and item.location is not WeaponItemLocation.FAMILIAR_HELD:
        if equipment is None and (item.location is not WeaponItemLocation.HELD
                or not all(hand in usable for hand in item.occupied_hands)):return None
        tools=before.tool_inventory if equipment is None else equipment.tools
        transition=give_grimoire_to_familiar(actor,tools,item.id,familiar.facts.id,usable_hands=usable)
        if equipment is None:
            equipment=build_hand_equipment_proof(state,actor,item.id,before.weapon_inventory,
                transition.after,pickup=pickup)
    elif item.location is WeaponItemLocation.FAMILIAR_HELD and equipment is not None:
        original=equipment.tools.with_item(item)
        transition=take_grimoire_from_familiar(actor,original,item.id,item.familiar_holder_id,
            equipment.tools.item(item.id).grip,usable_hands=usable)
    if equipment is None:return None
    return PcGrimoireEquipmentProof(state,actor,equipment,transition)


def actor_tools_updates(state,actor,tools,*,prior_updates=None):
    if type(tools) is not ToolInventoryState:raise TypeError('tool update retains its actual complete inventory')
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    view=state if prior_updates is None else MorrPhysicalView(state,prior_updates)
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_weapon_inventory import replace_pc_member
        return dict(party=tuple(replace_pc_member(member,tool_inventory=tools) if member.actor_id==actor else member
            for member in view.party))
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update
    snapshot=pc_actor_npc_snapshot(view,actor)
    return pc_actor_npc_update(view,actor,snapshot=replace(snapshot,state=replace(snapshot.state,tool_inventory=tools)))


def project_grimoire_equipment(state,proof,*,pickup=False):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if type(proof) is not PcGrimoireEquipmentProof or not _same(proof.source,state):
        raise ValueError('grimoire preparation lost its actual full preceding source')
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    expected=expected_grimoire_preparation(state,proof.actor_id,pickup=pickup,
        allow_handoff=active_bilocation_channel(state) is None)
    if expected is None or not _same(proof,expected):
        raise ValueError('grimoire preparation changed its actual book, hands, holder or clock')
    validate_pc_melee_source_types(proof,expected)
    if not pickup and state.round_state.active_turn.action_slots:
        raise ValueError('incidental grimoire preparation must precede its ordinary action')
    from towr.domain.pc_medical_equipment_models import _equipment_updates
    updates=_equipment_updates(state,proof.equipment)
    updates.update(actor_tools_updates(state,proof.actor_id,proof.tools,prior_updates=updates))
    if proof.transition is not None:
        from towr.domain.pc_familiar_models import familiar_book_handoff_updates
        updates.update(familiar_book_handoff_updates(state,proof.actor_id,proof.transition))
    return updates


def drop_familiar_grimoire(state,owner,*,zone_id=None,external_location_id=None):
    """A holder's death/hiding drops its real item at its actual last place."""
    from towr.domain.pc_tool_models import actor_tools
    familiar=_familiar(state,owner)
    if familiar is None:return None
    items=tuple(item for item in actor_tools(state,owner).items
        if item.location is WeaponItemLocation.FAMILIAR_HELD and item.familiar_holder_id==familiar.facts.id)
    if not items:return None
    if len(items)!=1:raise ValueError('one Familiar appendage cannot duplicate its actual held grimoire')
    return drop_familiar_tool(owner,actor_tools(state,owner),items[0].id,familiar.facts.id,
        zone_id=zone_id,external_location_id=external_location_id)


@dataclass(frozen=True,slots=True)
class PcGrimoireRecoverProof:
    result:object
    preparation:PcGrimoireEquipmentProof

    def __post_init__(self):
        from towr.domain.recover_models import RecoverActionExecutionResult
        if type(self.result) is not RecoverActionExecutionResult or type(self.preparation) is not PcGrimoireEquipmentProof:
            raise TypeError('grimoire pickup retains its exact paid Recover and canonical physical preparation')
        replace(self.result);replace(self.preparation)
        if not self.preparation.equipment.pickup:
            raise ValueError('grimoire Recover retrieves its actual dropped item')

    @property
    def equipment(self):return self.preparation.equipment
    @property
    def actor_id(self):return self.preparation.actor_id
    @property
    def tools(self):return self.preparation.tools
    @property
    def round_number(self):return self.preparation.round_number
    @property
    def changes_equipment(self):return self.preparation.changes_equipment


def build_grimoire_recover(state):
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    from towr.domain.condition_models import Condition
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_medical_models import medical_raw_body,effective_medical_injury
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.magic_models import WizardMagicState
    from towr.domain.recover_models import (RecoverStandardChoice,RecoverConditionTarget,
        RecoverObjectInteractionFollowUp,RecoverActionExecutionRequest,RecoverMode)
    from towr.domain.pc_extinguish_models import _enemy_in_zone
    planned=expected_grimoire_preparation(state,pickup=True)
    if planned is None or not planned.equipment.pickup:
        raise ValueError('grimoire Recover requires a real retrievable dropped book here')
    actor=planned.actor_id;body=medical_raw_body(state,actor);injury=effective_medical_injury(state,actor)
    def target(condition):
        ongoing=type(injury) is CharacterInjuryState and has_ongoing_condition(injury,condition)
        return RecoverConditionTarget(actor,body.injury.conditions,None) if injury.conditions.has(condition) and not ongoing else None
    identifier=pc_melee_action_id(state,actor)
    from towr.domain.pc_magic_actor_models import actor_magic_state
    magic=actor_magic_state(state,actor) or WizardMagicState()
    choice=RecoverStandardChoice(magic,staggered_target=target(Condition.STAGGERED),prone_target=dwellers_prone_target(state, target(Condition.PRONE)),
        object_interaction=RecoverObjectInteractionFollowUp(identifier+':pickup-grimoire',actor,planned.equipment.item_id,True))
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    occupied,valour=recover_enemy_zone_source(state,actor,body.injury.conditions,_enemy_in_zone(state,actor))
    return RecoverActionExecutionRequest(identifier,state.round_state,actor,body.injury.conditions,
        occupied,len(state.round_state.active_turn.action_slots),RecoverMode.STANDARD,choice,valour=valour)


def complete_grimoire_recover(state,result):
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    expected=expected_pc_standard_recover(build_grimoire_recover(state))
    if not _same(result,expected):raise ValueError('grimoire pickup changed its actual paid Recover')
    validate_pc_melee_source_types(result,expected)
    return PcGrimoireRecoverProof(result,expected_grimoire_preparation(state,pickup=True))


def project_grimoire_recover(state,proof):
    if type(proof) is not PcGrimoireRecoverProof:raise TypeError('grimoire pickup requires its exact paid proof')
    expected=complete_grimoire_recover(state,proof.result)
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if not _same(proof,expected):raise ValueError('grimoire pickup changed its physical book, actual hands or paid result')
    validate_pc_melee_source_types(proof,expected)
    from towr.domain.pc_medical_equipment_models import project_standard_tool_recover
    updates=project_standard_tool_recover(state,proof.result,proof.equipment)
    updates.update(actor_tools_updates(state,proof.actor_id,proof.tools,prior_updates=updates))
    if proof.actor_id not in state.source.pc_activation_order:
        from towr.domain.pc_magic_actor_models import actor_magic_update
        updates.update(actor_magic_update(state,proof.actor_id,proof.result.resolution.magic_state,prior_updates=updates))
    if proof.preparation.transition is not None:
        from towr.domain.pc_familiar_models import familiar_book_handoff_updates
        updates.update(familiar_book_handoff_updates(state,proof.actor_id,proof.preparation.transition))
    return updates

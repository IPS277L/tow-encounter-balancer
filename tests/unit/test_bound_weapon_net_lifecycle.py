"""Pure physical Net projection; paid destruction never replenishes its stock."""
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_weighted_net import context,source
from towr.domain.bound_spell_object_models import (
    BOUND_OBJECT_DESTRUCTION_RULE_ID,BoundSpellWeaponObjectSource,
    BoundSpellObjectDestructionPermission,BoundSpellObjectDestructionRequest,
    BoundSpellObjectDestructionMethod as Method,
)
from towr.domain.ongoing_spell_models import BoundSpellObjectReference
from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
from towr.domain.pc_melee_models import PcMeleeWeapon
from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof,npc_inventory_attack_ids
from towr.domain.pc_tactical_models import PcTacticalChoice
from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
from towr.domain.pc_weighted_net_models import (
    PcNetLocation,weighted_nets_after_equipment,validate_weighted_net_bank,
    weighted_net_item,weighted_net_pickup_item,weighted_net_release_item,
    weighted_net_recovery_options,complete_weighted_net_throw,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import TestProfile,TestRequest
from towr.domain.turn_models import (
    CombatActionDeclaration,CombatActionKind,CombatActionSlotRequest,ActionSlotGrant,
    CombatTurnStartRequest,
)
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_equip_models import plan_weapon_equip
from towr.domain.weapon_inventory_models import (
    WeaponGrip,WeaponItemLocation,WeaponItemSource,
)
from towr.rules.bound_spell_object_resolution import execute_bound_spell_object_destruction
from towr.rules.turn_resolution import reserve_combat_action_slot,start_combat_turn


def prepared(actor='pc1',*,backup=False):
    scenario=source(distance=RangedWeaponRange.SHORT)
    if backup:
        member=scenario.party[0]
        member=replace(member,combat_equipment=(*member.combat_equipment,
            PcWeaponItem('backup',PcMeleeWeapon.DAGGER,PcItemLocation.CARRIED,None)))
        scenario=replace(scenario,party=(member,*scenario.party[1:]))
        enemy=scenario.enemies[0]
        components=replace(enemy.definition.generated_components,weapons=(
            *enemy.definition.generated_components.weapons,
            WeaponItemSource('backup',WeaponKind.DAGGER,WeaponItemLocation.CARRIED,None)))
        scenario=replace(scenario,enemies=(components.participant(enemy.state.actor_id),*scenario.enemies[1:]))
    state=context(scenario,kind=None)
    if actor in scenario.npc_activation_order:
        # Preparation-only phase context; no synthetic native turn receipts.
        clock=replace(state.round_state,active_turn=None,
            side_order=tuple(reversed(state.round_state.side_order)))
        state.round_state=start_combat_turn(CombatTurnStartRequest('pure:npc-turn',clock,actor)).state
    return state


def destruction(state,actor,*,failed=False):
    from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof
    owner=(state.participant(actor) if actor in state.source.pc_activation_order else state.enemy(actor).state)
    inventory=owner.weapon_inventory
    unit=next(item for item in inventory.items if item.kind is WeaponKind.WEIGHTED_NET)
    physical=BoundSpellWeaponObjectSource('actual:net-binding',
        BoundSpellObjectReference(unit.id,'actual:net-binding'),actor,unit)
    method=Method.BRAWN if failed else Method.OBVIOUS
    permission=BoundSpellObjectDestructionPermission('gm:net-method',physical,'gm:confirmed',method,
        2 if failed else None)
    declaration=CombatActionDeclaration(CombatActionKind.IMPROVISE,
        improvise_kind=method.improvise_kind,improvise_approach_id=BOUND_OBJECT_DESTRUCTION_RULE_ID)
    clock=reserve_combat_action_slot(CombatActionSlotRequest('destroy:reserve',state.round_state,
        actor,declaration,ActionSlotGrant.STANDARD)).state
    request=BoundSpellObjectDestructionRequest('destroy',state.source.id,permission,inventory,
        clock,1,owner.injury.conditions,state.battlefield.spatial,
        TestRequest('destroy:brawn',TestProfile(1,5)) if failed else None)
    result=execute_bound_spell_object_destruction(request,SequenceRandom((10,) if failed else ()))
    return PcBoundWeaponDestructionProof('actual:bound-spell',result)


def inventory_updates(state,actor,inventory):
    if actor in state.source.pc_activation_order:
        return dict(party=tuple(replace(member,weapon_inventory=inventory)
            if member.actor_id==actor else member for member in state.party))
    enemy=state.enemy(actor)
    updated=replace(enemy,state=replace(enemy.state,weapon_inventory=inventory,
        wields_weapon=any(item.location is WeaponItemLocation.HELD for item in inventory.items),
        available_attack_ids=npc_inventory_attack_ids(enemy.definition,inventory)))
    return dict(enemies=tuple(updated if member.state.actor_id==actor else member for member in state.enemies))


def apply(state,proof,updates):
    updates=weighted_nets_after_equipment(state,proof,updates)
    for name,value in updates.items():
        setattr(state,name,value)
    state.history=(*state.history,proof)
    return state


def stow_equipment(state,actor):
    """A real generic equipment receipt; native action choice is tested elsewhere."""
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    previous=state.participant(actor) if actor in state.source.pc_activation_order else state.enemy(actor)
    body=previous if actor in state.source.pc_activation_order else previous.state
    inventory=replace(body.weapon_inventory,items=tuple(replace(item,
        location=WeaponItemLocation.CARRIED,grip=None)
        if item.location is WeaponItemLocation.HELD else item for item in body.weapon_inventory.items))
    updates=inventory_updates(state,actor,inventory)
    following=(next(member for member in updates['party'] if member.actor_id==actor)
        if actor in state.source.pc_activation_order else
        next(member for member in updates['enemies'] if member.state.actor_id==actor))
    return PcMusicianEquipmentProof(actor,'physical:preparation',state.round_state,len(state.history),
        None,False,previous,following,None,None,state.battlefield,state.battlefield),updates


class BoundWeaponNetLifecycleTests(TestCase):
    def test_bound_preparation_stows_actual_pc_or_npc_net_in_history(self):
        from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof
        for actor in ('pc1','minion1'):
            with self.subTest(actor=actor):
                state=prepared(actor)
                original=state.weighted_nets
                equipment,updates=stow_equipment(state,actor)
                proof=PcBoundWeaponPreparationProof('actual:bound-spell',actor,equipment.action_id,
                    (WeaponGrip.LEFT,WeaponGrip.RIGHT),state.round_state,len(state.history),equipment)
                apply(state,proof,updates)
                validate_weighted_net_bank(state)
                item=next(item for item in state.weighted_nets if item.owner_id==actor)
                self.assertIs(item.location,PcNetLocation.CARRIED)
                self.assertEqual(tuple(row.item_id for row in state.weighted_nets),
                    tuple(row.item_id for row in original))
                state.history=()
                with self.assertRaises(ValueError):validate_weighted_net_bank(state)

    def test_empty_bound_preparation_changes_no_net_stock(self):
        from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof
        state=prepared()
        original=state.weighted_nets
        proof=PcBoundWeaponPreparationProof('actual:bound-spell','pc1','physical:preparation',
            (),state.round_state,0,None)
        apply(state,proof,{})
        self.assertEqual(state.weighted_nets,original)
        validate_weighted_net_bank(state)

    def test_bound_preparation_cannot_move_its_equipment_to_another_history_slot(self):
        from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof
        state=prepared()
        equipment,updates=stow_equipment(state,'pc1')
        equipment=replace(equipment,history_index=1)
        proof=PcBoundWeaponPreparationProof('actual:bound-spell','pc1',equipment.action_id,
            (WeaponGrip.LEFT,WeaponGrip.RIGHT),state.round_state,1,equipment)
        apply(state,proof,updates)
        with self.assertRaisesRegex(ValueError,'Net journal position'):
            validate_weighted_net_bank(state)

    def test_medical_preparation_uses_same_actual_net_equipment_history(self):
        from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof
        from towr.domain.pc_medical_tactics import MedicalActionChoice,MedicalActionKind
        for actor in ('pc1','minion1'):
            with self.subTest(actor=actor):
                state=prepared(actor)
                equipment,updates=stow_equipment(state,actor)
                choice=MedicalActionChoice(MedicalActionKind.TREATMENT,actor,1,1,True,1)
                proof=PcMedicalEquipmentProof(choice,equipment)
                apply(state,proof,updates)
                validate_weighted_net_bank(state)
                self.assertIs(next(item for item in state.weighted_nets if item.owner_id==actor).location,
                    PcNetLocation.CARRIED)

    def test_actual_pc_and_generated_npc_destruction_keep_source_ordered_spent_net(self):
        for actor in ('pc1','minion1'):
            with self.subTest(actor=actor):
                state=prepared(actor)
                original=state.weighted_nets
                proof=destruction(state,actor)
                apply(state,proof,inventory_updates(state,actor,proof.result.inventory))
                item=weighted_net_item(state,proof.result.reference.item_id)
                self.assertIs(item.location,PcNetLocation.SPENT)
                self.assertIsNone(item.ground)
                self.assertIsNone(item.binding)
                self.assertEqual(tuple(row.item_id for row in state.weighted_nets),
                    tuple(row.item_id for row in original))
                self.assertEqual(tuple(row for row in state.weighted_nets if row.item_id!=item.item_id),
                    tuple(row for row in original if row.item_id!=item.item_id))
                self.assertFalse(any(row.entity_id==item.marker_id for row in state.battlefield.spatial.placements))
                validate_weighted_net_bank(state)

    def test_failed_paid_attempt_leaves_net_held_and_its_full_bank_unchanged(self):
        state=prepared()
        original=state.weighted_nets
        proof=destruction(state,'pc1',failed=True)
        apply(state,proof,inventory_updates(state,'pc1',proof.result.inventory))
        self.assertFalse(proof.result.destroyed)
        self.assertTrue(proof.result.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(state.weighted_nets,original)
        validate_weighted_net_bank(state)

    def test_spent_net_survives_later_unrelated_pc_or_npc_weapon_equip_and_receipt_replay(self):
        from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof
        for actor in ('pc1','minion1'):
            with self.subTest(actor=actor):
                state=prepared(actor,backup=True)
                proof=destruction(state,actor)
                apply(state,proof,inventory_updates(state,actor,proof.result.inventory))
                before=proof.result.inventory
                backup=next(item for item in before.items if item.kind is WeaponKind.DAGGER)
                transition=plan_weapon_equip(actor,1,before,held_items=((backup.id,WeaponGrip.LEFT),),
                    active_item_id=backup.id,usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))
                intent=PcTacticalChoice(actor,CombatActionKind.ATTACK,'minion1',None,1.,'test:actual-equip',
                    weapon_item_id=backup.id)
                equip=(PcWeaponSwapProof(actor,'next:action',before,transition.after,intent,round_number=1)
                    if actor=='pc1' else PcNpcWeaponEquipProof(transition))
                apply(state,equip,inventory_updates(state,actor,transition.after))
                validate_weighted_net_bank(state)
                self.assertIs(weighted_net_item(state,proof.result.reference.item_id).location,PcNetLocation.SPENT)
                owner=state.participant(actor) if actor=='pc1' else state.enemy(actor).state
                self.assertEqual(owner.weapon_inventory.active_item_id,backup.id)
                equipment,updates=stow_equipment(state,actor)
                preparation=PcBoundWeaponPreparationProof('actual:bound-spell',actor,equipment.action_id,
                    (WeaponGrip.LEFT,),state.round_state,len(state.history),equipment)
                apply(state,preparation,updates)
                validate_weighted_net_bank(state)
                self.assertIs(weighted_net_item(state,proof.result.reference.item_id).location,PcNetLocation.SPENT)

    def test_spent_item_cannot_be_recovered_released_or_thrown(self):
        state=prepared()
        proof=destruction(state,'pc1')
        apply(state,proof,inventory_updates(state,'pc1',proof.result.inventory))
        identifier=proof.result.reference.item_id
        self.assertFalse(any(option.item_id==identifier for option in weighted_net_recovery_options(state,'pc1')))
        with self.assertRaises(ValueError):weighted_net_pickup_item(state,identifier)
        with self.assertRaises(ValueError):weighted_net_release_item(state,identifier,None)
        request=SimpleNamespace(actor_id='pc1',kernel_request=SimpleNamespace(
            attack=SimpleNamespace(impact_spec=SimpleNamespace())))
        # The actual Net impact is retained; this guard precedes any fabricated execution.
        from towr.domain.attack_models import ConditionImpactSpec
        from towr.domain.condition_models import Condition
        from towr.domain.pc_npc_net_policy_models import NET_RULE_ID
        request.kernel_request.attack.impact_spec=ConditionImpactSpec(Condition.BURDENED,NET_RULE_ID)
        with self.assertRaisesRegex(ValueError,'actual held physical item'):
            complete_weighted_net_throw(state,request,None)

    def test_missing_destruction_history_or_revived_inventory_is_rejected(self):
        state=prepared()
        proof=destruction(state,'pc1')
        original_inventory=state.participant('pc1').weapon_inventory
        apply(state,proof,inventory_updates(state,'pc1',proof.result.inventory))
        state.history=()
        with self.assertRaises(ValueError):validate_weighted_net_bank(state)
        state.history=(proof,proof)
        with self.assertRaisesRegex(ValueError,'already consumed'):
            validate_weighted_net_bank(state)
        state.history=(proof,)
        with self.assertRaisesRegex(ValueError,'destroyed physical Net'):
            weighted_nets_after_equipment(state,object(),inventory_updates(state,'pc1',original_inventory))
        state.weighted_nets=tuple(replace(item,location=PcNetLocation.HELD)
            if item.item_id==proof.result.reference.item_id else item for item in state.weighted_nets)
        with self.assertRaises(ValueError):validate_weighted_net_bank(state)

    def test_failed_destruction_action_cannot_be_repeated_in_history(self):
        state=prepared()
        proof=destruction(state,'pc1',failed=True)
        apply(state,proof,inventory_updates(state,'pc1',proof.result.inventory))
        state.history=(proof,proof)
        with self.assertRaisesRegex(ValueError,'already consumed'):
            validate_weighted_net_bank(state)

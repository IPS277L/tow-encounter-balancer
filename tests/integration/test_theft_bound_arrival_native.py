"""Physical custody, actual arrivals and bound-object cleanup, GM VII103, PG III74."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_ongoing_dispelling_native import scene
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_physical_theft_native import physical
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import native_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionMethod as Method
from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof,PcBoundSpellCompletionProof,PcBoundMagicDestruction
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_prebattle_people_models import PcPrebattlePickpocket,PcPrebattlePeopleProof
from towr.domain.pc_thieving_blighter_models import (ThievablePhysicalKind,thievable_item_owner,
    PcThievableItem,PcThievablePhysicalItem,ThievableItemKind,PcThievingBlighterAttempt,
    PcThievingBlighterTheftProof,PcStolenItemPickup,PcStolenItemPickupProof,PcStolenItemDropProof)
from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation,weapon_unit_id
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.pc_melee_result_models import pc_melee_proof_event,validate_pc_melee_state_source
from towr.engine.pc_melee_runner import run_pc_melee_scenario,complete_pc_melee_step


def bound_theft_scene(*,spell=None):
    source=scene(pc_count=1 if spell is None else 2)
    seed=PcInitialSpellSeed.from_initial(source.ongoing_spells[0])
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,initiative=5,awareness=5,dexterity=5,
        brawn=5 if spell is None else None))
    npc=source.enemies[0].definition.generated_components
    npc=replace(npc,brawn=4,initiative=2,awareness=2,weapons=(*npc.weapons,
        WeaponItemSource('spare',WeaponKind.DAGGER,WeaponItemLocation.CARRIED,None)))
    item=physical('loot','minion1',ThievablePhysicalKind.WEAPON,weapon_unit_id('minion1','spare',0))
    field=PcBattlefieldSpec(Range.CLOSE,Range.LONG,thievable_items=(item,),prebattle_pickpockets=(
        PcPrebattlePickpocket('lift','pc1','minion1','loot','gm:theft'),))
    party=(member,)
    method=Method.OBVIOUS
    if spell is not None:
        from towr.domain.pc_magic_source_models import pc_spell_definition,PcSpellId
        from towr.domain.pc_smash_models import PcSmashObject,PcSmashDamage,PcSmashThreshold
        from towr.domain.pc_rust_models import PcRustObject,RustObjectKind
        other=source.party[1]
        other=replace(other,wizard=replace(other.wizard,lores=(pc_spell_definition(spell).lore_id,),memorised_spells=(spell,)),
            pc=replace(other.pc,reason=3,willpower=10),talents=tuple(t for t in other.talents if t.id.value!='dispeller'))
        party=(*party,other)
        method=Method.BRAWN
        if spell is PcSpellId.SMASH:
            field=replace(field,smash_objects=(PcSmashObject('blade','pc2',True,'gm:smash',
                (PcSmashThreshold(1,PcSmashDamage.DESTROYED),),mundane_confirmed=True,
                size_or_part_confirmed=True,owner_id='minion1',weapon_source_id='spare'),))
        else:
            field=replace(field,rust_objects=(PcRustObject('blade',RustObjectKind.WEAPON,'gm:rust',
                owner_id='minion1',weapon_source_id='spare'),))
    source=replace(source,ongoing_spells=(),party=party,enemies=(npc.participant('minion1'),),battlefield=field,
        max_rounds=2,facts=replace(source.facts,can_leave_zone=True))
    return with_spells(source,replace(seed,bound_object=PcBoundWeaponSeed('minion1','spare',0,'gm:bound',method,
        None if method is Method.OBVIOUS else 1,1)))


def bound_theft_dice():
    return PrefixDice((1,)*5+(10,)*2+(1,)*5+(10,)*3+(1,)*3)


class TheftCausalTests(TestCase):
    def test_magic_destruction_of_stolen_bound_unit_finishes_paid_dispel(self):
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources,PcOngoingDispelCommitProof
        from towr.domain.pc_rust_models import RustDamage
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        for spell in (PcSpellId.SMASH,PcSpellId.PLAGUE_OF_RUST):
            with self.subTest(spell=spell):
                source=bound_theft_scene(spell=spell)
                restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                self.assertEqual(source,restored)
                def dice():return PrefixDice((1,)*5+(10,)*2+(1,)*5+(10,)*3+(1,)*43)
                result=run_pc_melee_scenario(restored,dice())
                self.assertIsNone(result.unsupported)
                dispel,=(step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof)
                completion,=(step for step in result.steps if type(step.proof) is PcBoundSpellCompletionProof)
                effects=tuple(step for step in result.steps if type(step.proof) is PcMagicEffectProof)
                self.assertEqual(len(effects),1 if spell is PcSpellId.SMASH else 2)
                self.assertTrue(dispel.proof.result.awaiting_object_destruction)
                self.assertTrue(ongoing_armour_sources(effects[-1].state,'minion1'))
                if spell is PcSpellId.PLAGUE_OF_RUST:
                    self.assertIs(effects[0].proof.result.damage,RustDamage.RUSTED)
                    self.assertTrue(ongoing_armour_sources(effects[0].state,'minion1'))
                unit=source.battlefield.thievable_items[0].physical.unit_id
                self.assertIs(effects[-1].state.participant('pc1').weapon_inventory.item(unit).location,WeaponItemLocation.SPENT)
                self.assertFalse(ongoing_armour_sources(completion.state,'minion1'))
                evidence=completion.proof.result.source.destruction
                self.assertIs(type(evidence),PcBoundMagicDestruction)
                self.assertEqual(evidence.effect,effects[-1].proof)
                self.assertEqual(evidence.reference.item_id,unit)
                self.assertFalse(any(type(step.proof) is PcBoundWeaponDestructionProof for step in result.steps))
                validate_pc_melee_state_source(replace(completion.state))
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(completion.state,completion.proof)
                with self.assertRaises(ValueError):
                    replace(evidence,reference=replace(evidence.reference,item_id='other'))
                observed=[]
                def observe(prior,proof,after):
                    if type(proof) is PcBoundSpellCompletionProof:observed.append(proof.result.source.destruction.id)
                prepared=run_prepared_pc_melee(prepare_pc_melee_scenario(restored),dice(),on_transition=observe)
                try:
                    self.assertIsNone(prepared.unsupported)
                    self.assertEqual(observed,[evidence.id])
                    self.assertEqual(prepared.outcome,result.outcome)
                finally:prepared.close()

    def test_paid_destruction_by_actual_new_custodian_finishes_dispel(self):
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
        source=bound_theft_scene()
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(source,restored)
        result=run_pc_melee_scenario(restored,bound_theft_dice())
        self.assertIsNone(result.unsupported)
        theft,=(step for step in result.steps if type(step.proof) is PcPrebattlePeopleProof)
        destruction,=(step for step in result.steps if type(step.proof) is PcBoundWeaponDestructionProof)
        completion,=(step for step in result.steps if type(step.proof) is PcBoundSpellCompletionProof)
        unit=theft.proof.physical_receipt.recipient_after.item(source.battlefield.thievable_items[0].physical.unit_id)
        self.assertTrue(theft.proof.successful)
        self.assertEqual(destruction.proof.actor_id,'pc1')
        self.assertEqual(destruction.proof.result.destroyed_object,unit)
        self.assertIs(destruction.state.participant('pc1').weapon_inventory.item(unit.id).location,WeaponItemLocation.SPENT)
        self.assertTrue(ongoing_armour_sources(destruction.state,'minion1'))
        self.assertFalse(ongoing_armour_sources(completion.state,'minion1'))
        validate_pc_melee_state_source(replace(completion.state))
        with self.assertRaises(ValueError):complete_pc_melee_step(completion.state,completion.proof)

    def test_third_party_picks_up_actual_dropped_item_only_when_declared(self):
        from tests.integration.test_prebattle_people_native import people_scene
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.iron_gut_models import IngestionKind
        from towr.domain.condition_models import Condition
        from towr.domain.pc_combat_equipment_models import PcWeaponItem
        from towr.domain.pc_melee_models import PcMeleeWeapon
        source=people_scene('streetwise','streetwise',rounds=1)
        thief,other=source.enemy_activation_order
        member=source.party[0]
        spare=PcWeaponItem('spare',PcMeleeWeapon.SCARAB_KNIFE,WeaponItemLocation.CARRIED,None,initial_charges=3)
        member=replace(member,combat_equipment=(*member.combat_equipment,spare),pc=replace(member.pc,initiative=1,awareness=1))
        npc=replace(source.enemy(thief).definition.generated_components,initiative=5,dexterity=5)
        item=physical('loot','pc',ThievablePhysicalKind.WEAPON,weapon_unit_id('pc','spare',0))
        field=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift',thief,'pc','loot','gm:pick'),),
            toxin_exposures=tuple(exposure('collapse:'+actor,target=actor,anchor_actor_id='pc',kind=IngestionKind.OTHER_POISON,
                failure_conditions=(Condition.DEFENCELESS,),rating=20) for actor in (thief,'pc')))
        source=replace(source,party=(member,),enemies=(npc.participant(thief),source.enemy(other)),battlefield=field)
        for declared in (False,True):
            with self.subTest(declared=declared):
                pickups=(PcStolenItemPickup(other,'loot',1,'gm:pickup'),) if declared else ()
                current=replace(source,battlefield=replace(field,stolen_item_pickups=pickups))
                restored=parse_pc_melee_simulation_request(json.dumps(native_document(current))).request.scenario
                self.assertEqual(current,restored)
                result=run_pc_melee_scenario(restored,PrefixDice((1,)*5))
                self.assertIsNone(result.unsupported)
                drops=[step for step in result.steps if type(step.proof) is PcStolenItemDropProof]
                self.assertEqual(len(drops),1)
                picked=[step for step in result.steps if type(step.proof) is PcStolenItemPickupProof]
                self.assertEqual(len(picked),int(declared))
                self.assertEqual(thievable_item_owner(result.state,'loot'),other if declared else thief)
                if declared:
                    self.assertEqual(picked[0].proof.receipt.recipient_after.item(item.physical.unit_id).charges,3)
                    validate_pc_melee_state_source(replace(picked[0].state))

    def test_real_miracle_arrival_has_its_own_stock_and_actual_theft(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.integration.test_miner_thief_native import thief_battle
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_miracle_models import build_pc_miracle
        source=reinforcement_source();context=source.battlefield.faith_context;offer=context.miracle_offers[0]
        arrival=replace(npc(),initiative=1,awareness=2,toughness=20,weapons=(*npc().weapons,
            WeaponItemSource('spare',WeaponKind.DAGGER,WeaponItemLocation.CARRIED,None)))
        spec=replace(offer.reinforcements[1],npc=arrival,arrival=replace(offer.reinforcements[1].arrival,
            close_actor_ids=('pc','minion1')))
        reference=PlatterArrivalSource(PlatterArrivalKind.MIRACLE_REINFORCEMENT,'pc',source_id=offer.id,reinforcement_id=spec.id)
        thief=replace(thief_battle().enemies[0].definition.generated_components,toughness=20)
        member=source.party[0];member=replace(member,pc=replace(member.pc,initiative=1,awareness=2,toughness=20))
        item=PcThievableItem('loot',None,ThievableItemKind.TRAPPING,'gm:physical',
            PcThievablePhysicalItem(ThievablePhysicalKind.WEAPON,source_item_id='spare'),reference)
        attempt=PcThievingBlighterAttempt('minion1',None,1,'loot','gm:theft',owner_arrival_source=reference)
        field=replace(source.battlefield,thievable_items=(item,),thieving_blighter_attempts=(attempt,),
            faith_context=replace(context,miracle_offers=(replace(offer,reinforcements=(spec,)),)))
        source=replace(source,party=(member,),enemies=(thief.participant('minion1'),),max_rounds=1,battlefield=field)
        from towr.domain.pc_melee_models import validate_pc_melee_scenario_admission
        with self.assertRaises(ValueError):
            validate_pc_melee_scenario_admission(replace(source,battlefield=replace(field,prebattle_pickpockets=(
                PcPrebattlePickpocket('future','minion1','pc','loot','gm:invalid'),))))
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(source,restored)
        before=prepare_pc_melee_state(restored)
        self.assertIsNone(thievable_item_owner(before,'loot'))
        arrived=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        owner=reference.actor(arrived)
        step=first_step(restored,PcThievingBlighterTheftProof,before=arrived,rng=Constant(2))
        proof=pc_melee_proof_event(step.proof)
        self.assertTrue(proof.successful)
        self.assertEqual(proof.attempt.owner_id,owner)
        unit=weapon_unit_id(owner,'spare',0)
        self.assertEqual(step.state.enemy('minion1').state.weapon_inventory.item(unit).initial_actor_id,owner)
        self.assertNotIn(unit,{row.id for row in step.state.enemy(owner).state.weapon_inventory.items})
        self.assertEqual(thievable_item_owner(step.state,'loot'),'minion1')
        validate_pc_melee_state_source(replace(step.state))

    def test_arriving_thief_uses_its_own_action_and_inventory(self):
        from tests.integration.test_daemon_rift_native import daemon_scene, BattleDice, DAEMON_ROLL
        from tests.integration.test_miner_thief_native import thief_battle
        from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
        from towr.domain.pc_combat_equipment_models import PcWeaponItem
        from towr.domain.pc_melee_models import PcMeleeWeapon
        thief=replace(thief_battle().enemies[0].definition.generated_components,toughness=20)
        source=daemon_scene(npc=thief)
        member=source.party[0]
        member=replace(member,pc=replace(member.pc,initiative=2,awareness=2,toughness=20),combat_equipment=(
            PcWeaponItem('weapon',member.pc.weapon,WeaponItemLocation.HELD,member.initial_weapon_hand),PcWeaponItem('spare',PcMeleeWeapon.DAGGER,WeaponItemLocation.CARRIED,None)))
        reference=PlatterArrivalSource(PlatterArrivalKind.DAEMON_RIFT,'pc1')
        unit=weapon_unit_id('pc1','spare',0)
        item=physical('loot','pc1',ThievablePhysicalKind.WEAPON,unit)
        attempt=PcThievingBlighterAttempt(None,'pc1',1,'loot','gm:theft',thief_arrival_source=reference)
        source=replace(source,party=(member,),battlefield=replace(source.battlefield,
            thievable_items=(item,),thieving_blighter_attempts=(attempt,)))
        step=first_step(source,PcThievingBlighterTheftProof,rng=BattleDice(DAEMON_ROLL,follow_up=2))
        proof=pc_melee_proof_event(step.proof)
        actor=reference.actor(step.state)
        self.assertIsNotNone(actor)
        self.assertEqual(proof.actor_id,actor)
        self.assertTrue(proof.successful)
        self.assertEqual(step.state.enemy(actor).state.weapon_inventory.item(unit).initial_actor_id,'pc1')
        self.assertEqual(thievable_item_owner(step.state,'loot'),actor)
        validate_pc_melee_state_source(replace(step.state))

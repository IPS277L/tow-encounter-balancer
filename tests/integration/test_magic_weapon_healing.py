"""Scarab charges heal an actual recorded injury through one paid Recover."""
import unittest
from dataclasses import replace

from tests.support.magic_weapon_battles import magic_battle, run_native, Threes
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_melee_scripted import ScriptedD10
from towr.domain.injury_models import WoundEntryId
from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
from towr.domain.recover_models import RecoverMode


class MagicWeaponHealingTests(PcPreparedAssertions, unittest.TestCase):
    def test_automatic_scarab_heals_actual_crushed_rib_and_spends_only_its_three_charges(self):
        source = magic_battle('scarab_knife', rounds=2, initial_charges=3,
            pc_ws=1, npc_ws=6, pc_toughness=1)
        # Real first Attack/Protection use fourteen dice, then Wounds Table10.
        # The next PC turn pays Recover; the final enemy Attack causes another
        # genuine superficial Wound, with no untreated Rib bonus die left.
        rng = ScriptedD10([3] * 14 + [10] + [3] * 8)
        result = run_native(self, source, rng)
        rng.assert_exhausted()
        heal, = (step for step in result.steps if type(step.proof) is PcScarabHealingProof)
        before = heal.source.participant('pc')
        after = heal.state.participant('pc')
        proof = heal.proof
        self.assertIs(before.injury.wounds[0].entry_id, WoundEntryId.CRUSHED_RIB)
        self.assertFalse(before.injury.wounds[0].healed)
        self.assertTrue(after.injury.wounds[0].healed)
        self.assertTrue(after.injury.wounds[0].treated)
        self.assertFalse(any(effect.wound_sequence == 1 for effect in after.injury.active_wound_effects))
        self.assertIs(proof.request.mode, RecoverMode.STANDARD)
        self.assertEqual(proof.request.choice.object_interaction.object_id, proof.selection.item_id)
        self.assertEqual(proof.result.resolution.object_interaction_follow_up.object_id, proof.selection.item_id)
        self.assertEqual(proof.selection.wound_sequence, 1)
        self.assertEqual(before.weapon_inventory.item(proof.selection.item_id).charges, 3)
        self.assertEqual(after.weapon_inventory.item(proof.selection.item_id).charges, 0)
        self.assertEqual(after.weapon_inventory.item(proof.selection.item_id).source,
            before.weapon_inventory.item(proof.selection.item_id).source)
        self.assertEqual(after.weapon_inventory.item(proof.selection.item_id).location,
            before.weapon_inventory.item(proof.selection.item_id).location)
        self.assertTrue(proof.result.slot.executed)
        self.assertEqual(result.executed_actions, 4)
        self.assertEqual(result.state.participant('pc').daily_wounds.wound_count, 2)

    def test_sunset_empties_all_scarab_knives_on_actual_round_advance(self):
        from towr.domain.pc_elemental_weather_models import PcEnvironmentBoundary, EnvironmentMoment
        from towr.domain.pc_melee_models import PcMeleeWeapon
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.pc_combat_equipment_models import PcWeaponItem
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
        from towr.domain.turn_models import CombatRoundAdvanceResult
        source = magic_battle('scarab_knife', npc_magic=True, pc_weapon='scarab_knife',
            rounds=3, initial_charges=5, pc_ws=1, npc_ws=1)
        member, = source.party
        carried = PcWeaponItem('spare',PcMeleeWeapon.SCARAB_KNIFE,
            WeaponItemLocation.CARRIED,None,initial_charges=7)
        member = replace(member,combat_equipment=(*member.combat_equipment,carried))
        source = replace(source,party=(member,),battlefield=replace(source.battlefield,
            environment_boundaries=(PcEnvironmentBoundary('day:sunset','gm:sunset',3,EnvironmentMoment.SUNSET),)))
        result = run_native(self,source,Threes())
        advances = tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) in (
            CombatRoundAdvanceResult,PcSpellRoundAdvanceProof))
        self.assertEqual(len(advances),2)
        npc = source.enemy_activation_order[0]
        for step in advances:
            pc_before = step.source.participant('pc').weapon_inventory
            npc_before = step.source.enemy(npc).state.weapon_inventory
            self.assertEqual(tuple(item.charges for item in pc_before.items),(5,7))
            self.assertEqual(tuple(item.charges for item in npc_before.items),(5,))
            for before,after in ((pc_before,step.state.participant('pc').weapon_inventory),
                    (npc_before,step.state.enemy(npc).state.weapon_inventory)):
                expected = before if step.state.round_state.round_number == 2 else replace(before,
                    items=tuple(replace(item,charges=0) for item in before.items))
                self.assertEqual(after,expected)
        self.assert_same(source,lambda _:Threes())

    def test_sunset_empties_knives_of_paid_arrival_before_its_first_turn(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import components
        from tests.integration.test_pc_morr_combat import commit,finish_turn,strike
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import (
            PcMeleeStep,prepare_pc_melee_state,pc_melee_next_actor,
            pc_melee_round_participants,pc_melee_action_id,pc_melee_action_declaration,
        )
        from towr.domain.pc_elemental_weather_models import PcEnvironmentBoundary, EnvironmentMoment
        from towr.domain.turn_models import (
            CombatTurnStartRequest,CombatRoundAdvanceRequest,CombatActionSlotRequest,ActionSlotGrant,
        )
        from towr.rules.turn_resolution import start_combat_turn,advance_combat_round,reserve_combat_action_slot
        from towr.domain.weapon_catalog import WeaponKind
        source = reinforcement_source()
        context = source.battlefield.faith_context
        offer = context.miracle_offers[0]
        spec = replace(offer.reinforcements[0],npc=components(),
            arrival=replace(offer.reinforcements[0].arrival,close_actor_ids=('pc','minion1')))
        source = replace(source,max_rounds=2,battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(replace(offer,reinforcements=(spec,)),)),
            environment_boundaries=(PcEnvironmentBoundary('day:sunset','gm:sunset',2,EnvironmentMoment.SUNSET),)))
        state = prepare_pc_melee_state(source)
        state = PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        arrival, = state.reinforcements
        actor = arrival.source.actor_id
        self.assertNotIn(actor,state.source.npc_activation_order)
        expected = arrival.snapshot.state.weapon_inventory
        self.assertEqual(tuple(item.charges for item in expected.items if item.kind is WeaponKind.SCARAB_KNIFE),(3,3))
        for _ in range(8):
            if state.round_state.active_turn is None:
                if state.round_state.round_complete:
                    state = commit(state,advance_combat_round(CombatRoundAdvanceRequest(
                        source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
                    actual = state.enemy(actor).state.weapon_inventory
                    self.assertEqual(actual,replace(expected,
                        items=tuple(replace(item,charges=0) for item in expected.items)))
                    self.assertEqual(state.reinforcements[0].source.initial_snapshot,arrival.snapshot)
                    return
                current = pc_melee_next_actor(state)
                state = commit(state,start_combat_turn(CombatTurnStartRequest(
                    pc_melee_action_id(state,current)+':start',state.round_state,current)))
            current = state.round_state.active_turn.actor_id
            state = commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
                pc_melee_action_id(state,current)+':reserve',state.round_state,current,
                pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
            state = finish_turn(settle(strike(state,attacker_value=10)))
        self.fail('actual paid arrival never crossed sunset')

    def test_champion_scarab_heals_actual_table_wounds_and_spends_charges(self):
        from tests.integration.test_c26_npc_magic_native import scene, Ones
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemSource,WeaponItemLocation
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        source=scene(rounds=2,champion=True)
        enemy, = source.enemies
        knife=WeaponItemSource('knife',WeaponKind.SCARAB_KNIFE,WeaponItemLocation.HELD,
            WeaponGrip.LEFT,initial_charges=6)
        npc=replace(enemy.definition.generated_components,weapons=(knife,),toughness=1)
        pc=source.party[0]
        source=replace(source,party=(replace(pc,pc=replace(pc.pc,strength=10,weapon_skill=3)),),
            enemies=(npc.participant(enemy.state.actor_id),))
        result=run_native(self,source,Ones())
        first,second=(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcScarabHealingProof)
        self.assertEqual((first.proof.selection.wound_sequence,second.proof.selection.wound_sequence),(1,2))
        for step,remaining in ((first,3),(second,0)):
            self.assertEqual(step.state.enemy(enemy.state.actor_id).state.weapon_inventory.active.charges,remaining)
            self.assertTrue(step.state.enemy(enemy.state.actor_id).state.injury.wounds[step.proof.selection.wound_sequence-1].healed)
            self.assertFalse(hasattr(step.state.enemy(enemy.state.actor_id).state,'fate'))
            self.assertTrue(step.proof.result.slot.executed)
        self.assert_same(source,lambda _:Ones())

    def test_paid_arrival_scarab_charges_from_actual_hit(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.integration.test_pc_morr_combat import commit,finish_turn,strike,start_attack
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import (PcMeleeStep,prepare_pc_melee_state,pc_melee_round_participants,
            pc_melee_action_id,pc_melee_action_declaration)
        from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.turn_resolution import advance_combat_round,reserve_combat_action_slot
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemSource,WeaponItemLocation
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        spec=offer.reinforcements[1]
        knife=WeaponItemSource('knife',WeaponKind.SCARAB_KNIFE,WeaponItemLocation.HELD,WeaponGrip.LEFT)
        creature=replace(spec.npc,weapons=(knife,),strength=10)
        spec=replace(spec,npc=creature,arrival=replace(spec.arrival,close_actor_ids=('pc','minion1')))
        source=replace(source,max_rounds=2,battlefield=replace(source.battlefield,faith_context=replace(
            context,miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        state=prepare_pc_melee_state(source)
        state=PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        arrival,=state.reinforcements
        actor=arrival.source.actor_id
        state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(state,'pc')+':reserve',state.round_state,'pc',
            pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
        state=finish_turn(settle(strike(state,attacker_value=10)))
        state=finish_turn(settle(strike(start_attack(state),attacker_value=10)))
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
            source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
        state=finish_turn(settle(strike(start_attack(state),attacker_value=10)))
        state=start_attack(state)
        self.assertEqual(state.round_state.active_turn.actor_id,actor)
        self.assertEqual(state.enemy(actor).state.weapon_inventory.active.charges,0)
        struck=settle(strike(state))
        self.assertEqual(struck.enemy(actor).state.weapon_inventory.active.charges,1)
        self.assertEqual(struck.reinforcements[0].source.initial_snapshot,arrival.snapshot)

    def test_paid_arrival_fracasse_drop_and_pickup_use_actual_bank(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,pc_melee_proof_event,PcAttackProof
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemSource,WeaponItemLocation
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
        from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        spec=offer.reinforcements[1]
        knife=WeaponItemSource('knife',WeaponKind.SCARAB_KNIFE,WeaponItemLocation.HELD,WeaponGrip.LEFT,
            initial_charges=5)
        creature=replace(spec.npc,weapons=(knife,),toughness=20)
        # The attacker stands Close to the arrival but cannot reach the priest.
        spec=replace(spec,npc=creature,arrival=replace(spec.arrival,close_actor_ids=('minion1',)))
        enemy,=source.enemies
        star=WeaponItemSource('star',WeaponKind.MORNING_STAR_OF_FRACASSE,WeaponItemLocation.HELD,WeaponGrip.LEFT)
        foe=replace(enemy.definition.generated_components,weapons=(star,),toughness=20)
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source=replace(source,max_rounds=2,enemies=(foe.participant(enemy.state.actor_id),),
            facts=replace(source.facts,all_opponents_close=False),
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.SHORT,faith_context=replace(
                context,miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        state=prepare_pc_melee_state(source)
        state=PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        arrival,=state.reinforcements
        actor=arrival.source.actor_id
        class PickedUp(Exception):
            pass
        steps=[]
        def consume(before,proof):
            step=complete_pc_melee_step(before,proof)
            steps.append(step)
            if type(pc_melee_proof_event(step.proof)) is PcBriarrootWeaponPickupProof:
                raise PickedUp
            return step.state
        def terminal(*_):
            self.fail('paid arrival never recovered its disarmed knife')
        with self.assertRaises(PickedUp):
            _run_pc_melee_loop(state,Constant(1),consume,terminal)
        hit=next(step for step in steps if type(pc_melee_proof_event(step.proof)) is PcAttackProof
            and pc_melee_proof_event(step.proof).request.target_id==actor)
        self.assertIs(hit.state.enemy(actor).state.weapon_inventory.active.location,WeaponItemLocation.DROPPED)
        after=steps[-1].state
        restored=after.enemy(actor).state.weapon_inventory.active
        self.assertIs(restored.location,WeaponItemLocation.HELD)
        self.assertEqual(restored.charges,5)
        self.assertEqual(restored.source,knife)

    def test_paid_arrival_scarab_heals_actual_profile_wound(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import authored
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,pc_melee_proof_event
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemSource,WeaponItemLocation
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.ranged_weapon_profiles import RangedWeaponHands
        from towr.domain.attack_models import DamageProfile,ResilienceProfile
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        spec=offer.reinforcements[1]
        knife=WeaponItemSource('knife',WeaponKind.SCARAB_KNIFE,WeaponItemLocation.HELD,WeaponGrip.LEFT,
            initial_charges=5)
        creature=authored()
        creature=replace(creature,weapons=(knife,),usable_hands=(WeaponGrip.LEFT,),
            characteristics=replace(creature.characteristics,toughness=1),
            skills=replace(creature.skills,melee=1,defence=1),
            definition=replace(creature.definition,resilience=ResilienceProfile(1),
                injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=5,
                attacks=(replace(creature.definition.attacks[0],hands=RangedWeaponHands.ONE_HANDED,
                    test_profile=replace(creature.definition.attacks[0].test_profile,threshold=1),
                    damage=DamageProfile(creature.characteristics.strength+1)),)))
        spec=replace(spec,npc=creature,arrival=replace(spec.arrival,close_actor_ids=('minion1',)))
        enemy,=source.enemies
        foe=replace(enemy.definition.generated_components,toughness=20,strength=10,weapon_skill=6,melee=6)
        source=replace(source,max_rounds=2,enemies=(foe.participant(enemy.state.actor_id),),
            facts=replace(source.facts,all_opponents_close=False),
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.SHORT,faith_context=replace(
                context,miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        state=prepare_pc_melee_state(source)
        state=PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        actor=state.reinforcements[0].source.actor_id
        class Healed(Exception):
            pass
        steps=[]
        def consume(before,proof):
            step=complete_pc_melee_step(before,proof)
            if type(pc_melee_proof_event(step.proof)) is PcScarabHealingProof:
                steps.append(step)
                raise Healed
            return step.state
        def terminal(*_):
            self.fail(('paid arrival never recovered its accepted profile wound',_[0].enemy(actor).state.injury))
        with self.assertRaises(Healed):
            _run_pc_melee_loop(state,Constant(1),consume,terminal)
        step,=steps
        before=step.source.enemy(actor).state
        after=step.state.enemy(actor).state
        self.assertEqual((before.injury.wounds,after.injury.wounds),(1,0))
        self.assertEqual((before.weapon_inventory.active.charges,after.weapon_inventory.active.charges),(5,2))
        self.assertTrue(pc_melee_proof_event(step.proof).result.slot.executed)


if __name__ == '__main__':
    unittest.main()

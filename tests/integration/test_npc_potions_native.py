"""Finite component NPC potion Recover, effective profiles and calendar boundaries."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import scene, Ones
from tests.support.magic_weapon_battles import magic_battle, Threes
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof, npc_enhanced_profile, npc_potion_stock
from towr.domain.potion_models import ConsumableKind, ConsumableItem
from towr.domain.test_models import Skill, TestProfile, InlineProfile
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def potion_steps(result):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcNpcPotionRecoverProof)


def with_potions(source, *items, **changes):
    original = source.enemies[0]
    npc = replace(original.definition.generated_components, consumables=items, **changes)
    return replace(source,enemies=(npc.participant(original.state.actor_id,side=original.state.side),))


class NpcPotionsNativeTests(PcPreparedAssertions, TestCase):
    def test_champion_two_heals_consume_actual_wounds_without_fate(self):
        source = with_potions(scene(rounds=2,champion=True),ConsumableItem('health',ConsumableKind.HEALING,2,None),toughness=1)
        pc=source.party[0]
        source=replace(source,party=(replace(pc,pc=replace(pc.pc,strength=10,weapon_skill=3)),))
        result=run_pc_melee_scenario(source,Ones())
        first,second=potion_steps(result)
        self.assertIsNone(result.unsupported)
        self.assertEqual((first.proof.item.quantity,second.proof.item.quantity),(2,1))
        self.assertEqual((first.proof.selection.wound_sequence,second.proof.selection.wound_sequence),(1,2))
        self.assertTrue(all(w.healed for w in result.state.enemy('minion1').state.injury.wounds))
        self.assertFalse(npc_potion_stock(result.state,'minion1'))
        self.assertFalse(hasattr(result.state.enemy('minion1').state,'fate'))
        self.assertFalse(hasattr(second.proof,'fate_decline'))
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(first.source,replace(first.proof,item=replace(first.proof.item,quantity=3)))
        with self.assertRaises(ValueError):
            PcMeleeStep(first.state,first.proof)
        self.assert_same(source,factory=lambda _:Ones())

    def test_toughness_effect_expires_and_new_dose_is_legal_after_sunset(self):
        npc='generated-npc:1'
        source=with_potions(magic_battle('staff',rounds=3,pc_ws=1,npc_ws=1),
            ConsumableItem('tough',ConsumableKind.ENHANCEMENT,2,'toughness'))
        source=replace(source,battlefield=replace(source.battlefield,environment_boundaries=(
            PcEnvironmentBoundary('day:sunset','gm:sunset',3,EnvironmentMoment.SUNSET),)))
        result=run_pc_melee_scenario(source,Threes())
        first,second=potion_steps(result)
        self.assertEqual((first.source.round_state.round_number,second.source.round_state.round_number),(1,3))
        for step in (first,second):
            self.assertEqual(step.source.enemy(npc).state.current_resilience.toughness,20)
            self.assertEqual(step.state.enemy(npc).state.current_resilience.toughness,21)
            self.assertEqual(npc_enhanced_profile(step.state,npc,Skill.ENDURANCE,TestProfile(20,5)),TestProfile(21,5))
            self.assertEqual(npc_enhanced_profile(step.state,npc,Skill.MELEE,InlineProfile(1,5)),InlineProfile(1,5))
        self.assertEqual(npc_potion_stock(result.state,npc),())
        self.assert_same(source,factory=lambda _:Threes())

    def test_reason_enhancement_changes_real_casting_pool(self):
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        source=with_potions(scene(rounds=2),ConsumableItem('reason',ConsumableKind.ENHANCEMENT,1,'reason'))
        result=run_pc_melee_scenario(source,Ones())
        self.assertIsNone(result.unsupported)
        use,=potion_steps(result)
        cast,=tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcCastingTestProof)
        from towr.domain.pc_magic_actor_models import actor_willpower_test
        self.assertEqual(actor_willpower_test(cast.source,'minion1','actual:willpower').profile,TestProfile(4,5))
        self.assertEqual(use.proof.item.characteristic,'reason')

    def test_paid_full_profile_arrival_owns_its_stock_and_profile_heal(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import authored
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_npc_potion_models import build_npc_potion_recover, project_npc_potion
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.domain.turn_models import CombatRoundState,CombatTurnState,CombatActionDeclaration,CombatActionKind,CombatActionSlot,ActionSlotGrant
        description = reinforcement_source()
        context = description.battlefield.faith_context
        offer = context.miracle_offers[0]
        creature = replace(authored(),usable_hands=(WeaponGrip.LEFT,),
            consumables=(ConsumableItem('health',ConsumableKind.HEALING,2,None),))
        spec = replace(offer.reinforcements[0],npc=creature)
        context = replace(context,miracle_offers=(replace(offer,reinforcements=(spec,)),))
        description = replace(description,battlefield=replace(description.battlefield,faith_context=context))
        before = prepare_pc_melee_state(description)
        paid = PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        row, = paid.reinforcements
        actor = row.source.actor_id
        self.assertNotIn(actor,before.source.npc_activation_order)
        self.assertEqual(npc_potion_stock(before,actor),())
        self.assertEqual(npc_potion_stock(paid,actor),creature.consumables)
        # Preparation-only view: one accepted profile Wound on the actually
        # paid arrival, with a separate externally sourced condition.
        injury = replace(row.snapshot.state.injury,wounds=1,
            conditions=row.snapshot.state.injury.conditions.with_condition(Condition.DRAINED))
        snapshot = replace(row.snapshot,state=replace(row.snapshot.state,injury=injury))
        from towr.domain.pc_melee_result_models import pc_melee_round_participants
        clock = CombatRoundState(2,pc_melee_round_participants(paid),paid.round_state.side_order)
        turn = CombatTurnState(actor,snapshot.state.side,action_slots=(CombatActionSlot(1,
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD),))
        clock = replace(clock,active_turn=turn)
        view = MorrPhysicalView(paid,{'reinforcements':(replace(row,snapshot=snapshot),),'round_state':clock})
        proof = build_npc_potion_recover(view)
        self.assertEqual((proof.previous_injury.wounds,proof.injury.wounds),(1,0))
        self.assertTrue(proof.injury.conditions.has(Condition.DRAINED))
        self.assertIs(proof.selection.hand.value,WeaponGrip.LEFT.value)
        updates = project_npc_potion(view,proof)
        actual = MorrPhysicalView(view,updates)
        self.assertEqual(actual.enemy(actor).state.injury.wounds,0)
        self.assertEqual(npc_potion_stock(actual,actor),(replace(creature.consumables[0],quantity=1),))

    def test_arriving_full_creature_consumes_actual_paid_slot(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import authored
        from tests.integration.test_pc_morr_combat import commit,finish_turn,strike
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import (prepare_pc_melee_state,pc_melee_next_actor,
            pc_melee_round_participants,pc_melee_action_id,pc_melee_action_declaration)
        from towr.domain.turn_models import (CombatTurnStartRequest,CombatRoundAdvanceRequest,
            CombatActionSlotRequest,ActionSlotGrant,CombatActionKind)
        from towr.rules.turn_resolution import start_combat_turn,advance_combat_round,reserve_combat_action_slot
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        creature=replace(authored(),usable_hands=(WeaponGrip.LEFT,),
            consumables=(ConsumableItem('dose',ConsumableKind.ENHANCEMENT,1,'toughness'),))
        spec=replace(offer.reinforcements[0],npc=creature,
            arrival=replace(offer.reinforcements[0].arrival,close_actor_ids=('pc','minion1')))
        source=replace(source,max_rounds=2,battlefield=replace(source.battlefield,faith_context=replace(
            context,miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        state=prepare_pc_melee_state(source)
        state=PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        actor=state.reinforcements[0].source.actor_id
        for _ in range(8):
            if state.round_state.active_turn is None:
                if state.round_state.round_complete:
                    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
                        source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
                current=pc_melee_next_actor(state)
                state=commit(state,start_combat_turn(CombatTurnStartRequest(
                    pc_melee_action_id(state,current)+':start',state.round_state,current)))
            current=state.round_state.active_turn.actor_id
            declaration=pc_melee_action_declaration(state)
            state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
                pc_melee_action_id(state,current)+':reserve',state.round_state,current,declaration,ActionSlotGrant.STANDARD)))
            if current==actor:
                self.assertIs(declaration.kind,CombatActionKind.RECOVER)
                proof=resolve_reserved_pc_step(state,Ones(),_Decisions())
                self.assertIs(type(proof),PcNpcPotionRecoverProof)
                after=commit(state,proof)
                self.assertEqual(npc_potion_stock(after,actor),())
                self.assertEqual(after.enemy(actor).state.current_resilience.toughness,
                    creature.characteristics.toughness+1)
                return
            state=finish_turn(settle(strike(state,attacker_value=10)))
        self.fail('paid arrival never reached its own potion action')

    def test_paid_morr_profile_keeps_actual_potion_inventory_receipt(self):
        from tests.integration.test_pc_initial_morr_prayer import source as priest_source
        from tests.integration.test_pc_morr_combat import finish_turn,start_attack,commit
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.faith_scene_models import FaithCreatureFact
        from towr.domain.faith_morr_inventory_recover_models import MorrInventoryRecover
        from towr.domain.pc_npc_potion_models import build_npc_potion_recover
        source = with_potions(priest_source(),ConsumableItem('buff',ConsumableKind.ENHANCEMENT,1,'toughness'))
        source = replace(source,battlefield=replace(source.battlefield,faith_context=replace(source.battlefield.faith_context,
            creatures=(FaithCreatureFact('minion1',False),))))
        before = prepare_pc_melee_state(source)
        paid = PcMeleeStep(before,execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(before,'pc','minion1'))).state
        state = start_attack(finish_turn(paid))
        proof = build_npc_potion_recover(state)
        after = commit(state,proof)
        receipt, = after.morr_protections[0].entries
        self.assertIs(type(receipt),MorrInventoryRecover)
        self.assertEqual(receipt.proof,proof)
        self.assertEqual(receipt.state,after.enemy('minion1').state.injury)
        self.assertEqual(after.enemy('minion1').state.current_resilience.toughness,4)
        self.assertEqual(npc_potion_stock(after,'minion1'),())

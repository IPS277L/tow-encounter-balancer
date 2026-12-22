"""One real unopposed bow shot freezes and resolves every Zone recipient."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import magic_battle
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.attack_models import AttackOutcome
from towr.domain.enchanted_item_models import EnchantedItems, HailArrowUse
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.protection_models import UnopposedReason
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def hail_source(*,bow='warbow',npc=False,players=1,count=2,rounds=1,
        npc_toughness=20,pc_toughness=20,distance='medium',confirmation=None):
    source=magic_battle(bow,npc_magic=npc,players=players,count=count,rounds=rounds,
        npc_toughness=npc_toughness,pc_toughness=pc_toughness,distance=distance)
    if npc:
        enemy=source.enemies[0]
        descriptor=enemy.definition.generated_components
        arrow=HailArrowUse('arrow',1,descriptor.weapons[0].id,source.party[0].actor_id,confirmation)
        return replace(source,enemies=(replace(descriptor,
            enchanted_items=EnchantedItems(hail_arrows=(arrow,))).participant(enemy.state.actor_id),
            *source.enemies[1:]))
    member=source.party[0]
    arrow=HailArrowUse('arrow',1,'magic:test',source.enemy_activation_order[0],confirmation)
    return replace(source,party=(replace(member,enchanted_items=EnchantedItems(hail_arrows=(arrow,))),
        *source.party[1:]))


def shots(result):
    return tuple(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcAttackProof
        and proof.hail_arrow is not None)


class HailArrowNativeTests(PcPreparedAssertions, TestCase):
    def test_fixed_damage_and_zone_defeat(self):
        source=hail_source(npc_toughness=5,rounds=2)
        result=run_pc_melee_scenario(source,Constant(1))
        step,=shots(result)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.execution.resolution.attack.damage,6)
        self.assertGreater(proof.execution.resolution.attack.success_margin,1)
        self.assertIsNone(proof.request.kernel_request.attack.defender_test)
        self.assertEqual(proof.protection.unopposed_reasons,(UnopposedReason.HAIL_ARROW,))
        self.assertEqual(proof.hail_arrow.target_ids,source.enemy_activation_order)
        self.assertFalse(result.state.live_enemies)
        self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
        with self.assertRaises(ValueError):
            PcMeleeStep(step.source,replace(proof,hail_arrow=replace(proof.hail_arrow,target_ids=())))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_miss_spends_once_and_dragon_bow_keeps_other_arrow(self):
        source=hail_source(bow='dragon_bow',rounds=2)
        result=run_pc_melee_scenario(source,Constant(10))
        shot,=shots(result)
        proof=pc_melee_proof_event(shot.proof)
        self.assertIs(proof.execution.resolution.attack.outcome,AttackOutcome.MISS)
        self.assertFalse(proof.hail_arrow.tasks)
        self.assertFalse(proof.weapon_intent.dragon_fire)
        ordinary=tuple(p for p in result.state.history if type(p) is PcAttackProof
            and p.request.actor_id==source.party[0].actor_id and p.hail_arrow is None)
        self.assertTrue(any(row.weapon_intent.dragon_fire for row in ordinary))

    def test_npc_damage_to_two_pc_bodies(self):
        source=hail_source(npc=True,players=2,count=1,pc_toughness=3)
        result=run_pc_melee_scenario(source,Constant(3))
        shot,=shots(result)
        proof=pc_melee_proof_event(shot.proof)
        self.assertEqual(proof.hail_arrow.target_ids,source.pc_activation_order)
        self.assertIsNone(proof.execution.resolution.attack.defender_test)
        secondary=next(p for p in result.state.history if type(p) is PcMagicEffectProof
            and p.task.id.startswith(proof.hail_arrow.action_id))
        self.assertEqual(secondary.task.target_id,source.pc_activation_order[1])
        self.assertEqual(secondary.task.value,6)
        self.assert_same(source,factory=lambda seed:Constant(3))

    def test_friendly_victim_in_actual_target_zone(self):
        source=hail_source(players=2,count=1,distance='short',npc_toughness=3,pc_toughness=3)
        result=run_pc_melee_scenario(source,Constant(3))
        shot,=shots(result)
        proof=pc_melee_proof_event(shot.proof)
        self.assertIn(source.party[1].actor_id,proof.hail_arrow.target_ids)
        self.assertNotIn(source.party[0].actor_id,proof.hail_arrow.target_ids)
        effects=tuple(p for p in result.state.history if type(p) is PcMagicEffectProof)
        self.assertIn(source.party[1].actor_id,tuple(row.task.target_id for row in effects))
        # Defeating the last opponent never abandons the allied Wound lifecycle.
        self.assertFalse(shot.state.live_enemies)
        self.assertEqual(result.state.participant(source.party[1].actor_id).daily_wounds.wound_count,1)
        self.assertIsNone(result.state.magic_pending)

    def test_self_counts_in_target_zone_snapshot(self):
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_hail_arrow_models import hail_zone_victims
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        source=hail_source()
        actor=source.pc_activation_order[0]
        target=source.enemy_activation_order[0]
        snapshot=tactical_snapshot(source,actor)
        zone=snapshot.battlefield.spatial.placement_for(target).zone_id
        field=with_actor_placement(snapshot.battlefield,actor,zone)
        self.assertEqual(hail_zone_victims(MorrPhysicalView(snapshot,{'battlefield':field}),target),
            (*source.pc_activation_order,*source.enemy_activation_order))

    def test_defenceless_collateral_receives_wound_even_with_high_resilience(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.condition_models import Condition
        from towr.domain.injury_models import ProfileWoundResult
        source=hail_source()
        primary,secondary=source.enemy_activation_order
        fact=exposure(target=secondary,anchor_actor_id=source.pc_activation_order[0],rating=100,
            failure_conditions=(Condition.DEFENCELESS,))
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        result=run_pc_melee_scenario(source,Constant(1))
        step,=shots(result)
        self.assertTrue(step.source.enemy(secondary).state.injury.conditions.has(Condition.DEFENCELESS))
        effect,=(p for p in result.state.history if type(p) is PcMagicEffectProof)
        self.assertEqual(effect.task.target_id,secondary)
        self.assertIs(type(effect.result),ProfileWoundResult)
        self.assertTrue(result.state.enemy(secondary).state.injury.defeated)
        self.assertFalse(result.state.enemy(primary).state.injury.defeated)

    def test_explicit_sturdy_shortbow(self):
        source=hail_source(bow='shortbow',confirmation='gm:sturdy')
        result=run_pc_melee_scenario(source,Constant(1))
        step,=shots(result)
        self.assertEqual(pc_melee_proof_event(step.proof).execution.resolution.attack.damage,6)

    def test_actual_daemon_arrival_uses_its_own_arrow_without_fate(self):
        from tests.integration.test_daemon_rift_native import daemon_scene,BattleDice,DAEMON_ROLL
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        ranged=hail_source(npc=True,count=1)
        npc=ranged.enemies[0].definition.generated_components
        npc=replace(npc,enchanted_items=EnchantedItems(hail_arrows=(
            HailArrowUse('arrow',1,npc.weapons[0].id,'pc1'),)))
        source=daemon_scene(npc=npc)
        result=run_pc_melee_scenario(source,BattleDice(DAEMON_ROLL,follow_up=3))
        step,=shots(result)
        proof=pc_melee_proof_event(step.proof)
        arrival,=(row.result for row in step.source.history if type(row) is PcMagicEffectProof
            and row.task.kind is PcMagicTaskKind.MISCAST_DAEMON)
        self.assertEqual(proof.request.actor_id,arrival.actor_id)
        self.assertEqual(proof.hail_arrow.target_ids,('pc1','minion1'))
        self.assertTrue(proof.hail_arrow.hit)
        self.assertIsNone(proof.glorious)
        self.assertIsNone(proof.fate_decline)
        self.assert_same(source,factory=lambda _:BattleDice(DAEMON_ROLL,follow_up=3))

    def test_declared_bilocation_body_reveals_then_other_body_takes_damage(self):
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_spatial_spells import unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario,steps
        from towr.domain.pc_bilocation_combat import PcBilocationRevealProof
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        base=unmemorised(scenario(RangedWeaponRange.MEDIUM,damage=1))
        ranged=hail_source(npc=True,count=1)
        npc=ranged.enemies[0].definition.generated_components
        npc=replace(npc,enchanted_items=EnchantedItems(hail_arrows=(
            HailArrowUse('arrow',1,npc.weapons[0].id,'pc1',target_body=BilocationBody.SECOND),)))
        member=replace(base.party[0],pc=replace(base.party[0].pc,toughness=3))
        field=replace(base.battlefield,bilocations=(replace(base.battlefield.bilocations[0],
            second_zone_id='arena:zone:0'),))
        source=replace(base,party=(member,),enemies=(npc.participant('minion1'),),
            npc_ranged_policies=(replace(ranged.npc_ranged_policies[0],actor_id='minion1'),),
            battlefield=field)
        source=with_spells(source,seed())
        result=run_pc_melee_scenario(source,Constant(3))
        step,=shots(result)
        shot=pc_melee_proof_event(step.proof).hail_arrow
        self.assertEqual(len(shot.target_ids),2)
        reveal,=steps(result,PcBilocationRevealProof)
        self.assertNotEqual(reveal.proof.impact.target.body_id,'pc1')
        task,=shot.tasks
        self.assertEqual(task.bilocation_target.body_id,'pc1')
        self.assertEqual(result.state.participant('pc1').daily_wounds.wound_count,1)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_primary_wound_and_protected_collateral_finish_in_faith_journal(self):
        from tests.integration.test_pc_heed_casting import protected_scene,warded_casting_boundary
        from towr.domain.pc_oath_models import LadyWoundDecisions
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions,complete_pc_melee_step
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        base=protected_scene()
        ranged=hail_source(npc=True,count=1)
        enemy=ranged.enemies[0].definition.generated_components
        enemy=replace(enemy,enchanted_items=EnchantedItems(hail_arrows=(
            HailArrowUse('arrow',1,enemy.weapons[0].id,'morr'),)))
        source=replace(base,enemies=(enemy.participant('minion1'),),
            party=tuple(replace(p,pc=replace(p.pc,toughness=3)) for p in base.party),
            npc_ranged_policies=(replace(ranged.npc_ranged_policies[0],actor_id='minion1'),),
            battlefield=replace(base.battlefield,initial_range=RangedWeaponRange.MEDIUM),
            facts=replace(base.facts,all_opponents_close=False))
        state=warded_casting_boundary(source,protect='pc')
        decisions=LadyWoundDecisions(_Decisions())
        rng=Constant(3)
        decisions.bind_oath_state(state)
        proof=resolve_reserved_pc_step(state,rng,decisions)
        self.assertEqual(proof.hail_arrow.target_ids,('morr','pc'))
        state=complete_pc_melee_step(state,proof).state
        self.assertEqual(state.pending_actor_id,'morr')
        while state.magic_pending is not None or state.pending or state.pending_wound is not None:
            decisions.bind_oath_state(state)
            continuation=resolve_pc_reaction_step(state,rng,decisions) or resolve_pending_pc_step(state,rng,decisions)
            state=complete_pc_melee_step(state,continuation).state
        ledger,=state.morr_protections
        self.assertEqual(ledger.state,state.participant('pc').injury)
        self.assertEqual(state.participant('pc').daily_wounds.wound_count,1)
        self.assertEqual(state.participant('morr').daily_wounds.wound_count,1)
        self.assertFalse(ledger.dead)


class HailArrowReactionTests(PcPreparedAssertions, TestCase):
    def test_stand_and_shoot_uses_actual_arrow_once_at_charge(self):
        from tests.support.talent_sources import paid_talent
        from tests.support.magic_weapon_battles import run_native
        from towr.domain.enchanted_item_models import HailArrowWindow
        from towr.domain.talent_catalog import TalentId
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
        from towr.domain.pc_aim_models import current_pc_aim
        source=hail_source(count=2)
        runner=source.party[0]
        runner=replace(runner,pc=replace(runner.pc,initiative=4,awareness=5),
            talents=(paid_talent(TalentId.STAND_AND_SHOOT),),talent_facts=None,
            enchanted_items=replace(runner.enchanted_items,hail_arrows=(replace(runner.enchanted_items.hail_arrows[0],
                window=HailArrowWindow.STAND_AND_SHOOT),)))
        source=replace(source,party=(runner,))
        result=run_native(self,source,Constant(1))
        step,=tuple(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcImmediateStrikeProof
            and proof.hail_arrow is not None)
        proof=pc_melee_proof_event(step.proof)
        self.assertIs(type(proof.request.grant),StandAndShootGrant)
        self.assertEqual(proof.resolution.attack.damage,6)
        self.assertEqual(proof.protection.unopposed_reasons,(UnopposedReason.HAIL_ARROW,))
        self.assertIsNone(current_pc_aim(step.state,runner.actor_id))
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertTrue(all(row.hail_arrow is None for history in result.state.history if type(row:=pc_melee_proof_event(history)) is PcAttackProof))

    def test_detachment_hail_fixed_damage_and_collateral_before_closing_parent(self):
        from tests.integration.test_detachment_native import battle,strike_step,raw
        from tests.support.magic_weapon_battles import run_native
        from towr.domain.enchanted_item_models import HailArrowWindow
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        from towr.domain.pc_interceptor_models import PcInterceptorEndProof
        from towr.domain.pc_magic_models import PcMagicCleanupProof
        from towr.domain.pc_hail_arrow_models import PcReactionChargeAbandonedProof
        source=battle(WeaponKind.CROSSBOW)
        trooper,militia=source.enemies
        npc=militia.definition.generated_components
        weapon=replace(npc.weapons[0],kind=WeaponKind.WARBOW,initially_loaded=None)
        arrow=HailArrowUse('arrow',1,weapon.id,'ally:1',window=HailArrowWindow.DETACHMENT)
        npc=replace(npc,weapons=(weapon,),ranged=replace(npc.ranged,has_blackpowder_kit=None,has_blackpowder_lore=None),
            enchanted_items=EnchantedItems(hail_arrows=(arrow,)))
        source=replace(source,enemies=(trooper,npc.participant(militia.state.actor_id)),
            npc_ranged_policies=(pc_npc_ranged_policy_for_generated(npc,militia.state.actor_id),))
        class ReactionDice:
            rolls=0
            def randint(self,a,b):
                self.rolls+=1
                return 10 if self.rolls<=4 else 1
        result=run_native(self,source,ReactionDice())
        step=strike_step(result)
        proof=raw(step)
        self.assertIsNotNone(proof.hail_arrow)
        self.assertEqual(proof.resolution.attack.damage,6)
        self.assertGreater(len(proof.hail_arrow.target_ids),1)
        self.assertEqual(step.source.round_state,step.state.round_state)
        tail=tuple(raw(row) for row in result.steps[result.steps.index(step)+1:])
        cleanup=next(i for i,row in enumerate(tail) if type(row)is PcMagicCleanupProof and row.source_id==proof.hail_arrow.action_id)
        end=next(i for i,row in enumerate(tail) if type(row)is PcInterceptorEndProof)
        self.assertLess(cleanup,end)
        self.assertTrue(any(type(row)is PcMagicEffectProof and row.task in proof.hail_arrow.tasks for row in tail[:cleanup]))
        abandoned=next(i for i,row in enumerate(tail) if type(row)is PcReactionChargeAbandonedProof)
        self.assertLess(end,abandoned)
        abandonment=tail[abandoned]
        self.assertEqual(abandonment.reaction_id,proof.hail_arrow.action_id)
        self.assertEqual(abandonment.actor_id,'ally:1')
        slot=abandonment.round_state.active_turn.action_slots[-1]
        self.assertEqual(slot.abandonment,abandonment.abandonment)
        self.assertIsNone(slot.execution)
        self.assertFalse(any(type(row)is PcAttackProof and row.request.actor_id=='ally:1' for row in tail))
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        prepared_events=[]
        prepared=run_prepared_pc_melee(prepare_pc_melee_scenario(source),ReactionDice(),
            on_transition=lambda before,event,after:prepared_events.append(event))
        try:
            self.assertEqual(prepared.outcome,result.outcome)
            self.assertEqual(prepared.executed_actions,result.executed_actions)
            self.assertEqual(tuple(row.reaction_id for row in prepared_events
                if type(row)is PcReactionChargeAbandonedProof),(abandonment.reaction_id,))
        finally:
            prepared.close()

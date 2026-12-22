"""True enemy movement into Close permits one adjacent off-turn supporter."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,native_document
from tests.support.talent_sources import paid_talent
from towr.domain.generated_npc_models import GeneratedRangedFacts
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_detachment_models import DetachmentPermission,DetachmentTrigger
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_interceptor_models import PcInterceptorOpenProof,PcInterceptorEndProof
from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event,PcAttackProof
from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
from towr.domain.reload_models import ranged_weapon_is_loaded
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource
from towr.engine.pc_melee_runner import complete_pc_melee_step


def battle(weapon=None):
    source=magic_battle('sword',count=2,players=2,distance='long' if weapon is None else 'medium',
        rounds=2 if weapon is None else 1,pc_strength=1)
    a,b=source.enemies
    trooper=replace(a.definition.generated_components,support=NpcSupportSource('gm:trooper',supporting_action=True))
    militia=replace(b.definition.generated_components,support=NpcSupportSource('gm:militia',detachment=True))
    if weapon is not None:
        reflexes=paid_talent(TalentId.LIGHTNING_REFLEXES)
        trooper=replace(trooper,initiative=5,talents=(reflexes,))
        first,second=source.party
        second=replace(second,pc=replace(second.pc,initiative=5),talents=(reflexes,))
        source=replace(source,party=(first,second))
        if weapon is WeaponKind.CROSSBOW:
            militia=replace(militia,weapons=(WeaponItemSource('xbow',weapon,WeaponItemLocation.HELD,
                WeaponGrip.BOTH,initially_loaded=True),),ranged=GeneratedRangedFacts(3,5,True,None,None),
                initiative=3,awareness=3,dexterity=3)
            source=replace(source,enemies=(trooper.participant(a.state.actor_id),militia.participant(b.state.actor_id)),
                npc_ranged_policies=(pc_npc_ranged_policy_for_generated(militia,b.state.actor_id),))
        else:
            militia=replace(militia,weapons=(WeaponItemSource('throw',weapon,WeaponItemLocation.HELD,
                WeaponGrip.BOTH if weapon is WeaponKind.WEIGHTED_NET else WeaponGrip.LEFT),),throwing=5,ballistic_skill=3,
                strength=4 if weapon is WeaponKind.WEIGHTED_NET else militia.strength)
    return replace(source,enemies=(trooper.participant(a.state.actor_id),militia.participant(b.state.actor_id)),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION),
        facts=replace(source.facts,no_ambush=False))


def raw(step):return pc_melee_proof_event(step.proof)


def strike_step(result):
    return next(row for row in result.steps if type(raw(row)) is PcImmediateStrikeProof
        and type(raw(row).request.grant) is DetachmentPermission)


class DetachmentNativeTests(TestCase):
    def run_checked(self,source):
        import json
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        return run_pc_melee_scenario(restored,Constant(10))

    def assert_prepared(self,source,result):
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        from dataclasses import fields
        from towr.domain.pc_melee_result_models import PcMeleeState
        index=0
        def observe(before,proof,after):
            nonlocal index
            reference=result.steps[index]
            self.assertIs(type(proof),type(raw(reference)))
            # Compare actual physical/clock/resource fields without recursively
            # copying the source-bound reaction DAG at every subsequent step.
            for field in fields(PcMeleeState):
                if field.name not in ('history','faith_combat_steps'):
                    self.assertEqual(getattr(after,field.name),getattr(reference.state,field.name),field.name)
            self.assertEqual(len(after.history),len(reference.state.history))
            index+=1
        summary=run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(10),on_transition=observe)
        try:
            self.assertEqual(index,len(result.steps))
            self.assertEqual(summary.outcome,result.outcome)
            self.assertEqual(summary.executed_actions,result.executed_actions)
        finally:
            summary.close()

    def test_true_close_entry_moves_one_supporter_and_charges_without_own_slot(self):
        source=battle()
        result=self.run_checked(source)
        step=strike_step(result)
        proof=raw(step);grant=proof.request.grant
        self.assertTrue(grant.charge)
        self.assertIs(grant.skill,Skill.MELEE)
        self.assertEqual(grant.actor_id,source.enemy_activation_order[1])
        self.assertEqual(grant.target_id,'ally:1')
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertEqual(step.source.round_state.active_turn.actor_id,grant.target_id)
        from towr.rules.charge_action_execution import CHARGE_MELEE_BONUS_RULE_ID
        self.assertTrue(any(mod.rule_id==CHARGE_MELEE_BONUS_RULE_ID for mod in
            proof.request.kernel_request.attack.attacker_test.dice_modifiers))
        opening=next(row for row in result.steps if type(raw(row)) is PcInterceptorOpenProof
            and raw(row).trigger==grant.trigger)
        self.assertEqual(raw(opening).candidates,(grant.actor_id,))
        self.assertIs(type(raw(opening).trigger),DetachmentTrigger)
        move=next(row for row in result.steps if type(raw(row)) is PcInterceptorMovementProof)
        self.assertEqual(raw(move).result.completed_zone_ids,(f'{source.facts.zone_id}:zone:0',))
        self.assertEqual(move.source.battlefield.spatial.free_move_used_entity_ids,
            move.state.battlefield.spatial.free_move_used_entity_ids)
        close=next(row for row in result.steps if type(raw(row)) is PcInterceptorEndProof)
        self.assertEqual(close.state.pending,opening.source.pending)
        self.assertEqual(close.state.interceptions,())
        self.assertTrue(any(type(raw(row)) is PcAttackProof and raw(row).request.actor_id==grant.target_id
            for row in result.steps[result.steps.index(close)+1:]))
        with self.assertRaises((TypeError,ValueError)):
            complete_pc_melee_step(step.state,proof)
        self.assert_prepared(source,result)

    def test_ready_crossbow_is_fired_and_reload_begins_before_own_turn(self):
        source=battle(WeaponKind.CROSSBOW)
        result=self.run_checked(source)
        step=strike_step(result)
        proof=raw(step);grant=proof.request.grant
        self.assertFalse(grant.charge)
        self.assertIs(grant.skill,Skill.SHOOTING)
        self.assertTrue(ranged_weapon_is_loaded(pc_npc_ranged_weapon(step.source,grant.actor_id)))
        self.assertFalse(ranged_weapon_is_loaded(pc_npc_ranged_weapon(step.state,grant.actor_id)))
        self.assertEqual(step.source.battlefield,step.state.battlefield)
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assert_prepared(source,result)

    def test_initial_close_without_enemy_entry_does_not_trigger(self):
        source=battle()
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source=replace(source,battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.CLOSE),
            facts=replace(source.facts,all_opponents_close=True))
        result=self.run_checked(source)
        self.assertFalse(any(type(raw(row)) is PcInterceptorOpenProof for row in result.steps))

    def test_throwing_spear_lands_and_area_charge_settles_before_parent(self):
        from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof,PcWeaponHazardProof
        for weapon,location in ((WeaponKind.THROWING_SPEAR,WeaponItemLocation.DROPPED),
                (WeaponKind.BLASTING_CHARGE,WeaponItemLocation.SPENT)):
            with self.subTest(weapon=weapon):
                result=self.run_checked(battle(weapon))
                step=strike_step(result)
                proof=raw(step);grant=proof.request.grant
                self.assertIs(grant.skill,Skill.THROWING)
                self.assertFalse(grant.charge)
                receipt=proof.throwing_inventory
                item_id=receipt.weapon_use.primary_item_id
                self.assertIs(receipt.after_inventory.item(item_id).location,location)
                self.assertIs(step.state.enemy(grant.actor_id).state.weapon_inventory.item(item_id).location,location)
                if location is WeaponItemLocation.DROPPED:
                    self.assertIn(receipt.item,step.state.briarroot_dropped_weapons)
                else:
                    tail=tuple(raw(row) for row in result.steps[result.steps.index(step)+1:])
                    end=next(i for i,row in enumerate(tail) if type(row) is PcInterceptorEndProof)
                    self.assertTrue(any(type(row) is PcWeaponHazardProof for row in tail[:end]))
                    self.assertTrue(any(type(row) is PcWeaponAreaEndProof and row.action_id==proof.request.id
                        for row in tail[:end]))

    def test_weighted_net_retains_actual_item_and_burden_binding(self):
        from towr.domain.pc_weighted_net_models import PcNetLocation
        from towr.domain.condition_models import Condition
        source=battle(WeaponKind.WEIGHTED_NET)
        result=self.run_checked(source)
        step=strike_step(result)
        proof=raw(step);grant=proof.request.grant
        self.assertIs(grant.skill,Skill.THROWING)
        self.assertFalse(grant.charge)
        landing=proof.weighted_net_landing
        self.assertIs(landing.item.location,PcNetLocation.FREE)
        self.assertEqual(step.state.weighted_nets,(landing.item,))
        self.assertEqual(step.state.battlefield,landing.state)
        # The same exact source on a successful Test owns the one binding.
        from tests.integration.test_familiar_combatant_native import native_prefix
        # The initial Trooper attacks on 10s; then the actual off-turn Net
        # attack's dice are 1s, with failing Protection on 10s.
        class NetHits:
            def __init__(self):self.calls=0
            def randint(self,a,b):
                self.calls+=1
                return 1 if 5<=self.calls<=7 else 10
        rows=native_prefix(source,NetHits(),predicate=lambda row:type(raw(row)) is PcImmediateStrikeProof)
        hit=raw(rows[-1]).weighted_net_landing
        self.assertIs(hit.item.location,PcNetLocation.BOUND)
        self.assertEqual(hit.item.bound_target_id,grant.target_id)
        self.assertTrue(rows[-1].state.participant(grant.target_id).injury.conditions.has(Condition.BURDENED))

    def test_failed_terrain_during_reaction_blocks_charge_attack(self):
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_interceptor_movement_models import PcInterceptorTerrainProof
        from towr.domain.condition_models import Condition
        source=battle()
        source=replace(source,battlefield=replace(source.battlefield,zone_features=(PcZoneFeatures(0,difficult_terrain=True),)))
        result=self.run_checked(source)
        terrain=next(row for row in result.steps if type(raw(row)) is PcInterceptorTerrainProof)
        actor=source.enemy_activation_order[1]
        self.assertEqual(raw(terrain).actor_id,actor)
        self.assertFalse(raw(terrain).result.succeeded)
        self.assertTrue(terrain.state.enemy(actor).state.injury.conditions.has(Condition.PRONE))
        self.assertFalse(any(type(raw(row)) is PcImmediateStrikeProof for row in result.steps))

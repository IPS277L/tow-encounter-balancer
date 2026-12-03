"""Actual Combatant Wounds across native actor roles, attacks, Miscasts and Hazards."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_familiar_magic_native import add_familiar,raw
from tests.integration.test_casting_window_native import PrefixDice
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_magic_scenarios import magic_scenario
from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,PcAttackProof
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import FamiliarEffect as E
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step


class _Reached(Exception):pass


def combatant_source(source,actor):
    source=add_familiar(source,actor,(E.COMBATANT,))
    def component(old):return replace(old,facts=replace(old.facts,nearby_confirmed=True,participation_confirmed=True))
    if actor in source.pc_activation_order:
        return replace(source,party=tuple(replace(row,familiar=component(row.familiar))
            if row.actor_id==actor else row for row in source.party))
    def update(rows):
        return tuple(replace(row.definition.generated_components,
            familiar=component(row.definition.generated_components.familiar)).participant(actor,side=row.state.side)
            if row.state.actor_id==actor else row for row in rows)
    return replace(source,enemies=update(source.enemies),npc_allies=update(source.npc_allies))


def native_prefix(source,rng,*,predicate=None):
    rows=[]
    def consume(before,proof):
        step=complete_pc_melee_step(before,proof);rows.append(step)
        reached=bool(step.state.familiar_destructions) if predicate is None else predicate(step)
        if reached:raise _Reached
        return step.state
    def terminal(state,stop):raise AssertionError(('actual Familiar transition was not reached',stop))
    try:_run_pc_melee_loop(prepare_pc_melee_state(source),rng,consume,terminal)
    except _Reached:return rows
    raise AssertionError('shared native loop did not reach its actual Familiar transition')


class FamiliarCombatantNativeTests(TestCase):
    def assert_cold(self,step):
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        self.assertEqual(replace(step.state),step.state)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(step.state,step.proof)

    def test_pc_attack_wound_replaces_familiar_before_table_fate_or_daily_record(self):
        source=combatant_source(make_pc_melee_scenario(max_rounds=1),'pc')
        source=replace(source,facts=replace(source.facts,outnumbering_bonus_approved=False))
        rows=native_prefix(source,PrefixDice((10,10,10,1,1,1,1,1,10,10,10)))
        step=rows[-1];proof=raw(step)
        self.assertIs(type(proof),PcAttackProof)
        self.assertEqual(step.state.participant('pc').injury.wounds,())
        self.assertEqual(step.state.participant('pc').daily_wounds.wound_count,0)
        self.assertEqual(step.state.participant('pc').fate,step.source.participant('pc').fate)
        self.assertIsNone(step.state.pending_wound)
        self.assertFalse(step.state.familiars[0].facts.alive)
        self.assertEqual(step.state.familiar_destructions[0].destruction,
            proof.execution.resolution.familiar_destruction)
        self.assert_cold(step)

    def test_enemy_profile_and_champion_use_actual_own_bodies_without_fate(self):
        for champion in (False,True):
            with self.subTest(champion=champion):
                source=make_pc_melee_scenario(max_rounds=1)
                player=replace(source.party[0],pc=replace(source.party[0].pc,strength=20))
                enemy=replace(npc(),injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION,
                    endurance=4 if champion else None).participant('minion1')
                source=combatant_source(replace(source,party=(player,),enemies=(enemy,)), 'minion1')
                source=replace(source,facts=replace(source.facts,outnumbering_bonus_approved=False))
                rows=native_prefix(source,PrefixDice((1,1,1,10,10,10)))
                step=rows[-1]
                self.assertEqual(step.state.familiar_destructions[0].owner_id,'minion1')
                body=step.state.enemy('minion1').state.injury
                self.assertEqual(body.wounds,() if champion else 0)
                self.assertFalse(body.dead if champion else body.defeated)
                self.assert_cold(step)

    def test_actual_random_and_fixed_miscast_wounds_replace_combatant(self):
        for table in ((10,10,10,1),(10,10,10,5)):
            with self.subTest(table=table):
                source=combatant_source(magic_scenario(reason=4),'pc1')
                rows=native_prefix(source,PrefixDice((9,9,9,9,*table)))
                step=rows[-1];proof=raw(step)
                self.assertIs(type(proof),PcMagicEffectProof)
                self.assertEqual(step.state.participant('pc1').injury.wounds,())
                self.assertEqual(step.state.participant('pc1').daily_wounds.wound_count,0)
                self.assertFalse(step.state.familiars[0].facts.alive)
                self.assertIsNone(step.state.pending_wound)
                self.assert_cold(step)

    def test_repeated_stagger_from_own_miss_then_hit_uses_combatant(self):
        source=make_pc_melee_scenario(max_rounds=1)
        player=replace(source.party[0],pc=replace(source.party[0].pc,toughness=100))
        source=combatant_source(replace(source,party=(player,),
            facts=replace(source.facts,outnumbering_bonus_approved=False)),'pc')
        rows=native_prefix(source,PrefixDice((10,10,10,1,1,1,1,1,10,10,10)))
        proof=raw(rows[-1])
        self.assertIs(type(proof),PcAttackProof)
        self.assertIsNotNone(proof.execution.resolution.stagger)
        self.assertTrue(proof.execution.resolution.stagger.wound_requested)
        self.assertEqual(rows[-1].state.participant('pc').injury.wounds,())
        self.assert_cold(rows[-1])

    def test_actual_blast_hazard_keeps_real_profile_residual_wounds(self):
        from tests.integration.test_throwing_weapon_execution import battle,Threes
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source=combatant_source(battle('blasting_charge',rounds=1),'generated-npc:1')
        rows=native_prefix(source,Threes())
        step=rows[-1];proof=raw(step)
        self.assertIs(type(proof),PcWeaponHazardProof)
        self.assertEqual(proof.result.shortfall,3)
        self.assertEqual(proof.result.profile_wound.wounds_requested,3)
        self.assertEqual(proof.result.profile_wound.wounds_inflicted,1)
        self.assertIsNotNone(proof.result.familiar_destruction)
        self.assertTrue(step.state.enemy('generated-npc:1').state.injury.defeated)
        self.assert_cold(step)

    def test_actual_self_blast_hazard_does_not_create_table_or_near_miss(self):
        from tests.integration.test_throwing_weapon_execution import battle,FirstAttackMisses
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source=battle('blasting_charge',rounds=1,hit=False,pc_toughness=1)
        actor=source.pc_activation_order[0]
        rows=native_prefix(combatant_source(source,actor),FirstAttackMisses())
        step=rows[-1];proof=raw(step)
        self.assertIs(type(proof),PcWeaponHazardProof)
        self.assertEqual(proof.request.actor_id,actor)
        self.assertIsNone(proof.result.pending_character_wound)
        self.assertIsNotNone(proof.result.familiar_destruction)
        self.assertEqual(step.state.participant(actor).injury.wounds,())
        self.assert_cold(step)

    def test_allied_profile_and_champion_sacrifice_uses_their_own_side_and_hp(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        for champion in (False,True):
            with self.subTest(champion=champion):
                source=make_pc_melee_scenario(max_rounds=1)
                player=replace(source.party[0],pc=replace(source.party[0].pc,weapon_skill=1,strength=1,melee=1))
                enemy=replace(npc(),weapon_skill=6,strength=20,toughness=100,melee=6).participant('minion1')
                ally=replace(npc(),weapon_skill=1,strength=1,melee=2,
                    injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION,
                    endurance=4 if champion else None).participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
                decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
                    *((MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True),) if not champion else ()))
                source=replace(source,party=(player,),enemies=(enemy,),npc_allies=(ally,),
                    player_side_activation_order=('pc','ally'),enemy_target_priority=('ally','pc'),
                    npc_defeat_decisions=decisions,facts=replace(source.facts,outnumbering_bonus_approved=False))
                rows=native_prefix(combatant_source(source,'ally'),PrefixDice((1,)*100))
                step=rows[-1]
                self.assertEqual(step.state.familiar_destructions[0].owner_id,'ally')
                body=step.state.enemy('ally').state.injury
                self.assertEqual(body.wounds,() if champion else 0)
                self.assertEqual(step.state.enemy('ally').state.side,CombatSide.PLAYERS_AND_ALLIES)
                self.assert_cold(step)

    def test_direct_catastrophic_death_is_not_a_wound_sacrifice(self):
        source=combatant_source(magic_scenario(reason=4,willpower=5),'pc1')
        rows=native_prefix(source,PrefixDice((9,9,9,9,10,10,10,10)),predicate=lambda step:
            type(raw(step)) is PcMagicEffectProof and step.state.participant('pc1').injury.dead)
        step=rows[-1]
        self.assertTrue(step.state.participant('pc1').injury.dead)
        self.assertTrue(step.state.familiars[0].facts.alive)
        self.assertEqual(step.state.familiar_destructions,())
        self.assert_cold(step)

    def test_paid_martyr_does_not_run_before_original_targets_combatant(self):
        from tests.integration.test_pc_martyr_native import scene,incoming
        from towr.domain.pc_martyr_prayer_models import pc_active_martyr_sources
        source=scene()
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(
            source.battlefield.faith_context,shallya_merciful_actor_ids=())))
        source=combatant_source(source,'patient')
        state=incoming(source)
        self.assertEqual(len(state.familiar_destructions),1)
        self.assertEqual(state.familiar_destructions[0].owner_id,'patient')
        self.assertEqual(state.participant('patient').injury.wounds,())
        self.assertEqual(state.participant('pc').injury.wounds,())
        self.assertIsNone(state.pending_wound)
        self.assertEqual(state.pending,())
        self.assertTrue(pc_active_martyr_sources(state))
        self.assertEqual(replace(state),state)

    def test_actual_martyr_recipient_can_sacrifice_own_combatant_without_a_table(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_martyr_native import scene,incoming
        from towr.domain.pc_martyr_models import execute_pc_martyr_wound,PcMartyrReturnProof
        from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
        from towr.engine.pc_melee_runner import _Decisions
        source=scene()
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(
            source.battlefield.faith_context,shallya_merciful_actor_ids=())))
        source=combatant_source(source,'pc')
        before=incoming(source)
        self.assertTrue(before.pending)
        transfer=execute_pc_martyr_wound(before,SequenceRandom(()),_Decisions())
        self.assertIs(type(transfer.result),FamiliarDestructionResult)
        step=PcMeleeStep(before,transfer)
        state=step.state
        self.assertEqual(state.familiar_destructions[0].owner_id,'pc')
        self.assertEqual(state.participant('pc').injury.wounds,())
        self.assertEqual(state.participant('patient').injury.wounds,())
        self.assertIsNone(state.pending_wound)
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,state)
        returned=PcMeleeStep(state,PcMartyrReturnProof(state,transfer.id)).state
        self.assertEqual(returned.pending,())
        self.assertEqual(replace(returned),returned)

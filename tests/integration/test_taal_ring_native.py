"""Ring of Taal borrows the actual Casting owner without granting Wizard Talent."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_countercasting_models import PcCastingCommitProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_taal_ring_models import RingOfTaal,RingOfTaalCast,RingOfTaalObservance,TAAL_RING_RULE_ID
from towr.domain.pc_magic_actor_models import actor_magic_state,actor_wizard
from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def ring_source(rounds=1,*,observance=True,events=(),casts=None):
    source=scenario_for(command_for(PcSpellId.OAKEN_SHIELD,count=1,allies=1,initial_range='short'))
    caster,ally=source.party
    caster=replace(caster,wizard=None,talents=(),pc=replace(caster.pc,reason=None,willpower=None),
        enchanted_items=replace(caster.enchanted_items,ring_of_taal=RingOfTaal(observance,
            casts if casts is not None else (RingOfTaalCast('cast',1),),events)))
    return replace(source,party=(caster,ally),max_rounds=rounds)


class TaalRingTests(PcPreparedAssertions, TestCase):
    def test_ring_nonwizard_casts_real_oaken_shield_at_4_4_level_two(self):
        source=ring_source()
        result=run_pc_melee_scenario(source,Constant(1))
        commit,=tuple(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        cast=commit.proof.casting
        self.assertEqual(cast.request.casting_request.rule_id,TAAL_RING_RULE_ID)
        self.assertEqual(cast.request.casting_request.test.profile.characteristic,4)
        self.assertEqual(cast.request.casting_request.test.profile.skill,4)
        self.assertEqual(cast.post_test.wizard_level,2)
        self.assertIs(cast.spell_id,PcSpellId.OAKEN_SHIELD)
        self.assertTrue(ongoing_armour_sources(commit.state,'pc'))
        self.assertIsNone(actor_wizard(commit.state,'pc'))
        self.assertFalse(actor_magic_state(commit.state,'pc').ring_casting_active)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_breach_and_amends_are_source_bound(self):
        source=ring_source(rounds=2,observance=False,
            casts=(RingOfTaalCast('cast1',1),RingOfTaalCast('cast2',2)),
            events=(RingOfTaalObservance('amends',2,True),))
        result=run_pc_melee_scenario(source,Constant(1))
        commit,=tuple(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(commit.source.round_state.round_number,2)

    def test_ring_pool_miscast_occurs_on_wearer_at_level_two(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_models import PcMiscastRollProof
        result=run_pc_melee_scenario(ring_source(),PrefixDice((9,9,9,1,1,1,1)))
        cast,=tuple(step.proof.casting for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(cast.post_test.wizard_level,2)
        self.assertIsNotNone(cast.preparation)
        roll,=tuple(step.proof for step in result.steps if type(step.proof) is PcMiscastRollProof)
        self.assertEqual(roll.actor_id,'pc')
        self.assertEqual(roll.request.pool_dice_count,3)
        self.assertEqual(actor_magic_state(result.state,'pc').miscast_dice,0)

    def test_ring_accumulates_separate_progress_and_penalizes_skipped_turn(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_models import PcMagicInterruptionProof
        source=ring_source(rounds=2)
        result=run_pc_melee_scenario(source,PrefixDice((1,10,10,10)))
        cast,=tuple(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertTrue(actor_magic_state(cast.state,'pc').ring_casting_active)
        self.assertEqual(actor_magic_state(cast.state,'pc').ring_casting_successes,1)
        self.assertIsNone(actor_magic_state(cast.state,'pc').casting_lore_id)
        interruption,=tuple(step for step in result.steps if type(step.proof) is PcMagicInterruptionProof)
        self.assertTrue(interruption.proof.ring_interruption)
        self.assertEqual(actor_magic_state(interruption.state,'pc').miscast_dice,1)

    def test_actual_npc_ring_uses_same_pool_and_ward(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.enchanted_item_models import EnchantedItems
        source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
        npc=replace(mage(),wizard=None,talents=(),reason=None,willpower=None,
            enchanted_items=EnchantedItems(ring_of_taal=RingOfTaal(True,(RingOfTaalCast('cast',1),))))
        source=replace(source,enemies=(npc.participant('minion1'),))
        result=run_pc_melee_scenario(source,Constant(1))
        cast,=tuple(step.proof.casting for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(cast.actor_id,'minion1')
        self.assertIs(cast.spell_id,PcSpellId.OAKEN_SHIELD)
        self.assertIsNone(cast.fate_decline)

    def test_explicit_initial_ring_seed_and_maintenance(self):
        from tests.integration.test_ongoing_dispelling_native import scene
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
        from towr.domain.enchanted_item_models import EnchantedItems
        from towr.domain.pc_ongoing_spell_models import PcOngoingMaintenanceProof
        source=scene()
        npc=replace(source.enemies[0].definition.generated_components,wizard=None,talents=(),
            reason=None,willpower=None,enchanted_items=EnchantedItems(ring_of_taal=RingOfTaal(True)))
        seed=PcInitialSpellSeed.from_initial(source.ongoing_spells[0])
        source=replace(source,ongoing_spells=(),enemies=(npc.participant('minion1'),))
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        with self.assertRaises(ValueError):
            prepare_pc_melee_state(replace(source,ongoing_spells=(seed.bind(source),)))
        seed=replace(seed,ring_cast=True)
        source=replace(source,ongoing_spells=(seed.bind(source),))
        result=run_pc_melee_scenario(source,Constant(1))
        maintenance,=tuple(step.proof for step in result.steps if type(step.proof) is PcOngoingMaintenanceProof)
        self.assertEqual(maintenance.request.test.profile.characteristic,4)
        self.assertEqual(maintenance.request.wizard_level,2)

    def test_ring_countercasting_uses_actual_ring_level(self):
        from tests.integration.test_countercasting_native import free_dispeller
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_countercasting_models import PcCountercastingProof
        source=ring_source()
        enemy=replace(mage(),talents=(*mage().talents,free_dispeller()),reason=5,willpower=10)
        source=replace(source,enemies=(enemy.participant(source.enemy_activation_order[0]),))
        result=run_pc_melee_scenario(source,PrefixDice((1,1,1,1,1,10,10)))
        reaction,=tuple(step.proof for step in result.steps if type(step.proof) is PcCountercastingProof)
        self.assertEqual(reaction.comparison.source.caster_wizard_level,2)
        self.assertIsNone(actor_magic_state(result.state,'pc').casting_lore_id)

    def test_wizard_and_ring_keep_separate_accumulated_progress(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_models import PcMagicInterruptionProof
        base=scenario_for(command_for(PcSpellId.OAKEN_SHIELD,count=1,allies=1,initial_range='short'))
        caster,ally=base.party
        ring=RingOfTaal(True,(RingOfTaalCast('cast2',2),))
        source=replace(base,max_rounds=2,party=(replace(caster,pc=replace(caster.pc,reason=3,willpower=5),enchanted_items=replace(
            caster.enchanted_items,ring_of_taal=ring)),ally))
        # Four initial dice (one success), followed by misses; second round
        # begins the Ring's own independent four-die Test.
        result=run_pc_melee_scenario(source,PrefixDice((1,10,10,10)))
        casts=tuple(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(len(casts),2)
        before,after=casts
        first=actor_magic_state(before.state,'pc')
        self.assertEqual(first.casting_successes,1)
        self.assertEqual(first.ring_casting_successes,0)
        self.assertEqual(after.proof.casting.request.casting_request.state.casting_successes,0)
        both=actor_magic_state(after.state,'pc')
        self.assertEqual(both.casting_successes,1)
        self.assertTrue(both.ring_casting_active)
        interruption,=tuple(step.proof for step in result.steps if type(step.proof) is PcMagicInterruptionProof)
        self.assertFalse(interruption.ring_interruption)

    def test_source_switch_resolves_current_pool_before_new_test(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        from towr.domain.pc_magic_models import PcMagicInterruptionProof,PcMiscastRollProof
        source=magic_scenario(reason=3,willpower=5,rounds=2,enemies=1,
            level=4,spells=(PcSpellId.OAKEN_SHIELD,),lores=('battle_magic',))
        caster=source.party[0]
        ring=RingOfTaal(True,(RingOfTaalCast('cast',2),))
        source=replace(source,party=(replace(caster,enchanted_items=replace(
            caster.enchanted_items,ring_of_taal=ring)),))
        result=run_pc_melee_scenario(source,PrefixDice((9,9,9,10,10,1,1,1,1,1,1,1,1)))
        switch,=tuple(step for step in result.steps if type(step.proof) is PcMagicInterruptionProof
            and step.proof.source_action_id.endswith(':ring-source-switch'))
        roll=next(step for step in result.steps if type(step.proof) is PcMiscastRollProof)
        self.assertEqual(roll.proof.request.pool_dice_count,3)
        second=next(step for step in result.steps if type(step.proof) is PcCastingTestProof
            and step.source.round_state.round_number==2)
        self.assertLess(result.steps.index(switch),result.steps.index(roll))
        self.assertLess(result.steps.index(roll),result.steps.index(second))
        self.assertEqual(second.proof.request.casting_request.state.miscast_dice,0)

    def test_switch_to_level_one_before_offensive_cast(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        from towr.domain.pc_magic_models import PcMagicInterruptionProof,PcMiscastRollProof
        source=magic_scenario(reason=8,willpower=10,rounds=2,enemies=1,
            level=1,spells=(PcSpellId.LIGHTNING_BLAST,),lores=('elementalism',))
        caster=source.party[0]
        ring=RingOfTaal(True,(RingOfTaalCast('cast',1),))
        source=replace(source,party=(replace(caster,enchanted_items=replace(
            caster.enchanted_items,ring_of_taal=ring)),))
        result=run_pc_melee_scenario(source,PrefixDice((9,9,1,1,10,10,1,1,1,1,1,1,1,1,1,1,1)))
        switch,=tuple(step for step in result.steps if type(step.proof) is PcMagicInterruptionProof
            and step.proof.source_action_id.endswith(':ring-source-switch'))
        roll=next(step for step in result.steps if type(step.proof) is PcMiscastRollProof)
        second=next(step for step in result.steps if type(step.proof) is PcCastingTestProof
            and step.source.round_state.round_number==2)
        self.assertEqual(roll.proof.request.pool_dice_count,2)
        self.assertLess(result.steps.index(switch),result.steps.index(roll))
        self.assertLess(result.steps.index(roll),result.steps.index(second))
        self.assertEqual(second.proof.request.casting_request.state.miscast_dice,0)

    def test_paid_arrival_with_full_creature_ring_has_actual_cast(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import authored
        from tests.integration.test_pc_morr_combat import commit,finish_turn,strike
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import (prepare_pc_melee_state,PcMeleeStep,pc_melee_next_actor,
            pc_melee_round_participants,pc_melee_action_id,pc_melee_action_declaration)
        from towr.domain.turn_models import (CombatTurnStartRequest,CombatRoundAdvanceRequest,
            CombatActionSlotRequest,ActionSlotGrant)
        from towr.rules.turn_resolution import start_combat_turn,advance_combat_round,reserve_combat_action_slot
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.domain.enchanted_item_models import EnchantedItems
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_countercasting_models import PcCastingTestProof,build_pc_casting_commit
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        creature=replace(authored(),usable_hands=(WeaponGrip.LEFT,),
            enchanted_items=EnchantedItems(ring_of_taal=RingOfTaal(True,(RingOfTaalCast('cast',2),))))
        spec=replace(offer.reinforcements[0],npc=creature)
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
                proof=resolve_reserved_pc_step(state,Constant(1),_Decisions())
                self.assertIs(type(proof),PcCastingTestProof)
                self.assertEqual(proof.request.casting_request.rule_id,TAAL_RING_RULE_ID)
                after=commit(state,proof)
                cast=build_pc_casting_commit(after)
                final=commit(after,cast)
                self.assertIs(cast.casting.spell_id,PcSpellId.OAKEN_SHIELD)
                self.assertTrue(ongoing_armour_sources(final,actor))
                return
            state=finish_turn(settle(strike(state,attacker_value=10)))
        self.fail('paid arrival never reached its declared Ring Casting')

    def test_bilocation_shares_one_ring_progress_across_body_focus(self):
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_spatial_spells import unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario,steps
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_bilocation_models import BilocationBody,PcBilocationTurn
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        source=unmemorised(scenario(R.MEDIUM,damage=1))
        caster,=source.party
        fact,=source.battlefield.bilocations
        fact=replace(fact,turns=(PcBilocationTurn(1,BilocationBody.FIRST),PcBilocationTurn(2,BilocationBody.SECOND)))
        ring=RingOfTaal(True,(RingOfTaalCast('cast1',1,BilocationBody.FIRST),
            RingOfTaalCast('cast2',2,BilocationBody.SECOND)))
        source=with_spells(replace(source,max_rounds=2,party=(replace(caster,enchanted_items=replace(
            caster.enchanted_items,ring_of_taal=ring)),),
            battlefield=replace(source.battlefield,bilocations=(fact,))),seed())
        result=run_pc_melee_scenario(source,PrefixDice((1,10,10,10)))
        first,second=steps(result,PcCastingTestProof)
        self.assertEqual(second.proof.request.casting_request.state.casting_successes,1)
        self.assertEqual(second.proof.request.casting_request.state.miscast_dice,0)

    def test_arriving_daemon_casts_from_actual_ring(self):
        from tests.integration.test_daemon_rift_native import daemon_scene,BattleDice,DAEMON_ROLL
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.enchanted_item_models import EnchantedItems
        npc=replace(mage(),wizard=None,talents=(),enchanted_items=EnchantedItems(
            ring_of_taal=RingOfTaal(True,(RingOfTaalCast('cast',1),))))
        source=daemon_scene(npc=npc)
        result=run_pc_melee_scenario(source,BattleDice(DAEMON_ROLL,follow_up=3))
        cast,=tuple(step.proof.casting for step in result.steps if type(step.proof) is PcCastingCommitProof
            and step.proof.casting.request.casting_request.rule_id==TAAL_RING_RULE_ID)
        self.assertIs(cast.spell_id,PcSpellId.OAKEN_SHIELD)
        self.assertIsNone(cast.fate_decline)

    def test_recast_ring_release_retains_ring_maintenance_profile(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from tests.integration.test_spatial_miscast_native import scene,effects
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_spell_recast_models import PcMiscastRecastTarget
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        from towr.domain.pc_ongoing_spell_models import _maintenance_candidate
        from towr.domain.pc_taal_ring_models import release_from_ring
        source=magic_scenario(reason=3,willpower=5,rounds=2,enemies=1,level=1,
            spells=(PcSpellId.OAKEN_SHIELD,),lores=('battle_magic',))
        caster,=source.party
        ring=RingOfTaal(True,(RingOfTaalCast('cast1',1),RingOfTaalCast('cast2',2)))
        source=replace(source,party=(replace(caster,wizard=None,talents=(),enchanted_items=replace(
            caster.enchanted_items,ring_of_taal=ring)),),
            battlefield=replace(scene().battlefield,miscast_recast_targets=(
                PcMiscastRecastTarget('pc1','oaken_shield','gm:recast',('pc1',)),)),facts=scene().facts)
        class Dice:
            def __init__(self):
                self.values=iter((1,1,1,1,10,10,9,9,9,10,7,8,8))
            def randint(self,low,high):
                return low if low==0 else next(self.values,10)
        result=run_pc_melee_scenario(source,Dice())
        repeat,=effects(result,PcMagicTaskKind.MISCAST_RECAST)
        original,repeated=pc_cast_spell_lifetimes(repeat.state)
        self.assertTrue(release_from_ring(repeat.state,repeated.creation_history_index))
        self.assertTrue(release_from_ring(repeat.state,original.creation_history_index))
        from towr.domain.pc_magic_models import PcMagicCleanupProof
        settled=next(step.state for step in result.steps if type(step.proof) is PcMagicCleanupProof)
        request=_maintenance_candidate(settled,repeated,'minion1','actual:maintain:repeat')
        self.assertEqual(request.test.profile.characteristic,4)
        self.assertEqual(request.test.profile.skill,4)
        self.assertEqual(request.wizard_level,2)

"""Actual Ashur, Staff and Wyrdstone effects through paid native Casting."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_improvised_spell_tiers import source_for, spell_for, ImprovisedTier
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_pc_morr_combat import Constant
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.unit.test_grimoire_physical import book
from towr.domain.arcane_item_models import ArcaneItems, WyrdstoneUse
from towr.domain.magic_models import BOOK_OF_ASHUR_RULE_ID
from towr.domain.pc_arcane_casting_models import wyrdstone_exposures
from towr.domain.pc_countercasting_models import PcCastingTestProof, completed_casting_proofs
from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def source_with(items, *, book_location=None, literacy=True, tier=ImprovisedTier.PETTY, rounds=1):
    spell = spell_for(tier)
    source = source_for(spell,reason=3,rounds=rounds)
    member, = source.party
    member = replace(member,pc=replace(member.pc,willpower=5))
    if items.crystal_ball:
        member = replace(member,pc=replace(member.pc,initiative=4,awareness=5))
    tools = ()
    if book_location is not None:
        tool = book(location=book_location)
        if book_location is WeaponItemLocation.HELD:
            tool = replace(tool,initial_grip=WeaponGrip.RIGHT)
        tools = (tool,)
        items = replace(items,book_of_ashur='book',book_literacy_confirmed=literacy)
    return replace(source,party=(replace(member,pc=replace(member.pc,tools=tools),
        wizard=replace(member.wizard,arcane_items=items)),))


def casting_steps(result):
    return tuple(pc_melee_proof_event(step.proof) for step in result.steps
        if type(pc_melee_proof_event(step.proof)) is PcCastingTestProof)


class ArcaneCastingNativeTests(PcPreparedAssertions, TestCase):
    def test_book_actual_reading_halves_cv_and_locks_nines_and_tens(self):
        source=source_with(ArcaneItems(),book_location=WeaponItemLocation.HELD)
        # One success meets the discounted CV 1, but 10 adds one Miscast die.
        result=run_pc_melee_scenario(source,PrefixDice((1,10,8)))
        start,=casting_steps(result)
        self.assertTrue(start.intent.use_ashur)
        casting=start.execution.casting
        self.assertEqual(casting.latest_roll_successes,1)
        self.assertEqual(casting.miscast_dice_added,1)
        self.assertIn(BOOK_OF_ASHUR_RULE_ID,casting.test.trace.applied_rule_ids)
        release,=completed_casting_proofs(result.state.history)
        self.assertIsNotNone(release.targets)
        self.assertEqual(release.post_test.decision.follow_ups[0].casting_value,1)
        self.assert_same(source,lambda _:PrefixDice((1,10,8)))

    def test_carried_book_uses_actual_equipment_preparation(self):
        source=source_with(ArcaneItems(),book_location=WeaponItemLocation.CARRIED)
        result=run_pc_melee_scenario(source,Constant(1))
        start,=casting_steps(result)
        self.assertTrue(start.intent.use_ashur)
        self.assertTrue(any(type(pc_melee_proof_event(step.proof)) is PcGrimoireEquipmentProof
            for step in result.steps))

    def test_staff_boosts_actual_potency_without_funding_cv(self):
        source=source_with(ArcaneItems(staff_of_power='weapon'))
        result=run_pc_melee_scenario(source,Constant(1))
        start,=casting_steps(result)
        self.assertEqual(start.execution.casting.latest_roll_successes,3)
        release,=completed_casting_proofs(result.state.history)
        self.assertEqual(release.targets.targets[0].potency.base_potency,4)
        self.assertEqual(release.post_test.decision.follow_ups[0].potency_bonus,1)
        from towr.domain.magic_models import STAFF_OF_POWER_RULE_ID
        self.assertIn(STAFF_OF_POWER_RULE_ID,release.targets.applied_rule_ids)
        weak=run_pc_melee_scenario(source,PrefixDice((1,8,8)))
        waiting,=completed_casting_proofs(weak.state.history)
        self.assertIsNone(waiting.targets) # Unfunded CV2 despite increased Potency.
        self.assert_same(source,lambda _:Constant(1))

    def test_wyrdstone_only_consumed_on_actual_declared_test(self):
        source=source_with(ArcaneItems(),rounds=1)
        identifier=source.id+':r1:pc1:willpower'
        member,=source.party
        items=ArcaneItems(wyrdstone=(WyrdstoneUse(identifier),WyrdstoneUse(source.id+':r1:pc1:bilocation:second:willpower')))
        source=replace(source,party=(replace(member,wizard=replace(member.wizard,arcane_items=items)),))
        result=run_pc_melee_scenario(source,Constant(1))
        start,=casting_steps(result)
        self.assertEqual(start.execution.casting.latest_roll_successes,5)
        self.assertEqual(start.execution.casting.wyrdstone_successes,2)
        self.assertEqual(start.execution.casting.miscast_dice_added,2)
        exposure,=wyrdstone_exposures(result.state,'pc1')
        self.assertEqual(exposure.id,identifier+':wyrdstone')
        self.assertEqual(exposure.degree.value,'profane')
        self.assert_same(source,lambda _:Constant(1))

    def test_book_unreadable_does_not_remove_intuitive_casting(self):
        source=source_with(ArcaneItems(),book_location=WeaponItemLocation.HELD,literacy=False)
        battle=run_pc_melee_scenario(source,Constant(1))
        start,=casting_steps(battle)
        self.assertTrue(start.intent is None or not start.intent.use_ashur)
        release,=completed_casting_proofs(battle.state.history)
        self.assertEqual(release.post_test.decision.follow_ups[0].casting_value,2)

    def test_actual_bookrest_can_supply_ashur(self):
        from tests.unit.test_pc_grimoire import source as familiar_source
        from tests.unit.test_familiar_models import familiar_talent
        from towr.domain.talent_catalog import FamiliarEffect
        holder=familiar_source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True)
        source=source_with(ArcaneItems())
        member=source.party[0]
        familiar=holder.party[0]
        wizard=replace(member.wizard,arcane_items=ArcaneItems(book_of_ashur='book',book_literacy_confirmed=True))
        member=replace(member,pc=replace(member.pc,tools=familiar.pc.tools),wizard=wizard,
            talents=(*member.talents,familiar_talent(FamiliarEffect.BOOKREST)),familiar=familiar.familiar)
        source=replace(source,party=(member,))
        battle=run_pc_melee_scenario(source,Constant(1))
        start,=casting_steps(battle)
        self.assertTrue(start.intent.use_ashur)
        self.assertFalse(any(type(pc_melee_proof_event(step.proof)) is PcGrimoireEquipmentProof for step in battle.steps))
        self.assertEqual(battle.state.participant('pc1').tool_inventory.items[0].location,WeaponItemLocation.FAMILIAR_HELD)

    def test_wyrdstone_actual_exposure_added_to_day(self):
        from towr.domain.condition_models import Condition
        from towr.domain.corruption_models import ChaosExposure, ChaosExposureDegree, DailyChaosExposure
        from towr.domain.pc_aftermath_models import PcAftermathOpportunity, pc_aftermath_targets
        from towr.domain.pc_melee_result_models import PcMeleeOutcome

        source=source_with(ArcaneItems(),rounds=1)
        member,=source.party
        identifier=source.id+':r1:pc1:willpower'
        items=ArcaneItems(wyrdstone=(WyrdstoneUse(identifier),))
        member=replace(member,wizard=replace(member.wizard,arcane_items=items))
        fact=PcAftermathOpportunity('end:day','gm:day',target_id='pc1',
            chaos=DailyChaosExposure((ChaosExposure('other',ChaosExposureDegree.SUBTLE),),Condition.DRAINED))
        scene=replace(source.battlefield,aftermath=(fact,))
        source=replace(source,party=(member,),battlefield=scene)
        state=run_pc_melee_scenario(source,Constant(1)).state
        (actual, actor),=pc_aftermath_targets(state,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(actor,'pc1')
        self.assertEqual(tuple(row.degree for row in actual.chaos.exposures),
            (ChaosExposureDegree.SUBTLE,ChaosExposureDegree.PROFANE))

    def test_staff_funded_release_can_use_zero_latest_roll(self):
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.magic_models import WizardMagicState
        from towr.domain.pc_magic_models import spell_plan
        source=source_with(ArcaneItems(staff_of_power='weapon'))
        state=tactical_snapshot(source)
        member=state.party[0]
        state=replace(state,party=(replace(member,magic=WizardMagicState(0,2,'battle_magic',0)),))
        choice=spell_plan(state,'pc1',0,lore_id='battle_magic',available_successes=2)
        self.assertIsNotNone(choice.spell)
        self.assertIsNone(spell_plan(state,'pc1',0,lore_id='battle_magic',available_successes=1).spell)

    def test_actual_npc_staff_and_wyrdstone_share_native_casting(self):
        from tests.integration.test_c26_npc_magic_native import scene, mage
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        source=scene()
        npc=mage()
        identifier=source.id+':r1:minion1:willpower'
        items=ArcaneItems(staff_of_power=npc.weapons[0].id,wyrdstone=(WyrdstoneUse(identifier),))
        npc=replace(npc,wizard=replace(npc.wizard,arcane_items=items))
        source=replace(source,enemies=(npc.participant('minion1'),))
        result=run_pc_melee_scenario(source,Constant(1))
        start,=casting_steps(result)
        self.assertEqual(start.actor_id,'minion1')
        self.assertEqual(start.execution.casting.latest_roll_successes,5)
        release,=completed_casting_proofs(result.state.history)
        self.assertEqual(release.targets.targets[0].potency.base_potency,6)
        self.assertEqual(wyrdstone_exposures(result.state,'minion1')[0].id,identifier+':wyrdstone')

    def test_book_preparation_does_not_interrupt_declared_crystal_ball(self):
        from towr.domain.arcane_item_models import CrystalBallStudy
        from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
        source=source_with(ArcaneItems(crystal_ball=True,
            crystal_ball_studies=(CrystalBallStudy(1,'pc-melee:r1:minion1:attack'),)),
            book_location=WeaponItemLocation.CARRIED)
        result=run_pc_melee_scenario(source,Constant(1))
        self.assertTrue(any(type(pc_melee_proof_event(step.proof)) is PcCrystalBallProof
            for step in result.steps))
        self.assertFalse(any(type(pc_melee_proof_event(step.proof)) is PcGrimoireEquipmentProof
            for step in result.steps))
        self.assertFalse(casting_steps(result))

    def test_combined_arcane_items_keep_exact_cv_and_pool(self):
        source=source_with(ArcaneItems(staff_of_power='weapon'),
            book_location=WeaponItemLocation.HELD,tier=ImprovisedTier.ADVANCED)
        member=source.party[0]
        identifier=source.id+':r1:pc1:willpower'
        items=replace(member.wizard.arcane_items,wyrdstone=(WyrdstoneUse(identifier),))
        source=replace(source,party=(replace(member,wizard=replace(member.wizard,arcane_items=items)),))
        result=run_pc_melee_scenario(source,PrefixDice((1,10,9,1,1,1,1,1,1,1,1,1)))
        start,=casting_steps(result)
        self.assertTrue(start.intent.use_ashur)
        self.assertEqual(start.execution.casting.miscast_dice_added,4)
        self.assertEqual(start.execution.casting.latest_roll_successes,3)

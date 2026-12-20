from dataclasses import replace
import json
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import DamageProfile
from towr.domain.bilocation_impact_models import BilocationHarm
from towr.domain.condition_models import Condition, StaggerChoice
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_bilocation_combat import (
    PcBilocationAppearance, PcBilocationChannelEnd, PcBilocationChannelStart, PcBilocationEnd,
    PcBilocationRevealProof, PcBilocationFocus, bilocation_available, bilocation_body_targets,
    frozen_bilocation_body_present,
)
from towr.domain.pc_bilocation_models import BilocationBody, PcBilocation, PcBilocationTurn
from towr.domain.pc_countercasting_models import PcCastingCommitProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMiscastRollProof, PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_riposte_models import PcRiposteProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import InlineProfile
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


SPELL = PcSpellId.BILOCATION


def scenario(initial_range, *, damage=50, reason=5):
    source = magic_scenario(reason=reason, willpower=10, enemies=1, spells=(SPELL,), lores=('illusion',))
    fact = PcBilocation('pc1', 'arena:zone:1', 'gm:bilocation', (PcBilocationTurn(1,BilocationBody.FIRST),))
    enemy, = source.enemies
    attack, = enemy.definition.attacks
    enemy = replace(enemy, definition=replace(enemy.definition, attacks=(
        replace(attack, damage=DamageProfile(damage), test_profile=InlineProfile(4, 10)),)))
    return replace(source, enemies=(enemy,),
        facts=replace(source.facts, all_opponents_close=initial_range is RangedWeaponRange.CLOSE,
            can_leave_zone=True),
        battlefield=PcBattlefieldSpec(initial_range,RangedWeaponRange.LONG,bilocations=(fact,)))


def steps(result, kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


def hostile_spell_scenario(spell, lore, *, second_zone=1, toughness=10):
    from tests.integration.test_c26_npc_magic_native import mage

    source = scenario(RangedWeaponRange.MEDIUM,damage=1)
    member, = source.party
    fact, = source.battlefield.bilocations
    enemy = mage()
    enemy = replace(enemy,reason=6,willpower=10,
        wizard=replace(enemy.wizard,lores=(lore,),memorised_spells=(spell,)))
    return replace(source,party=(replace(member,pc=replace(member.pc,toughness=toughness)),),
        enemies=(enemy.participant('minion1'),),battlefield=replace(source.battlefield,
            bilocations=(replace(fact,second_zone_id=f'arena:zone:{second_zone}'),)))


def hostile_weapon_scenario(kind, *, rounds=1):
    from tests.integration.test_pc_battlefield_blunderbuss import scene as blunderbuss_scene
    from tests.integration.test_throwing_weapon_execution import battle

    source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=6)
    weapons = (blunderbuss_scene() if kind == 'blunderbuss'
        else battle(kind,npc_throws=True,rounds=rounds,distance='medium'))
    member, = source.party
    targets = weapons.enemy_activation_order
    member = replace(member,pc=replace(member.pc,endurance=2,toughness=20),target_priority=targets,
        defeat_decisions=tuple(replace(member.defeat_decisions[0],target_id=actor) for actor in targets))
    fact, = source.battlefield.bilocations
    fact = replace(fact,second_zone_id='arena:zone:0',
        turns=tuple(PcBilocationTurn(number,BilocationBody.FIRST) for number in range(1,rounds+1)))
    return replace(source,max_rounds=rounds,party=(member,),enemies=weapons.enemies,
        enemy_activation_order=targets,npc_ranged_policies=weapons.npc_ranged_policies,
        battlefield=replace(source.battlefield,bilocations=(fact,)))


class PcBilocationCombatTests(PcPreparedAssertions, TestCase):
    def test_blunderbuss_splash_reveals_the_nearby_body_that_would_take_a_wound(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof

        source = hostile_weapon_scenario('blunderbuss')
        dice = [1] * 6 + [3] * 90
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first, second = steps(result,PcBlunderbussTargetProof)
        victim = first.proof.request.bilocation_target
        self.assertNotEqual(victim.body_id,'pc1')
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.source,replace(first.proof,
                request=replace(first.proof.request,bilocation_target=None)))
        self.assertEqual(second.proof.request.bilocation_target,victim)
        self.assertTrue(first.state.party[0].injury.conditions.has(Condition.STAGGERED))
        reveal, = steps(result,PcBilocationRevealProof)
        self.assertEqual(reveal.proof.impact.target,victim)
        self.assertFalse(reveal.state.party[0].injury.wounds)
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_blasting_charge_keeps_second_hazard_after_first_body_is_revealed(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof

        source = hostile_weapon_scenario('blasting_charge')
        dice = [1] * 6 + [3] * 90
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first, second = steps(result,PcWeaponHazardProof)
        reveal, = steps(result,PcBilocationRevealProof)
        self.assertEqual(first.proof.request.bilocation_target,reveal.proof.impact.target)
        self.assertNotEqual(first.proof.request.placement_id,second.proof.request.placement_id)
        self.assertEqual(first.proof.request.event_id,second.proof.request.event_id)
        self.assertLess(result.steps.index(reveal),result.steps.index(second))
        self.assertIsNotNone(second.proof.result.pending_character_wound)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,replace(second.proof,
                request=replace(second.proof.request,placement_id=first.proof.request.placement_id)))
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_oil_flask_ignites_nearby_body_and_checks_its_fire_on_the_next_turn(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_extinguish_models import PcExtinguishProof
        from towr.domain.pc_weapon_area_models import PcWeaponAreaConditionProof, PcWeaponHazardProof

        source = hostile_weapon_scenario('oil_flask',rounds=2)
        # Miss only the second body's extinguishing check and let the first body put out its fire.
        dice = [1] * 6 + [3] * 9 + [5] * 3 + [3] * 78
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        attack, = tuple(step for step in steps(result,PcAttackProof) if step.proof.weapon_area is not None)
        self.assertTrue(attack.state.party[0].injury.conditions.has(Condition.ABLAZE))
        splash, = steps(result,PcWeaponAreaConditionProof)
        self.assertTrue(splash.state.party[0].injury.conditions.has(Condition.ABLAZE))
        hazard, = steps(result,PcWeaponHazardProof)
        self.assertEqual(hazard.proof.request.bilocation_target.body_id,splash.proof.placement_id)
        self.assertEqual(hazard.source.round_state.round_number,2)
        self.assertIsNone(result.unsupported)
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        extinguish = next(step for step in steps(result,PcExtinguishProof)
            if result.steps.index(opening) < result.steps.index(step) < result.steps.index(closing))
        self.assertEqual(extinguish.proof.result.resolution.test_result.successes,0)
        self.assertTrue(extinguish.state.party[0].injury.conditions.has(Condition.ABLAZE))

    def test_timed_petty_condition_expires_on_its_body_after_the_casters_next_turn(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.magic_models import SpellRange
        from towr.domain.pc_improvised_spell_models import PcImprovisedSpell, PettyDuration, PettyEffect
        from towr.domain.pc_magic_models import external_magic_conditions
        from towr.domain.pc_melee_result_models import PcTurnEndProof

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.SECOND)))
        enemy = mage()
        enemy = replace(enemy,reason=9,willpower=10,wizard=replace(enemy.wizard,memorised_spells=()))
        spell = PcImprovisedSpell('gm:dust','minion1','gm:dust-proof','elementalism','pc1',PettyEffect.CONDITION,
            'Dust in the eyes',SpellRange.MEDIUM,condition=Condition.BLINDED,
            duration=PettyDuration(additional_cv=0,caster_turns=1))
        source = replace(source,max_rounds=2,enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,),improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,Constant(1))
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        self.assertIs(opening.proof.focus.body,BilocationBody.FIRST)
        self.assertFalse(opening.state.party[0].injury.conditions.has(Condition.BLINDED))
        self.assertNotIn(Condition.BLINDED,external_magic_conditions(opening.state,'pc1'))
        self.assertIs(closing.proof.focus.body,BilocationBody.SECOND)
        self.assertIn(Condition.BLINDED,external_magic_conditions(closing.state,'pc1'))
        ending, = tuple(step for step in steps(result,PcTurnEndProof)
            if step.source.round_state.round_number == 2 and step.proof.result.completed_turn.actor_id == 'minion1')
        from towr.domain.pc_bilocation_combat import parked_bilocation_bodies
        _, _, parked = parked_bilocation_bodies(ending.state)[0]
        self.assertFalse(parked.has(Condition.BLINDED))
        # The opponent cast again on the other body after it moved into range.
        original, renewed = steps(result,PcMagicEffectProof)
        self.assertNotEqual(original.proof.task.bilocation_target,renewed.proof.task.bilocation_target)
        self.assertEqual(tuple(modifier.source_id for modifier in ending.state.magic_modifiers),
            (renewed.proof.task.id,))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_timed_petty_area_expires_on_both_bodies_including_the_body_out_of_focus(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.magic_models import SpellRange
        from towr.domain.pc_bilocation_combat import parked_bilocation_bodies
        from towr.domain.pc_improvised_spell_models import PcImprovisedSpell, PettyAreaTargets, PettyDuration, PettyEffect
        from towr.domain.pc_melee_result_models import PcTurnEndProof

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        fact, = source.battlefield.bilocations
        fact = replace(fact,second_zone_id='arena:zone:0',
            turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.SECOND)))
        enemy = mage()
        enemy = replace(enemy,reason=9,willpower=10,wizard=replace(enemy.wizard,memorised_spells=()))
        spell = PcImprovisedSpell('gm:dust','minion1','gm:dust-proof','elementalism','pc1',PettyEffect.CONDITION,
            'Dust in the eyes',SpellRange.MEDIUM,condition=Condition.BLINDED,extra_zones=(-1,),
            duration=PettyDuration(additional_cv=0,caster_turns=1),area_targets=PettyAreaTargets.ENEMIES)
        source = replace(source,max_rounds=2,enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,),improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,Constant(1))
        first, second = steps(result,PcMagicEffectProof)
        self.assertNotEqual(first.proof.task.bilocation_target,second.proof.task.bilocation_target)
        ending, = tuple(step for step in steps(result,PcTurnEndProof)
            if step.source.round_state.round_number == 2 and step.proof.result.completed_turn.actor_id == 'minion1')
        before, = parked_bilocation_bodies(ending.source)
        after, = parked_bilocation_bodies(ending.state)
        self.assertTrue(before[2].has(Condition.BLINDED))
        self.assertFalse(after[2].has(Condition.BLINDED))
        self.assertFalse(ending.state.party[0].injury.conditions.has(Condition.BLINDED))

    def test_fireball_resolves_both_bodies_even_after_the_first_impact_reveals_one(self):
        source = hostile_spell_scenario(PcSpellId.FIREBALL,'battle_magic',toughness=7)
        result = run_pc_melee_scenario(source,Constant(1))
        effects = steps(result,PcMagicEffectProof)
        self.assertEqual(tuple(step.proof.task.kind for step in effects),(
            PcMagicTaskKind.SPELL_CONDITION,PcMagicTaskKind.SPELL_CONDITION,
            PcMagicTaskKind.DAMAGE,PcMagicTaskKind.DAMAGE))
        first, second = (step.proof.task.bilocation_target for step in effects[2:])
        self.assertNotEqual(first,second)
        self.assertEqual({first.body_id,second.body_id},{
            'pc1',steps(result,PcBilocationAppearance)[0].proof.bodies.second.placement.entity_id})
        reveal, = steps(result,PcBilocationRevealProof)
        self.assertEqual(reveal.proof.impact.target,first)
        self.assertLess(result.steps.index(effects[2]),result.steps.index(reveal))
        self.assertLess(result.steps.index(reveal),result.steps.index(effects[3]))
        self.assertEqual(len(result.state.party[0].injury.wounds),1)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_fire_breath_in_a_shared_zone_staggers_each_body_independently(self):
        source = hostile_spell_scenario(PcSpellId.FIRE_BREATH,'elementalism',second_zone=0)
        result = run_pc_melee_scenario(source,Constant(1))
        first, second = steps(result,PcMagicEffectProof)
        self.assertIs(first.proof.task.kind,PcMagicTaskKind.DAMAGE)
        self.assertIs(second.proof.task.kind,PcMagicTaskKind.DAMAGE)
        self.assertNotEqual(first.proof.task.bilocation_target,second.proof.task.bilocation_target)
        self.assertFalse(second.source.party[0].injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(second.state.party[0].injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(steps(result,PcBilocationRevealProof))

    def test_wind_blast_only_knocks_down_the_body_in_its_actual_zone(self):
        source = hostile_spell_scenario(PcSpellId.WIND_BLAST,'elementalism')
        result = run_pc_melee_scenario(source,Constant(1))
        cast, = tuple(step.proof.casting for step in steps(result,PcCastingCommitProof)
            if step.proof.casting.spell_id is PcSpellId.WIND_BLAST)
        affected, = steps(result,PcMagicEffectProof)
        zone = affected.source.battlefield.spatial.placement_for('pc1').zone_id
        self.assertIn(zone,cast.wind_zones)
        parked, = tuple(row
            for row in affected.source.battlefield.spatial.placements
            if row.entity_id not in ('pc1','minion1'))
        self.assertNotIn(parked.zone_id,cast.wind_zones)
        self.assertTrue(affected.state.party[0].injury.conditions.has(Condition.PRONE))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(affected.source,replace(affected.proof,task=replace(
                affected.proof.task,bilocation_target=replace(affected.proof.task.bilocation_target,
                    body_id=parked.entity_id))))

    def test_petty_area_hazard_discards_only_prices_for_the_revealed_body(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.magic_models import SpellRange
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_improvised_spell_models import PcImprovisedSpell, PettyAreaTargets, PettyEffect, PettyHazard
        from towr.domain.test_models import Skill

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        member = replace(member,pc=replace(member.pc,endurance=1))
        fact, = source.battlefield.bilocations
        fact = replace(fact,second_zone_id='arena:zone:0')
        enemy = mage()
        enemy = replace(enemy,reason=9,willpower=10,wizard=replace(enemy.wizard,memorised_spells=()))
        spell = PcImprovisedSpell('gm:dust','minion1','gm:dust-proof','elementalism','pc1',PettyEffect.HAZARD,
            'Falling masonry',SpellRange.MEDIUM,extra_zones=(-1,),area_targets=PettyAreaTargets.ENEMIES,
            hazard=PettyHazard(Skill.ENDURANCE,2,True,(Condition.PRONE,),
                profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT))
        source = replace(source,party=(member,),enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,),improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,PrefixDice([1] * 14))
        first_test, first_harm, skipped, second_test, second_harm, second_condition = steps(result,PcMagicEffectProof)
        lost = first_test.proof.task.bilocation_target
        survivor = second_test.proof.task.bilocation_target
        self.assertNotEqual(lost,survivor)
        self.assertEqual(first_harm.proof.result.target,lost)
        self.assertEqual(skipped.proof.task.bilocation_target,lost)
        self.assertIsNone(skipped.proof.result)
        self.assertEqual(second_harm.proof.task.bilocation_target,survivor)
        self.assertEqual(second_condition.proof.task.bilocation_target,survivor)
        self.assertTrue(second_condition.state.party[0].injury.conditions.has(Condition.PRONE))
        self.assertIsNone(result.unsupported)
        self.assert_same(source,factory=lambda seed:PrefixDice([1] * 14))

    def test_existing_zone_hazards_use_each_body_position_at_turn_end(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_formal_spell_scene_models import PcFireZone
        from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.test_models import Skill

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        member = replace(member,pc=replace(member.pc,endurance=1))
        enemy = replace(mage(champion=True),wizard=None,talents=()).participant('minion1')
        hazard = PettyHazard(Skill.ENDURANCE,1,False,(Condition.PRONE,),
            triggers=(PettyHazardTrigger.ENTRY,PettyHazardTrigger.TURN_END))
        source = replace(source,party=(member,),enemies=(enemy,),battlefield=replace(source.battlefield,
            fire_zones=(PcFireZone('gm:heat:0',0,'gm:heat-proof',hazard),
                PcFireZone('gm:heat:1',1,'gm:heat-proof',hazard))))
        result = run_pc_melee_scenario(source,Constant(1))
        actual = tuple((step.proof.task.ambient_hazard_id,step.proof.task.bilocation_target.body_id)
            for step in steps(result,PcPettyHazardExposure) if step.proof.task.target_id == 'pc1')
        second = steps(result,PcBilocationAppearance)[0].proof.bodies.second.placement.entity_id
        self.assertEqual(actual,(('gm:heat:0','pc1'),('gm:heat:1',second)))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_earth_spirit_appearance_checks_both_bodies_in_the_same_zone(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrder, EarthSpiritOrderKind
        from towr.domain.pc_improvised_spell_models import PettyHazardTrigger
        from towr.domain.pc_magic_models import PcPettyHazardExposure

        source = hostile_spell_scenario(PcSpellId.SUMMON_EARTH_SPIRIT,'elementalism',second_zone=0)
        member, = source.party
        member = replace(member,pc=replace(member.pc,agility=3,athletics=3))
        enemy, = source.enemies
        enemy = replace(enemy.definition.generated_components,agility=3,athletics=3).participant('minion1')
        order = PcEarthSpiritOrder('minion1',1,EarthSpiritOrderKind.HAZARD,'gm:earth',
            hazard_triggers=(PettyHazardTrigger.APPEARANCE,),
            profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        source = replace(source,party=(member,),enemies=(enemy,),
            battlefield=replace(source.battlefield,earth_spirit_orders=(order,)))
        result = run_pc_melee_scenario(source,Constant(1))
        first, second = steps(result,PcPettyHazardExposure)
        self.assertIn(':appearance:',first.proof.id)
        self.assertIn(':appearance:',second.proof.id)
        self.assertEqual(first.proof.task.target_id,second.proof.task.target_id)
        self.assertNotEqual(first.proof.task.bilocation_target,second.proof.task.bilocation_target)
        revealed, = steps(result,PcBilocationRevealProof)
        self.assertEqual(revealed.proof.impact.target,first.proof.task.bilocation_target)
        self.assertLess(result.steps.index(revealed),result.steps.index(second))

    def test_miscast_condition_and_its_source_stay_with_the_affected_body_next_turn(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_models import external_magic_conditions

        source = hostile_spell_scenario(PcSpellId.LIGHTNING_BLAST,'elementalism')
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST)))
        source = replace(source,max_rounds=2,battlefield=replace(source.battlefield,bilocations=(fact,)))
        # The enemy's Unnatural Wind reaches the nearer body only. That
        # body is already in focus when its next channel phase starts.
        dice = [1] * 8 + [9] * 3 + [6,6,6,4] + [1] * 80
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        self.assertIs(opening.proof.focus.body,BilocationBody.SECOND)
        self.assertEqual(opening.proof.focus.before,opening.proof.focus.after)
        self.assertTrue(opening.state.party[0].injury.conditions.has(Condition.PRONE))
        self.assertIn(Condition.PRONE,external_magic_conditions(opening.state,'pc1'))
        self.assertIs(closing.proof.focus.body,BilocationBody.FIRST)
        self.assertFalse(closing.state.party[0].injury.conditions.has(Condition.PRONE))
        self.assertNotIn(Condition.PRONE,external_magic_conditions(closing.state,'pc1'))
        self.assertTrue(closing.proof.focus.parked_conditions.has(Condition.PRONE))

    def test_riposte_reacts_to_the_body_that_actually_attacked(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.talent_sources import paid_talent
        from towr.domain.talent_catalog import TalentId
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof

        source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=10)
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST)))
        enemy = replace(mage(),wizard=None,weapon_skill=8,defence=6,melee=2,
            talents=(paid_talent(TalentId.RIPOSTE),))
        source = replace(source,max_rounds=2,enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        result = run_pc_melee_scenario(source,PrefixDice([1] * 9 + [4] * 70))
        riposte, = steps(result,PcRiposteProof)
        self.assertEqual(riposte.proof.request.bilocation_target.body_id,'pc1')
        self.assertIs(riposte.proof.result.stagger.selected_choice,StaggerChoice.GIVE_GROUND)
        retreat, = tuple(step for step in steps(result,PcPortalGiveGroundProof)
            if step.proof.request.pending.producer == riposte.proof)
        self.assertEqual(retreat.proof.actor_id,'pc1')
        parked_id = steps(result,PcBilocationAppearance)[0].proof.bodies.second.placement.entity_id
        self.assertEqual(retreat.state.battlefield.spatial.placement_for(parked_id),
            retreat.source.battlefield.spatial.placement_for(parked_id))
        self.assertFalse(steps(result,PcBilocationRevealProof))
        # A Wound is also a legal choice at this same Defence. Its receipt
        # must reveal the attacking body without reading the Wounds table.
        from towr.domain.pc_blunderbuss_models import PcNearbyDecisions
        from towr.domain.pc_bilocation_combat import expected_bilocation_reveal
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact

        request = riposte.proof.request
        wound = resolve_stagger_impact(request,SequenceRandom([]),decisions=PcNearbyDecisions())
        self.assertIs(wound.stagger.selected_choice,StaggerChoice.SUFFER_WOUND)
        impact = complete_pc_melee_step(riposte.source,replace(riposte.proof,result=wound))
        reveal = complete_pc_melee_step(impact.state,expected_bilocation_reveal(impact.state))
        self.assertEqual(reveal.proof.impact.target,request.bilocation_target)
        self.assertEqual(reveal.state.battlefield.spatial.placement_for('pc1').zone_id,
            impact.state.battlefield.spatial.placement_for(parked_id).zone_id)
        self.assertFalse(reveal.state.party[0].injury.wounds)

    def test_pistol_spent_by_second_body_can_reload_for_first_body(self):
        from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario
        from towr.domain.pc_ranged_models import PcRangedReloadProof
        from towr.domain.test_models import Skill

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=tuple(PcBilocationTurn(number,
            BilocationBody.SECOND if number == 3 else BilocationBody.FIRST)
            for number in range(1,5)))
        member, = source.party
        pistol, = make_pc_pistol_scenario(ballistic_skill=5,shooting=6).party
        member = replace(member,pc=replace(member.pc,weapon=pistol.pc.weapon,ranged=pistol.pc.ranged,
            initiative=3,dexterity=4),combat_equipment=pistol.combat_equipment,
            initial_weapon_hand=pistol.initial_weapon_hand)
        enemy, = source.enemies
        protection, = enemy.definition.protection
        enemy = replace(enemy,definition=replace(enemy.definition,protection=(
            replace(protection,skill=Skill.ATHLETICS),)))
        source = replace(source,max_rounds=4,party=(member,),enemies=(enemy,),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        result = run_pc_melee_scenario(source,Constant(1))
        shots = tuple(step for step in steps(result,PcAttackProof)
            if step.proof.request.actor_id == 'pc1' and step.proof.ranged_shot is not None)
        shot = next(step for step in shots if step.source.round_state.round_number == 3)
        before, after = steps(result,PcBilocationChannelEnd)[-2:]
        self.assertIs(before.proof.focus.body,BilocationBody.SECOND)
        self.assertIs(after.proof.focus.body,BilocationBody.FIRST)
        self.assertEqual(shot.source.round_state.round_number,3)
        weapon = shot.proof.ranged_shot.execution.weapon_state
        self.assertFalse(weapon.loaded)
        reload, = tuple(step for step in steps(result,PcRangedReloadProof)
            if ':bilocation:second:' in step.proof.request.id)
        self.assertEqual(reload.proof.request.weapon_state,weapon)
        self.assertTrue(reload.proof.result.state.loaded)
        self.assertEqual(after.state.party[0].weapon_inventory.item(weapon.weapon_instance_id).reload,
            reload.proof.result.state)
        self.assertTrue(any(step.source.round_state.round_number == 4 for step in shots))
        self.assertIsNone(result.unsupported)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_aim_survives_the_other_bodys_shot_and_is_spent_by_the_body_that_aimed(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.pc_weapon_sources import initial_weapon_items
        from towr.domain.pc_aim_models import PcAimConsumptionProof, PcAimProof, current_pc_aim
        from towr.domain.aim_models import AimFollowUpOutcome
        from towr.domain.pc_melee_models import PcMeleeWeapon, PcRangedProfile, PcTwoHandedGrip

        source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=6)
        member, = source.party
        bow, grip = PcMeleeWeapon.LONGBOW,PcTwoHandedGrip.BOTH
        member = replace(member,pc=replace(member.pc,weapon=bow,initiative=3,awareness=5,
            ranged=PcRangedProfile(5,6,ammunition_supply_confirmed=True)),
            initial_weapon_hand=grip,combat_equipment=initial_weapon_items(bow,grip))
        enemy = replace(mage(),reason=9,willpower=10,agility=3,athletics=3)
        enemy = replace(enemy,wizard=replace(enemy.wizard,lores=('illusion',),
            memorised_spells=(PcSpellId.GLITTERING_ROBE,)))
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST),
            PcBilocationTurn(3,BilocationBody.SECOND)))
        source = replace(source,max_rounds=3,party=(member,),enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        result = run_pc_melee_scenario(source,Constant(1))
        aim, = steps(result,PcAimProof)
        self.assertIn(':bilocation:second:',aim.proof.request.id)
        first,second = (step for step in steps(result,PcAttackProof) if step.proof.request.actor_id=='pc1')
        self.assertIsNone(current_pc_aim(first.source,'pc1'))
        self.assertIsNone(first.proof.ranged_shot.preparation.aim_follow_up)
        self.assertEqual(current_pc_aim(second.source,'pc1'),aim.proof.result)
        spent, = steps(result,PcAimConsumptionProof)
        self.assertIs(spent.proof.follow_up.outcome,AimFollowUpOutcome.APPLIED_TO_RANGED_ATTACK)
        self.assertEqual(spent.proof.follow_up,second.proof.ranged_shot.preparation.aim_follow_up)
        self.assertIsNone(current_pc_aim(spent.state,'pc1'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.source,spent.proof)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_generated_pistol_wizard_reloads_in_its_second_body_action(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.generated_weapon_sources import initial_generated_weapons
        from towr.domain.generated_npc_models import GeneratedRangedFacts, GeneratedWeapon
        from towr.domain.pc_npc_aim_models import PcNpcAimProof, current_npc_aim
        from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof, pc_npc_ranged_weapon
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        from towr.domain.turn_models import CombatSide

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        member = replace(member,wizard=None,talents=(),talent_facts=None,pc=replace(member.pc,toughness=30))
        npc = replace(mage(),reason=6,willpower=10,initiative=4,awareness=5,dexterity=5,
            weapons=initial_generated_weapons(GeneratedWeapon.PISTOL),ranged=GeneratedRangedFacts(1,2,True,True,True))
        npc = replace(npc,wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=(SPELL,)))
        fact = PcBilocation('minion1','arena:zone:1','gm:npc-bilocation',
            tuple(PcBilocationTurn(n,BilocationBody.FIRST) for n in range(1,4)))
        source = replace(source,max_rounds=3,party=(member,),enemies=(npc.participant('minion1'),),
            npc_ranged_policies=(pc_npc_ranged_policy_for_generated(npc,'minion1'),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,bilocations=(fact,),ambushing_side=CombatSide.OPPOSITION))
        result = run_pc_melee_scenario(source,Constant(1))
        aim, = steps(result,PcNpcAimProof)
        reload, = steps(result,PcNpcRangedReloadProof)
        self.assertIn(':bilocation:second:',aim.proof.request.id)
        self.assertIn(':bilocation:second:',reload.proof.request.id)
        self.assertEqual(current_npc_aim(reload.source,'minion1'),aim.proof.result)
        closing = steps(result,PcBilocationChannelEnd)[-1]
        self.assertIsNone(current_npc_aim(closing.state,'minion1'))
        self.assertEqual(pc_npc_ranged_weapon(closing.state,'minion1'),reload.proof.result.state)
        self.assertTrue(reload.proof.result.state.loaded)
        shot = next(step for step in steps(result,PcAttackProof)
            if step.source.round_state.round_number == 3 and step.proof.request.actor_id=='minion1')
        self.assertIsNone(shot.proof.npc_ranged_shot.preparation.aim_follow_up)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_primary_attack_reveals_either_body_without_rolling_wounds(self):
        from towr.domain.pc_formal_spell_scene_models import PcRuntimeDispelAccess
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes

        for opening, struck_first, survivor_zone in (
                (RangedWeaponRange.CLOSE, True, 'arena:zone:1'),
                (RangedWeaponRange.MEDIUM, False, 'arena:zone:0')):
            with self.subTest(opening=opening):
                source = scenario(opening)
                access = PcRuntimeDispelAccess('pc1',SPELL,('minion1',),'gm:dispel')
                source = replace(source,battlefield=replace(source.battlefield,runtime_dispel_access=(access,)))
                values = [1] * 9 + [10, 10]
                result = run_pc_melee_scenario(source, SequenceRandom(values))
                appearance, = steps(result, PcBilocationAppearance)
                attack, = steps(result, PcAttackProof)
                reveal, = steps(result, PcBilocationRevealProof)
                second_id = appearance.proof.bodies.second.placement.entity_id
                expected_id = 'pc1' if struck_first else second_id
                self.assertEqual(len(steps(result, PcBilocationFocus)), int(not struck_first))
                self.assertEqual(attack.proof.execution.resolution.bilocation_reveal, reveal.proof.impact)
                self.assertIs(reveal.proof.impact.harm, BilocationHarm.WOUND)
                self.assertEqual(reveal.proof.impact.target.body_id, expected_id)
                self.assertIsNone(attack.state.pending_wound)
                self.assertEqual(reveal.state.party[0].injury, appearance.state.party[0].injury)
                self.assertEqual(reveal.state.party[0].fate, attack.state.party[0].fate)
                self.assertEqual(reveal.state.battlefield.spatial.placement_for('pc1').zone_id, survivor_zone)
                self.assertEqual(len(reveal.state.battlefield.spatial.placements), 2)
                self.assertFalse(bilocation_available(reveal.state,'pc1'))
                self.assertEqual(pc_cast_spell_lifetimes(appearance.state)[0].accessible_actor_ids,('minion1',))
                self.assertEqual(pc_cast_spell_lifetimes(reveal.state)[0].accessible_actor_ids,())
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(reveal.source,replace(reveal.proof,impact=replace(
                        reveal.proof.impact,harm=BilocationHarm.DEATH)))
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(reveal.state,reveal.proof)
                self.assert_same(source,factory=lambda seed:SequenceRandom(values))

    def test_dispelling_keeps_the_declared_body_and_allows_a_fresh_cast(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_condition_recover_models import active_transient_conditions
        from towr.domain.pc_formal_spell_scene_models import PcFireZone, PcRuntimeDispelAccess
        from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof, PcOngoingMaintenanceProof
        from towr.domain.test_models import Skill

        source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=6)
        member, = source.party
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.SECOND)))
        enemy = mage(champion=True)
        enemy = replace(enemy,talents=(*enemy.talents,free_dispeller()),
            wizard=replace(enemy.wizard,memorised_spells=()),willpower=8,reason=10,endurance=6)
        access = PcRuntimeDispelAccess('pc1',SPELL,('minion1',),'gm:dispel')
        hazard = PettyHazard(Skill.ENDURANCE,1,False,(Condition.DRAINED,),
            triggers=(PettyHazardTrigger.TURN_END,))
        member = replace(member,pc=replace(member.pc,willpower=5,endurance=1))
        source = replace(source,max_rounds=2,party=(member,),
            enemies=(enemy.participant('minion1'),),battlefield=replace(source.battlefield,
                bilocations=(fact,),runtime_dispel_access=(access,),
                fire_zones=(PcFireZone('gm:heat:1',1,'gm:heat-proof',hazard),)))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario,source)
        # Casting succeeds, Countercasting and the copy's Endurance fail,
        # then both the Dispelling Test and the enemy's Endurance succeed.
        dice = ([1] * 6 + [10] * 20 + [1] * 20) * 2
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first, second = steps(result,PcBilocationAppearance)
        self.assertNotEqual(first.proof.cast_id,second.proof.cast_id)
        self.assertNotIn(Condition.DRAINED,active_transient_conditions(second.state,'pc1'))
        first_end, second_end = steps(result,PcBilocationEnd)
        for appearance, ending, zone_index in ((first,first_end,0),(second,second_end,1)):
            with self.subTest(zone=zone_index):
                self.assertIs(type(ending.source.history[-1]),PcOngoingDispelCommitProof)
                self.assertEqual(ending.proof.cast_id,appearance.proof.cast_id)
                self.assertEqual(ending.source.battlefield.spatial.placement_for('pc1').zone_id,'arena:zone:1')
                self.assertEqual(ending.state.battlefield.spatial.placement_for('pc1').zone_id,
                    f'arena:zone:{zone_index}')
                targets = bilocation_body_targets(ending.source,'pc1')
                survivor_id = 'pc1' if zone_index == 0 else appearance.proof.bodies.second.placement.entity_id
                removed, = (target for target in targets.values() if target.body_id != survivor_id)
                self.assertEqual(ending.proof.survivor.body_id,survivor_id)
                self.assertFalse(frozen_bilocation_body_present(ending.state,removed))
                self.assertTrue(frozen_bilocation_body_present(ending.state,ending.proof.survivor))
                self.assertTrue(bilocation_available(ending.state,'pc1'))
                self.assertTrue(ending.source.party[0].injury.conditions.has(Condition.DRAINED))
                self.assertEqual(ending.state.party[0].injury.conditions.has(Condition.DRAINED),zone_index == 1)
                self.assertEqual(Condition.DRAINED in active_transient_conditions(ending.state,'pc1'),zone_index == 1)
                self.assertEqual(ending.state.party[0].fate,ending.source.party[0].fate)
                self.assertEqual(ending.state.party[0].weapon_inventory,ending.source.party[0].weapon_inventory)
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(ending.source,replace(ending.proof,survivor=removed))
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

        # A stronger first-round maintenance result delays the end. The
        # second Dispelling Test still applies to the original instance.
        opposed = run_pc_melee_scenario(source,PrefixDice(([1] * 6 + [10] * 24 + [1] * 20) * 2))
        first_attempt, second_attempt = steps(opposed,PcOngoingDispelCommitProof)
        maintenance, = steps(opposed,PcOngoingMaintenanceProof)
        self.assertEqual(maintenance.state.round_state.round_number,1)
        self.assertFalse(first_attempt.proof.result.ended)
        self.assertFalse(bilocation_available(first_attempt.state,'pc1'))
        self.assertEqual(len(bilocation_body_targets(first_attempt.state,'pc1')),2)
        self.assertEqual(second_attempt.proof.result.source.instance,first_attempt.proof.result.source.instance)
        final_ending, = steps(opposed,PcBilocationEnd)
        self.assertEqual(final_ending.state.round_state.round_number,2)
        self.assertTrue(second_attempt.proof.result.ended)

    def test_one_miscast_roll_harms_an_overlapping_enemy_twice(self):
        source = scenario(RangedWeaponRange.CLOSE, reason=7)
        values = [1] * 5 + [9, 9] + [7, 7, 8] + [10] * 6
        outcome = run_pc_melee_scenario(source, SequenceRandom(values))
        roll, = steps(outcome, PcMiscastRollProof)
        self.assertEqual(roll.proof.result.roll_values, (7, 7, 8))
        # The opponent occupies the first body’s Zone. Its position can be
        # covered by both copies when the second appears in that same Zone.
        fact, = source.battlefield.bilocations
        source = replace(source,battlefield=replace(source.battlefield,bilocations=(
            replace(fact,second_zone_id='arena:zone:0'),)))
        outcome = run_pc_melee_scenario(source, SequenceRandom(values))
        self.assertEqual(len(steps(outcome,PcMiscastRollProof)),1)
        affected = tuple(step for step in steps(outcome,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.PRONE and step.proof.task.target_id == 'minion1')
        self.assertEqual(len(affected),2)
        self.assertNotEqual(affected[0].proof.task.id,affected[1].proof.task.id)
        for step in affected:
            self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.PRONE))
        self.assertEqual(outcome.state.party[0].magic.miscast_dice,0)

    def test_dynamic_and_native_json_keep_the_declaration(self):
        declaration = dict(caster_id='pc',second_zone_id='arena:zone:0',gm_confirmation_id='gm:bilocation',
            turns=[dict(round_number=1,physical_body='first')])
        access = dict(caster_id='pc',spell='bilocation',accessible_actor_ids=['generated-npc:1'],
            gm_confirmation_id='gm:dispel')
        source = scenario_for(command_for(SPELL,count=1,initial_range='close',bilocations=[declaration],
            runtime_dispel_access=[access]))
        self.assertIs(source.battlefield.runtime_dispel_access[0].spell,SPELL)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        with self.assertRaises(ValueError):
            scenario_for(command_for(SPELL,count=1,initial_range='close',bilocations=[
                dict(declaration,turns=[])]))
        context = dict(gm_confirmation_id='gm:portal',consciousness=[],terminal_wounds=[],
            portal_scene=dict(gm_confirmation_id='gm:portal',boundaries=[dict(
                shape=dict(boundary_id='line',gm_confirmation_id='gm:line',kind='line',
                    zone_ids=['arena:zone:0']),accessible_actor_ids=['pc'],routes=[])]))
        declared = dict(declaration,second_portal_sides=[dict(boundary_id='line',side='second')])
        portal_source = scenario_for(command_for(SPELL,count=1,initial_range='close',
            bilocations=[declared],faith_context=context))
        self.assertEqual(native_document(portal_source)['scenario']['battlefield']['bilocations'][0],declared)

    def test_second_body_channels_without_releasing_and_passes_shared_nine(self):
        source = scenario(RangedWeaponRange.CLOSE,damage=1)
        mage, = source.party
        fact, = source.battlefield.bilocations
        mage = replace(mage,wizard=replace(mage.wizard,memorised_spells=(SPELL,PcSpellId.GLITTERING_ROBE)))
        fact = replace(fact,turns=tuple(PcBilocationTurn(number,BilocationBody.FIRST)
            for number in range(1,4)))
        source = replace(source,max_rounds=3,party=(mage,),battlefield=replace(source.battlefield,
            bilocations=(fact,)))
        from tests.integration.test_casting_window_native import PrefixDice
        # A first-round Robe is still active when Bilocation appears in round
        # two. The next Casting by the second body includes a locked nine.
        values = [1] * 26
        values[23] = 9
        result = run_pc_melee_scenario(source,PrefixDice(values))
        opening, = steps(result,PcBilocationChannelStart)
        self.assertIs(opening.proof.focus.body,BilocationBody.SECOND)
        self.assertTrue(opening.proof.test_available)
        close, = steps(result,PcBilocationChannelEnd)
        channel, = tuple(step for step in steps(result,PcCastingCommitProof)
            if ':bilocation:second:' in step.proof.casting.request.id)
        self.assertIsNone(channel.proof.casting.spell_id)
        self.assertEqual(channel.state.party[0].magic.casting_successes,5)
        self.assertEqual(close.proof.focus.parked_magic.casting_successes,5)
        self.assertEqual(close.state.party[0].magic.casting_successes,0)
        self.assertEqual(close.state.party[0].magic.miscast_dice,1)
        self.assertIs(close.proof.focus.body,BilocationBody.FIRST)
        self.assertEqual(close.state.party[0].weapon_inventory,opening.source.party[0].weapon_inventory)
        self.assertEqual(close.state.party[0].fate,opening.source.party[0].fate)
        self.assertEqual(len(close.state.round_state.active_turn.action_slots),0)
        self.assert_same(source,factory=lambda seed:PrefixDice(values))

    def test_body_without_casting_moves_through_terrain_before_the_executing_body_acts(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof
        from towr.domain.turn_models import CombatActionSlotResult

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        member = replace(member,pc=replace(member.pc,agility=3,athletics=3))
        enemy = mage()
        enemy = replace(enemy,reason=9,willpower=10,agility=3,athletics=3,
            wizard=replace(enemy.wizard,lores=('illusion',),memorised_spells=(PcSpellId.GLITTERING_ROBE,)))
        fact, = source.battlefield.bilocations
        fact = replace(fact,second_zone_id='arena:zone:0',
            turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.SECOND)))
        source = replace(source,max_rounds=2,party=(member,),enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,),
                zone_features=(PcZoneFeatures(1,difficult_terrain=True),)))
        result = run_pc_melee_scenario(source,Constant(1))
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        self.assertFalse(opening.proof.test_available)
        channel = result.steps[result.steps.index(opening)+1:result.steps.index(closing)]
        movement, terrain = channel
        self.assertIs(type(movement.proof),PcBattlefieldMoveProof)
        self.assertIs(type(terrain.proof),PcTerrainTraversalProof)
        self.assertEqual(movement.proof.movement_result.traversed_zone_ids,('arena:zone:1',))
        self.assertEqual(movement.state.battlefield.spatial.free_move_used_entity_ids,('pc1',))
        parked = steps(result,PcBilocationAppearance)[0].proof.bodies.second.placement.entity_id
        self.assertEqual(closing.state.battlefield.spatial.free_move_used_entity_ids,(parked,))
        self.assertEqual(closing.state.battlefield.spatial.placement_for('pc1').zone_id,'arena:zone:0')
        self.assertEqual(closing.state.battlefield.spatial.placement_for(parked).zone_id,'arena:zone:1')
        slot = next(step for step in steps(result,CombatActionSlotResult)
            if step.source.round_state.round_number == 2 and step.source.round_state.active_turn.actor_id == 'pc1')
        self.assertLess(result.steps.index(closing),result.steps.index(slot))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(movement.source,closing.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(movement.source,slot.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(terrain.source,closing.proof)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_channel_recovers_its_own_stagger_and_one_shared_miscast_die(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_melee_result_models import PcRecoverProof
        from towr.domain.turn_models import (
            ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest, CombatActionSlotResult,
        )
        from towr.rules.turn_resolution import reserve_combat_action_slot

        source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=6)
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST)))
        source = replace(source,max_rounds=2,battlefield=replace(source.battlefield,bilocations=(fact,)))
        dice = [1,1,1,1,1,9]
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        reservation,recovery = result.steps[result.steps.index(opening)+1:result.steps.index(closing)]
        self.assertIs(type(reservation.proof),CombatActionSlotResult)
        self.assertIs(type(recovery.proof),PcRecoverProof)
        self.assertTrue(recovery.source.party[0].injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(recovery.state.party[0].injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(opening.state.party[0].magic.miscast_dice,1)
        self.assertEqual(closing.state.party[0].magic.miscast_dice,0)
        self.assertEqual(closing.state.party[0].injury.conditions,opening.proof.focus.parked_conditions)
        self.assertEqual(closing.state.party[0].injury.wounds,opening.source.party[0].injury.wounds)
        self.assertEqual(closing.state.party[0].weapon_inventory,opening.source.party[0].weapon_inventory)
        self.assertEqual(closing.state.party[0].fate,opening.source.party[0].fate)
        attack = reserve_combat_action_slot(CombatActionSlotRequest(reservation.proof.request_id,
            reservation.source.round_state,'pc1',CombatActionDeclaration(CombatActionKind.ATTACK),
            ActionSlotGrant.STANDARD))
        with self.assertRaisesRegex(ValueError,'one available body action'):
            complete_pc_melee_step(reservation.source,attack)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(recovery.source,closing.proof)
        self.assertEqual(result.executed_actions,5)
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_channel_pays_one_manoeuvre_for_run_or_move_carefully(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldCarefulProof, PcBattlefieldRunProof
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.turn_models import CombatActionSlotResult

        source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=6)
        member, = source.party
        member = replace(member,pc=replace(member.pc,agility=3,athletics=1))
        enemy = mage()
        enemy = replace(enemy,reason=9,willpower=10,agility=3,athletics=3,
            wizard=replace(enemy.wizard,lores=('illusion',),memorised_spells=(PcSpellId.GLITTERING_ROBE,)))
        fact, = source.battlefield.bilocations
        for manoeuvre,origin,features,expected in (
                (PcBattlefieldRunProof,'arena:zone:-1',(),(
                    PcBattlefieldMoveProof,CombatActionSlotResult,PcBattlefieldRunProof)),
                (PcBattlefieldCarefulProof,'arena:zone:0',(PcZoneFeatures(1,difficult_terrain=True),),(
                    CombatActionSlotResult,PcBattlefieldCarefulProof))):
            with self.subTest(manoeuvre=manoeuvre.__name__):
                declaration = replace(fact,second_zone_id=origin,turns=(
                    *fact.turns,PcBilocationTurn(2,BilocationBody.FIRST)))
                battle = replace(source,max_rounds=2,party=(member,),enemies=(enemy.participant('minion1'),),
                    battlefield=replace(source.battlefield,bilocations=(declaration,),zone_features=features))
                result = run_pc_melee_scenario(battle,Constant(1))
                opening, = steps(result,PcBilocationChannelStart)
                closing, = steps(result,PcBilocationChannelEnd)
                phase = result.steps[result.steps.index(opening)+1:result.steps.index(closing)]
                self.assertEqual(tuple(type(step.proof) for step in phase),expected)
                movement = phase[-1]
                slot, = movement.state.round_state.active_turn.action_slots
                self.assertTrue(slot.closed)
                self.assertEqual(closing.state.round_state.active_turn.action_slots,())
                token = steps(result,PcBilocationAppearance)[0].proof.bodies.second.placement.entity_id
                field = closing.state.battlefield.spatial
                self.assertEqual(field.placement_for(token).zone_id,'arena:zone:1')
                self.assertEqual(field.placement_for('pc1').zone_id,'arena:zone:0')
                self.assertEqual(field.free_move_used_entity_ids,(token,))
                self.assertEqual(result.executed_actions,5)
                self.assert_same(battle,factory=lambda seed:Constant(1))

    def test_quiet_cover_remains_with_the_body_that_won_stealth(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof, hidden_from_short_size

        source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=6)
        member, = source.party
        member = replace(member,pc=replace(member.pc,agility=4,stealth=10))
        enemy = replace(mage(),reason=9,willpower=10,initiative=2,awareness=2)
        enemy = replace(enemy,wizard=replace(enemy.wizard,lores=('illusion',),
            memorised_spells=(PcSpellId.GLITTERING_ROBE,)))
        fact, = source.battlefield.bilocations
        fact = replace(fact,second_zone_id='arena:zone:0',
            turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST),PcBilocationTurn(3,BilocationBody.SECOND)))
        source = replace(source,max_rounds=3,party=(member,),enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,),zone_features=(PcZoneFeatures(1,cover=True),)))
        result = run_pc_melee_scenario(source,Constant(2))
        second,first = steps(result,PcShortSizeHidingProof)
        closing,later = steps(result,PcBilocationChannelEnd)
        self.assertEqual(second.proof.request.hiding_position_id,first.proof.request.hiding_position_id)
        self.assertNotEqual(second.proof.request.id,first.proof.request.id)
        self.assertTrue(hidden_from_short_size(second.state,'pc1','minion1'))
        self.assertFalse(hidden_from_short_size(closing.state,'pc1','minion1'))
        self.assertTrue(hidden_from_short_size(later.state,'pc1','minion1'))
        self.assertEqual(second.state.battlefield.spatial.placement_for('pc1').zone_id,'arena:zone:1')
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,first.proof)
        self.assert_same(source,factory=lambda seed:Constant(2))

    def test_channel_treats_the_shared_wound_once_before_switching_bodies(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.injury_models import WoundEntryId
        from towr.domain.medical_preparation_models import MedicalPreparationFacts
        from towr.domain.pc_medical_models import PcMedicalTreatmentApplicationProof, PcMedicalTreatmentProof
        from towr.domain.pc_medical_tactics import PcMedicalIntentProof
        from towr.domain.tool_inventory_models import ToolItemSource, ToolKind
        from towr.domain.turn_models import CombatSide
        from towr.domain.weapon_inventory_models import WeaponItemLocation

        source = scenario(RangedWeaponRange.CLOSE,damage=20,reason=6)
        member, = source.party
        member = replace(member,pc=replace(member.pc,medical=MedicalPreparationFacts(True,True,False),
            tools=(ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None),)))
        enemy, = source.enemies
        attack, = enemy.definition.attacks
        enemy = replace(enemy,definition=replace(enemy.definition,attacks=(replace(attack,test_profile=InlineProfile(4,5)),)))
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST)))
        source = replace(source,max_rounds=2,party=(member,),enemies=(enemy,),
            facts=replace(source.facts,no_ambush=False),battlefield=replace(source.battlefield,
                ambushing_side=CombatSide.OPPOSITION,bilocations=(fact,)))
        dice = [1]*4+[10]+[1]*5+[10]*40
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        opening, = steps(result,PcBilocationChannelStart)
        intent, = steps(result,PcMedicalIntentProof)
        treatment, = steps(result,PcMedicalTreatmentProof)
        application, = steps(result,PcMedicalTreatmentApplicationProof)
        closing, = steps(result,PcBilocationChannelEnd)
        self.assertEqual(opening.state.party[0].injury.wounds[0].entry_id,WoundEntryId.CRUSHED_RIB)
        self.assertTrue(opening.state.party[0].injury.conditions.has(Condition.DRAINED))
        self.assertFalse(opening.state.party[0].injury.wounds[0].treated)
        self.assertEqual(intent.proof.choice.target_id,'pc1')
        kit, = opening.state.party[0].tool_inventory.items
        self.assertEqual(treatment.proof.request.hand_use.kit_id,kit.id)
        self.assertIsNone(treatment.proof.execution.resolution.test_result)
        self.assertEqual(application.state.party[0].injury.wounds,closing.state.party[0].injury.wounds)
        self.assertTrue(closing.state.party[0].injury.wounds[0].treated)
        self.assertFalse(closing.state.party[0].injury.conditions.has(Condition.DRAINED))
        self.assertFalse(closing.state.party[0].injury.wounds[0].healed)
        self.assertEqual(len(closing.state.party[0].injury.wounds),1)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(application.source,closing.proof)
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_generated_profile_wizard_uses_same_owned_body_without_fate(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_magic_models import PcNpcMagicRecoverProof

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        member = replace(member,wizard=None,talents=(),talent_facts=None)
        npc = mage()
        npc = replace(npc,reason=6,willpower=10,
            wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=(SPELL,)))
        fact = PcBilocation('minion1','arena:zone:0','gm:npc-bilocation',
            (PcBilocationTurn(1,BilocationBody.FIRST),PcBilocationTurn(2,BilocationBody.SECOND)))
        source = replace(source,max_rounds=2,party=(member,),enemies=(npc.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        result = run_pc_melee_scenario(source,Constant(1))
        appearance, = steps(result,PcBilocationAppearance)
        self.assertEqual(appearance.proof.bodies.source.caster_id,'minion1')
        cast, = tuple(step.proof.casting for step in steps(result,PcCastingCommitProof)
            if step.proof.casting.spell_id is SPELL)
        self.assertIsNone(cast.fate_decline)
        self.assertIsNone(cast.glorious)
        self.assertEqual(result.state.enemy('minion1').state.weapon_inventory,
            appearance.state.enemy('minion1').state.weapon_inventory)
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        recovery, = steps(result,PcNpcMagicRecoverProof)
        self.assertLess(result.steps.index(opening),result.steps.index(recovery))
        self.assertLess(result.steps.index(recovery),result.steps.index(closing))
        change, = recovery.proof.execution.resolution.condition_changes
        self.assertEqual(change.entity_id,'minion1')
        self.assertFalse(recovery.state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_channel_swims_settles_crossing_and_periodic_hazards_on_its_own_body(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
        from towr.domain.test_models import Skill
        from towr.domain.water_scene_models import (
            WaterHazardFact, WaterHazardFrequency, WaterHazardKind, WaterHazardScope,
            WaterPassageFact, WaterScene, WaterSwimmingTest, WaterZoneFact,
        )

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        member = replace(member,pc=replace(member.pc,agility=3,athletics=3))
        enemy = mage()
        enemy = replace(enemy,reason=9,willpower=10,agility=3,athletics=3,endurance=3,
            wizard=replace(enemy.wizard,lores=('illusion',),memorised_spells=(PcSpellId.GLITTERING_ROBE,)))
        fact, = source.battlefield.bilocations
        origin, destination = 'arena:zone:0','arena:zone:1'
        fact = replace(fact,second_zone_id=origin,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.SECOND)))
        water = WaterScene((WaterZoneFact('river','gm:river',destination,True),),(
            WaterPassageFact('enter','gm:enter',origin,destination,destination,True,WaterSwimmingTest(2,origin)),),(
            WaterHazardFact('current','gm:current',destination,WaterHazardKind.OTHER_WATER,
                WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,Skill.ENDURANCE,1,False,
                (Condition.DRAINED,)),
            WaterHazardFact('cold','gm:cold',destination,WaterHazardKind.OTHER_WATER,
                WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.END_OWN_TURN,Skill.ENDURANCE,1,False,
                (Condition.DRAINED,)),
        ))
        source = replace(source,max_rounds=2,party=(member,),enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,),water=water))
        result = run_pc_melee_scenario(source,Constant(1))
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        phases = result.steps[result.steps.index(opening)+1:result.steps.index(closing)]
        movement, exposure, continuation = phases
        self.assertIs(type(movement.proof),PcPortalMovementProof)
        self.assertTrue(movement.proof.result.water_tests[0].passed)
        self.assertIs(type(exposure.proof),PcWaterHazardProof)
        self.assertIs(type(continuation.proof),PcWaterRouteContinuationProof)
        self.assertEqual(exposure.proof.request.bilocation_target.body_id,'pc1')
        self.assertTrue(exposure.proof.result.avoided)
        self.assertEqual(closing.state.battlefield.spatial.placement_for('pc1').zone_id,origin)
        periodic = tuple(step for step in steps(result,PcWaterHazardProof)
            if step.proof.request.actor_id == 'pc1' and step.proof.request.periodic_clock is not None)
        self.assertEqual(len(periodic),2)
        self.assertEqual(periodic[0].proof.request.bilocation_target.body_id,'pc1')
        self.assertNotEqual(periodic[1].proof.request.bilocation_target.body_id,'pc1')
        from towr.domain.pc_rapid_reload_models import actor_moved_this_turn
        self.assertTrue(actor_moved_this_turn(continuation.state,'pc1'))
        self.assertFalse(actor_moved_this_turn(closing.state,'pc1'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(movement.source,movement.proof.request.intent)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(exposure.state,pc_melee_proof_event(closing.proof))
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(1))
        self.addCleanup(prepared.close)
        self.assertEqual(prepared.outcome,result.outcome)
        self.assertEqual(prepared.executed_actions,result.executed_actions)
        self.assertEqual(prepared.state.battlefield,result.state.battlefield)
        self.assertEqual(prepared.state.party,result.state.party)
        self.assertEqual(tuple(type(row) for row in prepared.state.history),
            tuple(type(row) for row in result.state.history))

        from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof
        from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
        from towr.domain.turn_models import CombatActionSlotResult
        from towr.domain.pc_melee_result_models import pc_proof_executes_action
        careful_member = replace(member,pc=replace(member.pc,athletics=1))
        careful = replace(source,party=(careful_member,),battlefield=replace(source.battlefield,
            zone_features=(PcZoneFeatures(1,difficult_terrain=True),)))
        result = run_pc_melee_scenario(careful,Constant(1))
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        phase = tuple(pc_melee_proof_event(step.proof)
            for step in result.steps[result.steps.index(opening)+1:result.steps.index(closing)])
        self.assertEqual(tuple(map(type,phase)),(CombatActionSlotResult,PcPortalManoeuvreProof,
            PcWaterHazardProof,PcWaterRouteContinuationProof,PcWaterManoeuvreCompletionProof))
        self.assertTrue(phase[1].terrain_is_careful)
        self.assertEqual(sum(pc_proof_executes_action(proof) for proof in phase),1)
        self.assertFalse(any(type(proof) is PcTerrainTraversalProof for proof in phase))
        self.assertIsNone(result.unsupported)

    def test_channel_crosses_only_from_its_declared_portal_side(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.unit.test_pc_prayer_action import description
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.faith_portal_scene_models import (
            FaithPortalScene, PortalActorSideFact, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation,
        )
        from towr.domain.faith_scene_models import FaithCreatureFact
        from towr.domain.faith_undead_prayer_models import (
            FaithUndeadCreatureFact, PortalShapeKind, PortalSide, PortalThresholdShape, UndeadMind,
        )
        from towr.domain.pc_bilocation_models import PcBilocationPortalSide
        from towr.domain.pc_portal_prayer_models import PcPortalMovementProof, pc_portal_sides

        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        priest_scene = description(PrayerId.PORTALS_THRESHOLD)
        priest, = priest_scene.party
        priest = replace(priest,pc=replace(priest.pc,reason=3,willpower=1))
        enemy = mage()
        enemy = replace(enemy,reason=9,willpower=10,
            wizard=replace(enemy.wizard,lores=('illusion',),memorised_spells=(PcSpellId.GLITTERING_ROBE,)))
        fact, = source.battlefield.bilocations
        origin, destination = 'arena:zone:0','arena:zone:1'
        boundary = 'gm:line'
        fact = replace(fact,second_zone_id=origin,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST)),
            second_portal_sides=(PcBilocationPortalSide(boundary,PortalSide.SECOND),))
        context = priest_scene.battlefield.faith_context
        paths = (PortalRouteFact('path:cross','gm:cross',origin,destination,PortalRouteRelation.CROSSING,
            destination,PortalSide.SECOND,PortalSide.FIRST,1),)
        offer = PortalBoundaryOffer(PortalThresholdShape(boundary,'gm:shape',PortalShapeKind.LINE,
            (origin,destination)),('pc',),paths)
        portal = FaithPortalScene(context.gm_confirmation_id,(offer,),
            (FaithUndeadCreatureFact('gm:undead','pc1',UndeadMind.SENTIENT),),
            (PortalActorSideFact('gm:original','gm:side',boundary,'pc1',origin,PortalSide.FIRST),
                PortalActorSideFact('gm:priest','gm:side',boundary,'pc',origin,PortalSide.SECOND)))
        context = replace(context,portal_scene=portal,
            terminal_wounds=(*context.terminal_wounds,*(replace(row,target_id='pc1',id=row.id+':pc1')
                for row in context.terminal_wounds)),
            creatures=(FaithCreatureFact('pc',False),FaithCreatureFact('pc1',True),FaithCreatureFact('minion1',False)))
        source = replace(source,max_rounds=2,party=(priest,member),pc_activation_order=('pc','pc1'),
            player_side_activation_order=('pc','pc1'),
            enemy_target_priority=('pc1','pc'),enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,),faith_context=context))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario,source)
        with self.assertRaisesRegex(ValueError,'actual scene boundary'):
            replace(source,battlefield=replace(source.battlefield,bilocations=(replace(fact,
                second_portal_sides=(PcBilocationPortalSide('unknown',PortalSide.SECOND),)),)))
        result = run_pc_melee_scenario(source,Constant(2))
        appearance, = steps(result,PcBilocationAppearance)
        copy_id = pc_melee_proof_event(appearance.proof).bodies.second.placement.entity_id
        movement, = steps(result,PcPortalMovementProof)
        self.assertEqual(movement.proof.request.plan.actor_id,'pc1')
        crossing, = movement.proof.result.crossings
        self.assertTrue(crossing.passed)
        self.assertEqual(crossing.request.physical_actor_id,copy_id)
        self.assertTrue(movement.state.party[1].injury.conditions.has(Condition.DRAINED))
        closing, = steps(result,PcBilocationChannelEnd)
        sides = {row.actor_id:(row.zone_id,row.side) for row in pc_portal_sides(closing.state)}
        self.assertEqual(sides['pc1'],(origin,PortalSide.FIRST))
        self.assertEqual(sides[copy_id],(destination,PortalSide.FIRST))
        self.assertFalse(closing.state.party[1].injury.conditions.has(Condition.DRAINED))
        from towr.domain.pc_bilocation_combat import expected_channel_movement
        from towr.domain.pc_portal_prayer_models import PortalPhysicalView, pc_portal_segment_view
        view = pc_portal_segment_view(movement.source)
        unknown = PortalPhysicalView(movement.source,view.histories,
            tuple(row for row in view.sides if row.actor_id != 'pc1'))
        self.assertIsNone(expected_channel_movement(unknown))

    def test_channel_can_draw_a_carried_grimoire_for_its_own_casting_test(self):
        from tests.unit.test_grimoire_physical import book
        from towr.domain.grimoire_models import GrimoireSource
        from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof, grimoire_readable
        from towr.domain.weapon_inventory_models import WeaponItemLocation

        source = scenario(RangedWeaponRange.MEDIUM,damage=1,reason=6)
        member, = source.party
        member = replace(member,pc=replace(member.pc,tools=(book(),)),
            wizard=replace(member.wizard,lores=('illusion','battle_magic'),
                grimoire=GrimoireSource('book',(PcSpellId.HAMMERHAND,),False,True)))
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.FIRST)))
        source = replace(source,max_rounds=2,party=(member,),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        result = run_pc_melee_scenario(source,Constant(1))
        opening, = steps(result,PcBilocationChannelStart)
        closing, = steps(result,PcBilocationChannelEnd)
        equipment = next(step for step in steps(result,PcGrimoireEquipmentProof)
            if result.steps.index(opening) < result.steps.index(step) < result.steps.index(closing))
        proof = pc_melee_proof_event(equipment.proof)
        self.assertIs(proof.previous_tools.items[0].location,WeaponItemLocation.CARRIED)
        self.assertTrue(grimoire_readable(equipment.state,'pc1'))
        self.assertEqual(equipment.state.round_state.active_turn.action_slots,())
        self.assertEqual(closing.state.party[0].tool_inventory,equipment.state.party[0].tool_inventory)
        self.assertGreater(pc_melee_proof_event(closing.proof).focus.parked_magic.casting_successes,0)

    def test_sequential_and_spawned_summaries_keep_the_same_budget(self):
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation

        source = scenario(RangedWeaponRange.CLOSE,damage=1,reason=10)
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.SECOND)))
        source = replace(source,max_rounds=2,battlefield=replace(source.battlefield,bilocations=(fact,)))
        request = PcMeleeSimulationRequest(source,42,2)
        sequential = run_pc_melee_simulation(request)
        parallel = run_pc_melee_simulation_parallel(request,workers=2,batch_size=1)
        self.assertEqual(sequential,parallel)
        summary = summarize_pc_melee_simulation(parallel)
        self.assertGreater(summary.magic_counts[0].spell_casts,0)

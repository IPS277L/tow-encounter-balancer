"""Actual physical formal spell recipients retain their original source and clock."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_initial_bilocation import seed
from tests.integration.test_pc_bilocation_combat import scenario, steps
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_bilocation_pit import initial_pit
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_bilocation_models import BilocationBody, InitialSpellBody, PcInitialSpellBody
from towr.domain.pc_bilocation_combat import (
    PcBilocationAppearance, PcBilocationRevealProof,
    bilocation_body_targets, bilocation_body_view,
)
from towr.domain.pc_formal_buff_models import active_formal_effects
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_countercasting_models import PcCastingCommitProof
from towr.domain.pc_shield_models import pc_shield_resilience
from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
from towr.domain.pc_fire_spell_models import fire_ward_potency
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.movement_models import MovementSpeed
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def buff(spell, actor, body, *, caster=None, potency=2, turns=None):
    zone = 'before:zone' if spell in (PcSpellId.RALLY,PcSpellId.FLEETFOOT) else None
    return PcInitialSpellSeed('prior:'+spell.value,spell.value,caster or actor,potency,(actor,),
        'gm:prior-buff',(),remaining_turns=turns,cast_zone_id=zone,
        recipient_bodies=(PcInitialSpellBody(actor,body),))


class BilocationFormalBuffTests(PcPreparedAssertions, TestCase):
    def test_existing_ward_is_inherited_at_actual_cast(self):
        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','elementalism')))
        source = with_spells(replace(source,party=(caster,)),
            prior_spell(PcSpellId.FIERY_AEGIS,('pc1',),caster='pc1',potency=3))
        result = run_pc_melee_scenario(source,Constant(1))
        appearance, = steps(result,PcBilocationAppearance)
        self.assertEqual(fire_ward_potency(appearance.source,'pc1'),3)
        for target in bilocation_body_targets(appearance.state,'pc1').values():
            self.assertEqual(fire_ward_potency(bilocation_body_view(appearance.state,target),'pc1'),3)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_only_the_enchanted_hammerhand_body_uses_magical_brawn(self):
        from tests.integration.test_hammerhand_lifetime_native import hammerhand_scene
        from tests.integration.test_initial_timed_spells import attacks
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.attack_models import ConditionImpactSpec, DamageImpactSpec
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_bilocation_models import PcBilocation, PcBilocationTurn
        from towr.domain.pc_melee_result_models import pc_melee_proof_event

        source = hammerhand_scene(rounds=2)
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','battle_magic'),memorised_spells=()))
        fact = PcBilocation('pc1','arena:zone:0','gm:copy',
            (PcBilocationTurn(1,BilocationBody.FIRST),PcBilocationTurn(2,BilocationBody.SECOND)))
        source = replace(source,party=(caster,),facts=replace(source.facts,can_leave_zone=True),battlefield=PcBattlefieldSpec(
            RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,bilocations=(fact,)))
        source = with_spells(source,seed(),buff(PcSpellId.HAMMERHAND,'pc1',InitialSpellBody.SECOND,turns=2))
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        first, second = (pc_melee_proof_event(step.proof) for step in attacks(battle,'pc1'))
        self.assertIs(type(first.request.kernel_request.attack.impact_spec),ConditionImpactSpec)
        self.assertIs(type(second.request.kernel_request.attack.impact_spec),DamageImpactSpec)
        self.assertTrue(second.request.kernel_request.attack.impact_spec.magical_source)
        self.assert_same(source,factory=lambda _:PrefixDice(()))

    def test_oaken_cast_targets_both_actual_allied_bodies(self):
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from tests.integration.test_initial_bilocation import declaration
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources

        source = scenario_for(command_for(PcSpellId.OAKEN_SHIELD,count=1,allies=1,initial_range='short',
            bilocations=[declaration('ally:1',zone=0)]))
        caster, ally = source.party
        ally = replace(ally,wizard=replace(caster.wizard,lores=('illusion',),memorised_spells=()),
            talents=caster.talents)
        source = with_spells(replace(source,party=(caster,ally)),seed('ally:1'))
        result = run_pc_melee_scenario(source,Constant(1))
        cast, = steps(result,PcCastingCommitProof)
        body_targets = bilocation_body_targets(cast.state,'ally:1')
        self.assertEqual(set(effect.target_id for effect in cast.proof.casting.targets.follow_ups),
            {'pc',*body_targets})
        for target in body_targets.values():
            before = bilocation_body_view(cast.source,target)
            after = bilocation_body_view(cast.state,target)
            self.assertEqual(pc_shield_resilience(after,'ally:1').total,
                pc_shield_resilience(before,'ally:1').total+2)
            self.assertEqual(len(ongoing_armour_sources(after,'ally:1')),1)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_dispel_keeps_the_ownership_of_runtime_physical_recipients(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from tests.integration.test_initial_bilocation import declaration
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof, ongoing_armour_sources

        source = scenario_for(command_for(PcSpellId.OAKEN_SHIELD,count=1,allies=1,initial_range='short',
            bilocations=[declaration('ally:1',zone=0)],runtime_dispel_access=[dict(caster_id='pc',
                spell='oaken_shield',accessible_actor_ids=['generated-npc:1'],gm_confirmation_id='gm:ward')]))
        caster, ally = source.party
        ally = replace(ally,wizard=replace(caster.wizard,lores=('illusion',),memorised_spells=()),
            talents=caster.talents)
        enemy = replace(mage(),wizard=None,talents=(free_dispeller(),),willpower=5,reason=10)
        source = with_spells(replace(source,party=(caster,ally),
            enemies=(enemy.participant('generated-npc:1'),)),seed('ally:1'))
        dice = (1,)*3 + (10,)*10 + (1,)*100
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        dispel, = steps(result,PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        parked, = (placement for placement in bilocation_body_targets(dispel.source,'ally:1')
            if placement != 'ally:1')
        self.assertEqual(dispel.proof.physical_recipient_owners,((parked,'ally:1'),))
        self.assertEqual(set(dispel.proof.live_effect_target_ids),{'pc','ally:1'})
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        with self.assertRaises(ValueError):
            complete_pc_melee_step(dispel.source,replace(dispel.proof,
                physical_recipient_owners=((parked,'pc'),)))
        for target in bilocation_body_targets(dispel.state,'ally:1').values():
            self.assertFalse(ongoing_armour_sources(bilocation_body_view(dispel.state,target),'ally:1'))
        self.assert_same(source,factory=lambda _:PrefixDice(dice))

    def test_necromantic_buffs_keep_distinct_attack_and_speed_sources(self):
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from tests.integration.test_initial_bilocation import declaration
        from tests.integration.test_initial_spatial_spells import unmemorised
        from tests.integration.test_necromancy_formal_spells import undead
        from towr.domain.pc_necromancy_battlefield_models import face_potency
        from towr.domain.pc_necromancy_models import vanhel_effects

        source = unmemorised(scenario_for(command_for(PcSpellId.BILOCATION,count=1,
            initial_range='close',bilocations=[declaration()],
            undead_creatures=[undead('pc',form='skeleton',speed='slow')])))
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','necromancy')))
        source = with_spells(replace(source,party=(caster,)),seed('pc'),
            buff(PcSpellId.FACE_OF_DEATH,'pc',InitialSpellBody.FIRST),
            buff(PcSpellId.VANHELS_DANSE_MACABRE,'pc',InitialSpellBody.SECOND))
        result = run_pc_melee_scenario(source,Constant(1))
        opening, = steps(result,PcBilocationAppearance)
        targets = bilocation_body_targets(opening.state,'pc')
        parked, = (body for placement,body in targets.items() if placement != 'pc')
        other = bilocation_body_view(opening.state,parked)
        self.assertEqual(face_potency(opening.state,'pc'),2)
        self.assertEqual(face_potency(other,'pc'),0)
        self.assertFalse(vanhel_effects(opening.state,'pc'))
        self.assertTrue(vanhel_effects(other,'pc'))
        self.assertIs(pc_battlefield_actor_speed(opening.state,'pc'),MovementSpeed.SLOW)
        self.assertIs(pc_battlefield_actor_speed(other,'pc'),MovementSpeed.NORMAL)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_rally_checks_only_the_broken_body_and_preserves_paid_recovery(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from tests.integration.test_initial_bilocation import declaration
        from towr.domain.pc_condition_recover_models import PcConditionRecoverProof

        source = scenario_for(command_for(PcSpellId.RALLY,count=1,allies=1,ally_willpower=4,
            initial_range='close',bilocations=[declaration('ally:1',zone=0)],
            toxin_exposures=[dict(id='fear',gm_confirmation_id='gm:fear',round_number=1,
                phase='before_turn',anchor_actor_id='pc',target_id='ally:1',kind='alcohol',
                avoidance_skill='endurance',rating=6,failure_causes_wound=False,failure_conditions=['broken'])]))
        caster, ally = source.party
        ally = replace(ally,wizard=replace(caster.wizard,lores=('illusion',),memorised_spells=()),
            talents=caster.talents)
        source = with_spells(replace(source,party=(caster,ally)),seed('ally:1'))
        dice = (10,)*9
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        tests = tuple(step.proof for step in steps(result,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.RALLY and step.proof.task.target_id == 'ally:1')
        self.assertEqual(len(tests),2)
        failed, = (proof for proof in tests if proof.result is not None)
        self.assertFalse(failed.result.succeeded)
        self.assertEqual(failed.task.bilocation_target.body_id,'ally:1')
        recover, = (step.proof for step in steps(result,PcConditionRecoverProof)
            if step.proof.request.rally is not None)
        self.assertEqual(recover.request.rally.resolution_id,failed.task.id)
        self.assert_same(source,factory=lambda _:PrefixDice(dice))

    def test_inheritance_and_revelation_preserve_only_survivors_effects(self):
        for lost in (BilocationBody.FIRST,BilocationBody.SECOND):
            with self.subTest(lost=lost):
                source = initial_pit((lost,1))
                caster, = source.party
                caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','battle_magic','elementalism')))
                source = replace(source,party=(caster,))
                seeds = (seed(),buff(PcSpellId.FIERY_AEGIS,'pc1',InitialSpellBody.SECOND),
                    buff(PcSpellId.FLEETFOOT,'pc1',InitialSpellBody.BOTH,turns=2),
                    buff(PcSpellId.GLITTERING_ROBE,'pc1',InitialSpellBody.FIRST,turns=2))
                source = with_spells(source,*seeds)
                battle = run_pc_melee_scenario(source,Constant(1))
                opening, = steps(battle,PcBilocationAppearance)
                targets = bilocation_body_targets(opening.state,'pc1')
                other = next(target for placement,target in targets.items() if placement != 'pc1')
                second = bilocation_body_view(opening.state,other)
                self.assertEqual(fire_ward_potency(opening.state,'pc1'),0)
                self.assertEqual(fire_ward_potency(second,'pc1'),2)
                for view in (opening.state,second):
                    self.assertIs(pc_battlefield_actor_speed(view,'pc1'),MovementSpeed.FAST)
                self.assertFalse(active_formal_effects(second,PcSpellId.GLITTERING_ROBE,'pc1'))
                reveal, = steps(battle,PcBilocationRevealProof)
                self.assertEqual(fire_ward_potency(reveal.state,'pc1'),2 if lost is BilocationBody.FIRST else 0)
                self.assertEqual(bool(active_formal_effects(reveal.state,PcSpellId.GLITTERING_ROBE,'pc1')),
                    lost is BilocationBody.SECOND)
                self.assertIs(pc_battlefield_actor_speed(reveal.state,'pc1'),MovementSpeed.FAST)
                self.assertFalse(active_formal_effects(battle.state,PcSpellId.FLEETFOOT,'pc1'))
                if lost is BilocationBody.FIRST:
                    self.assert_same(source,factory=lambda _:Constant(1))

    def test_runtime_self_robe_cast_affects_only_releasing_body(self):
        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        member, = source.party
        member = replace(member,wizard=replace(member.wizard,memorised_spells=(PcSpellId.GLITTERING_ROBE,)))
        source = with_spells(replace(source,party=(member,)),seed())
        result = run_pc_melee_scenario(source,Constant(1))
        cast, = (step for step in steps(result,PcCastingCommitProof) if step.proof.casting.spell_id is PcSpellId.GLITTERING_ROBE)
        effect, = active_formal_effects(cast.state,PcSpellId.GLITTERING_ROBE,'pc1')
        placement = next(key for key in bilocation_body_targets(cast.state,'pc1') if key != 'pc1')
        other = bilocation_body_targets(cast.state,'pc1')[placement]
        self.assertFalse(active_formal_effects(bilocation_body_view(cast.state,other),PcSpellId.GLITTERING_ROBE,'pc1'))
        self.assertEqual(effect,cast.proof.casting.targets.follow_ups[0])
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_fireball_freezes_warded_and_unwarded_damage_separately(self):
        from tests.integration.test_pc_bilocation_combat import hostile_spell_scenario
        from tests.integration.test_initial_spatial_spells import unmemorised
        source = unmemorised(hostile_spell_scenario(PcSpellId.FIREBALL,'battle_magic',second_zone=1,toughness=7))
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','elementalism')))
        from towr.domain.turn_models import CombatSide
        source = replace(source,party=(caster,),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        source = with_spells(source,seed(),
            buff(PcSpellId.FIERY_AEGIS,'pc1',InitialSpellBody.SECOND,potency=3))
        result = run_pc_melee_scenario(source,Constant(1))
        effects = {step.proof.task.bilocation_target.body_id:step.proof.task.value
            for step in steps(result,PcMagicEffectProof) if step.proof.task.kind is PcMagicTaskKind.DAMAGE}
        first = effects.pop('pc1')
        self.assertEqual(tuple(effects.values()),(first-3,))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_lightning_selects_unarmoured_body_with_its_actual_resilience(self):
        from tests.integration.test_pc_bilocation_combat import hostile_spell_scenario
        from tests.integration.test_initial_spatial_spells import unmemorised
        from towr.domain.turn_models import CombatSide

        source = unmemorised(hostile_spell_scenario(PcSpellId.LIGHTNING_BLAST,'elementalism',toughness=6))
        caster, = source.party
        caster = replace(caster,armour_worn=False,wizard=replace(caster.wizard,lores=('illusion','battle_magic')))
        npc = replace(source.enemies[0].definition.generated_components,reason=3)
        source = replace(source,party=(caster,),enemies=(npc.participant('minion1'),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        source = with_spells(source,seed(),buff(PcSpellId.OAKEN_SHIELD,'pc1',InitialSpellBody.FIRST))
        result = run_pc_melee_scenario(source,Constant(1))
        hit, = (step.proof.task for step in steps(result,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.DAMAGE)
        self.assertNotEqual(hit.bilocation_target.body_id,'pc1')
        self.assertEqual(hit.value,7)
        self.assert_same(source,factory=lambda _:Constant(1))

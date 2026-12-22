"""The last two Talents through real observations and Casting proofs."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import free_talent, paid_talent
from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind
from towr.adapters.dynamic_encounter_json import (
    encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.exacting_test_models import ExactingTestProgress
from towr.domain.magic_models import SpellRange
from towr.domain.pc_arcane_observation_models import ArcaneObservationKind as Kind, PcArcaneObservation, PcSpite, SpiteBargain
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_countercasting_models import PcCastingCommitProof
from towr.domain.pc_improvised_spell_models import (
    PcImprovisedSpell, PettyAreaTargets, PettyDuration, PettyEffect, PettyHazard, PettyHazardTrigger,
)
from towr.domain.pc_investigation_models import PcInvestigationProof
from towr.domain.pc_magic_models import PcMagicEffectProof, PcMiscastRollProof
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.pc_melee_result_models import PcMeleeOutcome
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import Skill, TestProfile, TestRequest
from towr.domain.touched_by_winds_models import (
    MagicLoreStudy, generated_touched_talent, study_magic_lore, touched_magic_lore, wizard_acquisition_cost,
)
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee


def battle(**scene):
    source = make_pc_melee_scenario()
    hero = source.party[0]
    hero = replace(hero, pc=replace(hero.pc, reason=3,willpower=4,initiative=3,awareness=4,
        fellowship=3,charm=4), policy=PcMeleePolicy.AUTOMATIC_COMBAT,
        talents=(generated_touched_talent('battle_magic'),paid_talent(TalentId.SPITESEER)),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.WOOD_ELF))
    return replace(source,party=(hero,),facts=replace(source.facts,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,**scene))


def run(source, values):
    rng = ScriptedD10(values)
    result = run_pc_melee_scenario(source,rng)
    rng.assert_exhausted()
    return result


def stone():
    return PcImprovisedSpell('stone','pc','gm','battle_magic','minion1',PettyEffect.DAMAGE,
        'Hurl a stone',SpellRange.CLOSE,arcane_paraphernalia=True)


class WindsTalentTests(TestCase):
    def test_selected_unlearned_lore_casts_and_first_nine_causes_real_miscast(self):
        source = battle(improvised_spells=(stone(),))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        plain = run(source,(1,1,1))
        self.assertEqual(plain.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        commit = next(step.proof.casting for step in plain.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(commit.post_test.wizard_level,0)
        self.assertEqual(commit.targets.follow_ups[0].potency,3)
        self.assertEqual(commit.spell_id,stone())
        draws = (1,1,9,1,1)
        result = run(source,draws)
        miscast = next(step.proof for step in result.steps if type(step.proof) is PcMiscastRollProof)
        self.assertEqual(miscast.result.total,2)
        rng = ScriptedD10(draws)
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source),rng)
        try:
            self.assertEqual(prepared.outcome,result.outcome)
            self.assertEqual(prepared.state.history,result.state.history)
            rng.assert_exhausted()
        finally:
            prepared.close()

    def test_petty_battle_duration_ends_on_actual_victory(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
        source = automatic_source(pc_count=2,enemy_count=1,rounds=1)
        actor, ally = source.party
        actor = replace(actor,talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN),
            pc=replace(actor.pc,reason=3,willpower=5))
        target = source.npc_activation_order[0]
        spell = replace(stone(),actor_id=actor.actor_id,target_id=target,effect=PettyEffect.CONDITION,
            condition=Condition.BLINDED,duration=PettyDuration(additional_cv=0))
        source = replace(source,party=(actor,ally),facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1,1,1,1,10,10)))
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        ending = next(step for step in result.steps if type(step.proof) is PcOngoingBattleEndProof)
        self.assertTrue(ending.source.enemy(target).state.injury.conditions.has(Condition.BLINDED))
        self.assertFalse(ending.state.enemy(target).state.injury.conditions.has(Condition.BLINDED))
        self.assertTrue(pc_cast_spell_lifetimes(result.state)[0].ended)

    def test_only_selected_lore_and_actual_trappings_grant_petty_casting(self):
        for changed in (replace(stone(),lore_id='elementalism'),replace(stone(),arcane_paraphernalia=False)):
            result = run(battle(improvised_spells=(changed,)),(1,1,1,10,10))
            self.assertFalse(any(type(step.proof) is PcCastingCommitProof for step in result.steps))

    def test_wizard_can_use_a_declared_petty_spell_from_an_actually_learned_lore(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_source_models import PcWizardProfile
        spell = replace(stone(),arcane_paraphernalia=False)
        source = battle(improvised_spells=(spell,))
        member = replace(source.party[0],talents=(paid_talent(TalentId.WIZARD),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN),
            wizard=PcWizardProfile('human',1,('battle_magic',),(),True),
            pc=replace(source.party[0].pc,weapon_skill=1,melee=1,willpower=8))
        source = replace(source,party=(member,),facts=replace(source.facts,daylight_confirmed=True))
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1)))
        cast, = (step.proof.casting for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(cast.spell_id,spell)
        self.assertEqual(cast.post_test.wizard_level,1)

    def test_spite_is_sensed_persuaded_and_only_helps_if_paid(self):
        for paid in (False,True):
            source = battle(spites=(PcSpite('spirit',1,willpower=TestProfile(2,4)),),
                arcane_observations=(
                    PcArcaneObservation('bargain','pc',1,Kind.BARGAIN,'spirit','gm',Skill.CHARM,
                        SpiteBargain('guard its home','the coin in the pocket','find the lost key',paid,opposed=True)),
                ))
            rng = Random(21)
            result = run_pc_melee_scenario(source,rng)
            notice,bargain = (step.proof for step in result.steps if type(step.proof) is PcInvestigationProof)
            self.assertTrue(notice.discovered)
            self.assertEqual(notice.opportunity.target_id,'spirit')
            self.assertIsNone(notice.test)
            self.assertIsNotNone(bargain.opposition)
            self.assertTrue(bargain.discovered)
            self.assertEqual(bargain.secured_help,'find the lost key' if paid else None)

    def test_illusory_spite_requires_awareness_and_long_spite_is_out_of_range(self):
        source = battle(spites=(PcSpite('in-range',1,True),PcSpite('far',2)),
            arcane_observations=(
                PcArcaneObservation('notice','pc',1,Kind.SPITE,'in-range','gm'),
                PcArcaneObservation('far','pc',1,Kind.SPITE,'far','gm'),
            ))
        result = run_pc_melee_scenario(source,Random(9))
        observation, = (step.proof for step in result.steps if type(step.proof) is PcInvestigationProof)
        self.assertEqual(observation.opportunity.target_id,'in-range')
        self.assertEqual(observation.test.profile,TestProfile(3,4))

    def test_study_and_cost_use_own_chosen_lore_and_paid_chronology(self):
        talents = (generated_touched_talent('battle_magic'),)
        test = TestRequest('endeavour:1',TestProfile(2,5))
        rng = ScriptedD10((1,1,1,1))
        study = MagicLoreStudy('pc','battle_magic','tutor','study',ExactingTestProgress('endeavour',4))
        following,result,lores = study_magic_lore(study,test,talents,(),rng,drained=False)
        rng.assert_exhausted()
        self.assertTrue(result.progress.completed)
        self.assertEqual(following,replace(study,progress=result.progress))
        self.assertEqual(tuple(row.id for row in lores),('battle_magic',))
        acquisition = paid_talent(TalentId.WIZARD).acquisitions[0]
        self.assertEqual(wizard_acquisition_cost(acquisition,touched_before_purchase=True),3)
        self.assertEqual(wizard_acquisition_cost(acquisition,touched_before_purchase=False),4)

    def test_generated_sources_offer_both_talents_without_a_fake_wizard(self):
        raw = request('sword')
        raw['search_space'].update(allowed_origins=['wood_elf'],allowed_talents=['spiteseer'],
            allowed_touched_lore_ids=['illusion'])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(12)
        sampled = tuple(command.request.sample_npc(rng) for _ in range(24))
        self.assertTrue(any(TalentId.SPITESEER in tuple(t.id for t in actor.talents) for actor in sampled))
        actor = next(actor for actor in sampled if touched_magic_lore(actor.talents) is not None)
        self.assertEqual(touched_magic_lore(actor.talents),'illusion')
        self.assertIsNone(actor.wizard)
        self.assertTrue(command.request.space.contains(actor))

    def test_generated_npc_senses_a_spite_and_casts_against_pc_magic_resistance(self):
        raw = request('sword')
        actor_id = 'generated-npc:1'
        raw['npc_count'] = {'minimum':1,'maximum':1}
        raw['party'][0]['talents'] = [{'id':'magic_resistance','acquisitions':[
            {'phase':'advancement','funding':'xp'}]}]
        raw['search_space'].update(allowed_origins=['wood_elf'],allowed_talents=['spiteseer'],
            allowed_touched_lore_ids=['battle_magic'],reason=[5],willpower=[7])
        raw['scene'].update(range='close',spites=[{'id':'spirit','zone':0}],
            improvised_spells=[{'id':'stone','actor_id':actor_id,'target_id':raw['party'][0]['actor_id'],
                'gm_confirmation_id':'gm','lore_id':'battle_magic','tier':'petty','effect':'damage',
                'description':'Hurl a stone','range':'close','arcane_paraphernalia':True}])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(12)
        actor = next(actor for actor in (command.request.sample_npc(rng) for _ in range(24))
            if {TalentId.SPITESEER,TalentId.TOUCHED_BY_THE_WINDS} <= {talent.id for talent in actor.talents})
        source = command.request.scenario((actor,),'npc:touch')
        from tests.integration.test_casting_window_native import PrefixDice
        result = run_pc_melee_scenario(source,PrefixDice((10,)*7+ (1,)*5))
        notice = next(step.proof for step in result.steps if type(step.proof) is PcInvestigationProof)
        cast = next(step.proof.casting for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(notice.actor_id,actor_id)
        self.assertEqual(cast.actor_id,actor_id)
        self.assertEqual(cast.post_test.wizard_level,0)
        self.assertIsNone(cast.glorious)
        effect, = cast.targets.targets
        self.assertEqual(effect.potency.effective_potency,effect.potency.base_potency-1)

    def test_dynamic_npc_can_observe_failed_casting_with_its_own_awareness(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        raw = request('sword')
        caster = raw['party'][0]
        caster['talents'] = [{'id':'touched_by_the_winds','acquisitions':[
            {'phase':'creation','funding':'free','choice':{'lore_id':'battle_magic'}}]}]
        caster['characteristics']['reason'] = 3
        caster['skills']['willpower'] = 5
        actor_id = 'generated-npc:1'
        raw['npc_count'] = {'minimum':1,'maximum':1}
        raw['search_space'].update(allowed_origins=['human'],allowed_talents=[],
            allowed_touched_lore_ids=['illusion'],initiative=[2],awareness=[5])
        raw['scene'].update(range='close',improvised_spells=[{'id':'stone','actor_id':caster['actor_id'],
            'target_id':actor_id,'gm_confirmation_id':'gm','lore_id':'battle_magic','tier':'petty','effect':'damage',
            'description':'Hurl a stone','range':'close','arcane_paraphernalia':True}],
            arcane_observations=[{'id':'notice','actor_id':actor_id,'round_number':1,'kind':'spell',
                'target_id':caster['actor_id'],'gm_confirmation_id':'gm:watch','observe_casting':True}])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(12)
        actor = next(actor for actor in (command.request.sample_npc(rng) for _ in range(24))
            if touched_magic_lore(actor.talents) == 'illusion')
        source = command.request.scenario((actor,),'observe-failed-casting')
        result = run_pc_melee_scenario(source,PrefixDice((1,10,10,10,10)))
        start = next(step.proof for step in result.steps if type(step.proof) is PcCastingTestProof)
        notice, = (step.proof for step in result.steps if type(step.proof) is PcInvestigationProof)
        commit = next(step.proof.casting for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(notice.actor_id,actor_id)
        self.assertEqual(notice.casting_request_id,start.request.id)
        self.assertEqual(notice.test.profile,TestProfile(2,5))
        self.assertFalse(notice.discovered)
        self.assertIsNone(notice.glorious)
        self.assertIsNone(commit.spell_id)

    def test_arcane_sight_miscast_makes_magic_observation_glorious(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.magic_models import MiscastTableEntryId
        from towr.domain.test_models import TestQuality
        source = automatic_source(pc_count=2,enemy_count=1,rounds=1)
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_magic_source_models import PcSpellId
        first, second = source.party
        wizard_source = magic_scenario(level=1,spells=(PcSpellId.LIGHTNING_BLAST,),enemies=1)
        wizard = wizard_source.party[0]
        actor = replace(first,talents=wizard.talents,wizard=wizard.wizard,
            pc=replace(first.pc,reason=3,willpower=10,initiative=2,awareness=5))
        observer = replace(second,talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN),
            pc=replace(second.pc,reason=3,willpower=5,initiative=2,awareness=5))
        spell = replace(stone(),id='stone-observer',actor_id=observer.actor_id,
            target_id=source.npc_activation_order[0])
        observation = PcArcaneObservation('watch-casting',actor.actor_id,1,Kind.SPELL,
            observer.actor_id,'gm:notice',observe_casting=True)
        source = replace(source,party=(actor,observer),enemies=wizard_source.enemies,
            facts=replace(source.facts,can_leave_zone=True,daylight_confirmed=True),
            battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,improvised_spells=(spell,),arcane_observations=(observation,)))
        result = run_pc_melee_scenario(source,PrefixDice((9,9,9,7,7,7,6,1,1,1,1,1)))
        roll, = (step.proof for step in result.steps if type(step.proof) is PcMiscastRollProof)
        self.assertIs(roll.result.entry.id,MiscastTableEntryId.ARCANE_SIGHT)
        notice, = (step.proof for step in result.steps if type(step.proof) is PcInvestigationProof)
        self.assertEqual(tuple(modifier.quality for modifier in notice.test.quality_modifiers),(TestQuality.GLORIOUS,))

    def test_magic_item_uses_held_instance_and_respects_concealing_illusion(self):
        raw = request('scarab_knife')
        member = raw['party'][0]
        member['talents'] = [{'id':'touched_by_the_winds','acquisitions':[
            {'phase':'creation','funding':'free','choice':{'lore_id':'illusion'}}]}]
        actor_id = member['actor_id']
        raw['npc_count'] = {'minimum':1,'maximum':1}
        raw['scene']['arcane_observations'] = [
            {'id':'masked','actor_id':actor_id,'round_number':1,'kind':'item',
             'target_id':'actual:scarab_knife','gm_confirmation_id':'gm','item_illusion':True},
            {'id':'clear','actor_id':actor_id,'round_number':1,'kind':'item',
             'target_id':'actual:scarab_knife','gm_confirmation_id':'gm'},
        ]
        command = parse_dynamic_encounter_request(json.dumps(raw))
        source = command.request.scenario((command.request.sample_npc(Random(12)),),'touch')
        result = run_pc_melee_scenario(source,Random(9))
        observation, = (step.proof for step in result.steps if type(step.proof) is PcInvestigationProof)
        self.assertEqual(observation.opportunity.id,'clear')
        self.assertIsNone(observation.test)

    def test_touch_observes_actual_staff_of_power_and_book_of_ashur(self):
        from tests.integration.test_arcane_casting_items_native import source_with
        from towr.domain.arcane_item_models import ArcaneItems
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.pc_arcane_observation_models import arcane_observation_skill
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        source=source_with(ArcaneItems(staff_of_power='weapon'),book_location=WeaponItemLocation.CARRIED)
        actor=source.party[0]
        actor=replace(actor,talents=(*actor.talents,generated_touched_talent('illusion')))
        source=replace(source,party=(actor,))
        state=prepare_pc_melee_state(source)
        for item,contact,illusion,expected in (
                ('weapon',False,False,None),('weapon',False,True,False),
                ('book',True,False,None),('book',False,False,False),('unknown',True,False,False)):
            with self.subTest(item=item,contact=contact,illusion=illusion):
                observation=PcArcaneObservation('touch',actor.actor_id,1,Kind.ITEM,item,'gm:contact',
                    contact_confirmed=contact,item_illusion=illusion)
                self.assertIs(arcane_observation_skill(state,observation),expected)

    def test_magic_awareness_uses_an_actual_ongoing_spell(self):
        from tests.integration.test_ongoing_dispelling_native import scene
        source = scene(include_dispeller=False)
        actor = source.party[0]
        actor = replace(actor,talents=(*actor.talents,generated_touched_talent('illusion')),
            pc=replace(actor.pc,initiative=4,awareness=5))
        observed = PcArcaneObservation('notice-ward',actor.actor_id,1,Kind.SPELL,'minion1','gm')
        for wards in (source.ongoing_spells, ()):
            trial = replace(source,party=(actor,),ongoing_spells=wards,
                facts=replace(source.facts,can_leave_zone=True),
                battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,arcane_observations=(observed,)))
            result = run_pc_melee_scenario(trial,Random(9))
            proofs = tuple(step.proof for step in result.steps if type(step.proof) is PcInvestigationProof)
            self.assertEqual(len(proofs),int(bool(wards)))
            if wards:
                self.assertEqual(proofs[0].test.profile,TestProfile(4,5))

    def test_approved_awareness_observes_an_instant_cast_without_using_a_slot(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.pc_countercasting_models import PcCastingTestProof, build_pc_casting_commit
        from towr.domain.pc_melee_result_models import PcMeleeStep, pc_proof_executes_action
        source = automatic_source(pc_count=2,enemy_count=1,rounds=1)
        actor, observer = tuple(replace(member,talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN),
            pc=replace(member.pc,reason=3,willpower=5,initiative=2,awareness=5)) for member in source.party)
        target = source.npc_activation_order[0]
        spell = replace(stone(),actor_id=actor.actor_id,target_id=target)
        observation = PcArcaneObservation('watch-casting',observer.actor_id,1,Kind.SPELL,
            actor.actor_id,'gm:notice',observe_casting=True)
        spec = PcBattlefieldSpec(Range.CLOSE,Range.LONG,improvised_spells=(spell,),arcane_observations=(observation,))
        source = replace(source,party=(actor,observer),facts=replace(source.facts,can_leave_zone=True),battlefield=spec)
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        rng = PrefixDice((1,1,1,1,10))
        result = run_pc_melee_scenario(source,rng)
        notice, = (step for step in result.steps if type(step.proof) is PcInvestigationProof)
        start = next(step for step in result.steps if type(step.proof) is PcCastingTestProof)
        commit = next(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(notice.proof.casting_request_id,start.proof.request.id)
        self.assertEqual(notice.proof.test.profile,TestProfile(2,5))
        self.assertEqual(notice.proof.result.trace.initial_values,(1,10))
        self.assertTrue(notice.proof.discovered)
        self.assertEqual(notice.source.round_state,notice.state.round_state)
        self.assertEqual(notice.source.casting_window,notice.state.casting_window)
        self.assertFalse(pc_proof_executes_action(notice.proof))
        self.assertEqual(commit.proof.casting.spell_id,spell)
        with self.assertRaisesRegex(ValueError,'approved observation'):
            PcMeleeStep(start.state,build_pc_casting_commit(start.state))
        with self.assertRaises(ValueError):
            PcMeleeStep(notice.state,notice.proof)
        with self.assertRaises(ValueError):
            PcMeleeStep(notice.source,replace(notice.proof,casting_request_id='other-casting'))
        without_permission = replace(source,battlefield=replace(source.battlefield,
            arcane_observations=(replace(observation,observe_casting=False),)))
        ordinary = run_pc_melee_scenario(without_permission,PrefixDice((1,1,1,1,10)))
        self.assertFalse(any(type(step.proof) is PcInvestigationProof for step in ordinary.steps))
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source),PrefixDice((1,1,1,1,10)))
        try:
            self.assertIn(notice.proof,prepared.state.history)
            self.assertEqual(prepared.executed_actions,result.executed_actions)
        finally:
            prepared.close()

    def test_petty_condition_is_applied_after_casting_at_its_modified_cost(self):
        from tests.integration.test_casting_window_native import PrefixDice
        spell = replace(stone(),effect=PettyEffect.CONDITION,condition=Condition.BLINDED)
        result = run_pc_melee_scenario(battle(improvised_spells=(spell,)),PrefixDice((1,1,1)))
        step = next(step for step in result.steps if type(step.proof) is PcMagicEffectProof)
        self.assertEqual(spell.casting_definition.casting_value,3)
        self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))

    def test_petty_condition_uses_gm_price_and_expires_at_future_caster_turn(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        spell = replace(stone(),effect=PettyEffect.CONDITION,condition=Condition.BLINDED,
            duration=PettyDuration(additional_cv=1,caster_turns=1))
        base = battle(improvised_spells=(spell,))
        actor = replace(base.party[0],pc=replace(base.party[0].pc,reason=4))
        enemy, = base.enemies
        resilience = replace(enemy.definition.resilience,toughness=20)
        enemy = replace(enemy,definition=replace(enemy.definition,resilience=resilience),
            state=replace(enemy.state,current_resilience=resilience))
        source = replace(base,party=(actor,),enemies=(enemy,))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1)))
        casts = [step for step in result.steps if type(step.proof) is PcCastingCommitProof
            and step.proof.casting.ongoing_origin is not None]
        self.assertEqual(spell.casting_definition.casting_value,4)
        first = pc_cast_spell_lifetimes(result.state)[0]
        self.assertEqual(first.future_turn_ends,1)
        self.assertFalse(first.active_effects)
        self.assertEqual(len(casts),1)
        affected = next(step for step in result.steps if type(step.proof) is PcMagicEffectProof)
        self.assertTrue(affected.state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        self.assertFalse(result.state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source),PrefixDice((1,1,1,1)))
        try:
            self.assertEqual(prepared.state.history,result.state.history)
            self.assertEqual(prepared.state.enemies,result.state.enemies)
        finally:
            prepared.close()

    def test_expiring_petty_condition_preserves_a_second_spell_source(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        source = automatic_source(pc_count=2,enemy_count=1,rounds=2)
        party = tuple(replace(member,talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN),
            pc=replace(member.pc,reason=3,willpower=5)) for member in source.party)
        target = source.npc_activation_order[0]
        spells = tuple(replace(stone(),id=f'blind-{index}',actor_id=member.actor_id,target_id=target,
            effect=PettyEffect.CONDITION,condition=Condition.BLINDED,
            duration=PettyDuration(0,caster_turns=index+1)) for index,member in enumerate(party))
        enemy, = source.enemies
        resilience = replace(enemy.definition.resilience,toughness=20)
        enemy = replace(enemy,definition=replace(enemy.definition,resilience=resilience),
            state=replace(enemy.state,current_resilience=resilience))
        source = replace(source,party=party,enemies=(enemy,),facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,improvised_spells=spells))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*6))
        first, second = pc_cast_spell_lifetimes(result.state)
        self.assertFalse(first.active_effects)
        self.assertTrue(second.active_effects)
        self.assertTrue(result.state.enemy(target).state.injury.conditions.has(Condition.BLINDED))
        self.assertEqual(tuple(row.source_id for row in result.state.magic_modifiers),
            (second.active_effects[0].resolution_id,))

    def test_petty_condition_expires_with_a_later_summon_in_the_combat_clock(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_pc_summons import priest_scene
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        scene = priest_scene(toughness=20)
        actor = replace(scene.party[0],talents=(generated_touched_talent('battle_magic'),),faith=None,
            pc=replace(scene.party[0].pc,reason=4,willpower=5),policy=PcMeleePolicy.AUTOMATIC_COMBAT)
        spell = replace(stone(),effect=PettyEffect.CONDITION,condition=Condition.BLINDED,
            duration=PettyDuration(0,caster_turns=2),range=SpellRange.MEDIUM)
        scene = replace(scene,party=(actor,),max_rounds=3,
            battlefield=replace(scene.battlefield,improvised_spells=(spell,)))
        result = run_pc_melee_scenario(scene,PrefixDice((1,1,1,1)))
        lifetime, = pc_cast_spell_lifetimes(result.state)
        earlier, boundary = lifetime.boundaries
        wolf, = result.state.summons
        self.assertNotIn(wolf.source.actor_id,lifetime.origin.activation_order)
        self.assertNotIn(wolf.source.actor_id,earlier.activation_order)
        self.assertEqual(boundary.activation_order,('pc','minion1',wolf.source.actor_id))
        self.assertEqual(boundary.clock.round_number,3)
        self.assertFalse(result.state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))

    def test_unnatural_wind_targets_an_actual_arrival_and_spares_a_monstrosity(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.magic_models import MiscastTableEntryId
        from towr.domain.pc_magic_models import _miscast_tasks_for_state, spell_effect_potency
        from towr.domain.pc_melee_result_models import PcMeleeStep, prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.resolution_models import TargetInjuryPolicy
        scene = reinforcement_source()
        context = scene.battlefield.faith_context
        offer, = context.miracle_offers
        wolf, minion = offer.reinforcements
        resistant = replace(minion.npc,talents=(paid_talent(TalentId.MAGIC_RESISTANCE),))
        offer = replace(offer,reinforcements=(wolf,replace(minion,npc=resistant)))
        original, = make_pc_melee_scenario().enemies
        monster = replace(original,definition=replace(original.definition,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:fixture-monster'),
            wound_limit=5),state=replace(original.state,injury=replace(original.state.injury,wound_limit=5)))
        scene = replace(scene,enemies=(monster,),battlefield=replace(scene.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        state = prepare_pc_melee_state(scene)
        step = PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id))
        entry = MiscastTableEntryId.UNNATURAL_WIND
        before = _miscast_tasks_for_state(state,entry,'attempt','pc')
        after = _miscast_tasks_for_state(step.state,entry,'attempt','pc')
        self.assertEqual(tuple(task.target_id for task in before),('pc',))
        self.assertEqual(tuple(task.target_id for task in after),('pc',
            *(row.source.actor_id for row in step.state.reinforcements)))
        first, second = step.state.reinforcements
        self.assertEqual(spell_effect_potency(step.state,first.source.actor_id,stone().casting_definition,1),1)
        self.assertEqual(spell_effect_potency(step.state,second.source.actor_id,stone().casting_definition,1),0)

    def test_dispeller_ends_a_confirmed_petty_spell_using_its_actual_cv(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
        source = automatic_source(pc_count=2,enemy_count=1,rounds=2)
        victim, dispeller = source.party
        from towr.domain.pc_magic_source_models import PcWizardProfile
        acquisition = paid_talent(TalentId.WIZARD).acquisitions[0]
        wizard = replace(paid_talent(TalentId.WIZARD),acquisitions=(acquisition,)*4)
        dispeller = replace(dispeller,talents=(wizard,free_talent(TalentId.DISPELLER)),
            wizard=PcWizardProfile('human',4,('elementalism',),(),False),
            pc=replace(dispeller.pc,reason=7,willpower=8,melee=1,weapon_skill=1))
        victim = replace(victim,pc=replace(victim.pc,melee=1,weapon_skill=1))
        target = victim.actor_id

        from towr.domain.armour_models import ArmourLoadout
        from towr.domain.generated_npc_models import GeneratedNpc
        npc = GeneratedNpc(1,1,6,1,3,3,(),ArmourLoadout(),defence=3,brawn=2,
            reason=3,willpower=5,talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN)).participant(source.npc_activation_order[0])
        spell = replace(stone(),actor_id=npc.state.actor_id,target_id=target,effect=PettyEffect.CONDITION,
            condition=Condition.BLINDED,duration=PettyDuration(0,accessible_actor_ids=(dispeller.actor_id,)))
        source = replace(source,party=(victim,dispeller),enemies=(npc,),
            facts=replace(source.facts,can_leave_zone=True,daylight_confirmed=True),
            battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,PrefixDice((10,)*6+(1,)*3+(10,)*10+(1,)*10))
        step = next(step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertEqual(step.proof.result.progress.required_successes,3)
        self.assertTrue(step.proof.result.ended)
        self.assertTrue(step.source.participant(target).injury.conditions.has(Condition.BLINDED))
        self.assertFalse(step.state.participant(target).injury.conditions.has(Condition.BLINDED))

    def test_dispelling_a_standing_hazard_preserves_its_completed_harm(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.armour_models import ArmourLoadout
        from towr.domain.generated_npc_models import GeneratedNpc
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_magic_source_models import PcWizardProfile
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
        source = automatic_source(pc_count=2,enemy_count=1,rounds=2)
        victim, dispeller = source.party
        wizard = paid_talent(TalentId.WIZARD)
        wizard = replace(wizard,acquisitions=wizard.acquisitions*4)
        dispeller = replace(dispeller,talents=(wizard,free_talent(TalentId.DISPELLER)),
            wizard=PcWizardProfile('human',4,('elementalism',),(),False),
            pc=replace(dispeller.pc,reason=7,willpower=8,melee=1,weapon_skill=1))
        victim = replace(victim,pc=replace(victim.pc,melee=1,weapon_skill=1))
        npc = GeneratedNpc(1,1,6,1,3,3,(),ArmourLoadout(),defence=3,brawn=2,
            reason=4,willpower=5,talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN)).participant(source.npc_activation_order[0])
        hazard = PettyHazard(Skill.ATHLETICS,1,True,(),(PettyHazardTrigger.APPEARANCE,PettyHazardTrigger.TURN_END),
            NpcDefeatDisposition.KNOCKED_OUT)
        spell = replace(stone(),actor_id=npc.state.actor_id,target_id=victim.actor_id,effect=PettyEffect.HAZARD,
            hazard=hazard,duration=PettyDuration(0,accessible_actor_ids=(dispeller.actor_id,)))
        source = replace(source,party=(victim,dispeller),enemies=(npc,),
            facts=replace(source.facts,can_leave_zone=True,daylight_confirmed=True),
            battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,PrefixDice((10,)*6+(1,)*4+(10,)*13+(1,)+(1,)*24))
        step = next(step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(step.proof.result.ended)
        before = step.source.participant(victim.actor_id).injury.wounds
        self.assertTrue(before)
        self.assertEqual(step.state.participant(victim.actor_id).injury.wounds,before)
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        self.assertFalse(any(type(tail.proof) is PcPettyHazardExposure for tail in result.steps[result.steps.index(step)+1:]))

    def test_petty_hazard_uses_real_avoidance_and_defeat_receipts(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        spell = replace(stone(),effect=PettyEffect.HAZARD,hazard=PettyHazard(Skill.ATHLETICS,2,True))
        base = battle()
        actor = replace(base.party[0],pc=replace(base.party[0].pc,reason=4))
        enemy, = base.enemies
        from towr.domain.test_models import InlineProfile
        protection = replace(enemy.definition.protection[0],skill=Skill.ATHLETICS,test_profile=InlineProfile(3,4))
        enemy = replace(enemy,definition=replace(enemy.definition,protection=(protection,)))
        source = replace(base,party=(actor,),enemies=(enemy,),
            battlefield=replace(base.battlefield,improvised_spells=(spell,)))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        for value in (1,10):
            with self.subTest(value=value):
                result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1)+(value,)*3))
                phases = [step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof]
                self.assertEqual(spell.casting_definition.casting_value,4)
                self.assertIs(phases[0].task.kind,PcMagicTaskKind.SPELL_HAZARD)
                wounds = [proof for proof in phases if proof.task.kind is PcMagicTaskKind.SPELL_HAZARD_WOUND]
                if value == 10:
                    self.assertEqual(wounds[0].task.value,2)
                    self.assertTrue(wounds[0].result.state.defeated)
                    self.assertEqual(wounds[0].decision.attacker_id,'pc')
                else:
                    self.assertEqual(wounds,[])

    def test_petty_hazard_appearance_and_end_use_distinct_actual_exposures(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.pc_melee_result_models import PcMeleeStep, PcTurnEndProof
        from towr.domain.test_models import InlineProfile
        hazard = PettyHazard(Skill.ATHLETICS,1,False,(Condition.BLINDED,),
            (PettyHazardTrigger.APPEARANCE,PettyHazardTrigger.TURN_END))
        spell = replace(stone(),effect=PettyEffect.HAZARD,hazard=hazard,duration=PettyDuration(0,caster_turns=1))
        base = battle()
        actor = replace(base.party[0],pc=replace(base.party[0].pc,reason=4))
        enemy, = base.enemies
        protection = replace(enemy.definition.protection[0],skill=Skill.ATHLETICS,test_profile=InlineProfile(3,4))
        resilience = replace(enemy.definition.resilience,toughness=20)
        enemy = replace(enemy,definition=replace(enemy.definition,protection=(protection,),resilience=resilience),
            state=replace(enemy.state,current_resilience=resilience))
        source = replace(base,party=(actor,),enemies=(enemy,),
            battlefield=replace(base.battlefield,improvised_spells=(spell,)))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1)))
        exposure_steps = [step for step in result.steps if type(step.proof) is PcPettyHazardExposure]
        starts = [step.proof for step in exposure_steps]
        self.assertEqual(tuple(row.task.target_id for row in starts),('pc','minion1','pc'))
        self.assertTrue(all(':turn-end:' in row.id for row in starts))
        phases = [step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.SPELL_HAZARD]
        self.assertEqual(tuple(row.task.target_id for row in phases[:2]),('pc','minion1'))
        self.assertEqual(phases[0].task.hazard_cast_id,starts[0].cast_id)
        self.assertEqual(tuple(row.task.id for row in phases[2:]),tuple(row.id for row in starts))
        end = next(step for step in result.steps if type(step.proof) is PcTurnEndProof)
        with self.assertRaisesRegex(ValueError,'settle the actual magical Hazard'):
            PcMeleeStep(exposure_steps[0].source,end.proof)
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source),PrefixDice((1,1,1,1)))
        try:
            self.assertEqual(prepared.state.history,result.state.history)
        finally:
            prepared.close()

    def test_petty_hazard_avoidance_preserves_actual_fate_spend_in_replay(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_melee_models import PcFatePolicy, PcGloriousPolicy
        from towr.domain.test_models import InlineProfile

        hazard = PettyHazard(Skill.ATHLETICS,1,False,(Condition.BLINDED,),
            (PettyHazardTrigger.APPEARANCE,))
        spell = replace(stone(),effect=PettyEffect.HAZARD,hazard=hazard,duration=PettyDuration(0))
        base = battle()
        actor = replace(base.party[0],pc=replace(base.party[0].pc,reason=4),
            fate_policy=PcFatePolicy.CONFIGURED,glorious_policy=PcGloriousPolicy((Skill.ATHLETICS,),0,0))
        enemy, = base.enemies
        protection = replace(enemy.definition.protection[0],skill=Skill.ATHLETICS,test_profile=InlineProfile(3,4))
        enemy = replace(enemy,definition=replace(enemy.definition,protection=(protection,)))
        source = replace(base,party=(actor,),enemies=(enemy,),max_rounds=1,
            battlefield=replace(base.battlefield,improvised_spells=(spell,)))
        draws = (1,)*4 + (10,)*actor.pc.agility + (1,)*actor.pc.agility

        result = run_pc_melee_scenario(source,PrefixDice(draws))
        avoidance = next(step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.SPELL_HAZARD and step.proof.task.target_id == actor.actor_id)
        spend = avoidance.proof.glorious
        self.assertEqual(spend.previous_state,actor.fate)
        self.assertTrue(avoidance.proof.result.succeeded)
        self.assertFalse(avoidance.state.participant(actor.actor_id).injury.conditions.has(Condition.BLINDED))
        self.assertEqual(result.state.participant(actor.actor_id).fate.spends,spend.state.spends)
        self.assertEqual(len(spend.state.spends),1)
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source),PrefixDice(draws))
        try:
            self.assertEqual(prepared.state.history,result.state.history)
        finally:
            prepared.close()

    def test_petty_hazard_entry_uses_actual_completed_movement(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.test_models import InlineProfile
        hazard = PettyHazard(Skill.ATHLETICS,1,False,(Condition.BLINDED,), (PettyHazardTrigger.ENTRY,))
        spell = replace(stone(),effect=PettyEffect.HAZARD,hazard=hazard,range=SpellRange.MEDIUM,
            duration=PettyDuration(0))
        base = make_pc_melee_scenario(enemy_count=2)
        actor = replace(battle().party[0],pc=replace(battle().party[0].pc,reason=5),
            target_priority=base.party[0].target_priority,defeat_decisions=base.party[0].defeat_decisions)
        enemy, = base.enemies[:1]
        protection = replace(enemy.definition.protection[0],skill=Skill.ATHLETICS,test_profile=InlineProfile(3,4))
        enemy = replace(enemy,definition=replace(enemy.definition,protection=(protection,)))
        spell = replace(spell,target_id=actor.actor_id,range=SpellRange.CLOSE)
        other = replace(base.enemies[1],definition=enemy.definition)
        source = replace(base,party=(actor,),enemies=(enemy,other),
            facts=replace(base.facts,all_opponents_close=False,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(Range.MEDIUM,Range.LONG,improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*5+(10,)*7))
        cast = next(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertIsNone(cast.state.magic_pending)
        started = next(step for step in result.steps if type(step.proof) is PcPettyHazardExposure)
        self.assertIn(':entry:',started.proof.id)
        hit = next(step for step in result.steps if type(step.proof) is PcMagicEffectProof)
        self.assertEqual(hit.proof.result.trace.initial_values,(10,10,10))
        attack = next(step for step in result.steps if type(step.proof) is PcAttackProof)
        self.assertLess(result.steps.index(hit),result.steps.index(attack))

    def test_petty_area_pays_for_extra_zone_and_uses_the_declared_sides(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import automatic_source
        source = automatic_source(pc_count=2,enemy_count=2,rounds=1)
        first, ally = source.party
        actor = replace(first,pc=replace(first.pc,reason=6,willpower=5),
            talents=(generated_touched_talent('battle_magic'),),talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN))
        target = source.npc_activation_order[0]
        for selected, expected in ((None,(actor.actor_id,ally.actor_id,*source.npc_activation_order)),
                (PettyAreaTargets.ENEMIES,source.npc_activation_order),
                (PettyAreaTargets.ALLIES,(actor.actor_id,ally.actor_id))):
            with self.subTest(selected=selected):
                spell = replace(stone(),actor_id=actor.actor_id,target_id=target,extra_zones=(1,),
                    effect=PettyEffect.CONDITION,condition=Condition.BLINDED,area_targets=selected)
                scenario = replace(source,party=(actor,ally),facts=replace(source.facts,can_leave_zone=True),
                    battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,improvised_spells=(spell,)))
                scenario = parse_pc_melee_simulation_request(json.dumps(native(scenario))).request.scenario
                result = run_pc_melee_scenario(scenario,PrefixDice((1,)*6))
                cast = next(step.proof.casting for step in result.steps if type(step.proof) is PcCastingCommitProof)
                self.assertIsNone(cast.intent)
                self.assertEqual(cast.spell_id,spell)
                self.assertEqual(tuple(target.target_id for target in cast.targets.targets),expected)
                self.assertEqual(spell.casting_definition.casting_value,6)
                self.assertEqual(tuple(effect.target_id for effect in cast.targets.follow_ups),expected)
                self.assertTrue(cast.targets.selected_target_id.endswith(':zone:0'))
                effects = tuple(step.proof.task.target_id for step in result.steps if type(step.proof) is PcMagicEffectProof)
                self.assertEqual(effects,expected)

    def test_petty_json_rejects_a_side_filter_without_a_harmful_area(self):
        from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError

        document = native(battle(improvised_spells=(stone(),)))
        spell = document['scenario']['battlefield']['improvised_spells'][0]
        spell['area_targets'] = 'enemies'
        with self.assertRaises(PcMeleeSimulationInputError):
            parse_pc_melee_simulation_request(json.dumps(document))
        spell['extra_zones'] = [1]
        spell['effect'] = 'narrative'
        with self.assertRaises(PcMeleeSimulationInputError):
            parse_pc_melee_simulation_request(json.dumps(document))

    def test_petty_area_damage_uses_the_same_approved_defeat_for_allied_and_enemy_npcs(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.turn_models import CombatSide

        base = battle()
        member = replace(base.party[0],pc=replace(base.party[0].pc,reason=6,willpower=8,toughness=20,
            weapon_skill=1,melee=1))
        ally = npc().participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        defeat = NpcDefeatDisposition.KNOCKED_OUT
        spell = replace(stone(),extra_zones=(1,),profile_defeat_disposition=defeat)
        source = replace(base,party=(member,),npc_allies=(ally,),player_side_activation_order=('pc','ally'),
            enemy_target_priority=('pc','ally'),npc_defeat_decisions=(
                MinionDefeatDecision('ally','minion1',defeat,True),MinionDefeatDecision('minion1','ally',defeat,True)),
            max_rounds=1,battlefield=replace(base.battlefield,improvised_spells=(spell,)))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        result = run_pc_melee_scenario(source,PrefixDice((1,)*6))
        effects = {step.proof.task.target_id:step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof}
        for actor in ('ally','minion1'):
            self.assertTrue(effects[actor].result.state.defeated)
            self.assertIs(effects[actor].gm_disposition,defeat)
            self.assertIsNone(effects[actor].decision)

    def test_only_active_entry_hazard_affects_later_reinforcements_on_an_allowed_side(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.pc_miracle_models import PcMiracleProof

        source = reinforcement_source()
        priest, = source.party
        mage = replace(priest,actor_id='mage',fate=replace(priest.fate,actor_id='mage'),faith=None,
            talents=(generated_touched_talent('battle_magic'),),
            pc=replace(priest.pc,id='mage',reason=8,willpower=8,weapon_skill=1,melee=1),
            defeat_decisions=tuple(replace(decision,attacker_id='mage') for decision in priest.defeat_decisions))
        context = source.battlefield.faith_context
        offer, = context.miracle_offers
        wolf, minion = offer.reinforcements
        resistant = replace(minion.npc,talents=(paid_talent(TalentId.MAGIC_RESISTANCE),))
        offer = replace(offer,reinforcements=(wolf,replace(minion,npc=resistant)))
        field = replace(source.battlefield,faith_context=replace(context,miracle_offers=(offer,)))
        source = replace(source,party=(mage,priest),pc_activation_order=('mage','pc'),
            enemy_target_priority=('mage','pc'),max_rounds=1,battlefield=field)
        hazard = PettyHazard(Skill.ATHLETICS,1,False,(Condition.BLINDED,),(PettyHazardTrigger.ENTRY,))
        base = replace(stone(),actor_id='mage',target_id='pc',range=SpellRange.MEDIUM,
            effect=PettyEffect.CONDITION,condition=Condition.BLINDED,extra_zones=(1,))
        spells = (base,
            replace(base,effect=PettyEffect.HAZARD,condition=None,hazard=hazard,duration=PettyDuration(0)),
            replace(base,effect=PettyEffect.HAZARD,condition=None,hazard=hazard,duration=PettyDuration(0),
                area_targets=PettyAreaTargets.ENEMIES))
        for spell in spells:
            with self.subTest(effect=spell.effect,targets=spell.area_targets):
                scene = replace(source,battlefield=replace(field,improvised_spells=(spell,)))
                result = run_pc_melee_scenario(scene,PrefixDice((1,)*8))
                proofs = tuple(step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof
                    for step in result.steps)
                cast = next(proof for proof in proofs if type(proof) is PcCastingCommitProof)
                miracle = next(step for step in result.steps if type(step.proof) is PcMiracleProof)
                self.assertLess(proofs.index(cast),proofs.index(miracle.proof))
                arrived = tuple(row.actor_id for row in miracle.proof.reinforcements)
                self.assertTrue(arrived)
                self.assertTrue(set(arrived).isdisjoint(target.target_id for target in cast.casting.targets.targets))
                entries = tuple(proof for proof in proofs
                    if type(proof) is PcPettyHazardExposure and proof.task.target_id in arrived)
                expected = arrived if spell.standing_hazard and spell.area_targets is None else ()
                self.assertEqual(tuple(proof.task.target_id for proof in entries),expected)
                if entries:
                    self.assertIs(proofs[proofs.index(entries[0]) - 1],miracle.proof)
                    effects = tuple(proof for proof in proofs if type(proof) is PcMagicEffectProof)
                    for entry in entries:
                        avoidance = next(proof for proof in effects if proof.task == entry.task)
                        self.assertFalse(avoidance.result.succeeded)
                        self.assertTrue(any(proof.task.target_id == entry.task.target_id
                            and proof.task.applied_condition is Condition.BLINDED for proof in effects))

    def test_dynamic_search_replay_preserves_petty_magic_in_process(self):
        from towr.simulation.pc_melee_process import PcMeleeProcessSession
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        raw = request('sword')
        member = raw['party'][0]
        member['talents'] = [{'id':'touched_by_the_winds','acquisitions':[
            {'phase':'creation','funding':'free','choice':{'lore_id':'battle_magic'}}]}]
        member['characteristics']['reason'] = 8
        member['skills']['willpower'] = 8
        raw['npc_count'] = {'minimum':1,'maximum':1}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['scene']['range'] = 'close'
        raw['scene']['improvised_spells'] = [{'id':'stone','actor_id':member['actor_id'],
            'target_id':'generated-npc:1','gm_confirmation_id':'gm','lore_id':'battle_magic',
            'tier':'petty','effect':'condition','condition':'blinded','description':'Dust in the eyes',
            'range':'close','arcane_paraphernalia':True,
            'extra_zones':[1],'area_targets':'enemies'}]
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        result = report['validations'][0]
        self.assertGreater(result['magic_counts'][0]['casting_actions'],0)
        replay = parse_pc_melee_simulation_request(json.dumps(result['replay']))
        self.assertEqual(replay.request.scenario.battlefield.improvised_spells[0].id,'stone')
        self.assertIs(replay.request.scenario.battlefield.improvised_spells[0].area_targets,PettyAreaTargets.ENEMIES)
        sequential = run_pc_melee_simulation(replay.request)
        with PcMeleeProcessSession(workers=2,batch_size=1) as session:
            self.assertEqual(sequential,session.run(replay.request))

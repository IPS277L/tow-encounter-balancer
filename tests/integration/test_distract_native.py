"""Distract pays for real opposing Tests in the native combat journal."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.distraction_models import DistractOpportunity
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.pc_distraction_models import PcDistractProof, active_distract_source
from towr.domain.pc_melee_result_models import PcMeleeStep, initial_pc_melee_state, pc_melee_proof_event
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import _run_pc_melee_loop, complete_pc_melee_step


class Twos:
    def randint(self, low, high):
        return 2


def distract_battle():
    source = automatic_source(pc_count=1, enemy_count=1, rounds=1)
    member = source.party[0]
    member = replace(member, pc=replace(member.pc, fellowship=5, charm=5))
    enemy = replace(npc(), reason=2, willpower=1).participant('minion1')
    scene = PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG, distract_opportunities=(
        DistractOpportunity('shout', 'pc1', 'minion1', Skill.CHARM, 1),
    ))
    return replace(source, party=(member,), enemies=(enemy,), battlefield=scene,
        facts=replace(source.facts, can_leave_zone=True))


def first_step(source, kind, *, rng=None, before=None, matches=lambda event: True):
    class Reached(Exception):
        pass

    steps = []

    def consume(state, proof):
        step = complete_pc_melee_step(state, proof)
        if type(event := pc_melee_proof_event(proof)) is kind and matches(event):
            steps.append(step)
            raise Reached
        return step.state

    try:
        _run_pc_melee_loop(initial_pc_melee_state(source) if before is None else before,
            Twos() if rng is None else rng, consume,
            lambda state, outcome, aftermath: None)
    except Reached:
        return steps[0]
    raise AssertionError(f'No {kind.__name__} in the native encounter')


class DistractNativeTests(TestCase):
    def test_paid_distract_applies_the_condition_to_the_actual_target(self):
        step = first_step(distract_battle(), PcDistractProof)
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(step.state.round_state.active_turn.action_slots[-1].closed)
        self.assertTrue(pc_actor_injury(step.state, 'minion1').conditions.has(Condition.DISTRACTED))
        self.assertEqual(active_distract_source(step.state, 'minion1'), proof)
        self.assertIs(proof.resistance_skill, Skill.WILLPOWER)

    def test_attack_against_distraction_owner_uses_actual_charm_and_confirmed_beast(self):
        from tests.support.talent_sources import free_talent
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.talent_catalog import TalentId
        from towr.domain.test_models import TestQuality
        original = distract_battle()
        member = replace(original.party[0], talents=(free_talent(TalentId.SNAKE_CHARMER),))
        for beast in (False, True):
            with self.subTest(beast=beast):
                scene = replace(original.battlefield, beasts_and_monsters=('minion1',) if beast else ())
                step = first_step(replace(original, party=(member,), battlefield=scene), PcAttackProof)
                attack = pc_melee_proof_event(step.proof)
                self.assertEqual(attack.request.actor_id, 'minion1')
                self.assertIs(attack.protection.source_request.selected_skill, Skill.CHARM)
                self.assertEqual(attack.protection.attack.defender_test.profile,
                    member.pc.charm_profile)
                qualities = tuple(row.quality for row in attack.protection.attack.defender_test.quality_modifiers)
                self.assertEqual(qualities, (TestQuality.GLORIOUS,) if beast else ())

    def test_paid_recover_can_remove_distraction_without_standard_benefits(self):
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_distraction_models import PcDistractRecovery
        source = distract_battle()
        enemy = replace(npc(), reason=2, willpower=3).participant('minion1')
        source = replace(source, enemies=(enemy,),
            facts=replace(source.facts, all_opponents_close=False),
            battlefield=replace(source.battlefield, initial_range=RangedWeaponRange.MEDIUM))
        step = first_step(source, PcDistractRecovery,
            rng=ScriptedD10((2,2,2,2,2,8,8,2)))
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.result.resolution.removed)
        self.assertIsNone(active_distract_source(step.state,'minion1'))

    def test_taunter_grim_targets_only_the_attack_against_someone_else(self):
        from tests.support.talent_sources import free_talent
        from towr.domain.distraction_models import TAUNTER_RULE_ID
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.talent_catalog import TalentId
        from towr.domain.test_models import TestQuality
        original = distract_battle()
        two = automatic_source(pc_count=2, enemy_count=1, rounds=1)
        owner = replace(original.party[0], pc=replace(original.party[0].pc,reason=2,willpower=1),
            talents=(free_talent(TalentId.TAUNTER),))
        second = replace(two.party[1], pc=replace(two.party[1].pc, fellowship=5, charm=5, reason=2, willpower=1))
        scene = replace(original.battlefield, distract_opportunities=(
            *original.battlefield.distract_opportunities,
            DistractOpportunity('second-shout','pc2','pc1',Skill.CHARM,1)))
        for target in ('pc1','pc2'):
            with self.subTest(target=target):
                priority = (target, 'pc2' if target == 'pc1' else 'pc1')
                source = replace(two, party=(owner, second), enemies=original.enemies, battlefield=scene,
                    facts=original.facts, enemy_target_priority=priority)
                step = first_step(source, PcAttackProof)
                attack = pc_melee_proof_event(step.proof).request
                self.assertEqual(attack.target_id,target)
                test = attack.kernel_request.attack.attacker_test
                quality = tuple(row.quality for row in test.quality_modifiers if row.rule_id == TAUNTER_RULE_ID)
                self.assertEqual(quality, (TestQuality.GRIM,) if target != 'pc1' else ())
                self.assertEqual(sum(row.amount for row in test.dice_modifiers
                    if row.rule_id == 'RULE-HEALTH-008:distracted'), -1 if target != 'pc1' else 0)

    def test_book_classification_and_resistance_require_the_canonical_card(self):
        from towr.domain.pc_book_npc_test_sources import book_beast_distract_profile, book_beast_or_monster
        from towr.domain.pc_npc_catalog import PcBookNpcProfile, create_pc_book_npc
        from towr.domain.test_models import TestProfile
        horse = create_pc_book_npc(PcBookNpcProfile.HORSE, 'minion1').definition
        self.assertTrue(book_beast_or_monster(horse))
        self.assertEqual(book_beast_distract_profile(horse,Skill.WILLPOWER),TestProfile(2,3))
        self.assertFalse(book_beast_or_monster(npc().participant('minion1').definition))
        with self.assertRaises(ValueError):
            book_beast_or_monster(replace(horse, resilience=replace(horse.resilience,toughness=9)))

    def test_both_json_families_and_process_run_a_generated_talent_owner(self):
        import json
        from random import Random
        from tests.support.magic_weapon_fixtures import native, request
        from towr.adapters.dynamic_encounter_json import (
            encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
        )
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.talent_catalog import TalentId
        from towr.simulation.pc_melee_process import PcMeleeProcessSession
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        raw = request('dragon_bow')
        raw.update(max_rounds=1,npc_count={'minimum':1,'maximum':1})
        raw['targets']['started_rounds']['numerator'] = 1
        raw['party'][0]['characteristics'].update(reason=2)
        raw['party'][0]['skills'].update(willpower=1)
        raw['scene'].update(range='close',ambush='opposition',beasts_and_monsters=['pc'],
            distract_opportunities=[dict(id='warn',actor_id='generated-npc:1',target_id='pc',skill='charm',round_number=1)])
        raw['search_space'].update(weapon=['staff'],allowed_talents=['snake_charmer','taunter'],
            fellowship=[5],charm=[5])
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = result['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['distract_opportunities'],
            raw['scene']['distract_opportunities'])
        rng = Random(42)
        opponent = next(row for row in (command.request.sample_npc(rng) for _ in range(24))
            if any(t.id is TalentId.SNAKE_CHARMER for t in row.talents))
        self.assertEqual(opponent.charm_profile.characteristic, 5)
        scenario = command.request.scenario((opponent,), 'distract:generated')
        trial = parse_pc_melee_simulation_request(json.dumps(native(scenario))).request
        proof = pc_melee_proof_event(first_step(trial.scenario,PcDistractProof).proof)
        self.assertEqual(proof.actor_id,'generated-npc:1')
        self.assertIsNone(proof.glorious)
        self.assertIsNone(proof.decline)
        sequential = run_pc_melee_simulation(trial)
        with PcMeleeProcessSession(workers=2,batch_size=1) as session:
            process = session.run(trial)
        self.assertEqual(process,sequential)

    def test_second_distraction_replaces_first_and_forged_skill_fails_cold(self):
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_melee_result_models import PcMeleeStep
        one = distract_battle()
        two = automatic_source(pc_count=2, enemy_count=1, rounds=1)
        second = replace(two.party[1],pc=replace(two.party[1].pc,initiative=5,dexterity=5))
        scene = replace(one.battlefield,distract_opportunities=(
            *one.battlefield.distract_opportunities,
            DistractOpportunity('feint','pc2','minion1',Skill.DEXTERITY,1)))
        source = replace(two,party=(one.party[0],second),enemies=one.enemies,battlefield=scene,facts=one.facts)
        rng = ScriptedD10((2,)*13)
        step = first_step(source,PcDistractProof,rng=rng,matches=lambda event: event.actor_id == 'pc2')
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        active = active_distract_source(step.state,'minion1')
        self.assertEqual(active,proof)
        self.assertIs(active.offer.skill,Skill.DEXTERITY)
        self.assertEqual(PcMeleeStep(step.source,proof).state,step.state)
        with self.assertRaisesRegex(ValueError,'actual unused scene opportunity'):
            PcMeleeStep(step.source,replace(proof,offer=replace(proof.offer,skill=Skill.CHARM)))

    def test_morr_protected_actor_keeps_real_distraction_and_its_receipt(self):
        from tests.integration.test_pc_morr_combat import finish_turn, paid_patient, patient_scene
        from towr.domain.faith_morr_distraction_models import MorrDistraction
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from tests.support.pc_melee_scripted import ScriptedD10
        source = patient_scene(enemy_count=1)
        enemy = replace(npc(),fellowship=5,charm=5).participant('minion1')
        patient = source.party[1]
        patient = replace(patient,pc=replace(patient.pc,reason=2,willpower=1))
        spec = replace(source.battlefield,distract_opportunities=(
            DistractOpportunity('at-the-ward','minion1','patient',Skill.CHARM,1),))
        source = replace(source,party=(source.party[0],patient),enemies=(enemy,),battlefield=spec)
        before = finish_turn(paid_patient(source))
        before = first_step(source,PcDistractProof,before=before,rng=ScriptedD10((2,)*60))
        self.assertIs(type(before.proof),PcFaithCombatProof)
        ledger = next(row for row in before.state.morr_protections if row.target_id == 'patient')
        self.assertIs(type(ledger.entries[-1]),MorrDistraction)
        self.assertEqual(ledger.state,before.state.participant('patient').injury)
        self.assertTrue(ledger.state.conditions.has(Condition.DISTRACTED))

    def test_typed_reinforcement_is_only_a_target_after_actual_paid_arrival(self):
        import json
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.support.magic_weapon_fixtures import native
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_distraction_talent_models import beast_or_monster
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.faith_miracle_patient_models import MiraclePatientKind, MiraclePatientSource
        from towr.domain.pc_distraction_models import selected_pc_distract
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_melee_result_models import PcMeleeStep, prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        original = reinforcement_source()
        context = original.battlefield.faith_context
        offer = context.miracle_offers[0]
        book, authored = offer.reinforcements
        authored = replace(authored,npc=replace(authored.npc,reason=2,willpower=1),beast_or_monster=True)
        context = replace(context,miracle_offers=(replace(offer,reinforcements=(book,authored)),))
        member = original.party[0]
        member = replace(member,pc=replace(member.pc,fellowship=5,charm=5),policy=PcMeleePolicy.AUTOMATIC_COMBAT)
        target = MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT, True,
            owner_id='pc',offer_id='gm:reinforcements',reinforcement_id='ally')
        spec = replace(original.battlefield,faith_context=context,distract_opportunities=(
            DistractOpportunity('after-arrival','pc',None,Skill.CHARM,2,target_source=target),))
        source = replace(original,party=(member,),battlefield=spec)
        parsed = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        self.assertEqual(parsed.battlefield,source.battlefield)
        self.assertIsNone(selected_pc_distract(tactical_snapshot(source,actor='pc')))
        before = prepare_pc_melee_state(source)
        paid = PcMeleeStep(before,build_pc_miracle(before,'pc','gm:reinforcements')).state
        from tests.support.pc_melee_scripted import ScriptedD10
        rolls = ScriptedD10((10,)*7+(2,)*60)
        step = first_step(source,PcDistractProof,before=paid,rng=rolls)
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.offer.target_id,next(row.source.actor_id for row in paid.reinforcements
            if row.source.arrival.spec.id == 'ally'))
        self.assertTrue(beast_or_monster(step.state,proof.offer.target_id))
        self.assertIsNone(proof.offer.target_source)

    def test_selects_allied_npc_body_and_rejects_missing_profile_before_rng(self):
        from towr.domain.turn_models import CombatSide
        source = distract_battle()
        ally = replace(npc(),fellowship=5,charm=5).participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        spec = replace(source.battlefield,distract_opportunities=(
            DistractOpportunity('ally-shout','ally','minion1',Skill.CHARM,1),))
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        source = replace(source,npc_allies=(ally,),battlefield=spec,enemy_target_priority=('pc1','ally'),
            npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True)))
        from tests.support.pc_melee_scripted import ScriptedD10
        rolls = ScriptedD10((10,)*7+(2,)*40)
        step = first_step(source,PcDistractProof,rng=rolls)
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'ally')
        self.assertIsNone(proof.glorious)
        with self.assertRaisesRegex(ValueError,'Willpower'):
            incomplete = npc().participant('minion1')
            initial_pc_melee_state(replace(source,enemies=(incomplete,)))

    def test_hatred_returns_after_actual_willpower_removes_temporary_focus(self):
        from tests.integration.test_hatred_native import HATRED, MEMBERSHIP
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_distraction_models import PcDistractRecovery
        from towr.domain.pc_hatred_models import PcHatredProof
        source = automatic_source(pc_count=2,enemy_count=1,rounds=1)
        first, second = source.party
        first = replace(first,pc=replace(first.pc,fellowship=5,charm=5,reason=2,willpower=1))
        second = replace(second,pc=replace(second.pc,fellowship=5,charm=5),groups=MEMBERSHIP)
        enemy = replace(npc(),reason=2,willpower=3,talents=HATRED).participant('minion1')
        scene = PcBattlefieldSpec(RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG,
            distract_opportunities=(DistractOpportunity('distract','pc1','minion1',Skill.CHARM,1),
                DistractOpportunity('stay','pc2','pc1',Skill.CHARM,1)))
        source = replace(source,party=(first,second),enemies=(enemy,),battlefield=scene,
            facts=replace(source.facts,can_leave_zone=True,all_opponents_close=False))
        first_rolls = ScriptedD10((2,)*5+(8,))
        distracted = first_step(source,PcDistractProof,rng=first_rolls)
        first_rolls.assert_exhausted()
        later_rolls = ScriptedD10((2,)*25)
        refreshed = first_step(source,PcHatredProof,before=distracted.state,rng=later_rolls,
            matches=lambda proof: any(row.actor_id == 'minion1' and row.owns_condition for row in proof.rows))
        self.assertTrue(any(type(pc_melee_proof_event(event)) is PcDistractRecovery
            for event in refreshed.state.history))
        self.assertIsNone(active_distract_source(refreshed.state,'minion1'))
        self.assertTrue(pc_actor_injury(refreshed.state,'minion1').conditions.has(Condition.DISTRACTED))

    def test_defender_immunity_prevents_owner_link(self):
        from tests.support.talent_sources import free_talent
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.oath_context_models import OathBattleContext
        from towr.domain.talent_catalog import TalentId
        source = distract_battle()
        member = source.party[0]
        member = replace(member,talents=(free_talent(TalentId.QUESTING_VOW),),
            pc=replace(member.pc,reason=2,willpower=1),oath_context=OathBattleContext('gm:vow',True))
        enemy = replace(npc(),fellowship=5,charm=5).participant('minion1')
        scene = replace(source.battlefield,
            distract_opportunities=(DistractOpportunity('resist','minion1','pc1',Skill.CHARM,1),))
        from towr.domain.turn_models import CombatSide
        scene = replace(scene,ambushing_side=CombatSide.OPPOSITION)
        step = first_step(replace(source,party=(member,),enemies=(enemy,),battlefield=scene,
            facts=replace(source.facts,no_ambush=False)),PcAttackProof)
        self.assertIsNone(active_distract_source(step.state,'pc1'))
        self.assertFalse(pc_actor_injury(step.state,'pc1').conditions.has(Condition.DISTRACTED))

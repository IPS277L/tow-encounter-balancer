"""A disclosed true nature retains one actual disguised combat profile."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_changeling_models import (ChangelingDisguise,ChangelingObservation,
    ChangelingObservationProof,changeling_recognized,CHANGELING_RULE_ID)
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.test_models import TestQuality


def battle(*,prepared=False):
    source=magic_battle('staff')
    observer=source.party[0]
    observer=replace(observer,pc=replace(observer.pc,initiative=4,awareness=4))
    actor=source.enemy_activation_order[0]
    disguise=ChangelingDisguise(actor,'gm:wildwood-spirit','human-footpad',(
        ChangelingObservation(observer.actor_id,1,prepared),))
    return replace(source,party=(observer,),battlefield=replace(source.battlefield,changelings=(disguise,)))


def special_disguise_request():
    from tests.integration.test_dynamic_npc_special_sources import document
    raw = document()
    raw['max_rounds'] = 3
    raw['party'][0]['characteristics']['toughness'] = 20
    raw['targets']['started_rounds'] = dict(numerator=3, denominator=1)
    raw['search_space'].update(
        weapon=['sword'], weapon_count=[1], abilities=[['drained_on_hit']],
        weapon_skill=[5], melee=[5], brawn=[3],
        injury_policy=['brute'], wound_limit=[3], toughness=[20],
        allowed_support_sources=[
            dict(gm_confirmation_id='gm:rage', blood_rage=True, child_of_the_forest=True, beastman=True),
            dict(gm_confirmation_id='gm:independent', blood_rage=True, whistleblower=True)],
        allowed_brute_wound_sources=[
            dict(gm_confirmation_id='gm:bands', speed='fast', wounded_speed='normal',
                must_choose_wound_at_zero=True, glorious_next_attack=True),
            dict(gm_confirmation_id='gm:troll', regeneration='troll')])
    raw['scene']['changelings'] = [dict(actor_id='generated-npc:1', gm_confirmation_id='gm:spirit',
        humanoid_identity_id='bestigor', murder_aspect_round=1, disguise_round=2)]
    return raw


def talent_disguise_request(talents, **fields):
    import json
    from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
    raw = special_disguise_request()
    raw['search_space'].update(allowed_talents=talents, reason=[4], initiative=[5], agility=[4],
        strength=[5], weapon=['greataxe'], allowed_brute_wound_sources=[], allowed_support_sources=[])
    raw['search_space'].update(fields)
    return parse_dynamic_encounter_request(json.dumps(raw)).request


def active_disguise_document(*, bash=False):
    raw = special_disguise_request()
    pc = raw['party'][0]
    pc['resources']['fate'] = 0
    pc['characteristics'].update(weapon_skill=1 if bash else 4, agility=1, strength=1)
    pc['skills'].update(melee=1 if bash else 3, defence=1, athletics=1, brawn=1)
    if bash:
        pc['skills']['endurance'] = 1
    pc['equipment'] = dict(weapons=[dict(id='axe', weapon='axe', location='left_hand')], armour=[])
    raw['scene']['changelings'][0].update(murder_aspect_round=2, disguise_round=3)
    raw['max_rounds'] = 3 if bash else 4
    raw['search_space'].update(
        allowed_talents=['bash_attack' if bash else 'defensive_stance', 'wild_attack', 'lightning_reflexes'],
        abilities=[[]], weapon_skill=[1 if bash else 3], defence=[2 if bash else 6],
        melee=[2], brawn=[6], initiative=[5], strength=[5],
        weapon=['knuckledusters', 'sword'] if bash else ['sword'], weapon_count=[2 if bash else 1],
        allowed_brute_wound_sources=[], allowed_support_sources=[])
    return raw


def active_disguise_sample(raw, seed):
    import json
    from random import Random
    from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
    request = parse_dynamic_encounter_request(json.dumps(raw)).request
    return request, request.sample_npc(Random(seed), index=0)


class ChangelingTests(TestCase):
    def test_combat_acquisitions_respect_generated_ratings_after_mutation(self):
        from random import Random
        raw = active_disguise_document()
        raw['search_space'].update(allowed_talents=['bash_attack', 'wild_attack', 'defensive_stance',
            'riposte', 'feigned_flight', 'interceptor', 'steer_clear'],
            strength=[3, 4, 5], weapon_skill=[2, 3, 5], agility=[4, 5])
        request, _ = active_disguise_sample(raw, 0)
        space = request._mounted_scene_space(request.space, 0)
        seen = set()
        for seed in range(32):
            npc = request.sample_npc(Random(seed), index=0)
            for candidate in (npc, space.mutate(npc, Random(seed))):
                allowed = {'feigned_flight'}
                if candidate.agility >= 5:
                    allowed.add('interceptor')
                if candidate.weapon_skill >= 5:
                    allowed.add('riposte')
                if candidate.strength >= 5:
                    allowed.add('bash_attack')
                if candidate.strength >= 4:
                    allowed.add('wild_attack')
                if candidate.weapon_skill >= 3:
                    allowed.add('defensive_stance')
                chosen = {t.id.value for t in candidate.talents}
                self.assertLessEqual(chosen, allowed)
                seen.update(chosen)
        self.assertEqual(seen, {'bash_attack', 'wild_attack', 'defensive_stance',
            'riposte', 'feigned_flight', 'interceptor'})

    def test_riposte_retreat_before_the_change_and_after_return_in_prepared_battle(self):
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_melee_result_models import PcMeleeState, validate_pc_melee_state_source
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        from towr.domain.pc_riposte_models import PcRiposteProof
        from towr.domain.talent_actor_models import actor_has_talent
        from towr.domain.talent_catalog import TalentId
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        raw = active_disguise_document()
        raw['search_space'].update(allowed_talents=['riposte', 'lightning_reflexes'], weapon_skill=[5])
        request, npc = active_disguise_sample(raw, 2)
        source = request.scenario((npc,), 'changeling-riposte')
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, Constant(6))
        ripostes = [step.proof for step in result.steps if type(step.proof) is PcRiposteProof]
        self.assertEqual([(event.defender_id, event.round_number) for event in ripostes],
            [(actor, 1), (actor, 2), (actor, 4)])
        self.assertEqual([step.proof.give_ground_result.mover_id for step in result.steps
            if type(step.proof) is PcPortalGiveGroundProof], ['pc'] * 3)
        murder, restored = (step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertFalse(actor_has_talent(murder.state, actor, TalentId.RIPOSTE))
        self.assertTrue(actor_has_talent(restored.state, actor, TalentId.RIPOSTE))
        for invalid in (ripostes[0], ripostes[-1]):
            with self.assertRaisesRegex(ValueError, 'Changeling'):
                replace(restored.state, history=(*restored.state.history, invalid))
        validate_pc_melee_state_source(result.state)

        observed = []
        def observe(before, proof, after):
            if type(proof) is PcRiposteProof:
                self.assertIs(type(proof.source), PcMeleeState)
                self.assertEqual(proof.source.history, before.history)
                observed.append((proof.round_number, proof.id, proof.result))
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Constant(6), on_transition=observe)
        try:
            self.assertIsNone(prepared.unsupported)
            self.assertEqual(prepared.outcome, result.outcome)
            self.assertEqual(observed, [(row.round_number, row.id, row.result) for row in ripostes])
        finally:
            prepared.close()

    def test_generated_riposte_retains_trial_records_in_process_workers(self):
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel

        raw = active_disguise_document()
        raw['search_space'].update(allowed_talents=['riposte', 'lightning_reflexes'], weapon_skill=[5])
        request, npc = active_disguise_sample(raw, 2)
        simulation = PcMeleeSimulationRequest(request.scenario((npc,), 'changeling-riposte'), 42, 2)
        self.assertEqual(run_pc_melee_simulation(simulation),
            run_pc_melee_simulation_parallel(simulation, workers=2, batch_size=1))

    def test_saved_ally_pays_for_one_wild_attack_before_transformation(self):
        import json
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.adapters.dynamic_encounter_json import (
            parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
        )
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_generated_talents import PcWildAttackProof
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel

        raw = active_disguise_document()
        _, npc = active_disguise_sample(raw, 2)
        saved = generated_components_document(npc)
        raw['npc_allies'] = [dict(actor_id='ally', npc=parse_character_file(json.dumps(saved), 'npc'))]
        raw['scene']['changelings'][0].update(actor_id='ally')
        raw['search_space'].update(allowed_talents=[], defence=[2], strength=[2],
            weapon_skill=[1], athletics=[2], agility=[1])
        raw['max_rounds'] = 3
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.generated_components, npc)
        result = run_native(self, replay.scenario, Constant(6))
        price, = (s for s in result.steps if type(s.proof) is PcWildAttackProof)
        self.assertEqual((price.proof.actor_id, price.source.round_state.round_number), ('ally', 1))
        self.assertEqual([s.proof.execution.resolution.attack.attacker_test.trace.quality
            for s in result.steps if type(s.proof) is PcAttackProof and s.proof.request.actor_id == 'ally'],
            [TestQuality.GLORIOUS, TestQuality.NORMAL])
        murder, returned = (s.proof for s in result.steps if type(s.proof) is ChangelingTransformationProof)
        self.assertEqual(murder.after.definition.talents, ())
        self.assertEqual(returned.after.definition.talents, npc.talents)
        self.assertEqual(run_pc_melee_simulation(replay),
            run_pc_melee_simulation_parallel(replay, workers=2, batch_size=1))

    def test_bash_grant_and_wild_price_end_at_the_actual_immediate_strike(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_generated_talents import PcWildAttackProof, pending_wild_glorious, WILD_ATTACK_RULE_ID
        from towr.domain.pc_immediate_attack_models import PcBashDecisionProof, PcImmediateStrikeProof
        from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, validate_pc_melee_state_source
        from towr.domain.test_models import Skill

        request, npc = active_disguise_sample(active_disguise_document(bash=True), 118)
        source = request.scenario((npc,), 'changeling-bash')
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, Constant(2))
        decision, = (s for s in result.steps if type(s.proof) is PcBashDecisionProof)
        price, = (s for s in result.steps if type(s.proof) is PcWildAttackProof)
        strike, = (s for s in result.steps if type(s.proof) is PcImmediateStrikeProof)
        murder, returned = (s for s in result.steps if type(s.proof) is ChangelingTransformationProof)
        parent, natural = (s for s in result.steps if type(s.proof) is PcAttackProof
            and s.proof.request.actor_id == actor)
        self.assertIs(parent.proof.weapon_intent.attack_skill, Skill.BRAWN)
        self.assertEqual(decision.proof.grant.source_request, parent.proof.request)
        self.assertEqual(strike.proof.request.decision, decision.proof)
        self.assertEqual(price.proof.action_id, strike.proof.request.id)
        self.assertEqual(price.proof.attack_weapon_intent, strike.proof.weapon_intent)
        self.assertEqual(parent.state.round_state, strike.state.round_state)
        self.assertFalse(price.source.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(price.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(pending_wild_glorious(price.state, actor), price.proof)
        self.assertIn(WILD_ATTACK_RULE_ID, strike.proof.resolution.attack.attacker_test.trace.applied_rule_ids)
        self.assertIsNone(pending_wild_glorious(strike.state, actor))
        self.assertTrue(murder.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertIsNone(natural.proof.weapon_intent.attack_use)
        self.assertIs(natural.proof.execution.resolution.attack.attacker_test.trace.quality, TestQuality.NORMAL)
        self.assertIsNone(pending_wild_glorious(returned.state, actor))
        self.assertEqual(len(murder.proof.weapon_drops), 2)
        with self.assertRaises(ValueError):
            PcMeleeStep(price.state, price.proof)
        with self.assertRaisesRegex(ValueError, 'Changeling.*immediate Bash'):
            replace(murder.state, history=tuple(row for row in murder.state.history
                if type(pc_melee_proof_event(row)) is not PcImmediateStrikeProof))
        for invalid in (decision.proof, price.proof, strike.proof):
            with self.subTest(proof=type(invalid).__name__), self.assertRaisesRegex(ValueError, 'Changeling'):
                replace(returned.state, history=(*returned.state.history, invalid))
        validate_pc_melee_state_source(result.state)
        PcPreparedAssertions.assert_same(self, source, factory=lambda _:Constant(2))

    def test_defence_exchange_and_restored_wild_attack_require_current_form(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_generated_talents import PcDefensiveStanceProof, PcWildAttackProof
        from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, validate_pc_melee_state_source

        request, npc = active_disguise_sample(active_disguise_document(), 2)
        source = request.scenario((npc,), 'changeling-defence')
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, Constant(6))
        stance, = (s for s in result.steps if type(s.proof) is PcDefensiveStanceProof)
        self.assertEqual(stance.proof.actor_id, actor)
        self.assertEqual(stance.source.pending[0], stance.proof.source)
        self.assertTrue(stance.source.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(stance.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(stance.state.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(stance.state.round_state, stance.source.round_state)
        prices = [s for s in result.steps if type(s.proof) is PcWildAttackProof]
        self.assertEqual([s.source.round_state.round_number for s in prices], [1, 4])
        first, natural, last = (s for s in result.steps if type(s.proof) is PcAttackProof
            and s.proof.request.actor_id == actor)
        self.assertEqual([s.proof.execution.resolution.attack.attacker_test.trace.quality
            for s in (first, natural, last)], [TestQuality.GLORIOUS, TestQuality.NORMAL, TestQuality.GLORIOUS])
        self.assertFalse(natural.source.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        murder, returned = (s for s in result.steps if type(s.proof) is ChangelingTransformationProof)
        pickup, = (s.proof for s in result.steps if type(s.proof) is PcBriarrootWeaponPickupProof)
        self.assertEqual(pickup.pickup.weapon_id, murder.proof.weapon_drops[0].weapon_id)
        self.assertEqual(last.proof.weapon_intent.attack_use.primary.id, pickup.pickup.weapon_id)
        self.assertEqual(returned.state.enemy(actor).definition.talents, npc.talents)
        with self.assertRaisesRegex(ValueError, 'Changeling.*committed Melee'):
            replace(returned.state, history=(*returned.state.history, PcWildAttackProof(actor, 'foreign')))
        with self.assertRaisesRegex(ValueError, 'Changeling Defensive Stance'):
            replace(stance.source, history=(*stance.source.history, replace(stance.proof, attacker_id=actor)))
        # A query over the interrupted prefix, not a fabricated native transition.
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_generated_talents import generated_attack_quality, WILD_ATTACK_RULE_ID
        prefix = (prices[0].proof, murder.proof)
        paid = MorrPhysicalView(murder.state, dict(history=prefix))
        bonus, = generated_attack_quality(paid, actor)
        self.assertEqual(bonus.rule_id, WILD_ATTACK_RULE_ID)
        spent = MorrPhysicalView(natural.state, dict(history=(*prefix, natural.proof)))
        self.assertEqual(generated_attack_quality(spent, actor), ())
        with self.assertRaises(ValueError):
            PcMeleeStep(natural.source, prices[-1].proof)
        for invalid in (prices[-1].proof, stance.proof):
            with self.subTest(proof=type(invalid).__name__), self.assertRaisesRegex(ValueError, 'Changeling'):
                replace(murder.state, history=(*murder.state.history, invalid))
        validate_pc_melee_state_source(result.state)

    def test_talents_follow_current_form_and_real_weapon(self):
        from random import Random
        from towr.domain.condition_models import Condition
        from towr.domain.generated_npc_models import generated_talent_acquisition
        from towr.domain.pc_acrobatic_models import actor_acrobatic_source
        from towr.domain.pc_changeling_models import ChangelingTransformationProof, _aspect_conditions
        from towr.domain.pc_magic_models import spell_effect_potency
        from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
        from towr.domain.pc_melee_result_models import (
            PcAttackProof, PcMeleeStep, validate_pc_melee_state_source,
        )
        from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
        from towr.domain.pc_opening_models import pc_reflex_athletics
        from towr.domain.talent_actor_models import actor_acquired_talents
        from towr.domain.talent_catalog import TalentId

        names = ['acrobatic', 'armour_bane', 'deep_formation', 'exceptional_hearing',
            'frightening', 'hardy', 'keen_eyed', 'lightning_reflexes', 'magic_resistance',
            'mighty_blow', 'night_dweller', 'resolute', 'short_size', 'unbreakable']
        request = talent_disguise_request(names)
        npc = replace(request.sample_npc(Random(0), index=0),
            talents=tuple(generated_talent_acquisition(TalentId(name)) for name in names))
        source = request.scenario((npc,), 'change-talents')
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, Constant(1))
        murder, returned = (s for s in result.steps if type(s.proof) is ChangelingTransformationProof)
        self.assertEqual(murder.source.round_state.opening_priority_entity_ids, (actor,))
        spell = pc_spell_definition(PcSpellId.LIGHTNING_BLAST)
        for frame, active in ((murder.source, True), (murder.state, False), (returned.state, True)):
            conditions = frame.enemy(actor).state.injury.conditions
            talents = actor_acquired_talents(frame, actor)
            self.assertEqual(talents, npc.talents if active else ())
            self.assertEqual(conditions.immunity(Condition.BROKEN) is not None, active)
            self.assertEqual(pc_reflex_athletics(frame, actor, conditions), active)
            self.assertEqual(actor_acrobatic_source(frame, actor) is not None, active)
            self.assertEqual(bool(actor_wound_dice_modifiers(frame, actor, talents)), active)
            self.assertEqual(spell_effect_potency(frame, actor, spell, 2), 1 if active else 2)

        burning = murder.state.enemy(actor).state.injury.conditions.with_condition(
            Condition.ABLAZE, fire_hazard_rating=3)
        broken = replace(burning.with_condition(Condition.BROKEN), broken_recovery_threshold=4)
        restored = _aspect_conditions(broken, returned.proof.after.definition)
        self.assertEqual(restored, replace(burning, immunities=returned.proof.after.state.injury.conditions.immunities))
        first, last = (s for s in result.steps if type(s.proof) is PcAttackProof
            and s.proof.request.actor_id == actor)
        # Short Size depends on actually carrying the two-handed weapon.
        for frame, burdened in ((murder.source, True), (murder.state, False),
                (returned.state, False), (last.source, True)):
            self.assertEqual(frame.enemy(actor).state.injury.conditions.has(Condition.BURDENED), burdened)
        self.assertIsNone(first.proof.weapon_intent.attack_use)
        self.assertIsNone(first.proof.armour_bane)
        self.assertEqual(last.proof.weapon_intent.attack_use.primary.id, murder.proof.weapon_drops[0].weapon_id)
        self.assertIsNotNone(last.proof.armour_bane)
        self.assertEqual(last.proof.request.kernel_request.attack.attacker_test.dice_modifiers, ())
        execution = last.proof.execution
        rules = execution.resolution.applied_secondary_rule_ids
        self.assertEqual(rules, ('authored:drained-on-hit', 'RULE-TALENT-002:frightening'))
        with self.assertRaises(ValueError):
            forged = replace(execution.resolution, applied_secondary_rule_ids=rules[::-1])
            PcMeleeStep(last.source, replace(last.proof, execution=replace(execution, resolution=forged)))
        with self.assertRaises(ValueError):
            before = returned.proof.before.state
            after = returned.proof.after
            forged = replace(after, state=replace(after.state, injury=replace(after.state.injury,
                conditions=before.injury.conditions)))
            PcMeleeStep(returned.source, replace(returned.proof, after=forged))
        validate_pc_melee_state_source(result.state)
        PcPreparedAssertions.assert_same(self, source, factory=lambda _:Constant(1))

    def test_disguise_perception_only_on_the_declared_round_in_the_right_form(self):
        from random import Random
        from tests.support.perception_sources import perception_source
        from towr.adapters._perception_json import generated_perception_sources_document
        from towr.application.generated_perception_sources import GeneratedPerceptionSource
        from towr.domain.generated_npc_models import generated_talent_acquisition
        from towr.domain.pc_perception_models import PcPerceptionProof
        from towr.domain.talent_catalog import TalentId

        sight = perception_source('pc', opposed=False)
        sight = replace(sight, opportunities=tuple(replace(sight.opportunities[0],
            id=f'view{number}', round_number=number) for number in (1, 2)))
        keen = generated_talent_acquisition(TalentId.KEEN_EYED)
        bank = generated_perception_sources_document((GeneratedPerceptionSource((keen,), sight),))
        request = talent_disguise_request([], awareness=[5], allowed_perception_sources=bank)
        npc = next(row for seed in range(24) if (row:=request.sample_npc(Random(seed), index=0)).perception)
        source = request.scenario((npc,), 'change-perception')
        result = run_native(self, source, Constant(1))
        observation, = (s for s in result.steps if type(s.proof) is PcPerceptionProof)
        self.assertEqual(observation.source.round_state.round_number, 2)
        self.assertEqual(observation.proof.request.opportunity, sight.opportunities[1])
        self.assertEqual(observation.proof.request.talent, keen)

    def test_disguise_generation_and_mutation_keep_acquisition_requirements(self):
        from random import Random
        from towr.domain.generated_npc_models import generated_talent_acquisition
        from towr.domain.talent_actor_models import generated_talent_owner_facts
        from towr.domain.talent_catalog import TalentId

        request = talent_disguise_request(['iron_gut', 'valour_of_ages', 'wild_attack',
            'mighty_blow', 'magic_resistance', 'short_size'], allowed_origins=['human', 'high_elf'],
            toughness=[4], strength=[3])
        space = request._mounted_scene_space(request.space, 0)
        npc = request.sample_npc(Random(0), index=0)
        seen = set()
        for seed in range(30):
            for candidate in (request.sample_npc(Random(seed), index=0), space.mutate(npc, Random(seed))):
                origin = generated_talent_owner_facts(candidate).origin.value
                for talent in candidate.talents:
                    seen.add(talent.id.value)
                    if talent.id is TalentId.VALOUR_OF_AGES:
                        self.assertEqual(origin, 'high_elf')
                    if talent.id is TalentId.IRON_GUT:
                        self.assertEqual(origin, 'human')
                    if talent.id is TalentId.SHORT_SIZE:
                        self.assertEqual(talent.acquisitions[0].phase.value, 'creation')
        self.assertEqual(seen, {'iron_gut', 'valour_of_ages', 'magic_resistance', 'short_size'})
        with self.assertRaises(ValueError):
            replace(npc, talents=(generated_talent_acquisition(TalentId.MIGHTY_BLOW),))
        request = talent_disguise_request(['steer_clear'])
        npc = request.sample_npc(Random(0), index=0)
        active = replace(npc, talents=(generated_talent_acquisition(TalentId.STEER_CLEAR),))
        self.assertTrue(request.space.contains(active))
        with self.assertRaisesRegex(ValueError, 'Changeling'):
            request.scenario((active,), 'incompatible')

    def test_return_restores_original_profile_without_equipment_or_condition_reset(self):
        from towr.domain.pc_changeling_models import ChangelingTransformationProof,changeling_transformation
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        from towr.domain.pc_npc_champion_models import is_npc_champion
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        source=battle(prepared=True)
        actor=source.enemy_activation_order[0]
        offer=replace(source.battlefield.changelings[0],murder_aspect_round=1,disguise_round=2)
        source=replace(source,max_rounds=3,battlefield=replace(source.battlefield,changelings=(offer,)))
        result=run_native(self,source,Constant(10))
        murder,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertIsNotNone(murder.proof.aspect)
        self.assertIsNone(returned.proof.aspect)
        self.assertIsNone(changeling_transformation(returned.state,actor))
        self.assertEqual(pc_npc_creature_source(returned.state,actor),source.enemies[0].definition.generated_components)
        self.assertFalse(is_npc_champion(returned.state,actor))
        self.assertEqual(returned.source.round_state,returned.state.round_state)
        self.assertEqual(returned.source.battlefield,returned.state.battlefield)
        self.assertEqual(returned.proof.before.state.injury.conditions,returned.proof.after.state.injury.conditions)
        self.assertEqual(returned.proof.before.state.weapon_inventory,returned.proof.after.state.weapon_inventory)
        self.assertTrue(all(unit.location is WeaponItemLocation.DROPPED for unit in returned.proof.after.state.weapon_inventory.items))
        self.assertEqual(npc_current_resilience(returned.state,actor).total,source.enemies[0].definition.resilience.toughness)
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
        pickup,=tuple(step.proof for step in result.steps if type(step.proof) is PcBriarrootWeaponPickupProof)
        self.assertEqual(pickup.pickup.weapon_id,murder.proof.weapon_drops[0].weapon_id)
        self.assertEqual(pickup.actor.state.available_attack_ids,murder.proof.before.state.available_attack_ids)
        validate_pc_melee_state_source(replace(returned.state))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(10))

    def test_special_disguise_uses_only_current_bands_support_and_weapon(self):
        import json
        from random import Random
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_melee_result_models import PcAttackProof, validate_pc_melee_state_source
        from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.pc_npc_wound_models import brute_must_choose_wound
        from towr.domain.pc_brute_ability_models import actor_brute_source
        from towr.domain.pc_npc_psychology_models import actor_npc_support
        from towr.domain.condition_models import Condition

        request=parse_dynamic_encounter_request(json.dumps(special_disguise_request())).request
        samples=[request.sample_npc(Random(i),index=0) for i in range(24)]
        self.assertTrue(all(not row.support or row.support.gm_confirmation_id=='gm:rage' for row in samples))
        self.assertTrue(all(not row.brute_wounds or row.brute_wounds.gm_confirmation_id=='gm:bands' for row in samples))
        npc=next(row for row in samples if row.support and row.brute_wounds)
        actor='generated-npc:1'
        source=request.scenario((npc,),'special-changeling')
        result=run_native(self,source,Constant(1))
        murder,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        for frame in (murder.source,returned.state):
            self.assertEqual(actor_brute_source(frame,actor),npc.brute_wounds)
            self.assertTrue(brute_must_choose_wound(frame,actor))
            self.assertEqual(pc_battlefield_actor_speed(frame,actor),MovementSpeed.FAST)
            self.assertEqual(actor_npc_support(frame,actor),npc.support)
        self.assertIsNone(actor_brute_source(murder.state,actor))
        self.assertFalse(brute_must_choose_wound(murder.state,actor))
        self.assertEqual(pc_battlefield_actor_speed(murder.state,actor),MovementSpeed.NORMAL)
        self.assertTrue(actor_npc_support(murder.state,actor).dark_spirit)
        self.assertFalse(actor_npc_support(murder.state,actor).blood_rage)
        self.assertEqual(returned.state.enemy(actor).state.available_attack_ids,('generated:unarmed',))
        attacks=[(step.source.round_state.round_number,step.proof.request.kernel_request.attack)
            for step in result.steps if type(step.proof) is PcAttackProof and step.proof.request.actor_id==actor]
        self.assertEqual([number for number,_ in attacks],[1,3])
        self.assertFalse(any(getattr(row,'condition',None) is Condition.DRAINED for row in attacks[0][1].secondary_effects))
        self.assertTrue(any(getattr(row,'condition',None) is Condition.DRAINED for row in attacks[1][1].secondary_effects))
        self.assertTrue(any(step.source.round_state.round_number==3 and type(step.proof) is PcNpcBloodRageProof
            for step in result.steps))
        validate_pc_melee_state_source(result.state)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))

    def test_special_disguise_rejects_mixed_incompatible_sources(self):
        import json
        from random import Random
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        request=parse_dynamic_encounter_request(json.dumps(special_disguise_request())).request
        npc=request.sample_npc(Random(1),index=0)
        for invalid in (replace(npc,support=request.space.allowed_support_sources[1]),
                        replace(npc,brute_wounds=request.space.allowed_brute_wound_sources[1])):
            with self.assertRaisesRegex(ValueError,'Changeling'):
                request.scenario((invalid,),'invalid')

    def test_saved_ally_keeps_special_sources_in_search_replay_and_process(self):
        import json
        from random import Random
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.adapters.dynamic_encounter_json import (
            parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
        )
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.domain.pc_changeling_models import ChangelingTransformationProof

        raw=special_disguise_request()
        raw['search_space']['allowed_talents']=['magic_resistance', 'frightening']
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        npc=next(row for seed in range(24) if (row:=request.sample_npc(Random(seed),index=0)).support
            and row.brute_wounds and row.talents)
        saved=generated_components_document(npc)
        raw['npc_allies']=[dict(actor_id='ally',npc=parse_character_file(json.dumps(saved),'npc'))]
        raw['scene']['changelings']=[dict(raw['scene']['changelings'][0],actor_id='ally')]
        raw['search_space']['allowed_support_sources']=[]
        raw['search_space']['allowed_talents']=[]
        raw['search_space']['allowed_brute_wound_sources']=[]
        raw['max_rounds']=2
        raw['targets']['started_rounds']['numerator']=2
        command=parse_dynamic_encounter_request(json.dumps(raw))
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay=parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.generated_components,npc)
        result=run_native(self,replay.scenario,Constant(10))
        changes=[step.proof for step in result.steps if type(step.proof) is ChangelingTransformationProof]
        self.assertEqual([row.actor_id for row in changes],['ally','ally'])
        self.assertEqual(changes[0].before.definition.talents,npc.talents)
        self.assertEqual(changes[0].after.definition.talents,())
        self.assertEqual(changes[1].after.definition.talents,npc.talents)
        self.assertEqual(changes[1].after.definition.generated_components,npc)
        self.assertEqual(run_pc_melee_simulation(replay),
            run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

    def test_return_declaration_requires_later_round(self):
        source=battle();offer=source.battlefield.changelings[0]
        for before,after in ((None,2),(2,2),(3,2),(1,True)):
            with self.subTest(before=before,after=after),self.assertRaises(ValueError):
                replace(offer,murder_aspect_round=before,disguise_round=after)
        with self.assertRaises(ValueError):
            replace(source,battlefield=replace(source.battlefield,changelings=(replace(offer,murder_aspect_round=1,disguise_round=2),)))

    def test_return_to_unwounded_brute_restores_profile_limit(self):
        import json
        from random import Random
        from tests.integration.test_dynamic_npc_special_sources import document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.injury_models import ProfileInjuryState
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_champion_models import is_npc_champion

        raw=document();actor='generated-npc:1'
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        raw['search_space'].update(armour=[None],shield=[None],weapon=['staff'],weapon_count=[1],
            injury_policy=['brute'],wound_limit=[3],allowed_talents=[])
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        source=request.scenario((request.sample_npc(Random(1),index=0),),'brute-changeling-return')
        result=run_native(self,source,Constant(10))
        murder,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertTrue(is_npc_champion(murder.state,actor))
        self.assertFalse(is_npc_champion(returned.state,actor))
        injury=returned.state.enemy(actor).state.injury
        self.assertIsInstance(injury,ProfileInjuryState)
        self.assertEqual((injury.wounds,injury.wound_limit),(0,3))
        self.assertFalse(any(row.actor_id==actor for row in returned.state.npc_champions))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(10))

    def test_return_to_profile_records_incompatible_champion_wound_once(self):
        from towr.domain.pc_changeling_models import ChangelingBlockedProof, ChangelingBlockReason, expected_changeling_transformation
        from towr.domain.injury_models import CharacterInjuryState
        from towr.domain.pc_npc_champion_models import npc_champion_body
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        from tests.integration.test_dynamic_npc_special_sources import document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from random import Random
        import json

        raw=document();raw['max_rounds']=3
        raw['targets']['started_rounds']=dict(numerator=3,denominator=1)
        raw['search_space'].update(armour=[None],shield=[None],weapon=['staff'],weapon_count=[1],
            injury_policy=['minion'],allowed_talents=[],toughness=[20])
        raw['party'][0]['characteristics'].update(weapon_skill=4,strength=9,toughness=20)
        raw['party'][0]['equipment']=dict(weapons=[dict(id='sword',weapon='sword',location='left_hand')],armour=[])
        raw['party'][0]['resources']['fate']=0
        actor='generated-npc:1'
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        source=request.scenario((request.sample_npc(Random(1),index=0),),'profile-return')
        # First attack misses the disguise; after the aspect appears the next
        # player's successful attack wounds that actual Champion body.
        class Dice:
            def __init__(self):self.round=1;self.actor=None;self.calls=0
            def randint(self,low,high):
                self.calls+=1
                if self.round==2 and self.actor=='pc':
                    return 1 if self.calls<=4 or self.calls>=8 else 10
                return 10
        rng=Dice();seen=[]
        def observe(prior,event,current):
            turn=current.round_state.active_turn
            who=None if turn is None else turn.actor_id
            number=current.round_state.round_number
            if (rng.round,rng.actor)!=(number,who):rng.round,rng.actor,rng.calls=number,who,0
            if type(event) is ChangelingBlockedProof:
                self.assertIsInstance(current.enemy(actor).state.injury,CharacterInjuryState)
                self.assertTrue(npc_champion_body(current,actor).injury.wounds)
                self.assertEqual(prior.enemies,current.enemies)
                self.assertEqual(prior.npc_champions,current.npc_champions)
                self.assertEqual(prior.round_state,current.round_state)
                self.assertIsNone(expected_changeling_transformation(current))
                self.assertIs(event.reason,ChangelingBlockReason.CHAMPION_WOUNDS)
                seen.append((who,number))
        result=run_prepared_pc_melee(prepare_pc_melee_scenario(source),rng,on_transition=observe)
        try:
            self.assertEqual(seen,[(actor,2)])
            self.assertIsNone(result.unsupported)
        finally:
            result.close()

    def test_brute_wound_blocks_change_once_and_keeps_real_profile_attack(self):
        from tests.integration.test_brute_wound_bands import with_bands
        from towr.domain.brute_wound_models import BruteWoundSource
        from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, validate_pc_melee_state_source
        from towr.domain.pc_changeling_models import (
            ChangelingBlockedProof, ChangelingBlockReason, ChangelingTransformationProof,
        )
        source=with_bands(magic_battle('sword',pc_strength=10,npc_toughness=1),
            BruteWoundSource('gm:brute',glorious_next_attack=True,must_choose_wound_at_zero=True))
        actor=source.enemy_activation_order[0]
        offer=ChangelingDisguise(actor,'gm:spirit','bestigor',murder_aspect_round=1)
        source=replace(source,battlefield=replace(source.battlefield,changelings=(offer,)))
        result=run_native(self,source,Constant(1))
        blocked,=tuple(step for step in result.steps if type(step.proof) is ChangelingBlockedProof)
        self.assertIs(blocked.proof.reason,ChangelingBlockReason.PROFILE_WOUNDS)
        self.assertEqual(blocked.state.enemy(actor).state.injury.wounds,1)
        self.assertEqual(blocked.source.round_state,blocked.state.round_state)
        self.assertEqual(blocked.source.enemies,blocked.state.enemies)
        self.assertFalse(any(type(step.proof) is ChangelingTransformationProof for step in result.steps))
        attack,=tuple(step for step in result.steps if type(step.proof) is PcAttackProof and step.proof.request.actor_id==actor)
        self.assertIsNotNone(attack.proof.npc_glorious_source)
        validate_pc_melee_state_source(result.state)
        next_step=result.steps[len(blocked.state.history)]
        with self.assertRaisesRegex(ValueError,'Changeling'):
            PcMeleeStep(blocked.source,next_step.proof)
        wrong=replace(blocked.proof,reason=ChangelingBlockReason.CHAMPION_WOUNDS)
        with self.assertRaises(ValueError):
            PcMeleeStep(blocked.source,wrong)
        with self.assertRaises(ValueError):
            PcMeleeStep(blocked.state,blocked.proof)
        with self.assertRaises(ValueError):
            replace(blocked.state,history=(*blocked.source.history,wrong))
        with self.assertRaises(ValueError):
            replace(blocked.state,history=(*blocked.state.history,blocked.proof))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))

    def test_brute_refusal_retains_faith_journal_prefix(self):
        from tests.integration.test_brute_wound_bands import with_bands
        from towr.domain.brute_wound_models import BruteWoundSource
        from towr.domain.pc_changeling_models import ChangelingBlockedProof
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        from towr.domain.water_scene_models import WaterScene

        source=with_bands(magic_battle('sword',pc_strength=10,npc_toughness=1),
            BruteWoundSource('gm:brute',drained_from_wounds=1))
        actor=source.enemy_activation_order[0]
        offer=ChangelingDisguise(actor,'gm:spirit','knight',murder_aspect_round=1)
        source=replace(source,battlefield=replace(source.battlefield,changelings=(offer,),water=WaterScene()))
        result=run_native(self,source,Constant(1))
        record,=tuple(row for row in result.state.faith_combat_steps if type(row.proof) is ChangelingBlockedProof)
        self.assertEqual(record.source,record.proof.source)
        validate_pc_melee_state_source(result.state)

    def test_grim_vs_prepared_observation_and_actual_knowledge_only(self):
        for prepared in (False,True):
            for value in (1,10):
                with self.subTest(prepared=prepared,value=value):
                    source=battle(prepared=prepared)
                    actor=source.enemy_activation_order[0]
                    observer=source.pc_activation_order[0]
                    step=first_step(source,ChangelingObservationProof,rng=Constant(value))
                    proof=pc_melee_proof_event(step.proof)
                    self.assertEqual(proof.result.trace.quality,TestQuality.NORMAL if prepared else TestQuality.GRIM)
                    self.assertEqual(proof.recognized,value==1)
                    self.assertEqual(changeling_recognized(step.state,observer,actor),value==1)
                    self.assertEqual(step.source.enemy(actor),step.state.enemy(actor))
                    self.assertEqual(step.source.round_state,step.state.round_state)

    def test_native_json_replay_and_prepared(self):
        source=battle(prepared=True)
        result=run_native(self,source,Constant(1))
        proof,=tuple(event for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is ChangelingObservationProof)
        self.assertIn(CHANGELING_RULE_ID,proof.applied_rule_ids)
        self.assertTrue(proof.recognized)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))


    def test_transform_actual_profile_and_ground_weapon_native_prepared(self):
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.pc_aim_source_models import actor_awareness_profile
        from towr.domain.pc_hand_use_models import pc_actor_usable_hands
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.injury_models import CharacterInjuryState
        from towr.domain.pc_melee_result_models import PcAttackProof
        source=battle(prepared=True)
        actor=source.enemy_activation_order[0]
        offer=replace(source.battlefield.changelings[0],murder_aspect_round=1)
        source=replace(source,battlefield=replace(source.battlefield,changelings=(offer,)))
        from tests.support.pc_melee_scripted import ScriptedD10
        # Awareness 4d success; PC attack misses, NPC protects, then true aspect attacks.
        dice=(1,1,1,1,10,10,10,10,1,1,1,1,1,1,10,10,10,10,10,10,10,10,10,10,10)
        result=run_native(self,source,ScriptedD10(dice))
        step,=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertEqual(step.source.battlefield.spatial.placement_for(actor),step.state.battlefield.spatial.placement_for(actor))
        creature=pc_npc_creature_source(step.state,actor)
        self.assertEqual(creature.characteristics.weapon_skill,5)
        self.assertEqual(actor_awareness_profile(step.state,actor).base_dice,5)
        self.assertEqual(actor_awareness_profile(step.state,actor).threshold,3)
        self.assertEqual(pc_actor_usable_hands(step.state,actor),())
        self.assertEqual(npc_current_resilience(step.state,actor).total,5)
        self.assertIsInstance(step.state.enemy(actor).state.injury,CharacterInjuryState)
        unit,=step.state.enemy(actor).state.weapon_inventory.items
        self.assertIs(unit.location,WeaponItemLocation.DROPPED)
        self.assertEqual(step.state.briarroot_dropped_weapons[-1].weapon_id,unit.id)
        attacks=tuple(row for row in result.state.history if type(row) is PcAttackProof and row.request.actor_id==actor)
        self.assertTrue(attacks)
        self.assertEqual(attacks[0].request.kernel_request.attack.attacker_test.profile.base_dice,5)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:ScriptedD10(dice))


    def test_champion_wound_and_daily_history_survive_transformation(self):
        import json
        from random import Random
        from tests.integration.test_dynamic_npc_special_sources import document
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_champion_models import npc_champion_body
        from towr.domain.condition_models import Condition
        from towr.domain.generated_npc_models import generated_talent_acquisition
        from towr.domain.talent_catalog import TalentId
        raw=document()
        raw['search_space'].update(armour=[None],shield=[None],weapon=['staff'],weapon_count=[1],
            injury_policy=['champion'],allowed_talents=['resolute','unbreakable'],reason=[4],toughness=[1])
        raw['party'][0]['characteristics'].update(weapon_skill=4,strength=5,toughness=20)
        raw['party'][0]['equipment']=dict(weapons=[dict(id='sword',weapon='sword',location='left_hand')],armour=[])
        raw['party'][0]['resources']['fate']=0
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        actor='generated-npc:1'
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        npc=replace(request.sample_npc(Random(1),index=0), talents=tuple(generated_talent_acquisition(t)
            for t in (TalentId.RESOLUTE, TalentId.UNBREAKABLE)))
        source=request.scenario((npc,),'champion-changeling')
        dice=(1,1,1,1,10,10,10,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1)
        result=run_native(self,source,ScriptedD10((*dice,*([10]*40))))
        step,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        before=npc_champion_body(step.source,actor)
        after=npc_champion_body(step.state,actor)
        self.assertTrue(before.injury.wounds)
        self.assertEqual(after.injury.wounds,before.injury.wounds)
        self.assertEqual(after.daily_wounds,before.daily_wounds)
        self.assertEqual(after.injury.active_wound_effects,before.injury.active_wound_effects)
        self.assertIsNotNone(before.injury.conditions.immunity(Condition.BROKEN))
        self.assertIsNone(after.injury.conditions.immunity(Condition.BROKEN))
        old = npc_champion_body(returned.source,actor).injury
        self.assertEqual(npc_champion_body(returned.state,actor).injury,
            replace(old, conditions=replace(old.conditions, immunities=before.injury.conditions.immunities)))
        self.assertEqual(npc_champion_body(returned.state,actor).daily_wounds,npc_champion_body(returned.source,actor).daily_wounds)
        self.assertEqual(returned.source.npc_champions,returned.state.npc_champions)


    def test_transform_leaves_actual_mundane_armour_shield(self):
        import json
        from random import Random
        from tests.integration.test_dynamic_npc_special_sources import document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_shield_models import npc_shield_item,NpcShieldLocation
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.condition_models import Condition
        raw=document();actor='generated-npc:1'
        raw['search_space'].update(armour=['heavy_armour'],shield=['shield'],weapon=['sword'],weapon_count=[1],
            strength=[2],injury_policy=['minion'],allowed_talents=[])
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        npc=request.sample_npc(Random(1),index=0)
        source=request.scenario((npc,),'equipped-changeling')
        result=run_native(self,source,Constant(10))
        step,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertTrue(step.source.enemy(actor).state.injury.conditions.has(Condition.BURDENED))
        self.assertFalse(step.state.enemy(actor).state.injury.conditions.has(Condition.BURDENED))
        self.assertEqual(step.state.enemy(actor).state.current_resilience.total,5)
        self.assertIs(npc_shield_item(step.state,actor).location,NpcShieldLocation.DROPPED)
        self.assertIs(npc_shield_item(returned.state,actor).location,NpcShieldLocation.DROPPED)
        self.assertEqual(returned.state.enemy(actor).state.current_resilience.total,npc.toughness)
        self.assertFalse(returned.state.enemy(actor).state.injury.conditions.has(Condition.BURDENED))
        from towr.domain.pc_armour_models import actor_armour
        self.assertIsNone(actor_armour(returned.state,actor))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(10))

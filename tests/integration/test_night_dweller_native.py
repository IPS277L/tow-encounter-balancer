"""Night Dweller through public source, actual attacks and the native journal."""
from dataclasses import replace
from copy import deepcopy
import json
from random import Random
from unittest import TestCase

from tests.support.magic_weapon_fixtures import native, request
from tests.support.talent_sources import paid_talent, paid_talent_document
from tests.integration.test_stand_and_shoot_native import threes_for_seed
from tests.integration.test_throwing_weapon_execution import Threes
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_hit_condition_models import pc_committed_wound_injury
from towr.domain.pc_give_ground_models import PcAfterGiveGroundProof, PcGiveGroundProof
from towr.domain.pc_melee_models import PcFatePolicy, PcNearMissPolicy
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, PcWoundCompletionProof, initial_pc_melee_state
from towr.domain.pc_night_dweller_models import NIGHT_DWELLER_RULE_ID
from towr.domain.pc_scene_feature_models import scene_attack_visibility
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation.pc_melee_process import PcMeleeProcessSession
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

PC, NPC = 'pc', 'generated-npc:1'


def night_request(*, npc_attacks=False, distance='long', darkness=True, visibility=(),
        both=False, toughness=2, rounds=1, second_shooter=False):
    raw = request('dragon_bow')
    raw['max_rounds'] = rounds
    raw['targets']['started_rounds']['numerator'] = 1
    raw['npc_count'] = dict(minimum=1, maximum=1)
    raw['scene'].update(range=distance, darkness=darkness, visibility=list(visibility))
    raw['search_space'].update(weapon=['warbow' if npc_attacks else 'staff'],
        toughness=[toughness], allowed_talents=['night_dweller'] if npc_attacks or both else [],
        ballistic_skill=[5], shooting=[5], athletics=[2], agility=[2])
    if not npc_attacks or both:
        raw['party'][0]['talents'] = [paid_talent_document(TalentId.NIGHT_DWELLER)]
    if npc_attacks:
        raw['party'][0]['characteristics'].update(toughness=toughness, agility=2)
        raw['party'][0]['skills']['athletics'] = 2
        raw['scene']['ambush'] = 'opposition'
    if second_shooter:
        other = deepcopy(raw['party'][0])
        other['actor_id'] = 'pc:second'
        raw['party'].append(other)
    dynamic = parse_dynamic_encounter_request(json.dumps(raw)).request
    rng = Random(42)
    npc = next(row for row in (dynamic.sample_npc(rng) for _ in range(24))
        if bool(row.talents) == (npc_attacks or both))
    scenario = dynamic.scenario((npc,), 'night-dweller')
    return parse_pc_melee_simulation_request(json.dumps(native(scenario))).request


def strike_step(result, actor):
    return next(row for row in result.steps if type(row.proof) is PcAttackProof
        and row.proof.request.actor_id == actor)


class NightDwellerTests(TestCase):
    def test_long_sight_is_directional_and_keeps_actual_obstructions(self):
        def sight(source, actor=PC, target=NPC):
            return scene_attack_visibility(initial_pc_melee_state(source.scenario), actor, target, Skill.SHOOTING).visible
        self.assertTrue(sight(night_request()))
        self.assertFalse(sight(night_request(), NPC, PC))
        self.assertTrue(sight(night_request(both=True), NPC, PC))
        self.assertFalse(sight(night_request(distance='extreme')))
        self.assertFalse(sight(night_request(visibility=(dict(observer_id=PC, target_id=NPC, visible=False),))))
        state = initial_pc_melee_state(night_request().scenario)
        member = state.participant(PC)
        blinded = replace(member, injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.BLINDED)))
        self.assertFalse(scene_attack_visibility(replace(state,party=(blinded,)),PC,NPC,Skill.SHOOTING).visible)

    def test_daylight_and_mutual_night_sight_keep_the_ordinary_attack(self):
        for request in (night_request(darkness=False), night_request(both=True)):
            with self.subTest(darkness=request.scenario.battlefield.darkness):
                result = run_pc_melee_scenario(request.scenario, Threes())
                shot = strike_step(result, PC)
                attack = shot.proof.request.kernel_request.attack
                self.assertNotIn(NIGHT_DWELLER_RULE_ID, tuple(mod.rule_id for mod in attack.attacker_test.dice_modifiers))
                self.assertFalse(any(effect.rule_id == NIGHT_DWELLER_RULE_ID for effect in attack.secondary_effects))

    def test_accepted_wound_retains_broken_immunity(self):
        source = night_request(npc_attacks=True).scenario
        player = source.party[0]
        player = replace(player, pc=replace(player.pc, reason=4),
            talents=(paid_talent(TalentId.RESOLUTE), paid_talent(TalentId.UNBREAKABLE)))
        result = run_pc_melee_scenario(replace(source, party=(player,)), Threes())
        wound = next(row for row in result.steps if type(row.proof) is PcWoundCompletionProof)
        self.assertIs(wound.proof.completion.outcome, CharacterWoundLifecycleOutcome.ACCEPTED)
        self.assertFalse(pc_actor_injury(wound.state, PC).conditions.has(Condition.BROKEN))

    def test_player_shot_at_long_inflicts_broken_only_after_profile_wound(self):
        request = night_request()
        result = run_pc_melee_scenario(request.scenario, Threes())
        shot = strike_step(result, PC)
        attack = shot.proof.request.kernel_request.attack
        impact = shot.proof.execution.resolution
        self.assertEqual([row.amount for row in attack.attacker_test.dice_modifiers
            if row.rule_id == NIGHT_DWELLER_RULE_ID], [1])
        self.assertTrue(impact.profile_wound.wounds_inflicted)
        self.assertTrue(pc_actor_injury(shot.state, NPC).conditions.has(Condition.BROKEN))
        self.assertEqual(sum(row.source_rule_id == NIGHT_DWELLER_RULE_ID
            for row in impact.condition_applications), 1)
        sequential = run_pc_melee_simulation(request, rng_factory=threes_for_seed)
        with PcMeleeProcessSession(workers=2, batch_size=1) as session:
            self.assertEqual(session.run(request, rng_factory=threes_for_seed), sequential)

    def test_generated_enemy_only_breaks_character_after_accepted_wound(self):
        request = night_request(npc_attacks=True)
        result = run_pc_melee_scenario(request.scenario, Threes())
        shot = strike_step(result, NPC)
        self.assertTrue(shot.proof.execution.resolution.deferred_wound_conditions)
        self.assertFalse(pc_actor_injury(shot.state, PC).conditions.has(Condition.BROKEN))
        stripped = replace(shot.proof.execution.resolution,deferred_wound_conditions=())
        execution = replace(shot.proof.execution,resolution=stripped)
        from towr.domain.pc_npc_ranged_models import complete_pc_npc_ranged_shot
        shot_source = complete_pc_npc_ranged_shot(shot.source,shot.proof.request,shot.proof.request,execution)
        forged = replace(shot.proof,execution=execution,npc_ranged_shot=shot_source)
        with self.assertRaisesRegex(ValueError,'deferred Wound Condition sources'):
            PcMeleeStep(shot.source,forged)
        wound = next(row for row in result.steps if type(row.proof) is PcWoundCompletionProof)
        self.assertIs(wound.proof.completion.outcome, CharacterWoundLifecycleOutcome.ACCEPTED)
        self.assertTrue(pc_actor_injury(wound.state, PC).conditions.has(Condition.BROKEN))
        self.assertEqual(pc_committed_wound_injury(wound.source, wound.proof.completion),
            pc_actor_injury(wound.state, PC))

    def test_near_miss_preserves_fate_order_and_skips_broken(self):
        source = night_request(npc_attacks=True).scenario
        player = replace(source.party[0], fate_policy=PcFatePolicy.CONFIGURED,
            near_miss_policy=PcNearMissPolicy(1, 0), glorious_policy=None)
        result = run_pc_melee_scenario(replace(source, party=(player,)), Threes())
        wound = next(row for row in result.steps if type(row.proof) is PcWoundCompletionProof)
        self.assertIs(wound.proof.completion.outcome, CharacterWoundLifecycleOutcome.NEAR_MISS)
        self.assertFalse(pc_actor_injury(wound.state, PC).conditions.has(Condition.BROKEN))

    def test_first_stagger_does_not_break_but_actual_give_ground_does(self):
        request = night_request(toughness=15, second_shooter=True)
        result = run_pc_melee_scenario(request.scenario, Threes())
        first = strike_step(result, PC)
        self.assertTrue(pc_actor_injury(first.state, NPC).conditions.has(Condition.STAGGERED))
        self.assertFalse(pc_actor_injury(first.state, NPC).conditions.has(Condition.BROKEN))
        ground = next(row for row in result.steps if type(row.proof) is PcGiveGroundProof)
        self.assertFalse(pc_actor_injury(ground.state, NPC).conditions.has(Condition.BROKEN))
        after = next(row for row in result.steps if type(row.proof) is PcAfterGiveGroundProof)
        self.assertEqual(after.proof.request.rule_id, NIGHT_DWELLER_RULE_ID)
        self.assertTrue(pc_actor_injury(after.state, NPC).conditions.has(Condition.BROKEN))

    def test_blast_breaks_only_its_primary_wounded_enemy(self):
        from tests.integration.test_throwing_weapon_execution import battle
        from towr.domain.pc_scene_feature_models import PcVisibilityFact
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = battle('blasting_charge', count=2, rounds=1)
        pc = replace(source.party[0], talents=(paid_talent(TalentId.NIGHT_DWELLER),))
        primary, bystander = source.enemy_activation_order
        spec = replace(source.battlefield, darkness=True,
            visibility=(PcVisibilityFact(primary, pc.actor_id, False),))
        result = run_pc_melee_scenario(replace(source, party=(pc,), battlefield=spec), Threes())
        hazard_steps = {row.proof.request.actor_id:row for row in result.steps
            if type(row.proof) is PcWeaponHazardProof}
        for actor in (primary, bystander):
            self.assertTrue(hazard_steps[actor].proof.result.profile_wound.wounds_inflicted)
        self.assertTrue(pc_actor_injury(hazard_steps[primary].state, primary).conditions.has(Condition.BROKEN))
        self.assertFalse(pc_actor_injury(hazard_steps[bystander].state, bystander).conditions.has(Condition.BROKEN))

    def test_morr_keeps_broken_when_the_actual_character_wound_is_accepted(self):
        from tests.integration.test_pc_morr_combat import (
            complete_wound, incoming_attack, npc, paid_patient, patient_scene,
        )
        from towr.domain.pc_scene_feature_models import PcVisibilityFact
        source = patient_scene()
        enemy = replace(npc(), strength=5, agility=4, talents=(paid_talent(TalentId.NIGHT_DWELLER),))
        spec = replace(source.battlefield, darkness=True,
            visibility=(PcVisibilityFact('patient', 'minion1', False),))
        source = replace(source, enemies=(enemy.participant('minion1'),*source.enemies[1:]), battlefield=spec)
        struck = incoming_attack(paid_patient(source))
        accepted = complete_wound(struck)
        injury = accepted.participant('patient').injury
        self.assertTrue(injury.conditions.has(Condition.BROKEN))
        self.assertEqual(accepted.morr_protections[0].state, injury)

    def test_martyr_moves_the_wound_away_from_the_primary_enemy(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_martyr_native import incoming, scene
        from tests.integration.test_pc_morr_combat import commit, npc
        from towr.domain.pc_martyr_models import PcMartyrReturnProof, execute_pc_martyr_wound
        from towr.domain.pc_melee_result_models import PcFateDecline, PcMeleeStep, build_pc_wound_completion
        from towr.domain.pc_scene_feature_models import PcVisibilityFact
        from towr.engine.pc_melee_runner import _Decisions
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        source = scene()
        enemy = replace(npc(), strength=6, talents=(paid_talent(TalentId.NIGHT_DWELLER),))
        spec = replace(source.battlefield, darkness=True,
            visibility=(PcVisibilityFact('patient', 'minion1', False),),
            faith_context=replace(source.battlefield.faith_context, shallya_merciful_actor_ids=()))
        source = replace(source, enemies=(enemy.participant('minion1'),), battlefield=spec)
        struck = incoming(source)
        transfer = execute_pc_martyr_wound(struck, SequenceRandom((1,)), _Decisions())
        state = PcMeleeStep(struck, transfer).state
        completion = complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline = PcFateDecline('pc', state.pending_wound.request_id, 'wound', source.participant('pc').fate_policy)
        state = commit(state, PcWoundCompletionProof(completion, decline))
        state = PcMeleeStep(state, PcMartyrReturnProof(state, transfer.id)).state
        self.assertTrue(state.participant('pc').injury.wounds)
        self.assertFalse(state.participant('patient').injury.wounds)
        for actor in ('pc', 'patient'):
            self.assertFalse(state.participant(actor).injury.conditions.has(Condition.BROKEN))

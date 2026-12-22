"""Book Necromancy through native Casting, health, movement and replay."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.armour_models import BodyArmour
from towr.domain.attack_models import ResilienceProfile
from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof, spell_plan
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, initial_pc_melee_state, prepare_pc_melee_state
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_necromancy_models import DESTROY_UNDEAD_RULE_ID, VANHEL_MELEE_DIE, vanhel_effects
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.engine.pc_melee_runner import apply_pc_melee_step, complete_pc_melee_step, run_pc_melee_scenario


DESTROY = PcSpellId.DESTROY_UNDEAD
VANHEL = PcSpellId.VANHELS_DANSE_MACABRE


def undead(actor, mind='mindless', **facts):
    return dict(actor_id=actor, gm_confirmation_id=f'gm:undeath:{actor}', mind=mind, **facts)


class NecromancyFormalSpellTests(PcPreparedAssertions, TestCase):
    def test_destroy_once_respects_type_distance_potency_and_armour(self):
        fixed = [undead('generated-npc:1', form='skeleton'),
            undead('generated-npc:2', 'sentient'), undead('generated-npc:3')]
        source = scenario_for(command_for(DESTROY, initial_range='short', count=4, undead_creatures=fixed))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        first, sentient, _, living = source.enemies
        # A book-style Monstrosity is an authored profile. The generated
        # Minion data is not a suitable source for this distinct injury owner.
        monster, = magic_scenario(enemies=1).enemies
        monster_definition = replace(monster.definition, injury_policy=TargetInjuryPolicy.MONSTROSITY,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:fixture-monster'),
            wound_limit=3, resilience=ResilienceProfile(20))
        monster = replace(monster, definition=monster_definition,
            state=replace(monster.state, actor_id='generated-npc:3', current_resilience=monster_definition.resilience,
                injury=ProfileInjuryState(0, 3)))
        # This armour absorbs the full 8 + Potency Damage.
        components = sentient.definition.generated_components
        armour = replace(components.armour, body=(BodyArmour.LIGHT,), benefit=BodyArmour.LIGHT)
        components = replace(components, toughness=10, armour=armour,
            talents=tuple(talent for talent in components.talents if talent.id.value != 'magic_resistance'))
        sentient = components.participant('generated-npc:2')
        source = replace(source, enemies=(first, sentient, monster, living),
            facts=replace(source.facts, unmounted=all(
                row.definition.generated_components.mount is None for row in (first, sentient, living))))
        initial = tactical_snapshot(source, 'pc')
        from towr.domain.pc_magic_models import _magic_resilience
        self.assertGreaterEqual(_magic_resilience(initial, 'generated-npc:2').total, 11)
        one = spell_plan(initial, 'pc', 1, only_spell=DESTROY, maximum_targets=1)
        self.assertEqual(one.targets, ('generated-npc:1',))
        field = with_actor_placement(initial.battlefield, 'generated-npc:3', source.facts.zone_id + ':zone:1')
        farther = MorrPhysicalView(initial, {'battlefield': field})
        self.assertEqual(spell_plan(farther, 'pc', 4, only_spell=DESTROY).targets,
            ('generated-npc:1', 'generated-npc:2'))

        battle = run_pc_melee_scenario(source, Constant(1))
        cast, = completed_casting_proofs(battle.state.history)
        self.assertIsNone(cast.ongoing_origin)
        self.assertEqual(tuple(effect.target_id for effect in cast.targets.follow_ups),
            ('generated-npc:1', 'generated-npc:2', 'generated-npc:3'))
        death, harmed, monster_hit = [step for step in battle.steps if type(step.proof) is PcMagicEffectProof]
        self.assertIs(death.proof.task.kind, PcMagicTaskKind.DESTROY_UNDEAD)
        injury = death.state.enemy('generated-npc:1').state.injury
        self.assertTrue(injury.defeated)
        self.assertEqual(injury.wounds, 0)
        self.assertEqual(injury.defeat_cause.rule_id, DESTROY_UNDEAD_RULE_ID)
        for step in (harmed, monster_hit):
            self.assertIs(step.proof.task.kind, PcMagicTaskKind.DAMAGE)
            self.assertEqual(step.proof.task.value, 11)
            injury = step.state.enemy(step.proof.task.target_id).state.injury
            self.assertFalse(injury.defeated)
            self.assertTrue(injury.conditions.has(Condition.STAGGERED))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(death.state, death.proof)
        current = initial_pc_melee_state(source)
        for step in battle.steps:
            current = apply_pc_melee_step(current, step)
        self.assertEqual(current, battle.state)
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_vanhel_stacks_sources_but_never_speed_or_melee_dice(self):
        fixed = [undead(f'ally:{index}', form='skeleton', speed='slow') for index in range(2, 6)]
        source = scenario_for(command_for(VANHEL, initial_range='short', count=1, allies=5, undead_creatures=fixed))
        first, second, *skeletons = source.party
        second = replace(second, wizard=first.wizard, talents=first.talents)
        source = replace(source, party=(first, second, *skeletons))
        battle = run_pc_melee_scenario(source, Constant(1))
        self.assertEqual(tuple(cast.actor_id for cast in completed_casting_proofs(battle.state.history)), ('pc', 'ally:1'))
        strike = next(step for step in battle.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id == 'ally:2')
        before = strike.source
        self.assertEqual(len(vanhel_effects(before, 'ally:2')), 2)
        self.assertFalse(vanhel_effects(before, 'ally:1'))
        self.assertIs(pc_battlefield_actor_speed(initial_pc_melee_state(source), 'ally:2'), MovementSpeed.SLOW)
        self.assertIs(pc_battlefield_actor_speed(before, 'ally:2'), MovementSpeed.NORMAL)
        attacker = strike.proof.request.kernel_request.attack.attacker_test
        self.assertEqual(attacker.dice_modifiers.count(VANHEL_MELEE_DIE), 1)

    def test_vanhel_source_can_be_dispelled_by_an_actual_enemy(self):
        actor = 'generated-npc:1'
        access = dict(caster_id='pc', spell=VANHEL.value, accessible_actor_ids=[actor], gm_confirmation_id='gm:dispel')
        fixed = [undead('ally:1', form='zombie')]
        source = scenario_for(command_for(VANHEL, initial_range='close', count=1, allies=1,
            undead_creatures=fixed, runtime_dispel_access=[access]))
        dispeller = replace(mage(champion=True), talents=(free_dispeller(),), wizard=None, willpower=8, reason=6, endurance=6)
        source = replace(source, enemies=(dispeller.participant(actor),))
        result = run_pc_melee_scenario(source, PrefixDice((1,) * 3 + (10,) * 6 + (1,) * 45))
        dispel, = (step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        self.assertIs(pc_battlefield_actor_speed(dispel.source, 'ally:1'), MovementSpeed.FAST)
        self.assertIs(pc_battlefield_actor_speed(dispel.state, 'ally:1'), MovementSpeed.NORMAL)
        self.assertFalse(vanhel_effects(dispel.state, 'ally:1'))

    def test_gm_creature_fact_must_bind_a_guaranteed_actor(self):
        with self.assertRaises(ValueError):
            command_for(DESTROY, count=1, undead_creatures=[undead('generated-npc:2')])

    def test_opposing_generated_wizard_destroys_confirmed_undead_pc_without_fate(self):
        source = scenario_for(command_for(DESTROY, initial_range='short', count=1,
            undead_creatures=[undead('pc')]))
        player, = source.party
        enemy = mage()
        enemy = replace(enemy, wizard=replace(enemy.wizard, lores=('necromancy',), memorised_spells=(DESTROY,)))
        source = replace(source, party=(replace(player, wizard=None, talents=()),),
            enemies=(enemy.participant('generated-npc:1'),))
        battle = run_pc_melee_scenario(source, Constant(1))
        cast, = completed_casting_proofs(battle.state.history)
        self.assertEqual(cast.actor_id, 'generated-npc:1')
        self.assertIsNone(cast.fate_decline)
        self.assertIsNone(cast.glorious)
        self.assertTrue(battle.state.participant('pc').injury.dead)
        self.assertEqual(battle.state.participant('pc').injury.wounds, ())

    def test_morr_contact_defers_direct_destruction_of_the_patient(self):
        from tests.integration.test_pc_morr_combat import finish_turn, paid_patient, patient_scene
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.domain.faith_undead_prayer_models import UndeadMind
        from towr.domain.pc_necromancy_models import MorrNecromanticDestruction
        from towr.domain.undead_creature_models import UndeadCreature
        from towr.engine.pc_melee_runner import _run_pc_melee_loop

        source = patient_scene(enemy_count=1)
        enemy = mage()
        enemy = replace(enemy, wizard=replace(enemy.wizard, lores=('necromancy',), memorised_spells=(DESTROY,)))
        context = source.battlefield.faith_context
        priest_facts = tuple(replace(row, id=row.id + ':pc') for row in terminal_facts('pc'))
        context = replace(context, terminal_wounds=(*context.terminal_wounds, *priest_facts))
        fact = UndeadCreature('patient', 'gm:undead-patient', UndeadMind.MINDLESS)
        source = replace(source, max_rounds=1, enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield, faith_context=context, undead_creatures=(fact,)))
        before = finish_turn(paid_patient(source))
        turns = []

        def consume(state, proof):
            step = complete_pc_melee_step(state, proof)
            turns.append(step)
            return step.state

        _run_pc_melee_loop(before, Constant(1), consume, lambda after, *_: after)
        destruction = next(step.state for step in turns
            if type(step.state.history[-1]) is PcMagicEffectProof
            and step.state.history[-1].task.kind is PcMagicTaskKind.DESTROY_UNDEAD)
        ledger, = destruction.morr_protections
        self.assertIs(type(ledger.pending_causes[0]), MorrNecromanticDestruction)
        self.assertFalse(destruction.participant('patient').injury.dead)
        self.assertEqual(destruction.participant('patient').injury.wounds, ())

    def test_paid_arrival_supplies_its_own_form_and_mind(self):
        from towr.domain.faith_undead_prayer_models import UndeadMind
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_necromancy_models import destroy_undead_kind
        from towr.domain.undead_creature_models import UndeadForm

        source = reinforcement_source()
        context = source.battlefield.faith_context
        offer, = context.miracle_offers
        wolf, ally = offer.reinforcements
        ally = replace(ally, undead=True, undead_mind=UndeadMind.MINDLESS, undead_form=UndeadForm.ZOMBIE)
        offer = replace(offer, reinforcements=(wolf, ally))
        source = replace(source, battlefield=replace(source.battlefield,
            faith_context=replace(context, miracle_offers=(offer,))))
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        before = prepare_pc_melee_state(source)
        after = PcMeleeStep(before, build_pc_miracle(before, 'pc', offer.id)).state
        wolf, ally = (row.source.actor_id for row in after.reinforcements)
        self.assertIsNone(destroy_undead_kind(after, wolf))
        self.assertIs(destroy_undead_kind(after, ally), PcMagicTaskKind.DESTROY_UNDEAD)
        self.assertNotIn(ally, before.source.npc_activation_order)

    def test_dynamic_search_exports_an_exact_replay_and_process_result(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(DESTROY, count=1, initial_range='short',
            undead_creatures=[undead('generated-npc:1', form='skeleton')])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command, result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.undead_creatures, command.request.battlefield.undead_creatures)
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request, workers=2, batch_size=1))

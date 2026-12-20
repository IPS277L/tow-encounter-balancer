"""Initial timed spell facts use live battle owners, clocks and JSON replay."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_hammerhand_lifetime_native import hammerhand_scene
from tests.integration.test_hammerhand_npc_native import npc_hammerhand_scene
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import ConditionImpactSpec, DamageImpactSpec
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_illusion_spell_models import ROBE_RULE_ID, glittering_robe_effects
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof, initial_pc_melee_state, pc_melee_proof_event
from towr.domain.pc_ongoing_lifetime_models import active_hammerhand_effect
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import OpposedSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def seed(spell, actor, *, potency=3, turns=2, identifier='initial:spell', access=()):
    return PcInitialSpellSeed(identifier, spell.value, actor, potency, (actor,), 'gm:previous-release',
        access, remaining_turns=turns)


def with_initial(source, *spells):
    return replace(source, ongoing_spells=tuple(row.bind(source) for row in spells))


def attacks(battle, actor):
    return tuple(step for step in battle.steps if type(proof := pc_melee_proof_event(step.proof)) is PcAttackProof
        and proof.request.actor_id == actor)


class InitialTimedSpellTests(PcPreparedAssertions, TestCase):
    def test_hammerhand_keeps_potency_and_counts_first_own_turn(self):
        source = hammerhand_scene(rounds=2)
        member, = source.party
        member = replace(member, talents=(*member.talents,paid_talent(TalentId.MAGIC_RESISTANCE)),
            wizard=replace(member.wizard,memorised_spells=()))
        source = with_initial(replace(source,party=(member,)), seed(PcSpellId.HAMMERHAND,'pc1'))
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        first, second = attacks(battle,'pc1')
        first_proof, second_proof = map(pc_melee_proof_event,(first.proof,second.proof))
        impact = first_proof.request.kernel_request.attack.impact_spec
        self.assertIs(type(impact),DamageImpactSpec)
        self.assertTrue(impact.magical_source)
        self.assertEqual(impact.damage.base, 5)
        self.assertEqual(first_proof.weapon_intent.hammerhand_effect.potency, 2)
        self.assertIs(type(second_proof.request.kernel_request.attack.impact_spec),ConditionImpactSpec)
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assert_same(source, factory=lambda _: PrefixDice(()))

        suppressed = with_initial(source, seed(PcSpellId.HAMMERHAND,'pc1',turns=1))
        self.assertIsNone(active_hammerhand_effect(initial_pc_melee_state(suppressed),'pc1'))

    def test_hammerhand_uses_strongest_source_until_its_own_expiry(self):
        source = hammerhand_scene(rounds=3)
        member, = source.party
        source = replace(source,party=(replace(member,wizard=replace(member.wizard,memorised_spells=())),))
        source = with_initial(source,seed(PcSpellId.HAMMERHAND,'pc1',potency=4,turns=1,identifier='strong'),
            seed(PcSpellId.HAMMERHAND,'pc1',potency=2,turns=2,identifier='weak'))
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        values = [active_hammerhand_effect(step.source,'pc1') for step in attacks(battle,'pc1')]
        self.assertEqual([None if effect is None else effect.potency for effect in values], [4,2,None])

    def test_spell_recast_keeps_a_separate_live_hammerhand_source(self):
        from tests.integration.test_spatial_miscast_native import BattleDice, scene
        from tests.integration.test_spell_recast_native import RECAST, effects
        from towr.domain.pc_formal_buff_models import active_formal_effects
        from towr.domain.pc_spell_recast_models import PcMiscastRecastTarget

        source = hammerhand_scene(rounds=3,reason=6,willpower=9)
        declaration = PcMiscastRecastTarget('pc1','hammerhand','gm:repeat',('pc1',))
        source = replace(source,facts=scene().facts,
            battlefield=replace(scene().battlefield,miscast_recast_targets=(declaration,)))
        battle = run_pc_melee_scenario(source,BattleDice((3,4,4,4,4,4),casting=(9,9,9,9,9,1)))
        repeated, = effects(battle,RECAST)
        active = active_formal_effects(repeated.state,PcSpellId.HAMMERHAND,'pc1')
        self.assertEqual([effect.potency for effect in active],[6,1])
        self.assertEqual(active_hammerhand_effect(repeated.state,'pc1'),active[0])
        self.assertEqual([effect.potency for effect in
            active_formal_effects(battle.state,PcSpellId.HAMMERHAND,'pc1')],[6])

    def test_allied_npc_uses_initial_hammerhand_without_fate_or_armour(self):
        source = npc_hammerhand_scene(allied=True)
        ally, = source.npc_allies
        npc = ally.definition.generated_components
        npc = replace(npc,wizard=replace(npc.wizard,memorised_spells=()))
        source = replace(source,npc_allies=(npc.participant('ally:mage',side=ally.state.side),),max_rounds=2)
        plain = initial_pc_melee_state(source)
        source = with_initial(source,seed(PcSpellId.HAMMERHAND,'ally:mage',turns=1))
        self.assertEqual(initial_pc_melee_state(source).enemy('ally:mage').state.current_resilience,
            plain.enemy('ally:mage').state.current_resilience)
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        first, second = attacks(battle,'ally:mage')
        self.assertEqual(pc_melee_proof_event(first.proof).weapon_intent.hammerhand_effect.potency,3)
        self.assertIsNone(pc_melee_proof_event(second.proof).weapon_intent.hammerhand_effect)
        self.assertFalse(completed_casting_proofs(battle.state.history))

    def test_initial_robe_blocks_real_stealth_before_its_first_turn(self):
        from tests.integration.test_perception_native import KEEN, perception_source
        from towr.domain.pc_perception_models import PcPerceptionProof
        from towr.domain.turn_models import CombatSide

        source = scenario_for(command_for(PcSpellId.GLITTERING_ROBE,count=1,initial_range='close'))
        member, = source.party
        member = replace(member,pc=replace(member.pc,stealth=4),
            wizard=replace(member.wizard,memorised_spells=()))
        original, = source.enemies
        npc = replace(original.definition.generated_components,initiative=4,awareness=5,talents=KEEN,
            perception=perception_source('pc'))
        source = replace(source,party=(member,),enemies=(npc.participant(original.state.actor_id),),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION),
            facts=replace(source.facts,no_ambush=False))
        source = with_initial(source,seed(PcSpellId.GLITTERING_ROBE,'pc',turns=1))
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        observation, = (pc_melee_proof_event(row.proof) for row in battle.steps
            if type(pc_melee_proof_event(row.proof)) is PcPerceptionProof)
        self.assertEqual(observation.result.opposition_test.trace.initial_values,())
        self.assertIn(ROBE_RULE_ID,observation.result.opposition_test.trace.applied_rule_ids)
        self.assertFalse(glittering_robe_effects(battle.state,'pc'))

    def test_initial_npc_robe_wins_a_real_incoming_tie(self):
        source = npc_hammerhand_scene(allied=False)
        member, = source.party
        member = replace(member,pc=replace(member.pc,weapon_skill=1,brawn=2))
        original, = source.enemies
        npc = original.definition.generated_components
        npc = replace(npc,wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=()))
        source = replace(source,party=(member,),enemies=(npc.participant('minion1'),),max_rounds=1)
        source = with_initial(source,seed(PcSpellId.GLITTERING_ROBE,'minion1',turns=1))
        first, = attacks(run_pc_melee_scenario(source,PrefixDice((1,)*25)),'pc1')
        tie = pc_melee_proof_event(first.proof).request.kernel_request.attack.tie_break
        self.assertIs(tie.winner,OpposedSide.OPPONENT)
        self.assertIn(ROBE_RULE_ID,tie.rule_id)

    def test_dispel_ends_the_initial_robe_and_preserves_a_separate_source(self):
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        source = npc_hammerhand_scene(allied=False)
        member, = source.party
        member = replace(member,talents=(free_dispeller(),),pc=replace(member.pc,reason=5,willpower=9))
        original, = source.enemies
        npc = original.definition.generated_components
        npc = replace(npc,wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=()))
        source = replace(source,party=(member,),enemies=(npc.participant('minion1'),),max_rounds=1)
        source = with_initial(source,seed(PcSpellId.GLITTERING_ROBE,'minion1',turns=1,access=('pc1',)),
            seed(PcSpellId.GLITTERING_ROBE,'minion1',turns=2,identifier='separate'))
        battle = run_pc_melee_scenario(source,PrefixDice((1,)*5+(10,)*25))
        step, = (row for row in battle.steps if type(pc_melee_proof_event(row.proof)) is PcOngoingDispelCommitProof)
        self.assertTrue(pc_melee_proof_event(step.proof).result.ended)
        self.assertEqual(len(glittering_robe_effects(step.source,'minion1')),2)
        self.assertEqual(glittering_robe_effects(step.state,'minion1'),
            source.ongoing_spells[1].instance.execution.follow_ups)
        self.assertFalse(completed_casting_proofs(battle.state.history))

    def test_dispeller_cannot_select_an_expired_timed_source(self):
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof, build_ongoing_dispel_test
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.turn_models import CombatSide

        source = npc_hammerhand_scene(allied=False)
        member, = source.party
        member = replace(member,talents=(free_dispeller(),),pc=replace(member.pc,reason=5,willpower=9))
        original, = source.enemies
        npc = original.definition.generated_components
        npc = replace(npc,wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=()))
        source = replace(source,party=(member,),enemies=(npc.participant('minion1'),),max_rounds=1,
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,
                ambushing_side=CombatSide.OPPOSITION),
            facts=replace(source.facts,no_ambush=False,can_leave_zone=True))
        source = with_initial(source,seed(PcSpellId.GLITTERING_ROBE,'minion1',turns=1,access=('pc1',)))
        self.assertTrue(glittering_robe_effects(initial_pc_melee_state(source),'minion1'))
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        attack, = attacks(battle,'pc1')
        self.assertFalse(glittering_robe_effects(attack.source,'minion1'))
        self.assertFalse(any(type(pc_melee_proof_event(step.proof)) is PcOngoingDispelCommitProof
            for step in battle.steps))
        with self.assertRaisesRegex(ValueError,'spell instance is absent or already ended'):
            build_ongoing_dispel_test(attack.source,'initial:spell')

    def test_dynamic_requires_all_lore_sources_and_roundtrips_timed_facts(self):
        document = generated_ward_document()
        magic = document['search_space']['allowed_magic_sources'][1]['magic']
        magic['lores'] = ['battle_magic','illusion']
        document['ongoing_spells'][0].update(recipient_ids=['generated-npc:2'],spell='hammerhand',
            potency=3,remaining_turns=2)
        document['ongoing_spells'].append(dict(document['ongoing_spells'][0],
            instance_id='ward:robe',spell='glittering_robe'))
        request = parse_dynamic_encounter_request(json.dumps(document)).request
        rng = Random(31)
        composition = tuple(request.sample_npc(rng,index=index) for index in range(2))
        source = request.scenario(composition,'initial-timed')
        replay = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request
        self.assertEqual(replay.scenario,source)
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in source.ongoing_spells),
            request.ongoing_spells)
        initial = initial_pc_melee_state(source)
        self.assertTrue(glittering_robe_effects(initial,'generated-npc:2'))
        self.assertIsNotNone(active_hammerhand_effect(initial,'generated-npc:2'))
        caster = composition[1]
        for _ in range(5):
            caster = request.space.mutate(caster,rng,required_lores=request._required_magic_lores(1))
            self.assertTrue({'battle_magic','illusion'}.issubset(caster.wizard.lores))
        request.scenario((composition[0],caster),'initial-timed-mutated')
        magic['lores'].remove('illusion')
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))

    def test_prepared_sequential_and_process_replay_preserve_timed_sources(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        source = hammerhand_scene(rounds=2)
        source = with_initial(source,seed(PcSpellId.HAMMERHAND,'pc1',turns=1))
        request = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request
        sequential = run_pc_melee_simulation(request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
        self.assertEqual(sequential.records[0].magic_counts[0].spell_casts,0)

    def test_invalid_remaining_turns_and_foreign_recipients_are_rejected(self):
        for value in (None,0,4,True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                seed(PcSpellId.HAMMERHAND,'pc1',turns=value)
        with self.assertRaises(ValueError):
            seed(PcSpellId.OAKEN_SHIELD,'pc1')
        with self.assertRaises(ValueError):
            replace(seed(PcSpellId.GLITTERING_ROBE,'pc1'),recipient_ids=('pc1','ally'))

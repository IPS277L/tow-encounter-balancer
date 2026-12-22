"""Zone resistance, burial clock, paid release and source-bound replays."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.npc_roster_models import NpcProtectionProfile
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeOutcome
from towr.domain.pc_pit_of_despair_models import PcPitDeadline, PcPitRelease, active_pit_burials
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import InlineProfile, Skill
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def pit_scenario(*, deadline=None, rounds=1, count=1):
    scene = {} if deadline is None else dict(pit_death_after_rounds=deadline)
    source = scenario_for(command_for(PcSpellId.PIT_OF_DESPAIR,initial_range='long',count=count,**scene))
    wizard = source.party[0]
    wizard = replace(wizard,pc=replace(wizard.pc,reason=4),talent_facts=replace(wizard.talent_facts,reason=4))
    return replace(source,party=(wizard,),max_rounds=rounds)


class PitOfDespairTests(PcPreparedAssertions, TestCase):
    def test_npc_cast_buries_both_side_members_and_they_can_use_their_voices(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_golden_voice_native import voice_battle
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
        from towr.domain.turn_models import CombatSide

        source = voice_battle()
        npc = mage()
        npc = replace(npc,reason=4,willpower=10,wizard=replace(npc.wizard,lores=('battle_magic',),
            memorised_spells=(PcSpellId.PIT_OF_DESPAIR,)))
        source = replace(source,enemies=(npc.participant('minion1'),),
            facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True,no_ambush=False),
            battlefield=PcBattlefieldSpec(Range.LONG,Range.LONG,ambushing_side=CombatSide.OPPOSITION))
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1)))
        self.assertEqual(tuple(row.actor_id for row in active_pit_burials(result.state)),('pc1','ally'))
        cast, = completed_casting_proofs(result.state.history)
        self.assertEqual(cast.actor_id,'minion1')
        self.assertIsNone(cast.glorious)
        voices = [row for row in result.state.history if type(row) is PcGoldenVoiceProof]
        self.assertEqual([row.actor_id for row in voices if row.receipt is not None],['pc1','ally'])

    def test_deadline_is_paid_from_the_round_clock_and_is_optional(self):
        for deadline in (None,1):
            source = pit_scenario(deadline=deadline,rounds=2)
            result = run_pc_melee_scenario(source,Constant(1))
            cast, = [row for row in completed_casting_proofs(result.state.history)
                if row.spell_id is PcSpellId.PIT_OF_DESPAIR]
            self.assertEqual(cast.targets.selected_target_id,source.facts.zone_id+':zone:2')
            actor = 'generated-npc:1'
            death = [step for step in result.steps if type(step.proof) is PcPitDeadline]
            self.assertFalse(any(type(step.proof) is PcAttackProof and step.proof.request.actor_id == actor
                for step in result.steps))
            if deadline is None:
                self.assertEqual(tuple(row.actor_id for row in active_pit_burials(result.state)),(actor,))
                self.assertIs(result.outcome,PcMeleeOutcome.ROUND_LIMIT)
                self.assertFalse(death)
            else:
                step, = death
                self.assertEqual(step.source.round_state.round_number,2)
                self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
                self.assertEqual(result.state.enemy(actor).state.injury.wounds,0)
                self.assertEqual(result.state.enemy(actor).state.injury.defeat_cause.rule_id,
                    'RULE-SPELL-002:pit-of-despair')
                with self.assertRaises((ValueError,TypeError)):
                    complete_pc_melee_step(step.source,replace(step.proof,burial=replace(step.proof.burial,round_number=2)))

    def test_successful_athletics_falls_prone_and_can_dig_out_ally(self):
        source = pit_scenario(count=2)
        first, second = source.enemies
        rescue = replace(second.definition.generated_components,agility=6,athletics=6,brawn=5)
        source = replace(source,enemies=(first,rescue.participant(second.state.actor_id)))
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1,10,10)+(1,)*25))
        checks = [step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.PIT_RESISTANCE]
        self.assertEqual([step.proof.result.effective_successes for step in checks],[0,5])
        self.assertTrue(checks[1].state.enemy(second.state.actor_id).state.injury.conditions.has(Condition.PRONE))
        release, = (step for step in result.steps if type(step.proof) is PcPitRelease)
        self.assertEqual(release.proof.actor_id,second.state.actor_id)
        self.assertEqual(release.proof.burial.actor_id,first.state.actor_id)
        self.assertTrue(release.proof.test.succeeded)
        self.assertTrue(release.state.round_state.active_turn.action_slots[0].closed)
        self.assertFalse(active_pit_burials(result.state))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(release.state,release.proof)

    def test_monstrosity_escapes_by_spending_turn_without_a_fake_test(self):
        source = magic_scenario(reason=4,willpower=10,rounds=1,enemies=1,
            spells=(PcSpellId.PIT_OF_DESPAIR,),lores=('battle_magic',))
        original, = source.enemies
        profile = NpcProtectionProfile('RULE-TEST-002',Skill.ATHLETICS,InlineProfile(1,5))
        monster = replace(original,definition=replace(original.definition,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:fixture-monster'),
            protection=(profile,)))
        source = replace(source,enemies=(monster,),battlefield=pit_scenario(deadline=1).battlefield,
            facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True))
        result = run_pc_melee_scenario(source,Constant(1))
        release, = (step for step in result.steps if type(step.proof) is PcPitRelease)
        self.assertTrue(release.proof.burial.monstrosity)
        self.assertIsNone(release.proof.test)
        self.assertFalse(active_pit_burials(result.state))
        self.assertEqual(result.executed_actions,2)

    def test_deadline_round_trips_into_prepared_and_process_replay(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        source = pit_scenario(deadline=1,rounds=2)
        request = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request
        self.assertEqual(request.scenario,source)
        self.assert_same(source,factory=lambda seed: Constant(1))
        self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))

    def test_pit_death_uses_morr_contact_without_destroying_body(self):
        from tests.unit.test_faith_morr_death import protection, released
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.injury_models import CharacterInjuryState
        from towr.domain.pc_pit_of_despair_models import MorrPitDeath

        result = run_pc_melee_scenario(pit_scenario(deadline=1,rounds=2),Constant(1))
        deadline, = (row for row in result.state.history if type(row) is PcPitDeadline)
        death, = (row for row in result.state.history if type(row) is PcMagicEffectProof
            and row.task.kind is PcMagicTaskKind.DEATH)
        body = CharacterInjuryState()
        ledger = protection(body,target_id=death.task.target_id)
        held = append_morr_mortality(ledger,MorrPitDeath(deadline,death.task,body))
        self.assertFalse(held.dead)
        self.assertFalse(held.body_destroyed)
        self.assertEqual(len(held.pending_causes),1)
        self.assertTrue(append_morr_mortality(held,released(held.current_contact)).dead)

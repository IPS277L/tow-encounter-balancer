"""One actual Recover and post-benefit command, with native/cold evidence."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import free_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.pc_hold_line_models import PcHoldLineIntentProof,PcHoldLineProof
from towr.domain.pc_melee_result_models import PcMeleeStep,initial_pc_melee_state,pc_melee_proof_event
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_hold_line_execution import resolve_pc_hold_line
from towr.rules.test_resolution import RerollAllFailures


def hold_battle(*,npc_holder=False,ally=False):
    source=automatic_source(pc_count=3,enemy_count=3 if npc_holder else 1,rounds=2)
    talent=(free_talent(TalentId.HOLD_THE_LINE),)
    if npc_holder:
        holder=replace(npc(),weapon_skill=1,strength=1,melee=2,fellowship=5,leadership=4,
            talents=talent,talent_facts=TalentOwnerFacts(fellowship=5))
        source=replace(source,enemies=(holder.participant('minion1'),*source.enemies[1:]))
    else:
        holder=source.party[0]
        holder=replace(holder,pc=replace(holder.pc,weapon_skill=1,strength=1,melee=1,
            fellowship=5,leadership=4),talents=talent,talent_facts=TalentOwnerFacts(fellowship=5))
        source=replace(source,party=(holder,*source.party[1:]))
    if ally:
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        friend=npc().participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
            MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True))
        source=replace(source,npc_allies=(friend,),enemy_target_priority=(*source.enemy_target_priority,'ally'),
            npc_defeat_decisions=decisions)
    return source


def commands(result):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcHoldLineProof)


def first_hold(source,rng,*,before=None,first_round_only=False):
    """Stop only after a genuine owner-admitted command continuation."""
    from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
    rows=[]
    class Reached(Exception):pass
    def consume(state,proof):
        if first_round_only and state.round_state.round_number!=1:
            raise AssertionError('the actual first-round command was not reached')
        step=complete_pc_melee_step(state,proof)
        rows.append(step)
        if type(pc_melee_proof_event(step.proof)) is PcHoldLineProof:raise Reached
        return step.state
    def terminal(state,reason):raise AssertionError(('expected actual Hold the Line',reason))
    try:_run_pc_melee_loop(initial_pc_melee_state(source) if before is None else before,rng,consume,terminal)
    except Reached:return rows[-1]


class HoldTheLineNativeTests(PcPreparedAssertions,TestCase):
    def test_one_standard_action_post_benefit_test_zero_success_and_cold_replay(self):
        result=run_pc_melee_scenario(hold_battle(),ScriptedD10([10]*200))
        self.assertIsNone(result.unsupported)
        self.assertEqual(result.executed_actions,8)
        intent=next(step for step in result.steps if type(step.proof) is PcHoldLineIntentProof)
        command,=commands(result)
        proof=command.proof
        self.assertTrue(intent.source.participant('pc1').injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(command.source.participant('pc1').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(proof.result.leadership.trace.rolled_dice,5)
        self.assertEqual(proof.result.leadership.effective_successes,0)
        self.assertEqual(proof.result.affected_actor_ids,())
        self.assertEqual(command.source.round_state,command.state.round_state)
        self.assertEqual(proof.result.source_request.standard_recover.round_state,command.source.round_state)
        self.assertEqual(result.state.faith_actors,())
        self.assertEqual(result.state.faith_combat_steps,())
        # A paid price may change utilities after reservation. The already
        # committed Attack must survive without selecting a new Recover.
        from unittest.mock import patch
        from towr.domain.pc_hold_line_models import selected_pc_hold_line
        from towr.domain.turn_models import CombatActionKind
        attack_frame=next(step.state for step in result.steps
            if step.state.round_state.active_turn is not None
            and step.state.round_state.active_turn.actor_id=='pc1'
            and step.state.round_state.active_turn.action_slots
            and not step.state.round_state.active_turn.action_slots[-1].closed
            and step.state.round_state.active_turn.action_slots[-1].declaration.kind is CombatActionKind.ATTACK)
        with patch('towr.domain.pc_hold_line_models._talent',side_effect=AssertionError('cannot reselect a paid action')):
            self.assertFalse(selected_pc_hold_line(attack_frame))
        state=initial_pc_melee_state(result.source)
        for step in result.steps:state=PcMeleeStep(state,step.proof).state
        self.assertEqual(state,result.state)
        for step in (intent,command):
            self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)
            with self.assertRaises((ValueError,TypeError)):PcMeleeStep(step.state,step.proof)

    def test_positive_real_leadership_removes_ordered_pc_and_allied_npc_bodies(self):
        result=run_pc_melee_scenario(hold_battle(ally=True),ScriptedD10([10]*300))
        command,=commands(result)
        proof=resolve_pc_hold_line(command.source,ScriptedD10([1]*5),RerollAllFailures())
        step=PcMeleeStep(command.source,proof)
        self.assertEqual(proof.result.affected_actor_ids,('pc2','pc3','ally'))
        self.assertTrue(command.source.enemy('ally').state.injury.conditions.has(Condition.STAGGERED))
        for actor in ('pc2','pc3'):
            self.assertFalse(step.state.participant(actor).injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(step.state.enemy('ally').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertFalse(hasattr(step.state.enemy('ally').state,'fate'))

    def test_generated_opposition_uses_actual_leadership_without_pc_fate(self):
        result=run_pc_melee_scenario(hold_battle(npc_holder=True),ScriptedD10([10]*500))
        command,=commands(result)
        self.assertEqual(command.proof.actor_id,'minion1')
        self.assertIsNone(command.proof.decline)
        self.assertIsNone(command.proof.glorious)
        proof=resolve_pc_hold_line(command.source,ScriptedD10([1]*5),RerollAllFailures())
        step=PcMeleeStep(command.source,proof)
        self.assertEqual(proof.result.affected_actor_ids,('minion2','minion3'))
        self.assertTrue(all(not step.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED)
            for actor in proof.result.affected_actor_ids))
        self.assertEqual(result.executed_actions,12)

    def test_actual_champion_recipient_keeps_its_character_body_metadata(self):
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.pc_npc_champion_models import npc_champion_body
        source=hold_battle(ally=True)
        friend=replace(npc(),injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)
        source=replace(source,npc_allies=(friend.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            npc_defeat_decisions=tuple(row for row in source.npc_defeat_decisions if row.target_id!='ally'))
        command=first_hold(source,ScriptedD10([10]*300))
        proof=resolve_pc_hold_line(command.source,ScriptedD10([1]*5),RerollAllFailures())
        step=PcMeleeStep(command.source,proof)
        self.assertIn('ally',proof.result.affected_actor_ids)
        self.assertFalse(npc_champion_body(step.state,'ally').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(step.state.npc_champions,step.source.npc_champions)

    def test_real_full_creature_arrival_prepares_its_actual_leadership_profile(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.faith_creature_source_models import FullCreatureSource,CreatureCharacteristics,CreatureSkills
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.pc_hold_line_models import hold_line_leadership_test
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.test_models import TestProfile
        from towr.domain.weapon_inventory_models import WeaponGrip
        source=reinforcement_source()
        context=source.battlefield.faith_context
        generated=npc()
        description=generated.participant('complete').definition
        description=replace(description,id='authored:command-body',source_rule_id='authored:command-body',
            generated_components=None,attacks=description.attacks[:1],talents=(free_talent(TalentId.HOLD_THE_LINE),),
            talent_facts=TalentOwnerFacts(fellowship=5))
        creature=FullCreatureSource(context.gm_confirmation_id,
            CreatureCharacteristics(3,3,4,3,3,3,3,5),
            CreatureSkills(4,4,3,3,3,3,3,3,3,3,4,3,3,3,4,3),MovementSpeed.NORMAL,
            description,generated.weapons,generated.armour,(),None,False,False,
            usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        offer=context.miracle_offers[0]
        spec=replace(offer.reinforcements[1],npc=creature)
        offer=replace(offer,reinforcements=(spec,))
        source=replace(source,battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        paid=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=paid.reinforcements[0].source.actor_id
        request=hold_line_leadership_test(paid,actor,'actual:arrival:leadership')
        self.assertEqual(request.profile,TestProfile(5,4))
        self.assertFalse(hasattr(paid.reinforcements[0].snapshot.state,'fate'))

    def test_compiled_path_keeps_identical_proofs_rng_and_observations(self):
        self.assert_same(hold_battle(),lambda seed:ScriptedD10([10]*200))

    def test_base_close_npc_benefit_has_real_bank_and_honest_no_test_settlement(self):
        source=hold_battle(ally=True)
        source=replace(source,party=(source.party[0],),pc_activation_order=('pc1',),
            enemy_target_priority=('pc1','ally'))
        step=first_hold(source,ScriptedD10([1]+[10]*200))
        self.assertIsNone(step.proof.result,'the base Recover already removed the only eligible ally')
        self.assertFalse(step.source.enemy('ally').state.injury.conditions.has(Condition.STAGGERED))
        self.assertIsNone(step.proof.decline)
        self.assertIsNone(step.proof.glorious)
        self.assertEqual(step.source.round_state,step.state.round_state)

    def test_actual_fate_and_honour_leadership_are_consumed_once(self):
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        from towr.domain.test_models import Skill
        from towr.domain.oath_context_models import OathBattleContext
        from towr.domain.pc_oath_models import actor_oath
        for mode in ('fate','honour'):
            with self.subTest(mode=mode):
                source=hold_battle()
                member=source.party[0]
                member=replace(member,fate_policy=PcFatePolicy.CONFIGURED if mode=='fate' else PcFatePolicy.DECLINE_OPTIONAL_FATE,
                    glorious_policy=PcGloriousPolicy((Skill.LEADERSHIP,),0,0) if mode=='fate' else None)
                if mode=='honour':
                    member=replace(member,talents=(*member.talents,free_talent(TalentId.QUESTING_VOW),
                        free_talent(TalentId.BLESSINGS_OF_THE_LADY)),
                        oath_context=OathBattleContext('gm:command-oath',True,combat_tests_fulfil_oath_confirmed=True))
                source=replace(source,party=(member,*source.party[1:]))
                command=first_hold(source,ScriptedD10([10]*300))
                proof=resolve_pc_hold_line(command.source,ScriptedD10([1]*5),RerollAllFailures())
                step=PcMeleeStep(command.source,proof)
                if mode=='fate':
                    # Initial successes are already enough, so exercise the actual paid receipt above.
                    self.assertIsNotNone(command.proof.glorious)
                    self.assertEqual(len(command.state.participant('pc1').fate.spends),1)
                    self.assertEqual(PcMeleeStep(*deepcopy((command.source,command.proof))).state,command.state)
                else:
                    self.assertFalse(actor_oath(step.state,'pc1').honour.available)
                    self.assertEqual(len(actor_oath(step.state,'pc1').honour_uses),1)
                self.assertTrue(proof.result.affected_actor_ids)

    def test_genuine_protected_ally_keeps_command_removal_and_faith_journal(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand,PcMeleePolicy
        from towr.domain.faith_morr_hold_line_models import MorrHoldLineRecovery
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        source=patient_scene(enemy_count=1)
        priest,patient=source.party
        patient=replace(patient,pc=replace(patient.pc,weapon=PcMeleeWeapon.STAFF),
            combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
        helper=replace(patient,actor_id='helper',fate=replace(patient.fate,actor_id='helper'),
            defeat_decisions=tuple(replace(row,attacker_id='helper') for row in patient.defeat_decisions),
            pc=replace(patient.pc,id='helper-profile',weapon_skill=6,strength=6,melee=6))
        commander=replace(patient,actor_id='commander',fate=replace(patient.fate,actor_id='commander'),
            defeat_decisions=tuple(replace(row,attacker_id='commander') for row in patient.defeat_decisions),
            pc=replace(patient.pc,id='commander-profile',weapon_skill=1,strength=1,melee=1,fellowship=5,leadership=4),
            talents=(free_talent(TalentId.HOLD_THE_LINE),),talent_facts=TalentOwnerFacts(fellowship=5),
            policy=PcMeleePolicy.AUTOMATIC_COMBAT)
        source=replace(source,party=(priest,helper,patient,commander),
            pc_activation_order=('pc','helper','patient','commander'),
            enemy_target_priority=('patient','helper','commander','pc'))
        source=replace(source,enemies=(npc().participant('minion1'),))
        command=first_hold(source,ScriptedD10([10]*300),before=paid_patient(source),first_round_only=True)
        proof=resolve_pc_hold_line(command.source,ScriptedD10([1]*5),RerollAllFailures())
        step=complete_pc_melee_step(command.source,proof)
        self.assertIs(type(step.proof),PcFaithCombatProof)
        self.assertIn('patient',proof.result.affected_actor_ids)
        ledger=next(row for row in step.state.morr_protections if row.target_id=='patient')
        self.assertIs(type(ledger.entries[-1]),MorrHoldLineRecovery)
        self.assertEqual(ledger.state,step.state.participant('patient').injury)
        self.assertFalse(ledger.state.conditions.has(Condition.STAGGERED))

    def test_completion_cannot_skip_actual_test_replace_source_or_reuse_intent(self):
        result=run_pc_melee_scenario(hold_battle(),ScriptedD10([10]*200))
        command,=commands(result)
        altered_source=deepcopy(command.proof)
        object.__setattr__(altered_source,'source',command.proof.intent.source)
        for altered in (replace(command.proof,result=None),altered_source):
            with self.subTest(altered=type(altered)),self.assertRaises((ValueError,TypeError)):
                PcMeleeStep(command.source,altered)
        intent=command.proof.intent
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(command.source,intent)


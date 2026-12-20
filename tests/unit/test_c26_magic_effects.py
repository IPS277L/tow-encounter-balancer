"""Real typed Magic effects at explicit prepared boundaries, without fake history."""
from dataclasses import dataclass,replace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import paid_talent
from tests.unit.test_c25_allied_npc_native import ally_npc,allied_source
from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,CharacterWoundType,ProfileInjuryState,ProfileDirectDeathCause
from towr.domain.magic_models import WizardMagicState,MiscastTableEntryId
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_magic_actor_models import actor_magic_state,actor_magic_update
from towr.domain.pc_magic_source_models import PcWizardProfile,PcSpellId
from towr.domain.pc_magic_models import (
    PcMagicPending,PcMagicEffectProof,PcMagicCleanupProof,PcNpcMagicRecoverProof,
    build_magic_effect,project_pc_magic_step,build_pc_casting_request,guarded_casting_test,
    complete_pc_casting,spell_choice,npc_magic_recover_request,_npc_magic_recovered_injury,
    _miscast_tasks_for_state,
)
from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
from towr.domain.pc_melee_result_models import PcMeleeState,initial_pc_melee_state,PcWoundCompletionProof
from towr.domain.pc_npc_champion_models import npc_champion_body,npc_champion_wound_completion,project_npc_champion_step
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import (
    CombatTurnStartRequest,CombatActionDeclaration,CombatActionKind,ImproviseKind,
    CombatActionSlotRequest,ActionSlotGrant,CombatSide,
)
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult,FixedCharacterWoundLifecycleCompletionResult
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
from towr.rules.test_resolution import resolve_test,RerollAllFailures
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


@dataclass(frozen=True)
class Boundary:
    base:object
    party:tuple
    enemies:tuple
    round_state:object
    npc_magic:tuple
    npc_champions:tuple
    history:tuple=()
    pending:tuple=()
    pending_wound:object=None
    pending_actor_id:str|None=None
    magic_pending:object=None
    magic_modifiers:tuple=()
    magic_notes:tuple=()

    participant=PcMeleeState.participant
    enemy=PcMeleeState.enemy
    live_party=PcMeleeState.live_party
    live_enemies=PcMeleeState.live_enemies
    exited_npc_ids=PcMeleeState.exited_npc_ids

    def __getattr__(self,name):return getattr(self.base,name)


def boundary(*,champion=False,hostile=False,magic=True):
    """Healthy source first; mutable observations below have no invented journal."""
    npc=ally_npc(champion=champion)
    if magic:
        npc=replace(npc,reason=2,willpower=5,
            wizard=PcWizardProfile('human',1,('elementalism',),(PcSpellId.LIGHTNING_BLAST,),True),
            talents=(paid_talent(TalentId.WIZARD),))
    if hostile:
        source=make_pc_melee_scenario()
        source=replace(source,enemies=(npc.participant('minion1'),))
        actor='minion1'
    else:
        source=allied_source(ally=npc,ally_first=True)
        actor='ally'
    source=replace(source,facts=replace(source.facts,daylight_confirmed=True))
    state=initial_pc_melee_state(source)
    return Boundary(state,state.party,state.enemies,state.round_state,state.npc_magic,state.npc_champions),actor


def start(state,actor,kind=CombatActionKind.IMPROVISE):
    clock=state.round_state
    if actor in state.source.enemy_activation_order:
        clock=replace(clock,completed_turn_entity_ids=state.source.player_activation_order)
    clock=start_combat_turn(CombatTurnStartRequest('boundary:start',clock,actor)).state
    declaration=(CombatActionDeclaration(kind,improvise_kind=ImproviseKind.SPELL,
        improvise_approach_id='elementalism') if kind is CombatActionKind.IMPROVISE else CombatActionDeclaration(kind))
    clock=reserve_combat_action_slot(CombatActionSlotRequest('boundary:reserve',clock,actor,
        declaration,ActionSlotGrant.STANDARD)).state
    return replace(state,round_state=clock)


def task_boundary(state,actor,target,kind,*,value=0):
    task=PcMagicTask('boundary:effect:'+target,kind,target,value,
        MiscastTableEntryId.EAR_DAMAGE if kind is PcMagicTaskKind.FIXED_EARS else None)
    return replace(state,magic_pending=PcMagicPending(actor,'boundary:magic',(task,)))


def apply_effect(state,values=()):
    rng=ScriptedD10(values);proof=build_magic_effect(state,rng);rng.assert_exhausted()
    return project_pc_magic_step(state,proof),proof


class CommonMagicEffectTests(TestCase):
    def test_npc_casting_targets_actual_other_side_and_has_no_pc_fate(self):
        for hostile in (False,True):
            with self.subTest(hostile=hostile):
                state,actor=boundary(hostile=hostile)
                state=start(state,actor)
                request=build_pc_casting_request(state)
                rng=ScriptedD10((1,1))
                test=resolve_test(guarded_casting_test(request.casting_request),rng,decisions=RerollAllFailures())
                rng.assert_exhausted()
                proof=complete_pc_casting(state,test,None,None)
                target='pc' if hostile else 'minion1'
                self.assertEqual(tuple(t.target_id for t in proof.targets.targets),(target,))
                self.assertIsNone(proof.fate_decline)
                self.assertIsNone(proof.glorious)
                after=project_pc_magic_step(state,proof)
                self.assertEqual(after.party,state.party)
                self.assertEqual(after.magic_pending.tasks[0].target_id,target)
                self.assertEqual(actor_magic_state(after,actor).casting_successes,0)
                with self.assertRaises(ValueError):project_pc_magic_step(state,replace(proof,fate_decline=object()))

    def test_damage_to_pc_and_champion_uses_actual_character_roll_and_completion(self):
        for target in ('pc','ally'):
            with self.subTest(target=target):
                state,actor=boundary(champion=True)
                state=task_boundary(state,'minion1',target,PcMagicTaskKind.DAMAGE,value=99)
                after,proof=apply_effect(state,(1,))
                self.assertIs(type(proof.result),CharacterWoundLifecycleRollResult)
                self.assertEqual(proof.result.wound_result.subject_type,
                    CharacterWoundType.PLAYER if target=='pc' else CharacterWoundType.CHAMPION)
                self.assertEqual(after.pending_actor_id,target)
                self.assertIs(after.pending_wound,proof.result)
                self.assertIsNone(proof.decision)
                if target=='ally':
                    request=npc_champion_wound_completion(after)
                    completed=complete_character_wound_lifecycle(request)
                    final=project_npc_champion_step(after,PcWoundCompletionProof(completed,None))
                    self.assertEqual(len(npc_champion_body(final,target).daily_wounds.receipts),1)
                    self.assertIsNone(final.pending_wound)

    def test_profile_internal_damage_uses_real_gm_outcome_without_self_attacker(self):
        for hostile in (False,True):
            state,actor=boundary(hostile=hostile)
            state=task_boundary(state,actor,actor,PcMagicTaskKind.RANDOM_WOUND)
            after,proof=apply_effect(state)
            self.assertIs(type(after.enemy(actor).state.injury),ProfileInjuryState)
            self.assertTrue(after.enemy(actor).state.injury.defeated)
            self.assertIsNone(proof.decision)
            self.assertIs(proof.gm_disposition,NpcDefeatDisposition.KNOCKED_OUT)
            self.assertIsNone(after.pending_wound)

    def test_conflicting_non_attack_gm_outcomes_do_not_choose_a_default(self):
        state,actor=boundary()
        source=replace(state.source,npc_defeat_decisions=tuple(replace(decision,
            disposition=NpcDefeatDisposition.KILLED) if decision.target_id=='minion1' else decision
                for decision in state.source.npc_defeat_decisions))
        state=replace(state,base=replace(state.base,source=source))
        state=task_boundary(state,actor,'minion1',PcMagicTaskKind.DAMAGE,value=99)
        with self.assertRaisesRegex(ValueError,'unambiguous actual GM disposition'):
            build_magic_effect(state,ScriptedD10(()))

    def test_ear_damage_registers_actual_champion_daily_without_fate_or_fake_profile(self):
        state,actor=boundary(champion=True)
        state=task_boundary(state,actor,actor,PcMagicTaskKind.FIXED_EARS,value=11)
        after,proof=apply_effect(state)
        self.assertIs(type(proof.result),FixedCharacterWoundLifecycleCompletionResult)
        self.assertEqual(proof.result.source_request.pending.wound_result.subject_type,CharacterWoundType.CHAMPION)
        self.assertEqual(len(npc_champion_body(after,actor).daily_wounds.receipts),1)
        self.assertIs(type(after.enemy(actor).state.injury),CharacterInjuryState)
        with self.assertRaises(ValueError):project_pc_magic_step(after,proof)

    def test_profile_catastrophic_death_retains_zero_wounds_and_own_pool_until_cleanup(self):
        state,actor=boundary()
        state=replace(state,**actor_magic_update(state,actor,WizardMagicState(miscast_dice=1)))
        state=task_boundary(state,actor,actor,PcMagicTaskKind.DEATH)
        after,proof=apply_effect(state)
        injury=after.enemy(actor).state.injury
        self.assertEqual(injury.wounds,0)
        self.assertTrue(injury.defeated)
        self.assertIs(type(injury.defeat_cause),ProfileDirectDeathCause)
        self.assertIs(proof.gm_disposition,NpcDefeatDisposition.KILLED)
        self.assertIsNone(proof.decision)
        self.assertEqual(actor_magic_state(after,actor).miscast_dice,1)

    def test_magic_death_focus_confirmation_uses_actual_live_before_snapshot(self):
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        state,actor=boundary()
        state=task_boundary(state,actor,actor,PcMagicTaskKind.DEATH)
        after,proof=apply_effect(state)
        self.assertEqual(_confirmed_death_source((proof,),actor),proof.task.id)
        skipped=build_magic_effect(task_boundary(after,actor,actor,PcMagicTaskKind.DEATH),ScriptedD10(()))
        self.assertIsNone(_confirmed_death_source((skipped,),actor))

    def test_profile_magic_recover_has_real_slot_and_pool_change_without_healing(self):
        state,actor=boundary()
        state=replace(state,**actor_magic_update(state,actor,WizardMagicState(miscast_dice=1)))
        state=replace(state,enemies=tuple(replace(enemy,state=replace(enemy.state,
            injury=replace(enemy.state.injury,conditions=enemy.state.injury.conditions.with_condition(Condition.STAGGERED))))
            if enemy.state.actor_id==actor else enemy for enemy in state.enemies))
        state=start(state,actor,CombatActionKind.RECOVER)
        request=npc_magic_recover_request(state)
        rng=ScriptedD10(())
        execution=execute_recover_action(request,rng)
        proof=PcNpcMagicRecoverProof(request,execution,state.enemy(actor).state.injury,
            _npc_magic_recovered_injury(state.enemy(actor).state.injury,execution))
        after=project_pc_magic_step(state,proof)
        self.assertEqual(actor_magic_state(after,actor).miscast_dice,0)
        self.assertEqual(after.enemy(actor).state.injury.wounds,0)
        self.assertFalse(after.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertIsNotNone(after.round_state.active_turn.action_slots[0].execution)
        self.assertEqual(after.party,state.party)

    def test_no_tools_or_no_memorised_spells_cannot_create_casting(self):
        for change in ({'arcane_paraphernalia':False},{'memorised_spells':()}):
            state,actor=boundary()
            npc=state.source.enemy(actor).definition.generated_components
            with patch('towr.domain.pc_magic_actor_models.actor_wizard',return_value=replace(npc.wizard,**change)):
                state=start(state,actor)
                with self.assertRaises(ValueError):build_pc_casting_request(state)

    def test_undeclared_minor_manifestation_preserves_real_stagger_and_gm_note(self):
        from towr.domain.pc_arcane_spill_models import ArcaneSpillStatus

        state,actor=boundary()
        npc=state.source.enemy(actor).definition.generated_components
        with patch('towr.domain.pc_magic_actor_models.actor_wizard',
                return_value=replace(npc.wizard,lores=('necromancy',),memorised_spells=())):
            stagger, note = _miscast_tasks_for_state(state,MiscastTableEntryId.ARCANE_SPILL,'spill',actor)
        self.assertIs(stagger.kind,PcMagicTaskKind.STAGGER)
        self.assertIs(note.kind,PcMagicTaskKind.NOTE)
        self.assertIs(note.arcane_spill.status,ArcaneSpillStatus.AWAITING_GM)

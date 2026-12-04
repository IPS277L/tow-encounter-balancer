"""Real shared combat: implied grants, Wounds, Broken recovery and cold replay."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import free_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.fate_models import FateSpendKind
from towr.domain.oath_context_models import OathBattleContext
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_melee_models import PcFatePolicy
from towr.domain.pc_melee_result_models import PcMeleeStep,PcAttackProof,initial_pc_melee_state
from towr.domain.pc_oath_models import actor_oath,PcLadyPrayerProof
from towr.domain.pc_vow_models import PcGrailNearMissProof,PcQuestingRecoveryProof
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class Ones:
    def randint(self,low,high):return low


def raw(proof):return proof.proof if type(proof) is PcFaithCombatProof else proof


def cold_step(step):
    before,proof=deepcopy((step.source,step.proof))
    return PcMeleeStep(before,proof)


def vow_source(*,grail=True,role='pc',rounds=2,used=False):
    base=automatic_source(pc_count=1,enemy_count=1,rounds=rounds)
    talents=(free_talent(TalentId.GRAIL_VOW if grail else TalentId.QUESTING_VOW),)
    context=OathBattleContext('gm:vow',True,honour_bound_used_this_session=used)
    facts=TalentOwnerFacts(grail_quest_completed=grail)
    pc=replace(base.party[0],pc=replace(base.party[0].pc,weapon_skill=1,melee=1,
        strength=1,toughness=1,agility=1,defence=1,athletics=1))
    enemy=replace(npc(),weapon_skill=6,melee=2,strength=20,toughness=20,
        agility=1,athletics=2,defence=2)
    if role=='pc':pc=replace(pc,talents=talents,talent_facts=facts,oath_context=context,fate_policy=PcFatePolicy.CONFIGURED)
    else:enemy=replace(enemy,talents=talents,talent_facts=facts,oath_context=context)
    return replace(base,party=(pc,),enemies=(enemy.participant('minion1'),))


class KnightlyVowNativeTests(TestCase):
    def test_actual_condition_and_hazard_attacks_keep_the_complete_grail_attack_grant(self):
        from tests.integration.test_throwing_weapon_execution import battle,Threes
        for kind in ('oil_flask','blasting_charge'):
            with self.subTest(kind=kind):
                description=battle(kind,rounds=1)
                member=description.party[0]
                grail=free_talent(TalentId.GRAIL_VOW)
                member=replace(member,talents=(grail,),talent_facts=TalentOwnerFacts(grail_quest_completed=True),
                    oath_context=OathBattleContext('gm:magical-throw',True))
                description=replace(description,party=(member,))
                result=run_pc_melee_scenario(description,Threes())
                self.assertIsNone(result.unsupported)
                attack=next(raw(step.proof) for step in result.steps if type(raw(step.proof)) is PcAttackProof
                    and raw(step.proof).request.actor_id==member.actor_id)
                self.assertEqual(attack.request.kernel_request.attack.magical_attack_talent,grail)
                self.assertEqual(attack.weapon_intent.attack_use.kind.value,kind)
    def test_actual_hoarfrost_faith_broken_recovers_before_lady_loss(self):
        from tests.integration.test_pc_hoarfrost_prayer import ready
        from tests.integration.test_pc_morr_combat import strike,Constant
        from towr.engine.pc_hoarfrost_execution import execute_pc_hoarfrost_reaction
        from towr.engine.pc_melee_runner import _Decisions,complete_pc_melee_step
        from towr.domain.pc_vow_models import expected_questing_recovery
        def acquire(source):
            member=source.party[0]
            return replace(source,party=(replace(member,talents=(*member.talents,
                free_talent(TalentId.QUESTING_VOW),free_talent(TalentId.BLESSINGS_OF_THE_LADY)),
                oath_context=OathBattleContext('gm:hoarfrost-quest',True,lady_prayer_before_battle_confirmed=True)),))
        before,target=ready('enemy',source_transform=acquire)
        staggered=strike(before,test_decisions=_Decisions())
        reaction=execute_pc_hoarfrost_reaction(staggered,Constant(10),_Decisions())
        broken=PcMeleeStep(staggered,reaction).state
        self.assertTrue(broken.participant(target).injury.conditions.has(Condition.BROKEN))
        self.assertTrue(actor_oath(broken,target).lady.available)
        recovery=expected_questing_recovery(broken)
        step=complete_pc_melee_step(broken,recovery)
        self.assertFalse(step.state.participant(target).injury.conditions.has(Condition.BROKEN))
        self.assertTrue(actor_oath(step.state,target).lady.available)
        cold=cold_step(step).state
        self.assertEqual(cold.participant(target).injury,step.state.participant(target).injury)
        self.assertEqual(actor_oath(cold,target).honour.activation_id,actor_oath(step.state,target).honour.activation_id)

    def test_questing_actual_broken_gain_uses_shared_honour_or_real_pc_fate_before_lady_loss(self):
        from itertools import chain,repeat
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_frightening_native import source as frightening_source,prefix
        from towr.domain.pc_vow_models import expected_questing_recovery
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        for mode in ('honour','fate','none'):
            with self.subTest(mode=mode):
                description=frightening_source(role='enemy')
                member=description.party[0]
                member=replace(member,talents=(free_talent(TalentId.QUESTING_VOW),free_talent(TalentId.BLESSINGS_OF_THE_LADY)),
                    oath_context=OathBattleContext('gm:questing',True,lady_prayer_before_battle_confirmed=True,
                        honour_bound_used_this_session=mode!='honour'),
                    fate_policy=PcFatePolicy.CONFIGURED if mode=='fate' else PcFatePolicy.DECLINE_OPTIONAL_FATE)
                description=replace(description,party=(member,))
                rows=prefix(description,SequenceRandom(chain((10,),repeat(1))))
                before=rows[-1].state
                self.assertTrue(before.participant('pc1').injury.conditions.has(Condition.BROKEN))
                self.assertTrue(actor_oath(before,'pc1').lady.available)
                recovery=expected_questing_recovery(before)
                self.assertEqual(recovery.mode,mode)
                step=complete_pc_melee_step(before,recovery)
                self.assertEqual(step.state.participant('pc1').injury.conditions.has(Condition.BROKEN),mode=='none')
                self.assertEqual(actor_oath(step.state,'pc1').lady.available,mode!='none')
                self.assertFalse(actor_oath(step.state,'pc1').honour.available)
                if mode=='fate':self.assertIs(step.state.participant('pc1').fate.spends[-1].kind,FateSpendKind.QUESTING_RECOVERY)
                else:self.assertEqual(step.state.participant('pc1').fate,before.participant('pc1').fate)
                self.assertEqual(cold_step(step).state,step.state)
                with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(step.state,step.proof)

    def test_generated_questing_npc_removes_broken_with_its_actual_implied_honour(self):
        from tests.integration.test_pc_frightening_native import source as frightening_source,prefix,Ones
        from towr.domain.pc_vow_models import expected_questing_recovery
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        description=frightening_source()
        components=description.enemies[0].definition.generated_components
        components=replace(components,talents=(free_talent(TalentId.QUESTING_VOW),free_talent(TalentId.BLESSINGS_OF_THE_LADY)),
            oath_context=OathBattleContext('gm:questing-npc',True,lady_prayer_before_battle_confirmed=True))
        description=replace(description,enemies=(components.participant('minion1'),))
        before=prefix(description,Ones())[-1].state
        recovery=expected_questing_recovery(before)
        self.assertEqual(recovery.mode,'honour')
        step=complete_pc_melee_step(before,recovery)
        self.assertFalse(step.state.enemy('minion1').state.injury.conditions.has(Condition.BROKEN))
        self.assertTrue(actor_oath(step.state,'minion1').lady.available)
        self.assertIsNone(recovery.fate_state)
        self.assertFalse(hasattr(step.state.enemy('minion1').state,'fate'))
        self.assertEqual(cold_step(step).state,step.state)

    def test_allied_questing_npc_uses_the_same_recovery_without_fate(self):
        from tests.integration.test_pc_frightening_native import source as frightening_source,prefix,Ones
        from towr.domain.pc_vow_models import expected_questing_recovery
        from towr.domain.turn_models import CombatSide
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        description=frightening_source(role='enemy')
        ally=replace(npc(),weapon_skill=1,melee=2,strength=1,toughness=20,
            agility=1,athletics=2,defence=2,
            talents=(free_talent(TalentId.QUESTING_VOW),free_talent(TalentId.BLESSINGS_OF_THE_LADY)),
            oath_context=OathBattleContext('gm:allied-quest',True,lady_prayer_before_battle_confirmed=True)
            ).participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        description=replace(description,npc_allies=(ally,),enemy_target_priority=('ally','pc1'),
            npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),
                MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True)))
        before=prefix(description,Ones())[-1].state
        recovery=expected_questing_recovery(before)
        self.assertEqual(recovery.actor_id,'ally')
        step=complete_pc_melee_step(before,recovery)
        self.assertFalse(step.state.enemy('ally').state.injury.conditions.has(Condition.BROKEN))
        self.assertIsNone(recovery.fate_state)
        self.assertEqual(cold_step(step).state,step.state)

    def test_grail_blocks_real_frightening_broken_but_keeps_actual_give_ground(self):
        from tests.integration.test_pc_frightening_native import source as frightening_source,prefix,Ones
        description=frightening_source()
        components=description.enemies[0].definition.generated_components
        components=replace(components,talents=(free_talent(TalentId.GRAIL_VOW),),
            talent_facts=TalentOwnerFacts(grail_quest_completed=True),
            oath_context=OathBattleContext('gm:grail-target',True))
        description=replace(description,enemies=(components.participant('minion1'),))
        step=prefix(description,Ones())[-1]
        proof=raw(step.proof)
        self.assertTrue(proof.result.application.blocked)
        self.assertFalse(step.state.enemy('minion1').state.injury.conditions.has(Condition.BROKEN))
        self.assertTrue(actor_oath(step.state,'minion1').lady.available)
        self.assertEqual(cold_step(step).state,step.state)

    def test_real_morr_patient_retains_the_paid_questing_condition_receipt(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
        from towr.domain.faith_morr_vow_models import MorrQuestingRecovery
        description=patient_scene(enemy_count=1)
        patient=description.party[1]
        patient=replace(patient,pc=replace(patient.pc,weapon_skill=1,melee=2,strength=1,toughness=20,
            agility=1,athletics=2,defence=2),policy=PcMeleePolicy.AUTOMATIC_COMBAT,
            talents=(free_talent(TalentId.QUESTING_VOW),free_talent(TalentId.BLESSINGS_OF_THE_LADY)),
            oath_context=OathBattleContext('gm:morr-questing',True,lady_prayer_before_battle_confirmed=True))
        enemy=replace(npc(),weapon_skill=6,melee=6,strength=1,toughness=20,
            agility=6,athletics=6,defence=6,talents=(free_talent(TalentId.FRIGHTENING),)).participant('minion1')
        description=replace(description,party=(description.party[0],patient),enemies=(enemy,),
            facts=replace(description.facts,can_leave_zone=True),
            battlefield=replace(description.battlefield,initial_range=RangedWeaponRange.CLOSE))
        before=finish_turn(paid_patient(description))
        class Reached(Exception):pass
        rows=[]
        def consume(current,proof):
            step=complete_pc_melee_step(current,proof);rows.append(step)
            if type(raw(step.proof)) is PcQuestingRecoveryProof:raise Reached
            return step.state
        def terminal(state,stop):raise AssertionError(('expected Questing recovery',stop))
        try:_run_pc_melee_loop(before,Ones(),consume,terminal)
        except Reached:pass
        step=rows[-1]
        self.assertIs(type(raw(step.proof)),PcQuestingRecoveryProof)
        ledger=next(row for row in step.state.morr_protections if row.target_id=='patient')
        self.assertIs(type(ledger.entries[-1]),MorrQuestingRecovery)
        self.assertFalse(ledger.state.conditions.has(Condition.BROKEN))
        self.assertEqual(ledger.state,step.state.participant('patient').injury)
        cold=cold_step(step).state
        self.assertEqual(cold.participant('patient').injury,step.state.participant('patient').injury)

    def test_actual_grail_pc_skips_prayer_then_spends_fate_for_second_real_wound(self):
        source=vow_source(rounds=2)
        result=run_pc_melee_scenario(source,Ones())
        self.assertIsNone(result.unsupported)
        proofs=tuple(raw(step.proof) for step in result.steps)
        self.assertFalse(any(type(proof) is PcLadyPrayerProof for proof in proofs))
        paid=tuple(proof for proof in proofs if type(proof) is PcGrailNearMissProof)
        self.assertEqual(len(paid),1)
        self.assertIs(paid[0].spend.kind,FateSpendKind.GRAIL_NEAR_MISS)
        owner=actor_oath(result.state,'pc1')
        self.assertIsNotNone(owner.lady.negated_wound_id)
        self.assertEqual(owner.lady.prayers,())
        self.assertEqual(result.state.participant('pc1').injury.wounds,())
        self.assertEqual(result.state.participant('pc1').fate.rating,source.party[0].fate.rating)
        self.assertEqual(result.state.participant('pc1').fate.spends[-1],paid[0].spend)
        from towr.simulation.pc_oath_statistics import oath_observations
        count,=oath_observations(result)
        self.assertEqual((count.wound_negations,count.grail_paid_negations,count.fate_spends),(2,1,1))
        for step in result.steps:
            if type(raw(step.proof)) in (PcAttackProof,PcGrailNearMissProof):
                self.assertEqual(cold_step(step).state,step.state)
        spend_step=next(step for step in result.steps if type(raw(step.proof)) is PcGrailNearMissProof)
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(spend_step.state,spend_step.proof)

    def test_defence_spending_final_fate_cannot_fund_paid_grail_from_an_earlier_option(self):
        from itertools import chain,repeat
        from tests.helpers import SequenceRandom
        from towr.domain.pc_melee_models import PcGloriousPolicy
        from towr.domain.test_models import Skill
        source=vow_source(rounds=2)
        member=source.party[0]
        member=replace(member,fate=replace(member.fate,rating=1,session_spend_limit=1),
            glorious_policy=PcGloriousPolicy((Skill.DEFENCE,Skill.ATHLETICS),0,0))
        source=replace(source,party=(member,))
        result=run_pc_melee_scenario(source,SequenceRandom(chain(repeat(1,28),(10,10),repeat(1))))
        self.assertIsNone(result.unsupported)
        self.assertEqual(len(result.state.participant('pc1').fate.spends),1)
        self.assertIs(result.state.participant('pc1').fate.spends[0].kind,FateSpendKind.GLORIOUS_TEST)
        self.assertFalse(any(type(raw(step.proof)) is PcGrailNearMissProof for step in result.steps))
        self.assertEqual(len(result.state.participant('pc1').injury.wounds),1)

    def test_every_own_attack_retains_actual_magical_source_and_npc_gets_no_fate(self):
        source=vow_source(role='enemy',rounds=1)
        result=run_pc_melee_scenario(source,Ones())
        enemy_attacks=[raw(step.proof) for step in result.steps if type(raw(step.proof)) is PcAttackProof
            and raw(step.proof).request.actor_id=='minion1']
        self.assertTrue(enemy_attacks)
        for proof in enemy_attacks:
            request=proof.request.kernel_request.attack
            self.assertEqual(request.magical_attack_talent,source.enemies[0].definition.talents[0])
            self.assertTrue(request.impact_spec.magical_source)
        self.assertFalse(hasattr(result.state.enemy('minion1').state,'fate'))
        self.assertTrue(result.state.enemy('minion1').state.injury.conditions.immunity(Condition.BROKEN))

    def test_questing_implied_honour_has_one_resource_without_invented_prerequisite(self):
        source=vow_source(grail=False)
        state=initial_pc_melee_state(source)
        owner=actor_oath(state,'pc1')
        self.assertIs(owner.honour.talent.id,TalentId.QUESTING_VOW)
        self.assertIsNone(owner.lady)
        self.assertTrue(state.participant('pc1').injury.conditions.immunity(Condition.DISTRACTED))

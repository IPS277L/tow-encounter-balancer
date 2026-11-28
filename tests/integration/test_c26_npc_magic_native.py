"""Component NPC magic crosses the actual battle owner without PC/Fate identity."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.generated_weapon_sources import initial_generated_weapons
from towr.domain.armour_models import ArmourLoadout
from towr.domain.generated_npc_models import GeneratedNpc,GeneratedWeapon
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,ProfileDirectDeathCause
from towr.domain.pc_magic_source_models import PcWizardProfile,PcSpellId
from towr.domain.pc_countercasting_models import completed_casting_proofs,PcCastingTestProof
from towr.domain.pc_magic_actor_models import actor_magic_state
from towr.domain.pc_melee_result_models import initial_pc_melee_state,PcWoundCompletionProof
from towr.domain.talent_models import AcquiredTalent,TalentAcquisition,TalentAcquisitionPhase,TalentFunding
from towr.domain.talent_catalog import TalentId
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.engine.pc_melee_runner import run_pc_melee_scenario,apply_pc_melee_step
from towr.simulation.pc_melee_simulation import run_pc_melee_trial
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest


class Ones:
    def randint(self,low,high):return low


def mage(*,champion=False):
    return GeneratedNpc(1,1,10,1,2,2,initial_generated_weapons(GeneratedWeapon.STAFF),ArmourLoadout(),
        defence=2,reason=3,willpower=5,endurance=4 if champion else None,
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION,
        wizard=PcWizardProfile('human',2,('elementalism',),(PcSpellId.LIGHTNING_BLAST,PcSpellId.FIRE_BREATH),True),
        talents=(AcquiredTalent(TalentId.WIZARD,tuple(TalentAcquisition(
            TalentAcquisitionPhase.ADVANCEMENT,TalentFunding.XP) for _ in range(2))),))


def scene(*,toughness=10,champion=False,ally=False,rounds=1):
    source=automatic_source(pc_count=1,enemy_count=1,rounds=rounds)
    pc=replace(source.party[0],pc=replace(source.party[0].pc,weapon_skill=1,melee=1,strength=1,toughness=toughness))
    if not ally:return replace(source,party=(pc,),enemies=(mage(champion=champion).participant('minion1'),))
    decisions=[MinionDefeatDecision('ally:mage','minion1',NpcDefeatDisposition.KNOCKED_OUT,True)]
    if not champion:decisions.append(MinionDefeatDecision('minion1','ally:mage',NpcDefeatDisposition.KNOCKED_OUT,True))
    return replace(source,party=(pc,),npc_allies=(mage(champion=champion).participant('ally:mage',side=CombatSide.PLAYERS_AND_ALLIES),),
        enemy_target_priority=('pc1','ally:mage'),npc_defeat_decisions=tuple(decisions))


class NpcMagicNativeTests(TestCase):
    def execute(self,source,rng=None):
        result=run_pc_melee_scenario(source,Ones() if rng is None else rng)
        self.assertIsNone(result.unsupported)
        current=initial_pc_melee_state(source)
        for step in result.steps:current=apply_pc_melee_step(current,step)
        self.assertEqual(current,result.state)
        return result

    def test_hostile_profile_wizard_casts_real_spell_and_keeps_own_pool(self):
        result=self.execute(scene())
        casts=completed_casting_proofs(tuple(step.proof for step in result.steps))
        self.assertEqual(len(casts),1)
        self.assertEqual(casts[0].actor_id,'minion1')
        self.assertIsNone(casts[0].fate_decline);self.assertIsNone(casts[0].glorious)
        self.assertIsNone(result.state.party[0].magic)
        self.assertEqual(actor_magic_state(result.state,'minion1').miscast_dice,0)
        self.assertIs(type(result.state.enemies[0].state.injury),ProfileInjuryState)

    def test_hostile_spell_causes_actual_pc_wound_and_daily_registration(self):
        result=self.execute(scene(toughness=1))
        pc=result.state.party[0]
        self.assertIs(type(pc.injury),CharacterInjuryState)
        self.assertEqual(len(pc.injury.wounds),1)
        self.assertEqual(len(pc.daily_wounds.receipts),1)
        self.assertTrue(any(type(step.proof) is PcWoundCompletionProof for step in result.steps))

    def test_allied_wizard_uses_same_cast_owner_and_targets_only_opponents(self):
        result=self.execute(scene(ally=True,champion=True))
        casts=completed_casting_proofs(tuple(step.proof for step in result.steps))
        self.assertEqual(tuple(proof.actor_id for proof in casts),('ally:mage',))
        self.assertEqual(tuple(target.target_id for target in casts[0].targets.targets),('minion1',))
        self.assertIs(type(result.state.enemy('ally:mage').state.injury),CharacterInjuryState)

    def test_actual_trial_reports_npc_magic_separately_from_pc_fate(self):
        request=PcMeleeSimulationRequest(scene(),42,1)
        record=run_pc_melee_trial(request,0,rng_factory=lambda seed:Ones())
        self.assertEqual(tuple(row.actor_id for row in record.magic_counts),('minion1',))
        self.assertEqual((record.magic_counts[0].casting_actions,record.magic_counts[0].spell_casts),(1,1))
        self.assertEqual(tuple(row.actor_id for row in record.near_miss_burn_counts),('pc1',))

    def test_profile_wizard_standard_recover_removes_own_pool_without_healing(self):
        from towr.domain.pc_magic_models import PcNpcMagicRecoverProof
        class LiteralBattle:
            def __init__(self):self.calls=0
            def randint(self,low,high):
                self.calls+=1
                # Six PC attack dice, one defence die, then three Casting
                # dice; the second PC attack misses on all six actual dice.
                return 9 if self.calls==8 else 10 if 11<=self.calls<=16 else 1
        source=scene(rounds=2)
        pc=replace(source.party[0],pc=replace(source.party[0].pc,weapon_skill=6,defence=10))
        npc=source.enemies[0].definition.generated_components
        # A modest Willpower makes disposal preferable after a successful
        # cast, while spells remain preferable to this Mage's weak melee.
        npc=replace(npc,willpower=1,wizard=replace(npc.wizard,memorised_spells=(PcSpellId.LIGHTNING_BLAST,)))
        source=replace(source,party=(pc,),enemies=(npc.participant('minion1'),))
        result=self.execute(source,LiteralBattle())
        recovered=[step for step in result.steps if type(step.proof) is PcNpcMagicRecoverProof]
        self.assertEqual(len(recovered),1)
        step=recovered[0]
        self.assertEqual(step.proof.execution.resolution.miscast_dice_removed,1)
        self.assertEqual(actor_magic_state(step.source,'minion1').miscast_dice,1)
        self.assertEqual(actor_magic_state(step.state,'minion1').miscast_dice,0)
        self.assertEqual(step.proof.previous_injury.wounds,step.proof.injury.wounds)

    def test_pc_with_no_arcane_preparation_keeps_ordinary_actions_available(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        source=magic_scenario(reason=3,willpower=5,rounds=1)
        member=source.party[0]
        source=replace(source,party=(replace(member,wizard=replace(member.wizard,arcane_paraphernalia=False)),))
        result=self.execute(source)
        self.assertFalse(completed_casting_proofs(tuple(step.proof for step in result.steps)))
        self.assertFalse(any(type(step.proof) is PcCastingTestProof for step in result.steps))

    def test_actual_spell_keeps_its_causers_disposition_when_other_pc_would_choose_differently(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.attack_models import ResilienceProfile
        from towr.domain.pc_magic_models import PcMagicEffectProof
        source=magic_scenario(reason=3,willpower=5,pc_count=2,enemies=1,rounds=1)
        mage,other=source.party
        mage=replace(mage,defeat_decisions=tuple(replace(decision,disposition=NpcDefeatDisposition.KILLED)
            for decision in mage.defeat_decisions))
        other=replace(other,defeat_decisions=tuple(replace(decision,disposition=NpcDefeatDisposition.KNOCKED_OUT)
            for decision in other.defeat_decisions))
        enemy=source.enemies[0]
        enemy=replace(enemy,definition=replace(enemy.definition,resilience=ResilienceProfile(1)),
            state=replace(enemy.state,current_resilience=ResilienceProfile(1)))
        result=self.execute(replace(source,party=(mage,other),enemies=(enemy,)))
        effects=[step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.decision is not None]
        self.assertEqual(len(effects),1)
        self.assertEqual(effects[0].decision.attacker_id,mage.actor_id)
        self.assertIs(effects[0].decision.disposition,NpcDefeatDisposition.KILLED)

    def test_direct_profile_death_does_not_invent_a_wound(self):
        injury=ProfileInjuryState(0,3,defeated=True,defeat_cause=ProfileDirectDeathCause('actual:catastrophe'))
        self.assertEqual(injury.wounds,0)
        self.assertTrue(injury.defeated)
        with self.assertRaises(ValueError):ProfileInjuryState(0,3,defeated=True)
        with self.assertRaises(ValueError):replace(injury,defeated=False)
        with self.assertRaises(ValueError):ProfileDirectDeathCause('actual:catastrophe','unrelated:rule')

    def test_actual_npc_miscast_death_finishes_effect_and_pool_before_battle_outcome(self):
        from tests.helpers import SequenceRandom
        from towr.domain.pc_magic_models import PcMagicEffectProof,PcMiscastRollProof
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_melee_result_models import PcMeleeOutcome
        source=scene()
        npc=replace(source.enemies[0].definition.generated_components,reason=4)
        source=replace(source,enemies=(npc.participant('minion1'),))
        # Real PC Attack+Protection, four protected Casting nines, four d10
        # Miscast dice: the printed catastrophic result kills without Wounds.
        rng=SequenceRandom((1,1,9,9,9,9,10,10,10,10))
        result=self.execute(source,rng)
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(result.state.enemy('minion1').state.injury.wounds,0)
        self.assertIs(type(result.state.enemy('minion1').state.injury.defeat_cause),ProfileDirectDeathCause)
        self.assertEqual(actor_magic_state(result.state,'minion1').miscast_dice,0)
        self.assertTrue(any(type(step.proof) is PcMiscastRollProof for step in result.steps))
        self.assertTrue(any(type(step.proof) is PcMagicEffectProof and step.proof.task.kind is PcMagicTaskKind.DEATH
            for step in result.steps))
        with self.assertRaises(StopIteration):rng.randint(1,10)

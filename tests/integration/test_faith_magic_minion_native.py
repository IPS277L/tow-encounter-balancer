"""A true retained Skeletal Steed receives the intrinsic magical defeat ACK."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_c26_npc_magic_native import mage
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import free_talent
from towr.domain.armour_models import ArmourLoadout
from towr.domain.injury_models import MinionStaggerDefeatOutcome
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_magic_minion_models import PcMagicMinionDefeatAck
from towr.domain.pc_magic_models import PcMiscastRollProof,PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcMeleeStep,initial_pc_melee_state
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_mount_retention_models import PcMountRetentionProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee


def source():
    base=automatic_source(pc_count=1,enemy_count=3,rounds=1)
    member=base.party[0]
    member=replace(member,pc=replace(member.pc,weapon_skill=1,melee=1,toughness=10,agility=4),
        mount=CombatMount.SKELETAL_STEED,armour=ArmourLoadout(barding=True),
        talents=(free_talent(TalentId.BACK_IN_THE_SADDLE),),
        fate=replace(member.fate,rating=0,session_spend_limit=0))
    hostile=mage()
    hostile=replace(hostile,wizard=replace(hostile.wizard,memorised_spells=(PcSpellId.FIRE_BREATH,)))
    return replace(base,party=(member,),enemies=tuple(
        (replace(hostile,willpower=10) if index==0 else hostile).participant(actor)
        for index,actor in enumerate(base.enemy_activation_order)),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG),
        facts=replace(base.facts,unmounted=False,can_leave_zone=True,outnumbering_bonus_approved=False))


class LiteralPhases:
    """Only completed public phase facts select the next literal dice stream."""
    def __init__(self):
        self.actor='pc1';self.pending=False;self.miscast=False
        self.wind=iter((5,5,5,6));self.values=[];self.proofs=[]

    def observe(self,before,proof,after):
        self.proofs.append(proof)
        turn=after.round_state.active_turn
        self.actor=None if turn is None else turn.actor_id
        magic=after.magic_pending
        self.pending=bool(after.pending or after.pending_wound is not None
            or magic is not None and magic.tasks)
        self.miscast=bool(magic is not None and magic.miscast_request is not None
            and not self.pending)

    def randint(self,low,high):
        if (low,high)!=(1,10):raise AssertionError('literal d10 source only')
        value=(next(self.wind) if self.miscast else 1 if self.pending else
            9 if self.actor=='minion1' else 10 if self.actor=='pc1' else 1)
        self.values.append(value)
        return value


class MagicMinionNativeTests(TestCase):
    def test_prepared_retained_skeletal_body_uses_real_casts_and_single_defeat_ack(self):
        scenario=source();unchanged=deepcopy(scenario)
        dice=LiteralPhases()
        summary=run_prepared_pc_melee(prepare_pc_melee_scenario(scenario),dice,
            on_transition=dice.observe)
        proofs=tuple(dice.proofs)
        retained,=tuple(proof for proof in proofs if type(proof) is PcMountRetentionProof)
        ack,=tuple(proof for proof in proofs if type(proof) is PcMagicMinionDefeatAck)
        rolled,=tuple(proof for proof in proofs if type(proof) is PcMiscastRollProof)
        self.assertEqual(rolled.result.total,21)
        self.assertLess(proofs.index(retained),proofs.index(ack.effect))
        self.assertLess(proofs.index(ack.effect),proofs.index(ack))
        self.assertIs(type(ack.effect),PcMagicEffectProof)
        self.assertEqual(ack.target_id,'pc1:mount')
        self.assertIs(ack.cause.outcome,MinionStaggerDefeatOutcome.DESTROYED)
        self.assertEqual(ack.effect.result.state.wounds,0)
        self.assertEqual(summary.state.companions[0].snapshot.state.injury.wounds,0)
        self.assertEqual(summary.state.companions[0].snapshot.state.available_attack_ids,())
        self.assertIsNone(summary.unsupported)
        # Replay every actual recorded die through the diagnostic owner. No
        # runtime frame is promoted or inserted into the public native chain.
        reference=run_pc_melee_scenario(scenario,SequenceRandom(tuple(dice.values)))
        self.assertEqual(reference.outcome,summary.outcome)
        self.assertEqual(tuple(step.proof for step in reference.steps),proofs)
        self.assertEqual(reference.state.companions,summary.state.companions)
        state=initial_pc_melee_state(scenario)
        for step in reference.steps:
            state=PcMeleeStep(state,step.proof).state
        self.assertEqual(state,reference.state)
        self.assertEqual(replace(deepcopy(state)),state)
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(state,ack)
        self.assertEqual(scenario,unchanged)
        summary.close()

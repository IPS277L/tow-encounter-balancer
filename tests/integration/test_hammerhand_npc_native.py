"""Real allied/opposing generated Wizard Hammerhand, without controller patches."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_hammerhand_lifetime_native import hammerhand_scene
from tests.support.pc_tactics_fixtures import tactical_snapshot
from towr.domain.armour_models import ArmourLoadout
from towr.domain.attack_models import DamageImpactSpec,ConditionImpactSpec
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_magic_actor_models import actor_magic_state
from towr.domain.pc_magic_source_models import PcWizardProfile,PcSpellId
from towr.domain.pc_melee_result_models import (
    PcAttackProof,initial_pc_melee_state,build_pc_melee_attack,
)
from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent,TalentAcquisition,TalentAcquisitionPhase,TalentFunding
from towr.domain.test_models import Skill,_expected_initial_roll_parameters
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario,apply_pc_melee_step


def unarmed_mage():
    wizard=AcquiredTalent(TalentId.WIZARD,tuple(TalentAcquisition(
        TalentAcquisitionPhase.ADVANCEMENT,TalentFunding.XP) for _ in range(4)))
    return GeneratedNpc(1,3,20,1,2,2,(),ArmourLoadout(),defence=2,brawn=6,endurance=2,
        reason=5,willpower=6,talents=(wizard,),
        wizard=PcWizardProfile('human',4,('battle_magic',),(PcSpellId.HAMMERHAND,),True))


def npc_hammerhand_scene(*,allied):
    source=hammerhand_scene(rounds=3)
    # The PC owns no magical ability. Both sides retain explicit ordinary
    # Unarmed/Brawn sources, and every subsequent Attack die will be a ten.
    member=replace(source.party[0],talents=(),wizard=None,
        pc=replace(source.party[0].pc,reason=None,willpower=None,toughness=20 if allied else 3))
    if not allied:
        return replace(source,party=(member,),enemies=(unarmed_mage().participant('minion1'),))
    ally=unarmed_mage().participant('ally:mage',side=CombatSide.PLAYERS_AND_ALLIES)
    decisions=(
        MinionDefeatDecision('ally:mage','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
        MinionDefeatDecision('minion1','ally:mage',NpcDefeatDisposition.KNOCKED_OUT,True),
    )
    return replace(source,party=(member,),npc_allies=(ally,),npc_defeat_decisions=decisions,
        enemy_target_priority=('pc1','ally:mage'),player_side_activation_order=('ally:mage','pc1'))


def first_pc_attack_dice(source):
    """Separate pools come from the actual prepared PC attack and Protection."""
    request,_=build_pc_melee_attack(tactical_snapshot(source,'pc1'))
    attack=request.kernel_request.attack
    return (_expected_initial_roll_parameters(attack.attacker_test)[5],
        0 if attack.defender_test is None else _expected_initial_roll_parameters(attack.defender_test)[5])


class HammerhandNpcNativeTests(TestCase):
    def assert_timed_npc_attacks(self,result,actor):
        self.assertIsNone(result.unsupported)
        cast,=completed_casting_proofs(result.state.history)
        self.assertEqual(cast.actor_id,actor)
        self.assertIs(cast.spell_id,PcSpellId.HAMMERHAND)
        self.assertIsNone(cast.fate_decline)
        self.assertIsNone(cast.glorious)
        self.assertIsNone(cast.execution.casting.test.honour_bound)
        effect,=cast.ongoing_origin.instance.execution.follow_ups
        self.assertEqual(effect.potency,1)
        self.assertEqual((effect.caster_id,effect.target_id),(actor,actor))
        strikes=[step for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id==actor]
        self.assertEqual([step.source.round_state.round_number for step in strikes],[2,3])
        empowered,ordinary=(step.proof for step in strikes)
        impact=empowered.request.kernel_request.attack.impact_spec
        self.assertIs(type(impact),DamageImpactSpec)
        self.assertTrue(impact.magical_source)
        self.assertEqual(impact.damage.base,4)
        self.assertEqual(empowered.weapon_intent.hammerhand_effect,effect)
        self.assertIs(type(ordinary.request.kernel_request.attack.impact_spec),ConditionImpactSpec)
        self.assertIsNone(ordinary.weapon_intent.hammerhand_effect)
        for strike in (empowered,ordinary):
            self.assertIs(strike.weapon_intent.attack_skill,Skill.BRAWN)
            self.assertEqual(strike.weapon_intent.attack_use.item_ids,())
            self.assertIsNone(strike.execution.resolution.attack.attacker_test.honour_bound)
            self.assertTrue(strike.fate_decline is None or strike.fate_decline.actor_id!=actor)
        lifetime,=pc_cast_spell_lifetimes(result.state)
        self.assertEqual(lifetime.future_turn_ends,1)
        self.assertEqual(lifetime.boundaries[0].clock.round_number,2)
        self.assertFalse(lifetime.boundaries[0].retained_slot)
        self.assertEqual(lifetime.active_effects,())
        self.assertEqual(actor_magic_state(result.state,actor).miscast_dice,0)
        self.assertEqual(result.state.enemy(actor).state.weapon_inventory.items,())
        self.assertIsNone(result.state.participant('pc1').magic)

    def test_allied_npc_casts_first_and_restores_ordinary_brawn_after_own_expiry(self):
        source=npc_hammerhand_scene(allied=True)
        result=run_pc_melee_scenario(source,PrefixDice((1,10,10,10,10)))
        self.assert_timed_npc_attacks(result,'ally:mage')
        # One representative full replay verifies that the allied actor's
        # source and timed intent survive the same canonical native journal.
        state=initial_pc_melee_state(source)
        for step in result.steps:
            state=apply_pc_melee_step(state,step)
        self.assertEqual(state,result.state)

    def test_opposing_npc_casts_after_actual_pc_attack_and_uses_no_pc_fate(self):
        source=npc_hammerhand_scene(allied=False)
        attack_dice,protection_dice=first_pc_attack_dice(source)
        # The real PC hit inflicts the first Staggered on the NPC. The PC stays
        # fresh, so ordinary NPC Unarmed is still weaker than Hammerhand;
        # a missed PC attack would make that comparison uninformative.
        prefix=(*((1,)*attack_dice),*((10,)*protection_dice),1,10,10,10,10)
        result=run_pc_melee_scenario(source,PrefixDice(prefix))
        self.assert_timed_npc_attacks(result,'minion1')

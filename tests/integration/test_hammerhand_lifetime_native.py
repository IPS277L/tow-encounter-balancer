"""Real Hammerhand Casting, attacks and C27 clocks without a forced controller."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.integration.test_casting_window_native import PrefixDice
from towr.domain.armour_models import ArmourLoadout
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.pc_magic_source_models import PcWizardProfile, PcSpellId
from towr.domain.pc_melee_models import PcMeleeWeapon, PcFatePolicy
from towr.domain.pc_melee_result_models import initial_pc_melee_state, PcAttackProof
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
from towr.domain.attack_models import DamageImpactSpec, ConditionImpactSpec
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, TalentAcquisition, TalentAcquisitionPhase, TalentFunding
from towr.engine.pc_melee_runner import run_pc_melee_scenario, apply_pc_melee_step


def hammerhand_scene(*, pc_count=1, rounds=3, reason=5, willpower=9):
    source = automatic_source(pc_count=pc_count, enemy_count=1, rounds=rounds)
    wizard = AcquiredTalent(TalentId.WIZARD, tuple(TalentAcquisition(
        TalentAcquisitionPhase.ADVANCEMENT, TalentFunding.XP) for _ in range(4)))
    party = []
    for index, member in enumerate(source.party):
        profile = replace(member.pc, weapon=PcMeleeWeapon.UNARMED, brawn=6, strength=3,
            toughness=20, weapon_skill=1, melee=1, reason=reason if index == 0 else None,
            willpower=willpower if index == 0 else None)
        party.append(replace(member, pc=profile, combat_equipment=(), initial_weapon_hand=None,
            fate_policy=PcFatePolicy.DECLINE_OPTIONAL_FATE, armour_worn=False,
            talents=(wizard,) if index == 0 else (),
            wizard=PcWizardProfile('human',4,('battle_magic',),(PcSpellId.HAMMERHAND,),True)
                if index == 0 else None))
    npc = GeneratedNpc(1,1,3,1,2,2,(),ArmourLoadout(),defence=2,brawn=2,endurance=2)
    return replace(source, party=tuple(party), enemies=tuple(npc.participant(enemy.state.actor_id)
        for enemy in source.enemies), facts=replace(source.facts, outnumbering_bonus_approved=False,
            daylight_confirmed=True))


class HammerhandLifetimeNativeTests(TestCase):
    def execute(self, source, dice):
        result = run_pc_melee_scenario(source, dice)
        self.assertIsNone(result.unsupported)
        state = initial_pc_melee_state(source)
        for step in result.steps:
            state = apply_pc_melee_step(state, step)
        self.assertEqual(state, result.state)
        return result

    def test_cv_one_cast_expires_after_next_own_turn_and_restores_unarmed_impact(self):
        result = self.execute(hammerhand_scene(), PrefixDice((1,10,10,10,10)))
        casts = completed_casting_proofs(result.state.history)
        self.assertEqual(len(casts), 1)
        cast = casts[0]
        self.assertIs(cast.spell_id, PcSpellId.HAMMERHAND)
        self.assertEqual(cast.ongoing_origin.instance.execution.follow_ups[0].potency, 1)
        strikes = [step for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id == 'pc1']
        self.assertEqual(len(strikes), 2)
        self.assertIs(type(strikes[0].proof.request.kernel_request.attack.impact_spec), DamageImpactSpec)
        self.assertTrue(strikes[0].proof.request.kernel_request.attack.impact_spec.magical_source)
        self.assertIs(type(strikes[1].proof.request.kernel_request.attack.impact_spec), ConditionImpactSpec)
        lifetime = pc_cast_spell_lifetimes(result.state)[0]
        self.assertEqual(lifetime.future_turn_ends, 1)
        self.assertEqual(lifetime.boundaries[0].clock.round_number, 2)
        self.assertFalse(lifetime.boundaries[0].retained_slot)
        self.assertEqual(lifetime.active_effects, ())

    def test_dead_caster_uses_retained_slot_without_receiving_a_turn_or_action(self):
        from towr.domain.turn_models import CombatTurnStartResult
        from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
        source=hammerhand_scene(pc_count=2,rounds=3,reason=6,willpower=5)
        result=self.execute(source,PrefixDice((1,9,9,9,9,9,10,10,10,10,10)))
        self.assertTrue(result.state.participant('pc1').injury.dead,
            [(cast.spell_id,cast.execution.casting.test.trace.initial_values) for cast in completed_casting_proofs(result.state.history)])
        lifetime=pc_cast_spell_lifetimes(result.state)[0]
        # Raw nines fail at Willpower5 but still trigger the actual Miscast.
        self.assertEqual(lifetime.origin.instance.execution.follow_ups[0].potency,1)
        self.assertEqual(lifetime.future_turn_ends,1)
        self.assertTrue(lifetime.boundaries[0].retained_slot)
        self.assertIs(type(lifetime.boundaries[0].proof),PcSpellRoundAdvanceProof)
        self.assertEqual(lifetime.boundaries[0].clock.round_number,2)
        self.assertEqual(lifetime.active_effects,())
        self.assertFalse(any(type(step.proof) is CombatTurnStartResult
            and step.proof.turn.actor_id=='pc1' and step.proof.state.round_number>1 for step in result.steps))

"""Paid Hammer fire belongs to the original native Attack, never a new hit."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_prayer_effects import connected
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_hammer_trigger_models import HAMMER_FIRST_HIT_RULE_ID
from towr.domain.pc_hammer_prayer_models import pc_hammer_prayer_bank,pc_hammer_hit_effects
from towr.domain.pc_melee_result_models import (PcMeleeStep,PcWoundCompletionProof,PcFateDecline,
    build_pc_wound_completion,pc_melee_round_participants,build_pc_melee_attack)
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.domain.condition_models import Condition
from towr.rules.turn_resolution import advance_combat_round
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def ready_hammer_attack(*,champion=False,toughness=7):
    before,proof=connected(PrayerId.HAMMER_OF_SIGMAR,max_rounds=3)
    if champion:
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
        from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
        creature=replace(before.source.enemies[0].definition.generated_components,
            toughness=toughness,agility=5,endurance=2,injury_policy=TargetInjuryPolicy.CHAMPION)
        source=replace(before.source,enemies=(creature.participant('minion1'),))
        before=prepare_pc_melee_state(source)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.HAMMER_OF_SIGMAR,
            (before.participant('pc').weapon_inventory.active_item_id,)))
        paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        proof=PcPrayerEffectProof(action,FaithWeaponPrayerSource(paid,paid.activation.weapon_use))
    active=PcMeleeStep(before,proof).state
    pending=strike(start_attack(finish_turn(active)),(3,))
    completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
    wounded=commit(pending,PcWoundCompletionProof(completion,PcFateDecline('pc',pending.pending_wound.request_id,
        'wound',pending.source.participant('pc').fate_policy)))
    ended=finish_turn(wounded)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(ended.source.id+':r1:advance',ended.round_state,
        pc_melee_round_participants(ended))))
    return start_attack(advanced),proof


class PcHammerPrayerTests(TestCase):
    def test_same_first_hit_fire_survives_the_actual_character_wound_completion(self):
        ready,prayer=ready_hammer_attack(champion=True,toughness=2)
        pending=strike(ready,(3,))
        self.assertEqual(pending.pending_actor_id,'minion1')
        self.assertTrue(pending.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
        after=commit(pending,PcWoundCompletionProof(completion,None))
        self.assertTrue(after.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        self.assertEqual(len(after.enemy('minion1').state.injury.wounds),1)
        self.assertEqual(pc_hammer_prayer_bank(after).consumed_ids,(prayer.effect.source.activation.instance_id,))
        self.assertEqual(after.participant('pc').fate,ready.participant('pc').fate)

    def test_real_miss_keeps_the_pending_hammer_and_its_ordinary_stagger_is_paid_once(self):
        from towr.domain.pc_melee_result_models import PcAttackerStaggerProof
        ready,prayer=ready_hammer_attack()
        missed=strike(ready,attacker_value=10)
        self.assertFalse(missed.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        self.assertEqual(pc_hammer_prayer_bank(missed).pending_ids,(prayer.effect.source.activation.instance_id,))
        staggered=commit(missed,PcAttackerStaggerProof(missed.pending[0]))
        self.assertTrue(staggered.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(staggered.pending,())
        self.assertEqual(pc_hammer_prayer_bank(staggered).pending_ids,pc_hammer_prayer_bank(missed).pending_ids)

    def test_champion_failed_extinguish_pays_real_fire_wound_without_pc_fate(self):
        from towr.domain.pc_extinguish_models import PcExtinguishProof,build_pc_extinguish
        from towr.domain.pc_weapon_area_models import (expected_ablaze_hazard,PcWeaponHazardProof,
            weapon_hazard_resolution_request,weapon_hazard_completion)
        from towr.domain.injury_models import CharacterWoundType
        from towr.rules.recover_resolution import execute_recover_action
        from towr.rules.test_resolution import resolve_test
        from towr.rules.hazard_resolution import resolve_hazard
        from tests.integration.test_pc_morr_combat import Constant
        from tests.helpers import SequenceRandom
        ready,_=ready_hammer_attack(champion=True)
        burning=strike(ready)
        turn=start_attack(finish_turn(burning))
        request=build_pc_extinguish(turn)
        failed=commit(turn,PcExtinguishProof(request,execute_recover_action(request,Constant(10))))
        exposure=expected_ablaze_hazard(failed)
        self.assertIsNotNone(exposure)
        test=resolve_test(exposure.avoidance_test,Constant(10))
        hazard=resolve_hazard(weapon_hazard_resolution_request(exposure,test),SequenceRandom((1,2)))
        pending=commit(failed,PcWeaponHazardProof(exposure,test,hazard))
        self.assertEqual(pending.pending_actor_id,'minion1')
        self.assertIs(pending.pending_wound.source_request.wound.subject_type,CharacterWoundType.CHAMPION)
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
        completed=commit(pending,PcWoundCompletionProof(completion,None))
        after=commit(completed,weapon_hazard_completion(completed))
        self.assertIsNone(expected_ablaze_hazard(after))
        self.assertEqual(len(after.enemy('minion1').state.injury.wounds),1)
        self.assertTrue(after.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        self.assertEqual(after.participant('pc').fate,turn.participant('pc').fate)
        self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)

    def test_actual_champion_extinguishes_first_hit_fire_by_one_alternate_recover(self):
        from towr.domain.pc_extinguish_models import PcExtinguishProof,build_pc_extinguish
        from towr.domain.recover_models import RecoverMode
        from towr.rules.recover_resolution import execute_recover_action
        from tests.integration.test_pc_morr_combat import Constant
        ready,_=ready_hammer_attack(champion=True)
        burning=strike(ready)
        self.assertTrue(burning.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        self.assertEqual(len(burning.enemy('minion1').state.injury.wounds),0)
        turn=start_attack(finish_turn(burning))
        request=build_pc_extinguish(turn)
        result=execute_recover_action(request,Constant(1))
        after=commit(turn,PcExtinguishProof(request,result))
        self.assertIs(request.mode,RecoverMode.REMOVE_CONDITION)
        self.assertFalse(after.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        self.assertEqual(after.enemy('minion1').state.injury.wounds,turn.enemy('minion1').state.injury.wounds)
        self.assertTrue(after.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.npc_champions,turn.npc_champions)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)

    def test_paid_first_hit_has_one_real_fire_application_and_consumes_the_same_invocation(self):
        ready,prayer=ready_hammer_attack()
        request,_=build_pc_melee_attack(ready)
        effects=request.kernel_request.attack.secondary_effects
        self.assertEqual(sum(row.rule_id==HAMMER_FIRST_HIT_RULE_ID for row in effects),1)
        self.assertEqual(build_pc_melee_attack(ready)[0],request)
        self.assertEqual(pc_hammer_prayer_bank(ready).pending_ids,(prayer.effect.source.activation.instance_id,))
        after=strike(ready)
        result=after.history[-1].execution.resolution
        applications=tuple(row for row in result.condition_applications if row.source_rule_id==HAMMER_FIRST_HIT_RULE_ID)
        self.assertEqual(len(applications),1)
        self.assertTrue(after.enemy('minion1').state.injury.conditions.has(Condition.ABLAZE))
        bank=pc_hammer_prayer_bank(after)
        self.assertEqual(bank.pending_ids,())
        self.assertEqual(bank.consumed_ids,(prayer.effect.source.activation.instance_id,))
        use=after.history[-1].weapon_intent.attack_use
        self.assertEqual(pc_hammer_hit_effects(after,use),())
        self.assertTrue(result.attack.impact_spec.magical_source)
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)
        self.assertEqual(after.participant('pc').fate,ready.participant('pc').fate)


"""Automatic intent selects and executes over genuine accepted combat history."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import Constant,commit,finish_turn,start_attack,strike
from tests.integration.test_pc_world_prayers import miss_turn,initial as world_initial
from tests.unit.test_pc_prayer_action import description,profile_priest_scene
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId as P
from towr.domain.pc_faith_tactics import choose_pc_faith_prayer,_world_choice,_combat_choice,_living
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,prepare_pc_melee_state,PcWoundCompletionProof,PcFateDecline,build_pc_wound_completion,
    pc_melee_round_participants,validate_pc_melee_state_source,
)
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
from towr.rules.test_resolution import KeepAllFailures
from towr.rules.turn_resolution import advance_combat_round
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


class PcFaithTacticsNativeTests(TestCase):
    def test_wounded_priest_automatically_chooses_real_tears_on_its_next_turn(self):
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        source=description(P.SHALLYAS_TEARS);member=source.party[0]
        member=replace(member,pc=replace(member.pc,reason=3,willpower=5,weapon=PcMeleeWeapon.STAFF),
            combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
        source=replace(source,party=(member,),max_rounds=3)
        state=miss_turn(prepare_pc_melee_state(source))
        pending=strike(start_attack(state),(3,))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
        state=commit(pending,PcWoundCompletionProof(completion,PcFateDecline('pc',
            pending.pending_wound.request_id,'wound',member.fate_policy)))
        state=finish_turn(state)
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(state.source.id+':r1:advance',
            state.round_state,pc_melee_round_participants(state))))
        choice=choose_pc_faith_prayer(state)
        self.assertIs(choice.prayer_id,P.SHALLYAS_TEARS)
        self.assertEqual(choice.wound_sequence,1)
        self.assertEqual(choice.target_ids,('pc',))
        before=state.participant('pc')
        proof=execute_pc_prayer_choice(state,choice,Constant(1),KeepAllFailures())
        after=PcMeleeStep(state,proof).state
        self.assertTrue(after.participant('pc').injury.wounds[0].healed)
        self.assertEqual(after.participant('pc').fate,before.fate)
        self.assertEqual(after.participant('pc').weapon_inventory,before.weapon_inventory)
        validate_pc_melee_state_source(after)

    def test_npc_beacon_uses_actual_allied_miss_stagger_without_borrowed_fate(self):
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        source=profile_priest_scene(deity=DeityId.SIGMAR)
        member=source.party[0]
        member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF),
            combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
        source=replace(source,party=(member,),player_side_activation_order=('pc','ally'))
        state=miss_turn(prepare_pc_melee_state(source))
        self.assertTrue(state.participant('pc').injury.conditions.has(Condition.STAGGERED))
        choice=choose_pc_faith_prayer(state)
        self.assertEqual(choice.actor_id,'ally')
        self.assertIs(choice.prayer_id,P.BEACON_OF_RIGHTEOUS_VIRTUE)
        self.assertEqual(choice.additional_ally_ids,('pc',))
        proof=execute_pc_prayer_choice(state,choice,Constant(1),KeepAllFailures())
        after=PcMeleeStep(state,proof).state
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertIsNone(proof.action.actor_fate)
        self.assertEqual(proof.test_fates,())
        self.assertEqual(after.participant('pc').fate,state.participant('pc').fate)
        validate_pc_melee_state_source(after)

    def test_actual_world_invocation_and_current_shield_maximum_are_not_repeated(self):
        before,actor=world_initial(P.RHYAS_SHELTER)
        choice=choose_pc_faith_prayer(before)
        self.assertIs(choice.prayer_id,P.RHYAS_SHELTER)
        proof=execute_pc_prayer_choice(before,choice,Constant(1),KeepAllFailures())
        after=PcMeleeStep(before,proof).state
        self.assertIsNone(_world_choice(after,actor,P.RHYAS_SHELTER))
        self.assertIsNotNone(_world_choice(after,actor,P.RHYAS_HARVEST))
        before=prepare_pc_melee_state(description(P.SHIELD_OF_MYRMIDIA))
        choice=choose_pc_faith_prayer(before)
        proof=execute_pc_prayer_choice(before,choice,Constant(1),KeepAllFailures())
        after=PcMeleeStep(before,proof).state
        self.assertIsNone(_combat_choice(after,'pc',P.SHIELD_OF_MYRMIDIA,
            _living(after,'pc',allied=True),_living(after,'pc',allied=False)))

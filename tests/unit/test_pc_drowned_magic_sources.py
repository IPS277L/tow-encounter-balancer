"""Literal source retirement and real K1 clock expiry, without a battle replay."""
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_drowned_prayer import initial,Price,opposed_pc_scene
from tests.integration.test_pc_morr_combat import start_attack,strike,Constant
from towr.domain.condition_models import Condition,StaggerChoice
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_condition_models import DrownedManPrayerResult
from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedOngoing,MorrDrownedExpiry
from towr.domain.faith_prayer_duration_models import PrayerTurnEndEvidence,advance_prayer_deadline
from towr.domain.pc_drowned_prayer_models import (
    prepare_pc_drowned,pc_drowned_impact_request,PcDrownedPrayerEffect,_ordinary_stagger_sources,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.turn_models import CombatTurnEndRequest
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.test_resolution import resolve_test,KeepAllFailures
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.turn_resolution import end_combat_turn


class DrownedMagicSourceTests(TestCase):
    def test_actual_magic_standard_recover_retires_its_selected_ordinary_cause(self):
        from towr.domain.pc_melee_models import PcMeleeWeapon
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_magic_models import PcNpcMagicRecoverProof,_npc_magic_recovered_injury
        from towr.domain.magic_models import WizardMagicState
        from towr.domain.recover_models import RecoverActionExecutionRequest,RecoverMode,RecoverStandardChoice,RecoverConditionTarget
        from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant
        from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
        from towr.rules.recover_resolution import execute_recover_action
        description=opposed_pc_scene();member=description.party[0]
        description=replace(description,party=(replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.UNARMED),
            combat_equipment=(),initial_weapon_hand=None),))
        attacked=strike(start_attack(prepare_pc_melee_state(description)))
        attack=attacked.history[-1];previous=attack.execution.resolution.target_state
        ended=end_combat_turn(CombatTurnEndRequest('actual:attack-end',attacked.round_state,'pc'))
        start=start_combat_turn(CombatTurnStartRequest('actual:npc-start',ended.state,'minion1'))
        reserved=reserve_combat_action_slot(CombatActionSlotRequest('actual:recover-reserve',start.state,'minion1',
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
        request=RecoverActionExecutionRequest('actual:magic-recover',reserved.state,'minion1',previous.conditions,
            True,1,RecoverMode.STANDARD,RecoverStandardChoice(WizardMagicState(miscast_dice=1),
                staggered_target=RecoverConditionTarget('minion1',previous.conditions,None)))
        execution=execute_recover_action(request,SequenceRandom(()))
        proof=PcNpcMagicRecoverProof(request,execution,previous,_npc_magic_recovered_injury(previous,execution))
        self.assertEqual(len(_ordinary_stagger_sources(SimpleNamespace(history=(attack,)),'minion1')),1)
        self.assertEqual(_ordinary_stagger_sources(SimpleNamespace(history=(attack,proof)),'minion1'),())
        self.assertFalse(proof.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(proof.injury.wounds,previous.wounds)

    def test_accepted_magical_wound_retires_old_attack_stagger_before_prayer_expiry(self):
        before=initial()
        from towr.domain.pc_melee_models import PcMeleeWeapon
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        description=opposed_pc_scene();member=description.party[0]
        description=replace(description,party=(replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.UNARMED),
            combat_equipment=(),initial_weapon_hand=None),))
        attacked=strike(start_attack(prepare_pc_melee_state(description)))
        attack=attacked.history[-1]
        ordinary=_ordinary_stagger_sources(SimpleNamespace(history=(attack,)),'minion1')
        self.assertEqual(len(ordinary),1)
        # A paid Prayer and its physical component are prepared here. Their
        # domain join is tested directly; this is not a fabricated native Frame.
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.DROWNED_MANS_FACE,('minion1',)))
        prepared=replace(prepare_pc_drowned(before,action),target_conditions=attack.execution.resolution.target_state.conditions)
        opposed=complete_opposed_test(prepared.opposed,
            resolve_test(prepared.willpower.test,Constant(1),decisions=KeepAllFailures()),
            resolve_test(prepared.endurance.test,Constant(10),decisions=KeepAllFailures()))
        result=DrownedManPrayerResult(prepared,opposed)
        request=replace(pc_drowned_impact_request(before,action,result),target_state=attack.execution.resolution.target_state)
        impact=resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.FALL_PRONE))
        prayer=PcDrownedPrayerEffect(result,request,impact)
        task=PcMagicTask('actual:spell-damage',PcMagicTaskKind.DAMAGE,'minion1',8)
        wound=resolve_profile_wound(ProfileWoundRequest(task.id+':wound',ProfileNpcType.MINION,impact.state))
        decision=MinionDefeatDecision('pc','minion1',NpcDefeatDisposition.KNOCKED_OUT,True)
        magic=PcMagicEffectProof(task,wound,decision,gm_disposition=decision.disposition)
        retired=_ordinary_stagger_sources(SimpleNamespace(history=(attack,magic)),'minion1')
        self.assertEqual(retired,())
        retained=MorrDrownedOngoing(prayer,result.deadline,wound.state,'actual:still-ongoing').state
        # The accepted knockout excludes its remaining slot. Only the real
        # predecessor's K1 end boundary reaches it; no ghost action is issued.
        clock=replace(result.deadline.current_clock,excluded_turn_entity_ids=('minion1',))
        closing=CombatTurnEndRequest('actual:caster-end',clock,'pc')
        deadline=advance_prayer_deadline(result.deadline,PrayerTurnEndEvidence(
            prayer.source.activation.battle_id,closing,end_combat_turn(closing)))
        self.assertTrue(deadline.expired)
        self.assertTrue(MorrDrownedExpiry(prayer,deadline,retained,ordinary).state.conditions.has(Condition.STAGGERED))
        expired=MorrDrownedExpiry(prayer,deadline,retained,retired).state
        self.assertFalse(expired.conditions.has(Condition.STAGGERED))
        self.assertTrue(expired.conditions.has(Condition.PRONE))
        self.assertEqual(expired.wounds,1)

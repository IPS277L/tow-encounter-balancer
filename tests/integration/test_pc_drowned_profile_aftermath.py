"""Paid PC/NPC Prayers feed actual printed W1 and non-Wound aftermath."""
from copy import copy,deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_drowned_prayer import initial,drowned,manann_priest
from tests.integration.test_pc_morr_combat import Constant,commit,finish_turn,start_attack
from towr.domain.condition_models import Condition
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_bestigor_models import PcBestigorDrownedGloriousSource,pc_bestigor_glorious_source
from towr.domain.pc_drowned_prayer_models import (
    PcDrownedProfileProof,PcDrownedMinionDefeatProof,expected_pc_drowned_ack,drowned_profile_receipt,
)
from towr.domain.pc_melee_result_models import (
    PcAttackProof,PcMeleeStep,prepare_pc_melee_state,build_pc_melee_attack,validate_pc_melee_state_source,
)
from towr.domain.pc_npc_catalog import PcBookNpcProfile,create_pc_book_npc
from towr.domain.pc_npc_distraction_models import (
    PcNpcDrownedDistractionSource,expected_pc_npc_distraction_expiry,pc_npc_distraction_test_modifiers,
)
from towr.domain.turn_models import CombatSide
from towr.domain.test_models import TestQuality


def scene(profile):
    from tests.unit.test_talent_actor_source import npc
    from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
    base=initial().source
    member=base.party[0]
    member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF),
        combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
    caster=replace(manann_priest(),weapons=npc().weapons).participant('caster',side=CombatSide.PLAYERS_AND_ALLIES)
    target=create_pc_book_npc(profile,'minion1')
    context=replace(base.battlefield.faith_context,
        consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:drowned-caster-awake','caster',True)),
        creatures=(FaithCreatureFact('caster',False),FaithCreatureFact('minion1',False)))
    decisions=tuple(MinionDefeatDecision(actor,target,NpcDefeatDisposition.KILLED,True)
        for actor,target in (('caster','minion1'),('minion1','caster')))
    return replace(base,party=(member,),enemies=(target,),npc_allies=(caster,),
        enemy_target_priority=('caster','pc'),player_side_activation_order=('pc','caster'),
        npc_defeat_decisions=decisions,battlefield=replace(base.battlefield,faith_context=context))


def paid_twice(profile):
    state=prepare_pc_melee_state(scene(profile))
    first=drowned(state,'pc','minion1')
    state=finish_turn(PcMeleeStep(state,first).state)
    second=drowned(state,'caster','minion1')
    pending=PcMeleeStep(state,second).state
    ack=expected_pc_drowned_ack(pending)
    return pending,PcMeleeStep(pending,ack).state,second,ack


def npc_strike(state):
    """Resolve the actual reserved NPC Attack with deterministic legal dice."""
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    from towr.rules.test_resolution import resolve_test,RerollAllFailures
    from towr.rules.attack_resolution import _resolve_attack_after_tests
    from towr.rules.kernel import _resolve_kernel_attack_after_test
    from towr.rules.attack_action_execution import _complete_attack_action
    from towr.rules.protection_preparation import prepare_protection
    from towr.engine.pc_melee_runner import _Decisions
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
    intent=build_pc_attack_weapon_intent(state)
    request,protection=build_pc_melee_attack(state,weapon_intent=intent)
    left=resolve_test(request.kernel_request.attack.attacker_test,Constant(1),decisions=RerollAllFailures())
    right=resolve_test(request.kernel_request.attack.defender_test,Constant(10),decisions=RerollAllFailures())
    attack=_resolve_attack_after_tests(request.kernel_request.attack,left,right)
    result=_resolve_kernel_attack_after_test(request.kernel_request,attack,SequenceRandom(()),
        decisions=pc_attack_decisions(state,request,_Decisions()))
    execution=_complete_attack_action(request,result)
    proof=PcAttackProof(request,prepare_protection(protection),execution,None,weapon_intent=intent,
        npc_glorious_source=pc_bestigor_glorious_source(state,request.actor_id))
    proof=replace(proof,magic_weapon=prepare_magic_weapon_attack(state,request,execution,intent))
    return proof,commit(state,proof)


class PcDrownedProfileAftermathTests(TestCase):
    def test_brewguard_focus_is_actual_npc_caster_and_confirmed_death_expires_it(self):
        from towr.domain.pc_melee_result_models import PcProfileWoundProof
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        pending,state,paid,ack=paid_twice(PcBookNpcProfile.DWARF_BREWGUARD_WARHAMMER)
        self.assertIs(type(ack),PcDrownedProfileProof)
        cause,=state.npc_distractions
        self.assertIs(type(cause),PcNpcDrownedDistractionSource)
        self.assertEqual((cause.actor_id,cause.focus_actor_id),('minion1','caster'))
        self.assertEqual(cause.prayer,paid)
        self.assertEqual(cause.ack,ack)
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.DISTRACTED))
        self.assertEqual(pc_npc_distraction_test_modifiers(state,'minion1','caster'),())
        self.assertEqual(pc_npc_distraction_test_modifiers(state,'minion1','pc')[0].amount,-1)
        self.assertFalse(hasattr(state.enemy('caster').state,'fate'))
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,ack)
        with self.assertRaises((TypeError,ValueError)):drowned_profile_receipt((),ack)
        with self.assertRaises((TypeError,ValueError)):replace(cause,prayer=pending.history[0])
        state=finish_turn(state)
        proof,hit=npc_strike(start_attack(state))
        change=proof.execution.resolution.profile_wound.state_change
        decision=pc_profile_wound_decision(hit,proof)
        after=commit(hit,PcProfileWoundProof(change,decision))
        self.assertIsNotNone(expected_pc_npc_distraction_expiry(after))
        expired=commit(after,expected_pc_npc_distraction_expiry(after))
        self.assertEqual(expired.npc_distractions,())
        self.assertFalse(expired.enemy('minion1').state.injury.conditions.has(Condition.DISTRACTED))
        self.assertEqual(expired.enemy('minion1').state.injury.wounds,1)
        validate_pc_melee_state_source(expired)

    def test_bestigor_uses_actual_prayer_w1_once_for_its_next_attack(self):
        pending,state,paid,ack=paid_twice(PcBookNpcProfile.BESTIGOR_MASSIVE_AXE)
        source=pc_bestigor_glorious_source(state,'minion1')
        self.assertIs(type(source),PcBestigorDrownedGloriousSource)
        self.assertEqual(source.prayer,paid)
        self.assertEqual(source.ack,ack)
        self.assertIsNone(pc_bestigor_glorious_source(pending,'minion1'))
        with self.assertRaises((TypeError,ValueError)):replace(source,prayer=pending.history[0])
        ready=start_attack(finish_turn(state))
        proof,after=npc_strike(ready)
        self.assertEqual(proof.npc_glorious_source,source)
        self.assertIs(proof.execution.resolution.attack.attacker_test.trace.quality,TestQuality.GLORIOUS)
        self.assertIsNone(pc_bestigor_glorious_source(after,'minion1'))
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(ready,replace(proof,npc_glorious_source=None))
        self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))
        self.assertEqual(after.participant('pc').fate,ready.participant('pc').fate)
        validate_pc_melee_state_source(after)

    def test_dirty_coward_retains_non_wound_flight_and_acknowledges_actual_equipment_once(self):
        from towr.domain.injury_models import MinionStaggerDefeatOutcome
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        pending,state,paid,ack=paid_twice(PcBookNpcProfile.GOBLIN_WARRIOR_SPEAR)
        self.assertIs(type(ack),PcDrownedMinionDefeatProof)
        enemy=state.enemy('minion1').state
        self.assertEqual(enemy.injury.wounds,0)
        self.assertTrue(enemy.injury.defeated)
        self.assertIs(enemy.injury.defeat_cause.outcome,MinionStaggerDefeatOutcome.FLED)
        self.assertEqual(enemy.injury.defeat_cause,ack.cause)
        self.assertFalse(enemy.wields_weapon)
        self.assertEqual(enemy.available_attack_ids,())
        self.assertIsNone(_confirmed_death_source(state.history,'minion1'))
        self.assertEqual(paid.effect.impact.minion_stagger_defeat.state,enemy.injury)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,ack)
        detached=copy(ack);object.__setattr__(detached,'effect_id','unpaid:other-prayer')
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(pending,detached)
        cold=pickle.loads(pickle.dumps(state))
        validate_pc_melee_state_source(cold)
        self.assertEqual(cold.enemy('minion1'),state.enemy('minion1'))
        forged=deepcopy(state)
        object.__setattr__(forged,'history',forged.history[:-1])
        with self.assertRaises((TypeError,ValueError)):validate_pc_melee_state_source(forged)

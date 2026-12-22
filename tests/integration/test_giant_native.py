"""Printed Giant Attack d10, independent actual rows and paid Stomp series."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle,run_native
from towr.domain.giant_models import GiantAttackRow,GIANT_HEADBUTT_RULE_ID,GIANT_JUMP_RULE_ID,GIANT_STOMP_RULE_ID
from towr.domain.monstrosity_models import MonstrosityReactionKind,MonstrositySource
from towr.domain.pc_giant_models import PcGiantRollProof,PcGiantJumpProof,PcGiantThrowProof,PcGiantLandingProof,PcGiantUnavailableProof
from towr.domain.pc_gullet_models import PcGulletCaptureProof
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide


class TableDie:
    def __init__(self,value,other=1):
        self.value=value
        self.other=other
        self.used=False

    def randint(self,a,b):
        if (a,b)!=(1,10):raise AssertionError('Giant table must use d10')
        if not self.used:
            self.used=True
            return self.value
        return self.other


def battle(*,players=2):
    source=magic_battle('sword',players=players,pc_strength=1)
    old=source.enemies[0]
    giant=replace(old.definition.generated_components,weapons=(),brawn=4,injury_policy=TargetInjuryPolicy.MONSTROSITY,
        wound_limit=6,monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNSTEADY,'gm:giant',giant_attacks=True))
    return replace(source,enemies=(giant.participant(old.state.actor_id),),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION),
        facts=replace(source.facts,no_ambush=False))


def event(step):
    return pc_melee_proof_event(step.proof)


def run_prepared(source,die):
    from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
    frames=[]
    def observer(before,proof,after):frames.append((before,pc_melee_proof_event(proof),after))
    result=run_prepared_pc_melee(prepare_pc_melee_scenario(source),TableDie(die),on_transition=observer)
    try:return frames,result.executed_actions
    finally:result.close()


class GiantNativeTests(TestCase):
    def test_headbutt_actual_source_and_one_independent_stomp(self):
        source=battle()
        result=run_native(self,source,TableDie(1))
        actor=source.enemy_activation_order[0]
        roll,=tuple(event(row) for row in result.steps if type(event(row)) is PcGiantRollProof)
        attack=next(event(row) for row in result.steps if type(event(row)) is PcAttackProof and event(row).request.actor_id==actor)
        self.assertIs(roll.row,GiantAttackRow.HEADBUTT)
        self.assertEqual(attack.weapon_intent.natural_attack.test_profile.dice,6)
        self.assertEqual(attack.weapon_intent.natural_attack.test_profile.threshold,5)
        self.assertEqual(attack.weapon_intent.natural_attack.damage.base,8)
        self.assertTrue(any(mod.rule_id==GIANT_HEADBUTT_RULE_ID for mod in attack.request.kernel_request.wound_dice_modifiers))
        strikes=[event(row) for row in result.steps if type(event(row)) is PcImmediateStrikeProof]
        self.assertEqual([row.weapon_intent.natural_attack.source_rule_id for row in strikes],[GIANT_STOMP_RULE_ID])

    def test_devour_and_gullet_and_stomp_other_target(self):
        source=battle()
        frames,_=run_prepared(source,3)
        roll,=tuple(row for _,row,_ in frames if type(row) is PcGiantRollProof)
        capture,=tuple(row for _,row,_ in frames if type(row) is PcGulletCaptureProof)
        strike,=tuple(row for _,row,_ in frames if type(row) is PcImmediateStrikeProof)
        self.assertIs(roll.row,GiantAttackRow.DEVOUR)
        self.assertNotEqual(capture.actor_id,strike.request.target_id)
        self.assertEqual(strike.weapon_intent.natural_attack.source_rule_id,GIANT_STOMP_RULE_ID)

    def test_inedible_devour_consumes_actual_rolled_slot_and_still_stomps(self):
        from towr.domain.pc_mount_models import CombatMount,RiderKind
        source=battle(players=1)
        source=replace(source,party=(replace(source.party[0],mount=CombatMount.GRIFFON,rider_kind=RiderKind.HUMAN),),
            facts=replace(source.facts,unmounted=False))
        frames,actions=run_prepared(source,3)
        unavailable,=tuple(row for _,row,_ in frames if type(row) is PcGiantUnavailableProof)
        self.assertIs(unavailable.roll.row,GiantAttackRow.DEVOUR)
        self.assertEqual(unavailable.reason,'inedible_target')
        self.assertFalse(any(type(row) is PcAttackProof and row.request.actor_id==unavailable.actor_id
            for _,row,_ in frames))
        stomp,=tuple(row for _,row,_ in frames if type(row) is PcImmediateStrikeProof
            and row.request.actor_id==unavailable.actor_id)
        self.assertEqual(stomp.weapon_intent.natural_attack.source_rule_id,GIANT_STOMP_RULE_ID)
        self.assertEqual(stomp.request.grant.source_execution,unavailable.receipt)
        self.assertEqual(actions,2)

    def test_devour_uses_another_edible_enemy_when_initial_target_is_mounted(self):
        from towr.domain.pc_mount_models import CombatMount,RiderKind
        source=battle()
        source=replace(source,party=(replace(source.party[0],mount=CombatMount.GRIFFON,rider_kind=RiderKind.HUMAN),source.party[1]),
            facts=replace(source.facts,unmounted=False))
        frames,_=run_prepared(source,3)
        roll,=tuple(row for _,row,_ in frames if type(row) is PcGiantRollProof)
        capture,=tuple(row for _,row,_ in frames if type(row) is PcGulletCaptureProof)
        self.assertEqual(roll.target_id,'pc')
        self.assertEqual(capture.actor_id,'ally:1')
        self.assertFalse(any(type(row) is PcGiantUnavailableProof for _,row,_ in frames))

    def test_club_hits_each_close_enemy_once_and_then_stomp(self):
        frames,actions=run_prepared(battle(),7)
        roll,=tuple(row for _,row,_ in frames if type(row) is PcGiantRollProof)
        actor=roll.actor_id
        attacks=[row for _,row,_ in frames if type(row) in (PcAttackProof,PcImmediateStrikeProof)
            and row.request.actor_id==actor]
        self.assertEqual([row.request.target_id for row in attacks[:2]],['pc','ally:1'])
        self.assertEqual([row.weapon_intent.natural_attack.id for row in attacks],
            ['giant_club_swing','giant_club_swing','giant_stomp'])
        self.assertEqual(actions,3)

    def test_jump_has_no_faked_attack_and_settles_all_hazards_before_stomp(self):
        frames,actions=run_prepared(battle(),9)
        roll,=tuple(row for _,row,_ in frames if type(row) is PcGiantRollProof)
        jump,=tuple(row for _,row,_ in frames if type(row) is PcGiantJumpProof)
        hazards=[row for _,row,_ in frames if type(row) is PcWeaponHazardProof and row.request.exposure.rule_id==GIANT_JUMP_RULE_ID]
        self.assertEqual([row.request.actor_id for row in hazards],['pc','ally:1'])
        self.assertEqual(jump.targets,(('pc',None),('ally:1',None)))
        self.assertFalse(any(type(row) is PcAttackProof and row.request.actor_id==roll.actor_id for _,row,_ in frames))
        stomp,=tuple(row for _,row,_ in frames if type(row) is PcImmediateStrikeProof)
        self.assertEqual(stomp.weapon_intent.natural_attack.source_rule_id,GIANT_STOMP_RULE_ID)
        self.assertEqual(actions,3)

    def test_get_lost_accepts_actual_wound_and_moves_long_without_action(self):
        source=battle()
        result=run_native(self,source,TableDie(5))
        throw,=tuple(row for row in result.steps if type(event(row)) is PcGiantThrowProof)
        proof=event(throw)
        self.assertEqual(proof.target_id,'pc')
        self.assertEqual(proof.segment.completed_zone_ids,('arena:zone:-1','arena:zone:-2'))
        self.assertEqual(throw.source.round_state,throw.state.round_state)
        from towr.domain.condition_models import Condition
        self.assertTrue(throw.state.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertEqual(len(throw.state.participant('pc').injury.wounds),1)
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(throw.state,proof)

    def test_get_lost_moves_actual_dismounted_rider(self):
        from towr.domain.pc_mount_models import CombatMount,PcDismountProof,pc_is_mounted
        source=battle(players=1)
        source=replace(source,party=(replace(source.party[0],mount=CombatMount.HORSE),),
            facts=replace(source.facts,unmounted=False))
        result=run_native(self,source,TableDie(5))
        dismount=next(row for row in result.steps if type(event(row)) is PcDismountProof)
        throw=next(row for row in result.steps if type(event(row)) is PcGiantThrowProof)
        self.assertLess(result.steps.index(dismount),result.steps.index(throw))
        self.assertFalse(pc_is_mounted(throw.state,'pc'))
        self.assertEqual(event(throw).segment.completed_zone_ids,('arena:zone:-1','arena:zone:-2'))

    def test_declared_landing_occupant_receives_real_stagger_before_stomp(self):
        from towr.domain.giant_models import GiantThrowDeclaration
        from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
        from towr.domain.condition_models import Condition
        source=battle()
        landing=GiantThrowDeclaration(source.enemy_activation_order[0],1,'arena:zone:0','gm:land','ally:1')
        source=replace(source,battlefield=replace(source.battlefield,giant_throws=(landing,)))
        frames,_=run_prepared(source,5)
        throw,=tuple(row for _,row,_ in frames if type(row) is PcGiantThrowProof)
        wave,=tuple(row for _,row,_ in frames if type(row) is PcGiantLandingProof)
        _,price,after=next((prior,row,following) for prior,row,following in frames if type(row) is PcWarpedFormTargetProof)
        self.assertEqual(throw.on_top_actor_id,'ally:1')
        self.assertEqual(wave.target_ids,('ally:1',))
        self.assertEqual(price.activation_id,wave.activation_id)
        self.assertEqual(price.request.target_id,'ally:1')
        self.assertTrue(after.participant('ally:1').injury.conditions.has(Condition.STAGGERED))

    def test_declared_parked_landing_body_receives_stagger(self):
        from tests.integration.test_gullet_native import bilocated
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.giant_models import GiantThrowDeclaration
        from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
        source=bilocated(battle(),actor='ally:1',physical='first')
        landing=GiantThrowDeclaration(source.enemy_activation_order[0],1,'arena:zone:0','gm:land',
            'ally:1',BilocationBody.SECOND)
        source=replace(source,battlefield=replace(source.battlefield,giant_throws=(landing,)))
        result=run_native(self,source,TableDie(5))
        throw=next(event(step) for step in result.steps if type(event(step)) is PcGiantThrowProof)
        wave=next(event(step) for step in result.steps if type(event(step)) is PcGiantLandingProof)
        target=next(event(step) for step in result.steps if type(event(step)) is PcWarpedFormTargetProof)
        self.assertEqual(wave.body_targets,(('ally:1',throw.landing_body),))
        self.assertNotEqual(throw.landing_body.body_id,'ally:1')
        self.assertEqual(target.request.bilocation_target,throw.landing_body)

    def test_three_wounds_disable_independent_stomp(self):
        source=battle()
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_giant_models import giant_profile_enabled
        from towr.domain.giant_models import giant_table_profiles
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        state=prepare_pc_melee_state(source)
        actor=source.enemy_activation_order[0]
        npc=state.enemy(actor)
        wounded=replace(npc,state=replace(npc.state,injury=replace(npc.state.injury,wounds=3)))
        view=MorrPhysicalView(state,{'enemies':(wounded,)})
        stomp=giant_table_profiles()[4]
        self.assertTrue(giant_profile_enabled(state,actor,stomp))
        self.assertFalse(giant_profile_enabled(view,actor,stomp))

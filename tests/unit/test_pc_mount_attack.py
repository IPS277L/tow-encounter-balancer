"""Mount Abilities retain their source independently of the rider's equipment."""
from dataclasses import replace
import unittest

from tests.unit.test_pc_demigryph import reserved
from towr.domain.armour_models import ArmourLoadout, BodyArmour
from towr.domain.pc_mount_attack_models import (
    PcMountedAttackMode, PcMountAttackAbility, build_pc_mounted_attack_intent,
    pc_mount_attack_profile, pc_mounted_attack_test, prepare_pc_mounted_attack,
)
from towr.domain.pc_mount_models import CombatMount,MONSTROSITY_MOUNTS
from towr.domain.test_models import InlineProfile


def charged_mount_attack(*, actor='pc1', rider_staggered=False, mount_staggered=False):
    """Preparation snapshot with a real completed Charge, no invented roll."""
    from tests.support.pc_tactics_fixtures import tactical_snapshot
    from tests.unit.test_pc_battlefield_manoeuvre import reserve_native, NoRoll
    from towr.domain.condition_models import Condition
    from towr.domain.pc_battlefield_models import PcBattlefieldSpec
    from towr.domain.pc_battlefield_manoeuvre_models import (
        build_pc_battlefield_charge, battlefield_after_manoeuvre, PcBattlefieldChargeProof,
    )
    from towr.domain.pc_melee_result_models import initial_pc_melee_state, PcMeleeStep, build_pc_melee_attack
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.turn_models import CombatTurnStartRequest
    from towr.rules.turn_resolution import start_combat_turn
    from towr.rules.charge_action_execution import execute_charge_movement
    source=reserved(actor=actor,mount=CombatMount.HORSE).source
    source=replace(source,battlefield=PcBattlefieldSpec(RangedWeaponRange.SHORT,RangedWeaponRange.LONG),
        facts=replace(source.facts,all_opponents_close=False))
    if actor=='pc1':
        state=tactical_snapshot(source)
        target='minion1'
        if rider_staggered:
            member=state.participant(actor)
            member=replace(member,injury=replace(member.injury,
                conditions=member.injury.conditions.with_condition(Condition.STAGGERED)))
            state=replace(state,party=(member,))
    else:
        state=initial_pc_melee_state(source)
        clock=replace(state.round_state,completed_turn_entity_ids=source.pc_activation_order)
        state=replace(state,round_state=start_combat_turn(CombatTurnStartRequest('start',clock,actor)).state)
        target='pc1'
        if rider_staggered:
            enemy=state.enemy(actor)
            enemy=replace(enemy,state=replace(enemy.state,injury=replace(enemy.state.injury,
                conditions=enemy.state.injury.conditions.with_condition(Condition.STAGGERED))))
            state=replace(state,enemies=(enemy,))
    if mount_staggered:
        bodies=[]
        for body in state.companions:
            if body.rider_id==actor:
                injury=body.snapshot.state.injury
                injury=replace(injury,conditions=injury.conditions.with_condition(Condition.STAGGERED))
                body=replace(body,snapshot=replace(body.snapshot,state=replace(body.snapshot.state,injury=injury)))
            bodies.append(body)
        state=replace(state,companions=tuple(bodies))
    state=reserve_native(state)
    request=build_pc_battlefield_charge(state,target)
    movement=execute_charge_movement(request,NoRoll())
    proof=PcBattlefieldChargeProof(request,movement,state.battlefield,
        battlefield_after_manoeuvre(state,movement,target))
    state=PcMeleeStep(state,proof).state
    intent=build_pc_explicit_attack_weapon_intent(state,actor,target,pc_melee_action_id(state,actor),mount_attack=True)
    return state,build_pc_melee_attack(state,weapon_intent=intent)[0]


class PcMountedAttackTests(unittest.TestCase):
    def test_charge_keeps_rider_and_mount_staggered_independent_for_both_sides(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        from towr.rules.attack_action_execution import execute_attack_action
        from tests.unit.test_pc_demigryph import Ones
        for actor in ('pc1','minion1'):
            for rider in (False,True):
                for mount in (False,True):
                    with self.subTest(actor=actor,rider=rider,mount=mount):
                        state,request=charged_mount_attack(actor=actor,rider_staggered=rider,mount_staggered=mount)
                        self.assertEqual(request.charge_movement,current_pc_charge(state,actor))
                        self.assertIs(request.charge_movement.conditions.has(Condition.STAGGERED),rider)
                        self.assertIs(request.kernel_request.attack.attacker_is_staggered,mount)
                        result=execute_attack_action(request,Ones())
                        self.assertTrue(result.slot.executed)
                        self.assertEqual(len(result.state.active_turn.action_slots),1)

    def test_mounted_charge_rejects_missing_foreign_retained_or_changed_condition_source(self):
        from towr.domain.condition_models import Condition
        _,request=charged_mount_attack(rider_staggered=True)
        body=request.mount_attacker
        foreign=replace(body,rider_id='other',snapshot=replace(body.snapshot,
            state=replace(body.snapshot.state,actor_id='other:mount')))
        changed=replace(body,snapshot=replace(body.snapshot,state=replace(body.snapshot.state,
            injury=replace(body.snapshot.state.injury,
                conditions=body.snapshot.state.injury.conditions.with_condition(Condition.STAGGERED)))))
        flipped=replace(request.kernel_request,attack=replace(request.kernel_request.attack,attacker_is_staggered=True))
        for update in (dict(mount_attacker=None),dict(mount_attacker=True),dict(mount_attacker=foreign),
                dict(mount_attacker=replace(body,retained_since_round=1)),dict(mount_attacker=changed),
                dict(kernel_request=flipped),dict(target_id='pc1'),dict(slot_index=2)):
            with self.subTest(update=update),self.assertRaises((TypeError,ValueError)):
                replace(request,**update)

    def test_all_mounts_use_their_printed_natural_attack(self):
        for mount in CombatMount:
            with self.subTest(mount=mount):
                ability, profile, damage = pc_mount_attack_profile(mount)
                if mount in MONSTROSITY_MOUNTS:
                    from towr.domain.pc_mount_attack_models import pc_mount_attack_abilities,pc_mount_weapon_skill
                    from towr.domain.pc_mount_companion_sources import mount_companion_profile
                    printed = mount_companion_profile(mount).definition.attacks
                    self.assertEqual(tuple(row.value for row in pc_mount_attack_abilities(mount)),tuple(row.id for row in printed))
                    for weapon, attack in zip(pc_mount_attack_abilities(mount),printed,strict=True):
                        self.assertEqual(pc_mount_attack_profile(mount,weapon),(weapon,attack.test_profile,attack.damage))
                        self.assertIs(pc_mount_weapon_skill(weapon),attack.skill)
                elif mount in (CombatMount.GIANT_WOLF, CombatMount.GIANT_SPIDER, CombatMount.GIANT_BOAR):
                    expected = {
                        CombatMount.GIANT_WOLF: (PcMountAttackAbility.CLAMPING_JAWS, InlineProfile(3,3), 3),
                        CombatMount.GIANT_SPIDER: (PcMountAttackAbility.POISONOUS_FANGS, InlineProfile(3,3), 3),
                        CombatMount.GIANT_BOAR: (PcMountAttackAbility.GORING_TUSKS, InlineProfile(3,4), 3),
                    }
                    self.assertEqual((ability, profile, damage.base), expected[mount])
                elif mount is CombatMount.DEMIGRYPH:
                    self.assertEqual((ability, profile, damage.base),
                        (PcMountAttackAbility.WICKED_CLAWS, InlineProfile(4, 4, 8), 5))
                elif mount is CombatMount.GREAT_STAG:
                    self.assertEqual((ability,profile,damage.base),
                        (PcMountAttackAbility.ANTLERS,InlineProfile(4,3,8),6))
                    self.assertEqual(pc_mount_attack_profile(mount,PcMountAttackAbility.TRAMPLE)[1],InlineProfile(5,3,10))
                else:
                    self.assertEqual((ability, profile, damage.base),
                        (PcMountAttackAbility.HOOVES, InlineProfile(3, 3, 6), 3))

    def test_mount_abilities_do_not_receive_rider_sword_or_agilulf_ratings(self):
        loadout=ArmourLoadout((BodyArmour.AGILULF,), BodyArmour.AGILULF)
        state=reserved(mount=CombatMount.HORSE,armour=loadout)
        test=pc_mounted_attack_test(state,'pc1','minion1','mount:test')
        self.assertEqual(test.profile,InlineProfile(3,3,6))
        self.assertFalse(any('sword' in item.rule_id or 'agilulf' in item.rule_id for item in test.dice_modifiers))
        kernel,_=prepare_pc_mounted_attack(state,'pc1','minion1','mount')
        self.assertEqual(kernel.attack.impact_spec.damage.base,3)
        self.assertEqual(kernel.attack.impact_spec.damage_modifiers,())
        self.assertFalse(kernel.attack.impact_spec.ignores_armour)

    def test_retained_primary_intent_has_actual_mount_actor_target_and_clock(self):
        state=reserved(mount=CombatMount.HORSE)
        intent=build_pc_mounted_attack_intent(state,'pc1','minion1')
        self.assertIs(intent.mode,PcMountedAttackMode.MOUNT)
        self.assertEqual(intent.weapon_instance_id,'pc1:mount:horse:hooves')
        self.assertEqual(intent.source_round,state.round_state)
        with self.assertRaises(ValueError):
            replace(intent,actor_id='minion1')
        with self.assertRaises(ValueError):
            replace(intent,target_id='pc1')
        with self.assertRaises(ValueError):
            _=replace(intent,mode=PcMountedAttackMode.RIDER).weapon_instance_id


if __name__=='__main__':unittest.main()

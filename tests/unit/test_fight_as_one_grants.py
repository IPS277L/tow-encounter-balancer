"""Actual completed Attack sources and narrow second-action permission, PG76."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_demigryph import reserved,Ones
from tests.unit.test_talent_actor_source import paid_talent
from towr.domain.pc_melee_result_models import build_pc_melee_attack,pc_melee_action_id
from towr.domain.pc_mount_attack_models import PcMountAttackAbility,PcMountedAttackMode,build_pc_mounted_attack_intent
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_fight_as_one_models import FightAsOneGrant,FIGHT_AS_ONE_RULE_ID
from towr.domain.turn_models import CombatActionSlot,CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant,CombatSide
from towr.rules.attack_action_execution import execute_attack_action
from towr.rules.turn_resolution import reserve_combat_action_slot


def grant_source(*,natural=False):
    state=reserved(mount=CombatMount.HORSE,enemies=2)
    actor='pc1';target='minion1'
    identifier=pc_melee_action_id(state,actor)
    intent=build_pc_explicit_attack_weapon_intent(state,actor,target,identifier,mount_attack=natural)
    request=build_pc_melee_attack(state,weapon_intent=intent)[0]
    result=execute_attack_action(request,Ones())
    mount=next(row for row in state.mounts if row.actor_id==actor)
    mount_intent=build_pc_mounted_attack_intent(state,actor,target,mode=PcMountedAttackMode.MOUNT) if natural else None
    return FightAsOneGrant(actor,1,'actual:fight:reserve',paid_talent(TalentId.FIGHT_AS_ONE),request,result,
        intent,mount,'minion2',PcMountAttackAbility.HOOVES,CombatSide.OPPOSITION,mount_intent)


class FightAsOneGrantTests(TestCase):
    def test_fate_or_an_ability_id_alone_cannot_open_an_ordinary_third_slot(self):
        declaration=CombatActionDeclaration(CombatActionKind.ATTACK)
        for grant,rule in ((ActionSlotGrant.FATE,None),(ActionSlotGrant.ABILITY,FIGHT_AS_ONE_RULE_ID)):
            with self.subTest(grant=grant),self.assertRaises((ValueError,TypeError)):
                CombatActionSlot(3,declaration,grant,rule)

    def test_exact_first_attack_grants_one_different_target_natural_action(self):
        grant=grant_source()
        before=grant.source_attack.state
        request=CombatActionSlotRequest(grant.slot_request_id,before,grant.actor_id,
            CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,
            FIGHT_AS_ONE_RULE_ID,fight_as_one=grant)
        result=reserve_combat_action_slot(request)
        self.assertEqual(len(result.state.active_turn.action_slots),2)
        self.assertEqual(result.slot.fight_as_one,grant)
        self.assertEqual(result.slot.index,2)
        self.assertFalse(result.slot.closed)
        self.assertEqual(result.state.completed_turn_entity_ids,before.completed_turn_entity_ids)
        self.assertEqual(replace(deepcopy(result.state)),result.state)
        with self.assertRaises((ValueError,TypeError)):reserve_combat_action_slot(replace(request,state=result.state))

    def test_first_weapon_cannot_claim_a_mount_source_that_the_executed_attack_did_not_use(self):
        grant=grant_source()
        forged=replace(grant.first_weapon_intent,mount_attack=True,attack_use=None)
        with self.assertRaises((TypeError,ValueError)):
            replace(grant,first_weapon_intent=forged)

    def test_wrong_actor_round_target_talent_or_natural_weapon_cannot_grant(self):
        grant=grant_source()
        for update in (dict(actor_id='other'),dict(round_number=2),dict(round_number=True),
                dict(target_id='minion1'),dict(target_id='pc1'),
                dict(owned_talent=paid_talent(TalentId.MIGHTY_BLOW)),dict(target_side=CombatSide.PLAYERS_AND_ALLIES),
                dict(mount_weapon=PcMountAttackAbility.WICKED_CLAWS),dict(first_mount_intent=True),
                dict(source_mount=replace(grant.source_mount,mounted=False))):
            with self.subTest(update=update),self.assertRaises((ValueError,TypeError)):
                replace(grant,**update)

    def test_natural_primary_cannot_repeat_its_only_mount_weapon(self):
        with self.assertRaisesRegex(ValueError,'repeat the first mount weapon'):
            grant_source(natural=True)

    def test_id_alone_and_unrelated_ability_cannot_authorize_repeat_attack(self):
        grant=grant_source();clock=grant.source_attack.state
        with self.assertRaisesRegex(ValueError,'Rule ID alone'):
            CombatActionSlotRequest(grant.slot_request_id,clock,grant.actor_id,
                CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,FIGHT_AS_ONE_RULE_ID)
        with self.assertRaisesRegex(ValueError,'repeat the same action'):
            reserve_combat_action_slot(CombatActionSlotRequest('ordinary',clock,grant.actor_id,
                CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,'unrelated:ability'))
        request=CombatActionSlotRequest(grant.slot_request_id,clock,grant.actor_id,
            CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,FIGHT_AS_ONE_RULE_ID,
            fight_as_one=grant)
        forged=deepcopy(request)
        object.__setattr__(forged.fight_as_one,'target_id','minion1')
        with self.assertRaises((ValueError,TypeError)):
            reserve_combat_action_slot(forged)

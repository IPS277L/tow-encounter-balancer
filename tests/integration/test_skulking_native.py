"""Actual Goblin crowd, paid Stealth and unopposed Backstabba."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle
from tests.integration.test_giant_native import run_prepared
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_skulking_models import SKULKING_MENACE_RULE_ID
from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof,hidden_from_short_size
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.turn_models import CombatSide


def battle(*,count=6,printed=False,ambush=False):
    source=magic_battle('sword',count=count,rounds=2,pc_strength=1,npc_toughness=20)
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,initiative=2,awareness=2))
    enemies=[]
    for index,row in enumerate(source.enemies):
        actor=row.state.actor_id
        if printed:
            from towr.domain.pc_npc_catalog import PcBookNpcProfile,create_pc_book_npc
            enemies.append(create_pc_book_npc(PcBookNpcProfile.NASTY_SKULKER if index==0
                else PcBookNpcProfile.GOBLIN_WARRIOR_SPEAR,actor))
        else:
            support=NpcSupportSource('gm:skulker' if index==0 else 'gm:goblin',
                goblin=True,skulking_menace=index==0,backstabba=index==0)
            npc=replace(row.definition.generated_components,support=support,stealth=5,
                melee=5 if index==0 else 2)
            enemies.append(npc.participant(actor))
    return replace(source,party=(member,),enemies=tuple(enemies),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION if ambush else None),
        facts=replace(source.facts,no_ambush=not ambush))


class SkulkingTests(TestCase):
    def test_paid_hiding_without_cover_and_real_attack_backstab(self):
        actor='generated-npc:1'
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        from tests.support.magic_weapon_battles import Threes
        frames=[]
        result=run_prepared_pc_melee(prepare_pc_melee_scenario(battle(ambush=True)),Threes(),
            on_transition=lambda before,proof,after:frames.append((before,proof,after)))
        self.addCleanup(result.close)
        hide=next((prior,row,after) for prior,row,after in frames if type(row) is PcShortSizeHidingProof)
        _,proof,after=hide
        self.assertEqual(proof.request.skulking_menace.actor_id,actor)
        self.assertEqual(len(proof.request.skulking_menace.goblin_ids),5)
        self.assertFalse(proof.request.has_cover_or_concealment)
        self.assertIn(SKULKING_MENACE_RULE_ID,proof.result.applied_rule_ids)
        self.assertTrue(hidden_from_short_size(after,actor,'pc'))
        attack=next(row for _,row,_ in frames if type(row) is PcAttackProof and row.request.actor_id==actor)
        self.assertIsNone(attack.request.kernel_request.attack.defender_test)
        self.assertEqual(attack.request.kernel_request.attack.impact_spec.damage.success_multiplier,2)

    def test_fewer_than_five_other_goblins_no_hiding_or_bonus(self):
        frames,_=run_prepared(battle(count=5),1)
        self.assertFalse(any(type(row) is PcShortSizeHidingProof for _,row,_ in frames))
        attack=next(row for _,row,_ in frames if type(row) is PcAttackProof and row.request.actor_id=='generated-npc:1')
        self.assertIsNotNone(attack.request.kernel_request.attack.defender_test)
        self.assertEqual(attack.request.kernel_request.attack.impact_spec.damage.success_multiplier,1)

    def test_printed_skulker_uses_printed_stealth(self):
        from towr.domain.pc_perception_models import declared_perception_stealth_profile
        from towr.domain.pc_npc_catalog import PcBookNpcProfile,get_pc_book_npc_entry
        definition=get_pc_book_npc_entry(PcBookNpcProfile.NASTY_SKULKER).definition
        profile=declared_perception_stealth_profile(definition)
        self.assertEqual((profile.characteristic,profile.skill),(3,5))

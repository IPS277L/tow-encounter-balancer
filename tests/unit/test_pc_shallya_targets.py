"""C59A lawful target preference over real PC/NPC ownership and GM facts."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_shallya_target_models import pc_shallya_preferred_targets,pc_shallya_merciful_attacker
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.turn_models import CombatSide


def player_victims(*,merciful=('minion1',),both_favoured=False,observed=True):
    scene=source(rank=1,deity=DeityId.SHALLYA)
    first=scene.party[0]
    first=replace(first,faith=replace(first.faith,strictures_observed=observed))
    second=replace(first,actor_id='other',pc=replace(first.pc,id=first.pc.id+':other'),
        fate=replace(first.fate,actor_id='other'),talents=first.talents if both_favoured else (),
        faith=first.faith if both_favoured else None,talent_facts=first.talent_facts if both_favoured else None,
        defeat_decisions=tuple(replace(row,attacker_id='other') for row in first.defeat_decisions))
    scene=replace(scene,party=(first,second),pc_activation_order=('pc','other'),enemy_target_priority=('pc','other'),
        battlefield=replace(scene.battlefield,faith_context=replace(scene.battlefield.faith_context,
            shallya_merciful_actor_ids=merciful)))
    return prepare_pc_melee_state(scene)


def npc_victims(*,ally=False):
    scene=source(rank=1,deity=DeityId.SHALLYA,held=True)
    member=scene.party[0]
    member=replace(member,talents=(),faith=None,talent_facts=None,target_priority=('minion1','minion2'),
        defeat_decisions=(member.defeat_decisions[0],replace(member.defeat_decisions[0],target_id='minion2')))
    priest=replace(npc(),talents=faith_talents(1,deity=DeityId.SHALLYA),faith=FaithBattleSource('gm:priest',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
    attacker='ally' if ally else 'pc'
    changes={}
    if ally:
        changes=dict(npc_allies=(npc().participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=('pc','ally'),enemy_target_priority=('pc','ally'),
            npc_defeat_decisions=tuple(MinionDefeatDecision(a,b,NpcDefeatDisposition.KILLED,True)
                for a,b in (('ally','minion1'),('ally','minion2'),('minion1','ally'),('minion2','ally'))))
    scene=replace(scene,party=(member,),enemies=(priest.participant('minion1'),npc().participant('minion2')),
        enemy_activation_order=('minion1','minion2'),battlefield=replace(scene.battlefield,
            faith_context=replace(scene.battlefield.faith_context,shallya_merciful_actor_ids=(attacker,))),**changes)
    return prepare_pc_melee_state(scene),attacker


class PcShallyaTargetTests(TestCase):
    def test_actual_paid_attack_freezes_the_preferred_target_before_kernel_dice(self):
        from tests.integration.test_pc_morr_combat import start_attack,Constant
        from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import complete_pc_melee_step,_Decisions
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        before,attacker=npc_victims()
        reserved=start_attack(before)
        intent=build_pc_attack_weapon_intent(reserved)
        self.assertEqual(attacker,'pc')
        self.assertEqual(intent.target_id,'minion2')
        proof=resolve_reserved_pc_step(reserved,Constant(10),_Decisions())
        self.assertEqual(proof.request.target_id,'minion2')
        self.assertEqual(proof.weapon_intent.target_id,'minion2')
        after=complete_pc_melee_step(reserved,proof).state
        self.assertEqual(after.history[-1],proof)
        self.assertEqual(after.enemy('minion1').state.injury,before.enemy('minion1').state.injury)
        validate_pc_melee_state_source(after)

    def test_both_sides_and_allied_npc_prefer_real_other_victim_in_existing_order(self):
        state=player_victims()
        original=deepcopy(state)
        self.assertEqual(pc_shallya_preferred_targets(state,'minion1',('pc','other')),('other',))
        self.assertEqual(pc_shallya_preferred_targets(state,'minion1',('other','pc')),('other',))
        self.assertEqual(state,original)
        for ally in (False,True):
            with self.subTest(ally=ally):
                state,attacker=npc_victims(ally=ally)
                self.assertEqual(pc_shallya_preferred_targets(state,attacker,('minion1','minion2')),('minion2',))

    def test_sole_legal_or_fixed_target_and_all_favoured_victims_remain_attackable(self):
        state=player_victims()
        self.assertEqual(pc_shallya_preferred_targets(state,'minion1',('pc',)),('pc',))
        self.assertEqual(pc_shallya_preferred_targets(state,'minion1',()),())
        state=player_victims(both_favoured=True)
        self.assertEqual(pc_shallya_preferred_targets(state,'minion1',('pc','other')),('pc','other'))

    def test_missing_gm_fact_is_not_human_origin_or_an_implicit_exemption(self):
        state=player_victims(merciful=None)
        with self.assertRaisesRegex(ValueError,'explicit initial GM'):
            pc_shallya_preferred_targets(state,'minion1',('pc','other'))
        state=player_victims(merciful=())
        self.assertEqual(pc_shallya_preferred_targets(state,'minion1',('pc','other')),('pc','other'))
        state=player_victims(merciful=None,observed=False)
        self.assertEqual(pc_shallya_preferred_targets(state,'minion1',('pc','other')),('pc','other'))

    def test_candidates_are_distinct_exact_current_bodies(self):
        state=player_victims()
        for candidates in (['pc','other'],('pc','pc'),('future:body','pc'),(True,'pc')):
            with self.subTest(candidates=candidates),self.assertRaises((ValueError,TypeError)):
                pc_shallya_preferred_targets(state,'minion1',candidates)

    def test_paid_reinforcement_uses_its_own_flag_and_canonical_wolf_is_not_human(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import PcMeleeStep
        scene=reinforcement_source()
        context=scene.battlefield.faith_context
        offer=context.miracle_offers[0]
        generated=offer.reinforcements[1]
        specs=(offer.reinforcements[0],replace(generated,id='merciful',shallya_merciful=True),
            replace(generated,id='not-merciful',shallya_merciful=False),replace(generated,id='unknown'))
        scene=replace(scene,battlefield=replace(scene.battlefield,
            faith_context=replace(context,miracle_offers=(replace(offer,reinforcements=specs),))))
        before=prepare_pc_melee_state(scene)
        paid=build_pc_miracle(before,'pc',offer.id)
        after=PcMeleeStep(before,paid).state
        ids=tuple(row.source.actor_id for row in after.reinforcements)
        self.assertFalse(pc_shallya_merciful_attacker(after,ids[0]))
        self.assertTrue(pc_shallya_merciful_attacker(after,ids[1]))
        self.assertFalse(pc_shallya_merciful_attacker(after,ids[2]))
        with self.assertRaisesRegex(ValueError,'reinforcement GM mercy'):
            pc_shallya_merciful_attacker(after,ids[3])
        self.assertEqual(after.source.npc_activation_order,('minion1',))
        self.assertTrue(all(not hasattr(row.snapshot.state,'fate') for row in after.reinforcements))

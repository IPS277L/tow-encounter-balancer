"""Priest of Taal and shared woodland terrain, GM1.1 VII102/114/143–152."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.faith_favour_models import FaithFavourTestPurpose
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_investigation_models import PcInvestigationOpportunity,InvestigationKind,PcInvestigationProof
from towr.domain.pc_taal_priest_models import (
    PcWildernessZone,PcInnateTanglefoot,PcInnateTanglefootProof,
    TAAL_INNATE_FAVOUR_RULE_ID,TAAL_INNATE_TANGLEFOOT_DECLARATION,
)
from towr.domain.pc_terrain_models import PcTerrainTraversalProof
from towr.domain.test_models import Skill,TestQuality
from towr.domain.turn_models import CombatSide


def priest_source(*,woodland=True):
    source=magic_battle('sword',distance='medium',rounds=1)
    original=source.enemies[0]
    priest=replace(original.definition.generated_components,
        support=NpcSupportSource('gm:priest',taals_favour=True,tanglefoot=True),
        initiative=4,awareness=4,stealth=4)
    forest=PcWildernessZone(1,'gm:woods',woodland,woodland,True,woodland)
    return replace(source,enemies=(priest.participant(original.state.actor_id),),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,wilderness_zones=(forest,)),
        facts=replace(source.facts,no_ambush=False))


class TaalPriestNativeTests(PcPreparedAssertions, TestCase):
    def test_paid_tanglefoot_creates_actual_terrain_for_others(self):
        source=priest_source(woodland=False)
        actor=source.enemy_activation_order[0]
        declaration=PcInnateTanglefoot(actor,1,1,'gm:brush')
        source=replace(source,battlefield=replace(source.battlefield,innate_tanglefoot=(declaration,)))
        result=run_native(self,source,Constant(10))
        proof,=(row for row in result.state.history if type(row) is PcInnateTanglefootProof)
        self.assertEqual(proof.use,declaration)
        self.assertEqual(proof.receipt.declaration,TAAL_INNATE_TANGLEFOOT_DECLARATION)
        self.assertTrue(proof.round_state.active_turn.action_slots[0].closed)
        self.assertFalse(any(row.actor_id==actor for row in result.state.faith_actors))
        crossing,=(row for row in result.state.history if type(row) is PcTerrainTraversalProof)
        self.assertEqual(crossing.request.actor_id,'pc')
        self.assertEqual(crossing.request.crossed_zone_ids,(source.facts.zone_id+':zone:1',))
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_woodland_cause_is_independent_of_other_difficult_terrain(self):
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_scene_feature_models import difficult_terrain_crossed,PcZoneFeatures
        source=priest_source()
        actor=source.enemy_activation_order[0]
        zone=source.facts.zone_id+':zone:1'
        state=initial_pc_melee_state(source)
        self.assertEqual(difficult_terrain_crossed(state,actor,state.battlefield,(),moved=True),())
        self.assertEqual(difficult_terrain_crossed(state,'pc',state.battlefield,(zone,),moved=True),(zone,))
        source=replace(source,battlefield=replace(source.battlefield,zone_features=(PcZoneFeatures(1,True),)))
        state=initial_pc_melee_state(source)
        self.assertEqual(difficult_terrain_crossed(state,actor,state.battlefield,(),moved=True),(zone,))
        for flag in ('child_of_the_forest','snipers_nest'):
            npc=replace(source.enemies[0].definition.generated_components,
                support=NpcSupportSource('gm:woods',**{flag:True}))
            state=initial_pc_melee_state(replace(source,enemies=(npc.participant(actor),)))
            self.assertEqual(difficult_terrain_crossed(state,actor,state.battlefield,(),moved=True),())
            self.assertEqual(difficult_terrain_crossed(state,'pc',state.battlefield,(zone,),moved=True),(zone,))

    def test_wilderness_hunt_track_stealth_actual_tests_and_following_fact(self):
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_favour_models import TaalFollowingFact
        from towr.domain.pc_faith_world_favour_models import pc_faith_world_favours
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        source=priest_source()
        actor=source.enemy_activation_order[0]
        for purpose,skill in ((FaithFavourTestPurpose.HUNT,Skill.ATHLETICS),
                (FaithFavourTestPurpose.TRACK,Skill.AWARENESS),
                (FaithFavourTestPurpose.WILDERNESS_STEALTH,Skill.STEALTH)):
            with self.subTest(purpose=purpose):
                opportunity=PcInvestigationOpportunity('actual:'+purpose.value,actor,1,InvestigationKind.LORE_TEST,
                    1,skill=skill,gm_confirmation_id='gm:wilderness',wilderness_purpose=purpose)
                battle=replace(source,battlefield=replace(source.battlefield,investigation_opportunities=(opportunity,)))
                result=run_native(self,battle,Constant(10))
                proof,=(row for row in result.state.history if type(row) is PcInvestigationProof)
                self.assertEqual(proof.opportunity,opportunity)
                self.assertEqual(proof.actor_id,actor)
                self.assertIn(TAAL_INNATE_FAVOUR_RULE_ID,tuple(row.rule_id for row in proof.test.quality_modifiers))
                self.assertIs(proof.result.trace.quality,TestQuality.GLORIOUS)
                self.assertFalse(result.state.faith_actors)
        fact=TaalFollowingFact('gm:follow',actor,True,True)
        context=FaithSceneContext('gm:w',(),(),world=FaithWorldContext('gm:w',('pc',actor),taal_following=(fact,)))
        state=initial_pc_melee_state(replace(source,battlefield=replace(source.battlefield,faith_context=context)))
        self.assertEqual(pc_faith_world_favours(state,actor).following,((fact,True),))
        self.assertFalse(state.faith_actors)

    def test_generated_priest_move_quietly_uses_glorious_wilderness_test(self):
        from random import Random
        import json
        from tests.support.magic_weapon_fixtures import request
        from tests.integration.test_distract_native import first_step
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof,hidden_from_short_size
        from towr.domain.talent_catalog import TalentId
        raw=request('staff')
        raw['party'][0]['characteristics']['initiative']=2
        raw['party'][0]['skills']['awareness']=2
        raw['party'][0]['resources']['fate']=0
        raw['npc_count']=dict(minimum=1,maximum=1)
        raw['search_space'].update(agility=[4],stealth=[5],mount=[None],allowed_talents=['vanguard'])
        raw['scene'].update(range='long',ambush='opposition',zone_features=[dict(index=0,cover=True)])
        command=parse_dynamic_encounter_request(json.dumps(raw))
        rng=Random(42)
        npc=next(row for row in (command.request.sample_npc(rng) for _ in range(24))
            if any(t.id is TalentId.VANGUARD for t in row.talents))
        npc=replace(npc,support=NpcSupportSource('gm:priest',taals_favour=True))
        source=command.request.scenario((npc,),'taal:move-quietly')
        source=replace(source,battlefield=replace(source.battlefield,wilderness_zones=tuple(
            PcWildernessZone(index,'gm:woods',True,True,True) for index in range(3))))
        step=first_step(source,PcShortSizeHidingProof,rng=Constant(1))
        self.assertEqual(step.proof.actor_id,'generated-npc:1')
        test=step.proof.request.opposed_test.initiator
        self.assertIn(TAAL_INNATE_FAVOUR_RULE_ID,tuple(row.rule_id for row in test.quality_modifiers))
        self.assertIs(step.proof.result.opposed_test_result.initiator.trace.quality,TestQuality.GLORIOUS)
        self.assertTrue(hidden_from_short_size(step.state,'generated-npc:1','pc'))

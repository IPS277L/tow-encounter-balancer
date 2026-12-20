"""Ranald reduction reaches actual K1 fall preparation; no battle-gate claim."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_falling import view
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_faith_favour_components import favour
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_ranald_fall_models import RanaldFallReduction
from towr.domain.pc_faith_models import initial_pc_faith
from towr.domain.pc_falling_models import expected_pc_falling_request
from towr.domain.resolution_models import HazardExposureRequest
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.test_models import Skill


class RanaldFallingTests(TestCase):
    def test_current_ranald_actor_source_reduces_the_gm_rating_for_pc_and_npc(self):
        for npc in (False,True):
            with self.subTest(npc=npc):
                state=view(npc=npc)
                state.morr_protections=()
                actor='minion1' if npc else 'pc'
                talents=faith_talents(1,deity=DeityId.RANALD)
                facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN)
                faith=FaithBattleSource('gm:ranald',True,0)
                if npc:
                    components=replace(state.source.enemies[0].definition.generated_components,
                        talents=talents,talent_facts=facts,faith=faith)
                    state.source=replace(state.source,enemies=(components.participant(actor),))
                    definition=state.source.enemies[0].definition
                    state.enemies=tuple(replace(row,definition=definition,
                        state=replace(row.state,definition_id=definition.id)) if row.state.actor_id==actor else row
                        for row in state.enemies)
                    state.enemy=lambda identifier:next(row for row in state.enemies if row.state.actor_id==identifier)
                else:
                    member=replace(state.source.party[0],talents=talents,talent_facts=facts,faith=faith)
                    state.source=replace(state.source,party=(member,))
                state.faith_actors=initial_pc_faith(state.source)
                actual=expected_pc_falling_request(state)
                self.assertEqual(actual.exposure.rating,1)
                self.assertEqual(actual.exposure.ranald_fall.base_rating,2)
                self.assertEqual(actual.exposure.ranald_fall.observance.source.actor_id,actor)
                self.assertEqual(actual.exposure.ranald_fall.observance,state.faith_actors[0].observance)

    def test_zero_and_combined_reductions_retain_the_whole_original_chain(self):
        from tests.unit.test_acrobatic_falling import acrobatic_view
        reduction=RanaldFallReduction(FaithObservanceLedger(favour(DeityId.RANALD)),1)
        exposure=HazardExposureRequest('fall','fall:test',0,Skill.ATHLETICS,'fall',True,(Condition.PRONE,),ranald_fall=reduction)
        self.assertEqual(exposure.rating,0)
        acrobatic=expected_pc_falling_request(acrobatic_view(rating=7)).exposure.acrobatic_fall
        ranald=replace(reduction,base_rating=acrobatic.rating)
        combined=replace(exposure,rating=1,acrobatic_fall=acrobatic,ranald_fall=ranald)
        self.assertEqual((combined.acrobatic_fall.base_rating,combined.ranald_fall.base_rating,combined.rating),(7,3,1))
        with self.assertRaises(ValueError):replace(combined,ranald_fall=replace(ranald,base_rating=7),rating=3)
        with self.assertRaises(ValueError):replace(exposure,ranald_fall=None)
        with self.assertRaises(ValueError):replace(exposure,avoidance_skill=Skill.ENDURANCE)
        with self.assertRaises(ValueError):replace(exposure,ranald_fall=replace(reduction,base_rating=0))

    def test_missing_current_favour_and_boolean_base_cannot_authorise_reduction(self):
        with self.assertRaises(ValueError):RanaldFallReduction(FaithObservanceLedger(favour(DeityId.MORR)),2)
        with self.assertRaises(ValueError):RanaldFallReduction(FaithObservanceLedger(favour(DeityId.RANALD,active=False)),2)
        with self.assertRaises(TypeError):RanaldFallReduction(FaithObservanceLedger(favour(DeityId.RANALD)),True)

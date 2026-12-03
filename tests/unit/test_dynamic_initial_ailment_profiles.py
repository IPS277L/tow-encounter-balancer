"""Initial symptoms retain real generated resistance before trial dice."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.integration.test_dynamic_encounter import request
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind,FaithAilmentState
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


class InitialAilmentProfileTests(TestCase):
    def test_numeric_npc_uses_declared_endurance_without_acquiring_faith(self):
        base=request()
        illness=FaithAilment('fever','gm:fever',FaithAilmentKind.DISEASE,
            frozenset((Condition.CRITICALLY_INJURED,)))
        context=FaithSceneContext('gm:scene',(),(),ailments=(
            FaithAilmentState('generated-npc:1',(illness,)),))
        source=replace(base,minimum_npcs=1,maximum_npcs=1,
            party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in base.party),
            facts=replace(base.facts,can_leave_zone=True),space=replace(base.space,endurance=(2,6)),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,faith_context=context))
        original=deepcopy(source)
        first=source.sample_npc(Random(17));second=source.sample_npc(Random(17))
        self.assertEqual(first,second)
        self.assertIn(first.endurance,(2,6))
        self.assertIsNone(first.faith)
        self.assertTrue(source.space.contains(first))
        scenario=source.scenario((first,),'initial-illness')
        self.assertEqual(scenario.battlefield.faith_context.ailments,context.ailments)
        self.assertEqual(source,original)


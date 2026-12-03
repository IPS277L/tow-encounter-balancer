"""C60 generates declared scene Test profiles before any combat dice."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.integration.test_dynamic_encounter import request
from towr.domain.condition_models import Condition
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_faith_admission_models import validate_pc_faith_execution_source
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill
from towr.domain.water_scene_models import (
    WaterScene,WaterZoneFact,WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency,
)


class PlanningRandom(Random):
    """Ordinary proposal RNG is available; calling combat dice is a failure."""
    def __init__(self,seed):
        super().__init__(seed)
        self.choice_calls=0

    def choice(self,values):
        self.choice_calls+=1
        return super().choice(values)

    def randint(self,*args):raise AssertionError('trial dice cannot run during water source preparation')


def water_request(*,skills=(Skill.RECALL,Skill.WILLPOWER,Skill.DEXTERITY,Skill.AWARENESS,
        Skill.LEADERSHIP,Skill.BRAWN),critical=True):
    source=request()
    space=replace(source.space,weapon=(GeneratedWeapon.STAFF,),weapon_count=(1,),armour=(None,),shield=(None,),
        allowed_talents=(),reason=(7,8),recall=(2,6),willpower=(7,9),initiative=(6,7),
        dexterity=(3,6),awareness=(2,5),fellowship=(5,6),leadership=(2,6),brawn=(2,5),endurance=(2,6))
    party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT,
        pc=replace(member.pc,reason=3,willpower=4,recall=4,initiative=3,dexterity=4,
            awareness=4,fellowship=3,leadership=4,brawn=4)) for member in source.party)
    zone=source.facts.zone_id+':zone:0'
    facts=tuple(WaterHazardFact('water:'+skill.value,'gm:'+skill.value,zone,WaterHazardKind.OTHER_WATER,
        WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.END_OWN_TURN,
        skill,1,False,(Condition.DRAINED,)) for skill in skills)
    if critical:
        facts=(*facts,WaterHazardFact('water:critical','gm:critical',zone,WaterHazardKind.OTHER_WATER,
            WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.END_OWN_TURN,
            Skill.ATHLETICS,1,False,(Condition.CRITICALLY_INJURED,)))
    return replace(source,party=party,space=space,facts=replace(source.facts,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            water=WaterScene((WaterZoneFact('river','gm:river',zone,True),),hazards=facts)))


class DynamicWaterProfileTests(TestCase):
    def assert_declared(self,source,npc):
        for name in ('reason','recall','willpower','initiative','dexterity','awareness','fellowship','leadership','brawn','endurance'):
            self.assertIn(getattr(npc,name),getattr(source.space,name),name)
        self.assertTrue(source.space.contains(npc))
        self.assertIsNone(npc.faith)
        self.assertEqual(npc.talents,())

    def test_nonfaith_sampling_uses_declared_scene_profiles_and_preserves_seed_and_source(self):
        source=water_request();original=deepcopy(source)
        first_rng=PlanningRandom(37);second_rng=PlanningRandom(37)
        first=source.sample_npc(first_rng);second=source.sample_npc(second_rng)
        self.assertEqual(first,second)
        self.assertEqual(first_rng.getstate(),second_rng.getstate())
        self.assertGreater(first_rng.choice_calls,0)
        self.assert_declared(source,first)
        self.assertEqual(source,original)
        before=first_rng.getstate()
        scenario=source.scenario((first,),'water:sample')
        validate_pc_faith_execution_source(scenario)
        self.assertEqual(first_rng.getstate(),before)
        self.assertEqual(scenario.enemies[0],first.participant('generated-npc:1'))

    def test_preparation_preserves_existing_profiles_and_consumes_no_more_choices(self):
        source=water_request()
        npc=source.sample_npc(PlanningRandom(13))
        rng=PlanningRandom(2);before=rng.getstate()
        actual=source._prepare_generated_test_profiles(npc,rng)
        self.assertIs(actual,npc)
        self.assertEqual(rng.choice_calls,0)
        self.assertEqual(rng.getstate(),before)
        self.assert_declared(source,actual)

    def test_missing_critical_and_other_declared_profiles_are_filled_from_finite_ranges(self):
        source=water_request()
        raw=source.space.sample(PlanningRandom(11))
        raw=replace(raw,reason=None,recall=None,willpower=None,initiative=None,dexterity=None,
            awareness=None,fellowship=None,leadership=None,brawn=None,endurance=None)
        original=deepcopy(raw)
        actual=source._prepare_generated_test_profiles(raw,PlanningRandom(23))
        self.assert_declared(source,actual)
        self.assertIsNone(raw.endurance)
        self.assertEqual(raw,original)
        validate_pc_faith_execution_source(source.scenario((actual,),'water:prepared-missing'))

    def test_numeric_component_mutation_keeps_profiles_admitted_and_reproducible(self):
        source=water_request();parent=source.sample_npc(PlanningRandom(5));original=deepcopy(parent)
        rng=PlanningRandom(17);repeat=PlanningRandom(17)
        first=source._prepare_generated_test_profiles(source.space.mutate(parent,rng),rng)
        second=source._prepare_generated_test_profiles(source.space.mutate(parent,repeat),repeat)
        self.assertEqual(first,second)
        self.assertNotEqual(first,parent)
        self.assertEqual(rng.getstate(),repeat.getstate())
        self.assertEqual(parent,original)
        self.assert_declared(source,first)
        validate_pc_faith_execution_source(source.scenario((first,),'water:mutated'))

    def test_missing_player_profile_rejects_source_before_any_trial_rng(self):
        source=water_request(skills=(Skill.RECALL,),critical=False)
        rng=PlanningRandom(19);npc=source.sample_npc(rng)
        before=rng.getstate()
        with self.assertRaisesRegex(ValueError,'water Hazard.*recall.*pc'):
            replace(source,party=tuple(replace(member,pc=replace(member.pc,recall=None))
                for member in source.party))
        self.assertEqual(rng.getstate(),before)
        self.assertIn(npc.recall,source.space.recall)

"""Every permitted Faith source and health role needs executable GM inputs."""
from dataclasses import replace
from random import Random
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_dynamic_encounter import request
from tests.unit.test_generated_faith_sources import faith_source,space
from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact,FaithCreatureFact
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_models import DeityId


class DynamicFaithAdmissionTests(TestCase):
    def test_potential_friendly_wave_under_morr_needs_c61_before_trials(self):
        from towr.domain.generated_npc_models import GeneratedWeapon
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        base=request()
        context=FaithSceneContext('gm:waves',tuple(FaithConsciousnessFact('awake:'+str(index),
            'generated-npc:'+str(index),True) for index in (1,2)),(),
            creatures=tuple(FaithCreatureFact(member.actor_id,False) for member in base.party))
        permitted=replace(space(allowed_faith_sources=(faith_source(DeityId.MORR),)),
            weapon=(GeneratedWeapon.BLUNDERBUSS,))
        changes=dict(minimum_npcs=2,maximum_npcs=2,space=permitted,
            party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in base.party),
            facts=replace(base.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,faith_context=context))
        with self.assertRaisesRegex(ValueError,'nearby_profile_defeat_disposition'):
            replace(base,**changes)
        changes['battlefield']=replace(changes['battlefield'],faith_context=replace(context,
            nearby_profile_defeat_disposition=NpcDefeatDisposition.KILLED))
        actual=replace(base,**changes)
        self.assertIs(actual.battlefield.faith_context.nearby_profile_defeat_disposition,NpcDefeatDisposition.KILLED)

    def test_later_allowed_deity_cannot_hide_missing_pc_resistance_behind_random_sampling(self):
        base=request()
        permitted=space(allowed_faith_sources=(faith_source(DeityId.TAAL),faith_source(DeityId.ULRIC)))
        party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in base.party)
        with patch('towr.simulation.pc_melee_simulation.run_pc_melee_simulation') as simulate:
            with self.assertRaisesRegex(ValueError,'Hoarfrost.*willpower.*pc'):
                replace(base,party=party,space=permitted,facts=replace(base.facts,can_leave_zone=True),
                    battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG))
            simulate.assert_not_called()

    def test_permitted_champion_needs_its_own_terminal_facts_even_if_minion_probe_passes(self):
        base=request()
        context=FaithSceneContext('gm:ward',(
            FaithConsciousnessFact('awake','generated-npc:1',True),),(),
            creatures=tuple(FaithCreatureFact(member.actor_id,False) for member in base.party))
        permitted=space(allowed_faith_sources=(faith_source(DeityId.MORR),),
            injury_policy=(TargetInjuryPolicy.MINION,TargetInjuryPolicy.CHAMPION))
        party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in base.party)
        with self.assertRaisesRegex(ValueError,'terminal Wound outcomes for generated-npc:1'):
            replace(base,party=party,space=permitted,facts=replace(base.facts,can_leave_zone=True),
                battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,faith_context=context))

    def test_required_sample_keeps_a_real_allowed_source_and_rejects_foreign_bundle_before_draws(self):
        declared=faith_source(DeityId.TAAL)
        permitted=space(allowed_faith_sources=(declared,))
        first=permitted.sample(Random(17),required_faith=declared)
        self.assertEqual(first.faith,declared.faith)
        self.assertEqual(first.talents,declared.talents)
        self.assertTrue(permitted.contains(first))
        rng=Random(17);before=rng.getstate()
        with self.assertRaisesRegex(ValueError,'actual allowed acquisition source'):
            permitted.sample(rng,required_faith=faith_source(DeityId.ULRIC))
        self.assertEqual(rng.getstate(),before)


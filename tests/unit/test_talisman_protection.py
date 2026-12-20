"""The free ward precedes the table, and each profile Wound has its own die."""
import unittest
from dataclasses import replace

from tests.helpers import SequenceRandom
from tests.unit.test_k1_kernel import kernel_request, FixedKernelDecisions
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, ProfileNpcType, ProfileWoundRequest, WoundNegationOption
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talisman_protection_models import TalismanProtectionRoll
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.kernel import resolve_kernel_attack


class ProtectionDecisions(FixedKernelDecisions):
    def talisman_protection(self, *, request_id, target_id, count, rng):
        return TalismanProtectionRoll(request_id,target_id,tuple(rng.randint(1,10) for _ in range(count)))

    def intercept_familiar_wound(self, **kwargs):
        raise AssertionError('all Wounds were prevented before Familiar interception')


class TalismanProtectionTests(unittest.TestCase):
    def test_character_prevents_wound_before_table_and_familiar(self):
        request = kernel_request(policy=TargetInjuryPolicy.PLAYER,state=CharacterInjuryState(),base_damage=10)
        result = resolve_kernel_attack(request,SequenceRandom([1,1,1,1]),decisions=ProtectionDecisions())
        self.assertEqual(result.talisman_protection.values,(1,))
        self.assertEqual(result.target_state,request.target_state)
        self.assertIsNone(result.character_wound)
        self.assertIsNone(result.pending_character_wound)

    def test_profile_prevents_only_individual_wounds(self):
        class Decisions(ProtectionDecisions):
            def intercept_familiar_wound(self,**kwargs):return None
        request = ProfileWoundRequest('hazard',ProfileNpcType.BRUTE,ProfileInjuryState(0,4),base_wounds=3,target_id='brute')
        result = resolve_profile_wound(request,SequenceRandom([1,8,1]),decisions=Decisions())
        self.assertEqual(result.wounds_inflicted,1)
        self.assertEqual(result.talisman_protection.values,(1,8,1))
        self.assertEqual(result.state.wounds,1)
        from towr.domain.injury_models import validate_profile_wound_result_provenance
        validate_profile_wound_result_provenance(request,result)
        with self.assertRaises(ValueError):
            validate_profile_wound_result_provenance(request,replace(result,talisman_protection=replace(result.talisman_protection,target_id='other')))

    def test_all_prevented_does_not_consume_other_negation(self):
        request = ProfileWoundRequest('hit',ProfileNpcType.MINION,ProfileInjuryState(0,1),target_id='minion',negation_options=(WoundNegationOption('lady'),))
        result = resolve_profile_wound(request,SequenceRandom([1]),decisions=ProtectionDecisions())
        self.assertIsNone(result.negated_by_rule_id)
        self.assertFalse(result.state.defeated)

"""An authored Wound aftermath cannot disappear through native Faith magic."""
from unittest import TestCase

from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_npc_catalog import create_pc_book_npc,PcBookNpcProfile
from towr.domain.pc_npc_wound_models import apply_brute_profile_bands
from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
from towr.domain.condition_models import Condition
from towr.rules.injury_resolution import resolve_profile_wound


class FaithMagicProfileScopeTests(TestCase):
    def test_book_broken_aftermath_and_unrelated_numeric_profile(self):
        official=create_pc_book_npc(PcBookNpcProfile.EMPIRE_OFFICIAL_DAGGER,'official')
        request=ProfileWoundRequest('actual:magic:wound',ProfileNpcType.BRUTE,official.state.injury)
        result=resolve_profile_wound(request)
        self.assertEqual(result.state.wounds,1)
        self.assertFalse(result.state.conditions.has(Condition.BROKEN))
        updated=apply_brute_profile_bands(official.definition,result.state,result.state_change)
        self.assertTrue(updated.conditions.has(Condition.BROKEN))
        self.assertEqual(updated.wounds,1)
        generated=npc().participant('generated')
        result=resolve_profile_wound(ProfileWoundRequest('actual:generated:wound',ProfileNpcType.MINION,
            generated.state.injury))
        self.assertEqual(apply_brute_profile_bands(generated.definition,result.state,result.state_change),result.state)
        self.assertEqual(result.state.wounds,1)

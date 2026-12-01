"""An authored Wound aftermath cannot disappear through native Faith magic."""
from unittest import TestCase

from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_npc_catalog import create_pc_book_npc,PcBookNpcProfile
from towr.domain.pc_faith_casting_models import validate_faith_magic_profile_aftermath
from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
from towr.domain.condition_models import Condition
from towr.rules.injury_resolution import resolve_profile_wound


class FaithMagicProfileScopeTests(TestCase):
    def test_book_broken_aftermath_is_closed_but_complete_generated_health_is_admitted(self):
        official=create_pc_book_npc(PcBookNpcProfile.EMPIRE_OFFICIAL_DAGGER,'official')
        request=ProfileWoundRequest('actual:magic:wound',ProfileNpcType.BRUTE,official.state.injury)
        result=resolve_profile_wound(request)
        self.assertEqual(result.state.wounds,1)
        self.assertFalse(result.state.conditions.has(Condition.BROKEN))
        with self.assertRaisesRegex(ValueError,'actual non-Attack aftermath'):
            validate_faith_magic_profile_aftermath(official.definition,result)
        generated=npc().participant('generated')
        result=resolve_profile_wound(ProfileWoundRequest('actual:generated:wound',ProfileNpcType.MINION,
            generated.state.injury))
        validate_faith_magic_profile_aftermath(generated.definition,result)
        self.assertEqual(result.state.wounds,1)

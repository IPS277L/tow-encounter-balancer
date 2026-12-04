"""Hatred choices refer to semantic GM groups, never to an NPC ID whitelist."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from towr.domain.hatred_models import (
    GroupMembership, HatredGroupKind, HATRED_MELEE_RULE_ID,
    hatred_group_id, hatred_matches, hatred_melee_modifiers, validate_group_memberships,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import (
    AcquiredTalent, TalentAcquisition, TalentAcquisitionPhase, TalentFunding, HatredGroupChoice,
)
from towr.domain.test_models import DiceModifier, Skill


def hatred_source(group='town-watch', *, free=False):
    return AcquiredTalent(TalentId.HATRED, (TalentAcquisition(
        TalentAcquisitionPhase.CREATION if free else TalentAcquisitionPhase.ADVANCEMENT,
        TalentFunding.FREE if free else TalentFunding.XP, HatredGroupChoice(group)),))


class HatredSourceTests(TestCase):
    def test_paid_and_creation_choices_match_the_actual_semantic_group(self):
        for free in (False, True):
            talent = hatred_source(free=free)
            member = GroupMembership('town-watch', HatredGroupKind.FACTION, 'gm:identity')
            self.assertEqual(hatred_group_id(talent), 'town-watch')
            self.assertTrue(hatred_matches(talent, (member,)))
            self.assertFalse(hatred_matches(talent, (replace(member, group_id='city-merchants'),)))
            for actor in ('generated-npc:1', 'unrelated-name', 'reinforcement:later'):
                self.assertEqual(hatred_melee_modifiers(talent, (member,), Skill.MELEE,
                    actual_opponent_id=actor), (DiceModifier(HATRED_MELEE_RULE_ID, 1),))

    def test_bonus_requires_actual_melee_opponent_and_drained_suppresses_it(self):
        talent = hatred_source()
        member = GroupMembership('town-watch', HatredGroupKind.FACTION, 'gm:identity')
        for skill, actor, drained in ((Skill.DEFENCE, 'enemy', False),
                (Skill.SHOOTING, 'enemy', False), (Skill.MELEE, None, False),
                (Skill.MELEE, 'enemy', True)):
            self.assertEqual(hatred_melee_modifiers(talent, (member,), skill,
                actual_opponent_id=actor, drained=drained), ())

    def test_duplicate_conflicting_or_cold_poisoned_group_sources_are_rejected(self):
        member = GroupMembership('town-watch', HatredGroupKind.FACTION, 'gm:identity')
        for bank in ((member, member), (member, replace(member, kind=HatredGroupKind.REGION)),
                [member], ('town-watch',)):
            with self.subTest(bank=bank), self.assertRaises((ValueError, TypeError)):
                validate_group_memberships(bank)
        forged = deepcopy(member)
        object.__setattr__(forged, 'gm_confirmation_id', '')
        with self.assertRaises(TypeError):
            hatred_matches(hatred_source(), (forged,))

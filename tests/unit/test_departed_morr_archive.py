"""Pure archive predicates and prepared sync boundary, not a native ending replay.

Contacts and mortality ledgers are genuine paid K1 sources. Native receipt
lookup is isolated in the sync probe; no native frame or ending is fabricated.
"""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.unit.test_faith_morr_death import protection
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_contact_models import observe_morr_contact
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.pc_morr_combat_models import sync_morr_native_death
from towr.domain.pc_morr_observation_models import (
    _closed_archived_contact,_archived_departed_morr_ledger,_archived_departed_morr_contact,_departed_morr_archive,
)
from towr.domain.weapon_inventory_models import WeaponGrip


def closed_protection(*,earlier=False):
    ledger=protection(ProfileInjuryState(0,2))
    contact=ledger.current_contact
    if earlier:
        contact=observe_morr_contact(contact,replace(contact.latest,observation_id='actual:earlier-break',
            contact_source_id='actual:earlier-hand-use',usable_hands=(WeaponGrip.LEFT,)))
        ledger=append_morr_mortality(ledger,contact)
    contact=observe_morr_contact(contact,replace(contact.latest,observation_id='actual:end-contact',
        contact_source_id='actual:reinforcements:battle-end',touching_confirmed=False))
    return append_morr_mortality(ledger,contact)


class DepartedMorrArchiveTests(TestCase):
    def test_exact_closed_paid_contact_retains_its_original_break(self):
        ledger=closed_protection(earlier=True)
        contact=ledger.current_contact
        self.assertEqual(contact.break_observation_id,'actual:earlier-break')
        self.assertIs(_closed_archived_contact(contact,contact),contact)
        self.assertTrue(_archived_departed_morr_ledger(ledger,('hero',),{'hero':ledger}))
        self.assertEqual(contact.break_observation_id,'actual:earlier-break')
        self.assertEqual(len(contact.observations),2)

    def test_preexisting_closed_evidence_does_not_require_a_new_end_observation(self):
        ledger=closed_protection()
        contact=ledger.current_contact
        earlier=replace(contact,observations=(replace(contact.latest,
            contact_source_id='actual:earlier-release',observation_id='actual:earlier-closure'),))
        self.assertIs(_closed_archived_contact(earlier,earlier),earlier)
        self.assertNotEqual(earlier.latest.contact_source_id,'actual:reinforcements:battle-end')

    def test_inactive_faith_alone_is_not_physical_contact_closure(self):
        ledger=protection(ProfileInjuryState(0,2))
        contact=ledger.current_contact
        with self.assertRaises(ValueError):_closed_archived_contact(contact,contact)
        # A physical break also cannot keep an asserted current touch after departure.
        broken=observe_morr_contact(contact,replace(contact.latest,observation_id='actual:one-hand',
            contact_source_id='actual:hand-use',usable_hands=(WeaponGrip.LEFT,)))
        self.assertTrue(broken.physically_broken)
        self.assertFalse(broken.active)
        with self.assertRaises(ValueError):_closed_archived_contact(broken,broken)

    def test_archive_rejects_replaced_sources_and_new_contact_evidence(self):
        ledger=closed_protection()
        contact=ledger.current_contact
        changed=observe_morr_contact(contact,replace(contact.latest,observation_id='invented:later',
            contact_source_id='invented:later-source'))
        with self.assertRaises(ValueError):_closed_archived_contact(changed,contact)
        with self.assertRaises(TypeError):_closed_archived_contact(contact,None)
        forged=deepcopy(contact)
        object.__setattr__(forged,'physically_broken',False)
        with self.assertRaises(TypeError):_closed_archived_contact(forged,contact)
        with self.assertRaises(ValueError):_archived_departed_morr_ledger(ledger,('hero',),{})

    def test_archived_target_cannot_receive_new_harm_or_drop_its_actual_prefix(self):
        ledger=closed_protection()
        forged=deepcopy(ledger)
        object.__setattr__(forged,'state',replace(ledger.state,
            conditions=ledger.state.conditions.with_condition(Condition.PRONE)))
        with self.assertRaises(ValueError):
            _archived_departed_morr_ledger(forged,('hero',),{'hero':ledger})
        self.assertFalse(_archived_departed_morr_ledger(ledger,('other',),{'hero':ledger}))

    def test_original_target_retains_only_the_departed_priests_closed_contact(self):
        ledger=closed_protection()
        self.assertFalse(_archived_departed_morr_ledger(ledger,('priest',),{'hero':ledger}))
        self.assertTrue(_archived_departed_morr_contact(ledger.current_contact,('priest',),{'hero':ledger}))
        self.assertFalse(_archived_departed_morr_contact(ledger.current_contact,('other',),{'hero':ledger}))
        active=protection(ProfileInjuryState(0,2))
        with self.assertRaises(ValueError):
            _archived_departed_morr_contact(active.current_contact,('priest',),{'hero':active})

    def test_prepared_sync_keeps_certified_archived_target_without_physical_write(self):
        ledger=closed_protection()
        before=SimpleNamespace(morr_protections=(ledger,),pending_wound=None,pending_actor_id=None,
            round_state=ledger.prayer.round_state)
        changes={}
        with (patch('towr.domain.pc_morr_observation_models._departed_morr_archive',
                return_value=(('hero',),{'hero':ledger})),
                patch('towr.domain.pc_morr_body_models.put_morr_body',
                    side_effect=AssertionError('archived departed target must not receive a physical update'))):
            sync_morr_native_death(before,changes)
        self.assertEqual(changes['morr_protections'],(ledger,))
        self.assertEqual(changes['round_state'],before.round_state)

    def test_no_archive_is_invented_for_an_ordinary_prepared_owner_view(self):
        self.assertEqual(_departed_morr_archive(SimpleNamespace(morr_protections=())),((),{}))
        ledger=closed_protection()
        self.assertEqual(_departed_morr_archive(SimpleNamespace(morr_protections=(ledger,),reinforcements=())),((),{}))

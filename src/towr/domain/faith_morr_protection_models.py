"""One additional actually paid Morr contact for an already owned body.

PG1.4 VII138/145: a Prayer costs its real action; each invocation retains
its own current contact. The shared mortality ledger owns death and injury.
"""
from dataclasses import dataclass

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_contact_models import MorrContactLedger
from towr.domain.faith_prayer_action_models import FaithPrayerActionResult
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.wound_expiry_models import _readmit_children


@dataclass(frozen=True,slots=True)
class MorrProtectionGrant:
    prayer:FaithPrayerActionResult
    contact:MorrContactLedger
    previous_state:CharacterInjuryState|ProfileInjuryState

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if type(self.prayer) is not FaithPrayerActionResult or type(self.contact) is not MorrContactLedger:
            raise TypeError('additional Morr protection requires its exact paid Prayer and initial contact')
        _readmit_children(self.prayer);_readmit_children(self.contact)
        _injury(self.previous_state);_readmit_children(self.previous_state)
        if type(self.previous_state) is CharacterInjuryState and self.previous_state.dead:
            raise ValueError('an additional Morr protection cannot resurrect a confirmed dead body')
        activation=self.prayer.source_request.activation
        if (activation.prayer_id is not PrayerId.STAY_MORRS_HAND
                or len(activation.target_ids)!=1 or self.contact.activation!=activation
                or self.contact.initial!=self.prayer.source_request.morr_contact
                or self.contact.observations or not self.contact.active):
            raise ValueError('additional Morr protection lost its actual paid source or lawful initial contact')

    @property
    def target_id(self):return self.contact.initial.target_id
    @property
    def source_id(self):return self.prayer.source_request.id

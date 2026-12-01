"""A paid Prayer and its current same-owner Faith history, not an expiry clock."""
from dataclasses import dataclass,replace

from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_action_models import FaithPrayerActionResult
from towr.domain.faith_prayer_models import _spatial
from towr.domain.pc_battlefield_models import PcBattlefieldState


@dataclass(frozen=True,slots=True)
class PaidPrayerEffectSource:
    payment:FaithPrayerActionResult
    observance:FaithObservanceLedger
    activation_battlefield:PcBattlefieldState

    def __post_init__(self):
        if type(self.payment) is not FaithPrayerActionResult:
            raise TypeError('a Prayer effect requires its actual typed paid action')
        if replace(self.payment)!=self.payment:
            raise ValueError('a Prayer effect cannot replace its paid action history')
        if type(self.observance) is not FaithObservanceLedger:
            raise TypeError('a Prayer effect requires its actual current Faith ledger')
        if replace(self.observance)!=self.observance:
            raise ValueError('current Prayer observance differs from its complete receipt history')
        paid=self.payment.observance
        if (self.observance.source!=paid.source
                or self.observance.entries[:len(paid.entries)]!=paid.entries):
            raise ValueError('current Prayer observance must extend the same paid owner and battle history')
        if type(self.activation_battlefield) is not PcBattlefieldState:
            raise TypeError('a Prayer effect retains the actual activation battlefield')
        _spatial(self.activation_battlefield.spatial)
        if replace(self.activation_battlefield)!=self.activation_battlefield:
            raise ValueError('Prayer activation positions differ from their canonical source')
        activation=self.activation
        self.activation_battlefield.spatial.placement_for(activation.actor_id)
        if (self.activation_battlefield.spatial.round_number!=activation.activation_round
                or self.payment.round_state.round_number!=activation.activation_round
                or self.payment.round_state.active_turn.actor_id!=activation.actor_id):
            raise ValueError('Prayer activation positions require its actual paid round and owner')

    @property
    def activation(self):
        return self.payment.prayers[-1]

    @property
    def active(self)->bool:
        validate_paid_prayer_effect_source(self)
        # This is current observance, not a fabricated duration decision. The
        # effect's actual duration owner must supply the applicable bank.
        return self.observance.benefits_active


def validate_paid_prayer_effect_source(source):
    if type(source) is not PaidPrayerEffectSource:
        raise TypeError('Prayer effects require their exact paid/current source')
    if replace(source)!=source:
        raise ValueError('cached Prayer effect source differs from its complete payment and observance')


def paid_prayer_slot_key(source:PaidPrayerEffectSource)->tuple[str,str,int,int]:
    """One real ordinary slot, independent of caller-selected receipt names.

    An actor has one own turn per combat round. Fate provides slot2 within
    that turn; it cannot create another slot1 under a renamed TurnStart.
    """
    validate_paid_prayer_effect_source(source)
    activation=source.activation
    return activation.battle_id,activation.actor_id,activation.activation_round,source.payment.slot.index

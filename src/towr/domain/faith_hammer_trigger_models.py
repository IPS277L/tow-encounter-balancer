"""Hammer of Sigmar first-HIT sources, PG1.4 VII143; accepted C40B.

An ordered bank consumes every effective pending invocation of the actual
physical hammer on one HIT. It emits one Ablaze application, not one per
invocation and never another Attack or Wound. The native owner admits the
frozen Attack and current Faith sources against its real combat prefix and
delivers the application to the existing Condition/Hazard lifecycle.
"""
from dataclasses import dataclass, field, replace

from towr.domain.attack_models import AttackOutcome
from towr.domain.faith_attack_source_models import FaithWeaponAttackWitness
from towr.domain.condition_models import Condition, ConditionApplicationRequest
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import (
    PaidPrayerEffectSource, validate_paid_prayer_effect_source,paid_prayer_slot_key,
)
from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
from towr.domain.wound_expiry_models import _exact


HAMMER_FIRST_HIT_RULE_ID = 'RULE-FAITH-003:hammer-of-sigmar-first-hit'


def _id(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label + ' requires an exact nonempty identifier')


def _activation(source):
    validate_paid_prayer_effect_source(source)
    if source.activation.prayer_id is not PrayerId.HAMMER_OF_SIGMAR:
        raise ValueError('a pending Hammer trigger requires its actually paid Hammer Prayer')
    # Reuse the weapon owner's closed printed categories and immutable origin
    # checks at activation, without introducing another catalogue here.
    FaithWeaponPrayerSource(source, source.activation.weapon_use)
    return source.activation


def _sources(witness, sources):
    if type(witness) is not FaithWeaponAttackWitness or replace(witness) != witness:
        raise TypeError('Hammer trigger requires its canonical complete Attack witness')
    if type(sources) is not tuple:
        raise TypeError('pending Hammer sources retain an exact ordered tuple')
    ids = set()
    owners = {}
    for row in sources:
        if type(row) is not FaithWeaponPrayerSource or replace(row) != row:
            raise TypeError('Hammer trigger requires complete paid/current weapon Prayer sources')
        activation = _activation(row.source)
        if activation.battle_id != witness.battle_id or row.use != witness.use:
            raise ValueError('Hammer trigger lost its actual battle or frozen contributing weapon use')
        if activation.instance_id in ids:
            raise ValueError('one pending Hammer invocation cannot contribute twice')
        ids.add(activation.instance_id)
        owner = activation.actor_id
        if owner in owners and owners[owner] != row.source.observance:
            raise ValueError('one Hammer owner cannot supply conflicting current Faith histories')
        owners[owner] = row.source.observance


@dataclass(frozen=True, slots=True)
class HammerIgnition:
    attack: FaithWeaponAttackWitness
    sources: tuple[FaithWeaponPrayerSource, ...]
    invocation_ids: tuple[str, ...] = field(init=False)
    application: ConditionApplicationRequest = field(init=False)

    def __post_init__(self):
        _sources(self.attack, self.sources)
        if (self.attack.resolution.attack.outcome is not AttackOutcome.HIT or not self.sources
                or any(not row.source.active for row in self.sources)):
            raise ValueError('Hammer ignition requires an actual HIT and its effective pending sources')
        ids = tuple(row.source.activation.instance_id for row in self.sources)
        attack_id = self.attack.request.id
        application = ConditionApplicationRequest('hammer-ignition:' + str(len(attack_id)) + ':' + attack_id,
            self.attack.resolution.target_state.conditions, Condition.ABLAZE, HAMMER_FIRST_HIT_RULE_ID,
            immunities=self.attack.request.target_effect_immunities)
        object.__setattr__(self, 'invocation_ids', ids)
        object.__setattr__(self, 'application', application)

    @property
    def target_id(self):
        return self.attack.request.target_id


@dataclass(frozen=True, slots=True)
class HammerPrayerAttack:
    attack: FaithWeaponAttackWitness
    sources: tuple[FaithWeaponPrayerSource, ...]
    ignition: HammerIgnition | None = field(init=False)

    def __post_init__(self):
        _sources(self.attack, self.sources)
        effective = tuple(row for row in self.sources if row.source.active)
        ignition = (HammerIgnition(self.attack, effective)
            if effective and self.attack.resolution.attack.outcome is AttackOutcome.HIT else None)
        object.__setattr__(self, 'ignition', ignition)


@dataclass(frozen=True, slots=True)
class HammerPrayerBattleEnd:
    battle_id:str
    source_id:str

    def __post_init__(self):
        _id(self.battle_id,'Hammer actual battle end');_id(self.source_id,'Hammer actual battle-end source')


@dataclass(frozen=True, slots=True)
class HammerPrayerBank:
    battle_id: str
    events: tuple[PaidPrayerEffectSource | HammerPrayerAttack | HammerPrayerBattleEnd, ...] = ()
    pending_ids: tuple[str, ...] = field(init=False)
    consumed_ids: tuple[str, ...] = field(init=False)
    observed_attack_ids: tuple[str, ...] = field(init=False)
    ignitions: tuple[HammerIgnition, ...] = field(init=False)

    def __post_init__(self):
        _id(self.battle_id, 'Hammer trigger bank battle')
        if type(self.events) is not tuple:
            raise TypeError('Hammer trigger bank requires its exact ordered event tuple')
        pending = {}
        invocations = set()
        actions = set()
        slots = set()
        attack_ids = set()
        test_attack_ids = set()
        rolled_test_ids = set()
        owner_histories = {}
        observed = []
        consumed = []
        ignitions = []
        latest_activation_round = 0
        ended=False

        def retain_observance(source):
            actor = source.activation.actor_id
            current = source.observance
            previous = owner_histories.get(actor)
            if previous is not None and (current.source != previous.source
                    or current.entries[:len(previous.entries)] != previous.entries):
                raise ValueError('Hammer bank cannot rewind a known owner Faith history')
            owner_histories[actor] = current

        for event in self.events:
            if ended:raise ValueError('an ended Hammer source cannot absorb another activation, Attack or ending')
            if type(event) is HammerPrayerBattleEnd:
                if replace(event)!=event or event.battle_id!=self.battle_id:
                    raise ValueError('Hammer ending changed its actual source battle')
                pending.clear();ended=True
                continue
            if type(event) is PaidPrayerEffectSource:
                invocation = _activation(event)
                if invocation.battle_id != self.battle_id:
                    raise ValueError('Hammer activation belongs to another battle')
                identity = (invocation.actor_id, invocation.activation_action_id)
                slot=paid_prayer_slot_key(event)
                if invocation.instance_id in invocations or identity in actions or slot in slots:
                    raise ValueError('Hammer invocation cannot be duplicated or aliased after consumption')
                if invocation.activation_round < latest_activation_round:
                    raise ValueError('Hammer activations retain their actual round order')
                latest_activation_round = invocation.activation_round
                retain_observance(event)
                invocations.add(invocation.instance_id)
                actions.add(identity)
                slots.add(slot)
                pending[invocation.instance_id] = event
                continue
            if type(event) is not HammerPrayerAttack or replace(event) != event:
                raise TypeError('Hammer bank retains exact canonical paid activations or actual Attacks')
            witness = event.attack
            kernel_id = witness.request.id
            attack_id = witness.request.attack.id
            test_id = witness.request.attack.attacker_test.id
            if witness.battle_id != self.battle_id:
                raise ValueError('Hammer Attack belongs to another battle')
            if kernel_id in attack_ids or attack_id in test_attack_ids or test_id in rolled_test_ids:
                raise ValueError('an actual Attack cannot trigger Hammer again under a copied or aliased identity')
            expected = tuple(key for key, source in pending.items()
                if source.activation.weapon_use.primary_item_id in witness.use.item_ids)
            actual = tuple(row.source.activation.instance_id for row in event.sources)
            if actual != expected:
                raise ValueError('Hammer Attack requires every still-pending source of its actual physical units')
            for row in event.sources:
                previous = pending[row.source.activation.instance_id]
                if (row.source.payment != previous.payment
                        or row.source.activation_battlefield != previous.activation_battlefield):
                    raise ValueError('Hammer Attack replaced an actual pending activation source')
                _exact(row.source.payment, previous.payment)
                _exact(row.source.activation_battlefield, previous.activation_battlefield)
                retain_observance(row.source)
            attack_ids.add(kernel_id)
            test_attack_ids.add(attack_id)
            rolled_test_ids.add(test_id)
            observed.append(kernel_id)
            if event.ignition is not None:
                ignitions.append(event.ignition)
                for invocation_id in event.ignition.invocation_ids:
                    del pending[invocation_id]
                    consumed.append(invocation_id)
        object.__setattr__(self, 'pending_ids', tuple(pending))
        object.__setattr__(self, 'consumed_ids', tuple(consumed))
        object.__setattr__(self, 'observed_attack_ids', tuple(observed))
        object.__setattr__(self, 'ignitions', tuple(ignitions))

"""Ulric's next Melee Attack after an actual Wound, PG1.4 VII140.

The query prepares a source-bound Glorious modifier before dice. An actual
Attack receipt then consumes all pending Wounds together, including a MISS
or an Attack whose bonus was suppressed by Drained. Help, Brawn and Shooting
are not the specified Melee Attack. Native owners admit body/Test sources
and their order; this ledger neither grants an action nor rewrites rolls.
"""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_attack_source_models import FaithWeaponAttackWitness, FaithMeleeAttackWitness
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import (
    ProfileWoundRequest, ProfileWoundResult, validate_profile_wound_result_provenance,
    validate_character_wound_result_provenance, validate_fixed_character_wound_result_provenance,
)
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill, TestRequest, QualityModifier, TestQuality
from towr.domain.weapon_use_models import WeaponUse
from towr.domain.wound_expiry_models import _readmit_children
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionResult, CharacterWoundLifecycleOutcome,
    FixedCharacterWoundLifecycleCompletionResult,
)


ULRIC_NEXT_MELEE_RULE_ID = 'RULE-FAITH-003:ulric-wounded-next-melee'


def _canonical(value, kind, label):
    if type(value) is not kind or not _same(value, replace(value)):
        raise TypeError(label + ' requires its exact canonical complete source')


def _ulric(observance):
    _canonical(observance, FaithObservanceLedger, 'Ulric Favour observance')
    if observance.source.access.deity is not DeityId.ULRIC:
        raise ValueError('this Favour requires the actual acquired Faith of Ulric')


def _extends(current, previous):
    _ulric(current)
    if (current.source != previous.source
            or current.entries[:len(previous.entries)] != previous.entries):
        raise ValueError('Ulric Favour cannot replace its owner, battle or known Faith receipt prefix')


@dataclass(frozen=True, slots=True)
class UlricWoundEvent:
    observance: FaithObservanceLedger
    wound: CharacterWoundLifecycleCompletionResult | FixedCharacterWoundLifecycleCompletionResult | ProfileWoundResult
    profile_request: ProfileWoundRequest | None = None
    accepted: bool = field(init=False)

    def __post_init__(self):
        _ulric(self.observance)
        if type(self.wound) is CharacterWoundLifecycleCompletionResult:
            if self.profile_request is not None:
                raise ValueError('a Character Wound cannot borrow a Profile source')
            _readmit_children(self.wound)
            roll = self.wound.source_request.roll
            validate_character_wound_result_provenance(roll.source_request.wound, roll.wound_result)
            target = roll.source_request.target_id
            accepted = self.wound.outcome is CharacterWoundLifecycleOutcome.ACCEPTED
        elif type(self.wound) is FixedCharacterWoundLifecycleCompletionResult:
            if self.profile_request is not None:
                raise ValueError('a fixed Character Wound cannot borrow a Profile source')
            _readmit_children(self.wound)
            pending = self.wound.source_request.pending
            validate_fixed_character_wound_result_provenance(pending.source_request.wound, pending.wound_result)
            target = pending.source_request.target_id
            accepted = True
        elif type(self.wound) is ProfileWoundResult and type(self.profile_request) is ProfileWoundRequest:
            validate_profile_wound_result_provenance(self.profile_request, self.wound)
            target = self.profile_request.target_id
            accepted = self.wound.wounds_inflicted > 0
        else:
            raise TypeError('Ulric Favour requires a complete accepted/cancelled Character or Profile Wound')
        if target != self.observance.source.actor_id:
            raise ValueError('Ulric Favour cannot borrow another actor actual Wound')
        object.__setattr__(self, 'accepted', accepted)

    @property
    def wound_id(self):
        if type(self.wound) is ProfileWoundResult:
            return self.profile_request.id
        if type(self.wound) is FixedCharacterWoundLifecycleCompletionResult:
            return self.wound.source_request.pending.source_request.wound.id
        return self.wound.source_request.roll.source_request.wound.id

    @property
    def grants_pending(self):
        return self.accepted and self.observance.benefits_active


@dataclass(frozen=True, slots=True)
class UlricAttackPreparation:
    observance: FaithObservanceLedger
    pending_wounds: tuple[UlricWoundEvent, ...]
    use: WeaponUse | None
    skill: Skill
    base_test: TestRequest
    conditions: ConditionState
    test: TestRequest = field(init=False)

    def __post_init__(self):
        _ulric(self.observance)
        if self.use is not None:
            _canonical(self.use, WeaponUse, 'Ulric Attack weapon use')
        if (type(self.skill) is not Skill
                or (self.use is None and self.skill is not Skill.MELEE)
                or (self.use is not None and self.skill is not self.use.skill)):
            raise ValueError('Ulric Attack preparation retains its actual selected weapon Skill')
        if self.use is not None and self.use.actor_id != self.observance.source.actor_id:
            raise ValueError('Ulric Attack preparation belongs to another actual actor')
        _canonical(self.base_test, TestRequest, 'Ulric prepared Attack Test')
        _readmit_children(self.base_test)
        _canonical(self.conditions, ConditionState, 'Ulric current actor Conditions')
        if type(self.pending_wounds) is not tuple:
            raise TypeError('Ulric pending Wounds retain their exact ordered source tuple')
        seen = set()
        for wound in self.pending_wounds:
            _canonical(wound, UlricWoundEvent, 'Ulric pending Wound')
            _extends(self.observance, wound.observance)
            if not wound.grants_pending or wound.wound_id in seen:
                raise ValueError('Ulric preparation cannot invent or duplicate a pending accepted Wound')
            seen.add(wound.wound_id)
        if any(row.rule_id == ULRIC_NEXT_MELEE_RULE_ID for row in self.base_test.quality_modifiers):
            raise ValueError('Ulric preparation cannot double-apply its own modifier')
        eligible = (self.pending_wounds and self.skill is Skill.MELEE
            and self.observance.benefits_active and not self.conditions.has(Condition.DRAINED))
        test = (replace(self.base_test, quality_modifiers=(*self.base_test.quality_modifiers,
            QualityModifier(ULRIC_NEXT_MELEE_RULE_ID, TestQuality.GLORIOUS))) if eligible else self.base_test)
        object.__setattr__(self, 'test', test)


@dataclass(frozen=True, slots=True)
class UlricAttackReceipt:
    preparation: UlricAttackPreparation
    attack: FaithWeaponAttackWitness | FaithMeleeAttackWitness
    consumed_wound_ids: tuple[str, ...] = field(init=False)

    def __post_init__(self):
        _canonical(self.preparation, UlricAttackPreparation, 'Ulric actual prepared Attack')
        if type(self.attack) not in (FaithWeaponAttackWitness, FaithMeleeAttackWitness):
            raise TypeError('Ulric actual Attack requires a complete physical Attack witness')
        _canonical(self.attack, type(self.attack), 'Ulric actual Attack witness')
        prepared = self.preparation
        if (self.attack.battle_id != prepared.observance.source.battle_id
                or self.attack.use != prepared.use or self.attack.skill is not prepared.skill
                or not _same(self.attack.request.attack.attacker_test, prepared.test)):
            raise ValueError('Ulric cannot replace the frozen weapon, Skill or actually rolled prepared Test')
        actor = (self.attack.actor_id if type(self.attack) is FaithMeleeAttackWitness
            else self.attack.use.actor_id)
        if actor != prepared.observance.source.actor_id:
            raise ValueError('Ulric cannot borrow another actor actual Melee Attack')
        consumed = (tuple(row.wound_id for row in prepared.pending_wounds)
            if prepared.skill is Skill.MELEE else ())
        object.__setattr__(self, 'consumed_wound_ids', consumed)


@dataclass(frozen=True, slots=True)
class UlricFavourLedger:
    source: FaithObservanceLedger
    events: tuple[UlricWoundEvent | UlricAttackReceipt, ...] = ()
    pending_wounds: tuple[UlricWoundEvent, ...] = field(init=False)
    consumed_wound_ids: tuple[str, ...] = field(init=False)
    current_observance: FaithObservanceLedger = field(init=False)

    def __post_init__(self):
        _ulric(self.source)
        if type(self.events) is not tuple:
            raise TypeError('Ulric Favour ledger retains exact ordered Wound and Attack receipts')
        current = self.source
        pending = []
        wounds = set()
        kernels = set()
        attacks = set()
        tests = set()
        consumed = []
        for event in self.events:
            if type(event) is UlricWoundEvent:
                _canonical(event, UlricWoundEvent, 'Ulric actual Wound event')
                _extends(event.observance, current)
                if event.wound_id in wounds:
                    raise ValueError('an actual Ulric Wound cannot recur under an alias')
                wounds.add(event.wound_id)
                current = event.observance
                if event.grants_pending:
                    pending.append(event)
                continue
            _canonical(event, UlricAttackReceipt, 'Ulric actual Attack receipt')
            prepared = event.preparation
            _extends(prepared.observance, current)
            if not _same(prepared.pending_wounds, tuple(pending)):
                raise ValueError('Ulric Attack must retain every actual still-pending Wound')
            witness = event.attack
            ids = (witness.request.id, witness.request.attack.id, witness.request.attack.attacker_test.id)
            if ids[0] in kernels or ids[1] in attacks or ids[2] in tests:
                raise ValueError('an actual Attack cannot consume Ulric Favour again under an alias')
            kernels.add(ids[0])
            attacks.add(ids[1])
            tests.add(ids[2])
            current = prepared.observance
            if event.consumed_wound_ids:
                consumed.extend(event.consumed_wound_ids)
                pending = []
        object.__setattr__(self, 'pending_wounds', tuple(pending))
        object.__setattr__(self, 'consumed_wound_ids', tuple(consumed))
        object.__setattr__(self, 'current_observance', current)


def prepare_ulric_attack(ledger: UlricFavourLedger, current_observance: FaithObservanceLedger,
        use: WeaponUse | None, skill: Skill, test: TestRequest, conditions: ConditionState) -> UlricAttackPreparation:
    """Read-only query; only an actual matching Attack receipt consumes it."""
    _canonical(ledger, UlricFavourLedger, 'Ulric Favour query ledger')
    _extends(current_observance, ledger.current_observance)
    return UlricAttackPreparation(current_observance, ledger.pending_wounds, use, skill, test, conditions)

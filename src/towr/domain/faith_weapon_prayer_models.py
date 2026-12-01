"""Physical weapon Prayers, PG1.4 VII140/143/147, accepted C33B.

These components retain the paid invocation and current Faith observance.
They do not admit Faith to a scenario, consume Hammer's first-HIT trigger,
or silently apply a criminal judgement as a Condition or NPC disposition.
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,paid_prayer_slot_key
from towr.domain.injury_models import (
    ProfileWoundRequest, ProfileWoundResult, validate_profile_wound_result_provenance,
)
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_use_models import WeaponUse
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionResult, CharacterWoundLifecycleOutcome,
)


# PG92–96; GM83 explicitly calls the Duellist Blades swords. A Pickaxe,
# polearm or knife is not admitted by resemblance or its identifier spelling.
_CATEGORIES = {
    PrayerId.WINTERS_BITE: frozenset((WeaponKind.AXE, WeaponKind.GREATAXE,
        WeaponKind.THROWING_AXE, WeaponKind.HEADSMANS_AXE)),
    PrayerId.HAMMER_OF_SIGMAR: frozenset((WeaponKind.WARHAMMER,
        WeaponKind.GREATHAMMER, WeaponKind.GROTARGGS_HAMMER)),
    PrayerId.SWORD_OF_JUSTICE: frozenset((WeaponKind.SWORD,
        WeaponKind.GREATSWORD, WeaponKind.DUELLIST_BLADES, WeaponKind.SWORD_OF_JUSTICE)),
}


def faith_prayer_weapon_kinds(prayer:PrayerId)->frozenset[WeaponKind]:
    if type(prayer) is not PrayerId or prayer not in _CATEGORIES:
        raise ValueError('a weapon Prayer requires its closed printed category')
    return _CATEGORIES[prayer]


def _id(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label + ' requires an exact nonempty identifier')


@dataclass(frozen=True, slots=True)
class FaithWeaponPrayerSource:
    source: PaidPrayerEffectSource
    use: WeaponUse

    def __post_init__(self):
        if type(self.source) is not PaidPrayerEffectSource or replace(self.source) != self.source:
            raise TypeError('weapon Prayer requires its canonical complete paid effect source')
        if type(self.use) is not WeaponUse or replace(self.use) != self.use:
            raise TypeError('weapon Prayer requires its canonical current held WeaponUse')
        activation = self.source.activation
        if activation.prayer_id not in _CATEGORIES:
            raise ValueError('this Prayer does not bless a physical weapon')
        original = activation.weapon_use
        if type(original) is not WeaponUse or replace(original) != original or original.primary is None:
            raise ValueError('weapon Prayer lost its actual activation weapon')
        if original.kind not in _CATEGORIES[activation.prayer_id]:
            raise ValueError('weapon Prayer requires its printed axe, hammer or sword category')
        item_id = original.primary_item_id
        if item_id not in self.use.item_ids:
            raise ValueError('weapon Prayer cannot bless a different current physical unit')
        current = self.use.inventory.item(item_id)
        previous = original.primary
        if (current.source, current.initial_actor_id, current.source_item_id, current.unit_index) != (
                previous.source, previous.initial_actor_id, previous.source_item_id, previous.unit_index):
            raise ValueError('weapon Prayer cannot replace the blessed unit immutable origin')

    @property
    def item_id(self):
        return self.source.activation.weapon_use.primary_item_id


@dataclass(frozen=True, slots=True)
class FaithWeaponPrayerEffects:
    """Identical numeric bonuses use their maximum, retaining all sources."""
    sources: tuple[FaithWeaponPrayerSource, ...]
    damage_bonus: int = field(init=False)
    magical: bool = field(init=False)
    ignores_armour: bool = field(init=False)

    def __post_init__(self):
        if type(self.sources) is not tuple:
            raise TypeError('weapon Prayer effects retain an exact immutable source tuple')
        identities = set()
        actions = set()
        slots = set()
        owners = {}
        use = battle = None
        active = set()
        for row in self.sources:
            if type(row) is not FaithWeaponPrayerSource or replace(row) != row:
                raise TypeError('weapon Prayer effects retain their canonical typed sources')
            activation = row.source.activation
            if use is not None and (row.use != use or activation.battle_id != battle):
                raise ValueError('weapon Prayer effects cannot mix current uses or battles')
            use, battle = row.use, activation.battle_id
            action = (activation.actor_id, activation.battle_id, activation.activation_action_id)
            slot=paid_prayer_slot_key(row.source)
            if activation.instance_id in identities or action in actions or slot in slots:
                raise ValueError('a paid weapon Prayer cannot recur under copied or aliased identities')
            owner = (activation.actor_id, activation.battle_id)
            if owner in owners and owners[owner] != row.source.observance:
                raise ValueError('one Prayer owner cannot supply conflicting current Faith histories')
            owners[owner] = row.source.observance
            identities.add(activation.instance_id)
            actions.add(action)
            slots.add(slot)
            if row.source.active:
                active.add(activation.prayer_id)
        object.__setattr__(self, 'damage_bonus', int(PrayerId.WINTERS_BITE in active))
        object.__setattr__(self, 'magical', bool(active & {
            PrayerId.WINTERS_BITE, PrayerId.HAMMER_OF_SIGMAR}))
        object.__setattr__(self, 'ignores_armour', PrayerId.SWORD_OF_JUSTICE in active)


class SwordJusticeOutcome(str, Enum):
    DEFENCELESS = 'defenceless'
    DEFEATED = 'defeated'


@dataclass(frozen=True, slots=True)
class SwordJusticeCriminalJudgement:
    """Explicit GM criminal determination and intended outcome.

    This is permission for an actual Wound owner, never evidence of a Wound.
    Neither outcome implies killed, unconscious or surrendered.
    """
    gm_confirmation_id: str
    battle_id: str
    target_id: str
    outcome: SwordJusticeOutcome

    def __post_init__(self):
        for name in ('gm_confirmation_id', 'battle_id', 'target_id'):
            _id(getattr(self, name), 'Sword of Justice ' + name)
        if type(self.outcome) is not SwordJusticeOutcome:
            raise TypeError('criminal judgement requires its exact typed GM outcome')


@dataclass(frozen=True, slots=True)
class SwordJusticeWoundEffect:
    """A real accepted Wound with an explicit criminal judgement.

    The native Attack owner must bind this Wound to the contributing frozen
    WeaponUse and consume the effect once; this component does not invent
    an Attack, apply Defenceless, or choose a profile defeat disposition.
    """
    source: FaithWeaponPrayerSource
    judgement: SwordJusticeCriminalJudgement
    wound: CharacterWoundLifecycleCompletionResult | ProfileWoundResult
    profile_request: ProfileWoundRequest | None = None

    def __post_init__(self):
        if type(self.source) is not FaithWeaponPrayerSource or replace(self.source) != self.source:
            raise TypeError('criminal Wound requires its complete weapon Prayer source')
        if (self.source.source.activation.prayer_id is not PrayerId.SWORD_OF_JUSTICE
                or not self.source.source.active):
            raise ValueError('criminal Wound requires currently effective Sword of Justice')
        if type(self.judgement) is not SwordJusticeCriminalJudgement:
            raise TypeError('criminal Wound requires an explicit typed GM judgement')
        replace(self.judgement)
        if self.judgement.battle_id != self.source.source.activation.battle_id:
            raise ValueError('criminal judgement belongs to another battle')
        if type(self.wound) is CharacterWoundLifecycleCompletionResult:
            if self.profile_request is not None:
                raise ValueError('a character Wound cannot borrow a profile source')
            request = self.wound.source_request
            replace(request.roll.source_request.wound)
            replace(request.roll.source_request)
            replace(request.roll)
            replace(request)
            replace(self.wound)
            if self.wound.outcome is not CharacterWoundLifecycleOutcome.ACCEPTED:
                raise ValueError('a cancelled Wound cannot defeat a criminal')
            target_id = request.roll.source_request.target_id
        elif type(self.wound) is ProfileWoundResult and type(self.profile_request) is ProfileWoundRequest:
            validate_profile_wound_result_provenance(self.profile_request, self.wound)
            if self.wound.wounds_inflicted < 1:
                raise ValueError('a negated profile Wound cannot defeat a criminal')
            target_id = self.profile_request.target_id
        else:
            raise TypeError('criminal consequence requires full accepted character or profile Wound provenance')
        if target_id != self.judgement.target_id:
            raise ValueError('criminal judgement belongs to another actually wounded target')

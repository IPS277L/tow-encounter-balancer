"""The actual pre-Wound protection roll (GM1.1 VI87)."""
from dataclasses import dataclass

PROTECTION_RULE_ID = 'RULE-MAGIC-ITEM-005:talisman-of-protection'


@dataclass(frozen=True, slots=True)
class TalismanProtectionRoll:
    request_id: str
    target_id: str
    values: tuple[int, ...]

    def __post_init__(self):
        for value in (self.request_id, self.target_id):
            if type(value) is not str or not value.strip():
                raise ValueError('Talisman protection requires exact actual identifiers')
        if type(self.values) is not tuple or not self.values or any(
                type(value) is not int or not 1 <= value <= 10 for value in self.values):
            raise ValueError('Talisman protection requires its actual d10 results')

    @property
    def prevented(self):
        return self.values.count(1)


def roll_talisman_protection(request_id, target_id, count, rng, decisions):
    """The native owner supplies source access; a replay supplies recorded dice."""
    hook = getattr(decisions, 'talisman_protection', None)
    if hook is None or target_id is None:
        return None
    roll = hook(request_id=request_id, target_id=target_id, count=count, rng=rng)
    if roll is not None:
        validate_talisman_protection(roll, request_id, target_id, count)
    return roll


def validate_talisman_protection(roll, request_id, target_id, count):
    if type(roll) is not TalismanProtectionRoll:
        raise TypeError('Talisman requires its exact actual protection roll')
    roll.__post_init__()
    if (roll.request_id, roll.target_id, len(roll.values)) != (request_id, target_id, count):
        raise ValueError('Talisman protection changed its Wound source, owner or count')


class RecordedTalismanProtection:
    """Replay only the d10 values and source from an already recorded impact."""
    def __init__(self, result):
        self.result = result

    def talisman_protection(self, *, request_id, target_id, count, rng):
        del rng
        roll = self.result.talisman_protection
        if roll is None and getattr(self.result, 'profile_wound', None) is not None:
            roll = self.result.profile_wound.talisman_protection
        if roll is not None:
            validate_talisman_protection(roll, request_id, target_id, count)
        return roll


def protection_receipt(result):
    own = getattr(result, 'talisman_protection', None)
    profile = getattr(result, 'profile_wound', None)
    return own if own is not None else getattr(profile, 'talisman_protection', None)


def canonical_protected_hazard(request, result):
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_magic_models import _ReplayD10
    from towr.rules.hazard_resolution import resolve_hazard
    from towr.rules.kernel import _RecordedProfileImpactChoices
    dice = _ReplayD10(result.character_wound.table_roll.values if result.character_wound else ())
    expected = resolve_hazard(request, dice, decisions=_RecordedProfileImpactChoices(result))
    dice.exhausted()
    if not _same(result, expected):
        raise ValueError('Hazard changed its actual Talisman protection and consequences')
    return expected

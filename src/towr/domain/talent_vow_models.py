"""Specific Knightly Vow grants, PG1.4 II66/III76/79; ADR-0141 C64."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition, ConditionImmunity, ConditionState
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import AcquiredTalent, has_talent


GRAIL_MAGICAL_RULE_ID = 'RULE-TALENT-002:grail-magical-attack'
GRAIL_NEAR_MISS_RULE_ID = 'RULE-TALENT-002:grail-paid-near-miss'
QUESTING_RECOVERY_RULE_ID = 'RULE-TALENT-002:questing-broken-recovery'
VOW_TALENTS = (TalentId.QUESTING_VOW, TalentId.GRAIL_VOW)


def vow_talent(talents, identifier):
    return next((row for row in talents if row.id is identifier), None)


def vow_condition_immunities(talents):
    return tuple(ConditionImmunity(condition, row) for identifier, condition in (
        (TalentId.QUESTING_VOW, Condition.DISTRACTED), (TalentId.GRAIL_VOW, Condition.BROKEN))
        if (row := vow_talent(talents, identifier)) is not None)


def initial_vow_conditions(conditions, talents):
    """Derive immunity solely from the actual actor's acquired source."""
    expected = vow_condition_immunities(talents)
    if conditions.immunities and conditions.immunities != expected:
        raise ValueError('initial Condition immunity replaced its actual acquired actor source')
    return ConditionState(conditions.conditions, immunities=expected)


def questing_lance_forbidden(talents):
    return has_talent(talents, TalentId.QUESTING_VOW) and not has_talent(talents, TalentId.GRAIL_VOW)


def honour_source_talents(talents):
    """Explicit oath remains; Grail supersedes only the Questing obligation."""
    identifiers = (TalentId.HONOUR_BOUND, TalentId.GRAIL_VOW if has_talent(talents, TalentId.GRAIL_VOW)
        else TalentId.QUESTING_VOW)
    return tuple(row for identifier in identifiers if (row := vow_talent(talents, identifier)) is not None)


def vow_magical_impact(impact, talents):
    """Attack-scoped conversion; never mutate weapons or enchant a steed."""
    from towr.domain.attack_models import DamageImpactSpec
    if type(impact) is not DamageImpactSpec or not has_talent(talents, TalentId.GRAIL_VOW):
        return impact
    return replace(impact, magical_source=True, magical_attack_talent=vow_talent(talents, TalentId.GRAIL_VOW),
        damage_modifiers=tuple(replace(row, magical_source=True) for row in impact.damage_modifiers))


_MAXIMA = {
    TalentOrigin.DWARF: (7, 6, 6, 7, 5, 5, 6, 5),
    TalentOrigin.HIGH_ELF: (7, 7, 6, 4, 7, 7, 7, 6),
    TalentOrigin.WOOD_ELF: (7, 7, 6, 4, 7, 7, 7, 6),
    TalentOrigin.HALFLING: (5, 6, 4, 4, 6, 7, 6, 7),
    TalentOrigin.HUMAN: (6,) * 8,
    TalentOrigin.BRETONNIAN_HUMAN: (6,) * 8,
    TalentOrigin.EMPIRE_HUMAN: (6,) * 8,
}
_CHARACTERISTICS = ('weapon_skill', 'ballistic_skill', 'strength', 'toughness',
    'initiative', 'agility', 'reason', 'fellowship')


@dataclass(frozen=True, slots=True)
class CharacteristicMaxima:
    origin: TalentOrigin
    grail_source: AcquiredTalent | None = None

    def __post_init__(self):
        if type(self.origin) is not TalentOrigin or self.origin not in _MAXIMA:
            raise ValueError('maximum Characteristics require a printed PG66 Origin')
        if self.grail_source is not None:
            if type(self.grail_source) is not AcquiredTalent or self.grail_source.id is not TalentId.GRAIL_VOW:
                raise TypeError('increased maxima retain their acquired Grail Vow')
            replace(self.grail_source)

    def value(self, characteristic):
        if characteristic not in _CHARACTERISTICS:
            raise ValueError('maximum lookup requires one of the eight Characteristics')
        return _MAXIMA[self.origin][_CHARACTERISTICS.index(characteristic)] + (2 if self.grail_source else 0)

    @property
    def values(self):
        return tuple(self.value(name) for name in _CHARACTERISTICS)


def characteristic_maxima(origin, talents=()):
    """No fabricated NPC racial maxima or automatic advancement of ratings."""
    return None if origin not in _MAXIMA else CharacteristicMaxima(origin, vow_talent(talents, TalentId.GRAIL_VOW))


def validate_native_vow_immunities(state):
    """Current bodies must retain precisely their own immutable source grants."""
    bodies=[(row.injury.conditions,state.source.participant(row.actor_id).talents) for row in state.party]
    sources=(*state.source.npc_sources,*(row.source.initial_snapshot for row in state.reinforcements))
    bodies.extend((state.enemy(row.state.actor_id).state.injury.conditions,row.definition.talents) for row in sources)
    bodies.extend((row.snapshot.state.injury.conditions,row.snapshot.definition.talents) for row in state.companions)
    bodies.extend((row.snapshot.state.injury.conditions,row.snapshot.definition.talents) for row in state.summons)
    for conditions,talents in bodies:
        replace(conditions)
        if conditions.immunities != vow_condition_immunities(talents):
            raise ValueError('native Condition immunity must match this actual actor acquisition source')

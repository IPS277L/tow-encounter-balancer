"""Common Wizard knowledge and the currently supported formal spells.

PG1.4 III81/87, IV98–99, VI135 and VIII155–174. These models admit
an already trained Wizard; they do not simulate character creation or downtime.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from enum import Enum
from towr.domain.grimoire_models import GrimoireSource

from towr.domain.magic_models import (
    FormalSpellDefinition, SpellDuration, SpellRange, SpellTargetKind,
)


ELEMENTALISM_LORE_ID = 'elementalism'
MAGIC_LORE_IDS = ('battle_magic', ELEMENTALISM_LORE_ID, 'illusion', 'necromancy')
OAKEN_SHIELD=FormalSpellDefinition('RULE-SPELL:oaken-shield','battle_magic',3,
    SpellTargetKind.SELF,SpellRange.SHORT,SpellDuration.BATTLE)


class PcSpellId(str, Enum):
    LIGHTNING_BLAST = 'lightning_blast'
    FIRE_BREATH = 'fire_breath'
    HAMMERHAND = 'hammerhand'
    FIREBALL = 'fireball'
    SPONTANEOUS_COMBUSTION = 'spontaneous_combustion'
    WIND_BLAST = 'wind_blast'
    OAKEN_SHIELD = 'oaken_shield'
    FLEETFOOT = 'fleetfoot'
    RALLY = 'rally'
    CURSE_OF_COWARDLY_FLIGHT = 'curse_of_cowardly_flight'
    STAUNCH = 'staunch'
    IGNITE_MISSILES = 'ignite_missiles'
    SMASH = 'smash'
    PIT_OF_DESPAIR = 'pit_of_despair'
    FIERY_AEGIS = 'fiery_aegis'
    FLAMING_SWORD = 'flaming_sword'
    PLAGUE_OF_RUST = 'plague_of_rust'
    COMFORT = 'comfort'
    CREATE_SPRING = 'create_spring'
    EYE_OF_THE_STORM = 'eye_of_the_storm'
    SUMMON_EARTH_SPIRIT = 'summon_earth_spirit'


ENVIRONMENT_SPELLS = (PcSpellId.COMFORT,PcSpellId.CREATE_SPRING,PcSpellId.EYE_OF_THE_STORM)


def _integer(value: int, name: str, minimum: int, maximum: int | None = None) -> None:
    if type(value) is not int:
        raise TypeError(f'{name} must be an exact integer')
    if value < minimum or maximum is not None and value > maximum:
        raise ValueError(f'{name} is outside its permitted range')


def _spell(value: PcSpellId) -> None:
    if type(value) is not PcSpellId:
        raise TypeError('a PC spell requires its typed supported spell ID')


@dataclass(frozen=True, slots=True)
class PcWizardProfile:
    origin: str
    wizard_level: int
    lores: tuple[str, ...]
    memorised_spells: tuple[PcSpellId, ...]
    arcane_paraphernalia: bool
    grimoire: GrimoireSource|None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        origins = ('human', 'dwarf', 'halfling', 'high_elf', 'wood_elf', 'ogre')
        if type(self.origin) is not str or self.origin not in origins:
            raise ValueError('Wizard profile requires a supported Origin fact')
        # The paid Talent Requirements belong to its acquisition owner.
        # PG73 explicitly permits the free Character Creation waiver.
        _integer(self.wizard_level, 'Wizard Level', 1, 4)
        if (type(self.lores) is not tuple or not self.lores
                or any(type(lore) is not str or lore not in MAGIC_LORE_IDS for lore in self.lores)
                or len(set(self.lores)) != len(self.lores)):
            raise ValueError('Wizard knowledge requires unique canonical Magic Lores')
        if type(self.memorised_spells) is not tuple:
            raise ValueError('Wizard profile requires ordered memorised spells')
        for spell in self.memorised_spells:
            _spell(spell)
            if pc_spell_definition(spell).lore_id not in self.lores:
                raise ValueError('a memorised spell requires its known Magic Lore')
        if len(set(self.memorised_spells)) != len(self.memorised_spells):
            raise ValueError('memorised spells must not repeat')
        if type(self.arcane_paraphernalia) is not bool:
            raise TypeError('Arcane Paraphernalia requires an explicit bool fact')
        if self.grimoire is not None:
            from towr.domain.grimoire_models import GrimoireSource
            from towr.domain.faith_prayer_test_models import _same
            if type(self.grimoire) is not GrimoireSource or not _same(self.grimoire,replace(self.grimoire)):
                raise TypeError('Wizard grimoire requires its complete actual knowledge source')
            if any(pc_spell_definition(spell).lore_id not in self.lores for spell in self.grimoire.spells):
                raise ValueError('reading a formal spell still requires its actual known Magic Lore')


def pc_spell_definition(spell: PcSpellId) -> FormalSpellDefinition:
    """Return fresh immutable canonical metadata, independent of actor identity."""
    from towr.domain.pc_improvised_spell_models import PcPettySpell
    if type(spell) is PcPettySpell:
        return spell.casting_definition
    _spell(spell)
    if spell is PcSpellId.HAMMERHAND:
        return FormalSpellDefinition('RULE-SPELL:hammerhand', 'battle_magic',
            1, SpellTargetKind.SELF, SpellRange.SELF, SpellDuration.POTENCY_TURNS)
    if spell is PcSpellId.OAKEN_SHIELD:
        return OAKEN_SHIELD
    if spell is PcSpellId.CURSE_OF_COWARDLY_FLIGHT:
        from towr.domain.magic_models import COWARDLY_FLIGHT_SPELL_DEFINITION
        return replace(COWARDLY_FLIGHT_SPELL_DEFINITION, lore_id='battle_magic')
    if spell is PcSpellId.STAUNCH:
        return FormalSpellDefinition('RULE-SPELL-002:staunch','battle_magic',
            2,SpellTargetKind.CREATURE,SpellRange.LONG,SpellDuration.INSTANT)
    if spell is PcSpellId.IGNITE_MISSILES:
        from towr.domain.pc_ignite_missiles_models import IGNITE_MISSILES_RULE_ID
        return FormalSpellDefinition(IGNITE_MISSILES_RULE_ID,'battle_magic',
            2,SpellTargetKind.OBJECT,SpellRange.CLOSE,SpellDuration.POTENCY_TURNS)
    if spell is PcSpellId.SMASH:
        from towr.domain.pc_smash_models import SMASH_RULE_ID
        return FormalSpellDefinition(SMASH_RULE_ID,'battle_magic',
            1,SpellTargetKind.OBJECT,SpellRange.CLOSE,SpellDuration.INSTANT)
    if spell is PcSpellId.PIT_OF_DESPAIR:
        from towr.domain.pc_pit_of_despair_models import PIT_RULE_ID
        return FormalSpellDefinition(PIT_RULE_ID,'battle_magic',
            4,SpellTargetKind.ZONE,SpellRange.LONG,SpellDuration.INSTANT)
    if spell in (PcSpellId.FLEETFOOT,PcSpellId.RALLY):
        return FormalSpellDefinition('RULE-SPELL-002:'+spell.value,'battle_magic',
            2,SpellTargetKind.ZONE,SpellRange.LONG,SpellDuration.POTENCY_TURNS)
    if spell is PcSpellId.FIREBALL:
        return FormalSpellDefinition('RULE-SPELL-002:fireball', 'battle_magic',
            3, SpellTargetKind.CREATURE, SpellRange.LONG, SpellDuration.INSTANT)
    if spell is PcSpellId.SPONTANEOUS_COMBUSTION:
        return FormalSpellDefinition('RULE-SPELL-003:spontaneous-combustion', ELEMENTALISM_LORE_ID,
            2, SpellTargetKind.OTHER, SpellRange.MEDIUM, SpellDuration.INSTANT)
    if spell is PcSpellId.WIND_BLAST:
        return FormalSpellDefinition('RULE-SPELL-003:wind-blast', ELEMENTALISM_LORE_ID,
            3, SpellTargetKind.ZONE, SpellRange.LONG, SpellDuration.INSTANT)
    if spell is PcSpellId.LIGHTNING_BLAST:
        return FormalSpellDefinition('RULE-SPELL-003:lightning-blast', ELEMENTALISM_LORE_ID,
            2, SpellTargetKind.CREATURE, SpellRange.LONG, SpellDuration.INSTANT)
    if spell is PcSpellId.FIERY_AEGIS:
        from towr.domain.pc_fire_spell_models import FIERY_AEGIS_RULE_ID
        return FormalSpellDefinition(FIERY_AEGIS_RULE_ID,ELEMENTALISM_LORE_ID,
            1,SpellTargetKind.CREATURE,SpellRange.CLOSE,SpellDuration.BATTLE)
    if spell is PcSpellId.FLAMING_SWORD:
        from towr.domain.pc_fire_spell_models import FLAMING_SWORD_RULE_ID
        return FormalSpellDefinition(FLAMING_SWORD_RULE_ID,ELEMENTALISM_LORE_ID,
            2,SpellTargetKind.OBJECT,SpellRange.SHORT,SpellDuration.POTENCY_TURNS)
    if spell is PcSpellId.PLAGUE_OF_RUST:
        from towr.domain.pc_rust_models import RUST_RULE_ID
        return FormalSpellDefinition(RUST_RULE_ID,ELEMENTALISM_LORE_ID,
            2,SpellTargetKind.ZONE,SpellRange.LONG,SpellDuration.PERMANENT)
    if spell is PcSpellId.SUMMON_EARTH_SPIRIT:
        return FormalSpellDefinition('RULE-SPELL-003:summon-earth-spirit', ELEMENTALISM_LORE_ID,
            5, SpellTargetKind.ZONE, SpellRange.LONG, SpellDuration.BATTLE)
    if spell in ENVIRONMENT_SPELLS:
        return FormalSpellDefinition('RULE-SPELL-003:'+spell.value.replace('_','-'),ELEMENTALISM_LORE_ID,
            2 if spell is PcSpellId.EYE_OF_THE_STORM else 1,SpellTargetKind.ZONE,
            SpellRange.SHORT if spell is PcSpellId.CREATE_SPRING else SpellRange.MEDIUM,SpellDuration.OTHER)
    return FormalSpellDefinition('RULE-SPELL-003:fire-breath', ELEMENTALISM_LORE_ID,
        2, SpellTargetKind.ZONE, SpellRange.MEDIUM, SpellDuration.INSTANT)


def pc_spell_damage(spell: PcSpellId, potency: int, armoured: bool) -> int:
    """Printed direct Damage for an already admitted positive-Potency effect."""
    from towr.domain.pc_improvised_spell_models import PcPettySpell, PettyEffect
    _integer(potency, 'spell effect Potency', 1)
    if type(armoured) is not bool:
        raise TypeError('spell target armour must be an exact bool fact')
    if type(spell) is PcPettySpell and spell.effect is PettyEffect.DAMAGE:
        return 4 + potency
    _spell(spell)
    if spell in (*ENVIRONMENT_SPELLS,PcSpellId.HAMMERHAND,PcSpellId.SPONTANEOUS_COMBUSTION,PcSpellId.WIND_BLAST,
            PcSpellId.OAKEN_SHIELD,PcSpellId.FLEETFOOT,PcSpellId.RALLY,
            PcSpellId.CURSE_OF_COWARDLY_FLIGHT,PcSpellId.STAUNCH,PcSpellId.IGNITE_MISSILES,PcSpellId.SMASH,
            PcSpellId.PIT_OF_DESPAIR,PcSpellId.FIERY_AEGIS,PcSpellId.FLAMING_SWORD,PcSpellId.PLAGUE_OF_RUST,
            PcSpellId.SUMMON_EARTH_SPIRIT):
        raise ValueError('this formal spell has no immediate Damage')
    if spell is PcSpellId.LIGHTNING_BLAST:
        return 4 + potency + int(armoured)
    if spell is PcSpellId.FIREBALL:
        return 5 + potency
    return 3 if armoured else 4


def wizard_knows_spell(wizard, spell: PcSpellId) -> bool:
    return wizard is not None and wizard.arcane_paraphernalia and (
        spell in wizard.memorised_spells or wizard.grimoire is not None and spell in wizard.grimoire.spells)

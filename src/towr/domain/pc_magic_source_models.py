"""Common Wizard knowledge and the currently supported formal spells.

PG1.4 III81/87, IV98–99, VI135 and VIII155–174. These models admit
an already trained Wizard; they do not simulate character creation or downtime.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from enum import Enum
from towr.domain.grimoire_models import GrimoireSource
from towr.domain.arcane_item_models import ArcaneItems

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
    GLITTERING_ROBE = 'glittering_robe'
    MIND_RAZOR = 'mind_razor'
    COLUMN_OF_CRYSTAL = 'column_of_crystal'
    SHIMMERING_BEAST = 'shimmering_beast'
    SHIMMERING_TWIN = 'shimmering_twin'
    THE_SUMMONING = 'the_summoning'
    GATHERING_DARKNESS = 'gathering_darkness'
    DAEMONIC_VESSEL = 'daemonic_vessel'
    FRIENDLY_FACE = 'friendly_face'
    FOOLS_GOLD = 'fools_gold'
    GLAMOUR = 'glamour'
    MORRS_APPARITION = 'morrs_apparition'
    THROW_VOICE = 'throw_voice'
    BILOCATION = 'bilocation'
    DESTROY_UNDEAD = 'destroy_undead'
    VANHELS_DANSE_MACABRE = 'vanhels_danse_macabre'
    THE_DWELLERS_BELOW = 'the_dwellers_below'
    FACE_OF_DEATH = 'face_of_death'
    THE_FINAL_ACT = 'the_final_act'
    RAISE_THE_DEAD = 'raise_the_dead'
    INVIGORATING_VITAE = 'invigorating_vitae'
    SCREAMING_SKULL = 'screaming_skull'
    CURSE_OF_YEARS = 'curse_of_years'
    SEANCE_OF_THE_STOLEN_VOICE = 'seance_of_the_stolen_voice'
    SPECTRAL_STEED = 'spectral_steed'
    INVOCATION_OF_NEHEK = 'invocation_of_nehek'
    ARISE = 'arise'
    DJAFS_INCANTATION_OF_CURSED_BLADES = 'djafs_incantation_of_cursed_blades'
    USEKHPS_INCANTATION_OF_DESICCATION = 'usekhps_incantation_of_desiccation'
    NPC_VANHELS_DANSE_MACABRE = 'npc_vanhels_danse_macabre'
    NPC_THE_DWELLERS_BELOW = 'npc_the_dwellers_below'
    NIGHTS_DARK_MASTER = 'nights_dark_master'
    MANTLE_OF_GHOROK = 'mantle_of_ghorok'
    VILETIDE = 'viletide'
    DEVOLVE = 'devolve'
    FIST_OF_GORK = 'fist_of_gork'
    EVIL_SUN_SHININ = 'evil_sun_shinin'
    GAZE_OF_GORK = 'gaze_of_gork'
    FIST_OF_MORK = 'fist_of_mork'
    BAD_MOON_RIZIN = 'bad_moon_rizin'
    MORKS_CURSE = 'morks_curse'
    BIG_SMARTZ = 'big_smartz'
    TROLL_BRAINZ = 'troll_brainz'
    FOETID_WHIRLPOOL = 'foetid_whirlpool'


NPC_ONLY_SPELLS = (PcSpellId.THE_SUMMONING,PcSpellId.GATHERING_DARKNESS,PcSpellId.DAEMONIC_VESSEL,
    PcSpellId.SHIMMERING_TWIN,PcSpellId.INVOCATION_OF_NEHEK,PcSpellId.ARISE,
    PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION,
    PcSpellId.NPC_VANHELS_DANSE_MACABRE,PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.NIGHTS_DARK_MASTER,
    PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.DEVOLVE,
    PcSpellId.FIST_OF_GORK,PcSpellId.EVIL_SUN_SHININ,PcSpellId.GAZE_OF_GORK,
    PcSpellId.FIST_OF_MORK,PcSpellId.BAD_MOON_RIZIN,PcSpellId.MORKS_CURSE,
    PcSpellId.BIG_SMARTZ,PcSpellId.TROLL_BRAINZ,PcSpellId.FOETID_WHIRLPOOL)


ENVIRONMENT_SPELLS = (PcSpellId.COMFORT,PcSpellId.CREATE_SPRING,PcSpellId.EYE_OF_THE_STORM)
NECROMANCY_ITEMS = (PcSpellId.INVIGORATING_VITAE,PcSpellId.SCREAMING_SKULL)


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
    arcane_items: ArcaneItems = field(default_factory=ArcaneItems,kw_only=True)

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
            if spell in NPC_ONLY_SPELLS:
                raise ValueError('intrinsic NPC spell cannot be acquired through the PG Wizard source')
            if pc_spell_definition(spell).lore_id not in self.lores:
                raise ValueError('a memorised spell requires its known Magic Lore')
        if len(set(self.memorised_spells)) != len(self.memorised_spells):
            raise ValueError('memorised spells must not repeat')
        if type(self.arcane_paraphernalia) is not bool:
            raise TypeError('Arcane Paraphernalia requires an explicit bool fact')
        if type(self.arcane_items) is not ArcaneItems:
            raise TypeError('Wizard Arcane Items require their exact typed source')
        replace(self.arcane_items)
        if self.grimoire is not None:
            from towr.domain.grimoire_models import GrimoireSource
            from towr.domain.faith_prayer_test_models import _same
            if type(self.grimoire) is not GrimoireSource or not _same(self.grimoire,replace(self.grimoire)):
                raise TypeError('Wizard grimoire requires its complete actual knowledge source')
            if any(spell in NPC_ONLY_SPELLS for spell in self.grimoire.spells):
                raise ValueError('intrinsic NPC spell cannot be acquired through the PG Wizard grimoire')
            if any(pc_spell_definition(spell).lore_id not in self.lores for spell in self.grimoire.spells):
                raise ValueError('reading a formal spell still requires its actual known Magic Lore')


def pc_spell_definition(spell: PcSpellId) -> FormalSpellDefinition:
    """Return fresh immutable canonical metadata, independent of actor identity."""
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
    if type(spell) is PcImprovisedSpell:
        return spell.casting_definition
    _spell(spell)
    if spell in NPC_ONLY_SPELLS:
        from towr.domain.npc_spellcasting_models import npc_spellcasting_definition
        return npc_spellcasting_definition(spell)
    if spell is PcSpellId.THE_FINAL_ACT:
        return FormalSpellDefinition('RULE-SPELL-005:the-final-act', 'necromancy',
            2, SpellTargetKind.OBJECT, SpellRange.CLOSE, SpellDuration.INSTANT)
    if spell is PcSpellId.RAISE_THE_DEAD:
        return FormalSpellDefinition('RULE-SPELL-005:raise-the-dead', 'necromancy',
            3, SpellTargetKind.OBJECT, SpellRange.CLOSE, SpellDuration.POTENCY_DAYS)
    if spell is PcSpellId.INVIGORATING_VITAE:
        return FormalSpellDefinition('RULE-SPELL-005:invigorating-vitae', 'necromancy',
            3, SpellTargetKind.OBJECT, SpellRange.CLOSE, SpellDuration.POTENCY_DAYS)
    if spell is PcSpellId.SCREAMING_SKULL:
        return FormalSpellDefinition('RULE-SPELL-005:screaming-skull', 'necromancy',
            3, SpellTargetKind.OBJECT, SpellRange.CLOSE, SpellDuration.BATTLE)
    if spell is PcSpellId.CURSE_OF_YEARS:
        return FormalSpellDefinition('RULE-SPELL-005:curse-of-years', 'necromancy',
            3, SpellTargetKind.CREATURE, SpellRange.SHORT, SpellDuration.INSTANT)
    if spell is PcSpellId.SEANCE_OF_THE_STOLEN_VOICE:
        return FormalSpellDefinition('RULE-SPELL-005:seance-of-the-stolen-voice', 'necromancy',
            3, SpellTargetKind.OTHER, SpellRange.SELF, SpellDuration.INSTANT)
    if spell is PcSpellId.SPECTRAL_STEED:
        return FormalSpellDefinition('RULE-SPELL-005:spectral-steed', 'necromancy',
            2, SpellTargetKind.OBJECT, SpellRange.CLOSE, SpellDuration.OTHER)
    if spell is PcSpellId.THE_DWELLERS_BELOW:
        return FormalSpellDefinition('RULE-SPELL-005:the-dwellers-below', 'necromancy',
            1, SpellTargetKind.ZONE, SpellRange.LONG, SpellDuration.POTENCY_TURNS)
    if spell is PcSpellId.FACE_OF_DEATH:
        return FormalSpellDefinition('RULE-SPELL-005:face-of-death', 'necromancy',
            2, SpellTargetKind.SELF, SpellRange.SELF, SpellDuration.BATTLE)
    if spell is PcSpellId.DESTROY_UNDEAD:
        from towr.domain.pc_necromancy_models import DESTROY_UNDEAD_RULE_ID
        return FormalSpellDefinition(DESTROY_UNDEAD_RULE_ID, 'necromancy',
            3, SpellTargetKind.CREATURE, SpellRange.SHORT, SpellDuration.BATTLE)
    if spell is PcSpellId.VANHELS_DANSE_MACABRE:
        from towr.domain.pc_necromancy_models import VANHEL_RULE_ID
        return FormalSpellDefinition(VANHEL_RULE_ID, 'necromancy',
            2, SpellTargetKind.CREATURE, SpellRange.LONG, SpellDuration.BATTLE)
    if spell is PcSpellId.BILOCATION:
        from towr.domain.pc_bilocation_models import BILOCATION_DEFINITION
        return BILOCATION_DEFINITION
    if spell is PcSpellId.MORRS_APPARITION:
        return FormalSpellDefinition('RULE-SPELL-004:morrs-apparition','illusion',
            3,SpellTargetKind.CREATURE,SpellRange.SHORT,SpellDuration.OTHER)
    if spell is PcSpellId.THROW_VOICE:
        return FormalSpellDefinition('RULE-SPELL-004:throw-voice','illusion',
            1,SpellTargetKind.ZONE,SpellRange.MEDIUM,SpellDuration.INSTANT)
    if spell is PcSpellId.FRIENDLY_FACE:
        return FormalSpellDefinition('RULE-SPELL-004:friendly-face','illusion',
            3,SpellTargetKind.CREATURE,SpellRange.CLOSE,SpellDuration.PERMANENT)
    if spell is PcSpellId.FOOLS_GOLD:
        return FormalSpellDefinition('RULE-SPELL-004:fools-gold','illusion',
            1,SpellTargetKind.OBJECT,SpellRange.CLOSE,SpellDuration.BATTLE)
    if spell is PcSpellId.GLAMOUR:
        return FormalSpellDefinition('RULE-SPELL-004:glamour','illusion',
            2,SpellTargetKind.CREATURE,SpellRange.CLOSE,SpellDuration.BATTLE)
    if spell is PcSpellId.GLITTERING_ROBE:
        return FormalSpellDefinition('RULE-SPELL-004:glittering-robe','illusion',
            1, SpellTargetKind.SELF, SpellRange.CLOSE, SpellDuration.POTENCY_TURNS)
    if spell is PcSpellId.MIND_RAZOR:
        return FormalSpellDefinition('RULE-SPELL-004:mind-razor','illusion',
            2, SpellTargetKind.CREATURE, SpellRange.LONG, SpellDuration.INSTANT)
    if spell is PcSpellId.COLUMN_OF_CRYSTAL:
        return FormalSpellDefinition('RULE-SPELL-004:column-of-crystal','illusion',
            2, SpellTargetKind.SELF, SpellRange.CLOSE, SpellDuration.POTENCY_TURNS)
    if spell is PcSpellId.SHIMMERING_BEAST:
        return FormalSpellDefinition('RULE-SPELL-004:shimmering-beast','illusion',
            1, SpellTargetKind.ZONE, SpellRange.LONG, SpellDuration.BATTLE)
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
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell, PettyEffect
    _integer(potency, 'spell effect Potency', 1)
    if type(armoured) is not bool:
        raise TypeError('spell target armour must be an exact bool fact')
    if type(spell) is PcImprovisedSpell and spell.effect is PettyEffect.DAMAGE:
        return spell.damage_base + potency
    _spell(spell)
    if spell is PcSpellId.THE_SUMMONING:
        return 3+potency
    if spell is PcSpellId.VILETIDE:
        return potency
    if spell is PcSpellId.THE_SUMMONING:
        return 3+potency
    if spell in (PcSpellId.FIST_OF_GORK,PcSpellId.FIST_OF_MORK,PcSpellId.GAZE_OF_GORK):
        return 4+potency
    if spell in (*NPC_ONLY_SPELLS,*ENVIRONMENT_SPELLS,PcSpellId.HAMMERHAND,PcSpellId.SPONTANEOUS_COMBUSTION,PcSpellId.WIND_BLAST,
            PcSpellId.OAKEN_SHIELD,PcSpellId.FLEETFOOT,PcSpellId.RALLY,
            PcSpellId.CURSE_OF_COWARDLY_FLIGHT,PcSpellId.STAUNCH,PcSpellId.IGNITE_MISSILES,PcSpellId.SMASH,
            PcSpellId.PIT_OF_DESPAIR,PcSpellId.FIERY_AEGIS,PcSpellId.FLAMING_SWORD,PcSpellId.PLAGUE_OF_RUST,
            PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.GLITTERING_ROBE,
            PcSpellId.COLUMN_OF_CRYSTAL,PcSpellId.SHIMMERING_BEAST,
            PcSpellId.FRIENDLY_FACE,PcSpellId.FOOLS_GOLD,PcSpellId.GLAMOUR,
            PcSpellId.MORRS_APPARITION,PcSpellId.THROW_VOICE,PcSpellId.VANHELS_DANSE_MACABRE,
            PcSpellId.THE_DWELLERS_BELOW,PcSpellId.FACE_OF_DEATH,PcSpellId.THE_FINAL_ACT,PcSpellId.RAISE_THE_DEAD,
            PcSpellId.INVIGORATING_VITAE,PcSpellId.SCREAMING_SKULL,
            PcSpellId.CURSE_OF_YEARS,PcSpellId.SEANCE_OF_THE_STOLEN_VOICE,PcSpellId.SPECTRAL_STEED):
        raise ValueError('this formal spell has no immediate Damage')
    if spell is PcSpellId.LIGHTNING_BLAST:
        return 4 + potency + int(armoured)
    if spell is PcSpellId.FIREBALL:
        return 5 + potency
    if spell is PcSpellId.MIND_RAZOR:
        return 3 + potency
    if spell is PcSpellId.DESTROY_UNDEAD:
        return 8 + potency
    return 3 if armoured else 4


def wizard_knows_spell(wizard, spell: PcSpellId) -> bool:
    return wizard is not None and wizard.arcane_paraphernalia and (
        spell in wizard.memorised_spells or wizard.grimoire is not None and spell in wizard.grimoire.spells)

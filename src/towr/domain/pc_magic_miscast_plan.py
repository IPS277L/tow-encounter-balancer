"""Pure Miscast task plans for PG1.4 VIII159 and VIII168.

No effects, rolls or pool cleanup happen here. The native owner applies each
task against the current source and completes its mandatory consequences before
moving to the next one. Unknown spatial/GM-dependent continuations remain None.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.magic_models import MiscastTableEntryId
from towr.domain.condition_models import Condition
from towr.domain.pc_improvised_spell_models import PETTY_SPELL_RULE_ID, PettyDuration, PettyHazard
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.ranged_weapon_profiles import RangedWeaponRange

if TYPE_CHECKING:
    from towr.domain.pc_arcane_spill_models import PcArcaneSpillManifestation
    from towr.domain.pc_battlefield_models import PcBattlefieldState


class PcMagicTaskKind(str, Enum):
    DAMAGE = 'damage'
    STAGGER = 'stagger'
    PRONE = 'prone'
    NEXT_TEST_PENALTY = 'next_test_penalty'
    NEXT_TEST_GRIM = 'next_test_grim'
    STENCH_RESPONSE = 'stench_response'
    SUNLIGHT_BLINDNESS = 'sunlight_blindness'
    SPELL_CONDITION = 'spell_condition'
    IGNITE_OBJECT = 'ignite_object'
    SMASH_OBJECT = 'smash_object'
    RECAST_SMASH_RESISTANCE = 'recast_smash_resistance'
    RUST_OBJECT = 'rust_object'
    PIT_RESISTANCE = 'pit_resistance'
    RALLY = 'rally'
    CURSE_RETREAT = 'curse_retreat'
    CURSE_RESISTANCE = 'curse_resistance'
    MIND_RAZOR_RESISTANCE = 'mind_razor_resistance'
    DEVOLVE_RESISTANCE = 'devolve_resistance'
    APPARITION = 'apparition'
    THROW_VOICE = 'throw_voice'
    FINAL_ACT = 'final_act'
    RAISE_DEAD = 'raise_dead'
    CURSE_OF_YEARS = 'curse_of_years'
    SEANCE = 'seance'
    SPECTRAL_STEED = 'spectral_steed'
    MISCAST_RECAST = 'miscast_recast'
    MISCAST_DAEMON = 'miscast_daemon'
    MISCAST_FASCINATING_RIFT = 'miscast_fascinating_rift'
    MISCAST_RIFT_WITNESS = 'miscast_rift_witness'
    MISCAST_TRANSPORT = 'miscast_transport'
    MISCAST_HAZARD_ZONE = 'miscast_hazard_zone'
    MISCAST_TRANSFIGURATION = 'miscast_transfiguration'
    STAUNCH = 'staunch'
    NPC_NECROMANCY_HEAL = 'npc_necromancy_heal'
    MORK_CURSE_ARMOUR = 'mork_curse_armour'
    BIG_SMARTZ = 'big_smartz'
    SPELL_HAZARD = 'spell_hazard'
    SPELL_HAZARD_WOUND = 'spell_hazard_wound'
    RANDOM_WOUND = 'random_wound'
    FIXED_EARS = 'fixed_ears'
    DEATH = 'death'
    DESTROY_UNDEAD = 'destroy_undead'
    FELLOWSHIP_GRIM = 'fellowship_grim'
    ARCANE_SIGHT = 'arcane_sight'
    TRUTHBOUND = 'truthbound'
    FEARED_FOE_ILLUSION = 'feared_foe_illusion'
    SENSE_OF_LOSS = 'sense_of_loss'
    NAUSEATING_WAVE = 'nauseating_wave'
    SHADOW_CHITTERING = 'shadow_chittering'
    FOOD_SPOILED = 'food_spoiled'
    UNNATURAL_WEATHER = 'unnatural_weather'
    NOTE = 'note'


def _identifier(value: str, name: str) -> None:
    if type(value) is not str or not value.strip():
        raise ValueError(f'{name} requires a nonempty exact string')


@dataclass(frozen=True, slots=True)
class PcMagicTask:
    id: str
    kind: PcMagicTaskKind
    target_id: str
    value: int = 0
    note: MiscastTableEntryId | None = None
    affected_ids: tuple[str, ...] = ()
    spell_condition: Condition | None = None
    spell_hazard: PettyHazard | None = None
    spell_duration: PettyDuration | None = None
    hazard_cast_id: str | None = None
    ambient_hazard_id: str | None = None
    hazard_defeat_disposition: NpcDefeatDisposition | None = None
    spell_condition_rule_id: str | None = field(default=None,kw_only=True)
    fire_hazard_rating: int | None = field(default=None,kw_only=True)
    hazard_rule_id: str | None = field(default=None,kw_only=True)
    pit_caster_id: str | None = field(default=None,kw_only=True)
    pit_round: int | None = field(default=None,kw_only=True)
    pit_monstrosity: bool | None = field(default=None,kw_only=True)
    ignores_armour: bool = field(default=False,kw_only=True)
    whole_zone_spell: bool = field(default=False,kw_only=True)
    bilocation_target: BilocationImpactTarget | None = field(default=None, kw_only=True)
    spell_effect_id: str | None = field(default=None, kw_only=True)
    wound_die_rule_id: str | None = field(default=None, kw_only=True)
    rift_id: str | None = field(default=None, kw_only=True)
    arcane_spill: PcArcaneSpillManifestation | None = field(default=None, kw_only=True)
    stench_origin_zone_id: str | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _identifier(self.id, 'magic task ID')
        _identifier(self.target_id, 'magic task target')
        if self.bilocation_target is not None:
            if (type(self.bilocation_target) is not BilocationImpactTarget
                    or self.bilocation_target.effect.caster_id != self.target_id):
                raise ValueError('a frozen magic task must retain its actual Bilocation body')
            replace(self.bilocation_target)
        if type(self.kind) is not PcMagicTaskKind:
            raise TypeError('magic task needs its typed closed effect kind')
        if self.kind is PcMagicTaskKind.MISCAST_RIFT_WITNESS:
            _identifier(self.rift_id, 'witness Rift ID')
        elif self.rift_id is not None:
            raise ValueError('only a Rift witness carries a Rift ID')
        if self.spell_effect_id is not None:
            _identifier(self.spell_effect_id, 'original spell effect')
            if self.kind not in (PcMagicTaskKind.SPELL_CONDITION, PcMagicTaskKind.RANDOM_WOUND, PcMagicTaskKind.STAGGER):
                raise ValueError('only additional spell effects retain a separate original effect')
        if self.wound_die_rule_id is not None:
            _identifier(self.wound_die_rule_id, 'Wounds Table modifier Rule ID')
            if self.kind is not PcMagicTaskKind.DAMAGE:
                raise ValueError('a Wounds Table modifier must belong to its Damage task')
        if type(self.value) is not int:
            raise TypeError('magic task value must be an exact integer')
        if type(self.ignores_armour) is not bool or self.ignores_armour and self.kind is not PcMagicTaskKind.DAMAGE:
            raise TypeError('only magical Damage may carry armour-ignoring provenance')
        if type(self.whole_zone_spell) is not bool or self.whole_zone_spell and self.kind is not PcMagicTaskKind.DAMAGE:
            raise TypeError('whole-Zone spell coverage requires its actual Damage task')
        if self.kind in (PcMagicTaskKind.DAMAGE, PcMagicTaskKind.SPELL_HAZARD_WOUND,
                PcMagicTaskKind.CURSE_RESISTANCE, PcMagicTaskKind.DEVOLVE_RESISTANCE, PcMagicTaskKind.STAUNCH, PcMagicTaskKind.NPC_NECROMANCY_HEAL,
                PcMagicTaskKind.MORK_CURSE_ARMOUR, PcMagicTaskKind.SMASH_OBJECT,
                PcMagicTaskKind.RECAST_SMASH_RESISTANCE,
                PcMagicTaskKind.PIT_RESISTANCE,PcMagicTaskKind.RUST_OBJECT,PcMagicTaskKind.RAISE_DEAD,
                PcMagicTaskKind.CURSE_OF_YEARS, PcMagicTaskKind.SEANCE):
            if self.value < 1:
                raise ValueError('magical Damage or effect Potency must be positive')
        elif self.kind is PcMagicTaskKind.NEXT_TEST_PENALTY:
            if self.value != -1:
                raise ValueError('Hideous Stench changes its next Test by exactly -1d')
        elif self.kind is PcMagicTaskKind.FIXED_EARS:
            if self.value != 11:
                raise ValueError('Ear Damage must retain fixed Wounds Table result11')
        elif self.value != 0:
            raise ValueError('this magic task does not carry a numeric amount')
        pit_facts = (self.pit_caster_id,self.pit_round,self.pit_monstrosity)
        if self.kind is PcMagicTaskKind.PIT_RESISTANCE:
            _identifier(self.pit_caster_id,'Pit caster')
            if type(self.pit_round) is not int or self.pit_round < 1 or type(self.pit_monstrosity) is not bool:
                raise ValueError('Pit resistance retains its actual round and creature type')
        elif any(value is not None for value in pit_facts):
            raise ValueError('only Pit resistance retains burial facts')
        if self.note is not None and type(self.note) is not MiscastTableEntryId:
            raise TypeError('magic task note must preserve its typed Miscast entry')
        if self.kind is PcMagicTaskKind.NOTE and self.note is None:
            raise ValueError('a nonnumeric Miscast note must identify its actual entry')
        if self.arcane_spill is not None:
            from towr.domain.pc_arcane_spill_models import PcArcaneSpillManifestation
            if (type(self.arcane_spill) is not PcArcaneSpillManifestation or self.kind is not PcMagicTaskKind.NOTE
                    or self.note is not MiscastTableEntryId.ARCANE_SPILL):
                raise ValueError('a minor manifestation requires its actual Arcane Spill note')
        if self.stench_origin_zone_id is not None:
            _identifier(self.stench_origin_zone_id,'Stench origin Zone')
            if self.kind is not PcMagicTaskKind.STENCH_RESPONSE:
                raise ValueError('only a Stench response retains its roll-time origin')
        if (self.kind is PcMagicTaskKind.SPELL_CONDITION) != (type(self.spell_condition) is Condition):
            raise TypeError('a spell condition task requires its exact Condition')
        if self.spell_condition_rule_id is not None:
            if self.kind is not PcMagicTaskKind.SPELL_CONDITION:
                raise ValueError('only a spell Condition can carry its spell Rule ID')
            _identifier(self.spell_condition_rule_id, 'spell Condition Rule ID')
        if self.fire_hazard_rating is not None and (self.spell_condition is not Condition.ABLAZE
                or type(self.fire_hazard_rating) is not int or self.fire_hazard_rating < 1):
            raise ValueError('fire Hazard requires an actual Ablaze spell effect')
        if self.kind is PcMagicTaskKind.SPELL_HAZARD:
            if type(self.spell_hazard) is not PettyHazard:
                raise TypeError('a spell Hazard task requires its exact exposure')
            self.hazard_exposure()
        elif self.spell_hazard is not None:
            raise ValueError('only a spell Hazard task can carry an exposure')
        if self.hazard_rule_id is not None:
            if self.kind is not PcMagicTaskKind.SPELL_HAZARD:
                raise ValueError('only an actual Hazard task can carry its exposure Rule ID')
            _identifier(self.hazard_rule_id,'spell Hazard Rule ID')
        if self.spell_duration is not None and (type(self.spell_duration) is not PettyDuration
                or self.kind is not PcMagicTaskKind.SPELL_CONDITION):
            raise TypeError('only a literal spell Condition can carry a duration')
        if self.hazard_cast_id is not None:
            _identifier(self.hazard_cast_id, 'Hazard cast ID')
        if self.ambient_hazard_id is not None:
            _identifier(self.ambient_hazard_id, 'ambient Hazard ID')
            if self.hazard_cast_id is not None:
                raise ValueError('ambient Hazard cannot belong to a spell')
        if self.hazard_defeat_disposition is not None and (
                self.hazard_cast_id is None and self.ambient_hazard_id is None
                or type(self.hazard_defeat_disposition) is not NpcDefeatDisposition):
            raise TypeError('Hazard defeat requires its actual source and exact GM disposition')
        _ordered_ids(self.affected_ids, 'magic task affected IDs')

    @property
    def applied_condition(self):
        if self.kind is PcMagicTaskKind.CURSE_OF_YEARS:
            return Condition.DRAINED
        if self.kind is PcMagicTaskKind.SPELL_CONDITION:
            return self.spell_condition
        return Condition.PRONE if self.kind is PcMagicTaskKind.PRONE else None

    @property
    def condition_rule_id(self):
        if self.kind is PcMagicTaskKind.CURSE_OF_YEARS:
            from towr.domain.pc_curse_of_years_models import RULE_ID
            return RULE_ID
        if self.note is not None:
            return 'RULE-MISCAST-TABLE:' + self.note.value
        return self.spell_condition_rule_id or PETTY_SPELL_RULE_ID

    def hazard_exposure(self):
        return self.spell_hazard.exposure(self.id,self.hazard_rule_id or PETTY_SPELL_RULE_ID)


def _ordered_ids(values: tuple[str, ...], name: str) -> None:
    if type(values) is not tuple:
        raise TypeError(f'{name} must be an ordered tuple')
    for value in values:
        _identifier(value, name)
    if len(set(values)) != len(values):
        raise ValueError(f'{name} cannot repeat a target')


_UNSUPPORTED = frozenset((
    MiscastTableEntryId.OBJECTS_TRANSFIGURED,
    MiscastTableEntryId.RANDOM_TRANSPORT,
    MiscastTableEntryId.SPELL_RECAST,
    MiscastTableEntryId.ZONE_HAZARD,
    MiscastTableEntryId.DAEMON_RIFT,
    MiscastTableEntryId.FASCINATING_RIFT,
))
_NATIVE_SCENE_EFFECTS = {
    MiscastTableEntryId.RANDOM_TRANSPORT: PcMagicTaskKind.MISCAST_TRANSPORT,
    MiscastTableEntryId.ZONE_HAZARD: PcMagicTaskKind.MISCAST_HAZARD_ZONE,
    MiscastTableEntryId.OBJECTS_TRANSFIGURED: PcMagicTaskKind.MISCAST_TRANSFIGURATION,
}
def pc_miscast_tasks(
    entry: MiscastTableEntryId,
    source_id: str,
    caster_id: str,
    party_ids: tuple[str, ...],
    enemy_ids: tuple[str, ...],
) -> tuple[PcMagicTask, ...] | None:
    """Snapshot ordered affected actors; do not select replacement GM effects.

    The battle owner limits affected actors by actual range and attaches the
    roll-time manifestation to the Arcane Spill note.
    """
    if type(entry) is not MiscastTableEntryId:
        raise TypeError('Miscast task planning requires its actual typed table entry')
    _identifier(source_id, 'Miscast source ID')
    _identifier(caster_id, 'Miscast caster ID')
    _ordered_ids(party_ids, 'Miscast party IDs')
    _ordered_ids(enemy_ids, 'Miscast enemy IDs')
    actors = (*party_ids, *enemy_ids)
    if caster_id not in actors:
        raise ValueError('Miscast must retain its actual caster')
    if len(set(actors)) != len(actors):
        raise ValueError('Miscast party and enemy IDs must be distinct')
    if entry in _UNSUPPORTED:
        return None
    tasks: list[PcMagicTask] = []

    def add(kind: PcMagicTaskKind, target: str, value: int = 0,
            affected: tuple[str, ...] = ()) -> None:
        tasks.append(PcMagicTask(f'{source_id}:{len(tasks)}:{kind.value}:{target}',
            kind, target, value, entry, affected))

    if entry is MiscastTableEntryId.FOOD_SPOILED:
        add(PcMagicTaskKind.FOOD_SPOILED,caster_id)
    elif entry is MiscastTableEntryId.UNNATURAL_WEATHER:
        add(PcMagicTaskKind.UNNATURAL_WEATHER,caster_id)
    elif entry is MiscastTableEntryId.SENSE_OF_LOSS:
        add(PcMagicTaskKind.SENSE_OF_LOSS,caster_id,affected=actors)
    elif entry is MiscastTableEntryId.NAUSEATING_WAVE:
        add(PcMagicTaskKind.NAUSEATING_WAVE,caster_id,affected=actors)
    elif entry is MiscastTableEntryId.SHADOW_CHITTERING:
        add(PcMagicTaskKind.SHADOW_CHITTERING,caster_id)
    elif entry is MiscastTableEntryId.ARCANE_SPILL:
        add(PcMagicTaskKind.STAGGER, caster_id)
        add(PcMagicTaskKind.NOTE, caster_id, affected=actors)
    elif entry is MiscastTableEntryId.HIDEOUS_STENCH:
        for actor in actors:
            add(PcMagicTaskKind.STENCH_RESPONSE, actor)
        add(PcMagicTaskKind.FELLOWSHIP_GRIM, caster_id)
    elif entry is MiscastTableEntryId.SUNLIGHT_BLINDNESS:
        add(PcMagicTaskKind.SUNLIGHT_BLINDNESS, caster_id)
    elif entry is MiscastTableEntryId.UNNATURAL_WIND:
        for actor in actors:
            add(PcMagicTaskKind.PRONE, actor)
    elif entry is MiscastTableEntryId.ARCANE_SIGHT:
        add(PcMagicTaskKind.ARCANE_SIGHT, caster_id)
    elif entry is MiscastTableEntryId.TRUTHBOUND:
        add(PcMagicTaskKind.TRUTHBOUND, caster_id)
    elif entry is MiscastTableEntryId.FEARED_FOE_ILLUSION:
        add(PcMagicTaskKind.FEARED_FOE_ILLUSION, caster_id)
    elif entry is MiscastTableEntryId.INTERNAL_DAMAGE:
        add(PcMagicTaskKind.RANDOM_WOUND, caster_id)
    elif entry is MiscastTableEntryId.EAR_DAMAGE:
        for actor in actors:
            add(PcMagicTaskKind.FIXED_EARS, actor, 11)
    elif entry is MiscastTableEntryId.CATASTROPHIC_DEATH:
        add(PcMagicTaskKind.DEATH, caster_id)
    else:
        raise ValueError('Miscast entry has no agreed PC task plan')
    return tuple(tasks)


_MISCAST_RANGES = {
    MiscastTableEntryId.SENSE_OF_LOSS: RangedWeaponRange.MEDIUM,
    MiscastTableEntryId.NAUSEATING_WAVE: RangedWeaponRange.SHORT,
    MiscastTableEntryId.ARCANE_SPILL: RangedWeaponRange.SHORT,
    MiscastTableEntryId.HIDEOUS_STENCH: RangedWeaponRange.SHORT,
    MiscastTableEntryId.UNNATURAL_WIND: RangedWeaponRange.SHORT,
    MiscastTableEntryId.EAR_DAMAGE: RangedWeaponRange.SHORT,
}


def pc_spatial_miscast_tasks(
    entry: MiscastTableEntryId,
    source_id: str,
    body_ids: tuple[str, ...],
    party_ids: tuple[str, ...],
    npc_ids: tuple[str, ...],
    battlefield: PcBattlefieldState | None,
    *,
    enable_spatial_effect=False,
) -> tuple[PcMagicTask, ...] | None:
    """Plan one rolled entry from all supplied bodies in the roll-time geometry."""
    from towr.domain.pc_battlefield_models import battlefield_range

    _ordered_ids(body_ids, 'Miscast bodies')
    if len(body_ids) not in (1, 2):
        raise ValueError('Miscast needs one caster body or two Bilocation bodies')
    if len(body_ids) == 2 and battlefield is None:
        raise ValueError('two Miscast bodies need their actual battlefield positions')
    if not set(body_ids).issubset((*party_ids, *npc_ids)):
        raise ValueError('each Miscast body must be an admitted target')
    if type(entry) is not MiscastTableEntryId:
        raise TypeError('Miscast task planning requires its actual typed table entry')
    if enable_spatial_effect:
        if battlefield is None or entry not in _NATIVE_SCENE_EFFECTS:
            raise ValueError('native scene Miscast requires a supported entry and actual battlefield')
        kind = _NATIVE_SCENE_EFFECTS[entry]
        return tuple(PcMagicTask(f'{source_id}:{index}:{kind.value}:{body}', kind, body, note=entry)
            for index, body in enumerate(body_ids, start=1))
    if len(body_ids) == 2:
        for body in body_ids:
            battlefield.spatial.placement_for(body)

    maximum = _MISCAST_RANGES.get(entry)
    bands = tuple(RangedWeaponRange)
    tasks = []
    for index, body in enumerate(body_ids, start=1):
        reached_party = party_ids
        reached_npcs = npc_ids
        if maximum is not None and battlefield is not None:
            reach = bands.index(maximum)

            def reached(actor):
                return actor == body or bands.index(battlefield_range(battlefield, body, actor)) <= reach

            reached_party = tuple(actor for actor in party_ids if reached(actor))
            reached_npcs = tuple(actor for actor in npc_ids if reached(actor))
        origin_id = source_id if len(body_ids) == 1 else f'{source_id}:body:{index}'
        planned = pc_miscast_tasks(entry, origin_id, body, reached_party, reached_npcs)
        if planned is None:
            return None
        if entry is MiscastTableEntryId.HIDEOUS_STENCH and battlefield is not None:
            zone = battlefield.spatial.placement_for(body).zone_id
            planned = tuple(replace(task, stench_origin_zone_id=zone)
                if task.kind is PcMagicTaskKind.STENCH_RESPONSE else task for task in planned)
        tasks.extend(planned)
    return tuple(tasks)

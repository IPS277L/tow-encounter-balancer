"""Pure PG159 Miscast task plans for the accepted single-Zone PC scene.

No effects, rolls or pool cleanup happen here. The native owner applies each
task against the current source and completes its mandatory consequences before
moving to the next one. Unknown spatial/GM-dependent continuations remain None.
"""
from dataclasses import dataclass, field
from enum import Enum

from towr.domain.magic_models import MiscastTableEntryId
from towr.domain.condition_models import Condition
from towr.domain.pc_improvised_spell_models import PETTY_SPELL_RULE_ID, PettyDuration, PettyHazard
from towr.domain.minion_defeat_models import NpcDefeatDisposition


class PcMagicTaskKind(str, Enum):
    DAMAGE = 'damage'
    STAGGER = 'stagger'
    PRONE = 'prone'
    NEXT_TEST_PENALTY = 'next_test_penalty'
    BLINDED = 'blinded'
    SPELL_CONDITION = 'spell_condition'
    IGNITE_OBJECT = 'ignite_object'
    SMASH_OBJECT = 'smash_object'
    RUST_OBJECT = 'rust_object'
    PIT_RESISTANCE = 'pit_resistance'
    RALLY = 'rally'
    CURSE_RETREAT = 'curse_retreat'
    CURSE_RESISTANCE = 'curse_resistance'
    STAUNCH = 'staunch'
    SPELL_HAZARD = 'spell_hazard'
    SPELL_HAZARD_WOUND = 'spell_hazard_wound'
    RANDOM_WOUND = 'random_wound'
    FIXED_EARS = 'fixed_ears'
    DEATH = 'death'
    FELLOWSHIP_GRIM = 'fellowship_grim'
    AWARENESS_GRIM = 'awareness_grim'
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

    def __post_init__(self) -> None:
        _identifier(self.id, 'magic task ID')
        _identifier(self.target_id, 'magic task target')
        if type(self.kind) is not PcMagicTaskKind:
            raise TypeError('magic task needs its typed closed effect kind')
        if type(self.value) is not int:
            raise TypeError('magic task value must be an exact integer')
        if self.kind in (PcMagicTaskKind.DAMAGE, PcMagicTaskKind.SPELL_HAZARD_WOUND,
                PcMagicTaskKind.CURSE_RESISTANCE, PcMagicTaskKind.STAUNCH, PcMagicTaskKind.SMASH_OBJECT,
                PcMagicTaskKind.PIT_RESISTANCE,PcMagicTaskKind.RUST_OBJECT):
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
        if self.kind is PcMagicTaskKind.SPELL_CONDITION:
            return self.spell_condition
        return {PcMagicTaskKind.PRONE:Condition.PRONE, PcMagicTaskKind.BLINDED:Condition.BLINDED}.get(self.kind)

    @property
    def condition_rule_id(self):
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
_SCENE_NOTES = frozenset((
    MiscastTableEntryId.SENSE_OF_LOSS,
    MiscastTableEntryId.NAUSEATING_WAVE,
    MiscastTableEntryId.FOOD_SPOILED,
    MiscastTableEntryId.UNNATURAL_WEATHER,
))
_CASTER_NOTES = frozenset((
    MiscastTableEntryId.SHADOW_CHITTERING,
    MiscastTableEntryId.TRUTHBOUND,
    MiscastTableEntryId.FEARED_FOE_ILLUSION,
))


def pc_miscast_tasks(
    entry: MiscastTableEntryId,
    source_id: str,
    caster_id: str,
    party_ids: tuple[str, ...],
    enemy_ids: tuple[str, ...],
) -> tuple[PcMagicTask, ...] | None:
    """Snapshot ordered affected actors; do not select replacement GM effects.

    Scene premises are explicit in ADR-0120: daylight, all actors in the same
    Close scene, no Give Ground route, Minions rather than Monstrosities, and a
    harmless minor Elementalism manifestation for Arcane Spill.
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

    if entry in _SCENE_NOTES:
        add(PcMagicTaskKind.NOTE, caster_id, affected=actors)
    elif entry in _CASTER_NOTES:
        add(PcMagicTaskKind.NOTE, caster_id, affected=(caster_id,))
    elif entry is MiscastTableEntryId.ARCANE_SPILL:
        add(PcMagicTaskKind.STAGGER, caster_id)
        add(PcMagicTaskKind.NOTE, caster_id, affected=actors)
    elif entry is MiscastTableEntryId.HIDEOUS_STENCH:
        for actor in actors:
            add(PcMagicTaskKind.NEXT_TEST_PENALTY, actor, -1)
        add(PcMagicTaskKind.FELLOWSHIP_GRIM, caster_id)
    elif entry is MiscastTableEntryId.SUNLIGHT_BLINDNESS:
        add(PcMagicTaskKind.BLINDED, caster_id)
    elif entry is MiscastTableEntryId.UNNATURAL_WIND:
        for actor in actors:
            add(PcMagicTaskKind.PRONE, actor)
    elif entry is MiscastTableEntryId.ARCANE_SIGHT:
        add(PcMagicTaskKind.AWARENESS_GRIM, caster_id)
        # The same typed entry retains Glorious magical-phenomena detection;
        # do not turn that context-specific benefit into general Glorious Tests.
        add(PcMagicTaskKind.NOTE, caster_id, affected=(caster_id,))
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

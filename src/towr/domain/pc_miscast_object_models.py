"""Finite confirmed small objects affected by PG VIII159."""
from dataclasses import dataclass, replace

from towr.domain.miscast_effect_models import MiscastObjectsTransfiguredRequest, MiscastObjectsTransfiguredResult


@dataclass(frozen=True, slots=True)
class PcMiscastSmallObject:
    id: str
    zone: int
    creature: str
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.id, self.creature, self.gm_confirmation_id)) or type(self.zone) is not int:
            raise ValueError('Transfiguration requires the confirmed object, zone and creature')


@dataclass(frozen=True, slots=True)
class PcObjectTransfiguration:
    source: PcMiscastSmallObject
    direction_zone_id: str | None


@dataclass(frozen=True, slots=True)
class PcMiscastTransfiguration:
    roll: MiscastObjectsTransfiguredResult
    objects: tuple[PcObjectTransfiguration, ...]
    draws: tuple[int, ...]


def transfigured_object_ids(state):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    return frozenset(change.source.id for proof in state.history if type(proof) is PcMagicEffectProof
        and type(proof.result) is PcMiscastTransfiguration for change in proof.result.objects)


def build_miscast_transfiguration(state, task, rng):
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.rules.miscast_effect_resolution import resolve_objects_transfigured

    rolled = state.magic_pending.miscast_roll
    source = replace(rolled.effect_request, target_id=task.target_id)
    result = resolve_objects_transfigured(MiscastObjectsTransfiguredRequest(task.id, source, rolled.state), rng)
    field = state.battlefield
    origin = field.spatial.placement_for(task.target_id).zone_id
    gone = transfigured_object_ids(state)
    available = [row for row in state.source.battlefield.miscast_small_objects
        if row.id not in gone and ground_zone_id(state, row.zone) == origin]
    directions = field.spatial.graph.adjacent_zone_ids(origin)
    changes = []
    draws = [result.object_count_roll]
    for _ in range(min(result.object_count_roll,len(available))):
        selected = _choose_index(rng, len(available), draws)
        direction = None if not directions else directions[_choose_index(rng, len(directions), draws)]
        changes.append(PcObjectTransfiguration(available.pop(selected), direction))
    return PcMiscastTransfiguration(result, tuple(changes), tuple(draws))


def _choose_index(rng, count, draws):
    index = rng.randint(0, count - 1)
    if type(index) is not int or not 0 <= index < count:
        raise ValueError('Transfiguration must select from its actual distinct candidates')
    draws.append(index)
    return index

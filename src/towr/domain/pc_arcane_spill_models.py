"""Declared minor manifestations and their roll-time positions, PG1.4 VIII159."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.pc_magic_source_models import ELEMENTALISM_LORE_ID, MAGIC_LORE_IDS


@dataclass(frozen=True, slots=True)
class PcArcaneSpill:
    caster_id: str
    lore_id: str
    description: str
    gm_confirmation_id: str
    zone: int | None = None
    near_actor_id: str | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip()
                for value in (self.caster_id, self.description, self.gm_confirmation_id)):
            raise ValueError('Arcane Spill requires its caster, minor manifestation and GM confirmation')
        if type(self.lore_id) is not str or self.lore_id not in MAGIC_LORE_IDS:
            raise ValueError('Arcane Spill requires a valid Magic Lore')
        if self.zone is not None and type(self.zone) is not int:
            raise TypeError('Arcane Spill zone must be an exact ground zone index')
        if self.near_actor_id is not None and (type(self.near_actor_id) is not str
                or not self.near_actor_id.strip() or self.zone is not None):
            raise ValueError('Arcane Spill can name one ground Zone or one actor as its placement')


class ArcaneSpillStatus(str, Enum):
    MANIFESTED = 'manifested'
    ELEMENTALISM_DEFAULT = 'elementalism_default'
    AWAITING_GM = 'awaiting_gm'
    OUT_OF_RANGE = 'out_of_range'
    ANCHOR_ABSENT = 'anchor_absent'


@dataclass(frozen=True, slots=True)
class PcArcaneSpillManifestation:
    origin_zone_id: str
    zone_id: str | None
    lore_id: str | None
    status: ArcaneSpillStatus
    declaration: PcArcaneSpill | None = None


def validate_arcane_spill_scene(scene, last_zone):
    rows = scene.arcane_spills
    if type(rows) is not tuple or any(type(row) is not PcArcaneSpill for row in rows):
        raise TypeError('Arcane Spill requires immutable GM declarations')
    if len({row.caster_id for row in rows}) != len(rows):
        raise ValueError('each caster may have one Arcane Spill declaration')
    for row in rows:
        replace(row)
        if row.zone is not None and not -3 <= row.zone <= last_zone:
            raise ValueError('Arcane Spill requires an admitted ground Zone')


def studied_magic_lores(wizard, facts):
    profile = () if wizard is None else wizard.lores
    learned = () if facts is None else tuple(row.id for row in facts.lores if row.magic and row.id in MAGIC_LORE_IDS)
    return frozenset((*profile, *learned))


def validate_arcane_spill_casters(scene, ids, learned_lores, *, generated_ids=()):
    if scene is None:
        return
    for row in scene.arcane_spills:
        if row.caster_id not in ids:
            raise ValueError('Arcane Spill caster must be in the guaranteed roster')
        if row.near_actor_id is not None and row.near_actor_id not in ids:
            raise ValueError('Arcane Spill placement actor must be in the guaranteed roster')
        if row.caster_id in generated_ids:
            continue
        if row.lore_id not in learned_lores.get(row.caster_id, ()):
            raise ValueError('Arcane Spill caster must actually know its declared Magic Lore')


def arcane_spill_manifestation(state, body, declaration, lores):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    field = state.battlefield
    origin = state.source.facts.zone_id if field is None else field.spatial.placement_for(body).zone_id
    if declaration is not None:
        if declaration.lore_id not in lores:
            raise ValueError('Arcane Spill lost its caster’s declared Magic Lore')
        if declaration.near_actor_id is not None:
            anchor = declaration.near_actor_id
            if anchor not in pc_active_actor_ids(state):
                return PcArcaneSpillManifestation(origin, None, declaration.lore_id,
                    ArcaneSpillStatus.ANCHOR_ABSENT, declaration)
            zone = field.spatial.placement_for(anchor).zone_id
            distance = battlefield_range(field, body, anchor)
            status = (ArcaneSpillStatus.MANIFESTED if distance in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT)
                else ArcaneSpillStatus.OUT_OF_RANGE)
            return PcArcaneSpillManifestation(origin, zone, declaration.lore_id, status, declaration)
        zone = origin if declaration.zone is None else ground_zone_id(state, declaration.zone)
        # A zone with no specified actor has no Close relationship. Its
        # position qualifies as Short when it is the body’s actual zone.
        status = ArcaneSpillStatus.MANIFESTED if zone == origin else ArcaneSpillStatus.OUT_OF_RANGE
        return PcArcaneSpillManifestation(origin, zone, declaration.lore_id, status, declaration)
    if ELEMENTALISM_LORE_ID in lores:
        return PcArcaneSpillManifestation(origin, origin,
            ELEMENTALISM_LORE_ID, ArcaneSpillStatus.ELEMENTALISM_DEFAULT)
    return PcArcaneSpillManifestation(origin, None, None, ArcaneSpillStatus.AWAITING_GM)

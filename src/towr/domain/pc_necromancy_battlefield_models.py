"""Ground and fear effects of two formal spells, PG1.4 VIII172."""
from dataclasses import dataclass

from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition


DWELLERS = PcSpellId.THE_DWELLERS_BELOW
FACE = PcSpellId.FACE_OF_DEATH
FACE_OF_DEATH_RULE_ID = pc_spell_definition(FACE).rule_id


def _lifetimes(state, spell):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_sources, pc_cast_spell_lifetimes
    initial = active_initial_spell_sources(state,spell) if spell is DWELLERS and state.source.ongoing_spells else ()
    if not state.history or not any(row.spell_id is spell and row.ongoing_origin is not None
            for row in completed_casting_proofs(state.history)):
        return initial
    rule = pc_spell_definition(spell).rule_id
    return (*initial, *(row for row in pc_cast_spell_lifetimes(state)
        if row.active and row.instance.preflight.definition.rule_id == rule))


def dwellers_in_zone(state, zone):
    return tuple(row for row in _lifetimes(state, DWELLERS)
        if row.instance.preflight.selected_target_id == zone)


def dwellers_prevent_standing(state, actor):
    if state.battlefield is None:
        return False
    sources = _lifetimes(state, DWELLERS)
    if not sources:
        return False
    from towr.domain.pc_actor_models import pc_companion
    placement = next((row for row in state.battlefield.spatial.placements if row.entity_id == actor), None)
    if placement is None:
        companion = pc_companion(state, actor)
        if companion is None:
            return False
        placement = state.battlefield.spatial.placement_for(companion.rider_id)
    from towr.domain.pc_platter_models import platter_prevents_violence
    return any(row.instance.preflight.selected_target_id == placement.zone_id
        and not platter_prevents_violence(state,row.instance.caster_id,actor) for row in sources)


def dwellers_prone_target(state, target):
    return None if target is not None and dwellers_prevent_standing(state, target.entity_id) else target


def face_potency(state, actor):
    from towr.domain.pc_formal_buff_models import active_formal_effects
    return max((effect.potency for effect in active_formal_effects(state,FACE,actor)),default=0)


def face_of_death_effects(state, actor, skill):
    from towr.domain.attack_models import ConditionAfterGiveGroundSpec
    from towr.domain.condition_models import Condition, EffectClassification
    from towr.domain.test_models import Skill
    if skill not in (Skill.MELEE, Skill.BRAWN):
        return ()
    potency = face_potency(state, actor)
    return (ConditionAfterGiveGroundSpec(Condition.BROKEN, FACE_OF_DEATH_RULE_ID,
        EffectClassification.PSYCHOLOGICAL, broken_recovery_threshold=potency),) if potency else ()


def battlefield_necromancy_plan(state, caster, spell, potency, priority, *, recast=False):
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_actor_side
    from towr.domain.pc_battlefield_models import _zone_distance, battlefield_is_midair
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency
    if spell is FACE:
        effective = spell_effect_potency(state, caster, pc_spell_definition(FACE), potency)
        if (not recast and effective <= face_potency(state, caster)) or priority is not None and caster not in priority:
            return SpellChoice()
        return SpellChoice(FACE, (caster,), 0.6)
    if state.battlefield is None:
        return SpellChoice()
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(caster).zone_id
    side = pc_actor_side(state, caster)
    alive = set(pc_active_actor_ids(state))
    zones = spatial.graph.zone_ids if priority is None else priority
    best = SpellChoice()
    for zone in zones:
        if (not spatial.graph.contains(zone) or battlefield_is_midair(state.battlefield, zone, zone=True)
                or _zone_distance(spatial.graph, origin, zone) > 2):
            continue
        sources = dwellers_in_zone(state, zone)
        if not recast and any(row.instance.caster_id == caster for row in sources):
            continue
        value = sum((0.6 if pc_actor_injury(state, row.entity_id).conditions.has(Condition.PRONE) else 0.25)
            * (1 if pc_actor_side(state, row.entity_id) is not side else -1)
            for row in spatial.placements if row.zone_id == zone and row.entity_id in alive)
        if (value > best.value or best.spell is None and priority is not None):
            best = SpellChoice(DWELLERS, (zone,), value, zone_id=zone)
    return best


@dataclass(frozen=True, slots=True)
class PcDwellersBurial:
    actor_id: str
    zone_id: str
    death_source_id: str
    spell_instance_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id, self.zone_id,
                self.death_source_id, self.spell_instance_id)):
            raise TypeError('burial requires exact corpse, location, death and spell identifiers')

    @property
    def id(self):
        return self.death_source_id + ':dwellers-burial'


def buried_by_dwellers(state, actor):
    if not any(type(proof) is PcDwellersBurial for proof in state.history):
        return False
    from towr.domain.pc_miracle_life_models import current_life_start
    return any(type(proof) is PcDwellersBurial and proof.actor_id == actor
        for proof in state.history[current_life_start(state.history, actor):])


def expected_dwellers_burial(state):
    if (state.battlefield is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None):
        return None
    sources = _lifetimes(state, DWELLERS)
    if not sources:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_miracle_life_models import confirmed_current_death
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.injury_models import injury_is_defeated
    roster = {*state.source.pc_activation_order, *state.source.npc_activation_order,
        *(row.source.actor_id for row in state.reinforcements),
        *(row.source.actor_id for row in state.summons),
        *(row.snapshot.state.actor_id for row in state.companions)}
    for placement in state.battlefield.spatial.placements:
        if placement.entity_id not in roster:
            continue
        local_sources = tuple(row for row in sources if row.instance.preflight.selected_target_id == placement.zone_id)
        if not local_sources:
            continue
        for actor in water_physical_subjects(state, placement.entity_id):
            if not injury_is_defeated(pc_actor_injury(state, actor)) or buried_by_dwellers(state, actor):
                continue
            death = confirmed_current_death(state, actor)
            if death is not None:
                source = next((row for row in local_sources if _death_during_dwellers(state, row, death, actor)), None)
                if source is not None:
                    return PcDwellersBurial(actor, placement.zone_id, death, source.instance.id)
    return None


def _death_during_dwellers(state, source, death, actor):
    from towr.domain.pc_npc_distraction_models import _confirmed_death_source
    # Detect death in the journal suffix. For a held mortal cause the actual
    # end of Morr's protection belongs to its later contact witness.
    prefix = state.history[:source.creation_history_index + 1]
    if _confirmed_death_source(prefix, actor) != death:
        return True
    ledger = next((row for row in state.morr_protections if row.target_id == actor), None)
    if ledger is None:
        return False
    return any(record.after_step_count > source.creation_history_index
        and any(row.target_id == actor and not row.dead for row in record.source.morr_protections)
        for record in state.faith_combat_steps)

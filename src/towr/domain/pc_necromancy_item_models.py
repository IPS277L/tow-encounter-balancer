"""Physical GM declarations and active spell instances for PG VIII172–173."""
from dataclasses import dataclass, replace

from towr.domain.corruption_models import ChaosExposureDegree
from towr.domain.faith_creature_source_models import _id
from towr.domain.pc_magic_source_models import NECROMANCY_ITEMS, PcSpellId, pc_spell_definition


VITAE = PcSpellId.INVIGORATING_VITAE
SKULL = PcSpellId.SCREAMING_SKULL
VITAE_RULE_ID = pc_spell_definition(VITAE).rule_id
SKULL_RULE_ID = pc_spell_definition(SKULL).rule_id


@dataclass(frozen=True, slots=True)
class PcBloodVial:
    id: str
    corpse_id: str
    caster_id: str
    donor_species: str
    caster_species: str
    recent_death_confirmation_id: str
    gm_confirmation_id: str
    corruption_degree: ChaosExposureDegree | None = None

    def __post_init__(self):
        for value in (self.id, self.corpse_id, self.caster_id, self.donor_species,
                self.caster_species, self.recent_death_confirmation_id, self.gm_confirmation_id):
            _id(value, 'blood vial source')
        if self.corruption_degree is not None and type(self.corruption_degree) is not ChaosExposureDegree:
            raise TypeError('Vitae Corruption requires a declared degree')


@dataclass(frozen=True, slots=True)
class PcThinkingSkull:
    id: str
    corpse_id: str
    caster_id: str
    thinking_being_confirmation_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.id, self.corpse_id, self.caster_id,
                self.thinking_being_confirmation_id, self.gm_confirmation_id):
            _id(value, 'thinking skull source')


@dataclass(frozen=True, slots=True)
class PcSkullOrder:
    caster_id: str
    skull_id: str
    target_id: str
    round_number: int
    gm_confirmation_id: str

    def __post_init__(self):
        _action_fact(self.caster_id, self.skull_id, self.target_id, self.round_number, self.gm_confirmation_id)


@dataclass(frozen=True, slots=True)
class PcSkullStrike:
    actor_id: str
    skull_id: str
    round_number: int
    gm_confirmation_id: str

    def __post_init__(self):
        _action_fact(self.actor_id, self.skull_id, self.actor_id, self.round_number, self.gm_confirmation_id)


def _action_fact(actor, skull, target, round_number, confirmation):
    for value in (actor, skull, target, confirmation):
        _id(value, 'skull scene action')
    if type(round_number) is not int or round_number < 1:
        raise ValueError('skull scene action requires its actual positive round')


def validate_necromancy_items(scene):
    for rows, kind in ((scene.blood_vials, PcBloodVial), (scene.thinking_skulls, PcThinkingSkull),
            (scene.skull_orders, PcSkullOrder), (scene.skull_strikes, PcSkullStrike)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('necromantic items require their immutable scene declarations')
        for row in rows:
            replace(row)
    items = (*scene.blood_vials, *scene.thinking_skulls)
    corpses = {row.corpse_id for row in scene.necromancy_corpses}
    if len({row.id for row in items}) != len(items) or any(
            row.id in corpses or row.corpse_id not in corpses for row in items):
        raise ValueError('each necromantic item must have a unique ID and a confirmed corpse declaration')
    if len({row.corpse_id for row in scene.thinking_skulls}) != len(scene.thinking_skulls):
        raise ValueError('one thinking skull can come from each corpse')
    skulls = {row.id: row.caster_id for row in scene.thinking_skulls}
    if any(skulls.get(row.skull_id) != row.caster_id for row in scene.skull_orders):
        raise ValueError('skull orders require an item available to that caster')
    if any(row.skull_id not in skulls for row in scene.skull_strikes):
        raise ValueError('skull strike requires a declared physical skull')
    for rows, actor_field in ((scene.skull_orders, 'caster_id'), (scene.skull_strikes, 'actor_id')):
        if len({(getattr(row, actor_field), row.round_number) for row in rows}) != len(rows):
            raise ValueError('one declaration per actor and turn for each skull action')


def validate_necromancy_item_actors(scene, actors, max_rounds):
    if scene is None:
        return
    items = (*scene.blood_vials, *scene.thinking_skulls)
    if any(row.caster_id not in actors or row.id in actors for row in items):
        raise ValueError('necromantic items require their own IDs and actual guaranteed casters')
    if any(row.target_id not in actors or row.target_id == row.caster_id or row.round_number > max_rounds
            for row in scene.skull_orders) or any(row.actor_id not in actors or row.round_number > max_rounds
            for row in scene.skull_strikes):
        raise ValueError('skull actions need actual participants and rounds')


def validate_initial_necromancy_items(scene, spell, caster, item_ids, actor_ids, seen=None):
    """Authenticate previously enchanted physical items against the declared remains."""
    if spell not in NECROMANCY_ITEMS:
        return
    items = () if scene is None else scene.blood_vials if spell is VITAE else scene.thinking_skulls
    corpses = {} if scene is None else {row.corpse_id: row for row in scene.necromancy_corpses}
    living = set(actor_ids)
    if scene is not None and scene.faith_context is not None:
        world = scene.faith_context.world
        if world is not None and world.living_census is not None:
            living.update(row.id for row in world.living_census.individuals)
    available = {row.id for row in items if row.caster_id == caster and row.corpse_id in corpses
        and row.corpse_id not in living and caster in corpses[row.corpse_id].ritual_access_actor_ids}
    if not set(item_ids) <= available:
        raise ValueError('initial necromantic items need declared physical items and confirmed corpse access')
    if seen is not None:
        if seen.intersection(item_ids):
            raise ValueError('initial necromantic items cannot enchant the same object twice')
        seen.update(item_ids)


@dataclass(frozen=True, slots=True)
class PcLiveNecromancyItem:
    instance_id: str
    caster_id: str
    item_id: str
    potency: int


def spent_necromancy_items(state):
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof

    return {proof.item.item_id for proof in state.history if type(proof) is PcVitaeProof
        or type(proof) in (PcSkullAttackProof, PcSkullBreakProof) and proof.destroyed}


def live_necromancy_items(state, spell):
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects, pc_cast_spell_lifetimes
    scene = state.source.battlefield
    if scene is None or not (scene.blood_vials if spell is VITAE else scene.thinking_skulls):
        return ()
    spent = spent_necromancy_items(state)
    definition = pc_spell_definition(spell)
    initial = tuple(PcLiveNecromancyItem(row.instance.id,row.instance.caster_id,effect.target_id,effect.potency)
        for row in state.source.ongoing_spells if row.instance.preflight.definition == definition
        for effect in active_initial_spell_effects(state,row) if effect.target_id not in spent)
    return (*initial, *(PcLiveNecromancyItem(row.instance.id, row.instance.caster_id, effect.target_id, effect.potency)
        for row in pc_cast_spell_lifetimes(state) if row.instance.preflight.definition == definition
        for effect in row.active_effects if effect.target_id not in spent))


def necromancy_item_plan(state, caster, spell, potency, priority, maximum_targets):
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.pc_necromancy_corpse_models import available_necromancy_corpses
    scene = state.source.battlefield
    if scene is None or not (items := scene.blood_vials if spell is VITAE else scene.thinking_skulls):
        return SpellChoice()
    available = {row.corpse_id for row in available_necromancy_corpses(state, caster)}
    unavailable = spent_necromancy_items(state) | {item.item_id for item in live_necromancy_items(state, spell)}
    targets = tuple(row.id for row in items if row.caster_id == caster and row.corpse_id in available
        and row.id not in unavailable)
    if priority is not None:
        targets = tuple(item for item in priority if item in targets)
    limit = 1 if spell is VITAE else potency
    if maximum_targets is not None:
        limit = min(limit, maximum_targets)
    targets = targets[:limit]
    return SpellChoice(spell, targets, .8 * len(targets)) if targets else SpellChoice()

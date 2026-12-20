"""Instant thought speech with its actual spatial origin and audience."""
from dataclasses import dataclass, replace


@dataclass(frozen=True,slots=True)
class PcThrowVoice:
    caster_id: str
    zone: int
    words: str
    apparent_voice: str
    listener_ids: tuple[str,...]
    gm_confirmation_id: str

    def __post_init__(self):
        if type(self.listener_ids) is not tuple or not self.listener_ids:
            raise ValueError('Throw Voice requires an immutable declared audience')
        if any(type(value) is not str or not value.strip() for value in (
                self.caster_id,self.words,self.apparent_voice,self.gm_confirmation_id,*self.listener_ids)):
            raise ValueError('Throw Voice requires actual words, voice and actors')
        if type(self.zone) is not int or len(set(self.listener_ids)) != len(self.listener_ids):
            raise ValueError('Throw Voice requires an exact ground Zone and distinct listeners')


def validate_throw_voices(scene,maximum_zone):
    rows = scene.throw_voices
    if type(rows) is not tuple or any(type(row) is not PcThrowVoice for row in rows):
        raise TypeError('Throw Voice requires immutable typed declarations')
    for row in rows:
        replace(row)
        if not -3 <= row.zone <= maximum_zone:
            raise ValueError('Throw Voice requires an existing ground Zone')
    if len({row.caster_id for row in rows}) != len(rows):
        raise ValueError('one declared voice per caster')


def validate_throw_voice_actors(scene,actor_ids):
    if scene is not None:
        actors = set(actor_ids)
        if any(not {row.caster_id,*row.listener_ids} <= actors for row in scene.throw_voices):
            raise ValueError('Throw Voice requires actual caster and listeners')


def throw_voice_plan(state,caster,targets,potency):
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.pc_magic_source_models import PcSpellId
    scene = state.source.battlefield
    fact = None if scene is None else next((row for row in scene.throw_voices if row.caster_id == caster),None)
    if fact is None:
        return SpellChoice()
    zone = ground_zone_id(state,fact.zone)
    if targets is not None and zone not in targets:
        return SpellChoice()
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(caster).zone_id
    if _zone_distance(spatial.graph,origin,zone) > 1+potency:
        return SpellChoice()
    return SpellChoice(PcSpellId.THROW_VOICE,(zone,),.75)


@dataclass(frozen=True,slots=True)
class PcThrowVoiceDelivery:
    fact: PcThrowVoice
    source_zone_id: str
    heard_by: tuple[str,...]


def throw_voice_delivery(state,task):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_hold_line_models import hearing_from_zone
    caster = state.magic_pending.caster_id
    fact = next(row for row in state.source.battlefield.throw_voices if row.caster_id == caster)
    zone = ground_zone_id(state,fact.zone)
    if zone != task.target_id:
        raise ValueError('Throw Voice has lost its committed Zone')
    active = set(pc_active_actor_ids(state))
    return PcThrowVoiceDelivery(fact,zone,tuple(actor for actor in fact.listener_ids if actor in active
        and hearing_from_zone(state,zone,actor)))

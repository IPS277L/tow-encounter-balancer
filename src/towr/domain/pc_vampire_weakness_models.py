"""Vampire weaknesses and Night's Dark Master, GM1.1 VII170."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.test_models import Skill

LAHMIA_HAZARD_RULE_PREFIX='RULE-NPC-MAGIC:lahmia-weakness:'


class VampireWeaknessKind(str, Enum):
    SUNLIGHT='sunlight'
    FIRE='fire'
    SILVER='silver'
    BLESSED_WEAPON='blessed_weapon'
    GARLIC='garlic'


def _identity(*values):
    if any(type(value) is not str or not value.strip() for value in values):
        raise ValueError('Vampire weakness needs its actual source and GM confirmation')


def _round(value):
    if type(value) is not int or value < 1:
        raise ValueError('Vampire weakness needs its actual positive round')


@dataclass(frozen=True, slots=True)
class VampireSunlight:
    caster_id: str
    gm_confirmation_id: str
    zones: tuple[int, ...]
    rounds: tuple[int, ...]

    def __post_init__(self):
        _identity(self.caster_id,self.gm_confirmation_id)
        if (type(self.zones) is not tuple or not self.zones or any(type(zone) is not int for zone in self.zones)
                or len(set(self.zones))!=len(self.zones)):
            raise ValueError('Vampire sunlight needs distinct actual exposed Zones')
        if (type(self.rounds) is not tuple or not self.rounds or len(set(self.rounds))!=len(self.rounds)):
            raise ValueError('Vampire sunlight needs distinct actual exposed rounds')
        for value in self.rounds:
            _round(value)


@dataclass(frozen=True, slots=True)
class VampireWeaknessExposure:
    caster_id: str
    gm_confirmation_id: str
    kind: VampireWeaknessKind
    round_number: int
    source_id: str

    def __post_init__(self):
        _identity(self.caster_id,self.gm_confirmation_id,self.source_id)
        _round(self.round_number)
        if type(self.kind) is not VampireWeaknessKind or self.kind is VampireWeaknessKind.SUNLIGHT:
            raise ValueError('Vampire weakness needs its actual non-sunlight exposure; sunlight uses Zones')


@dataclass(frozen=True, slots=True)
class VampireDarkMasterChoice:
    caster_id: str
    round_number: int
    kind: VampireWeaknessKind
    gm_confirmation_id: str

    def __post_init__(self):
        _identity(self.caster_id,self.gm_confirmation_id)
        _round(self.round_number)
        if type(self.kind) is not VampireWeaknessKind:
            raise TypeError("Night's Dark Master requires an actual Curse of Lahmia weakness")


def validate_vampire_scene(source):
    scene=source.battlefield
    if scene is None:
        return
    from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_vampire_models import vampire_source
    actors={row.state.actor_id for row in source.npc_sources if vampire_source(npc_support_source(row.definition))}
    groups=((scene.vampire_sunlight,VampireSunlight), (scene.vampire_weaknesses,VampireWeaknessExposure),
        (scene.vampire_dark_master_choices,VampireDarkMasterChoice))
    for rows,kind in groups:
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('Vampire scene retains its exact immutable GM declarations')
        for row in rows:
            replace(row)
            if row.caster_id not in actors:
                raise ValueError('Vampire weakness requires its actual intrinsic Vampire source')
    limit=_INITIAL_ZONE_OFFSETS[scene.initial_range]+3
    sunlight_keys=[]
    for row in scene.vampire_sunlight:
        if any(not -3<=zone<=limit for zone in row.zones) or any(value>source.max_rounds for value in row.rounds):
            raise ValueError('Vampire sunlight needs actual Zones and rounds')
        sunlight_keys.extend((row.caster_id,zone,value) for zone in row.zones for value in row.rounds)
    if len(set(sunlight_keys))!=len(sunlight_keys):
        raise ValueError('one Vampire sunlight source per Zone and round')
    for rows in (scene.vampire_weaknesses,scene.vampire_dark_master_choices):
        if any(row.round_number>source.max_rounds for row in rows):
            raise ValueError('Vampire weakness requires an actual battle round')
    for keys in ([(row.caster_id,row.round_number,row.kind,row.source_id) for row in scene.vampire_weaknesses],
            [(row.caster_id,row.round_number) for row in scene.vampire_dark_master_choices]):
        if len(set(keys))!=len(keys):
            raise ValueError('one exact Vampire weakness event or Dark Master choice per source')


def dark_master_choice(state,actor,round_number=None):
    scene=state.source.battlefield
    if scene is None:
        return None
    if round_number is None:
        round_number=state.round_state.round_number
    return next((row for row in scene.vampire_dark_master_choices if row.caster_id==actor
        and row.round_number==round_number),None)


def protected_vampire_weaknesses(state,actor):
    from towr.domain.pc_formal_buff_models import active_formal_sources
    protected=set()
    for lifetime,_ in active_formal_sources(state,PcSpellId.NIGHTS_DARK_MASTER,actor):
        choice=dark_master_choice(state,actor,lifetime.origin.creation_round)
        if choice is not None:
            protected.add(choice.kind)
    return frozenset(protected)


def _sunlight(state,actor):
    if state.battlefield is None:
        return False
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    zone=state.battlefield.spatial.placement_for(actor).zone_id
    round_number=state.round_state.round_number
    return any(row.caster_id==actor and round_number in row.rounds
        and zone in tuple(ground_zone_id(state,value) for value in row.zones)
        for row in state.source.battlefield.vampire_sunlight)


def _fire_rating(state,actor,conditions):
    from towr.domain.pc_platter_models import platter_fire_rating
    from towr.domain.pc_fire_spell_models import exposed_fire_rating
    rating=platter_fire_rating(state,actor,conditions)
    return exposed_fire_rating(state,actor,conditions) if rating is None else rating


def _confirmed_weaknesses(state,actor):
    scene=state.source.battlefield
    return () if scene is None else tuple(row for row in scene.vampire_weaknesses
        if row.caster_id==actor and row.round_number==state.round_state.round_number)


def npc_nights_dark_master_plan(state,caster,potency,target_priority,*,recast=False):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_models import SpellChoice
    choice=dark_master_choice(state,caster)
    if (choice is None or potency<1 or target_priority is not None and caster not in target_priority
            or choice.kind in protected_vampire_weaknesses(state,caster) and not recast):
        return SpellChoice()
    threatened=(choice.kind is VampireWeaknessKind.SUNLIGHT and _sunlight(state,caster)
        or choice.kind is VampireWeaknessKind.FIRE and _fire_rating(state,caster,pc_actor_injury(state,caster).conditions)>0
        or any(row.kind is choice.kind for row in _confirmed_weaknesses(state,caster)))
    return SpellChoice(PcSpellId.NIGHTS_DARK_MASTER,(caster,),3. if threatened else .6)


def expected_vampire_weakness(state):
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,_hazard_request
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_vampire_models import actor_vampire,expected_vampire_feeding
    from towr.domain.injury_models import injury_is_defeated
    turn=state.round_state.active_turn
    if turn is None or not actor_vampire(state,turn.actor_id):
        return None
    actor=turn.actor_id
    if (getattr(state,'casting_window',None) is not None or not _end_phase_ready(state)
            or expected_vampire_feeding(state) is not None):
        return None
    injury=pc_actor_injury(state,actor)
    if injury_is_defeated(injury):
        return None
    protections=protected_vampire_weaknesses(state,actor)
    explicit=_confirmed_weaknesses(state,actor)
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    events={proof.request.event_id for row in state.history if type(proof:=pc_melee_proof_event(row)) is PcWeaponHazardProof}
    prefix=f'{state.source.id}:r{state.round_state.round_number}:{actor}:lahmia:'
    # Sunlight and existing burning use one physical fire exposure on that turn;
    # other confirmed contacts retain their own separate source identity.
    sunlight=VampireWeaknessKind.SUNLIGHT not in protections and _sunlight(state,actor)
    fire_rating=0 if VampireWeaknessKind.FIRE in protections else max(_fire_rating(state,actor,injury.conditions),
        2 if any(row.kind is VampireWeaknessKind.FIRE for row in explicit) else 0)
    rating=max(2 if sunlight else 0,fire_rating)
    if rating and prefix+'thermal' not in events:
        kind=VampireWeaknessKind.SUNLIGHT if sunlight else VampireWeaknessKind.FIRE
        return _hazard_request(state,actor,prefix+'thermal',rating,LAHMIA_HAZARD_RULE_PREFIX+kind.value,
            skill=Skill.WILLPOWER,failure_conditions=(Condition.ABLAZE,) if sunlight or any(row.kind is kind for row in explicit) else ())
    for row in explicit:
        if row.kind is VampireWeaknessKind.FIRE or row.kind in protections:
            continue
        event=prefix+row.kind.value+':'+row.source_id
        if event not in events:
            return _hazard_request(state,actor,event,2,LAHMIA_HAZARD_RULE_PREFIX+row.kind.value,skill=Skill.WILLPOWER)
    return None


def vampire_fire_protected(state,actor):
    from towr.domain.pc_vampire_models import actor_vampire
    return actor_vampire(state,actor) and VampireWeaknessKind.FIRE in protected_vampire_weaknesses(state,actor)


def vampire_fire_hazard_skill(state,task):
    from towr.domain.pc_fire_spell_models import MUNDANE_FIRE_HAZARD_RULE_ID
    from towr.domain.pc_vampire_models import actor_vampire
    if task.hazard_rule_id==MUNDANE_FIRE_HAZARD_RULE_ID and actor_vampire(state,task.target_id):
        return Skill.WILLPOWER
    return task.spell_hazard.avoidance_skill

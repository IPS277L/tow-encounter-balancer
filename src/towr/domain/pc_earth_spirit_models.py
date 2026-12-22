"""Ground placement and admitted commands for the formal Earth Spirit."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, ConditionApplicationResult
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.domain.skill_improvise_models import (
    SkillImproviseActionExecutionRequest, SkillImproviseActionExecutionResult, SkillImproviseApproach,
)
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.bilocation_impact_models import BilocationImpactTarget
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline


EARTH_SPIRIT = PcSpellId.SUMMON_EARTH_SPIRIT
EARTH_SPIRIT_RULE_ID = 'RULE-SPELL-003:summon-earth-spirit'
EARTH_SPIRIT_COMMAND = CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.SKILL,improvise_approach_id=EARTH_SPIRIT_RULE_ID)


class EarthSpiritOrderKind(str, Enum):
    DIFFICULT_TERRAIN = 'difficult_terrain'
    COVER = 'cover'
    HAZARD = 'hazard'
    MOVE = 'move'
    KNOCK_PRONE = 'knock_prone'
    DESTROY_OBJECT = 'destroy_object'

    @property
    def requires_test(self):
        return self in (self.MOVE,self.KNOCK_PRONE,self.DESTROY_OBJECT)


@dataclass(frozen=True, slots=True)
class PcEarthSpiritOrder:
    actor_id: str
    round_number: int
    kind: EarthSpiritOrderKind
    gm_confirmation_id: str
    destination_zone: int | None = None
    rebellion_zone: int | None = None
    target_id: str | None = None
    hazard_triggers: tuple[PettyHazardTrigger, ...] = ()
    profile_defeat_disposition: NpcDefeatDisposition | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.gm_confirmation_id)):
            raise TypeError('Earth Spirit order needs an actual caster and GM confirmation')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Earth Spirit order requires a positive round')
        if type(self.kind) is not EarthSpiritOrderKind:
            raise TypeError('Earth Spirit needs its exact command')
        for value, required in ((self.destination_zone,self.kind is EarthSpiritOrderKind.MOVE),
                (self.rebellion_zone,self.kind.requires_test)):
            if (value is not None) != required or value is not None and type(value) is not int:
                raise ValueError('Earth Spirit movement and rebellion require exact Zone indices')
        targeted = self.kind in (EarthSpiritOrderKind.KNOCK_PRONE,EarthSpiritOrderKind.DESTROY_OBJECT)
        if (self.target_id is not None) != targeted or self.target_id is not None and (
                type(self.target_id) is not str or not self.target_id.strip()):
            raise ValueError('additional Earth Spirit command requires its actual target')
        if type(self.hazard_triggers) is not tuple:
            raise TypeError('Earth Spirit Hazard triggers must be immutable')
        if self.kind is EarthSpiritOrderKind.HAZARD:
            if not self.hazard_triggers:
                raise ValueError('Earth Spirit Hazard needs a declared exposure')
            self.hazard(1)
        elif self.hazard_triggers or self.profile_defeat_disposition is not None:
            raise ValueError('only an Earth Spirit Hazard can declare exposure or Hazard defeat')

    def hazard(self,potency):
        return PettyHazard(Skill.ATHLETICS,potency,True,triggers=self.hazard_triggers,
            profile_defeat_disposition=self.profile_defeat_disposition)


def _scene_objects(scene):
    objects = {}
    for row in (*scene.smash_objects,*scene.rust_objects,*scene.combustible_objects):
        if row.zone is not None:
            objects.setdefault(row.id,set()).add(row.zone)
    return objects


def validate_earth_spirit_orders(scene, maximum_zone):
    orders = scene.earth_spirit_orders
    if type(orders) is not tuple or any(type(row) is not PcEarthSpiritOrder for row in orders):
        raise TypeError('Earth Spirit orders require exact immutable scene facts')
    objects = _scene_objects(scene)
    for row in orders:
        replace(row)
        if any(zone is not None and not -3 <= zone <= maximum_zone
                for zone in (row.destination_zone,row.rebellion_zone)):
            raise ValueError('Earth Spirit orders must use actual ground Zones')
        if row.kind is EarthSpiritOrderKind.DESTROY_OBJECT and len(objects.get(row.target_id,())) != 1:
            raise ValueError('Earth Spirit object command must name an unambiguous declared stationary object')
    if len({(row.actor_id,row.round_number) for row in orders}) != len(orders):
        raise ValueError('scene permits one declared Earth Spirit order per caster and round')


def validate_earth_spirit_actors(scene, actors, max_rounds):
    if scene is None:
        return
    if any(row.actor_id not in actors or row.kind is EarthSpiritOrderKind.KNOCK_PRONE and row.target_id not in actors
            for row in scene.earth_spirit_orders):
        raise ValueError('Earth Spirit orders require actual scene actors')
    if any(row.round_number > max_rounds for row in scene.earth_spirit_orders):
        raise ValueError('Earth Spirit order must be within the declared combat window')


def validate_earth_spirit_profiles(scenario):
    scene = scenario.battlefield
    if scene is None or not scene.earth_spirit_orders:
        return
    from towr.domain.pc_magic_source_models import wizard_knows_spell
    initial_casters = {row.instance.caster_id for row in scenario.ongoing_spells if row.spell_id is EARTH_SPIRIT}
    casters = {row.actor_id:row.pc for row in scenario.party
        if row.actor_id in initial_casters or wizard_knows_spell(row.wizard,EARTH_SPIRIT)}
    for row in scenario.npc_sources:
        components = row.definition.generated_components
        if components is not None and (row.state.actor_id in initial_casters
                or wizard_knows_spell(components.wizard,EARTH_SPIRIT)):
            casters[row.state.actor_id] = components
    for row in scene.earth_spirit_orders:
        if row.kind.requires_test and row.actor_id in casters:
            _ = casters[row.actor_id].leadership_profile
    if has_earth_spirit_hazard(scene):
        for row in scenario.npc_sources:
            components = row.definition.generated_components
            if not any(profile.skill is Skill.ATHLETICS for profile in row.definition.protection) and (
                    components is None or components.athletics is None):
                raise ValueError('Earth Spirit Hazard requires the actual NPC Athletics profile')


def has_earth_spirit_hazard(scene):
    return any(row.kind is EarthSpiritOrderKind.HAZARD for row in scene.earth_spirit_orders)


def earth_spirit_hazard_exposure(state,spirit,actor,event,exposed,*,body=None):
    from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
    from towr.domain.pc_magic_models import PcPettyHazardExposure, spell_effect_potency
    from towr.domain.pc_platter_models import platter_prevents_body_harm
    from towr.domain.pc_gullet_models import gullet_external_target
    if not gullet_external_target(state,actor,body=body) or platter_prevents_body_harm(state,spirit.caster_id,actor,body=body):
        return None
    subject = actor if body is None else body.body_id
    identifier = f'{spirit.instance_id}:hazard:{spirit.zone_since}:{event}:{len(subject)}:{subject}'
    if identifier in exposed:
        return None
    rating = spell_effect_potency(state,actor,pc_spell_definition(EARTH_SPIRIT),spirit.potency)
    if not rating:
        return None
    hazard = spirit.order.hazard(rating)
    task = PcMagicTask(identifier,PcMagicTaskKind.SPELL_HAZARD,actor,spell_hazard=hazard,
        hazard_cast_id=spirit.cast_id,hazard_rule_id=EARTH_SPIRIT_RULE_ID,
        hazard_defeat_disposition=hazard.profile_defeat_disposition,bilocation_target=body)
    return PcPettyHazardExposure(spirit.cast_id,spirit.caster_id,task)


@dataclass(frozen=True, slots=True)
class PcEarthSpirit:
    instance_id: str
    caster_id: str
    zone_id: str
    potency: int
    cast_id: str
    order: PcEarthSpiritOrder | None = None
    zone_since: int = 0
    appearance_subjects: tuple[str | BilocationImpactTarget, ...] = ()


@dataclass(frozen=True, slots=True)
class PcEarthSpiritOrderProof:
    order: PcEarthSpiritOrder
    previous: PcEarthSpirit
    zone_id: str
    execution: SkillImproviseActionExecutionResult | None = None
    condition: ConditionApplicationResult | None = None
    destroyed_object_id: str | None = None
    appearance_subjects: tuple[str | BilocationImpactTarget, ...] = ()
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def id(self):
        return f'{self.previous.instance_id}:command:{self.order.round_number}'

    @property
    def actor_id(self):
        return self.order.actor_id


def live_earth_spirits(state):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_sources, pc_cast_spell_lifetimes

    active = {row.instance.id:PcEarthSpirit(row.instance.id,row.instance.caster_id,effect.target_id,
            effect.potency,row.instance.preflight.source.resolution_id,zone_since=row.creation_history_index)
        for row in active_initial_spell_sources(state,EARTH_SPIRIT) for effect in row.instance.execution.follow_ups}
    casts = {cast.ongoing_origin.instance.id:cast for cast in completed_casting_proofs(state.history)
        if cast.spell_id is EARTH_SPIRIT and cast.ongoing_origin is not None}
    if casts:
        active.update((row.instance.id,PcEarthSpirit(row.instance.id,row.instance.caster_id,effect.target_id,
            effect.potency,casts[row.instance.id].source_id,zone_since=row.creation_history_index))
            for row in pc_cast_spell_lifetimes(state) if row.instance.id in casts for effect in row.active_effects)
    if not active:
        return ()
    for index, proof in enumerate(state.history):
        if type(proof) is not PcEarthSpiritOrderProof or proof.previous.instance_id not in active:
            continue
        spirit = active[proof.previous.instance_id]
        mode = spirit.order if proof.order.kind.requires_test else proof.order
        if spirit.zone_id != proof.zone_id or mode != spirit.order:
            active[spirit.instance_id] = replace(spirit,zone_id=proof.zone_id,order=mode,zone_since=index,
                appearance_subjects=proof.appearance_subjects)
    return tuple(active.values())


def destroyed_earth_spirit_objects(state):
    scene = state.source.battlefield
    if scene is None or not scene.earth_spirit_orders:
        return set()
    return {row.destroyed_object_id for row in state.history
        if type(row) is PcEarthSpiritOrderProof and row.destroyed_object_id is not None}


def selected_earth_spirit_order(state, *, paid):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.earth_spirit_orders or turn is None or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import pc_broken_must_leave_zone, pc_broken_turn_blocked
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_justice_models import pc_justice_empty_turn

    actor = turn.actor_id
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state,actor):
        return None
    order = next((row for row in scene.earth_spirit_orders if row.actor_id == actor
        and row.round_number == state.round_state.round_number and row.kind.requires_test is paid),None)
    if order is None or any(type(row) is PcEarthSpiritOrderProof and row.order == order for row in state.history):
        return None
    if actor not in pc_active_actor_ids(state):
        return None
    conditions = pc_actor_injury(state,actor).conditions
    if (conditions.has(Condition.DEFENCELESS) or pc_justice_empty_turn(state)
            or conditions.has(Condition.BROKEN) and (
                pc_broken_must_leave_zone(state,actor) or pc_broken_turn_blocked(state))
            or not state.live_party or not state.live_enemies):
        return None
    if turn.action_slots and paid and (turn.action_slots[-1].declaration != EARTH_SPIRIT_COMMAND
            or turn.action_slots[-1].closed):
        return None
    spirit = next((row for row in reversed(live_earth_spirits(state)) if row.caster_id == actor),None)
    if spirit is None:
        return None
    graph = state.battlefield.spatial.graph
    if order.kind is EarthSpiritOrderKind.MOVE and not graph.are_adjacent(
            spirit.zone_id,ground_zone_id(state,order.destination_zone)):
        return None
    from towr.domain.pc_platter_models import platter_prevents_violence
    if order.kind is EarthSpiritOrderKind.KNOCK_PRONE:
        if platter_prevents_violence(state,actor,order.target_id):
            return None
        if order.target_id not in pc_active_actor_ids(state) or not any(
                row.entity_id == order.target_id for row in state.battlefield.spatial.placements_in(spirit.zone_id)):
            return None
    if order.kind is EarthSpiritOrderKind.DESTROY_OBJECT:
        from towr.domain.pc_rust_models import RustDamage, rust_damage
        from towr.domain.pc_smash_models import blocked_scene_objects
        object_zone, = _scene_objects(scene)[order.target_id]
        zone = ground_zone_id(state,object_zone)
        if (zone != spirit.zone_id or order.target_id in blocked_scene_objects(state)
                or rust_damage(state).get(order.target_id) is RustDamage.DESTROYED):
            return None
    return order,spirit


def expected_free_earth_spirit_order(state):
    selected = selected_earth_spirit_order(state,paid=False)
    if selected is None:
        return None
    order, spirit = selected
    subjects = _appearance_subjects(state,order,spirit.zone_id)
    return PcEarthSpiritOrderProof(order,spirit,spirit.zone_id,appearance_subjects=subjects)


def _appearance_subjects(state,mode,zone):
    if mode is None or PettyHazardTrigger.APPEARANCE not in mode.hazard_triggers:
        return ()
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import bilocation_body_targets, parked_bilocation_bodies
    from towr.domain.pc_water_movement_models import water_physical_subjects
    live = set(pc_active_actor_ids(state))
    copies = {}
    for owner, _, _ in parked_bilocation_bodies(state):
        if owner in live:
            copies.update(bilocation_body_targets(state,owner))
    subjects = []
    for row in state.battlefield.spatial.placements_in(zone):
        if row.entity_id in live:
            subjects.extend(copies.get(subject,subject)
                for subject in water_physical_subjects(state,row.entity_id) if subject in live)
        elif row.entity_id in copies:
            subjects.append(copies[row.entity_id])
    from towr.domain.pc_trained_pet_models import physically_present_pets,pet_zone
    subjects.extend(row.actor_id for row in physically_present_pets(state) if pet_zone(state,row)==zone)
    return tuple(dict.fromkeys(subjects))


def build_earth_spirit_leadership(state, order):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test

    actor = order.actor_id
    identifier = pc_melee_action_id(state,actor)+':earth-spirit'
    test = _social_test(state,actor,identifier+':leadership',Skill.LEADERSHIP,None,
        sight_required=False,assisted=True)
    return SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,
        pc_actor_injury(state,actor).conditions,len(state.round_state.active_turn.action_slots),
        SkillImproviseApproach(EARTH_SPIRIT_RULE_ID,Skill.LEADERSHIP),test)


def completed_earth_spirit_order(state, order, spirit, execution, decline, glorious):
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id

    zone = spirit.zone_id
    condition = destroyed_object_id = None
    if not execution.test_result.succeeded:
        zone = ground_zone_id(state,order.rebellion_zone)
    elif order.kind is EarthSpiritOrderKind.MOVE:
        zone = ground_zone_id(state,order.destination_zone)
    elif order.kind is EarthSpiritOrderKind.KNOCK_PRONE:
        from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
        from towr.domain.pc_magic_models import magic_condition_request, spell_effect_potency
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.rules.condition_effect_resolution import resolve_condition_application
        if spell_effect_potency(state,order.target_id,pc_spell_definition(EARTH_SPIRIT),spirit.potency):
            task = PcMagicTask(execution.request_id+':prone',PcMagicTaskKind.SPELL_CONDITION,order.target_id,
                spell_condition=Condition.PRONE,spell_condition_rule_id=EARTH_SPIRIT_RULE_ID)
            condition = resolve_condition_application(magic_condition_request(state,task,
                pc_actor_injury(state,order.target_id).conditions))
    elif order.kind is EarthSpiritOrderKind.DESTROY_OBJECT:
        destroyed_object_id = order.target_id
    subjects = _appearance_subjects(state,spirit.order,zone) if zone != spirit.zone_id else ()
    return PcEarthSpiritOrderProof(order,spirit,zone,execution,condition,destroyed_object_id,subjects,decline,glorious)


def project_earth_spirit_order(state,proof):
    from towr.domain._pc_projection_common import _same
    if proof.execution is None:
        _same(proof,expected_free_earth_spirit_order(state),'Earth Spirit changed its actual free order')
        return {}
    selected = selected_earth_spirit_order(state,paid=True)
    if selected is None:
        raise ValueError('Earth Spirit needs its actual unused Leadership order')
    order, spirit = selected
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise

    request = build_earth_spirit_leadership(state,order)
    slot = prepare_skill_improvise(request)
    roll = proof.execution.test_result
    updates = {}
    effective = project_distract_test(state,updates,order.actor_id,Skill.LEADERSHIP,
        request.test,roll,proof.decline,proof.glorious,action=CombatActionKind.IMPROVISE)
    execution = complete_skill_improvise(replace(request,test=effective),roll,slot)
    view = MorrPhysicalView(state,updates)
    canonical = completed_earth_spirit_order(view,order,spirit,execution,proof.decline,proof.glorious)
    _same(proof,canonical,'Earth Spirit changed its Test, order, movement or effect')
    if canonical.condition is not None and not canonical.condition.blocked:
        target = order.target_id
        _put_injury(state,updates,target,replace(pc_actor_injury(view,target),conditions=canonical.condition.state))
    updates['round_state'] = execution.round_state
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
    return updates


def earth_spirit_plan(state, actor, targets, maximum_targets, *, recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_battlefield_models import _zone_distance, battlefield_is_midair
    from towr.domain.pc_magic_models import SpellChoice

    battlefield = state.battlefield
    if battlefield is None or maximum_targets == 0:
        return SpellChoice()
    # The automatic tactic keeps an existing summon. The rule itself does not
    # set a maximum count for separately cast instances.
    if not recast and any(row.caster_id == actor for row in live_earth_spirits(state)):
        return SpellChoice()
    spatial = battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    friends = set(pc_active_actor_ids(state,pc_actor_side(state,actor)))
    enemies = set(pc_active_actor_ids(state)) - friends
    order = min((row for row in state.source.battlefield.earth_spirit_orders if row.actor_id == actor
        and row.round_number >= state.round_state.round_number),key=lambda row:row.round_number,default=None)
    preferred = friends if order is not None and order.kind is EarthSpiritOrderKind.COVER else enemies
    candidates = []
    for zone in spatial.graph.zone_ids:
        if targets is not None and zone not in targets or battlefield_is_midair(battlefield,zone,zone=True):
            continue
        distance = _zone_distance(spatial.graph,origin,zone)
        if distance <= 2:
            occupants = {row.entity_id for row in spatial.placements_in(zone)}
            candidates.append((zone,.24 + .43*len(occupants & preferred) - .02*distance))
    if not candidates:
        return SpellChoice()
    zone, value = max(candidates,key=lambda row:row[1])
    return SpellChoice(EARTH_SPIRIT,(zone,),value)

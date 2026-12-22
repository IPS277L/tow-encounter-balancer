"""The Necromancer's zonal Dwellers Below (GM1.1 VII133)."""
from dataclasses import dataclass, replace

from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_improvised_spell_models import PettyHazardTrigger, PettyHazard
from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition


DWELLERS = PcSpellId.NPC_THE_DWELLERS_BELOW


@dataclass(frozen=True, slots=True)
class NpcDwellersHazard:
    caster_id: str
    gm_confirmation_id: str
    triggers: tuple[PettyHazardTrigger, ...]
    profile_defeat_disposition: NpcDefeatDisposition

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.caster_id,self.gm_confirmation_id)):
            raise ValueError('NPC Dwellers Hazard needs its actual caster and GM confirmation')
        if (type(self.triggers) is not tuple or not self.triggers or any(type(row) is not PettyHazardTrigger for row in self.triggers)
                or len(set(self.triggers))!=len(self.triggers)):
            raise ValueError('NPC Dwellers Hazard needs its distinct actual exposure triggers')
        if type(self.profile_defeat_disposition) is not NpcDefeatDisposition or self.profile_defeat_disposition not in (
                NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            raise ValueError('NPC Dwellers Hazard requires its actually declared profile defeat disposition')


def validate_npc_dwellers_hazards(scene,actor_ids=None,source=None):
    if scene is None:
        return
    rows=scene.npc_dwellers_hazards
    if type(rows) is not tuple or any(type(row) is not NpcDwellersHazard for row in rows):
        raise TypeError('NPC Dwellers retains its exact immutable Hazard source')
    if len({row.caster_id for row in rows})!=len(rows):
        raise ValueError('NPC Dwellers requires one Hazard specification per actual caster')
    for row in rows:
        replace(row)
        if actor_ids is not None and row.caster_id not in actor_ids:
            raise ValueError('NPC Dwellers requires its actual source actor')
        if source is not None:
            from towr.domain.pc_magic_actor_models import source_actor_wizard
            from towr.domain.pc_magic_source_models import wizard_knows_spell
            if not wizard_knows_spell(source_actor_wizard(source,row.caster_id),DWELLERS):
                raise ValueError('NPC Dwellers requires its actual known intrinsic spell')
    if rows and source is not None:
        from towr.domain.test_models import Skill
        from towr.domain.pc_book_npc_test_sources import book_distract_profile,book_prayer_endurance_profile
        from towr.domain.pc_faith_admission_models import _sources,_require_test
        context=scene.faith_context
        for body in _sources(source,context):
            if body.npc is None and body.pc is None:
                if (any(row.skill in (Skill.ATHLETICS,Skill.ENDURANCE) for row in body.definition.protection)
                        or book_distract_profile(body.definition,Skill.ATHLETICS) is not None
                        or book_prayer_endurance_profile(body.definition) is not None):
                    continue
                raise ValueError('NPC Dwellers requires actual Athletics or Endurance for '+body.label)
            for skill in (Skill.ATHLETICS,Skill.ENDURANCE):
                try:
                    _require_test(body,skill,'NPC Dwellers Hazard')
                    break
                except ValueError:
                    continue
            else:
                raise ValueError('NPC Dwellers requires actual Athletics or Endurance for '+body.label)


def npc_dwellers_spec(state,caster):
    scene=state.source.battlefield
    return None if scene is None else next((row for row in scene.npc_dwellers_hazards if row.caster_id==caster),None)


def npc_dwellers_lifetimes(state):
    if state.source.battlefield is None or not state.source.battlefield.npc_dwellers_hazards:
        return ()
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    return tuple(row for row in pc_cast_spell_lifetimes(state) if row.active
        and row.instance.preflight.definition.rule_id==pc_spell_definition(DWELLERS).rule_id)


def npc_dwellers_in_zone(state,zone):
    return tuple(row for row in npc_dwellers_lifetimes(state) if row.instance.preflight.selected_target_id==zone)


def npc_dwellers_plan(state,caster,potency,target_priority,*,zone_id=None,recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_side
    from towr.domain.pc_battlefield_models import _zone_distance,battlefield_is_midair
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.pc_platter_models import platter_prevents_violence
    if state.battlefield is None or npc_dwellers_spec(state,caster) is None:
        return SpellChoice()
    spatial=state.battlefield.spatial
    origin=spatial.placement_for(caster).zone_id
    side=pc_actor_side(state,caster)
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    owners=bilocation_body_owners(state)
    roster=set(pc_active_actor_ids(state))
    zones=(zone_id,) if zone_id is not None else spatial.graph.zone_ids if target_priority is None else target_priority
    best=SpellChoice()
    for zone in zones:
        if (not spatial.graph.contains(zone) or battlefield_is_midair(state.battlefield,zone,zone=True)
                or _zone_distance(spatial.graph,origin,zone)>2):
            continue
        if not recast and any(row.instance.caster_id==caster for row in npc_dwellers_in_zone(state,zone)):
            continue
        value=0.
        for placement in spatial.placements:
            target=owners.get(placement.entity_id,placement.entity_id)
            from towr.domain.pc_gullet_models import gullet_area_target_allowed
            if (placement.zone_id!=zone or target not in roster
                    or not gullet_area_target_allowed(state,caster,placement.entity_id)
                    or platter_prevents_violence(state,caster,placement.entity_id)):
                continue
            value+=min(3,potency)*.55*(1 if pc_actor_side(state,target) is not side else -1)
        if value>best.value or best.spell is None and (zone_id is not None or target_priority is not None):
            best=SpellChoice(DWELLERS,(zone,),value,zone_id=zone)
    return best


def _expose(state,lifetime,actor,event,exposed,body=None):
    from towr.domain.pc_magic_models import PcPettyHazardExposure,spell_effect_potency
    from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
    from towr.domain.pc_spatial_miscast_models import miscast_hazard_skill
    from towr.domain.pc_platter_models import platter_prevents_body_harm
    from towr.domain.pc_bilocation_combat import bilocation_body_view,frozen_bilocation_body_present
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    caster=lifetime.instance.caster_id
    from towr.domain.pc_gullet_models import gullet_external_target
    if (not gullet_external_target(state,actor,body=body) or body is not None and not frozen_bilocation_body_present(state,body)
            or platter_prevents_body_harm(state,caster,actor,body=body)):
        return None
    view=state if body is None else bilocation_body_view(state,body)
    if injury_is_defeated(pc_actor_injury(view,actor)):
        return None
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    cast,=completed_casting_proofs((state.history[lifetime.creation_history_index],))
    cast_id=cast.source_id
    subject=actor if body is None else body.body_id
    identifier=f'{cast_id}:dwellers:{event}:{len(subject)}:{subject}'
    if identifier in exposed:
        return None
    definition=lifetime.instance.preflight.definition
    rating=spell_effect_potency(view,actor,definition,lifetime.instance.preflight.source.base_potency)
    if not rating:
        return None
    spec=npc_dwellers_spec(state,caster)
    skill=miscast_hazard_skill(view,actor,identifier+':avoidance',rating)
    hazard=PettyHazard(skill,rating,True,(),spec.triggers,spec.profile_defeat_disposition)
    task=PcMagicTask(identifier,PcMagicTaskKind.SPELL_HAZARD,actor,spell_hazard=hazard,
        hazard_cast_id=cast_id,hazard_defeat_disposition=spec.profile_defeat_disposition,
        bilocation_target=body,hazard_rule_id=definition.rule_id)
    return PcPettyHazardExposure(cast_id,caster,task)


def _dwellers_subjects(state,anchor,body):
    from towr.domain.pc_water_movement_models import water_physical_subjects
    if body is not None and body.body_id!=anchor:
        return ((anchor,body),)
    return tuple((actor,body if actor==anchor else None) for actor in water_physical_subjects(state,anchor))


def expected_npc_dwellers_exposure(state,exposed):
    """Use actual cast lifetime, zone geometry, movement paths and own turn clock."""
    lifetimes=npc_dwellers_lifetimes(state)
    if not lifetimes:
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import (bilocation_body_targets,bilocation_body_owners,
        surviving_bilocation_target)
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_petty_hazard_models import _entered_zones_for_proof
    from towr.domain.pc_battlefield_models import build_pc_initial_battlefield
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_after_history_entry
    from towr.domain.pc_terminal_equipment_models import native_terminal_equipment_changes
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    live=set(pc_active_actor_ids(state))
    field=build_pc_initial_battlefield(state.source)
    terminal=native_terminal_equipment_changes(state)
    for index,proof in enumerate(state.history):
        after=pc_battlefield_after_history_entry(state,field,index,proof,terminal.get(index,()))
        for lifetime in lifetimes:
            if index<lifetime.creation_history_index:
                continue
            spec=npc_dwellers_spec(state,lifetime.instance.caster_id)
            zone=lifetime.instance.preflight.selected_target_id
            if index==lifetime.creation_history_index:
                if PettyHazardTrigger.APPEARANCE not in spec.triggers:
                    continue
                historical=MorrPhysicalView(state,{'history':state.history[:index],'battlefield':field})
                owners=bilocation_body_owners(historical)
                for placement in field.spatial.placements:
                    owner=owners.get(placement.entity_id,placement.entity_id)
                    if placement.zone_id!=zone or owner not in live:
                        continue
                    body=bilocation_body_targets(historical,owner).get(placement.entity_id)
                    for actor,target in _dwellers_subjects(historical,owner,body):
                        due=_expose(state,lifetime,actor,'appearance',exposed,target)
                        if due is not None:
                            return due
            elif PettyHazardTrigger.ENTRY in spec.triggers and after is not field:
                historical=MorrPhysicalView(state,{'history':state.history[:index+1],'battlefield':after})
                owners=bilocation_body_owners(historical)
                for placement,origin,path in _entered_zones_for_proof(proof,field,after):
                    owner=owners.get(placement,placement)
                    if owner not in live:
                        continue
                    body=bilocation_body_targets(historical,owner).get(placement)
                    for leg,(previous,destination) in enumerate(zip((origin,*path),path)):
                        if previous==zone or destination!=zone:
                            continue
                        for actor,target in _dwellers_subjects(historical,owner,body):
                            due=_expose(state,lifetime,actor,f'entry:{index}:{leg}',exposed,target)
                            if due is not None:
                                return due
        field=after
    if _end_phase_ready(state):
        actor=state.round_state.active_turn.actor_id
        bodies=bilocation_body_targets(state,actor) or {actor:surviving_bilocation_target(state,actor)}
        positions={row.entity_id:row.zone_id for row in state.battlefield.spatial.placements}
        event=f'turn-end:{state.round_state.round_number}'
        for placement,body in bodies.items():
            for lifetime in lifetimes:
                spec=npc_dwellers_spec(state,lifetime.instance.caster_id)
                if positions.get(placement)==lifetime.instance.preflight.selected_target_id and PettyHazardTrigger.TURN_END in spec.triggers:
                    for subject,target in _dwellers_subjects(state,actor,body):
                        due=_expose(state,lifetime,subject,event,exposed,target)
                        if due is not None:
                            return due
    return None

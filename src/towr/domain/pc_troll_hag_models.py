"""Troll Hag innate spells and the Foetid Whirlpool terrain price, GM1.1 VII183."""
from dataclasses import dataclass,field,replace
from collections import deque
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition
from towr.domain.test_models import DiceModifier
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof

BIG_SMARTZ=PcSpellId.BIG_SMARTZ
TROLL_BRAINZ=PcSpellId.TROLL_BRAINZ
WHIRLPOOL=PcSpellId.FOETID_WHIRLPOOL
TROLL_HAG_SPELLS=(BIG_SMARTZ,TROLL_BRAINZ,WHIRLPOOL)
WHIRLPOOL_RULE_ID='BOOK-GM-GUIDE:1.1:p183:foetid-whirlpool'
TROLL_BRAINZ_RULE_ID='BOOK-GM-GUIDE:1.1:p183:troll-brainz'


def troll_hag_spell_definition(spell):
    from towr.domain.magic_models import FormalSpellDefinition,SpellDuration,SpellRange,SpellTargetKind
    rows={
        BIG_SMARTZ:('BOOK-GM-GUIDE:1.1:p183:big-smartz',1,SpellTargetKind.CREATURE,SpellRange.MEDIUM,SpellDuration.INSTANT),
        TROLL_BRAINZ:(TROLL_BRAINZ_RULE_ID,2,SpellTargetKind.CREATURE,SpellRange.LONG,SpellDuration.POTENCY_TURNS),
        WHIRLPOOL:(WHIRLPOOL_RULE_ID,3,SpellTargetKind.ZONE,SpellRange.LONG,SpellDuration.BATTLE),
    }
    rule,cv,target,range_,duration=rows[spell]
    return FormalSpellDefinition(rule,'troll_hag',cv,target,range_,duration)


def troll_hag_source(source):
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    return getattr(source,'spellcasting',None) is NpcSpellcastingKind.TROLL_HAG


def actor_troll_hag(state,actor):
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    return troll_hag_source(actor_npc_support(state,actor))


def potential_troll_hag(state):
    if not getattr(state,'npc_magic',()):return False
    definitions=(*(row.definition for row in state.source.npc_sources),
        *(row.source.initial_snapshot.definition for row in getattr(state,'reinforcements',())))
    return any(troll_hag_source(row.support) for row in definitions)


def _whirlpool_lifetimes(state):
    if state.battlefield is None or not potential_troll_hag(state):return ()
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    return tuple(row for row in pc_cast_spell_lifetimes(state) if row.active
        and row.instance.preflight.definition.rule_id==WHIRLPOOL_RULE_ID)


def _whirlpool_zones(graph,centre):
    return (centre,*graph.adjacent_zone_ids(centre))


def whirlpool_in_zone(state,zone):
    if state.battlefield is None:return ()
    graph=state.battlefield.spatial.graph
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    if battlefield_is_midair(state.battlefield,zone,zone=True):return ()
    return tuple(row for row in _whirlpool_lifetimes(state)
        if zone in _whirlpool_zones(graph,row.instance.preflight.selected_target_id))


def whirlpool_route_in_zone(state,actor,zone):
    # A target that cannot receive this effect (Peace or zero modified
    # Potency) still sees other independent terrain sources as normal.
    return whirlpool_crossing(state,actor,(zone,)) is not None


def troll_brainz_active(state,actor):
    if not potential_troll_hag(state):return False
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_actor_models import pc_actor_injury
    if not pc_actor_injury(state,actor).conditions.has(Condition.DISTRACTED):return False
    sources={effect.resolution_id for row in completed_casting_proofs(state.history)
        if row.spell_id is TROLL_BRAINZ and row.targets is not None for effect in row.targets.follow_ups}
    return any(row.target_id==actor and row.lifetime_effect_id in sources for row in state.magic_modifiers)


def troll_brainz_dice(state,actor):
    return (DiceModifier(TROLL_BRAINZ_RULE_ID,-1),) if troll_brainz_active(state,actor) else ()


def troll_hag_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,*,zone_id=None,recast=False):
    if spell is WHIRLPOOL:
        return _whirlpool_plan(state,actor,potency,target_priority,zone_id,recast)
    from towr.domain.pc_greenskin_magic_models import _recipient_positions
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury
    from towr.domain.pc_magic_models import SpellChoice,_magic_body_view,spell_effect_potency
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_cooler_heads_models import _removable
    from towr.domain.pc_platter_models import platter_prevents_violence
    positions,owners=_recipient_positions(state,actor)
    field=state.battlefield
    side=pc_actor_side(state,actor)
    definition=pc_spell_definition(spell)
    candidates=[]
    ranges=(RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG)
    for placement in positions if target_priority is None else target_priority:
        if placement not in positions:continue
        target=owners.get(placement,placement)
        allied=pc_actor_side(state,target) is side
        if not recast and allied!=(spell is BIG_SMARTZ):continue
        if spell is BIG_SMARTZ and target==actor:continue
        if spell is TROLL_BRAINZ and target!=actor and platter_prevents_violence(state,actor,target):continue
        anchor=positions[placement]
        distance=RangedWeaponRange.CLOSE if field is None or anchor==actor else battlefield_range(field,actor,anchor)
        if distance not in ranges[:3 if spell is BIG_SMARTZ else 4]:continue
        view,actual=_magic_body_view(state,placement)
        effective=spell_effect_potency(view,actual,definition,potency)
        if spell is BIG_SMARTZ:
            if not _removable(view,actual):continue
            value=.8 if effective else 0.
        else:
            injury=pc_actor_injury(view,actual)
            if injury.conditions.immunity(Condition.DISTRACTED) is not None:continue
            value=.45*effective if not troll_brainz_active(view,actual) else 0.
        candidates.append((placement,value))
    if target_priority is None:candidates.sort(key=lambda row:-row[1])
    selected=candidates[:potency if maximum_targets is None else min(potency,maximum_targets)]
    return SpellChoice(spell,tuple(target for target,_ in selected),sum(value for _,value in selected)) if selected else SpellChoice()


def _whirlpool_plan(state,actor,potency,priority,zone_id,recast):
    from towr.domain.pc_actor_models import pc_actor_side,pc_active_actor_ids
    from towr.domain.pc_battlefield_models import _zone_distance,battlefield_is_midair
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    from towr.domain.pc_platter_models import platter_prevents_violence
    if state.battlefield is None:return SpellChoice()
    field=state.battlefield
    spatial=field.spatial
    origin=spatial.placement_for(actor).zone_id
    sides=pc_actor_side(state,actor)
    owners=bilocation_body_owners(state)
    roster=set(pc_active_actor_ids(state))
    zones=(zone_id,) if zone_id is not None else spatial.graph.zone_ids if priority is None else priority
    best=SpellChoice()
    for centre in zones:
        if (not spatial.graph.contains(centre) or battlefield_is_midair(field,centre,zone=True)
                or _zone_distance(spatial.graph,origin,centre)>2):continue
        if not recast and any(row.instance.caster_id==actor for row in _whirlpool_lifetimes(state)
                if row.instance.preflight.selected_target_id==centre):continue
        affected=_whirlpool_zones(spatial.graph,centre)
        value=0.
        for placement in spatial.placements:
            target=owners.get(placement.entity_id,placement.entity_id)
            from towr.domain.pc_gullet_models import gullet_area_target_allowed
            if (placement.zone_id not in affected or target not in roster
                    or not gullet_area_target_allowed(state,actor,placement.entity_id)
                    or target!=actor and platter_prevents_violence(state,actor,target)):continue
            score=.45+.45*min(4,potency)*(1.2 if placement.zone_id==centre else 1.)
            value+=score if pc_actor_side(state,target) is not sides else -score
        if value>best.value or best.spell is None and (zone_id is not None or priority is not None):
            best=SpellChoice(WHIRLPOOL,(centre,),value,zone_id=centre)
    return best


def troll_hag_release_tasks(proof,state):
    from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
    from towr.domain.pc_improvised_spell_models import PettyDuration
    if proof.spell_id is BIG_SMARTZ:
        return tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.BIG_SMARTZ,effect.target_id)
            for effect in proof.targets.follow_ups)
    if proof.spell_id is TROLL_BRAINZ:
        return tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.SPELL_CONDITION,effect.target_id,
            spell_condition=Condition.DISTRACTED,spell_duration=PettyDuration(0,effect.potency),
            spell_condition_rule_id=effect.spell_rule_id) for effect in proof.targets.follow_ups)
    return ()


@dataclass(frozen=True,slots=True)
class PcBigSmartz:
    task_id:str
    target_id:str
    before:CharacterInjuryState|ProfileInjuryState
    after:CharacterInjuryState|ProfileInjuryState

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.task_id,self.target_id)):
            raise ValueError('Big Smartz retains its actual recipient and source')
        if type(self.before) not in (CharacterInjuryState,ProfileInjuryState) or type(self.after) is not type(self.before):
            raise TypeError('Big Smartz retains actual typed bodies')
        replace(self.before);replace(self.after)


def big_smartz_result(state,task):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_cooler_heads_models import _after_removal
    before=pc_actor_injury(state,task.target_id)
    return PcBigSmartz(task.id,task.target_id,before,_after_removal(state,task.target_id,before))


def apply_big_smartz(state,result,updates):
    from towr.domain.pc_drowned_prayer_models import _put_injury
    _put_injury(state,updates,result.target_id,result.after)
    updates['npc_distractions']=tuple(row for row in state.npc_distractions if row.actor_id!=result.target_id)
    return updates


@dataclass(frozen=True,slots=True)
class PcWhirlpoolCrossing:
    spell_source_id:str
    caster_id:str
    centre_zone_id:str
    minimum_successes:int

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.spell_source_id,self.caster_id,self.centre_zone_id)):
            raise ValueError('Whirlpool crossing needs its actual release and centre')
        if type(self.minimum_successes) is not int or self.minimum_successes<1:
            raise ValueError('Whirlpool crossing needs actual positive Potency')


def whirlpool_crossing(state,actor,crossed_zones):
    if not crossed_zones or not potential_troll_hag(state):return None
    from towr.domain.pc_gullet_models import gullet_external_target
    if not gullet_external_target(state,actor):return None
    from towr.domain.pc_magic_models import spell_effect_potency
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_platter_models import platter_prevents_violence
    graph=state.battlefield.spatial.graph
    matches=[]
    for lifetime in _whirlpool_lifetimes(state):
        instance=lifetime.instance
        centre=instance.preflight.selected_target_id
        caster=instance.caster_id
        if not any(zone in _whirlpool_zones(graph,centre) for zone in crossed_zones):continue
        if caster!=actor and platter_prevents_violence(state,caster,actor):continue
        potency=spell_effect_potency(state,actor,instance.preflight.definition,instance.preflight.source.base_potency)
        if potency:
            cast,=completed_casting_proofs((state.history[lifetime.creation_history_index],))
            matches.append(PcWhirlpoolCrossing(cast.source_id,caster,centre,potency))
    return max(matches,key=lambda row:row.minimum_successes,default=None)


def _whirlpool_harm_allowed(state,actor,source):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.pc_gullet_models import gullet_external_target
    return (gullet_external_target(state,actor) and not injury_is_defeated(pc_actor_injury(state,actor)) and (
        actor==source.caster_id or not platter_prevents_violence(state,source.caster_id,actor)))


def whirlpool_wound_pending(state,actor,source,identifier):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    from towr.domain.pc_magic_models import PcMagicPending
    from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    injury=pc_actor_injury(state,actor)
    if not _whirlpool_harm_allowed(state,actor,source):return None
    disposition=None
    if type(injury) is ProfileInjuryState and injury.swarm_progress is None and pc_companion(state,actor) is None:
        from towr.domain.pc_summon_defeat_models import summon_attack_pair,_outcome
        from towr.domain.pc_raise_dead_models import raised_skeleton,skeleton_defeat_decision
        from towr.domain.pc_daemon_rift_models import daemon_defeat_disposition
        from towr.domain.pc_whistleblower_models import whistleblower_defeat_disposition
        if raised_skeleton(state,actor) is not None:
            disposition=skeleton_defeat_decision(state,source.caster_id,actor).disposition
        elif summon_attack_pair(state,source.caster_id,actor):
            disposition=_outcome(state,source.caster_id,actor)
        else:
            disposition=(daemon_defeat_disposition(state,source.caster_id,actor)
                or whistleblower_defeat_disposition(state,source.caster_id,actor)
                or original_unsteady_disposition(state.source,source.caster_id,actor))
    task=PcMagicTask(identifier+':whirlpool-wound',PcMagicTaskKind.RANDOM_WOUND,actor,
        hazard_cast_id=source.spell_source_id,hazard_defeat_disposition=disposition,
        bilocation_target=current_bilocation_target(state,actor))
    return PcMagicPending(source.caster_id,identifier,(task,))


def _crossing_failure(proof):
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    if type(proof) is PcTerrainTraversalProof:
        source=proof.request.whirlpool
        if source is not None and proof.result.athletics_test_result.effective_successes<source.minimum_successes:
            return proof.request.actor_id,source,proof.request.id,proof.request.previous.spatial.placement_for(proof.request.actor_id).zone_id
    from towr.domain.pc_interceptor_movement_models import PcInterceptorTerrainProof
    from towr.domain.pc_silver_horn_models import PcSilverHornTerrainProof
    if type(proof) in (PcInterceptorTerrainProof,PcSilverHornTerrainProof):
        source=offturn_whirlpool(proof)
        if source is not None and proof.result.effective_successes<source.minimum_successes:
            return proof.actor_id,source,proof.id,proof.source.battlefield.spatial.placement_for(proof.actor_id).zone_id
    return None


def offturn_whirlpool(proof):
    state,actor=proof.source,proof.actor_id
    if not potential_troll_hag(state):return None
    from towr.domain.pc_interceptor_movement_models import PcInterceptorTerrainProof,interceptor_route_segments
    from towr.domain.pc_silver_horn_models import PcSilverHornTerrainProof,_segments,PcSilverHornEffectProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    if type(proof) is PcInterceptorTerrainProof:
        segments=interceptor_route_segments(state)
    elif type(proof) is PcSilverHornTerrainProof:
        effect=next(row for value in state.history if type(row:=pc_melee_proof_event(value)) is PcSilverHornEffectProof
            and row.id==proof.effect_id)
        segments=_segments(state,effect)
    else:return None
    if not segments:return None
    before=segments[0].request.plan.previous
    completed=tuple(zone for segment in segments for zone in segment.completed_zone_ids)
    from towr.domain.pc_scene_feature_models import difficult_terrain_crossed
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    flying=any(battlefield_is_midair(before,zone,zone=True) for zone in (
        before.spatial.placement_for(actor).zone_id,*completed))
    crossed=difficult_terrain_crossed(state,actor,before,completed,moved=True,flying=flying)
    return whirlpool_crossing(state,actor,crossed)


def offturn_whirlpool_wound(state,proof,updates):
    failure=_crossing_failure(proof)
    if failure is None:return
    actor,source,identifier,reached=failure
    if reached!=source.centre_zone_id:return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    pending=whirlpool_wound_pending(MorrPhysicalView(state,updates),actor,source,identifier)
    if pending is not None:updates['magic_pending']=pending


def pending_whirlpool_drag(state):
    if not potential_troll_hag(state) or state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    used={row.terrain_id for row in state.history if type(row) is PcWhirlpoolDragProof}
    for row in reversed(state.history):
        if (failure:=_crossing_failure(row)) is None:continue
        actor,source,identifier,reached=failure
        if reached==source.centre_zone_id or identifier in used:continue
        if not _whirlpool_harm_allowed(state,actor,source):continue
        if state.battlefield.spatial.placement_for(actor).zone_id!=reached:continue
        return failure
    return None


def _drag_route(state,failure):
    from towr.domain.pc_portal_prayer_models import PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,pc_portal_segment_view,_segment_paths
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_movement_block_models import pc_physical_path_blockers
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    actor,source,identifier,reached=failure
    graph=state.battlefield.spatial.graph
    queue=deque(((reached,()),))
    while queue:
        zone,path=queue.popleft()
        if zone==source.centre_zone_id:
            plan=PortalMovementPlan(actor,state.round_state,state.battlefield,pc_actor_injury(state,actor).conditions,
                pc_battlefield_actor_speed(state,actor),path,(),PortalMovementBudget.FORCED)
            request=PortalRouteSegmentRequest(identifier+':whirlpool-route',pc_portal_segment_view(state),plan)
            if _segment_paths(request,allow_missing=True) is not None:return request
        if len(path)>=3:continue
        for adjacent in graph.adjacent_zone_ids(zone):
            if adjacent==reached or adjacent in path or battlefield_is_midair(state.battlefield,adjacent,zone=True):continue
            route=(*path,adjacent)
            if not pc_physical_path_blockers(state,actor,route):queue.append((adjacent,route))
    return None


@dataclass(frozen=True,slots=True)
class PcWhirlpoolDragProof:
    source:'PcMeleeState'
    terrain_id:str
    actor_id:str
    crossing:PcWhirlpoolCrossing
    segment:'PortalRouteSegmentResult|None'

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
        from towr.domain.faith_prayer_test_models import _same
        if type(self.source) is not PcMeleeState:raise TypeError('Whirlpool drag needs its actual preceding physical frame')
        failure=pending_whirlpool_drag(self.source)
        if failure is None or (self.actor_id,self.crossing,self.terrain_id)!=failure[:3]:
            raise ValueError('Whirlpool drag changed its actual failed traversal')
        request=_drag_route(self.source,failure)
        if request is None:
            if self.segment is not None:raise ValueError('Whirlpool cannot invent a physically unreachable centre')
        elif (type(self.segment) is not PortalRouteSegmentResult or not _same(request,self.segment.request)
                or not _same(self.segment,replace(self.segment))):
            raise ValueError('Whirlpool drag changed its actual forced route')

    @property
    def id(self):return self.terrain_id+':whirlpool-drag'
    @property
    def applied_rule_ids(self):return (WHIRLPOOL_RULE_ID,)
    @property
    def segments(self):return () if self.segment is None else (self.segment,)
    @property
    def battlefield(self):return self.source.battlefield if self.segment is None else self.segment.battlefield
    @property
    def ends_charge(self):
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        from towr.domain.pc_battlefield_models import battlefield_range
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        charge=current_pc_charge(self.source,self.actor_id)
        return charge is not None and battlefield_range(self.battlefield,self.actor_id,charge.target_id) is not RangedWeaponRange.CLOSE
    @property
    def portal_histories(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        return pc_portal_histories(self.source) if self.segment is None else self.segment.histories
    @property
    def portal_sides(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_sides
        return pc_portal_sides(self.source) if self.segment is None else self.segment.sides
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return () if self.segment is None else pc_portal_test_spends(self.segment.ordered_test_fates)


def execute_whirlpool_drag(state,rng,decisions=None):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    if pending_whirlpool_drag(state) is None:return None
    before=canonical_pc_bound_frame(state)
    failure=pending_whirlpool_drag(before)
    actor,source,identifier,_=failure
    request=_drag_route(before,failure)
    segment=None if request is None else execute_pc_portal_segment(request,rng,decisions)
    return PcWhirlpoolDragProof(before,identifier,actor,source,segment)


def project_whirlpool_drag(state,proof):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.faith_prayer_test_models import _same
    if not _same(proof.source,canonical_pc_bound_frame(state)) or not _same(proof,replace(proof)):
        raise ValueError('Whirlpool drag cannot replay or change its actual source')
    updates={} if proof.segment is None else dict(proof.segment.updates)
    if proof.ends_charge:
        from towr.domain.turn_models import ActionExecutionReceipt
        clock=state.round_state
        turn=clock.active_turn
        slot=turn.action_slots[-1]
        receipt=ActionExecutionReceipt(proof.id,WHIRLPOOL_RULE_ID,proof.id,proof.id,
            proof.actor_id,clock.round_number,slot.index,slot.declaration)
        updates['round_state']=replace(clock,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],replace(slot,execution=receipt))))
    return updates


def validate_whirlpool_order(state,proof):
    if not potential_troll_hag(state) or type(proof) is PcWhirlpoolDragProof:return
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    from towr.domain.pc_interceptor_models import PcInterceptorAdvanceProof,PcInterceptorEndProof
    from towr.domain.pc_silver_horn_models import PcSilverHornEffectProof,PcSilverHornEndProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    if (type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,
            PcTurnEndProof,PcIncapacitatedTurnEndProof,PcInterceptorAdvanceProof,PcInterceptorEndProof,
            PcSilverHornEffectProof,PcSilverHornEndProof,PcImmediateStrikeProof) or pc_proof_executes_action(proof)):
        if pending_whirlpool_drag(state) is not None:
            raise ValueError('Foetid Whirlpool must settle its actual forced drag before continuing')

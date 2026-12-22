"""Silver Horn's paid Leadership and immediate, source-bound allied responses (GM1.1 VI90)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.domain.turn_models import CombatRoundState
from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate
from towr.domain.pc_brayhorn_models import BRAYHORN_RULE_ID,BRAYHORN_ACTION,BrayhornUse,BrayhornRecipient,BrayhornChoice

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.faith_prayer_test_models import PrayerTestRequest, _same
from towr.domain.test_models import Skill
from towr.domain.turn_models import (CombatActionDeclaration, CombatActionKind, ImproviseKind,
    ActionExecutionReceipt, ActionSlotGrant)

SILVER_HORN_RULE_ID = 'RULE-MAGIC-ITEM-007:silver-horn'
SILVER_HORN_ACTION = CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.ABILITY,improvise_approach_id=SILVER_HORN_RULE_ID)


def _id(value):
    if type(value) is not str or not value.strip() or value != value.strip():
        raise ValueError('Silver Horn needs its actual nonempty source ID')


def _body(value):
    if value is not None and (type(value) is not BilocationBody or value.value not in ('first','second')):
        raise TypeError('Silver Horn body requires its exact physical first or second selector')


class SilverHornChoice(str,Enum):
    REMOVE_BROKEN = 'remove_broken'
    ADVANCE = 'advance'


@dataclass(frozen=True,slots=True)
class SilverHornRecipient:
    actor_id: str
    choice: SilverHornChoice
    enemy_id: str | None = None
    zone_id: str | None = None
    body: BilocationBody | None = None
    enemy_body: BilocationBody | None = None

    def __post_init__(self):
        _id(self.actor_id)
        _body(self.body)
        _body(self.enemy_body)
        if type(self.choice) is not SilverHornChoice:
            raise TypeError('Silver Horn requires a declared response')
        if self.choice is SilverHornChoice.ADVANCE:
            _id(self.enemy_id)
            _id(self.zone_id)
            if self.enemy_id == self.actor_id:
                raise ValueError('Silver Horn advance requires an actual enemy')
        elif any(value is not None for value in (self.enemy_id,self.zone_id,self.enemy_body)):
            raise ValueError('Silver Horn Broken removal has no movement source')


@dataclass(frozen=True,slots=True)
class SilverHornUse:
    id: str
    round_number: int
    recipients: tuple[SilverHornRecipient,...]
    body: BilocationBody | None = None

    def __post_init__(self):
        _id(self.id)
        _body(self.body)
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Silver Horn requires an actual positive round')
        if (type(self.recipients) is not tuple or not self.recipients
                or any(type(row) is not SilverHornRecipient for row in self.recipients)):
            raise TypeError('Silver Horn requires its actual ordered recipients')
        for row in self.recipients:replace(row)
        if len({row.actor_id for row in self.recipients}) != len(self.recipients):
            raise ValueError('Silver Horn chooses each affected creature only once')


def _events(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return tuple(pc_melee_proof_event(row) for row in state.history)


def _music_lore(state,actor):
    from towr.domain.pc_actor_models import pc_actor_is_pc
    from towr.domain.talent_actor_models import pc_talent_owner_facts,generated_talent_owner_facts
    if pc_actor_is_pc(state,actor):
        facts=pc_talent_owner_facts(state.source.participant(actor))
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        source=pc_npc_creature_source(state,actor)
        if source is None:return False
        facts=(pc_actor_npc_snapshot(state,actor).definition.talent_facts if type(source) is FullCreatureSource
            else generated_talent_owner_facts(source))
    return facts is not None and any(row.id=='music' and not row.magic for row in facts.lores)


def selected_silver_horn_use(state):
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items,_quiet_turn,_available_item_hand,_body_bound
    if not _quiet_turn(state):return None
    turn=state.round_state.active_turn
    actor=turn.actor_id
    scene=state.source.battlefield
    if scene is not None and getattr(scene,'brayhorn_uses',()):
        from towr.domain.pc_npc_psychology_models import actor_npc_support
        from towr.domain.pc_bilocation_combat import active_bilocation_channel
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_justice_models import pc_justice_empty_turn
        support=actor_npc_support(state,actor)
        if (getattr(support,'brayhorn',False) and active_bilocation_channel(state) is None
                and not pc_justice_empty_turn(state)
                and not pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)
                and _available_item_hand(state,actor) is not None
                and (not turn.action_slots or len(turn.action_slots)==1 and not turn.action_slots[0].closed
                    and turn.action_slots[0].declaration==BRAYHORN_ACTION)):
            used={row.use.id for row in _events(state) if type(row) is PcSilverHornActionProof and row.actor_id==actor}
            choice=next((row for row in scene.brayhorn_uses if row.actor_id==actor
                and row.round_number==state.round_state.round_number and row.id not in used),None)
            if choice is not None:return choice
    items=actor_enchanted_items(state,actor)
    if not items.silver_horn or not items.silver_horn_uses:return None
    if turn.action_slots and (len(turn.action_slots)!=1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration!=SILVER_HORN_ACTION):return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_justice_models import pc_justice_empty_turn
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if (active_bilocation_channel(state) is not None or pc_justice_empty_turn(state)
            or pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)
            or _available_item_hand(state,actor) is None or not _music_lore(state,actor)):return None
    used={row.use.id for row in _events(state) if type(row) is PcSilverHornActionProof and row.actor_id==actor}
    return next((row for row in items.silver_horn_uses if row.round_number==state.round_state.round_number
        and row.id not in used and _body_bound(state,actor,row)),None)


def _test(state,actor,identifier,recipients,*,brayhorn=False):
    from towr.domain.pc_actor_models import pc_actor_is_pc,pc_actor_injury
    from towr.domain.pc_battlefield_musician_models import musician_leadership_test
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    if brayhorn:
        from towr.domain.pc_scrutiny_models import _social_test
        test=_social_test(state,actor,identifier,Skill.LEADERSHIP,None,sight_required=False)
    elif not pc_actor_is_pc(state,actor) and type(pc_npc_creature_source(state,actor)) is FullCreatureSource:
        # A full creature has an actual Leadership characteristic/skill pair,
        # even though its description is not a generated NPC component.
        from towr.domain.pc_npc_normal_help_models import npc_help_test
        test=npc_help_test(state,actor,identifier,Skill.LEADERSHIP)
    else:
        test=musician_leadership_test(state,actor,identifier)
        if not pc_actor_is_pc(state,actor) and pc_actor_injury(state,actor).conditions.has(Condition.BLINDED):
            from towr.domain.test_models import QualityModifier,TestQuality
            test=replace(test,quality_modifiers=(*test.quality_modifiers,
                QualityModifier('RULE-HEALTH-008:blinded',TestQuality.GRIM)))
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    from towr.domain.pc_gauntlet_models import gauntlet_interference_test
    test=gauntlet_interference_test(state,actor,tuple(row.actor_id for row in recipients),test)
    from towr.domain.pc_oath_models import honour_quality_modifiers,filter_honour_test,prepare_pc_honour_test
    test=filter_honour_test(replace(test,quality_modifiers=tuple(dict.fromkeys(
        (*test.quality_modifiers,*honour_quality_modifiers(state,actor))))))
    return PrayerTestRequest(actor,Skill.LEADERSHIP,prepare_luckstone_test(state,actor,prepare_pc_honour_test(state,actor,test)))


def _heard(state,actor,target):
    from towr.domain.pc_battlefield_musician_models import _music_heard
    return actor==target or _music_heard(state,actor,target)


def _recipients(state,actor,use):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_side
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement,bilocation_body_targets
    allies=pc_active_actor_ids(state,pc_actor_side(state,actor))
    result=[]
    for row in use.recipients:
        if row.actor_id not in allies:continue
        if type(use) is BrayhornUse:
            from towr.domain.pc_brayhorn_models import actor_is_beastman
            if not actor_is_beastman(state,row.actor_id):continue
        placement=declared_bilocation_placement(state,row.actor_id,row.body)
        if placement is None:continue
        if type(use) is BrayhornUse:
            from towr.domain.pc_hold_line_models import hearing_from_zone
            from towr.domain.pc_actor_models import pc_spatial_actor_id
            from towr.domain.pc_bilocation_combat import bilocation_body_view
            body=bilocation_body_targets(state,row.actor_id).get(placement)
            view=bilocation_body_view(state,body)
            zone=view.battlefield.spatial.placement_for(pc_spatial_actor_id(view,actor)).zone_id
            if not hearing_from_zone(view,zone,row.actor_id):continue
        elif not _heard(state,actor,placement):continue
        target=bilocation_body_targets(state,row.actor_id).get(placement)
        result.append((row,target))
    return tuple(result)


@dataclass(frozen=True,slots=True)
class PcSilverHornActionRequest:
    id: str
    actor_id: str
    use: SilverHornUse|BrayhornUse
    hand: WeaponGrip
    test: PrayerTestRequest
    recipients: tuple[tuple[SilverHornRecipient|BrayhornRecipient,BilocationImpactTarget|None],...]
    source_round: CombatRoundState
    acting_body: BilocationImpactTarget | None

    @property
    def rule_id(self):return BRAYHORN_RULE_ID if type(self.use) is BrayhornUse else SILVER_HORN_RULE_ID


def build_silver_horn_action(state):
    from towr.domain.pc_enchanted_drinks_models import _available_item_hand
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    use=selected_silver_horn_use(state)
    turn=state.round_state.active_turn
    if (use is None or len(turn.action_slots)!=1 or turn.action_slots[0].grant is not ActionSlotGrant.STANDARD):
        raise ValueError('Silver Horn requires its actual paid ordinary Ability action')
    actor=turn.actor_id
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier=pc_melee_action_id(state,actor)+(':brayhorn:' if type(use) is BrayhornUse else ':silver-horn:')+use.id
    recipients=_recipients(state,actor,use)
    return PcSilverHornActionRequest(identifier,actor,use,_available_item_hand(state,actor),
        _test(state,actor,identifier+':leadership',tuple(row for row,_ in recipients),brayhorn=type(use) is BrayhornUse),
        recipients,state.round_state,current_bilocation_target(state,actor))


@dataclass(frozen=True,slots=True)
class PcSilverHornActionProof:
    request: PcSilverHornActionRequest
    fate: PcPrayerTestFate
    before: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState

    @property
    def id(self):return self.request.id
    @property
    def actor_id(self):return self.request.actor_id
    @property
    def use(self):return self.request.use
    @property
    def result(self):return self.fate.result.test
    @property
    def glorious(self):return self.fate.glorious
    @property
    def decline(self):return self.fate.decline
    @property
    def action_receipt(self):
        clock=self.request.source_round
        slot=clock.active_turn.action_slots[0]
        return ActionExecutionReceipt(self.id,self.request.rule_id,self.id,self.result.trace.request_id,
            self.actor_id,clock.round_number,slot.index,slot.declaration)
    @property
    def selected(self):return self.request.recipients[:self.result.effective_successes]
    @property
    def applied_rule_ids(self):return (self.request.rule_id,*self.result.trace.applied_rule_ids)


def _action_injury(state,request):
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.injury_models import CharacterInjuryState
    injury=pc_injury_after_hand_use(state,request.actor_id,CombatActionKind.IMPROVISE,(request.hand,))
    if type(injury) is CharacterInjuryState:
        if request.actor_id in state.source.pc_activation_order:
            from towr.domain.pc_melee_result_models import pc_after_test
            injury=pc_after_test(state,request.actor_id,injury)
        else:
            from towr.domain.pc_npc_champion_models import npc_champion_after_test
            injury=npc_champion_after_test(state,request.actor_id,injury)
    return injury


def _project_action(state,proof):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
    from towr.domain.pc_drowned_prayer_models import _put_injury
    request=build_silver_horn_action(state)
    if (not _same(request,proof.request) or not _same(proof.fate.base,request.test)
            or not _same(proof.before,pc_actor_injury(state,proof.actor_id))
            or not _same(proof.injury,_action_injury(state,request))):
        raise ValueError('Silver Horn changed actual action, test, hand or audience')
    updates=pc_prayer_test_resource_updates(state,proof.fate)
    _put_injury(state,updates,proof.actor_id,proof.injury)
    turn=state.round_state.active_turn
    slot=turn.action_slots[0]
    receipt=proof.action_receipt
    updates['round_state']=replace(state.round_state,active_turn=replace(turn,action_slots=(replace(slot,execution=receipt),)))
    return updates


@dataclass(frozen=True,slots=True)
class PcSilverHornEffectProof:
    source: PcMeleeState
    action_id: str
    index: int
    actor_id: str
    before: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState
    segment: PortalRouteSegmentResult | None = None
    rule_id: str = SILVER_HORN_RULE_ID

    @property
    def id(self):return f'{self.action_id}:recipient:{self.index}'
    @property
    def battlefield(self):return self.source.battlefield if self.segment is None else self.segment.battlefield
    @property
    def portal_histories(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        return pc_portal_histories(self.source) if self.segment is None else self.segment.histories
    @property
    def portal_sides(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_sides
        return (() if self.source.battlefield is None else pc_portal_sides(self.source)) if self.segment is None else self.segment.sides
    @property
    def segments(self):return () if self.segment is None else (self.segment,)
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return () if self.segment is None else pc_portal_test_spends(self.segment.ordered_test_fates)
    @property
    def applied_rule_ids(self):return (self.rule_id,)


@dataclass(frozen=True,slots=True)
class PcSilverHornTerrainProof:
    source: PcMeleeState
    effect_id: str
    fate: PcPrayerTestFate
    rule_id: str = SILVER_HORN_RULE_ID

    @property
    def id(self):return self.fate.base.test.id
    @property
    def actor_id(self):return self.fate.base.actor_id
    @property
    def result(self):return self.fate.result.test
    @property
    def glorious(self):return self.fate.glorious
    @property
    def decline(self):return self.fate.decline
    @property
    def applied_rule_ids(self):return (self.rule_id,*self.result.trace.applied_rule_ids)


@dataclass(frozen=True,slots=True)
class PcSilverHornEndProof:
    id: str
    actor_id: str


SILVER_HORN_PROOFS=(PcSilverHornActionProof,PcSilverHornEffectProof,PcSilverHornTerrainProof,PcSilverHornEndProof)


def pending_silver_horn(state):
    if not (any(member.enchanted_items.silver_horn for member in state.source.party)
            or any(getattr(getattr(row.definition.generated_components,'enchanted_items',None),'silver_horn',False)
                for row in state.source.npc_sources)
            or any(getattr(getattr(row.source.npc,'enchanted_items',None),'silver_horn',False)
                for row in state.reinforcements)
            or state.source.battlefield is not None and getattr(state.source.battlefield,'brayhorn_uses',())):
        return None
    for row in reversed(_events(state)):
        if type(row) is PcSilverHornEndProof:return None
        if type(row) is PcSilverHornActionProof:return row
    return None


def _next_response(state,action):
    done=sum(type(row) is PcSilverHornEffectProof and row.action_id==action.id for row in _events(state))
    return (done,*action.selected[done]) if done<len(action.selected) else None


def _segments(state,effect):
    from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof,water_route_original_producer
    if effect.segment is None:return ()
    return (effect.segment,*(row.result for row in state.history if type(row) is PcWaterRouteContinuationProof
        and row.result is not None and type(original:=water_route_original_producer(state,row.producer_index)) is PcSilverHornEffectProof
        and original.id==effect.id))


def _terrain_request(state,action):
    events=_events(state)
    effect=next((row for row in reversed(events) if type(row) is PcSilverHornEffectProof and row.action_id==action.id),None)
    if effect is None or effect.segment is None or any(type(row) is PcSilverHornTerrainProof and row.effect_id==effect.id for row in events):return None
    segments=_segments(state,effect)
    if not segments or segments[-1].interrupted:return None
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present,current_bilocation_target,bilocation_body_view
    target=current_bilocation_target(effect.source,effect.actor_id)
    if target is not None and not frozen_bilocation_body_present(state,target):return None
    view=bilocation_body_view(state,target)
    from towr.domain.pc_golden_voice_models import _available_body
    if not _available_body(view,effect.actor_id):return None
    from towr.domain.pc_terrain_models import terrain_test_required_for_route,_staff_support,_terrain_test
    completed=tuple(zone for segment in segments for zone in segment.completed_zone_ids)
    if not terrain_test_required_for_route(view,effect.actor_id,completed,
            battlefield=effect.segment.request.plan.previous,moved=bool(completed)):return None
    staff=_staff_support(view,effect.actor_id)
    return effect,PrayerTestRequest(effect.actor_id,Skill.ATHLETICS,
        _terrain_test(view,effect.actor_id,effect.id+':terrain:athletics',staff))


def _quiet_response(state):
    from towr.domain.pc_water_route_models import pending_pc_water_route
    return (not state.pending and state.pending_wound is None and state.magic_pending is None
        and state.casting_window is None and state.ongoing_dispel_window is None
        and not state.interceptions and pending_pc_water_route(state) is None)


def expected_silver_horn_focus(state):
    action=pending_silver_horn(state)
    if action is None or not _quiet_response(state):return None
    terrain=_terrain_request(state,action)
    if terrain is not None:
        from towr.domain.pc_bilocation_combat import current_bilocation_target,focus_for_bilocation_target
        effect,_=terrain
        return focus_for_bilocation_target(state,current_bilocation_target(effect.source,effect.actor_id))
    response=_next_response(state,action)
    target=action.request.acting_body if response is None else response[2]
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    return focus_for_bilocation_target(state,target)


def _advance_plan(state,row):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_side,pc_actor_injury
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_portal_prayer_models import PortalMovementPlan,PortalMovementBudget
    actor=row.actor_id
    if state.battlefield is None or not _available_body(state,actor):return None
    if type(row) is SilverHornRecipient:
        if row.enemy_id not in pc_combatant_actor_ids(state) or pc_actor_side(state,actor) is pc_actor_side(state,row.enemy_id):return None
        enemy=declared_bilocation_placement(state,row.enemy_id,row.enemy_body)
        if enemy is None:return None
    conditions=pc_actor_injury(state,actor).conditions
    if any(conditions.has(value) for value in (Condition.PRONE,Condition.BROKEN,Condition.DEFENCELESS)):return None
    field=state.battlefield
    graph=field.spatial.graph
    origin=field.spatial.placement_for(actor).zone_id
    destination=row.zone_id
    if (not graph.contains(destination) or not graph.are_adjacent(origin,destination)
            or not battlefield_path_available(state,actor,(destination,))):return None
    if type(row) is SilverHornRecipient:
        goal=field.spatial.placement_for(enemy).zone_id
        if _zone_distance(graph,destination,goal)>=_zone_distance(graph,origin,goal):return None
    return PortalMovementPlan(actor,state.round_state,field,conditions,pc_battlefield_actor_speed(state,actor),
        (destination,),(),PortalMovementBudget.SILVER_HORN)


def _response(state,action,index,row,target):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    state=canonical_pc_bound_frame(state)
    from towr.domain.pc_actor_models import pc_actor_injury,pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import current_bilocation_target,frozen_bilocation_body_present,surviving_bilocation_target
    actor=row.actor_id
    before=pc_actor_injury(state,actor)
    injury=before
    request=None
    if (actor in pc_active_actor_ids(state) and (target is None or frozen_bilocation_body_present(state,target)
            and (current_bilocation_target(state,actor) or surviving_bilocation_target(state,actor))==target)):
        if row.choice is SilverHornChoice.REMOVE_BROKEN:
            from towr.domain.pc_broken_battlefield_models import _broken_removable,recovered_broken_injury
            if _broken_removable(state,actor,before):
                injury=recovered_broken_injury(before)
        elif row.choice is BrayhornChoice.REMOVE_STAGGERED:
            from towr.domain.pc_innate_priest_models import _remove,_removable
            if _removable(state,actor,Condition.STAGGERED):injury=_remove(before,Condition.STAGGERED)
        elif row.choice is BrayhornChoice.GAIN_STAGGERED:
            injury=replace(before,conditions=before.conditions.with_condition(Condition.STAGGERED))
        else:
            plan=_advance_plan(state,row)
            if plan is not None:
                from towr.domain.pc_portal_prayer_models import PortalRouteSegmentRequest,pc_portal_segment_view,_segment_paths
                candidate=PortalRouteSegmentRequest(f'{action.id}:recipient:{index}:move',pc_portal_segment_view(state),plan)
                if _segment_paths(candidate,allow_missing=True) is not None:request=candidate
    return PcSilverHornEffectProof(state,action.id,index,actor,before,injury,rule_id=action.request.rule_id),request


def ready_silver_horn_response(state):
    return pending_silver_horn(state) is not None and _quiet_response(state) and expected_silver_horn_focus(state) is None


def _terrain_injury(proof):
    from towr.domain.pc_interceptor_movement_models import interceptor_terrain_body
    return interceptor_terrain_body(proof)


def project_silver_horn(state,proof):
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.pc_actor_models import pc_actor_injury
    if type(proof) is PcSilverHornActionProof:
        if pending_silver_horn(state) is not None:raise ValueError('Silver Horn must finish its actual audience')
        updates=_project_action(state,proof)
        updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof.result)
        return updates
    action=pending_silver_horn(state)
    if action is None or not _quiet_response(state) or expected_silver_horn_focus(state) is not None:
        raise ValueError('Silver Horn needs its actual peaceful response phase')
    terrain=_terrain_request(state,action)
    if terrain is not None:
        from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
        if (type(proof) is not PcSilverHornTerrainProof or not _same(proof.source,canonical_pc_bound_frame(state))
                or proof.effect_id!=terrain[0].id or proof.rule_id!=action.request.rule_id or not _same(proof.fate.base,terrain[1])):
            raise ValueError('Silver Horn must settle the actual terrain Test')
        from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
        updates=pc_prayer_test_resource_updates(state,proof.fate)
        _put_injury(state,updates,proof.actor_id,_terrain_injury(proof))
        from towr.domain.pc_troll_hag_models import offturn_whirlpool_wound
        offturn_whirlpool_wound(state,proof,updates)
        updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof.result)
        return updates
    response=_next_response(state,action)
    if response is None:
        if proof!=PcSilverHornEndProof(action.id+':end',action.actor_id):raise ValueError('Silver Horn requires its actual completion')
        return {}
    if type(proof) is not PcSilverHornEffectProof:raise ValueError('Silver Horn has an actual response awaiting')
    expected,request=_response(state,action,*response)
    if not _same(expected,replace(proof,segment=None)) or (request is None)!=(proof.segment is None):
        raise ValueError('Silver Horn changed the actual response or movement permission')
    if request is not None:
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
        if type(proof.segment) is not PortalRouteSegmentResult:
            raise TypeError('Silver Horn needs its actual typed movement segment')
        canonical=replace(proof.segment)
        if not _same(proof.segment.request,request) or not _same(proof.segment,canonical):
            raise ValueError('Silver Horn changed the actual route, Tests or effects')
        return dict(proof.segment.updates)
    updates={}
    if proof.before!=proof.injury:_put_injury(state,updates,proof.actor_id,proof.injury)
    return updates


@dataclass(frozen=True,slots=True)
class MorrSilverHorn:
    source: PcMeleeState
    proof: PcSilverHornActionProof | PcSilverHornEffectProof | PcSilverHornTerrainProof

    def __post_init__(self):
        project_silver_horn(self.source,self.proof)

    @property
    def actor_id(self):return self.proof.actor_id
    @property
    def target_id(self):return self.actor_id
    @property
    def source_id(self):return self.proof.id+':body:'+self.target_id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.actor_id)
    @property
    def state(self):
        return _terrain_injury(self.proof) if type(self.proof) is PcSilverHornTerrainProof else self.proof.injury

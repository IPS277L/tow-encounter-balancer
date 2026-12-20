"""Committed Hold the Line: ordinary Recover, then one real Leadership Test.

The intent precedes the existing standard Recover. Its mandatory continuation
uses the post-benefit body and never creates another action or free follow-up
on an unrelated Recover. PG1.4 III76/V118/123; accepted ADR-0141 C65.
"""
from dataclasses import dataclass, field, fields, replace

from towr.domain.condition_models import Condition
from towr.domain.hold_the_line_models import HoldLineTarget, HoldTheLineRequest, HoldTheLineResult
from towr.domain.recover_models import RecoverActionExecutionResult, RecoverMode
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind


def _canonical_frame(state):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_melee_result_models import PcMeleeState
    if type(state) is MorrPhysicalView:
        return PcMeleeState(**{row.name:getattr(state,row.name) for row in fields(PcMeleeState)})
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    return canonical_pc_bound_frame(state)


def _event(proof):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return pc_melee_proof_event(proof)


def _talent(state, actor):
    from towr.domain.talent_actor_models import actor_acquired_talents
    return next((row for row in actor_acquired_talents(state,actor) if row.id is TalentId.HOLD_THE_LINE),None)


def _can_command(state, actor, *, current_turn=True):
    from towr.domain.pc_golden_voice_models import _available_body
    if not _available_body(state,actor):return False
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected,pc_broken_turn_blocked
    if current_turn and (pc_broken_run_selected(state) or pc_broken_turn_blocked(state)):return False
    if actor in state.source.pc_activation_order:
        description=state.source.participant(actor)
    else:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        description=pc_actor_npc_snapshot(state,actor).definition.generated_components
    voice=None if description is None else description.voice
    return voice is None or voice.voice_available_confirmed


def hold_line_leadership_test(state, actor, identifier, *, assisted=False):
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    test = _hold_line_leadership_test(state,actor,identifier,assisted=assisted)
    if assisted and actor not in state.source.pc_activation_order:
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_help_models import apply_skill_help
        test = apply_skill_help(state,actor,Skill.LEADERSHIP,test,
            drained=pc_actor_injury(state,actor).conditions.has(Condition.DRAINED))
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,longbeard_recovery_test(state,actor,test))


def _hold_line_leadership_test(state, actor, identifier, *, assisted):
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import _pc_test
        return _pc_test(state,actor,identifier,Skill.LEADERSHIP,weapon_use=None,skill_help=assisted)
    from towr.domain.pc_battlefield_musician_models import musician_leadership_test
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    npc=pc_actor_npc_snapshot(state,actor).definition.generated_components
    if npc is not None:return musician_leadership_test(state,actor,identifier)
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    complete=pc_npc_creature_source(state,actor)
    if complete is None:raise ValueError('Hold the Line needs the actual full Leadership profile')
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    from towr.domain.pc_armour_models import actor_armour_test_modifiers
    from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_oath_models import honour_quality_modifiers,filter_honour_test
    from towr.domain.test_models import TestRequest,TestQuality
    dice,quality=pc_ongoing_test_modifiers(state,actor,Skill.LEADERSHIP)
    body_dice,body_quality=npc_champion_test_modifiers(state,actor,Skill.LEADERSHIP)
    dice=(*dice,*pc_npc_distraction_test_modifiers(state,actor,None),
        *actor_armour_test_modifiers(state,actor,Skill.LEADERSHIP),*body_dice)
    quality=(*quality,*body_quality,*honour_quality_modifiers(state,actor))
    if pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        dice=tuple(row for row in dice if row.amount<=0)
        quality=tuple(row for row in quality if row.quality is not TestQuality.GLORIOUS)
    from towr.domain.test_models import TestProfile
    profile=TestProfile(complete.characteristic_for_skill(Skill.LEADERSHIP),complete.skill_rating(Skill.LEADERSHIP))
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    from towr.domain.pc_npc_potion_models import npc_enhanced_profile
    return prepare_luckstone_test(state,actor,filter_honour_test(TestRequest(identifier,npc_enhanced_profile(state,actor,Skill.LEADERSHIP,profile),dice,quality)))


def hearing_from_zone(state,zone,ally):
    from towr.domain.pc_actor_models import pc_actor_injury
    if pc_actor_injury(state,ally).conditions.has(Condition.DEAFENED):return False
    conscious=next((row.current_consciousness for row in getattr(state,'faith_actors',())
        if row.actor_id==ally),None)
    if conscious is not None and not conscious.conscious:return False
    acoustics = state.source.music_acoustics
    if acoustics is None:return True
    if state.battlefield is None:return acoustics.audible_confirmed
    from towr.domain.pc_battlefield_musician_models import actor_tool_zone
    arena = state.source.facts.zone_id + ':'
    listener_zone = actor_tool_zone(state,ally)
    if zone is None or not zone.startswith(arena) or not listener_zone.startswith(arena):
        raise ValueError('audible source and listener require their actual arena')
    return acoustics.can_hear(zone[len(arena):],listener_zone[len(arena):])


def _heard(state, actor, ally):
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state, actor):
        return False
    from towr.domain.pc_battlefield_musician_models import actor_tool_zone
    zone = None if state.source.music_acoustics is None or state.battlefield is None else actor_tool_zone(state,actor)
    return hearing_from_zone(state,zone,ally)


def _ongoing_staggered(injury):
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    return type(injury) is CharacterInjuryState and has_ongoing_condition(injury,Condition.STAGGERED)


def hold_line_targets(state, actor):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_side,pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    result=[]
    for ally in pc_active_actor_ids(state,pc_actor_side(state,actor)):
        if ally==actor:continue
        injury=pc_actor_injury(state,ally)
        distance=RangedWeaponRange.CLOSE if state.battlefield is None else battlefield_range(state.battlefield,actor,ally)
        within=distance in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM)
        removable=(not _ongoing_staggered(injury)
            and Condition.STAGGERED not in pc_prayer_ongoing_conditions(state,ally))
        result.append(HoldLineTarget(ally,injury.conditions,pc_actor_side(state,ally),within,
            _heard(state,actor,ally),removable=removable))
    return tuple(result)


def pending_pc_hold_line_intent(state,actor=None):
    turn=state.round_state.active_turn
    if turn is None or actor is not None and actor!=turn.actor_id:return None
    if not turn.action_slots:return None
    slot=turn.action_slots[-1]
    for proof in reversed(state.history):
        proof=_event(proof)
        if type(proof) is PcHoldLineProof and proof.actor_id==turn.actor_id and proof.round_number==state.round_state.round_number and proof.slot_index==slot.index:
            return None
        if type(proof) is PcHoldLineIntentProof and proof.actor_id==turn.actor_id and proof.round_number==state.round_state.round_number and proof.slot_index==slot.index:
            return proof
    return None


def hold_line_candidates(state, actor, *, current_turn=False):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return ()
    if _talent(state,actor) is None or not _can_command(state,actor,current_turn=current_turn):
        return ()
    from towr.domain.pc_actor_models import pc_actor_side
    side = pc_actor_side(state,actor)
    return tuple(row for row in hold_line_targets(state,actor) if row.eligible_for(actor,side))


def selected_pc_hold_line(state):
    turn=state.round_state.active_turn
    if turn is None:return False
    if turn.action_slots and (turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration!=hold_line_declaration()):return False
    if pending_pc_hold_line_intent(state) is not None:return True
    actor=turn.actor_id
    targets = hold_line_candidates(state,actor,current_turn=True)
    if not targets:return False
    from towr.domain.pc_broken_battlefield_models import selected_broken_rally, selected_self_broken_recover
    if selected_self_broken_recover(state) or selected_broken_rally(state) is not None:return False
    from towr.domain.pc_oath_models import lady_prayer_selected
    if lady_prayer_selected(state):return False
    from towr.domain.pc_medical_tactics import current_medical_choice
    if current_medical_choice(state) is not None:return False
    from towr.domain.pc_magic_weapon_models import pc_hammer_retrieval_selected
    from towr.domain.pc_extinguish_models import pc_extinguish_selected
    if pc_hammer_retrieval_selected(state) or pc_extinguish_selected(state):return False
    from towr.domain.pc_melee_result_models import pc_melee_briarroot_recovery,pc_melee_net_recovery
    from towr.domain.pc_weighted_net_models import PcNetRecoverKind
    net=pc_melee_net_recovery(state)
    if pc_melee_briarroot_recovery(state) is not None or net is not None and net.kind is PcNetRecoverKind.RELEASE:
        return False  # These condition Tests replace standard benefits.
    from towr.domain.pc_hold_line_help_models import hold_line_test_id
    slot = turn.action_slots[-1].index if turn.action_slots else 1
    test=hold_line_leadership_test(state,actor,hold_line_test_id(state,actor,slot),assisted=True)
    from towr.domain.pc_tactical_models import _distribution
    probabilities=_distribution(test)
    utility=.5*sum(probability*min(successes,len(targets)) for successes,probability in enumerate(probabilities))
    from towr.domain.pc_actor_models import pc_actor_injury
    own=pc_actor_injury(state,actor).conditions
    utility+=.5*int(own.has(Condition.STAGGERED))+.5*int(own.has(Condition.PRONE))
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_tactical_models import select_pc_tactic
        ordinary=select_pc_tactic(state,actor)
        return ordinary.action is CombatActionKind.RECOVER or utility>ordinary.utility+1e-12
    from towr.domain.pc_npc_weapon_inventory import _utility
    return utility>_utility(state,actor)+1e-12


def hold_line_declaration(state=None):
    return CombatActionDeclaration(CombatActionKind.RECOVER)


def hold_line_standard_staggered_target(state, ordinary):
    """Use the real base benefit before spending Leadership successes.

    Self-first remains the standard automatic choice. When self needs no
    removable Staggered, one actual Close ally can receive the base benefit.
    This needs no hearing: it is ordinary Recover, not the spoken command.
    """
    intent=pending_pc_hold_line_intent(state)
    if intent is None:return ordinary
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.recover_models import RecoverConditionTarget
    actor=intent.actor_id
    own=pc_actor_injury(state,actor)
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    if (own.conditions.has(Condition.STAGGERED) and not _ongoing_staggered(own)
            and Condition.STAGGERED not in pc_prayer_ongoing_conditions(state,actor)):
        return RecoverConditionTarget(actor,own.conditions,None)
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    target=next((row for row in hold_line_targets(state,actor)
        if row.conditions.has(Condition.STAGGERED) and row.removable
            and (state.battlefield is None or battlefield_range(state.battlefield,actor,row.actor_id)
                is RangedWeaponRange.CLOSE)),None)
    return ordinary if target is None else RecoverConditionTarget(target.actor_id,target.conditions,True)


def project_hold_line_standard_recipients(state,proof,updates):
    """Retain the base Recover's actual allied bodies in every native bank."""
    intent=pending_pc_hold_line_intent(state)
    result=_standard_result(proof) if intent is not None else None
    if result is None:return updates
    if result.source_request.actor_id!=intent.actor_id or result.source_request.mode is not RecoverMode.STANDARD:
        raise ValueError('Hold the Line base benefit needs its actual standard Recover')
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    for change in result.resolution.condition_changes:
        if change.entity_id==intent.actor_id:continue
        before=pc_actor_injury(state,change.entity_id)
        if before.conditions!=change.previous_conditions:
            raise ValueError('Hold the Line base Recover target changed its actual Conditions')
        if change.removed_conditions!=(Condition.STAGGERED,):continue
        after=_removed_injury(before)
        view=MorrPhysicalView(state,updates)
        if change.entity_id in state.source.pc_activation_order:
            updates['party']=tuple(replace(row,injury=after) if row.actor_id==change.entity_id else row
                for row in view.party)
        else:updates.update(_npc_injury_updates(view,change.entity_id,after))
    return updates


@dataclass(frozen=True,slots=True)
class PcHoldLineIntentProof:
    source:object
    actor_id:str=field(init=False)
    round_number:int=field(init=False)
    slot_index:int=field(init=False)
    talent:object=field(init=False)

    @property
    def id(self):return self.source.source.id+':hold-line:'+self.actor_id+':'+str(self.round_number)+':'+str(self.slot_index)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Hold the Line intent retains its exact native before frame')
        turn=self.source.round_state.active_turn
        if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
                or turn.action_slots[-1].declaration!=hold_line_declaration()
                or pending_pc_hold_line_intent(self.source) is not None or not selected_pc_hold_line(self.source)):
            raise ValueError('Hold the Line intent requires its selected unused standard Recover slot')
        object.__setattr__(self,'actor_id',turn.actor_id)
        object.__setattr__(self,'round_number',self.source.round_state.round_number)
        object.__setattr__(self,'slot_index',turn.action_slots[-1].index)
        object.__setattr__(self,'talent',_talent(self.source,turn.actor_id))


def expected_pc_hold_line_intent(state):
    turn=state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
            or pending_pc_hold_line_intent(state) is not None or not selected_pc_hold_line(state)):
        return None
    return PcHoldLineIntentProof(_canonical_frame(state))


def _standard_result(proof):
    proof=_event(proof)
    # These are actual named fields of the existing standard Recover variants.
    for name in ('result','execution','recover','recovery'):
        value=getattr(proof,name,None)
        if type(value) is RecoverActionExecutionResult:return value
    return None


def pending_pc_hold_line_recover(state):
    intent=pending_pc_hold_line_intent(state)
    turn=state.round_state.active_turn
    if intent is None or turn is None or not turn.action_slots[-1].closed:return None
    for row in reversed(state.history):
        if _event(row) is intent:break
        result=_standard_result(row)
        if result is not None:
            source=result.source_request
            if (source.actor_id!=intent.actor_id or source.slot_index!=intent.slot_index
                    or source.round_state.round_number!=intent.round_number or source.mode is not RecoverMode.STANDARD):
                raise ValueError('Hold the Line intent lost its own actual standard Recover')
            return intent,result
    raise ValueError('Hold the Line cannot complete without its committed actual Recover receipt')


def build_pc_hold_line_request(state):
    pending=pending_pc_hold_line_recover(state)
    if pending is None:return None
    intent,recover=pending
    from towr.domain.pc_actor_models import pc_actor_side
    if not _can_command(state,intent.actor_id):return None
    targets=hold_line_targets(state,intent.actor_id)
    if not any(row.eligible_for(intent.actor_id,pc_actor_side(state,intent.actor_id)) for row in targets):return None
    from towr.domain.pc_hold_line_help_models import hold_line_test_id
    test_id = hold_line_test_id(state,intent.actor_id,intent.slot_index)
    return HoldTheLineRequest(intent.id+':leadership',intent.actor_id,intent.talent,
        hold_line_leadership_test(state,intent.actor_id,test_id,assisted=True),targets,
        standard_recover=recover,actor_side=pc_actor_side(state,intent.actor_id))


@dataclass(frozen=True,slots=True)
class PcHoldLineProof:
    source:object
    intent:PcHoldLineIntentProof
    result:HoldTheLineResult|None
    decline:object=None
    glorious:object=None

    @property
    def id(self):return self.intent.id+':complete'
    @property
    def actor_id(self):return self.intent.actor_id
    @property
    def round_number(self):return self.intent.round_number
    @property
    def slot_index(self):return self.intent.slot_index
    @property
    def request(self):return None if self.result is None else self.result.source_request

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.intent) is not PcHoldLineIntentProof:
            raise TypeError('Hold the Line completion retains its actual before frame and committed intent')
        replace(self.intent)
        pending=pending_pc_hold_line_recover(self.source)
        if pending is None or pending[0]!=self.intent:
            raise ValueError('Hold the Line completion replaced or reused its actual committed source')
        if self.result is not None:
            if type(self.result) is not HoldTheLineResult:raise TypeError('Hold the Line retains its exact Leadership result')
            if replace(self.result)!=self.result:raise ValueError('Hold the Line result changed its derived recipients')


HOLD_LINE_PROOFS=(PcHoldLineIntentProof,PcHoldLineProof)


def _removed_injury(injury):
    from towr.domain.injury_models import CharacterInjuryState,WoundConditionEffect,WoundEffectDuration
    updates={'conditions':injury.conditions.without_condition(Condition.STAGGERED)}
    if type(injury) is CharacterInjuryState:
        updates['active_wound_effects']=tuple(row for row in injury.active_wound_effects
            if not (type(row) is WoundConditionEffect and row.duration is WoundEffectDuration.UNTIL_REMOVED
                and row.condition is Condition.STAGGERED))
    return replace(injury,**updates)


def _npc_injury_updates(state,actor,injury):
    from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_updates
    if is_npc_champion(state,actor):return npc_champion_updates(state,actor,injury=injury)
    from towr.domain.pc_actor_models import pc_actor_npc_update
    return pc_actor_npc_update(state,actor,injury=injury)


def project_pc_hold_line(state,proof):
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if type(proof) not in HOLD_LINE_PROOFS:return None
    if not _same(proof.source,_canonical_frame(state)):
        raise ValueError('Hold the Line changed its actual complete current before frame')
    replace(proof)
    if type(proof) is PcHoldLineIntentProof:
        expected=expected_pc_hold_line_intent(state)
        if not _same(proof,expected):raise ValueError('Hold the Line intent changed its selected actor or slot')
        validate_pc_melee_source_types(proof,expected)
        return {}
    expected=build_pc_hold_line_request(state)
    if expected is None:
        if proof.result is not None or proof.decline is not None or proof.glorious is not None:
            raise ValueError('an unavailable Hold the Line cannot invent a Test or remove Conditions')
        return {}
    if proof.result is None:raise ValueError('an available committed Hold the Line must resolve its actual Leadership Test')
    actor=proof.actor_id
    updates={}
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_fate_test_models import validate_pc_test_fate
        effective,fate=validate_pc_test_fate(state,actor,Skill.LEADERSHIP,expected.leadership_test,
            proof.result.leadership,proof.decline,proof.glorious)
        expected=replace(expected,leadership_test=effective)
        from towr.domain.pc_melee_result_models import pc_after_test
        updates['party']=tuple(replace(row,injury=pc_after_test(state,actor,row.injury),fate=fate)
            if row.actor_id==actor else row for row in state.party)
    else:
        if proof.decline is not None or proof.glorious is not None:raise ValueError('NPC Leadership cannot own PC Fate')
        from towr.domain.pc_melee_result_models import _test_result
        _test_result(expected.leadership_test,proof.result.leadership)
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_after_test,npc_champion_updates
        if is_npc_champion(state,actor):
            from towr.domain.pc_actor_models import pc_actor_injury
            updates.update(npc_champion_updates(state,actor,
                injury=npc_champion_after_test(state,actor,pc_actor_injury(state,actor))))
    canonical=HoldTheLineResult(expected,proof.result.leadership)
    if not _same(proof.result,canonical):raise ValueError('Hold the Line changed its actual final Test or target Conditions')
    validate_pc_melee_source_types(proof.result,canonical)
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    for change in canonical.changes:
        view=MorrPhysicalView(state,updates)
        injury=pc_actor_injury(view,change.entity_id)
        if injury.conditions!=change.previous_conditions:raise ValueError('Hold the Line target changed before its real removal')
        after=_removed_injury(injury)
        if change.entity_id in state.source.pc_activation_order:
            updates['party']=tuple(replace(row,injury=after) if row.actor_id==change.entity_id else row
                for row in updates.get('party',state.party))
        else:updates.update(_npc_injury_updates(view,change.entity_id,after))
    return updates


def validate_pc_hold_line_order(state,proof):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return
    turn=state.round_state.active_turn
    if (turn is not None and turn.action_slots and not turn.action_slots[-1].closed
            and pending_pc_hold_line_intent(state) is None and selected_pc_hold_line(state)):
        raise ValueError('the selected Hold the Line must commit before its standard Recover')
    if pending_pc_hold_line_recover(state) is not None and type(proof) is not PcHoldLineProof:
        raise ValueError('the committed post-Recover Leadership must precede ordinary continuation')

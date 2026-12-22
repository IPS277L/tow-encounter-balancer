"""Actual Drowned Man's Face Tests, Stagger impact and native continuations."""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_condition_models import DrownedManPrayerRequest,DrownedManPrayerResult
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult,_same
from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,ProfileStateChangeRequest,MinionStaggerDefeatCause,
    WoundRestrictionEffect,WoundRestriction,
)
from towr.domain.minion_defeat_models import MinionDefeatDecision
from towr.domain.resolution_models import StaggerImpactRequest,StaggerImpactResult,TargetInjuryPolicy
from towr.domain.test_models import Skill,OpposedTestRequest

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _put_injury(before,updates,actor,injury):
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.pc_actor_models import pc_actor_character_body,pc_actor_npc_update
    view=MorrPhysicalView(before,updates)
    if type(injury) is CharacterInjuryState:
        body=pc_actor_character_body(view,actor)
        put_morr_body(before,updates,actor,injury=injury,terminal_body=body.terminal_body)
    else:updates.update(pc_actor_npc_update(view,actor,injury=injury))


def _paid_body_view(before,action):
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_post_payment_view
    if not _same(before,action.source_request.source):
        raise ValueError('Drowned Man preparation requires its actual paid before source')
    return pc_prayer_post_payment_view(action)


def prepare_pc_drowned(before,action)->DrownedManPrayerRequest:
    from towr.domain.pc_prayer_action_models import pc_prayer_test_request
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_opposed_test_models import pc_opposed_tie_break
    actor=action.source_request.actor_id
    if len(action.source_request.target_ids)!=1:raise ValueError('Drowned Man requires one actual foe')
    target=action.source_request.target_ids[0]
    injury=pc_actor_injury(before,target)
    if _confirmed_dead(before,target,injury):raise ValueError('Drowned Man cannot oppose a confirmed dead creature')
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    willpower=PrayerTestRequest(actor,Skill.WILLPOWER,
        actor_willpower_test(_paid_body_view(before,action),actor,action.source_request.id+':willpower',focus_actor_id=target))
    identifier = action.source_request.id+':endurance'
    endurance = pc_prayer_test_request(before,target,identifier,Skill.ENDURANCE,focus_actor_id=actor)
    from towr.domain.pc_distraction_talent_models import select_snake_charmer_test
    snake, resistance = select_snake_charmer_test(before,actor,target,endurance.test)
    if snake is not None:
        endurance = PrayerTestRequest(target,snake.opportunity.skill,resistance)
    opposed=OpposedTestRequest(action.source_request.id+':opposed',willpower.test,endurance.test,
        pc_opposed_tie_break(before,actor,target))
    return DrownedManPrayerRequest(source,target,willpower,endurance,opposed,injury.conditions,
        snake_charmer=snake)


def pc_drowned_test_results(result):
    return (PrayerTestResult(result.source.willpower,result.opposed.initiator),
        PrayerTestResult(result.source.endurance,result.opposed.opponent))


def _after_tests_view(before,action,result):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_morr_test_models import MorrTestConsumption
    view=_paid_body_view(before,action)
    updates=dict(view.changes)
    for test in pc_drowned_test_results(result):
        actor=test.source.actor_id
        injury=pc_actor_injury(MorrPhysicalView(before,updates),actor)
        if type(injury) is CharacterInjuryState and any(type(effect) is WoundRestrictionEffect
                and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for effect in injury.active_wound_effects):
            after=MorrTestConsumption(actor,injury,test.source.test,test.test).state
            _put_injury(before,updates,actor,after)
    return MorrPhysicalView(before,updates)


def pc_drowned_impact_request(before,action,result)->StaggerImpactRequest|None:
    if not result.successful:return None
    from towr.domain.pc_prayer_stagger_models import build_pc_prayer_stagger_request
    view=_after_tests_view(before,action,result)
    target=result.source.target_id
    identifier=result.source.source.activation.instance_id+':drowned'
    return build_pc_prayer_stagger_request(view,target,identifier,can_leave_zone=False)


@dataclass(frozen=True,slots=True)
class PcDrownedPrayerEffect:
    result:DrownedManPrayerResult
    impact_request:StaggerImpactRequest|None=None
    impact:StaggerImpactResult|None=None

    def __post_init__(self):
        if type(self.result) is not DrownedManPrayerResult or not _same(self.result,replace(self.result)):
            raise TypeError('native Drowned retains its canonical actual paid Opposed Tests')
        if not self.result.successful:
            if self.impact_request is not None or self.impact is not None:
                raise ValueError('an unsuccessful Drowned Prayer cannot invent a Stagger impact')
            return
        if type(self.impact_request) is not StaggerImpactRequest or type(self.impact) is not StaggerImpactResult:
            raise TypeError('successful native Drowned requires its actual full K1 Stagger impact')
        request=self.impact_request
        if (request.id!=self.source.activation.instance_id+':drowned' or request.target_id!=self.result.source.target_id
                or request.can_target_leave_zone or not _same(request.target_state.conditions,self.result.source.target_conditions)):
            raise ValueError('Drowned impact replaced its actual paid target, Conditions or Give Ground prohibition')
        canonical_faith_stagger_impact(request,self.impact)
        if self.impact.stagger is not None and self.impact.stagger.request_id!=self.result.stagger_request.id:
            raise ValueError('Drowned impact changed the actual existing-owner Stagger source identity')

    @property
    def source(self):return self.result.source.source
    @property
    def owns_staggered(self):
        return (self.impact is not None and self.impact.stagger is not None
            and self.impact.stagger.state.has(Condition.STAGGERED))


def validate_pc_drowned_effect(before,action,effect,*,test_fates=()):
    if type(effect) is not PcDrownedPrayerEffect or not _same(effect,replace(effect)):
        raise TypeError('native Drowned requires its complete actual typed source')
    expected=prepare_pc_drowned(before,action)
    from towr.domain.pc_prayer_test_fate_models import effective_pc_prayer_test
    willpower=effective_pc_prayer_test(expected.willpower,test_fates)
    endurance=effective_pc_prayer_test(expected.endurance,test_fates)
    expected=replace(expected,willpower=willpower,endurance=endurance,
        opposed=replace(expected.opposed,initiator=willpower.test,opponent=endurance.test))
    if not _same(effect.result.source,expected):
        raise ValueError('native Drowned replaced its actual caster/foe Tests, ties or current Conditions')
    impact=pc_drowned_impact_request(before,action,effect.result)
    if not _same(effect.impact_request,impact):
        raise ValueError('native Drowned changed its actual after-Test body, wound policy or Stagger source')
    if impact is not None:
        from towr.domain.pc_talisman_protection import validate_native_protection
        validate_native_protection(before,effect.impact,impact.target_id)


def pc_drowned_wound_source(state,pending_roll):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    for proof in reversed(state.history):
        if type(proof) is not PcPrayerEffectProof or type(proof.effect) is not PcDrownedPrayerEffect:continue
        impact=proof.effect.impact
        if impact is not None and impact.pending_character_wound is not None:
            if _same(impact.pending_character_wound,pending_roll):return proof
    return None


def pc_drowned_pending_actor(state):
    """The real paid impact owning this still mandatory health/ACK queue."""
    if state.pending_actor_id is None:return None
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    for proof in reversed(state.history):
        if type(proof) is not PcPrayerEffectProof or type(proof.effect) is not PcDrownedPrayerEffect:continue
        if proof.effect.result.source.target_id!=state.pending_actor_id:continue
        impact=proof.effect.impact
        if impact is None:continue
        if state.pending_wound is not None:
            if (impact.pending_character_wound is not None and not state.pending
                    and _same(state.pending_wound,impact.pending_character_wound)):
                return state.pending_actor_id
        elif state.pending and any(_same(state.pending,impact.follow_ups[index:])
                for index in range(len(impact.follow_ups))):
            return state.pending_actor_id
    return None


def _pending_effect(state,effect_id,target):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    proof=next((proof for proof in reversed(state.history) if type(proof) is PcPrayerEffectProof
        and proof.id==effect_id and type(proof.effect) is PcDrownedPrayerEffect),None)
    if (proof is None or proof.effect.impact is None or proof.effect.result.source.target_id!=target
            or state.pending_actor_id!=target or state.pending_wound is not None or not state.pending):
        raise ValueError('Drowned acknowledgement lacks its actual paid target-scoped pending source')
    return proof


def _profile_decision(state,proof,change):
    if not change.defeated:return None
    if (proof.effect.impact_request.living_profile_harm is not None
            and proof.effect.impact.profile_wound.wounds_inflicted==0):return None
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,proof.effect.result.source.target_id) is not None:return None
    actor=proof.action.source_request.actor_id;target=proof.effect.result.source.target_id
    candidates=(tuple(decision for member in state.source.party for decision in member.defeat_decisions)
        +state.source.npc_defeat_decisions)
    actual=next((decision for decision in candidates if decision.attacker_id==actor and decision.target_id==target),None)
    if type(actual) is not MinionDefeatDecision or actual.gm_approved is not True:
        raise ValueError('Drowned profile defeat requires the actual causer-approved GM disposition')
    return actual


@dataclass(frozen=True,slots=True)
class PcDrownedProfileProof:
    source:PcMeleeState
    effect_id:str
    target_id:str
    change:ProfileStateChangeRequest
    decision:MinionDefeatDecision|None

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Drowned ACK retains its actual complete preceding frame')
        proof=_pending_effect(self.source,self.effect_id,self.target_id)
        impact=proof.effect.impact
        if (impact.profile_wound is None or not _same(self.change,impact.profile_wound.state_change)
                or not _same(self.source.pending[0],self.change)
                or not _same(self.decision,_profile_decision(self.source,proof,self.change))):
            raise ValueError('Drowned profile ACK changed its actual Wound or GM disposition')

    @property
    def id(self):return self.effect_id+':profile:'+self.target_id


@dataclass(frozen=True,slots=True)
class PcDrownedMinionDefeatProof:
    source:PcMeleeState
    effect_id:str
    target_id:str
    cause:MinionStaggerDefeatCause

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Drowned defeat ACK retains its actual complete preceding frame')
        proof=_pending_effect(self.source,self.effect_id,self.target_id)
        defeat=proof.effect.impact.minion_stagger_defeat
        if defeat is None or not _same(self.cause,defeat.cause) or not _same(self.source.pending[0],self.cause):
            raise ValueError('Drowned non-Wound defeat ACK replaced its actual lawful cause')

    @property
    def id(self):return self.effect_id+':minion-defeat:'+self.target_id


def expected_pc_drowned_ack(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    if state.pending_wound is not None or not state.pending:return None
    target=state.pending_actor_id
    for proof in reversed(state.history):
        if type(proof) is not PcPrayerEffectProof or type(proof.effect) is not PcDrownedPrayerEffect:continue
        impact=proof.effect.impact
        if impact is None or proof.effect.result.source.target_id!=target:continue
        if impact.profile_wound is not None and _same(state.pending[0],impact.profile_wound.state_change):
            return PcDrownedProfileProof(state,proof.id,target,impact.profile_wound.state_change,
                _profile_decision(state,proof,impact.profile_wound.state_change))
        if impact.minion_stagger_defeat is not None and _same(state.pending[0],impact.minion_stagger_defeat.cause):
            return PcDrownedMinionDefeatProof(state,proof.id,target,impact.minion_stagger_defeat.cause)
    return None


def _drowned_ack_receipt(history,ack,kind):
    from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
    if type(history) is not tuple or type(ack) is not kind:
        raise TypeError('Drowned source retains its exact preceding history and typed actual ACK')
    if not _same(ack.source.history,history) or not _same(ack,replace(ack)):
        raise ValueError('Drowned source changed its actual preceding prefix or acknowledgement')
    validate_pc_melee_state_source(ack.source)
    return _pending_effect(ack.source,ack.effect_id,ack.target_id)


def drowned_profile_receipt(history,ack):
    """Bind a W1 consequence to its real paid Prayer and accepted health ACK."""
    paid=_drowned_ack_receipt(history,ack,PcDrownedProfileProof)
    return paid,paid.effect.impact.profile_wound


def drowned_minion_receipt(history,ack):
    """The printed non-Wound defeat keeps its own paid cause, not an Attack."""
    paid=_drowned_ack_receipt(history,ack,PcDrownedMinionDefeatProof)
    return paid,paid.effect.impact.minion_stagger_defeat


def validate_pc_drowned_ack(before,proof):
    if type(proof) not in (PcDrownedProfileProof,PcDrownedMinionDefeatProof) or not _same(proof,replace(proof)):
        raise TypeError('Drowned continuation requires its canonical typed actual acknowledgement')
    expected=expected_pc_drowned_ack(before)
    if expected is None or not _same(proof,expected):raise ValueError('Drowned continuation replaced its actual pending source/frame')


def apply_pc_drowned_ack(before,proof,updates):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update,pc_companion
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    target=proof.target_id
    view=MorrPhysicalView(before,updates)
    enemy=pc_actor_npc_snapshot(view,target)
    paid=_pending_effect(before,proof.effect_id,target)
    protection=next((row for row in view.morr_protections if row.target_id==target),None)
    if type(proof) is PcDrownedMinionDefeatProof:
        from towr.domain.pc_minion_defeat_models import minion_defeat_equipment_snapshot
        dropped=minion_defeat_equipment_snapshot(enemy)
        updates.update(pc_actor_npc_update(view,target,snapshot=dropped))
        defeated=True
    else:
        defeated=proof.change.defeated
        if pc_companion(view,target) is not None:
            from towr.domain.pc_companion_effect_models import companion_profile_wound_injury
            updates.update(pc_actor_npc_update(view,target,injury=companion_profile_wound_injury(view,target,proof.change)))
        elif not defeated:
            from towr.domain.pc_npc_wound_models import (
                official_profile_wound_state,elf_merchant_profile_wound_state,
                pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state,
            )
            injury=enemy.state.injury
            for apply in (official_profile_wound_state,elf_merchant_profile_wound_state,
                    pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state):
                injury=apply(enemy.definition,injury,proof.change)
            from towr.domain.pc_npc_distraction_models import drowned_distraction_from_ack,replace_npc_distraction
            cause=drowned_distraction_from_ack(before.source,paid,proof,state=before)
            if cause is not None:
                injury=replace(injury,conditions=injury.conditions.with_condition(Condition.DISTRACTED))
                updates['npc_distractions']=replace_npc_distraction(before,before.npc_distractions,cause)
            updates.update(pc_actor_npc_update(view,target,injury=injury))
    clock=updates.get('round_state',before.round_state)
    if (defeated and target in tuple(row.entity_id for row in clock.participants)
            and target not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)):
        clock=replace(clock,excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,target))
    updates.update(round_state=clock,pending=before.pending[1:])
    if not updates['pending']:updates['pending_actor_id']=None
    if protection is not None and type(proof) is PcDrownedProfileProof:
        from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedProfileAftermath
        from towr.domain.faith_morr_death_models import append_morr_mortality
        companion=None
        if pc_companion(view,target) is not None:
            from towr.domain.pc_companion_effect_models import companion_profile
            companion=companion_profile(view,target)
        receipt=MorrDrownedProfileAftermath(paid.effect,enemy.definition,protection.state,companion)
        protection=append_morr_mortality(protection,receipt)
        updates['morr_protections']=tuple(protection if row.target_id==target else row for row in view.morr_protections)


def apply_pc_drowned_effect(before,proof,updates):
    from towr.domain.pc_prayer_projection import consume_pc_prayer_test
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    effect=proof.effect
    for test in pc_drowned_test_results(effect.result):consume_pc_prayer_test(before,updates,test)
    if effect.impact is None:return
    target=effect.result.source.target_id
    view=MorrPhysicalView(before,updates)
    if not _same(pc_actor_injury(view,target),effect.impact_request.target_state):
        raise ValueError('Drowned Stagger impact lost its actual after-Test target body')
    from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedConditions,MorrDrownedPhase
    from towr.domain.faith_morr_death_models import append_morr_mortality
    protections=list(view.morr_protections)
    for index,ledger in enumerate(protections):
        if ledger.target_id!=target:continue
        phase=(MorrDrownedPhase.BEFORE_WOUND if effect.impact.character_wound is not None
            or effect.impact.profile_wound is not None else MorrDrownedPhase.BEFORE_DEFEAT
            if effect.impact.minion_stagger_defeat is not None else MorrDrownedPhase.WITHOUT_WOUND)
        protections[index]=append_morr_mortality(ledger,MorrDrownedConditions(effect,ledger.state,phase))
        if effect.impact.profile_wound is not None:
            from towr.domain.faith_morr_death_models import MorrProfileWound
            from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
            request=profile_wound_request_for_impact(effect.impact_request,
                replace(effect.impact_request.target_state,conditions=effect.impact.stagger.state))
            protections[index]=append_morr_mortality(protections[index],MorrProfileWound(
                target,request,effect.impact.profile_wound,_profile_decision(before,proof,effect.impact.profile_wound.state_change)))
        elif effect.impact.minion_stagger_defeat is not None:
            from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedMinionDefeat
            protections[index]=append_morr_mortality(protections[index],MorrDrownedMinionDefeat(
                effect,protections[index].state))
    updates['morr_protections']=tuple(protections)
    # The original K1 roll remains pending until the ordinary Wound/Fate
    # lifecycle accepts/negates it. No Attack or extra action is constructed.
    _put_injury(before,updates,target,effect.impact.state)
    updates.update(pending=effect.impact.follow_ups,pending_wound=effect.impact.pending_character_wound,
        pending_actor_id=target if effect.impact.follow_ups or effect.impact.pending_character_wound is not None else None)


def pc_drowned_deadlines(state):
    if not getattr(state,'faith_actors',()):return ()
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    if not any(type(proof) is PcPrayerEffectProof and type(proof.effect) is PcDrownedPrayerEffect
            and proof.effect.result.successful for proof in state.history):return ()
    from towr.domain.pc_prayer_condition_models import pc_prayer_clock_events
    from towr.domain.faith_prayer_duration_models import advance_prayer_deadline
    active=[]
    for index,boundaries in pc_prayer_clock_events(state):
        proof=state.history[index]
        is_drowned=(type(proof) is PcPrayerEffectProof and type(proof.effect) is PcDrownedPrayerEffect
            and proof.effect.result.successful)
        for position,(effect,deadline) in enumerate(active):
            if deadline.expired:continue
            for boundary in boundaries:
                deadline=advance_prayer_deadline(deadline,boundary)
                if deadline.expired:break
            active[position]=(effect,deadline)
        if is_drowned:active.append((proof.effect,proof.effect.result.deadline))
    return tuple(active)


def pc_drowned_staggered_conditions(state,actor):
    if not getattr(state,'faith_actors',()):return frozenset()
    return frozenset((Condition.STAGGERED,)) if any(not deadline.expired and effect.owns_staggered
        and effect.result.source.target_id==actor for effect,deadline in pc_drowned_deadlines(state)) else frozenset()


def pc_drowned_give_ground_prohibited(state,actor):
    if not getattr(state,'faith_actors',()):return False
    from towr.domain.pc_faith_models import actor_faith
    for effect,deadline in pc_drowned_deadlines(state):
        if deadline.expired or effect.result.source.target_id!=actor:continue
        owner=actor_faith(state,effect.source.activation.actor_id)
        if owner is not None and owner.observance.benefits_active:return True
    return False


def _ordinary_stagger_sources(state,target,*,body=None):
    """Only actually applied ordinary causes; adrenaline/Recover retire them."""
    from towr.domain.pc_melee_result_models import PcAttackProof,PcAttackerStaggerProof,PcWoundCompletionProof,PcRecoverProof
    from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    from towr.domain.pc_magic_models import PcNpcMagicRecoverProof
    from towr.domain.pc_sigmar_favour_models import PcSigmarRecoveryProof
    from towr.domain.pc_innate_priest_models import PcInnateSigmarProof,PcInnateBeaconProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_prayer_rally_models import PcBeaconPrayerEffect
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof
    from towr.domain.injury_models import ProfileWoundResult
    from towr.domain.resolution_models import StaggerImpactResult
    from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleCompletionResult
    from towr.domain.faith_morr_prayer_conditions_models import DrownedOrdinaryStaggerSource
    from towr.domain.condition_models import StaggerOutcome
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
    from towr.domain.recover_models import RecoverStandardResult
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    attacks={};sources=[]
    for _,proof in bilocation_body_history(state,target,body=body):
        if (type(proof) in (PcSigmarRecoveryProof,PcInnateSigmarProof) and proof.actor_id==target
                or type(proof) is PcInnateBeaconProof and target in proof.staggered_removed):
            sources=[]
        elif type(proof) is PcAttackProof:
            attacks[proof.request.kernel_request.attack.id]=proof
            impact=proof.execution.resolution
            if (proof.request.target_id==target and impact.stagger is not None
                    and impact.stagger.outcome is StaggerOutcome.CONDITION_ADDED):
                sources.append(DrownedOrdinaryStaggerSource(proof,target))
            if (proof.request.target_id==target and impact.profile_wound is not None
                    and impact.profile_wound.wounds_inflicted):sources=[]
        elif type(proof) is PcAttackerStaggerProof:
            attack=attacks.get(proof.source.attack_id)
            if attack is not None and attack.request.actor_id==target and not attack.request.kernel_request.attack.attacker_is_staggered:
                sources.append(DrownedOrdinaryStaggerSource(attack,target,proof))
        elif (type(proof) is PcWoundCompletionProof and proof.completion.source_request.roll.source_request.target_id==target
                and proof.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED):
            sources=[]
        elif (type(proof) is PcWeaponHazardCompletionProof
                and proof.completion.source_request.roll.source_request.target_id==target
                and proof.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED):sources=[]
        elif (type(proof) is PcWeaponHazardProof and proof.request.actor_id==target
                and proof.result.profile_wound is not None and proof.result.profile_wound.wounds_inflicted):sources=[]
        elif type(proof) is PcBitterStaggerProof and proof.request.target_id==target:
            if proof.result.profile_wound is not None and proof.result.profile_wound.wounds_inflicted:sources=[]
        elif type(proof) is PcMagicEffectProof and proof.task.target_id==target:
            result=proof.result
            profile=result.profile_wound if type(result) is StaggerImpactResult else result
            if (type(profile) is ProfileWoundResult and profile.wounds_inflicted
                    or type(result) is FixedCharacterWoundLifecycleCompletionResult):sources=[]
        elif type(proof) in (PcRecoverProof,PcNpcChampionRecoverProof,PcNpcShieldRecoverProof,PcNpcMagicRecoverProof):
            resolution=proof.execution.resolution if type(proof) is PcNpcMagicRecoverProof else proof.result.resolution
            if type(resolution) is RecoverStandardResult and any(change.entity_id==target
                    and Condition.STAGGERED in change.removed_conditions for change in resolution.condition_changes):sources=[]
        elif type(proof) is PcPrayerEffectProof:
            if type(proof.effect) is PcBeaconPrayerEffect and target in proof.effect.result.selected_staggered_ids:sources=[]
            elif (type(proof.effect) is PcDrownedPrayerEffect and proof.effect.result.source.target_id==target
                    and proof.effect.impact is not None and proof.effect.impact.profile_wound is not None
                    and proof.effect.impact.profile_wound.wounds_inflicted):sources=[]
    return tuple(sources)


def refresh_pc_drowned_conditions(before,proof,updates):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedOngoing,MorrDrownedExpiry
    from towr.domain.faith_morr_death_models import append_morr_mortality
    view=MorrPhysicalView(before,updates)
    current=pc_drowned_deadlines(view)
    if not current:return
    prior={effect.source.activation.instance_id:deadline for effect,deadline in pc_drowned_deadlines(before)}
    for effect,deadline in current:
        target=effect.result.source.target_id;identity=effect.source.activation.instance_id
        view=MorrPhysicalView(before,updates)
        injury=pc_actor_injury(view,target)
        ledger=next((row for row in view.morr_protections if row.target_id==target),None)
        if deadline.expired:
            if identity in prior and prior[identity].expired:continue
            ordinary=_ordinary_stagger_sources(view,target)
            others=tuple((other,clock) for other,clock in current if not clock.expired and other.owns_staggered
                and other.result.source.target_id==target and other.source.activation.instance_id!=identity)
            receipt=MorrDrownedExpiry(effect,deadline,injury,ordinary,others)
        else:
            if not effect.owns_staggered or injury.conditions.has(Condition.STAGGERED):continue
            if _confirmed_dead(view,target,injury) and updates.get('pending_actor_id')!=target:continue
            receipt=MorrDrownedOngoing(effect,deadline,injury,
                identity+':retention:'+str(len(view.history)))
        # An unresolved raw roll has not registered its Wound in the ledger.
        # Its existing pre-Wound cause is retained; the body's Condition may
        # already be observed by the same actual completion/Fate request.
        if ledger is not None and _same(ledger.state,injury):
            ledger=append_morr_mortality(ledger,receipt)
            updates['morr_protections']=tuple(ledger if row.target_id==target else row for row in view.morr_protections)
        _put_injury(before,updates,target,receipt.state)

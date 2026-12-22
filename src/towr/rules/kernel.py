from __future__ import annotations

from towr.domain.talisman_protection_models import (
    RecordedTalismanProtection, roll_talisman_protection,
)

from dataclasses import replace
from typing import Protocol

from towr.domain.attack_models import (
    AttackOutcome,
    AttackResult,
    ConditionAfterGiveGroundSpec,
    ConditionOnGiveGroundOrWoundSpec,
    ConditionOnHitSpec,
    ConditionImpactSpec,
    DamageImpactSpec,
    HazardImpactSpec,
    ImpactOutcome,
    MissConsequence,
    NearbyTargetsStaggerSpec,
    ProneBeforeGiveGroundSpec,
)
from towr.domain.condition_models import (
    Condition,
    ConditionApplicationRequest,
    ConditionState,
)
from towr.domain.bilocation_impact_models import BilocationHarm, BilocationImpactReveal
from towr.domain.brawn_impact_models import (
    BrawnDisplacementImpactSpec, BrawnDisplacementImpactResult, BrawnDisplacementRequest,
)
from towr.domain.injury_models import (
    CharacterInjuryState,
    CharacterWoundRequest,
    CharacterWoundType,
    MonstrosityImpactRequest,
    ProfileInjuryState,
    ProfileDecapitationCause,
    ProfileNpcType,
    ProfileWoundRequest,
)
from towr.domain.resolution_models import (
    AttackerStaggerRequest,
    ConsumeWoundNegationRequest,
    ConditionImpactResult,
    FollowUpRequest,
    HazardExposureRequest,
    HazardImpactResult,
    KernelAttackRequest,
    MonstrosityReactionRequest,
    NearbyTargetsStaggerRequest,
    ReplacementImpactResult,
    ResolutionResult,
    StaggerImpactRequest,
    TargetInjuryPolicy,
    condition_forces_wound,
)
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionResult,
    CharacterWoundLifecycleOutcome,
    CharacterWoundLifecycleRollRequest,
)
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
from towr.domain.familiar_wound_interception_models import FAMILIAR_COMBATANT_RULE_ID
from towr.rules.attack_resolution import resolve_attack
from towr.rules.condition_effect_resolution import (
    resolve_condition_application,
)
from towr.rules.dice import RandomSource
from towr.rules.injury_resolution import (
    WoundDecisionProvider,
    resolve_profile_wound,
    profile_wound_request_for_impact,
)
from towr.rules.hazard_resolution import resolve_hazard_exposure_application
from towr.rules.monstrosity_resolution import (
    MonstrosityDecisionProvider,
    resolve_monstrosity_impact,
)
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.stagger_resolution import StaggerDecisionProvider
from towr.rules.test_resolution import TestDecisionProvider
from towr.rules.wound_lifecycle_resolution import (
    roll_character_wound_lifecycle,
)


class ResolutionDecisionProvider(
    TestDecisionProvider,
    StaggerDecisionProvider,
    WoundDecisionProvider,
    MonstrosityDecisionProvider,
    Protocol,
):
    pass


def resolve_kernel_attack(
    request: KernelAttackRequest,
    rng: RandomSource,
    *,
    decisions: ResolutionDecisionProvider | None = None,
) -> ResolutionResult:
    if (request.minion_stagger_defeat is not None or request.first_stagger_wound is not None
            or request.bilocation_target is not None
            or request.living_profile_harm is not None):
        replace(request)
    attack = resolve_attack(request.attack, rng, decisions=decisions)
    return _resolve_kernel_attack_after_test(request, attack, rng, decisions=decisions)


def _resolve_kernel_attack_after_test(
    request: KernelAttackRequest,
    attack: AttackResult,
    rng: RandomSource,
    *,
    decisions: ResolutionDecisionProvider | None = None,
) -> ResolutionResult:
    """Continue an already completed Attack; the bound caller owns its proof.

    ADR-0056 uses this private seam only after validating the selected Protection
    and consuming its pre-Test Crushed Rib. It never rolls either Test again.
    """
    from towr.domain.swarm_models import (is_swarm_injury, complete_swarm_progress,
        SwarmExterminationImpactSpec, SWARM_RULE_ID, swarm_direct_defeat, SwarmDefeatKind)
    if type(request.attack.impact_spec) is SwarmExterminationImpactSpec:
        from towr.domain.exacting_test_models import ExactingTestContributionRequest
        from towr.rules.exacting_test_resolution import complete_exacting_test_contribution
        spec = request.attack.impact_spec
        contribution = complete_exacting_test_contribution(ExactingTestContributionRequest(
            request.id+':extermination',request.target_state.swarm_progress,spec.actor_id,
            request.attack.attacker_test),attack.attacker_test)
        return ResolutionResult(request.id,attack,None,complete_swarm_progress(request.target_state,contribution),
            None,None,None,None,None,(),swarm_extermination=contribution,
            applied_secondary_rule_ids=(spec.rule_id,))
    if is_swarm_injury(request.target_state) and attack.outcome is AttackOutcome.HIT:
        from towr.domain.pc_hail_arrow_models import is_hail_impact
        kind = SwarmDefeatKind.ZONE_ATTACK if is_hail_impact(attack.impact_spec) else None
        if kind is not None:
            return ResolutionResult(request.id,attack,None,swarm_direct_defeat(request.target_state,request.id,kind),
                None,None,None,None,None,(),applied_secondary_rule_ids=(SWARM_RULE_ID+':zone_attack',))
        # A non-exterminating physical or magical single-target attack cannot
        # take away individual Wounds or Conditions from a Swarm. Hazard
        # attacks still retain their genuine avoidance continuation.
        if not isinstance(attack.impact_spec,HazardImpactSpec):
            return ResolutionResult(request.id,attack,None,request.target_state,None,None,None,None,None,(),
                applied_secondary_rule_ids=(SWARM_RULE_ID+':wound-immunity',))
    if attack.outcome is AttackOutcome.MISS:
        follow_ups = ()
        if attack.miss_consequence is MissConsequence.STAGGER_ATTACKER:
            follow_ups = (AttackerStaggerRequest(attack_id=request.attack.id),)
        return ResolutionResult(
            request_id=request.id,
            attack=attack,
            replacement_impact=None,
            target_state=request.target_state,
            stagger=None,
            character_wound=None,
            wound_effect=None,
            profile_wound=None,
            monstrosity_impact=None,
            follow_ups=follow_ups,
        )

    from towr.domain.gullet_models import GulletImpactSpec
    if type(attack.impact_spec) is GulletImpactSpec:
        if attack.impact_spec!=request.attack.impact_spec:
            raise ValueError('Swallow Whole changed its actual successful Attack')
        return ResolutionResult(request.id,attack,None,request.target_state,None,None,None,None,None,(),
            applied_secondary_rule_ids=(attack.impact_spec.rule_id,))

    effective_request, applied_secondary_rule_ids = (
        _apply_pre_stagger_secondary(request)
    )
    from towr.domain.giant_models import GiantThrowImpactSpec
    if type(attack.impact_spec) is GiantThrowImpactSpec:
        result=_resolve_wound(effective_request,attack,effective_request.target_state,rng,decisions)
    elif isinstance(attack.impact_spec, BrawnDisplacementImpactSpec):
        if (type(attack.impact_spec) is not BrawnDisplacementImpactSpec
                or attack.impact_spec != request.attack.impact_spec
                or attack.request_id != request.attack.id):
            raise ValueError('Brawn displacement changed its real successful Attack/source')
        pending = BrawnDisplacementRequest(request.id, request.attack.id,
            attack.impact_spec, request.target_id)
        result = ResolutionResult(request.id, attack, BrawnDisplacementImpactResult(pending),
            effective_request.target_state, None, None, None, None, None, (pending,))
    elif isinstance(attack.impact_spec, ConditionImpactSpec):
        result = _resolve_condition_impact(
            effective_request,
            attack,
            attack.impact_spec,
            rng,
            decisions,
        )
    elif isinstance(attack.impact_spec, HazardImpactSpec):
        result = _resolve_hazard_impact(
            effective_request,
            attack,
            attack.impact_spec,
        )
    else:
        assert isinstance(attack.impact_spec, DamageImpactSpec)
        assert attack.damage is not None
        assert attack.effective_resilience is not None
        if condition_forces_wound(effective_request, attack):
            result = _resolve_wound(
                effective_request,
                attack,
                effective_request.target_state,
                rng,
                decisions,
            )
        elif effective_request.target_policy is TargetInjuryPolicy.MONSTROSITY or effective_request.mounted_monstrosity is not None:
            result = _resolve_monstrosity(
                effective_request,
                attack,
                rng,
                decisions,
            )
        elif attack.impact is ImpactOutcome.WOUND:
            result = _resolve_wound(
                effective_request,
                attack,
                effective_request.target_state,
                rng,
                decisions,
            )
        else:
            result = _resolve_stagger_impact(
                effective_request,
                attack,
                effective_request.target_state,
                rng,
                decisions,
            )
    return _apply_post_hit_secondary(
        effective_request,
        result,
        applied_secondary_rule_ids,
    )


def _apply_pre_stagger_secondary(
    request: KernelAttackRequest,
) -> tuple[KernelAttackRequest, tuple[str, ...]]:
    state = request.target_state
    applied_rule_ids: list[str] = []
    for effect in request.attack.secondary_effects:
        if not isinstance(effect, ProneBeforeGiveGroundSpec):
            continue
        if (
            request.target_policy is TargetInjuryPolicy.MONSTROSITY
            and not effect.affects_monstrosities
        ):
            continue
        state = _with_conditions(
            state,
            state.conditions.with_condition(Condition.PRONE),
        )
        applied_rule_ids.append(effect.rule_id)
    if not applied_rule_ids:
        return request, ()
    permission=request.living_profile_harm
    if permission is not None and state!=request.target_state:
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        permission=MorrProfileHarmPermission(permission.ledger,permission.source_id,pre_stagger_source=request)
    return (
        replace(request, target_state=state,living_profile_harm=permission),
        tuple(applied_rule_ids),
    )


class _RecordedProfileImpactChoices(RecordedTalismanProtection):
    """Re-admit stored choices; never make a new tactical decision."""

    def intercept_familiar_wound(self,*,request):
        from towr.domain.familiar_wound_interception_models import validate_familiar_wound_interception
        receipt=self.result.familiar_destruction
        if receipt is not None:validate_familiar_wound_interception(request,receipt)
        return receipt

    def defer_character_wound(self, *, request):
        deferred = self.result.deferred_character_wound
        if deferred is not None and deferred.source_request != request:
            raise ValueError('recorded deferred Wound changed source')
        return deferred is not None

    def choose_wound_negation(self, **_):
        return None if self.result.character_wound is None else self.result.character_wound.negated_by_rule_id

    def choose_profile_wound_negation(self,**_):
        if self.result.profile_wound is None:raise ValueError('profile impact lost its actual Wound result')
        return self.result.profile_wound.negated_by_rule_id

    def choose_repeated_stagger(self,**_):
        if self.result.stagger is None:raise ValueError('profile impact lost its actual Staggered choice')
        return self.result.stagger.selected_choice

    def choose_monstrosity_impact(self,**_):
        if self.result.monstrosity_impact is None:raise ValueError('profile impact lost its actual Monstrosity choice')
        return self.result.monstrosity_impact.selected_choice


class _NoProfileImpactDice:
    def randint(self,*_):raise ValueError('a completed profile impact cannot invent another random roll')


def profile_wound_request_for_kernel(request:KernelAttackRequest,result:ResolutionResult)->ProfileWoundRequest:
    """Recover one actual profile source and validate its completed impact.

    This uses the actual completed Attack/Test witnesses and stored choices;
    it does not reroll Tests or reselect tactics. The native owner still admits
    those raw Test traces against its actual combat/action history.
    """
    from towr.domain.injury_models import ProfileWoundResult,validate_profile_wound_result_provenance
    from towr.domain.wound_expiry_models import _exact,_readmit_children
    from towr.rules.attack_resolution import _resolve_attack_after_tests
    if (type(request) is not KernelAttackRequest or type(result) is not ResolutionResult
            or type(result.attack) is not AttackResult
            or type(request.target_state) is not ProfileInjuryState or type(result.profile_wound) is not ProfileWoundResult):
        raise TypeError('profile Wound source requires its exact complete Kernel and actual profile result')
    _readmit_children(request);_readmit_children(result)
    attack=_resolve_attack_after_tests(request.attack,result.attack.attacker_test,result.attack.defender_test)
    if attack!=result.attack:raise ValueError('profile Wound changed its actual completed Attack')
    _exact(result.attack,attack)
    expected=_resolve_kernel_attack_after_test(request,result.attack,_NoProfileImpactDice(),
        decisions=_RecordedProfileImpactChoices(result))
    if expected!=result:raise ValueError('profile Wound changed its actual complete Kernel impact')
    _exact(result,expected)
    prepared,_=_apply_pre_stagger_secondary(request)
    state=prepared.target_state
    if result.stagger is not None:state=replace(state,conditions=result.stagger.state)
    elif result.monstrosity_impact is not None:state=result.monstrosity_impact.state
    wound=profile_wound_request_for_impact(prepared,state)
    validate_profile_wound_result_provenance(wound,result.profile_wound)
    return wound


def _apply_post_hit_secondary(
    request: KernelAttackRequest,
    result: ResolutionResult,
    applied_rule_ids: tuple[str, ...],
) -> ResolutionResult:
    follow_ups = list(result.follow_ups)
    state = result.target_state
    condition_applications = list(result.condition_applications)
    condition_on_hit_rule_ids: list[str] = []
    for effect in request.attack.secondary_effects:
        if not isinstance(effect, ConditionOnHitSpec):
            continue
        application = resolve_condition_application(
            ConditionApplicationRequest(
                id=f"{request.id}:{effect.rule_id}:on-hit-condition",
                state=state.conditions,
                condition=effect.condition,
                source_rule_id=effect.rule_id,
                classification=effect.classification,
                immunities=request.target_effect_immunities,
            )
        )
        state = _with_conditions(
            state,
            application.state,
        )
        condition_applications.append(application)
        condition_on_hit_rule_ids.extend(application.applied_rule_ids)
    outcome_condition_rule_ids: list[str] = []
    wound_accepted = _wound_was_accepted(result)
    stagger_applied = (
        result.stagger is not None and not result.stagger.wound_requested and not result.stagger.gave_ground
        or result.monstrosity_impact is not None and result.monstrosity_impact.staggered_applied
    )
    if wound_accepted or stagger_applied:
        for effect in request.attack.secondary_effects:
            if not isinstance(effect, ConditionOnGiveGroundOrWoundSpec):
                continue
            if not wound_accepted and not effect.also_when_staggered:
                continue
            if any(
                application.source_rule_id == effect.rule_id
                for application in result.condition_applications
            ):
                continue
            application = resolve_condition_application(
                ConditionApplicationRequest(
                    id=f"{request.id}:{effect.rule_id}:outcome-condition",
                    state=state.conditions,
                    condition=effect.condition,
                    source_rule_id=effect.rule_id,
                    classification=effect.classification,
                    immunities=request.target_effect_immunities,
                )
            )
            state = _with_conditions(
                state,
                application.state,
            )
            condition_applications.append(application)
            outcome_condition_rule_ids.extend(application.applied_rule_ids)
    rule_ids = [
        *applied_rule_ids,
        *condition_on_hit_rule_ids,
        *outcome_condition_rule_ids,
        *result.applied_secondary_rule_ids,
    ]
    for effect in request.attack.secondary_effects:
        if not isinstance(effect, NearbyTargetsStaggerSpec):
            continue
        follow_ups.append(
            NearbyTargetsStaggerRequest(
                resolution_id=request.id,
                rule_id=effect.rule_id,
            )
        )
        rule_ids.append(effect.rule_id)
    if not rule_ids:
        return result
    return replace(
        result,
        target_state=state,
        follow_ups=tuple(follow_ups),
        applied_secondary_rule_ids=tuple(dict.fromkeys(rule_ids)),
        condition_applications=tuple(condition_applications),
    )


def stagger_impact_request_for_kernel(request: KernelAttackRequest,
        state: CharacterInjuryState | ProfileInjuryState) -> StaggerImpactRequest:
    """The actual impact source, reusable by a continuation of its chosen price."""
    return StaggerImpactRequest(
        id=request.id, target_id=request.target_id, target_policy=request.target_policy,
        target_state=state, can_target_leave_zone=request.can_target_leave_zone,
        target_has_given_ground_this_round=request.target_has_given_ground_this_round,
        wound_dice_modifiers=request.wound_dice_modifiers,
        wound_negation_options=request.wound_negation_options,
        additional_profile_wounds=request.additional_profile_wounds,
        after_give_ground_effects=tuple(effect for effect in request.attack.secondary_effects
            if isinstance(effect, ConditionAfterGiveGroundSpec)),
        give_ground_or_wound_effects=tuple(effect for effect in request.attack.secondary_effects
            if isinstance(effect, ConditionOnGiveGroundOrWoundSpec)),
        target_effect_immunities=request.target_effect_immunities,
        minion_stagger_defeat=request.minion_stagger_defeat,
        first_stagger_wound=request.first_stagger_wound,
        must_choose_wound=request.must_choose_wound,
        fixed_character_wound=request.fixed_character_wound,
        living_profile_harm=request.living_profile_harm,
        bilocation_target=request.bilocation_target,
    )


def _resolve_stagger_impact(
    request: KernelAttackRequest,
    attack: AttackResult,
    state: CharacterInjuryState | ProfileInjuryState,
    rng: RandomSource,
    decisions: ResolutionDecisionProvider | None,
    *,
    replacement_impact: ReplacementImpactResult | None = None,
) -> ResolutionResult:
    impact = resolve_stagger_impact(
        stagger_impact_request_for_kernel(request,state),
        rng,
        decisions=decisions,
    )
    return ResolutionResult(
        request_id=request.id,
        attack=attack,
        replacement_impact=replacement_impact,
        target_state=impact.state,
        stagger=impact.stagger,
        character_wound=impact.character_wound,
        wound_effect=impact.wound_effect,
        profile_wound=impact.profile_wound,
        monstrosity_impact=None,
        follow_ups=impact.follow_ups,
        applied_secondary_rule_ids=impact.applied_rule_ids,
        condition_applications=impact.condition_applications,
        pending_character_wound=impact.pending_character_wound,
        deferred_character_wound=impact.deferred_character_wound,
        familiar_destruction=impact.familiar_destruction,
        deferred_wound_conditions=impact.deferred_wound_conditions,
        deferred_wound_condition_immunities=(
            impact.deferred_wound_condition_immunities
        ),
        minion_stagger_defeat=impact.minion_stagger_defeat,
        bilocation_reveal=impact.bilocation_reveal,
        talisman_protection=impact.talisman_protection,
    )


def _resolve_condition_impact(
    request: KernelAttackRequest,
    attack: AttackResult,
    spec: ConditionImpactSpec,
    rng: RandomSource,
    decisions: ResolutionDecisionProvider | None,
) -> ResolutionResult:
    state = request.target_state
    application = resolve_condition_application(
        ConditionApplicationRequest(
            id=f"{request.id}:condition-impact",
            state=state.conditions,
            condition=spec.condition,
            source_rule_id=spec.rule_id,
            classification=spec.classification,
            immunities=request.target_effect_immunities,
        )
    )
    result = ConditionImpactResult(application=application)
    if application.blocked:
        return ResolutionResult(
            request_id=request.id,
            attack=attack,
            replacement_impact=result,
            target_state=state,
            stagger=None,
            character_wound=None,
            wound_effect=None,
            profile_wound=None,
            monstrosity_impact=None,
            follow_ups=(),
            condition_applications=(application,),
        )
    if spec.condition is Condition.STAGGERED:
        resolved = _resolve_stagger_impact(
            request,
            attack,
            state,
            rng,
            decisions,
            replacement_impact=result,
        )
        return replace(
            resolved,
            condition_applications=(
                application,
                *resolved.condition_applications,
            ),
        )

    updated_state = _with_conditions(
        state,
        application.state,
    )
    return ResolutionResult(
        request_id=request.id,
        attack=attack,
        replacement_impact=result,
        target_state=updated_state,
        stagger=None,
        character_wound=None,
        wound_effect=None,
        profile_wound=None,
        monstrosity_impact=None,
        follow_ups=(),
        condition_applications=(application,),
    )


def _resolve_hazard_impact(
    request: KernelAttackRequest,
    attack: AttackResult,
    spec: HazardImpactSpec,
) -> ResolutionResult:
    exposure = HazardExposureRequest.from_spec(request.id, spec)
    application = resolve_hazard_exposure_application(
        exposure,
        request.target_effect_immunities,
    )
    return ResolutionResult(
        request_id=request.id,
        attack=attack,
        replacement_impact=HazardImpactResult(exposure, application),
        target_state=request.target_state,
        stagger=None,
        character_wound=None,
        wound_effect=None,
        profile_wound=None,
        monstrosity_impact=None,
        follow_ups=() if application.blocked else (exposure,),
    )


def _resolve_wound(
    request: KernelAttackRequest,
    attack: AttackResult,
    state: CharacterInjuryState | ProfileInjuryState,
    rng: RandomSource,
    decisions: ResolutionDecisionProvider | None,
) -> ResolutionResult:
    protection = None
    if isinstance(state, CharacterInjuryState) or request.bilocation_target is not None:
        protection = roll_talisman_protection(request.id + ':wound', request.target_id, 1, rng, decisions)
        if protection is not None and protection.prevented:
            return ResolutionResult(request.id, attack, None, state, None, None, None, None, None, (),
                talisman_protection=protection)
    if request.bilocation_target is not None:
        reveal = BilocationImpactReveal(request.id, request.bilocation_target, BilocationHarm.WOUND)
        return ResolutionResult(request.id, attack, None, state, None, None, None, None, None, (),
            bilocation_reveal=reveal, talisman_protection=protection)
    follow_ups: list[FollowUpRequest] = []
    if request.target_policy in {
        TargetInjuryPolicy.PLAYER,
        TargetInjuryPolicy.CHAMPION,
    }:
        assert isinstance(state, CharacterInjuryState)
        subject_type = (
            CharacterWoundType.PLAYER
            if request.target_policy is TargetInjuryPolicy.PLAYER
            else CharacterWoundType.CHAMPION
        )
        pending = roll_character_wound_lifecycle(
            CharacterWoundLifecycleRollRequest(
                id=f"{request.id}:wound-lifecycle",
                target_id=request.target_id,
                wound=CharacterWoundRequest(
                    id=f"{request.id}:wound",
                    state=state,
                    subject_type=subject_type,
                    dice_modifiers=request.wound_dice_modifiers,
                    negation_options=request.wound_negation_options,
                    fixed_entry=request.fixed_character_wound,
                ),
            ),
            rng,
            decisions=decisions,
        )
        if type(pending) is FamiliarDestructionResult:
            return ResolutionResult(request.id,attack,None,state,None,None,None,None,None,(),
                familiar_destruction=pending,applied_secondary_rule_ids=(FAMILIAR_COMBATANT_RULE_ID,),
                talisman_protection=protection)
        if isinstance(pending, DeferredCharacterWound):
            return ResolutionResult(
                request_id=request.id,
                attack=attack,
                replacement_impact=None,
                target_state=state,
                stagger=None,
                character_wound=None,
                wound_effect=None,
                profile_wound=None,
                monstrosity_impact=None,
                follow_ups=(pending,),
                deferred_character_wound=pending,
                talisman_protection=protection,
                deferred_wound_conditions=tuple(
                    effect for effect in request.attack.secondary_effects
                    if isinstance(effect, ConditionOnGiveGroundOrWoundSpec)
                ),
                deferred_wound_condition_immunities=request.target_effect_immunities,
            )
        wound = pending.wound_result
        if wound.negated_by_rule_id is not None:
            follow_ups.append(
                ConsumeWoundNegationRequest(
                    resolution_id=request.id,
                    rule_id=wound.negated_by_rule_id,
                )
            )
        return ResolutionResult(
            request_id=request.id,
            attack=attack,
            replacement_impact=None,
            target_state=wound.state,
            stagger=None,
            character_wound=wound,
            wound_effect=None,
            profile_wound=None,
            monstrosity_impact=None,
            follow_ups=tuple(follow_ups),
            pending_character_wound=pending,
            talisman_protection=protection,
            deferred_wound_conditions=tuple(
                effect
                for effect in request.attack.secondary_effects
                if isinstance(effect, ConditionOnGiveGroundOrWoundSpec)
            ) if wound.wound_accepted else (),
            deferred_wound_condition_immunities=(
                request.target_effect_immunities
                if wound.wound_accepted
                else ()
            ),
        )

    assert isinstance(state, ProfileInjuryState)
    wound = resolve_profile_wound(profile_wound_request_for_impact(request,state),rng,decisions=decisions)
    if wound.negated_by_rule_id is not None:
        follow_ups.append(ConsumeWoundNegationRequest(request.id, wound.negated_by_rule_id))
    if wound.wounds_inflicted > 0:
        follow_ups.append(wound.state_change)
    return ResolutionResult(
        request_id=request.id,
        attack=attack,
        replacement_impact=None,
        target_state=wound.state,
        stagger=None,
        character_wound=None,
        wound_effect=None,
        profile_wound=wound,
        monstrosity_impact=None,
        follow_ups=tuple(follow_ups),
        familiar_destruction=wound.familiar_destruction,
    )


def _resolve_monstrosity(
    request: KernelAttackRequest,
    attack: AttackResult,
    rng: RandomSource,
    decisions: ResolutionDecisionProvider | None,
) -> ResolutionResult:
    assert isinstance(request.target_state, ProfileInjuryState) or request.mounted_monstrosity is not None
    assert attack.damage is not None
    assert attack.effective_resilience is not None
    impact = resolve_monstrosity_impact(
        MonstrosityImpactRequest(
            id=f"{request.id}:monstrosity-impact",
            state=request.target_state,
            damage=attack.damage,
            resilience=attack.effective_resilience,
        ),
        decisions=decisions,
    )
    if impact.reaction_requested:
        mounted=request.mounted_monstrosity
        reaction=request.monstrosity_reaction if mounted is None else mounted.reaction
        assert reaction is not None
        return ResolutionResult(
            request_id=request.id,
            attack=attack,
            replacement_impact=None,
            target_state=impact.state,
            stagger=None,
            character_wound=None,
            wound_effect=None,
            profile_wound=None,
            monstrosity_impact=impact,
            follow_ups=(
                MonstrosityReactionRequest(
                    resolution_id=request.id,
                    reaction=reaction,
                    additional_profile_wounds=(
                        request.additional_profile_wounds if mounted is None else ()
                    ),
                    give_ground_or_wound_effects=tuple(
                        effect
                        for effect in request.attack.secondary_effects
                        if isinstance(
                            effect,
                            ConditionOnGiveGroundOrWoundSpec,
                        )
                    ),
                    target_effect_immunities=(
                        request.target_effect_immunities if mounted is None else mounted.immunities
                    ),
                    wound_negation_options=request.wound_negation_options if mounted is None else mounted.wound_negation_options,
                    target_id=request.target_id if mounted is None else mounted.body_id,
                ),
            ),
        )
    if impact.wound_requested:
        result = _resolve_wound(
            request,
            attack,
            impact.state,
            rng,
            decisions,
        )
        return replace(result,monstrosity_impact=impact)

    return ResolutionResult(
        request_id=request.id,
        attack=attack,
        replacement_impact=None,
        target_state=impact.state,
        stagger=None,
        character_wound=None,
        wound_effect=None,
        profile_wound=None,
        monstrosity_impact=impact,
        follow_ups=(),
    )


def apply_kernel_character_wound_completion(
    result: ResolutionResult,
    completion: CharacterWoundLifecycleCompletionResult,
) -> ResolutionResult:
    """Commit a pending Wound and then Wound-dependent attack effects."""
    if result.pending_character_wound is None:
        raise ValueError("kernel result has no pending character Wound")
    if completion.source_request.roll != result.pending_character_wound:
        raise ValueError("Wound completion belongs to another kernel result")
    if completion.previous_state != result.target_state:
        raise ValueError("kernel Wound completion used a stale target state")
    follow_ups = list(result.follow_ups)
    if completion.wound_effect is not None:
        follow_ups.extend(completion.wound_effect.follow_ups)
    state = completion.state
    applications = list(result.condition_applications)
    applied_rule_ids: list[str] = []
    if completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED:
        for effect in result.deferred_wound_conditions:
            application = resolve_condition_application(
                ConditionApplicationRequest(
                    id=(
                        f"{result.request_id}:{effect.rule_id}:"
                        "outcome-condition"
                    ),
                    state=state.conditions,
                    condition=effect.condition,
                    source_rule_id=effect.rule_id,
                    classification=effect.classification,
                    immunities=(
                        result.deferred_wound_condition_immunities
                    ),
                )
            )
            state = _with_conditions(state, application.state)
            applications.append(application)
            applied_rule_ids.extend(application.applied_rule_ids)
    return replace(
        result,
        target_state=state,
        wound_effect=completion.wound_effect,
        follow_ups=tuple(follow_ups),
        applied_secondary_rule_ids=tuple(
            dict.fromkeys(
                (*result.applied_secondary_rule_ids, *applied_rule_ids)
            )
        ),
        condition_applications=tuple(applications),
        pending_character_wound=None,
        deferred_wound_conditions=(),
        deferred_wound_condition_immunities=(),
        character_wound_completion=completion,
    )


def _with_conditions(
    state: CharacterInjuryState | ProfileInjuryState,
    conditions: ConditionState,
) -> CharacterInjuryState | ProfileInjuryState:
    if isinstance(state, CharacterInjuryState):
        return CharacterInjuryState(
            wounds=state.wounds,
            conditions=conditions,
            active_wound_effects=state.active_wound_effects,
            dead=state.dead,
        )
    return ProfileInjuryState(
        wounds=state.wounds,
        wound_limit=state.wound_limit,
        conditions=conditions,
        defeated=state.defeated,
        defeat_cause=state.defeat_cause,
    )


def _wound_was_accepted(result: ResolutionResult) -> bool:
    if result.character_wound is not None:
        return (
            result.pending_character_wound is None
            and result.character_wound.wound_accepted
        )
    if result.profile_wound is not None:
        return result.profile_wound.wounds_inflicted > 0
    return False

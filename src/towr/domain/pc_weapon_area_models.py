"""Actual Oil/Blast victims and mandatory fire Hazards, PG96/122.

The Attack freezes geometry. Each exposed creature then owns its real Test,
Wound and Fate window; no second combat action or synthetic Damage is added.
"""
from __future__ import annotations
from towr.domain.injury_models import injury_is_defeated

from dataclasses import dataclass, field, replace

from towr.domain.attack_models import AttackOutcome, HazardImpactSpec
from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.condition_models import Condition, ConditionApplicationRequest, ConditionApplicationResult
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundRequest, CharacterWoundType, ProfileInjuryState, WoundDiceModifier,
    ProfileNpcType, ProfileStateChangeRequest, ProfileWoundResult, WoundNegationOption,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState, battlefield_range
from towr.domain.pc_actor_models import (
    pc_active_actor_ids, pc_actor_injury, pc_actor_npc_snapshot, pc_actor_npc_update,
    pc_actor_side, pc_companion,
)
from towr.domain.resolution_models import (
    HazardExposureRequest, HazardResolutionRequest, HazardResolutionResult, TargetInjuryPolicy,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill, TestRequest, TestResult
from towr.domain.turn_models import CombatRoundState
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_impact_preparation import OIL_IMPACT_RULE_ID, BLAST_IMPACT_RULE_ID
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest, CharacterWoundLifecycleCompletionResult,
)

ABLAZE_HAZARD_RULE_ID = 'RULE-HEALTH-008:ablaze-hazard'


def expected_area_primary_resolution(kernel, attack):
    from towr.domain.pc_hit_condition_models import pc_pre_stagger_target,expected_pc_hit_target
    from towr.domain.resolution_models import ResolutionResult,ConditionImpactResult,AttackerStaggerRequest
    from towr.domain.attack_models import MissConsequence
    from towr.domain.weapon_impact_preparation import is_blast_impact,is_oil_impact
    target,rules=pc_pre_stagger_target(kernel,attack.outcome)
    if attack.outcome is AttackOutcome.MISS:
        return ResolutionResult(kernel.id,attack,None,target,None,None,None,None,None,
            (AttackerStaggerRequest(kernel.attack.id),) if attack.miss_consequence is MissConsequence.STAGGER_ATTACKER else (),
            applied_secondary_rule_ids=rules)
    if is_blast_impact(kernel.attack.impact_spec):
        from towr.rules.kernel import _resolve_hazard_impact
        result=_resolve_hazard_impact(replace(kernel,target_state=target),attack,kernel.attack.impact_spec)
        after,applications,rules=expected_pc_hit_target(kernel,attack.outcome,result.target_state)
        return replace(result,target_state=after,condition_applications=applications,applied_secondary_rule_ids=rules)
    if not is_oil_impact(kernel.attack.impact_spec):
        raise ValueError('area primary requires its exact Oil/Blast source')
    application=resolve_condition_application(ConditionApplicationRequest(kernel.id+':condition-impact',
        target.conditions,Condition.ABLAZE,OIL_IMPACT_RULE_ID,immunities=kernel.target_effect_immunities))
    after,applications,rules=expected_pc_hit_target(kernel,attack.outcome,replace(target,conditions=application.state))
    return ResolutionResult(kernel.id,attack,ConditionImpactResult(application),
        after,None,None,None,None,None,(),
        condition_applications=(application,*applications),applied_secondary_rule_ids=rules)


def _same(actual, expected, message):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if actual != expected:
        raise ValueError(message)
    validate_pc_melee_source_types(actual, expected)


def _injury(state, actor):
    return pc_actor_injury(state, actor)


def _alive(state, actor):
    from towr.domain.pc_trained_pet_models import pc_pet,physically_present_pets
    pet=pc_pet(state,actor)
    return actor in pc_active_actor_ids(state) if pet is None else pet in physically_present_pets(state)


@dataclass(frozen=True, slots=True)
class PcWeaponAreaSnapshot:
    action_id: str
    attacker_id: str
    target_id: str
    weapon: WeaponKind
    hit: bool
    battlefield: PcBattlefieldState | None
    target_ids: tuple[str, ...]
    bodies: tuple[tuple[str, BilocationImpactTarget], ...] = ()


def weapon_area_snapshot(state, request, execution, use):
    if use is None or use.kind not in (WeaponKind.OIL_FLASK, WeaponKind.BLASTING_CHARGE):
        return None
    hit = execution.resolution.attack.outcome is AttackOutcome.HIT
    centre = request.target_id if hit else request.actor_id
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
    from towr.domain.pc_platter_models import platter_violent_targets
    targets = platter_violent_targets(state,request.actor_id,weapon_area_target_ids(state,use.kind,centre,hit=hit,origin=request.actor_id))
    bodies = bilocation_targets_by_placement(state)
    return PcWeaponAreaSnapshot(request.id, request.actor_id, request.target_id,
        use.kind, hit, state.battlefield,targets,tuple((target,bodies[target]) for target in targets if target in bodies))


def weapon_area_target_ids(state,kind,centre,*,hit=True,origin=None):
    from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone,area_target_range
    actors = physical_area_targets(state,pc_active_actor_ids(state),origin=origin)
    targets = []
    for actor in actors:
        if kind is WeaponKind.OIL_FLASK and not hit:
            continue
        if state.battlefield is None:
            affected = True  # The explicit stationary source is one all-Close Zone.
        elif kind is WeaponKind.OIL_FLASK:
            affected = actor == centre or area_target_range(state,centre,actor) is RangedWeaponRange.CLOSE
        else:
            affected = area_target_zone(state,actor)==area_target_zone(state,centre)
        if affected:
            targets.append(actor)
    return tuple(targets)


def throwing_special_value(state,actor,target,kind,attacker,defender):
    """Bounded expected progress/risk; only real victims and supplied Skills.

    Oil uses a two-turn fire horizon. This is advice, never a combat result or
    another Monte Carlo sample. Blast's miss and friendly casualties count.
    """
    from towr.domain.pc_tactical_models import stagger_attack_value,_distribution
    from towr.domain.pc_musician_effect_models import special_attack_defender_wins_tie,pc_attack_success_wins
    hit=sum(chance*other for successes,chance in enumerate(attacker)
        for opposed,other in enumerate(defender)
        if pc_attack_success_wins(state,actor,target,successes,opposed))
    conditions=_injury(state,target).conditions
    if kind is WeaponKind.ROCK:
        return stagger_attack_value(attacker,defender,conditions.has(Condition.STAGGERED),
            defender_wins_ties=special_attack_defender_wins_tie(state,target))
    if kind is WeaponKind.WEIGHTED_NET:
        return .2*hit if not conditions.has(Condition.BURDENED) else 0.0
    if kind not in (WeaponKind.OIL_FLASK,WeaponKind.BLASTING_CHARGE):
        return None
    def expected_loss(victim,rating):
        from towr.domain.pc_falling_models import prepare_hazard_avoidance
        from towr.domain.pc_talent_advice import pc_test_distribution
        exposure=HazardExposureRequest('tactics:weapon-area','tactics:weapon-area:endurance',
            rating,Skill.ENDURANCE,ABLAZE_HAZARD_RULE_ID,True,())
        request=prepare_hazard_avoidance(state,victim,exposure,environmental=kind is WeaponKind.OIL_FLASK)
        distribution=(pc_test_distribution(state,victim,Skill.ENDURANCE,request,include_policy=True)
            if victim in state.source.pc_activation_order else _distribution(request))
        body=_injury(state,victim)
        from towr.domain.swarm_models import is_swarm_injury
        if is_swarm_injury(body):
            return 0.0 if kind is WeaponKind.OIL_FLASK else sum(distribution[:rating])
        if type(body) is ProfileInjuryState:
            return sum(chance*min(max(0,rating-successes),body.wound_limit-body.wounds)
                for successes,chance in enumerate(distribution))
        return sum(chance*min(1.5,max(0,rating-successes)*.7)
            for successes,chance in enumerate(distribution))
    side=pc_actor_side(state,actor)
    from towr.domain.pc_bilocation_combat import parked_bilocation_bodies
    parked = {body:(owner,conditions) for owner,body,conditions in parked_bilocation_bodies(state)}
    def score(centre,hit):
        total=0.0
        for placement in weapon_area_target_ids(state,kind,centre,hit=hit,origin=actor):
            victim, conditions = parked.get(placement,(placement,None))
            if conditions is None:
                conditions = _injury(state,victim).conditions
            if kind is WeaponKind.OIL_FLASK and conditions.has(Condition.ABLAZE):
                continue
            opponent=pc_actor_side(state,victim) is not side
            loss=expected_loss(victim,2 if kind is WeaponKind.OIL_FLASK else 3)
            total+=(1.0 if opponent else -1.0)*loss*(2 if kind is WeaponKind.OIL_FLASK else 1)
        return total
    return hit*score(target,True)+(1-hit)*score(actor,False)


@dataclass(frozen=True, slots=True)
class PcWeaponAreaConditionProof:
    action_id: str
    actor_id: str
    application: ConditionApplicationResult
    placement_id: str | None = None


@dataclass(frozen=True, slots=True)
class PcWeaponAreaEndProof:
    action_id: str


@dataclass(frozen=True, slots=True)
class PcWeaponHazardRequest:
    id: str
    event_id: str
    actor_id: str
    exposure: HazardExposureRequest
    avoidance_test: TestRequest
    previous_injury: CharacterInjuryState | ProfileInjuryState
    target_injury: CharacterInjuryState | ProfileInjuryState
    target_policy: TargetInjuryPolicy
    wound_dice_modifiers: tuple[WoundDiceModifier, ...] = field(default=(),kw_only=True)
    wound_negation_options: tuple[WoundNegationOption, ...] = field(default=(),kw_only=True)
    periodic_clock: CombatRoundState | None = field(default=None,kw_only=True)
    bilocation_target: BilocationImpactTarget | None = field(default=None,kw_only=True)
    placement_id: str | None = field(default=None,kw_only=True)

    def __post_init__(self):
        from towr.domain.injury_models import WoundNegationOption
        if type(self.wound_negation_options) is not tuple or any(
                type(option) is not WoundNegationOption for option in self.wound_negation_options):
            raise TypeError('weapon Hazard retains exact current-owner Wound negation options')
        for option in self.wound_negation_options:
            replace(option)
        if self.periodic_clock is not None:
            if type(self.periodic_clock) is not CombatRoundState:
                raise TypeError('body periodic Hazard requires its exact actual combat clock')
            replace(self.periodic_clock)
            if self.periodic_clock.active_turn is None:
                raise ValueError('body periodic Hazard requires its actual end-phase owner')


@dataclass(frozen=True, slots=True)
class PcWeaponHazardProof:
    request: PcWeaponHazardRequest
    test: TestResult
    result: HazardResolutionResult
    fate_decline: object = None
    glorious: object = None
    npc_disposition: object = None


@dataclass(frozen=True, slots=True)
class PcWeaponHazardCompletionProof:
    source_id: str
    completion: CharacterWoundLifecycleCompletionResult
    result: HazardResolutionResult


def current_weapon_area(state):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_vehicle_models import PcVehicleAttackProof
    from towr.domain.pc_interceptor_models import interceptor_suspends_phase
    closed = {proof.action_id for proof in state.history if type(proof) is PcWeaponAreaEndProof}
    for proof in state.history:
        if type(proof) in (PcAttackProof,PcImmediateStrikeProof,PcVehicleAttackProof) and proof.weapon_area is not None:
            if proof.weapon_area.action_id not in closed and not interceptor_suspends_phase(state,proof):
                return proof.weapon_area
    return None


def _remaining_area_targets(state, area):
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    used = {proof.placement_id or proof.actor_id for proof in state.history if type(proof) is PcWeaponAreaConditionProof
        and proof.action_id == area.action_id}
    used.update(proof.request.placement_id or proof.request.actor_id for proof in state.history if type(proof) is PcWeaponHazardProof
        and proof.request.event_id == area.action_id)
    if area.weapon is WeaponKind.OIL_FLASK and area.hit:
        used.add(area.target_id)  # K1 already applied this exact primary condition.
    from towr.domain.pc_trained_pet_models import physically_present_pets
    live = frozenset((*pc_active_actor_ids(state),*(row.actor_id for row in physically_present_pets(state))))
    bodies = dict(area.bodies)
    remaining = []
    for placement in area.target_ids:
        body = bodies.get(placement)
        actor = placement if body is None else body.effect.caster_id
        if (placement not in used and actor in live
                and (body is None or frozen_bilocation_body_present(state,body))):
            remaining.append((placement,actor,body))
    return tuple(remaining)


def _hazard_request(state, actor, event, rating, rule, *, placement_id=None, skill=Skill.ENDURANCE,
        failure_conditions=(), repeated_condition_replacements=()):
    from towr.domain.pc_falling_models import prepare_hazard_avoidance
    from towr.domain.pc_melee_result_models import pc_after_test
    subject = actor if placement_id is None else placement_id
    identifier = event + ':exposure:' + str(len(subject)) + ':' + subject
    exposure = HazardExposureRequest(identifier, identifier + ':' + skill.value, rating,
        skill, rule, True, failure_conditions,repeated_condition_replacements=repeated_condition_replacements)
    test = prepare_hazard_avoidance(state, actor, exposure,environmental=rule==ABLAZE_HAZARD_RULE_ID)
    injury = _injury(state, actor)
    pc = actor in state.source.pc_activation_order
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_after_test
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    champion=is_npc_champion(state,actor)
    talents=(state.source.participant(actor).talents if pc else
        pc_actor_npc_snapshot(state,actor).definition.talents if champion else ())
    return PcWeaponHazardRequest(identifier, event, actor, exposure, test, injury,
        pc_after_test(state, actor) if pc else npc_champion_after_test(state,actor) if champion else injury,
        TargetInjuryPolicy.PLAYER if pc else pc_actor_npc_snapshot(state,actor).definition.injury_policy,
        wound_dice_modifiers=actor_wound_dice_modifiers(state,actor,talents),
        wound_negation_options=pc_oath_wound_options(state,actor),
        bilocation_target=current_bilocation_target(state,actor),placement_id=placement_id)


def _ready_weapon_area(state):
    if state.pending_wound is not None:
        return None
    if any(type(pending) is not HazardExposureRequest for pending in state.pending):
        return None
    return current_weapon_area(state)


def expected_weapon_bilocation_focus(state):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    if weapon_hazard_completion(state) is not None:
        return None
    from towr.domain.pc_necropolis_curse_models import current_necropolis_curse,expected_necropolis_focus
    if current_necropolis_curse(state) is not None:
        return expected_necropolis_focus(state)
    area = _ready_weapon_area(state)
    if area is not None and area.bodies:
        targets = _remaining_area_targets(state,area)
        if targets:
            return focus_for_bilocation_target(state,targets[0][2])
    from towr.domain.pc_unsteady_models import next_unsteady_target, current_unsteady_fall
    unsteady = next_unsteady_target(state)
    if current_unsteady_fall(state) is not None:
        return None if unsteady is None else focus_for_bilocation_target(state,unsteady[3])
    from towr.domain.pc_monster_breath_models import current_monster_breath, next_monster_breath_target
    if current_monster_breath(state) is not None:
        target = next_monster_breath_target(state)
        return None if target is None else focus_for_bilocation_target(state,target[3])
    _,_,_,body = _next_ablaze_exposure(state)
    return focus_for_bilocation_target(state,body)


def expected_weapon_area_step(state):
    area = _ready_weapon_area(state)
    if area is None:
        return None
    targets = _remaining_area_targets(state, area)
    if not targets:
        return PcWeaponAreaEndProof(area.action_id)
    placement, actor, body = targets[0]
    placement_id = placement if body is not None else None
    if area.weapon is WeaponKind.BLASTING_CHARGE:
        return _hazard_request(state, actor, area.action_id, 3, BLAST_IMPACT_RULE_ID,placement_id=placement_id)
    injury = _injury(state, actor)
    from towr.domain.pc_fire_spell_models import fire_immunities
    application = resolve_condition_application(ConditionApplicationRequest(area.action_id + ':nearby-ablaze:' + placement,
        injury.conditions,Condition.ABLAZE,OIL_IMPACT_RULE_ID,immunities=fire_immunities(state,actor)))
    return PcWeaponAreaConditionProof(area.action_id, actor, application, placement_id)


def _next_ablaze_exposure(state):
    from towr.domain.pc_bilocation_combat import (
        bilocation_body_targets, parked_bilocation_bodies, surviving_bilocation_target, bilocation_body_view,
    )
    from towr.domain.pc_fire_spell_models import exposed_fire_rating
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    if current_weapon_area(state) is not None or not _end_phase_ready(state):
        return None,None,None,None
    actor = state.round_state.active_turn.actor_id
    # A mounted body keeps its own HP and ongoing effects. The paid turn is
    # still the rider's; the animal receives no extra action or Fate window.
    bodies = tuple(row.snapshot.state.actor_id for row in state.companions
        if row.rider_id == actor and any(mount.actor_id == actor and mount.mounted for mount in state.mounts))
    from towr.domain.pc_trained_pet_models import physically_present_pets
    bodies=(*bodies,*(row.actor_id for row in physically_present_pets(state) if row.source.owner_id==actor))
    placements = bilocation_body_targets(state,actor)
    parked = {placement:conditions for owner,placement,conditions in parked_bilocation_bodies(state)
        if owner == actor}
    injury = _injury(state,actor)
    if placements:
        subjects = tuple((actor,parked.get(placement,injury.conditions),body)
            for placement,body in sorted(placements.items(),key=lambda row: row[1].body_id != actor))
    else:
        subjects = ((actor,injury.conditions,surviving_bilocation_target(state,actor)),)
    subjects += tuple((victim,_injury(state,victim).conditions,None) for victim in bodies)
    from towr.domain.pc_vampire_models import actor_vampire
    for victim, conditions, body in subjects:
        if actor_vampire(state,victim):
            continue
        if injury_is_defeated(_injury(state,victim)):
            continue
        if not conditions.has(Condition.ABLAZE):
            continue
        subject = victim if body is None else body.body_id
        event = f'{state.source.id}:r{state.round_state.round_number}:{subject}:ablaze'
        if any(type(proof) is PcWeaponHazardProof and proof.request.event_id == event for proof in state.history):
            continue
        view = state if body is None else bilocation_body_view(state,body)
        from towr.domain.pc_platter_models import platter_fire_rating
        rating = platter_fire_rating(state,victim,conditions,body=body)
        if rating is None:
            rating = exposed_fire_rating(view,victim,conditions)
        if rating:
            return victim,event,rating,body
    return None,None,None,None


def expected_ablaze_hazard(state):
    from towr.domain.pc_vampire_weakness_models import expected_vampire_weakness
    vampire=expected_vampire_weakness(state)
    if vampire is not None:
        return vampire
    victim,event,rating,_ = _next_ablaze_exposure(state)
    if victim is None:
        return None
    request = _hazard_request(state,victim,event,rating,ABLAZE_HAZARD_RULE_ID)
    from towr.domain.pc_trained_pet_models import pc_pet
    return replace(request,periodic_clock=state.round_state) if pc_companion(state,victim) is not None or pc_pet(state,victim) is not None else request


def weapon_hazard_resolution_request(request, test):
    return HazardResolutionRequest(request.id, request.actor_id, request.exposure, test,
        request.target_policy, request.target_injury,wound_dice_modifiers=request.wound_dice_modifiers,
        wound_negation_options=request.wound_negation_options,bilocation_target=request.bilocation_target)


def weapon_hazard_completion(state):
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    done = {proof.source_id for proof in state.history if type(proof) is PcWeaponHazardCompletionProof}
    for proof in state.history:
        if type(proof) is not PcWeaponHazardProof or proof.request.id in done:
            continue
        if proof.result.deferred_character_wound is not None:
            from towr.domain.pc_martyr_hazard_models import pc_martyr_hazard_return
            pc_martyr_hazard_return(state,proof)
            continue
        pending = proof.result.pending_character_wound
        if pending is None:
            continue
        completion = next((item.completion for item in state.history if type(item) is PcWoundCompletionProof
            and item.completion.source_request.roll == pending), None)
        if completion is not None:
            from towr.rules.hazard_resolution import apply_hazard_character_wound_completion
            return PcWeaponHazardCompletionProof(proof.request.id, completion,
                apply_hazard_character_wound_completion(proof.result, completion))
    return None


def _canonical_hazard(request, test, result):
    if type(result) is not HazardResolutionResult:
        raise TypeError('weapon Hazard needs its actual typed result')
    from towr.domain.swarm_models import is_swarm_injury
    if is_swarm_injury(request.target_injury):
        from towr.domain.pc_martyr_models import _NoNewDice
        from towr.rules.hazard_resolution import resolve_hazard
        expected = resolve_hazard(weapon_hazard_resolution_request(request,test),_NoNewDice())
        _same(result,expected,'weapon Hazard changed the actual Swarm avoidance or defeat')
        return
    from towr.domain.talisman_protection_models import protection_receipt, canonical_protected_hazard
    if protection_receipt(result) is not None:
        canonical_protected_hazard(weapon_hazard_resolution_request(request,test),result)
        return
    if request.bilocation_target is not None or result.bilocation_reveal is not None:
        from towr.domain.pc_martyr_models import _NoNewDice
        from towr.rules.hazard_resolution import resolve_hazard
        expected = resolve_hazard(weapon_hazard_resolution_request(request,test),_NoNewDice())
        _same(result,expected,'weapon Hazard changed the actual impact on a Bilocation body')
        return
    if result.familiar_destruction is not None:
        if request.wound_negation_options:
            raise ValueError('selected automatic Wound cancellation precedes Familiar sacrifice')
        from towr.domain.familiar_wound_interception_models import canonical_familiar_hazard
        canonical_familiar_hazard(weapon_hazard_resolution_request(request,test),result)
        return
    rating = request.exposure.rating
    shortfall = max(0, rating - test.effective_successes)
    injury = request.target_injury
    rule = request.exposure.rule_id
    from towr.domain.resolution_models import ConsumeWoundNegationRequest
    selected = request.wound_negation_options[0].rule_id if request.wound_negation_options else None
    consumed = (ConsumeWoundNegationRequest(request.id,selected),) if selected is not None else ()
    if not shortfall:
        expected = HazardResolutionResult(request.id, injury, True, test.effective_successes, rating, 0,
            None, None, None, (), (), (rule,))
    elif request.target_policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION):
        expected_source = CharacterWoundLifecycleRollRequest(request.id + ':wound-lifecycle', request.actor_id,
            CharacterWoundRequest(request.id + ':wound', injury, base_dice=shortfall,
                subject_type=CharacterWoundType.PLAYER if request.target_policy is TargetInjuryPolicy.PLAYER else CharacterWoundType.CHAMPION,
                dice_modifiers=request.wound_dice_modifiers,negation_options=request.wound_negation_options))
        if result.deferred_character_wound is not None:
            from towr.domain.wound_interception_models import DeferredCharacterWound
            marker = DeferredCharacterWound(expected_source)
            expected = HazardResolutionResult(request.id, injury, False, test.effective_successes,
                rating, shortfall, None, None, None, (), (marker,), (rule,),
                deferred_character_wound=marker, deferred_failure_exposure=request.exposure)
            _same(result, expected, 'weapon Martyr changed its actual unrolled Hazard source')
            return
        pending = result.pending_character_wound
        if pending is None:
            raise ValueError('failed weapon Hazard must retain the real PC Wound lifecycle')
        replace(pending)
        _same(pending.source_request, expected_source, 'Hazard Wound changed its source/shortfall')
        if pending.wound_result.negated_by_rule_id != selected:
            raise ValueError('weapon Hazard changed its actual automatic negation choice')
        expected = HazardResolutionResult(request.id, pending.wound_result.state, False, test.effective_successes,
            rating, shortfall, pending.wound_result, None, None, (), consumed, (rule,),
            pending_character_wound=pending, deferred_failure_exposure=request.exposure)
    else:
        from towr.domain.injury_models import ProfileWoundRequest, _expected_profile_wound_result
        source = ProfileWoundRequest(request.id + ':wound', ProfileNpcType(request.target_policy.value),injury,
            base_wounds=shortfall,negation_options=request.wound_negation_options)
        profile = _expected_profile_wound_result(source,selected)
        wounded = profile.state
        changes = (profile.state_change,) if profile.wounds_inflicted else ()
        from towr.rules.hazard_resolution import _apply_failure_conditions
        wounded,conditions,applications = _apply_failure_conditions(request.id,wounded,
            request.exposure.failure_conditions,request.exposure.repeated_condition_replacements,
            rule,request.exposure.classification)
        rules = tuple(dict.fromkeys((rule,*(value for application in applications for value in application.applied_rule_ids))))
        expected = HazardResolutionResult(request.id, wounded, False, test.effective_successes, rating, shortfall,
            None, None, profile, conditions, (*consumed,*changes), rules, condition_applications=applications)
    _same(result, expected, 'weapon Hazard changed its actual Test/Wound/outcome')


def _with_injury(state, actor, injury, *, fate=None):
    if actor in state.source.pc_activation_order:
        return dict(party=tuple(replace(member, injury=injury, fate=member.fate if fate is None else fate)
            if member.actor_id == actor else member for member in state.party))
    if fate is not None:
        raise ValueError('a profile NPC cannot receive PC Fate')
    return pc_actor_npc_update(state,actor,injury=injury)


def weapon_hazard_attack_wound_source(state, proof):
    """The successful primary blast victim can receive the attack's Wound effects."""
    if proof.request.exposure.rule_id != BLAST_IMPACT_RULE_ID:
        return None
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_hit_condition_models import pc_attack_wound_condition_effects
    attack = next((row for row in reversed(state.history) if type(row) in (PcAttackProof,PcImmediateStrikeProof)
        and row.weapon_area is not None and row.weapon_area.hit
        and row.weapon_area.action_id == proof.request.event_id
        and row.request.target_id == (proof.request.placement_id or proof.request.actor_id)), None)
    if attack is None:
        return None
    kernel = attack.request.kernel_request
    return kernel if pc_attack_wound_condition_effects(kernel) else None


def project_weapon_area_step(state, proof):
    if type(proof) is PcWeaponHazardCompletionProof:
        expected = weapon_hazard_completion(state)
        _same(proof, expected, 'weapon Hazard completion was skipped, forged or repeated')
        original = next(row for row in state.history if type(row) is PcWeaponHazardProof and row.request.id == proof.source_id)
        if original.request.exposure.failure_conditions:
            return _with_injury(state,original.request.actor_id,proof.result.state)
        return {}
    from towr.domain.pc_necropolis_curse_models import expected_necropolis_curse
    from towr.domain.pc_gullet_models import expected_gullet_hazard
    from towr.domain.pc_giant_models import expected_giant_hazard
    from towr.domain.pc_vehicle_models import expected_vehicle_hazard,VEHICLE_FALL_RULE_ID
    expected = expected_necropolis_curse(state) or expected_gullet_hazard(state) or expected_giant_hazard(state) or expected_vehicle_hazard(state) or expected_weapon_area_step(state)
    if expected is None:
        from towr.domain.pc_unsteady_models import expected_unsteady_hazard
        from towr.domain.pc_monster_breath_models import expected_monster_breath_hazard
        expected = expected_unsteady_hazard(state) or expected_monster_breath_hazard(state) or expected_ablaze_hazard(state)
    if type(proof) in (PcWeaponAreaConditionProof, PcWeaponAreaEndProof):
        _same(proof, expected, 'weapon area changed its frozen victims/order/Condition')
        if type(proof) is PcWeaponAreaEndProof:
            return dict(pending=()) if state.pending else {}
        injury = _injury(state, proof.actor_id)
        return _with_injury(state, proof.actor_id, replace(injury, conditions=proof.application.state))
    if type(proof) is not PcWeaponHazardProof:
        raise TypeError('weapon area needs its exact source-bound receipt')
    _same(proof.request, expected, 'weapon Hazard changed its source/geometry/turn/body')
    request = expected
    actor = request.actor_id
    pc = actor in state.source.pc_activation_order
    fate = None
    if pc:
        from towr.domain.pc_fate_test_models import validate_pc_test_fate
        _, fate = validate_pc_test_fate(state, actor, request.exposure.avoidance_skill, request.avoidance_test,
            proof.test, proof.fate_decline, proof.glorious)
        if proof.npc_disposition is not None:
            raise ValueError('PC Hazard cannot invent an NPC disposition')
    else:
        from towr.domain.pc_melee_result_models import _test_result
        if proof.fate_decline is not None or proof.glorious is not None:
            raise ValueError('NPC Hazard cannot spend PC Fate')
        _test_result(request.avoidance_test, proof.test)
    _canonical_hazard(request, proof.test, proof.result)
    from towr.domain.pc_unsteady_models import UNSTEADY_RULE_ID
    from towr.domain.pc_monster_breath_models import MONSTER_BREATH_RULE_IDS
    from towr.domain.pc_necropolis_curse_models import NECROPOLIS_CURSE_RULE_ID
    from towr.domain.gullet_models import GULLET_HAZARD_RULE_ID
    from towr.domain.giant_models import GIANT_JUMP_RULE_ID
    from towr.domain.pc_vampire_weakness_models import LAHMIA_HAZARD_RULE_PREFIX
    if (request.exposure.rule_id in (UNSTEADY_RULE_ID,NECROPOLIS_CURSE_RULE_ID,GULLET_HAZARD_RULE_ID,GIANT_JUMP_RULE_ID,VEHICLE_FALL_RULE_ID)
            or request.exposure.rule_id in MONSTER_BREATH_RULE_IDS or request.exposure.rule_id.startswith(LAHMIA_HAZARD_RULE_PREFIX)):
        from towr.domain.pc_talisman_protection import validate_native_protection
        validate_native_protection(state,proof.result,actor)
    from towr.domain.pc_martyr_hazard_models import validate_pc_martyr_hazard_interception
    validate_pc_martyr_hazard_interception(state,proof.result,request.actor_id)
    injury = proof.result.state
    if proof.result.profile_wound is not None and proof.result.profile_wound.wounds_inflicted > 0:
        kernel = weapon_hazard_attack_wound_source(state,proof)
        if kernel is not None:
            from towr.domain.pc_hit_condition_models import expected_pc_attack_wound_conditions
            injury = expected_pc_attack_wound_conditions(kernel,injury)[0]
    if pc_companion(state, actor) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile, companion_wound_band_injury
        injury = companion_wound_band_injury(companion_profile(state, actor), injury)
    elif proof.result.profile_wound is not None:
        from towr.domain.pc_npc_wound_models import actor_brute_profile_bands
        injury = actor_brute_profile_bands(state,actor,injury,proof.result.profile_wound.state_change)
    updates = _with_injury(state, actor, injury, fate=fate)
    updates['pending'] = tuple(item for item in state.pending if type(item) is not HazardExposureRequest)
    if proof.result.deferred_character_wound is not None:
        updates['pending'] = (*proof.result.follow_ups, *updates['pending'])
        updates['pending_actor_id'] = actor
    if pc:
        updates['pending_wound'] = proof.result.pending_character_wound
        if proof.result.pending_character_wound is not None:
            updates['pending_actor_id'] = actor
    elif type(request.target_injury) is CharacterInjuryState:
        if proof.npc_disposition is not None:
            raise ValueError('Champion Hazard retains table Wounds instead of a profile disposition')
        updates['pending_wound']=proof.result.pending_character_wound
        if proof.result.pending_character_wound is not None:updates['pending_actor_id']=actor
    else:
        disposition = weapon_hazard_disposition(state,request,proof.result)
        if proof.npc_disposition is not disposition:
            raise ValueError('NPC Hazard requires its actual agreed GM disposition')
        if proof.result.state.defeated:
            clock = state.round_state
            if (actor in tuple(participant.entity_id for participant in clock.participants)
                    and actor not in (*clock.completed_turn_entity_ids, *clock.excluded_turn_entity_ids)):
                updates['round_state'] = replace(clock,
                    active_turn=None if clock.active_turn is not None and clock.active_turn.actor_id == actor else clock.active_turn,
                    excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids, actor))
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers, proof)
    return updates


def weapon_hazard_disposition(state, request, result):
    from towr.domain.pc_vehicle_models import VEHICLE_FALL_RULE_ID,vehicle_hazard_disposition
    if request.exposure.rule_id==VEHICLE_FALL_RULE_ID:return vehicle_hazard_disposition(state,request,result)
    from towr.domain.pc_trained_pet_models import pc_pet
    if pc_pet(state,request.actor_id) is not None:return None
    from towr.domain.pc_unsteady_models import UNSTEADY_RULE_ID, unsteady_hazard_disposition
    from towr.domain.pc_falling_models import falling_npc_disposition
    from towr.domain.pc_necropolis_curse_models import NECROPOLIS_CURSE_RULE_ID,necropolis_curse_disposition
    from towr.domain.gullet_models import GULLET_HAZARD_RULE_ID
    from towr.domain.giant_models import GIANT_JUMP_RULE_ID
    if request.exposure.rule_id==GIANT_JUMP_RULE_ID:
        from towr.domain.pc_giant_models import giant_hazard_disposition
        return giant_hazard_disposition(state,request,result)
    if request.exposure.rule_id==GULLET_HAZARD_RULE_ID:
        from towr.domain.pc_gullet_models import gullet_hazard_disposition
        return gullet_hazard_disposition(state,request,result)
    if request.exposure.rule_id==NECROPOLIS_CURSE_RULE_ID:
        return necropolis_curse_disposition(state,request,result)
    if request.exposure.rule_id == UNSTEADY_RULE_ID:
        return unsteady_hazard_disposition(state,request,result)
    from towr.domain.pc_monster_breath_models import MONSTER_BREATH_RULE_IDS, monster_breath_disposition
    if request.exposure.rule_id in MONSTER_BREATH_RULE_IDS:
        return monster_breath_disposition(state,request,result)
    if result.profile_wound is not None and pc_companion(state,request.actor_id) is None:
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        if pc_reinforcement(state,request.actor_id) is not None:
            from towr.domain.pc_summon_defeat_models import _outcome
            return _outcome(state,request.actor_id,request.actor_id)
        return falling_npc_disposition(state.source,request.actor_id)
    return None


WEAPON_AREA_PROOFS = (PcWeaponAreaConditionProof, PcWeaponAreaEndProof,
    PcWeaponHazardProof, PcWeaponHazardCompletionProof)


def validate_weapon_area_scene(source):
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    from towr.domain.pc_falling_models import falling_npc_disposition
    area_kinds = (WeaponKind.OIL_FLASK, WeaponKind.BLASTING_CHARGE,WeaponKind.DRAGON_BOW)
    has_area = any(unit.kind in area_kinds for member in source.party
        for unit in initial_pc_weapon_inventory(member).items)
    has_area = has_area or any(item.kind in area_kinds for enemy in source.npc_sources
        if enemy.definition.generated_components is not None for item in enemy.definition.generated_components.weapons)
    if not has_area:
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.faith_models import faith_access
        from towr.domain.faith_weapon_prayer_models import faith_prayer_weapon_kinds
        hammers=faith_prayer_weapon_kinds(PrayerId.HAMMER_OF_SIGMAR)
        has_area=any(PrayerId.HAMMER_OF_SIGMAR in faith_access(member.talents).prayers
            and any(unit.kind in hammers for unit in initial_pc_weapon_inventory(member).items)
            for member in source.party)
        has_area=has_area or any(PrayerId.HAMMER_OF_SIGMAR in faith_access(enemy.definition.talents).prayers
            and any(item.kind in hammers for item in enemy.definition.generated_components.weapons)
            for enemy in source.npc_sources if enemy.definition.generated_components is not None)
    if not has_area:
        return
    for enemy in source.npc_sources:
        if enemy.definition.generated_components is None:
            raise ValueError('weapon area needs full generated NPC skill and injury sources')
        if not any(profile.skill is Skill.ENDURANCE for profile in enemy.definition.protection):
            raise ValueError('Oil/Blast/fire scene requires actual NPC Endurance, never an invented default')
        if enemy.definition.injury_policy is not TargetInjuryPolicy.CHAMPION:
            falling_npc_disposition(source, enemy.state.actor_id)

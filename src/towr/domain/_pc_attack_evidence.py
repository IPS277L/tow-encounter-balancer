"""Shared canonical attack evidence and impact updates; no frame construction."""

from dataclasses import replace
from towr.domain._pc_projection_common import _same
from towr.domain.attack_models import (
    AttackOutcome, DamageImpactSpec, ConditionImpactSpec, ImpactOutcome, MissConsequence, NearbyTargetsStaggerSpec,
)
from towr.domain.condition_models import (
    Condition, ConditionState, StaggerChoice, StaggerOutcome, StaggerResult,
)
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundRequest, CharacterWoundType, MinionStaggerDefeatCause,
    MinionStaggerDefeatResult,
)
from towr.domain.pc_hit_condition_models import (
    expected_pc_hit_target, hit_condition_sources_from_attack, pc_pre_stagger_target,
    pc_attack_wound_condition_effects, expected_pc_attack_wound_conditions,
)
from towr.domain.pc_melee_result_models import _enemy_update, _party_update, _test_result
from towr.domain.pc_net_models import (
    expected_net_resolution, is_net_impact, net_condition_sources_from_attack,
)
from towr.domain.resolution_models import (
    AttackerStaggerRequest, ConsumeWoundNegationRequest, NearbyTargetsStaggerRequest,
    condition_forces_wound,
)
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest


def _canonical_attack(request, attack):
    from towr.domain.brawn_impact_models import BrawnDisplacementImpactSpec
    from towr.domain.gullet_models import GulletImpactSpec
    from towr.domain.giant_models import GiantThrowImpactSpec
    from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID
    from towr.domain.weapon_impact_preparation import is_stagger_weapon_impact,is_oil_impact,is_blast_impact
    from towr.domain.swarm_models import SwarmExterminationImpactSpec
    if type(request.impact_spec) is SwarmExterminationImpactSpec:
        from towr.rules.attack_resolution import _resolve_attack_after_tests
        _test_result(request.attacker_test,attack.attacker_test)
        _same(attack,_resolve_attack_after_tests(request,attack.attacker_test,attack.defender_test),
            'Extermination changed its actual unopposed Test')
        return
    if type(attack.request_id) is not str or not (isinstance(attack.impact_spec,DamageImpactSpec)
            or is_net_impact(attack.impact_spec) or is_stagger_weapon_impact(attack.impact_spec)
            or is_oil_impact(attack.impact_spec) or is_blast_impact(attack.impact_spec)
            or type(attack.impact_spec) is ConditionImpactSpec and attack.impact_spec.rule_id==OGRE_SHOVE_RULE_ID
            or type(attack.impact_spec) in (BrawnDisplacementImpactSpec,GulletImpactSpec,GiantThrowImpactSpec)):
        raise TypeError('PC Attack requires its exact ID and ordinary Damage spec')
    replace(attack.impact_spec)
    if isinstance(attack.impact_spec,DamageImpactSpec):
        replace(attack.impact_spec.damage)
        replace(attack.impact_spec.resilience)
    if (not isinstance(attack.outcome,AttackOutcome) or not isinstance(attack.miss_consequence,MissConsequence)
            or attack.impact is not None and not isinstance(attack.impact,ImpactOutcome)
            or type(attack.tie_break_applied) is not bool):
        raise TypeError('PC Attack outcomes must use their canonical enum/bool types')
    for value in (attack.success_margin,attack.damage,attack.effective_resilience):
        if value is not None and type(value) is not int:
            raise TypeError('PC Attack arithmetic must use exact integers')
    _test_result(request.attacker_test, attack.attacker_test)
    if request.defender_test is None:
        if attack.defender_test is not None:
            raise ValueError("unopposed Attack cannot invent a Protection Test")
    else:
        _test_result(request.defender_test, attack.defender_test)
    if (attack.attacker_test.honour_bound is not None
            or attack.defender_test is not None and attack.defender_test.honour_bound is not None):
        from towr.rules.attack_resolution import _resolve_attack_after_tests
        _same(attack, _resolve_attack_after_tests(request, attack.attacker_test, attack.defender_test),
            'exceptional Attack changed its actual paid outcome or raw Test witnesses')
        return
    a, d = attack.attacker_test.successes, (attack.defender_test.successes if attack.defender_test is not None else 0)
    from towr.rules.attack_resolution import _attack_tie_break, _resolve_miss_consequence
    from towr.domain.test_models import OpposedSide
    tie_source=_attack_tie_break(request)
    tie=a>0 and attack.defender_test is not None and a==d
    hit = a > 0 and (a>d or tie and tie_source.winner is OpposedSide.INITIATOR)
    margin = a-d if hit else 0
    numeric = isinstance(request.impact_spec,DamageImpactSpec)
    from towr.domain.attack_models import effective_damage_modifiers,effective_ignores_armour,armour_ward_cancels_effects
    from towr.domain.armour_models import METEORIC_PROTECTION_RULE_ID
    damage_modifiers=effective_damage_modifiers(request.impact_spec) if numeric else ()
    damage = (request.impact_spec.damage.base + margin * request.impact_spec.damage.success_multiplier
        + sum(m.amount for m in damage_modifiers)) if hit and numeric else None
    resilience = ((request.impact_spec.resilience.without_armour if effective_ignores_armour(request.impact_spec)
        else request.impact_spec.resilience.total)+sum(m.amount for m in request.impact_spec.resilience_modifiers)) if hit and numeric else None
    impact = (ImpactOutcome.WOUND if damage > resilience else ImpactOutcome.STAGGERED) if hit and numeric else None
    miss,miss_rules=(MissConsequence.NONE,()) if hit else _resolve_miss_consequence(request)
    rules = ((tuple(m.rule_id for m in (*damage_modifiers,*request.impact_spec.resilience_modifiers))
        + ((METEORIC_PROTECTION_RULE_ID,) if armour_ward_cancels_effects(request.impact_spec) else ()) if numeric
        else (request.impact_spec.rule_id,)) if hit else miss_rules)
    if tie:
        rules = (*rules, tie_source.rule_id)
    expected = (request.id,AttackOutcome.HIT if hit else AttackOutcome.MISS,margin,request.impact_spec,
        damage,resilience,impact,miss,tie,rules)
    actual = (attack.request_id,attack.outcome,attack.success_margin,attack.impact_spec,
        attack.damage,attack.effective_resilience,attack.impact,attack.miss_consequence,
        attack.tie_break_applied,attack.applied_rule_ids)
    _same(actual,expected,'PC Attack result is not canonical for its actual Tests/source')
    for value in (a,d,margin):
        if type(value) is not int:
            raise TypeError('Attack arithmetic must use exact integers')


class _SufferWoundDecision:
    def choose_repeated_stagger(self,*,request,allowed_choices):
        return StaggerChoice.SUFFER_WOUND


def _ordinary_resolution(kernel, result, *, state=None, action_request=None):
    from towr.domain.swarm_models import is_swarm_injury
    from towr.domain.gullet_models import GulletImpactSpec
    from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID
    shove=type(kernel.attack.impact_spec) is ConditionImpactSpec and kernel.attack.impact_spec.rule_id==OGRE_SHOVE_RULE_ID
    if is_swarm_injury(kernel.target_state) or type(kernel.attack.impact_spec) is GulletImpactSpec or shove:
        from towr.rules.kernel import _resolve_kernel_attack_after_test, _NoProfileImpactDice
        _same(result,_resolve_kernel_attack_after_test(kernel,result.attack,_NoProfileImpactDice()),
            'Special Attack changed its actual no-damage result')
        return
    from towr.domain.talisman_protection_models import protection_receipt
    if state is not None:
        from towr.domain.pc_talisman_protection import validate_native_protection
        validate_native_protection(state,result,kernel.target_id)
    if protection_receipt(result) is not None:
        from towr.rules.kernel import _resolve_kernel_attack_after_test, _RecordedProfileImpactChoices
        from towr.domain.pc_magic_models import _ReplayD10
        choices = _RecordedProfileImpactChoices(result)
        if state is not None:
            from towr.domain.pc_give_ground_models import pc_attack_decisions
            choices = pc_attack_decisions(state,action_request,choices)
        dice = _ReplayD10(result.character_wound.table_roll.values if result.character_wound else ())
        canonical = _resolve_kernel_attack_after_test(kernel,result.attack,dice,decisions=choices)
        dice.exhausted()
        _same(result,canonical,'Attack changed its actual Talisman protection and consequences')
        return
    if kernel.monstrosity_reaction is not None or kernel.mounted_monstrosity is not None:
        from towr.rules.kernel import _resolve_kernel_attack_after_test, _RecordedProfileImpactChoices, _NoProfileImpactDice
        from towr.domain.pc_give_ground_models import pc_attack_decisions
        choices = _RecordedProfileImpactChoices(result)
        if state is not None:
            choices = pc_attack_decisions(state, action_request, choices)
        from towr.domain.pc_magic_models import _ReplayD10
        dice = _ReplayD10(result.character_wound.table_roll.values) if result.character_wound is not None else _NoProfileImpactDice()
        canonical = _resolve_kernel_attack_after_test(kernel, result.attack, dice, decisions=choices)
        if type(dice) is _ReplayD10:dice.exhausted()
        _same(result, canonical, 'Monstrosity Attack changed its actual impact or choice')
        return
    if result.bilocation_reveal is not None or kernel.bilocation_target is not None:
        from towr.rules.kernel import _resolve_kernel_attack_after_test, _RecordedProfileImpactChoices
        from towr.domain.pc_martyr_models import _NoNewDice
        choices = _RecordedProfileImpactChoices(result)
        if state is not None:
            from towr.domain.pc_give_ground_models import pc_attack_decisions
            choices = pc_attack_decisions(state, action_request, choices)
        canonical = _resolve_kernel_attack_after_test(kernel, result.attack, _NoNewDice(), decisions=choices)
        _same(result, canonical, 'Attack changed the actual impact on a Bilocation body')
        return
    from towr.domain.pc_familiar_wound_models import familiar_wound_receipts
    if familiar_wound_receipts(result):
        from towr.rules.kernel import _resolve_kernel_attack_after_test,_RecordedProfileImpactChoices
        from towr.domain.pc_martyr_models import _NoNewDice
        decisions=_RecordedProfileImpactChoices(result)
        if state is not None:
            from towr.domain.pc_give_ground_models import pc_attack_decisions
            decisions=pc_attack_decisions(state,action_request,decisions)
        canonical=_resolve_kernel_attack_after_test(kernel,result.attack,_NoNewDice(),decisions=decisions)
        _same(result,canonical,'Combatant Attack changed its real impact or remaining effects')
        return
    if result.deferred_character_wound is not None:
        from towr.domain.pc_martyr_models import canonical_pc_deferred_kernel
        canonical_pc_deferred_kernel(kernel,result,state=state,action_request=action_request)
        return
    if state is not None and result.pending_character_wound is not None:
        from towr.domain.pc_martyr_models import PcMartyrDecisions
        original=result.pending_character_wound.source_request
        if original.wound.fixed_entry is None and PcMartyrDecisions(state,None).defer_character_wound(request=original):
            raise ValueError('active Martyr must intercept the original Wound before any table dice')
    from towr.domain.brawn_impact_models import BrawnDisplacementImpactSpec
    if type(kernel.attack.impact_spec) is BrawnDisplacementImpactSpec:
        _same(result,_expected_brawn_resolution(kernel,result.attack),'Brawn displacement changed its actual special impact')
        return
    from towr.domain.weapon_impact_preparation import is_oil_impact,is_blast_impact
    if is_oil_impact(kernel.attack.impact_spec) or is_blast_impact(kernel.attack.impact_spec):
        from towr.domain.pc_weapon_area_models import expected_area_primary_resolution
        _same(result,expected_area_primary_resolution(kernel,result.attack),'area primary changed its exact special impact')
        return
    if is_net_impact(kernel.attack.impact_spec):
        _same(result,expected_net_resolution(kernel,result.attack),'Net primary resolution changed its actual source')
        return
    effective_target,_ = pc_pre_stagger_target(kernel,result.attack.outcome)
    kernel = replace(kernel,target_state=effective_target)
    from towr.domain.weapon_impact_preparation import is_stagger_weapon_impact
    from towr.domain.resolution_models import ConditionImpactResult
    unarmed=is_stagger_weapon_impact(kernel.attack.impact_spec)
    application=_unarmed_application(kernel,result.attack) if unarmed else None
    expected_replacement=None if application is None else ConditionImpactResult(application)
    _same(result.replacement_impact,expected_replacement,'primary Staggered changed its actual Condition receipt')
    deferred = (pc_attack_wound_condition_effects(kernel) if result.pending_character_wound is not None
        and result.pending_character_wound.wound_result.wound_accepted else ())
    _same((result.deferred_wound_conditions,result.deferred_wound_condition_immunities),
        (deferred,kernel.target_effect_immunities if result.pending_character_wound is not None
            and result.pending_character_wound.wound_result.wound_accepted else ()),
        'ordinary PC Attack changed its deferred Wound Condition sources')
    if (result.monstrosity_impact is not None
            or result.wound_effect is not None or result.character_wound_completion is not None):
        raise ValueError('ordinary PC Attack cannot carry foreign effect/secondary/completion branches')
    expected_stagger = None
    forced_minion = (kernel.minion_stagger_defeat is not None
        and kernel.target_state.conditions.has(Condition.STAGGERED))
    if (result.attack.outcome is AttackOutcome.HIT and (result.attack.impact is ImpactOutcome.STAGGERED or unarmed)
            and not forced_minion and (unarmed or not condition_forces_wound(kernel,result.attack))):
        conditions = kernel.target_state.conditions
        if kernel.first_stagger_wound is not None:
            expected_stagger = StaggerResult(kernel.id+':stagger',conditions,StaggerOutcome.WOUND_REQUESTED,
                (),None,True,False)
        elif conditions.has(Condition.STAGGERED):
            from towr.domain.condition_models import StaggerRequest
            from towr.rules.stagger_resolution import resolve_stagger
            decisions=_SufferWoundDecision()
            if state is not None:
                from towr.domain.pc_give_ground_models import pc_attack_decisions
                decisions=pc_attack_decisions(state,action_request,decisions)
            expected_stagger=resolve_stagger(StaggerRequest(kernel.id+':stagger',conditions,
                kernel.can_target_leave_zone,kernel.target_has_given_ground_this_round,
                must_choose_wound=kernel.must_choose_wound),decisions=decisions)
        else:
            expected_stagger = StaggerResult(kernel.id+':stagger',conditions.with_condition(Condition.STAGGERED),
                StaggerOutcome.CONDITION_ADDED,(),None,False,False)
    _same(result.stagger,expected_stagger,'ordinary PC Attack has a forged/missing Staggered decision')
    if result.stagger is not None:
        stagger = result.stagger
        ConditionState(stagger.state.conditions)
        if (not isinstance(stagger.outcome,StaggerOutcome)
                or stagger.selected_choice is not None and not isinstance(stagger.selected_choice,StaggerChoice)
                or any(not isinstance(choice,StaggerChoice) for choice in stagger.allowed_choices)
                or type(stagger.wound_requested) is not bool or type(stagger.gave_ground) is not bool):
            raise TypeError('Staggered proof requires canonical enum/bool fields')


def _unarmed_application(kernel,attack):
    if attack.outcome is not AttackOutcome.HIT:return None
    from towr.domain.condition_models import ConditionApplicationRequest
    from towr.rules.condition_effect_resolution import resolve_condition_application
    spec=kernel.attack.impact_spec
    return resolve_condition_application(ConditionApplicationRequest(kernel.id+':condition-impact',
        kernel.target_state.conditions, spec.condition, spec.rule_id, spec.classification,
        immunities=kernel.target_effect_immunities))


def _expected_brawn_resolution(kernel,attack):
    from towr.domain.brawn_impact_models import BrawnDisplacementRequest,BrawnDisplacementImpactResult
    from towr.domain.resolution_models import ResolutionResult
    if attack.outcome is AttackOutcome.MISS:
        return ResolutionResult(kernel.id,attack,None,kernel.target_state,None,None,None,None,None,
            (AttackerStaggerRequest(kernel.attack.id),) if attack.miss_consequence is MissConsequence.STAGGER_ATTACKER else ())
    before,_=pc_pre_stagger_target(kernel,attack.outcome)
    target,applications,rules=expected_pc_hit_target(kernel,attack.outcome,before)
    pending=BrawnDisplacementRequest(kernel.id,kernel.attack.id,kernel.attack.impact_spec,kernel.target_id)
    return ResolutionResult(kernel.id,attack,BrawnDisplacementImpactResult(pending),target,
        None,None,None,None,None,(pending,),condition_applications=applications,applied_secondary_rule_ids=rules)


def _kernel_impact_updates(state, request, result, pc_actor, pc_fate, pc_injury, *, mount_attack=False):
    """Validate and project one real K1 strike, independently of action receipts."""
    expected = request
    member = state.participant(pc_actor) if pc_actor is not None else None
    from towr.domain.pc_actor_models import pc_actor_npc_update, pc_companion
    companion_target = pc_companion(state, expected.target_id) is not None
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    independent_target=(companion_target or pc_summon(state,expected.target_id) is not None
        or pc_reinforcement(state,expected.target_id) is not None)
    pending_owner = ((expected.target_id if result.attack.outcome is AttackOutcome.HIT else expected.actor_id)
        if independent_target else pc_actor)
    if pc_actor is None:
        pending_owner=expected.target_id if result.attack.outcome is AttackOutcome.HIT else expected.actor_id
    both_pc=(expected.actor_id in state.source.pc_activation_order
        and expected.target_id in state.source.pc_activation_order)
    if both_pc:
        pending_owner=expected.target_id if result.attack.outcome is AttackOutcome.HIT else expected.actor_id
    from towr.domain.pc_npc_champion_models import is_npc_champion
    if is_npc_champion(state,expected.target_id) and result.attack.outcome is AttackOutcome.HIT:
        pending_owner=expected.target_id
    if mount_attack and result.attack.outcome is AttackOutcome.MISS:
        from towr.domain.pc_companion_models import mount_companion_actor_id
        pending_owner = mount_companion_actor_id(expected.actor_id)
        if pc_companion(state, pending_owner) is None:
            raise ValueError('natural mount miss requires its actual body Condition owner')

    def target_updates(*, hit_sources=None, net_sources=None):
        updates = dict(party=state.party, enemies=state.enemies)
        if member is not None:
            changes = dict(injury=result.target_state if expected.target_id == pc_actor else pc_injury, fate=pc_fate)
            if hit_sources is not None: changes['hit_condition_sources'] = hit_sources
            if net_sources is not None: changes['net_condition_sources'] = net_sources
            updates['party'] = _party_update(state, pc_actor, **changes)
        if expected.target_id != pc_actor:
            if both_pc:
                from towr.domain.pc_weapon_inventory import replace_pc_member
                target=state.participant(expected.target_id)
                updates['party']=tuple(replace_pc_member(row,injury=result.target_state,
                    hit_condition_sources=(*target.hit_condition_sources,*hit_condition_sources_from_attack(expected,result)),
                    net_condition_sources=(*target.net_condition_sources,*net_condition_sources_from_attack(expected,result)))
                    if row.actor_id==expected.target_id else row for row in updates['party'])
            else:updates.update(pc_actor_npc_update(state, expected.target_id, injury=result.target_state))
        return updates
    from towr.domain.swarm_models import is_swarm_injury
    if is_swarm_injury(expected.kernel_request.target_state):
        _ordinary_resolution(expected.kernel_request,result,state=state,action_request=expected)
        return dict(**target_updates(),pending=result.follow_ups,pending_wound=None,
            pending_actor_id=pending_owner if result.follow_ups else None)
    before,_ = pc_pre_stagger_target(expected.kernel_request,result.attack.outcome)
    from towr.domain.talisman_protection_models import protection_receipt
    if protection_receipt(result) is not None:
        _ordinary_resolution(expected.kernel_request,result,state=state,action_request=expected)
        hit_sources=((*member.hit_condition_sources,*hit_condition_sources_from_attack(expected,result))
            if member is not None and expected.target_id==pc_actor else None)
        net_sources=((*member.net_condition_sources,*net_condition_sources_from_attack(expected,result))
            if member is not None and expected.target_id==pc_actor else None)
        return dict(**target_updates(hit_sources=hit_sources,net_sources=net_sources),pending=result.follow_ups,
            pending_wound=result.pending_character_wound,pending_actor_id=pending_owner
                if result.follow_ups or result.pending_character_wound else None)
    if result.monstrosity_impact is not None and (expected.kernel_request.mounted_monstrosity is None
            or result.monstrosity_impact.reaction_requested or result.monstrosity_impact.staggered_applied):
        from towr.domain.resolution_models import MonstrosityReactionRequest
        reaction = next((row for row in result.follow_ups if type(row) is MonstrosityReactionRequest),None)
        return dict(**target_updates(), pending=result.follow_ups, pending_wound=None,
            pending_actor_id=(reaction.target_id if reaction else pending_owner) if result.follow_ups else None)
    if result.bilocation_reveal is not None:
        hit_sources = ((*member.hit_condition_sources, *hit_condition_sources_from_attack(expected, result))
            if member is not None and expected.target_id == pc_actor else None)
        return dict(**target_updates(hit_sources=hit_sources), pending=result.follow_ups, pending_wound=None,
            pending_actor_id=pending_owner if result.follow_ups else None)
    from towr.domain.pc_familiar_wound_models import familiar_wound_receipts
    if familiar_wound_receipts(result):
        _ordinary_resolution(expected.kernel_request,result,state=state,action_request=expected)
        hit_sources=((*member.hit_condition_sources,*hit_condition_sources_from_attack(expected,result))
            if member is not None and expected.target_id==pc_actor else None)
        net_sources=((*member.net_condition_sources,*net_condition_sources_from_attack(expected,result))
            if member is not None and expected.target_id==pc_actor else None)
        return dict(**target_updates(hit_sources=hit_sources,net_sources=net_sources),pending=result.follow_ups,
            pending_wound=None,pending_actor_id=pending_owner if result.follow_ups else None)
    if result.deferred_character_wound is not None:
        from towr.domain.pc_martyr_models import canonical_pc_deferred_kernel
        canonical_pc_deferred_kernel(expected.kernel_request,result,state=state,action_request=expected)
        hit_sources=((*member.hit_condition_sources,*hit_condition_sources_from_attack(expected,result))
            if member is not None and expected.target_id==pc_actor else None)
        return dict(**target_updates(hit_sources=hit_sources),pending=result.follow_ups,pending_wound=None,
            pending_actor_id=expected.target_id)
    from towr.domain.brawn_impact_models import BrawnDisplacementImpactSpec
    from towr.domain.gullet_models import GulletImpactSpec
    from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID
    impact=expected.kernel_request.attack.impact_spec
    if type(impact) in (BrawnDisplacementImpactSpec,GulletImpactSpec) or type(impact) is ConditionImpactSpec and impact.rule_id==OGRE_SHOVE_RULE_ID:
        hit_sources=((*member.hit_condition_sources,*hit_condition_sources_from_attack(expected,result))
            if member is not None and expected.target_id==pc_actor else None)
        return dict(**target_updates(hit_sources=hit_sources),
            pending=result.follow_ups,pending_wound=None,
            pending_actor_id=(expected.target_id if result.attack.outcome is AttackOutcome.HIT else pending_owner)
                if result.follow_ups else None)
    from towr.domain.weapon_impact_preparation import is_stagger_weapon_impact,is_oil_impact,is_blast_impact
    if is_oil_impact(expected.kernel_request.attack.impact_spec) or is_blast_impact(expected.kernel_request.attack.impact_spec):
        hit_sources=((*member.hit_condition_sources,*hit_condition_sources_from_attack(expected,result))
            if member is not None and expected.target_id==pc_actor else None)
        return dict(**target_updates(hit_sources=hit_sources), pending=result.follow_ups,pending_wound=None,
            pending_actor_id=pending_owner if result.follow_ups else None)
    unarmed=is_stagger_weapon_impact(expected.kernel_request.attack.impact_spec)
    staggered_impact=result.attack.impact is ImpactOutcome.STAGGERED or unarmed
    pending_wound = None
    forced_defeat = None
    spec = expected.kernel_request.minion_stagger_defeat
    if (spec is not None and result.attack.outcome is AttackOutcome.HIT
            and staggered_impact
            and before.conditions.has(Condition.STAGGERED)
            and (unarmed or not condition_forces_wound(expected.kernel_request,result.attack))):
        cause = MinionStaggerDefeatCause(expected.kernel_request.id+':minion-stagger-defeat',
            expected.target_id,spec.rule_id,outcome=spec.outcome)
        forced_target = replace(before,defeated=True,defeat_cause=cause)
        forced_defeat = MinionStaggerDefeatResult(cause.source_id,forced_target,cause,(spec.rule_id,))
    _same(result.minion_stagger_defeat,forced_defeat,'Attack changed its actual non-Wound Minion defeat')
    if result.attack.outcome is AttackOutcome.MISS:
        base_target = before
        _same(result.target_state,before,'miss changed the target injury')
        followups = ((AttackerStaggerRequest(expected.kernel_request.attack.id),)
            if result.attack.miss_consequence is MissConsequence.STAGGER_ATTACKER else ())
        if result.character_wound is not None or result.profile_wound is not None or result.pending_character_wound is not None:
            raise ValueError('miss invented a Wound')
    elif is_net_impact(expected.kernel_request.attack.impact_spec):
        base_target = result.target_state
        followups = ()
    elif (staggered_impact and not before.conditions.has(Condition.STAGGERED)
            and expected.kernel_request.first_stagger_wound is None
            and (unarmed or not condition_forces_wound(expected.kernel_request,result.attack))):
        target = replace(before,conditions=before.conditions.with_condition(Condition.STAGGERED))
        base_target = target
        followups = ()
        if result.character_wound is not None or result.profile_wound is not None or result.pending_character_wound is not None:
            raise ValueError('first Staggered invented a Wound')
    elif forced_defeat is not None:
        if (result.character_wound is not None or result.profile_wound is not None
                or result.pending_character_wound is not None):
            raise ValueError('Dirty Coward cannot invent a Wound')
        base_target = forced_defeat.state
        followups = (forced_defeat.cause,)
    elif result.stagger is not None and not result.stagger.wound_requested:
        if any(value is not None for value in (result.character_wound,result.profile_wound,result.pending_character_wound)):
            raise ValueError('Give Ground or falling Prone cannot invent a Wound')
        base_target=replace(before,conditions=result.stagger.state)
        followups=()
        if result.stagger.gave_ground:
            from towr.domain.resolution_models import GiveGroundRequest,ConditionAfterGiveGroundRequest
            from towr.domain.attack_models import ConditionAfterGiveGroundSpec
            followups=(GiveGroundRequest(expected.kernel_request.id),*(ConditionAfterGiveGroundRequest(
                resolution_id=expected.kernel_request.id,condition=effect.condition,rule_id=effect.rule_id,
                classification=effect.classification,target_effect_immunities=expected.kernel_request.target_effect_immunities,
                broken_recovery_threshold=(effect.broken_recovery_threshold
                    if type(effect) is ConditionAfterGiveGroundSpec else 1))
                for effect in (*tuple(row for row in expected.kernel_request.attack.secondary_effects
                    if type(row) is ConditionAfterGiveGroundSpec),
                    *pc_attack_wound_condition_effects(expected.kernel_request))))
    elif isinstance(before,CharacterInjuryState):
        if result.profile_wound is not None:
            raise ValueError('PLAYER Wound cannot carry a profile-NPC Wound branch')
        pending_wound = result.pending_character_wound
        if pending_wound is None:
            raise ValueError('PLAYER Wound must preserve its pending Near Miss window')
        replace(pending_wound)
        wound_source = pending_wound.source_request
        kernel = expected.kernel_request
        actual_source = CharacterWoundLifecycleRollRequest(kernel.id+':wound-lifecycle',expected.target_id,
            CharacterWoundRequest(kernel.id+':wound',before,CharacterWoundType.PLAYER
                if expected.target_id in state.source.pc_activation_order else CharacterWoundType.CHAMPION,
                kernel.wound_dice_modifiers,kernel.wound_negation_options,
                fixed_entry=kernel.fixed_character_wound))
        replace(wound_source)
        replace(wound_source.wound)
        _same(wound_source,actual_source,'PC Wound pool/options/IDs differ from the actual ordinary Attack')
        base_target = pending_wound.wound_result.state
        _same((result.character_wound,result.wound_effect),
            (pending_wound.wound_result,None),'PC Wound effects preceded its Fate window')
        followups = ()
        if pending_wound.wound_result.negated_by_rule_id is not None:
            followups = (ConsumeWoundNegationRequest(expected.kernel_request.id,
                pending_wound.wound_result.negated_by_rule_id),)
    else:
        if result.character_wound is not None or result.pending_character_wound is not None:
            raise ValueError('NPC profile Wound cannot carry a PLAYER lifecycle branch')
        from towr.rules.injury_resolution import profile_wound_request_for_impact
        from towr.domain.injury_models import validate_profile_wound_result_provenance
        kernel = expected.kernel_request
        injury = before if result.stagger is None else replace(before,conditions=result.stagger.state)
        source = profile_wound_request_for_impact(kernel,injury)
        profile = result.profile_wound
        validate_profile_wound_result_provenance(source,profile)
        base_target = profile.state
        followups = ()
        if profile.negated_by_rule_id is not None:
            followups = (ConsumeWoundNegationRequest(kernel.id,profile.negated_by_rule_id),)
        if profile.wounds_inflicted > 0:
            followups = (*followups,profile.state_change)
    kernel = expected.kernel_request
    accepted_profile_wound = result.profile_wound is not None and result.profile_wound.wounds_inflicted > 0
    stagger_wound_apps = ()
    if accepted_profile_wound and result.stagger is not None:
        base_target,stagger_wound_apps = expected_pc_attack_wound_conditions(kernel,base_target,stagger=True)
    target,applications,secondary_rules = expected_pc_hit_target(kernel,result.attack.outcome,base_target)
    if stagger_wound_apps:
        applications = (*stagger_wound_apps,*applications)
        secondary_rules = tuple(dict.fromkeys((*secondary_rules,
            *(rule for item in stagger_wound_apps for rule in item.applied_rule_ids))))
    elif accepted_profile_wound or (
            result.stagger is not None and not result.stagger.wound_requested and not result.stagger.gave_ground):
        target,wound_apps = expected_pc_attack_wound_conditions(kernel,target,
            stagger_only=not accepted_profile_wound)
        applications = (*applications,*wound_apps)
        secondary_rules = tuple(dict.fromkeys((*secondary_rules,
            *(rule for item in wound_apps for rule in item.applied_rule_ids))))
    if unarmed and result.attack.outcome is AttackOutcome.HIT:
        application=_unarmed_application(replace(expected.kernel_request,target_state=before),result.attack)
        applications=(application,*applications)
    if is_net_impact(expected.kernel_request.attack.impact_spec):
        canonical_net = expected_net_resolution(expected.kernel_request,result.attack)
        target,applications,secondary_rules = (canonical_net.target_state,canonical_net.condition_applications,
            canonical_net.applied_secondary_rule_ids)
    if forced_defeat is not None:
        secondary_rules = (*forced_defeat.applied_rule_ids,*secondary_rules)
    if (expected.kernel_request.first_stagger_wound is not None and result.attack.outcome is AttackOutcome.HIT
            and staggered_impact
            and (unarmed or not condition_forces_wound(expected.kernel_request,result.attack))):
        secondary_rules = (expected.kernel_request.first_stagger_wound.rule_id,*secondary_rules)
    if result.stagger is not None and result.stagger.gave_ground:
        from towr.domain.attack_models import ConditionAfterGiveGroundSpec
        # K1 records on-hit effects before retreat triggers and the nearby wave.
        secondary_rules = tuple(dict.fromkeys((*secondary_rules,
            *(effect.rule_id for effect in kernel.attack.secondary_effects
                if type(effect) is ConditionAfterGiveGroundSpec),
            *(effect.rule_id for effect in pc_attack_wound_condition_effects(kernel)))))
    if result.attack.outcome is AttackOutcome.HIT:
        for effect in expected.kernel_request.attack.secondary_effects:
            if type(effect) is NearbyTargetsStaggerSpec:
                followups = (*followups,NearbyTargetsStaggerRequest(expected.kernel_request.id,effect.rule_id))
                secondary_rules = (*secondary_rules,effect.rule_id)
    _same((result.target_state,result.condition_applications,result.applied_secondary_rule_ids),
        (target,applications,secondary_rules),'PC Attack changed its canonical on-hit Condition application or target')
    _same(result.follow_ups,followups,'PC Attack altered mandatory follow-up order')
    hit_sources = net_sources = None
    if member is not None and expected.target_id == pc_actor:
        hit_sources = (*member.hit_condition_sources,*hit_condition_sources_from_attack(expected,result))
    elif member is not None:
        hit_sources = member.hit_condition_sources
    if member is not None:
        net_sources = (*member.net_condition_sources,*(net_condition_sources_from_attack(expected,result)
            if expected.target_id==pc_actor else ()))
    updates=dict(**target_updates(hit_sources=hit_sources,net_sources=net_sources),
        pending=result.follow_ups,pending_wound=pending_wound,
        pending_actor_id=pending_owner if result.follow_ups or pending_wound is not None else None)
    if result.stagger is not None and result.stagger.gave_ground:
        updates['pending_actor_id']=expected.target_id
    return updates


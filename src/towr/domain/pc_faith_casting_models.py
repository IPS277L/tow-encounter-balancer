"""Concrete existing Casting phases admitted by the enclosing Faith journal.

The ordinary Casting/Miscast owners still authenticate actions, Tests, Fate,
targets and recorded dice. These adapters connect their real physical prices
and health to Morr; they never issue another action or fabricate an Attack.
"""
from __future__ import annotations
from dataclasses import replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.injury_models import ProfileWoundResult


def faith_casting_proof_types():
    from towr.domain.pc_countercasting_models import CASTING_WINDOW_PROOFS
    from towr.domain.pc_magic_models import MAGIC_PROOFS
    return (*CASTING_WINDOW_PROOFS,*MAGIC_PROOFS)


def faith_casting_proof_id(proof):
    from towr.domain.pc_smash_models import PcSmashOpposition
    from towr.domain.pc_pit_of_despair_models import PcPitDeadline
    from towr.domain.pc_countercasting_models import (
        PcCastingTestProof,PcCastingCommitProof,PcCountercastingProof,PcCountercastingMiscastProof,
    )
    from towr.domain.pc_magic_models import (
        PcCastingProof,PcMagicInterruptionProof,PcMiscastRollProof,PcMagicEffectProof,
        PcMagicCleanupProof,PcNpcMagicRecoverProof,PcPettyHazardExposure,
    )
    if type(proof) is PcCastingTestProof:return proof.request.id+':test-phase'
    if type(proof) is PcCastingCommitProof:return proof.casting.request.id+':commit-phase'
    if type(proof) in (PcCastingProof,PcCountercastingProof,PcNpcMagicRecoverProof,PcSmashOpposition):
        return proof.request.id
    if type(proof) is PcCountercastingMiscastProof:return proof.reaction_id+':prepare-miscast'
    if type(proof) is PcMagicInterruptionProof:return proof.source_action_id+':casting-interruption'
    if type(proof) is PcMiscastRollProof:return proof.request.resolution_id
    if type(proof) is PcMagicEffectProof:return proof.task.id
    if type(proof) is PcMagicCleanupProof:return proof.source_id+':magic-cleanup'
    if type(proof) is PcPettyHazardExposure:return proof.id+':exposure'
    if type(proof) is PcPitDeadline:return proof.id
    raise TypeError('this is not an admitted concrete Casting phase')


def faith_magic_wound_source(state,roll):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult
    from towr.domain.resolution_models import StaggerImpactResult
    from towr.domain.wound_interception_models import DeferredCharacterWound
    for proof in reversed(state.history):
        if type(proof) is not PcMagicEffectProof:continue
        result=proof.result
        actual=(result if type(result) in (CharacterWoundLifecycleRollResult,DeferredCharacterWound) else
            (result.pending_character_wound or result.deferred_character_wound)
                if type(result) is StaggerImpactResult else None)
        if actual is not None and _same(actual,roll):return proof
    return None


def faith_magic_pending_actor(state):
    if state.pending_actor_id is None:return None
    if state.pending_wound is not None:
        return state.pending_actor_id if faith_magic_wound_source(state,state.pending_wound) is not None else None
    if not state.pending:return None
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleCompletionResult
    from towr.domain.resolution_models import StaggerImpactResult
    from towr.domain.wound_interception_models import DeferredCharacterWound
    for proof in reversed(state.history):
        if type(proof) is PcWoundCompletionProof:
            completion=proof.completion
            if (completion.source_request.roll.source_request.target_id==state.pending_actor_id
                    and faith_magic_wound_source(state,completion.source_request.roll) is not None):
                followups=() if completion.wound_effect is None else completion.wound_effect.follow_ups
            else:continue
        elif type(proof) is PcMagicEffectProof and proof.task.target_id==state.pending_actor_id:
            result=proof.result
            followups=((result,) if type(result) is DeferredCharacterWound else
                proof.monstrosity_reaction.follow_ups if proof.monstrosity_reaction is not None else
                result.follow_ups if type(result) is StaggerImpactResult else
                result.wound_effect.follow_ups if type(result) is FixedCharacterWoundLifecycleCompletionResult else ())
        else:continue
        if any(_same(state.pending,followups[index:]) for index in range(len(followups))):return state.pending_actor_id
    return None


def _casting_test(proof):
    from towr.domain.pc_smash_models import PcSmashOpposition
    from towr.domain.pc_countercasting_models import PcCastingTestProof,PcCountercastingProof
    from towr.domain.pc_magic_models import PcCastingProof,guarded_casting_test
    if type(proof) in (PcCastingTestProof,PcCastingProof):
        return proof.actor_id,guarded_casting_test(proof.request.casting_request),proof.execution.casting.test,proof.glorious,True
    if type(proof) is PcCountercastingProof:
        from towr.domain.magic_willpower_models import guarded_magic_willpower_test
        return proof.actor_id,guarded_magic_willpower_test(proof.request),proof.result.test,proof.glorious,False
    if type(proof) is PcSmashOpposition:
        return proof.actor_id,proof.request,proof.test,proof.glorious,False
    return None


def faith_casting_hand_actors(state,proof):
    actual=_casting_test(proof)
    if actual is None or not actual[-1]:return frozenset()
    from towr.domain.pc_magic_models import magic_hand
    return frozenset((actual[0],)) if magic_hand(state,actual[0]) is not None else frozenset()


def validate_faith_casting_scope(state,proof):
    """Only actual existing owners/mandatory continuations, never a gate bypass."""
    from towr.domain.pc_magic_models import PcMagicEffectProof
    if type(proof) not in faith_casting_proof_types():return
    if type(proof) is PcMagicEffectProof:
        from towr.domain.resolution_models import StaggerImpactResult
        result=proof.result
        if type(result) is StaggerImpactResult and result.minion_stagger_defeat is not None:
            from towr.domain.faith_morr_magic_models import MorrMagicMinionDefeat
            from towr.domain.pc_magic_models import magic_effect_stagger_request
            MorrMagicMinionDefeat(state.source.id,magic_effect_stagger_request(state,proof.task),proof)


def project_faith_casting_mortality(state,proof,updates,protection):
    """Connect actual Test prices and literal existing spell/Miscast harm."""
    from towr.domain.faith_morr_death_models import (
        append_morr_mortality,MorrFixedCharacterWound,
    )
    from towr.domain.pc_morr_body_models import morr_character_body
    from towr.domain.pc_pit_of_despair_models import PcPitRelease, project_pit_release_mortality
    if type(proof) is PcPitRelease:
        return project_pit_release_mortality(state,proof,protection)
    target=protection.target_id
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing
    from towr.domain.pc_initial_material_models import PcInitialCombustion
    if type(proof) in (PcInitialAgeing, PcInitialCombustion) and proof.fact.actor_id == target:
        from towr.domain.pc_bilocation_combat import current_bilocation_target
        if proof.task.bilocation_target is not None and proof.task.bilocation_target != current_bilocation_target(state,target):
            return protection
        from towr.domain.pc_magic_models import magic_condition_request
        from towr.domain.faith_morr_magic_models import MorrMagicConditions, MorrMagicConditionPhase
        request = magic_condition_request(state, proof.task, protection.state.conditions)
        return append_morr_mortality(protection, MorrMagicConditions(state.source.id, proof.task,
            protection.state, request, proof.result.application if type(proof) is PcInitialAgeing else proof.result,
            MorrMagicConditionPhase.WITHOUT_WOUND))
    actual=_casting_test(proof)
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_models import PcMagicEffectProof
    if type(proof) is PcMagicEffectProof and proof.task.kind is PcMagicTaskKind.RECAST_SMASH_RESISTANCE:
        from towr.domain.pc_smash_models import recast_smash_holder_test,_current_holder
        holder, request = recast_smash_holder_test(state, proof.task)
        actual = (_current_holder(state,holder), request, proof.result, proof.glorious, False)
    if actual is not None and actual[0]==target and type(protection.state) is CharacterInjuryState:
        actor,request,test,glorious,casting=actual
        if casting:
            from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
            from towr.domain.pc_magic_models import magic_hand
            from towr.domain.weapon_inventory_models import WeaponGrip
            hand=magic_hand(state,actor)
            hands=() if hand is None else (WeaponGrip(hand.value),)
            protection=append_morr_mortality(protection,MorrBodyUse(
                faith_casting_proof_id(proof)+':body-use',target,protection.state,MorrBodyUseKind.CASTING,
                hands,morr_character_body(state,target).body_facts))
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
        if any(type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in protection.state.active_wound_effects):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            request=glorious.test if glorious is not None else request
            protection=append_morr_mortality(protection,MorrTestConsumption(target,protection.state,request,test))
    if type(proof) is not PcMagicEffectProof or proof.task.target_id!=target:return protection
    from towr.domain.resolution_models import StaggerImpactResult
    from towr.domain.condition_models import ConditionApplicationResult,Condition
    from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleCompletionResult
    from towr.domain.injury_models import ProfileWoundResult
    from towr.domain.pc_magic_models import magic_effect_stagger_request,magic_effect_profile_wound_request
    from towr.domain.faith_morr_magic_models import MorrMagicConditions,MorrMagicConditionPhase,MorrMagicProfileWound
    from towr.domain.wound_interception_models import DeferredCharacterWound
    result=proof.result
    from towr.domain.bilocation_impact_models import BilocationImpactReveal
    if type(result) is BilocationImpactReveal or getattr(result, 'bilocation_reveal', None) is not None:
        return protection
    if result is None and proof.task.bilocation_target is not None:
        return protection
    if proof.task.kind is PcMagicTaskKind.PIT_RESISTANCE and result is not None:
        from towr.domain.pc_pit_of_despair_models import pit_test
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
        request = pit_test(state,proof.task) if proof.glorious is None else proof.glorious.test
        if type(protection.state) is CharacterInjuryState and any(
                type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in protection.state.active_wound_effects):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            protection = append_morr_mortality(protection,MorrTestConsumption(target,protection.state,request,result))
        if result.effective_successes >= proof.task.value:
            protection = append_morr_mortality(protection,MorrMagicConditions(state.source.id,proof.task,
                protection.state,request,result,MorrMagicConditionPhase.WITHOUT_WOUND))
        return protection
    if proof.task.kind is PcMagicTaskKind.CURSE_OF_YEARS:
        from towr.domain.pc_magic_models import magic_condition_request
        request = magic_condition_request(state, proof.task, protection.state.conditions)
        return append_morr_mortality(protection, MorrMagicConditions(state.source.id, proof.task,
            protection.state, request, result.application, MorrMagicConditionPhase.WITHOUT_WOUND))
    if proof.task.kind is PcMagicTaskKind.NPC_NECROMANCY_HEAL:
        from towr.domain.faith_morr_magic_models import MorrNecromancyHeal
        if not result.revived and result.state != result.before:
            return append_morr_mortality(protection,MorrNecromancyHeal(state.source.id,proof.task,result))
        return protection
    if proof.task.kind is PcMagicTaskKind.BIG_SMARTZ and result is not None:
        from towr.domain.faith_morr_magic_models import MorrBigSmartz
        from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
        if result.before!=result.after:
            return append_morr_mortality(protection,MorrBigSmartz(canonical_pc_bound_frame(state),proof))
        return protection
    if proof.task.kind is PcMagicTaskKind.STAUNCH:
        from towr.domain.faith_morr_magic_models import MorrStaunchWound
        if result.state != result.before:
            return append_morr_mortality(protection, MorrStaunchWound(state.source.id, proof.task, result))
        return protection
    if proof.task.kind is PcMagicTaskKind.DEVOLVE_RESISTANCE and result is not None:
        from towr.domain.pc_bray_magic_models import devolve_test
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
        if type(protection.state) is CharacterInjuryState and any(type(effect) is WoundRestrictionEffect
                and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for effect in protection.state.active_wound_effects):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            request=proof.glorious.test if proof.glorious is not None else devolve_test(state,proof.task)
            return append_morr_mortality(protection,MorrTestConsumption(target,protection.state,request,result))
        return protection
    if proof.task.kind in (PcMagicTaskKind.RALLY, PcMagicTaskKind.CURSE_RESISTANCE,
            PcMagicTaskKind.MIND_RAZOR_RESISTANCE) and result is not None:
        from towr.domain.pc_formal_buff_models import rally_test
        from towr.domain.pc_cowardly_flight_models import curse_resistance
        from towr.domain.pc_illusion_spell_models import mind_razor_test
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
        rally = proof.task.kind is PcMagicTaskKind.RALLY
        razor = proof.task.kind is PcMagicTaskKind.MIND_RAZOR_RESISTANCE
        request = (rally_test(state, proof.task) if rally else mind_razor_test(state,proof.task) if razor
            else curse_resistance(state, proof.task).test)
        if proof.glorious is not None:
            request = proof.glorious.test
        if type(protection.state) is CharacterInjuryState and any(
                type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in protection.state.active_wound_effects):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            protection=append_morr_mortality(protection,MorrTestConsumption(target,protection.state,request,result))
        changes_condition = (result.effective_successes >= protection.state.conditions.broken_recovery_threshold
            if rally else not result.succeeded if razor else result.effective_successes < proof.task.value)
        if changes_condition:
            protection=append_morr_mortality(protection,MorrMagicConditions(state.source.id,proof.task,
                protection.state,request,result,MorrMagicConditionPhase.WITHOUT_WOUND))
        return protection
    if proof.task.kind is PcMagicTaskKind.SPELL_HAZARD and result is not None:
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
        if type(protection.state) is CharacterInjuryState and any(
                type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in protection.state.active_wound_effects):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            from towr.domain.pc_magic_models import magic_hazard_test
            request = proof.glorious.test if proof.glorious is not None else magic_hazard_test(state,proof.task)
            return append_morr_mortality(protection,MorrTestConsumption(target,protection.state,request,result))
        return protection
    if type(result) is DeferredCharacterWound:
        # The original target has no Wound yet. Its independently consumed
        # Tests/body prices remain; the actual recipient owns all Wound harm.
        return protection
    elif type(result) is StaggerImpactResult:
        request=magic_effect_stagger_request(state,proof.task)
        if result.minion_stagger_defeat is not None:
            from towr.domain.faith_morr_magic_models import MorrMagicMinionDefeat
            return append_morr_mortality(protection,MorrMagicMinionDefeat(state.source.id,request,proof))
        if result.deferred_character_wound is not None:
            candidate=result.deferred_character_wound.source_request.wound.state
        elif result.pending_character_wound is not None:
            candidate=result.pending_character_wound.source_request.wound.state
        elif result.profile_wound is not None:
            from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
            wound=profile_wound_request_for_impact(request,replace(request.target_state,conditions=result.stagger.state))
            candidate=wound.state
        else:candidate=result.state
        if candidate.conditions!=protection.state.conditions:
            phase=(MorrMagicConditionPhase.BEFORE_WOUND if result.character_wound is not None
                or result.profile_wound is not None else MorrMagicConditionPhase.WITHOUT_WOUND)
            protection=append_morr_mortality(protection,MorrMagicConditions(state.source.id,proof.task,
                protection.state,request,result,phase))
        if result.profile_wound is not None:
            protection=append_morr_mortality(protection,MorrMagicProfileWound(
                state.source.id,proof,wound,result.profile_wound,source=state))
    elif type(result) is ProfileWoundResult:
        from towr.rules.monstrosity_reaction_resolution import reaction_wound_request
        protection=append_morr_mortality(protection,MorrMagicProfileWound(state.source.id,proof,
            magic_effect_profile_wound_request(state,proof.task) if proof.monstrosity_request is None else
            reaction_wound_request(proof.monstrosity_request),result,source=state))
    elif type(result) is FixedCharacterWoundLifecycleCompletionResult:
        protection=append_morr_mortality(protection,MorrFixedCharacterWound(result))
    elif type(result) is ConditionApplicationResult:
        from towr.domain.pc_magic_models import magic_condition_request
        request=magic_condition_request(state,proof.task,protection.state.conditions)
        protection=append_morr_mortality(protection,MorrMagicConditions(state.source.id,proof.task,
            protection.state,request,result,MorrMagicConditionPhase.WITHOUT_WOUND))
    elif proof.task.kind is PcMagicTaskKind.DESTROY_UNDEAD:
        from towr.domain.pc_necromancy_models import MorrNecromanticDestruction, destroy_undead_cast
        protection = append_morr_mortality(protection, MorrNecromanticDestruction(
            state.source.id, destroy_undead_cast(state.history, proof.task), proof.task, protection.state))
    elif proof.task.kind is PcMagicTaskKind.DEATH:
        if state.magic_pending.miscast_roll is not None:
            protection=append_morr_mortality(protection,_catastrophe(state,proof))
        else:
            from towr.domain.pc_pit_of_despair_models import MorrPitDeath, PcPitDeadline
            deadline = next(row for row in reversed(state.history) if type(row) is PcPitDeadline
                and row.id+':death' == proof.task.id)
            protection = append_morr_mortality(protection,MorrPitDeath(deadline,proof.task,protection.state))
    return protection


def _catastrophe(state,proof):
    from towr.domain.faith_morr_miscast_models import MorrCatastrophicMiscast
    from towr.domain.miscast_effect_models import MiscastCatastrophicDeathRequest,MiscastEffectTarget
    from towr.domain.pc_magic_models import PcMiscastRollProof
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.resolution_models import TargetInjuryPolicy
    from towr.rules.miscast_effect_resolution import resolve_catastrophic_death
    roll=state.magic_pending.miscast_roll
    paid=next((row for row in reversed(state.history) if type(row) is PcMiscastRollProof
        and row.result==roll),None)
    if paid is None:raise ValueError('Catastrophic harm lost its actual Miscast roll')
    target=proof.task.target_id
    policy=(TargetInjuryPolicy.PLAYER if target in state.source.pc_activation_order
        else pc_actor_npc_snapshot(state,target).definition.injury_policy)
    request=MiscastCatastrophicDeathRequest(proof.task.id,roll.effect_request,roll.state,
        MiscastEffectTarget(target,policy,pc_actor_injury(state,target)))
    return MorrCatastrophicMiscast(paid.request,roll,request,resolve_catastrophic_death(request))

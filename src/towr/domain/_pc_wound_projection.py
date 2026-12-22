"""Tabular, profile and pending Wound projections through one finalizer."""

from dataclasses import replace
from towr.domain._pc_heavy_wound_projection import body_consequence, clutch_candidates
from towr.domain._pc_projection_common import _same
from towr.domain._pc_wound_evidence import _canonical_wound_effect
from towr.domain.condition_models import Condition
from towr.domain.fate_models import FATE_BURN_RULE_ID, FATE_SESSION_RULE_ID, _expected_fate_burn
from towr.domain.fate_near_miss_models import FateNearMissApplicationRequest, _near_miss_applied_rule_ids
from towr.domain.injury_models import (
    MinionStaggerDefeatCause, ProfileNpcType, ProfileStateChangeRequest, WoundConditionEffect,
    WoundConsequence, WoundConsequenceRequest, WoundEffectDuration, WoundEnduranceFailure,
    WoundEnduranceTestRequest,
)
from towr.domain.minion_defeat_models import MinionDefeatDecision
from towr.domain.pc_backup_weapon_models import pc_preferred_weapon_hand
from towr.domain.pc_demigryph_models import latest_pc_kernel_attack, pc_kernel_resolution
from towr.domain.pc_fate_test_models import validate_pc_test_fate
from towr.domain.pc_flagellant_models import (
    PcFlagellantMissWoundProof, build_pc_flagellant_miss_wound, expected_flagellant_miss_wound,
)
from towr.domain.pc_heavy_wound_models import critical_for_incidental_hand_use
from towr.domain.pc_melee_result_models import (
    PcAttackerStaggerProof, PcBackupWeaponDrawProof, PcBodyConsequenceProof, PcEnduranceProof,
    PcHandDropProof, PcHandSwapProof, PcMinionStaggerDefeatProof, PcProfileWoundProof, PcTimedWound,
    PcWoundChoiceProof, PcWoundCompletionProof, _decline, _party_update, _pc_test,
    _ready, build_pc_wound_completion, pc_after_test,
)
from towr.domain.pc_npc_distraction_models import (
    distraction_from_profile_wound, replace_npc_distraction,
)
from towr.domain.pc_npc_wound_models import (
    elf_merchant_profile_wound_state, official_profile_wound_state,
    pc_npc_drained_profile_wound_state, pc_npc_prone_profile_wound_state,pc_creature_profile_wound_state,
)
from towr.domain.test_models import Skill
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleOutcome, _completion_rule_ids, _state_after_near_miss,
)


def project_pc_wound_step(state,proof,finish,*,pc_actor,member,draw_hand):
    combat,scenario=state.round_state,state.source
    if isinstance(proof,PcWoundCompletionProof):
        pending = state.pending_wound
        if pending is None:
            raise ValueError('no pending PLAYER Wound can be completed')
        expected = build_pc_wound_completion(state)
        if expected.near_miss is None:
            _decline(state,proof.fate_decline,pc_actor,pending.request_id,'wound')
        elif proof.fate_decline is not None:
            raise ValueError('a selected Near Miss burn cannot also decline Fate')
        replace(proof.completion)
        if proof.completion.daily_registration is not None:
            replace(proof.completion.daily_registration.source_request)
            replace(proof.completion.daily_registration)
        _same(proof.completion.source_request,expected,'Near Miss completion differs from the current actual roll/history')
        if not pending.wound_result.wound_accepted:
            if (proof.completion.outcome is not CharacterWoundLifecycleOutcome.NEGATED
                    or proof.completion.state != member.injury
                    or proof.completion.daily_wounds != member.daily_wounds
                    or any(value is not None for value in (proof.completion.fate_burn,
                        proof.completion.near_miss_application, proof.completion.daily_registration,
                        proof.completion.wound_effect))):
                raise ValueError('an owned non-Fate negation cannot apply Wound effects or spend Fate')
            return finish(pending_wound=None)
        if expected.near_miss is not None:
            if proof.completion.outcome is not CharacterWoundLifecycleOutcome.NEAR_MISS:
                raise ValueError('the selected strategy must negate this Wound with Near Miss')
            burn = proof.completion.fate_burn
            replace(burn)
            _same(burn.source_request,expected.near_miss,'Near Miss burn replaced its current Fate source')
            _same((burn.burn,burn.proof,burn.state,burn.effect_request),_expected_fate_burn(expected.near_miss),
                'Near Miss burn changed its canonical resource transition')
            _same((burn.request_id,burn.rule_id,burn.previous_state,burn.applied_rule_ids),
                (expected.near_miss.id,expected.near_miss.rule_id,expected.near_miss.state,
                    (FATE_SESSION_RULE_ID,FATE_BURN_RULE_ID,expected.near_miss.rule_id)),
                'Near Miss burn changed canonical provenance header types')
            application = proof.completion.near_miss_application
            replace(application.source_request)
            replace(application)
            application_source = FateNearMissApplicationRequest(expected.id+':near-miss-application',
                burn.state.session_id,pc_actor,burn,pending.source_request.wound,pending.wound_result,
                expected.consumed_near_miss_effect_ids)
            _same(application.source_request,application_source,'Near Miss application replaced its exact source')
            _same((application.request_id,application.rule_id,application.session_id,
                application.target_id,application.applied_rule_ids),
                (application_source.id,application_source.rule_id,application_source.session_id,
                application_source.target_id,_near_miss_applied_rule_ids(application_source)),
                'Near Miss application changed canonical provenance header types')
            _same((application.fate_state,application.previous_state,application.state,
                application.cancelled_wound,application.discarded_effect_request,
                application.previous_consumed_effect_ids,application.consumed_effect_ids,
                proof.completion.state,proof.completion.daily_wounds),
                (burn.state,pending.wound_result.state,pending.source_request.wound.state,
                pending.wound_result.state.wounds[-1],pending.wound_result.effect_request,
                expected.consumed_near_miss_effect_ids,(*expected.consumed_near_miss_effect_ids,burn.effect_request.id),
                _state_after_near_miss(expected),member.daily_wounds),
                'Near Miss application changed canonical cancelled Wound or retained state types')
            completed = proof.completion
            _same((completed.request_id,completed.rule_id,completed.outcome,completed.wound_result,
                completed.previous_state,completed.previous_daily_wounds,
                completed.previous_consumed_roll_ids,completed.consumed_roll_ids,
                completed.previous_consumed_near_miss_effect_ids,completed.consumed_near_miss_effect_ids,
                completed.applied_rule_ids,completed.daily_registration,completed.wound_effect),
                (expected.id,expected.rule_id,CharacterWoundLifecycleOutcome.NEAR_MISS,pending.wound_result,
                expected.current_state,expected.daily_wounds,expected.consumed_roll_ids,
                (*expected.consumed_roll_ids,pending.request_id),expected.consumed_near_miss_effect_ids,
                (*expected.consumed_near_miss_effect_ids,burn.effect_request.id),
                _completion_rule_ids(expected,burn,application,None,None),None,None),
                'Near Miss completion changed canonical provenance header/history types')
            return finish(party=_party_update(state,pc_actor,injury=proof.completion.state,
                fate=proof.completion.fate_burn.state),pending_wound=None)
        if proof.completion.outcome is not CharacterWoundLifecycleOutcome.ACCEPTED:
            raise ValueError('selected Fate refusal cannot silently negate or burn a Wound')
        _canonical_wound_effect(proof.completion)
        from towr.domain.pc_hit_condition_models import pc_committed_wound_injury
        injury = pc_committed_wound_injury(state,proof.completion)
        new_timed = tuple(PcTimedWound(e,proof.completion.request_id,
            combat.round_number+int(pc_actor in combat.completed_turn_entity_ids))
            for e in injury.active_wound_effects if isinstance(e,WoundConditionEffect)
            and e.duration is WoundEffectDuration.END_OF_NEXT_TURN and e not in member.injury.active_wound_effects)
        updated_combat = combat
        # An own-turn fatal consequence still owes the real end phase.  Keep
        # its executed slot/active turn until TurnEnd closes that clock; only
        # participants dying outside their own turn are immediately excluded.
        active_pc = combat.active_turn is not None and combat.active_turn.actor_id == pc_actor
        if injury.dead and not active_pc and pc_actor not in (*combat.completed_turn_entity_ids,*combat.excluded_turn_entity_ids):
            updated_combat = replace(combat,excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids,pc_actor))
        return finish(round_state=updated_combat,
            party=_party_update(state,pc_actor,injury=injury,daily_wounds=proof.completion.daily_wounds,
                timed_wounds=(*member.timed_wounds,*new_timed)),pending_wound=None,
            pending=(*proof.completion.wound_effect.follow_ups,*state.pending))
    if isinstance(proof,PcEnduranceProof):
        if state.pending_wound is not None or not state.pending or state.pending[0] != proof.request:
            raise ValueError('Endurance is detached from the next mandatory Wound request')
        if not isinstance(proof.request,WoundEnduranceTestRequest):
            raise TypeError('Wound Endurance requires its actual request')
        expected_test = _pc_test(state,pc_actor,proof.request.test_id,Skill.ENDURANCE)
        if type(proof.result.succeeded) is not bool:
            raise TypeError('Endurance success must be a bool')
        _same(proof.test_request,expected_test,'Endurance changed the actual Toughness/Skill/modifiers')
        _,pc_fate = validate_pc_test_fate(state,pc_actor,Skill.ENDURANCE,expected_test,
            proof.test,proof.fate_decline,proof.glorious)
        injury = pc_after_test(state,pc_actor)
        more = ()
        timed = member.timed_wounds
        if not proof.test.succeeded:
            if proof.request.failure in (WoundEnduranceFailure.DROP_RANDOM_HAND_ITEM,WoundEnduranceFailure.LOSE_D10_TEETH,
                    WoundEnduranceFailure.LOSE_RANDOM_FINGER,WoundEnduranceFailure.LOSE_RANDOM_EYE):
                consequence = {WoundEnduranceFailure.DROP_RANDOM_HAND_ITEM:WoundConsequence.DROP_RANDOM_HAND_ITEM,
                    WoundEnduranceFailure.LOSE_D10_TEETH:WoundConsequence.LOSE_D10_TEETH,
                    WoundEnduranceFailure.LOSE_RANDOM_FINGER:WoundConsequence.LOSE_RANDOM_FINGER,
                    WoundEnduranceFailure.LOSE_RANDOM_EYE:WoundConsequence.LOSE_RANDOM_EYE}[proof.request.failure]
                more = (WoundConsequenceRequest(proof.request.wound_sequence,consequence,proof.request.rule_id),)
            else:
                condition = Condition.PRONE if proof.request.failure is WoundEnduranceFailure.FALL_PRONE else Condition.BLINDED
                duration = WoundEffectDuration.UNTIL_REMOVED if condition is Condition.PRONE else WoundEffectDuration.END_OF_NEXT_TURN
                effect = WoundConditionEffect(proof.request.wound_sequence,condition,duration)
                effects = injury.active_wound_effects if effect in injury.active_wound_effects else (*injury.active_wound_effects,effect)
                injury = replace(injury,active_wound_effects=effects,conditions=injury.conditions.with_condition(condition))
                if duration is WoundEffectDuration.END_OF_NEXT_TURN and not any(t.effect == effect for t in timed):
                    timed = (*timed,PcTimedWound(effect,proof.request.test_id,
                        combat.round_number+int(pc_actor in combat.completed_turn_entity_ids)))
        _same((proof.result.request,proof.result.state,proof.result.succeeded,proof.result.follow_ups),
            (proof.request,injury,proof.test.succeeded,more),'Endurance result has forged consequences')
        return finish(party=_party_update(state,pc_actor,injury=injury,timed_wounds=timed,fate=pc_fate),pending=(*more,*state.pending[1:]))
    if isinstance(proof,PcHandDropProof):
        if state.pending_wound is not None or not state.pending or state.pending[0] != proof.source:
            raise ValueError('random hand is detached from the next Wound consequence')
        if proof.source.consequence is not WoundConsequence.DROP_RANDOM_HAND_ITEM:
            raise ValueError('unsupported random-hand consequence')
        changed = body_consequence(member,PcBodyConsequenceProof(proof.source,proof.die,proof.hand))
        return finish(party=_party_update(state,pc_actor,weapon_inventory=changed.weapon_inventory,body_facts=changed.body_facts,shield=changed.shield),pending=state.pending[1:])
    if isinstance(proof,PcBodyConsequenceProof):
        if state.pending_wound is not None or not state.pending or state.pending[0] != proof.source:
            raise ValueError('anatomical consequence is detached from its actual mandatory source')
        replace(proof.source)
        changed = body_consequence(member,proof)
        return finish(party=_party_update(state,pc_actor,injury=changed.injury,weapon_inventory=changed.weapon_inventory,
            body_facts=changed.body_facts,shield=changed.shield),pending=state.pending[1:])
    if isinstance(proof,PcWoundChoiceProof):
        from towr.domain.injury_models import WoundChoice, WoundChoiceResult, WoundChoiceRequest
        request = state.pending[0] if state.pending else None
        if state.pending_wound is not None or not isinstance(request,WoundChoiceRequest):
            raise ValueError('clutch decision must follow its actual Wound choice request')
        replace(request)
        expected_choice = WoundChoice.DROP_AND_CLUTCH_STOMACH if clutch_candidates(member) else WoundChoice.BECOME_DEFENCELESS
        injury = member.injury
        more = ()
        if expected_choice is WoundChoice.DROP_AND_CLUTCH_STOMACH:
            more = (WoundConsequenceRequest(request.wound_sequence,WoundConsequence.DROP_ONE_HAND_ITEM_AND_CLUTCH_STOMACH,request.rule_id),)
        else:
            effect = WoundConditionEffect(request.wound_sequence,Condition.DEFENCELESS,WoundEffectDuration.UNTIL_REMOVED)
            injury = replace(injury,conditions=injury.conditions.with_condition(Condition.DEFENCELESS),
                active_wound_effects=(*injury.active_wound_effects,effect) if effect not in injury.active_wound_effects else injury.active_wound_effects)
        _same(proof.result,WoundChoiceResult(request,injury,expected_choice,more),'clutch choice changed its source, selected policy or consequence')
        return finish(party=_party_update(state,pc_actor,injury=injury),pending=(*more,*state.pending[1:]))
    if isinstance(proof,PcBackupWeaponDrawProof):
        _ready(state)
        replace(proof)
        if (draw_hand is None or proof.actor_id != pc_actor or proof.hand is not draw_hand
                or proof.previous_hand is not member.weapon_hand):
            raise ValueError('backup draw changed its actual own turn, policy, hand or primary source')
        from towr.domain.pc_weapon_inventory import _swapped_member
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        selected=next(item for item in member.weapon_inventory.items
            if item.kind is state.source.participant(pc_actor).backup_weapon_policy.weapon
            and item.source.initial_location is WeaponItemLocation.CARRIED)
        drawn=_swapped_member(state,pc_actor,selected.id,forecast=False,stow_other_weapons=True)
        if drawn is None:
            raise ValueError('fixed backup draw has no actual carried item and legal hand')
        return finish(party=_party_update(state,pc_actor,weapon_inventory=drawn.weapon_inventory,
            injury=critical_for_incidental_hand_use(replace(member,
                injury=critical_for_incidental_hand_use(member,member.weapon_hand)),draw_hand)))
    if isinstance(proof,PcHandSwapProof):
        _ready(state)
        if combat.active_turn is None or combat.active_turn.actor_id != pc_actor or combat.active_turn.action_slots:
            raise ValueError('incidental weapon swap requires its own unreserved turn')
        if member.injury.conditions.has(Condition.DEFENCELESS):
            raise ValueError('Defenceless actor cannot perform an incidental weapon swap')
        hand = pc_preferred_weapon_hand(state,pc_actor)
        if member.weapon_hand is None or hand is None or hand is member.weapon_hand:
            raise ValueError('no supported beneficial held-weapon swap exists')
        if proof.previous_hand is not member.weapon_hand or proof.hand is not hand:
            raise ValueError('held-weapon swap changed its full current hand source')
        return finish(party=_party_update(state,pc_actor,weapon_hand=hand,
            injury=critical_for_incidental_hand_use(member,hand)))
    if type(proof) is PcFlagellantMissWoundProof:
        request = build_pc_flagellant_miss_wound(state)
        if request is None:
            raise ValueError('no pending miss permits Feel No Pain for this actor')
        replace(proof)
        actor = combat.active_turn.actor_id
        _same((proof.actor_id,proof.source,proof.previous_injury),
            (actor,state.pending[0],state.enemy(actor).state.injury),'miss Feel No Pain changed its actual actor/source')
        from towr.domain.pc_talisman_models import actor_has_talisman
        from towr.domain.talisman_models import TalismanKind
        if actor_has_talisman(state,actor,TalismanKind.PROTECTION)!=(proof.wound.talisman_protection is not None):
            raise ValueError('Feel No Pain requires its actual Talisman before Wound')
        _same(proof.wound,expected_flagellant_miss_wound(request,proof.wound.talisman_protection),
            'miss Feel No Pain detached from its complete profile Wound/ACK')
        from towr.domain.pc_actor_models import pc_actor_npc_update
        return finish(**pc_actor_npc_update(state,actor,injury=proof.wound.state),pending=state.pending[1:])
    if isinstance(proof,PcAttackerStaggerProof):
        if build_pc_flagellant_miss_wound(state) is not None:
            raise ValueError('selected Feel No Pain must replace this miss Staggered')
        if state.pending_wound is not None or not state.pending or state.pending[0] != proof.source:
            raise ValueError('miss Staggered is detached from its pending Attack')
        from towr.domain.pc_companion_attack_models import kernel_condition_actor
        actor = kernel_condition_actor(state, latest_pc_kernel_attack(state))
        if actor == pc_actor:
            injury = replace(member.injury,conditions=member.injury.conditions.with_condition(Condition.STAGGERED))
            return finish(party=_party_update(state,pc_actor,injury=injury),pending=state.pending[1:])
        from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update
        old = pc_actor_injury(state,actor)
        return finish(**pc_actor_npc_update(state,actor,
            injury=replace(old,conditions=old.conditions.with_condition(Condition.STAGGERED))),pending=state.pending[1:])
    if isinstance(proof,PcMinionStaggerDefeatProof):
        if type(proof.source) is not MinionStaggerDefeatCause:
            raise TypeError('fleeing defeat requires its exact typed cause')
        replace(proof.source)
        if state.pending_wound is not None or not state.pending or state.pending[0] != proof.source:
            raise ValueError('fleeing defeat is detached from its pending Attack')
        attack = latest_pc_kernel_attack(state,
            kernel_request_id=proof.source.source_id.removesuffix(':minion-stagger-defeat'))
        defeat = pc_kernel_resolution(attack).minion_stagger_defeat
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_actor_npc_update, pc_companion
        if (defeat is None or defeat.cause != proof.source or attack.request.target_id != proof.source.target_id
                or pc_actor_npc_snapshot(state,proof.source.target_id).state.injury != defeat.state):
            raise ValueError('fleeing defeat lacks its actual Attack/target/cause')
        target = proof.source.target_id
        enemy = pc_actor_npc_snapshot(state,target)
        from towr.domain.pc_minion_defeat_models import minion_defeat_equipment_snapshot
        dropped=minion_defeat_equipment_snapshot(enemy)
        updated = combat
        if (target in tuple(p.entity_id for p in combat.participants)
                and (combat.active_turn is None or combat.active_turn.actor_id != target)
                and target not in (*combat.completed_turn_entity_ids,*combat.excluded_turn_entity_ids)):
            updated = replace(combat,excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids,target))
        return finish(**pc_actor_npc_update(state,target,snapshot=dropped),
            round_state=updated,pending=state.pending[1:])
    if isinstance(proof,PcProfileWoundProof):
        if (type(proof.source) is not ProfileStateChangeRequest
                or not isinstance(proof.source.npc_type,ProfileNpcType)
                or type(proof.source.previous_wounds) is not int
                or type(proof.source.current_wounds) is not int
                or type(proof.source.defeated) is not bool):
            raise TypeError('profile Wound acknowledgement requires canonical change fields')
        if state.pending_wound is not None or not state.pending or state.pending[0] != proof.source:
            raise ValueError('defeat disposition is detached from its pending profile change')
        attack = latest_pc_kernel_attack(state)
        from towr.domain.pc_monstrosity_models import actual_profile_attack_wound,actual_profile_attack_target
        target = actual_profile_attack_target(state,attack)
        profile_wound=actual_profile_attack_wound(state,attack)
        if target == pc_actor or profile_wound is None or proof.source != profile_wound.state_change:
            raise ValueError('profile Wound acknowledgement requires its actual NPC Attack')
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_actor_npc_update, pc_companion
        companion = pc_companion(state,target)
        from towr.domain.pc_summon_registry_models import pc_summon
        summon=pc_summon(state,target)
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        arrival=pc_reinforcement(state,target)
        if summon is not None or arrival is not None:
            creature=summon if summon is not None else arrival
            from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
            _same(proof.decision,pc_profile_wound_decision(state,attack) if proof.source.defeated else None,
                'creature defeat must retain its actual GM outcome')
            from towr.rules.kernel import profile_wound_request_for_kernel
            resolution=pc_kernel_resolution(attack)
            from towr.domain.pc_monstrosity_models import current_monstrosity_reaction
            from towr.rules.monstrosity_reaction_resolution import reaction_wound_request
            reaction=current_monstrosity_reaction(state)
            wound=(profile_wound_request_for_kernel(attack.request.kernel_request,resolution) if reaction is None
                else reaction_wound_request(reaction.request))
            injury=pc_creature_profile_wound_state(creature.source,
                creature.snapshot.state.injury,wound,profile_wound)
            distractions=state.npc_distractions
            if not proof.source.defeated and arrival is not None:
                # Only canonical definitions can supply these existing bands;
                # an authored numeric profile receives no inferred ability.
                if arrival.source.abilities is None:
                    for apply in (official_profile_wound_state,elf_merchant_profile_wound_state,
                            pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state):
                        injury=apply(arrival.snapshot.definition,injury,proof.source)
                from towr.domain.pc_npc_source_registry import pc_npc_source
                cause=distraction_from_profile_wound(scenario,attack,proof.source,
                    target_source=pc_npc_source(state,target),state=state)
                if cause is not None:
                    injury=replace(injury,conditions=injury.conditions.with_condition(Condition.DISTRACTED))
                    distractions=replace_npc_distraction(state,distractions,cause)
            updated=combat
            if (proof.source.defeated and target in tuple(row.entity_id for row in combat.participants)
                    and (combat.active_turn is None or combat.active_turn.actor_id != target)
                    and target not in (*combat.completed_turn_entity_ids,*combat.excluded_turn_entity_ids)):
                updated=replace(combat,excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids,target))
            return finish(round_state=updated,pending=state.pending[1:],npc_distractions=distractions,
                **pc_actor_npc_update(state,target,injury=injury))
        if companion is not None:
            from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
            _same(proof.decision,pc_profile_wound_decision(state,attack) if proof.source.defeated else None,
                'companion defeat cannot invent a caller/GM decision or omit mandatory death')
            updated = combat
            if (proof.source.defeated and target in tuple(p.entity_id for p in combat.participants)
                    and (combat.active_turn is None or combat.active_turn.actor_id != target)
                    and target not in (*combat.completed_turn_entity_ids,*combat.excluded_turn_entity_ids)):
                updated = replace(combat,excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids,target))
            from towr.domain.pc_companion_effect_models import companion_profile_wound_injury
            injury = companion_profile_wound_injury(state,target,proof.source)
            return finish(round_state=updated,pending=state.pending[1:],
                **pc_actor_npc_update(state,target,injury=injury))
        if not proof.source.defeated:
            if proof.decision is not None:
                raise ValueError('a living NPC cannot receive a defeat disposition')
            enemy = state.enemy(target)
            injury = official_profile_wound_state(enemy.definition,enemy.state.injury,proof.source)
            injury = elf_merchant_profile_wound_state(enemy.definition,injury,proof.source)
            injury = pc_npc_drained_profile_wound_state(enemy.definition,injury,proof.source)
            injury = pc_npc_prone_profile_wound_state(enemy.definition,injury,proof.source)
            from towr.domain.pc_npc_source_registry import pc_npc_source
            cause=distraction_from_profile_wound(scenario,attack,proof.source,
                target_source=pc_npc_source(state,target),state=state)
            distractions=state.npc_distractions
            if cause is not None:
                injury=replace(injury,conditions=injury.conditions.with_condition(Condition.DISTRACTED))
                distractions=replace_npc_distraction(state,distractions,cause)
            return finish(**pc_actor_npc_update(state,target,injury=injury),pending=state.pending[1:],
                npc_distractions=distractions)
        if not isinstance(proof.decision,MinionDefeatDecision):
            raise TypeError('defeated NPC requires the typed caller/GM decision')
        replace(proof.decision)
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        _same(proof.decision,pc_profile_wound_decision(state,attack),
            'NPC disposition differs from actual mandatory death or caller/GM decision')
        updated = combat
        if ((combat.active_turn is None or combat.active_turn.actor_id != target)
                and target not in (*combat.completed_turn_entity_ids,*combat.excluded_turn_entity_ids)):
            updated = replace(combat,excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids,target))
        return finish(round_state=updated,pending=state.pending[1:])
    return None

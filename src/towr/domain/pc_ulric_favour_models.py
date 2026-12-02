"""Ulric Favour from actual native accepted Wounds and weapon Attacks.

This fold consumes completed Tests, never predictions or target selection.
The closed native journal retains each preceding frame for Condition sources.
"""
from dataclasses import replace


def pc_ulric_ledger(state,actor):
    from towr.domain.talent_models import DeityId
    from towr.domain.pc_faith_models import actor_faith,initial_pc_faith,fold_pc_faith_actors
    owner=actor_faith(state,actor)
    if owner is None or owner.observance.source.access.deity is not DeityId.ULRIC:return None
    from towr.domain.faith_ulric_favour_models import (UlricFavourLedger,UlricWoundEvent,
        UlricAttackReceipt,prepare_ulric_attack,ULRIC_NEXT_MELEE_RULE_ID)
    from towr.domain.faith_attack_source_models import FaithWeaponAttackWitness
    from towr.domain.pc_melee_result_models import PcAttackProof,PcWoundCompletionProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.test_models import Skill
    initial=next((row for row in initial_pc_faith(state.source) if row.actor_id==actor),None)
    birth=-1
    if initial is None:
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        from towr.domain.pc_faith_models import initial_npc_faith_for_source
        from towr.domain.pc_reinforcement_arrival_models import reinforcement_consciousness
        row=pc_reinforcement(state,actor)
        if row is None:raise ValueError('Ulric owner lost its actual paid acquisition source')
        initial=initial_npc_faith_for_source(row.source.initial_snapshot,state.source.id,
            consciousness=reinforcement_consciousness(row.source.arrival))
        from towr.domain.faith_prayer_test_models import _same
        birth=next(index for index,proof in enumerate(state.history) if _same(proof,row.source.proof))
    ledger=UlricFavourLedger(initial.observance)
    frames={row.after_step_count:row.source for row in state.faith_combat_steps}
    for index,proof in enumerate(state.history):
        if index<=birth:continue
        if type(proof) is PcWoundCompletionProof:
            if proof.completion.source_request.roll.source_request.target_id!=actor:continue
            current=next(row.observance for row in fold_pc_faith_actors(state.source,state.history[:index]) if row.actor_id==actor)
            ledger=replace(ledger,events=(*ledger.events,UlricWoundEvent(current,proof.completion)))
        elif type(proof) in pc_kernel_attack_types():
            resolution=pc_kernel_resolution(proof)
            current=next(row.observance for row in fold_pc_faith_actors(state.source,state.history[:index]) if row.actor_id==actor)
            if proof.request.actor_id==actor and proof.weapon_intent.attack_skill is Skill.MELEE:
                use=proof.weapon_intent.attack_use
                if use is None or use.primary is None:continue
                actual_before=frames.get(index)
                if actual_before is None:raise ValueError('Ulric Attack requires its actual preceding native Condition source')
                test=proof.request.kernel_request.attack.attacker_test
                base=replace(test,quality_modifiers=tuple(row for row in test.quality_modifiers
                    if row.rule_id!=ULRIC_NEXT_MELEE_RULE_ID))
                prepared=prepare_ulric_attack(ledger,current,use,Skill.MELEE,base,pc_actor_injury(actual_before,actor).conditions)
                witness=FaithWeaponAttackWitness(state.source.id,use,Skill.MELEE,proof.request.kernel_request,resolution)
                ledger=replace(ledger,events=(*ledger.events,UlricAttackReceipt(prepared,witness)))
            if proof.request.target_id==actor and resolution.profile_wound is not None:
                from towr.rules.kernel import profile_wound_request_for_kernel
                request=profile_wound_request_for_kernel(proof.request.kernel_request,resolution)
                ledger=replace(ledger,events=(*ledger.events,UlricWoundEvent(current,resolution.profile_wound,request)))
    return ledger


def pc_ulric_attack_test(state,use,test):
    from towr.domain.test_models import Skill
    if use is None or use.skill is not Skill.MELEE or not state.faith_actors:return test
    ledger=pc_ulric_ledger(state,use.actor_id)
    if ledger is None:return test
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_ulric_favour_models import prepare_ulric_attack
    return prepare_ulric_attack(ledger,actor_faith(state,use.actor_id).observance,use,use.skill,test,
        pc_actor_injury(state,use.actor_id).conditions).test

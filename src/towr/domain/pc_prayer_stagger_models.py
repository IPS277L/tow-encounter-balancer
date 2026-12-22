"""Shared actual K1 Stagger preparation for native Condition sources.

Prayer and concrete Hazard owners bind their own provenance; this builder
only prepares the current body's ordinary injury/negation/movement facts.
"""
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy


def build_pc_prayer_stagger_request(state,target,identifier,*,can_leave_zone,require_choice=False):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot,pc_companion
    from towr.domain.pc_npc_ability_models import pc_npc_stagger_defeat_spec
    from towr.domain.pc_flagellant_models import pc_flagellant_first_stagger_spec
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    injury=pc_actor_injury(state,target)
    coward=first=permission=None
    if target in state.source.pc_activation_order:policy=TargetInjuryPolicy.PLAYER
    else:
        npc=pc_actor_npc_snapshot(state,target)
        policy=npc.definition.injury_policy
        if pc_companion(state,target) is not None:
            from towr.domain.pc_undead_minion_models import pc_undead_minion_source
            from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec
            coward=undead_minion_stagger_defeat_spec(pc_undead_minion_source(state,target),target)
        else:
            coward=pc_npc_stagger_defeat_spec(npc.definition)
            first=pc_flagellant_first_stagger_spec(state,target)
    if type(injury) is ProfileInjuryState and injury.defeated:
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        ledger=next((row for row in state.morr_protections if row.target_id==target),None)
        if ledger is None or ledger.dead:raise ValueError('further Prayer harm needs its actual living profile source')
        permission=MorrProfileHarmPermission(ledger,identifier+':wound')
    from towr.domain.pc_npc_wound_models import brute_must_choose_wound
    return StaggerImpactRequest(identifier,target,policy,injury,can_leave_zone,
        state.battlefield is not None and target in state.battlefield.spatial.gave_ground_entity_ids,
        must_choose_wound=brute_must_choose_wound(state,target),
        wound_dice_modifiers=(actor_wound_dice_modifiers(state,target,actor_acquired_talents(state,target))
            if policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION) else ()),
        wound_negation_options=pc_oath_wound_options(state,target),
        minion_stagger_defeat=None if require_choice else coward,
        first_stagger_wound=None if require_choice else first,
        living_profile_harm=permission, require_choice=require_choice)

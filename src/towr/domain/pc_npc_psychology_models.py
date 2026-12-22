"""Innate NPC psychology and Protection support, GM1.1 VII98/104/107/108/122."""
from dataclasses import replace

from towr.domain.npc_support_models import npc_support_source
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentStatusTier
from towr.domain.test_models import DiceModifier, QualityModifier, Skill, TestQuality

HEARD_IT_ALL_BEFORE_RULE_ID = 'RULE-PROFILE-TALABEC-007:heard-it-all-before'
LOOK_OUT_SIR_RULE_ID = 'RULE-PROFILE-TALABEC-008:look-out-sir'
MARTIAL_PROWESS_RULE_ID = 'RULE-PROFILE-PEOPLES-006:martial-prowess'
LADYS_GRACE_RULE_ID = 'RULE-PROFILE-PEOPLES-007:ladys-grace'
PARAGONS_RULE_ID = 'RULE-PROFILE-PEOPLES-007:paragons'
COOLER_HEADS_RULE_ID = 'RULE-PROFILE-PEOPLES-003:cooler-heads-prevail'


def actor_npc_support(state, actor):
    if actor in state.source.pc_activation_order:
        return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return npc_support_source(pc_actor_npc_snapshot(state,actor).definition)


def _status(state, actor):
    from towr.domain.pc_scrutiny_models import _owner
    _, facts = _owner(state,actor)
    status = getattr(facts,'status',None)
    return None if status is None else tuple(TalentStatusTier).index(status)


def _lower_status_close_ally(state, actor):
    if state.battlefield is None:
        return False
    from towr.domain.pc_actor_models import pc_actor_side, pc_combatant_actor_ids, pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    owner_status = _status(state,actor)
    if owner_status is None:
        return False
    side = pc_actor_side(state,actor)
    from towr.domain.pc_bilocation_combat import physical_spell_targets, bilocation_body_owners
    placements = physical_spell_targets(state,pc_combatant_actor_ids(state,side))
    owners = bilocation_body_owners(state)
    for placement in placements:
        ally = owners.get(placement,placement)
        if ally == actor:
            continue
        status = _status(state,ally)
        if status is None or status >= owner_status:
            continue
        position = placement if placement in owners else pc_spatial_actor_id(state,placement)
        if battlefield_range(state.battlefield,pc_spatial_actor_id(state,actor),position) is RangedWeaponRange.CLOSE:
            return True
    return False


def _own_turn_started(state, actor):
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    return any((start := pc_turn_start_evidence(proof)) is not None and start.turn.actor_id == actor
        for proof in state.history)


def npc_psychology_attack_test(state,target,test):
    """All real attacks against the eligible body share the printed Grim effects."""
    source = actor_npc_support(state,target)
    if source is None:
        return test
    modifiers = ()
    if source.look_out_sir and _lower_status_close_ally(state,target):
        modifiers = (QualityModifier(LOOK_OUT_SIR_RULE_ID,TestQuality.GRIM),)
    if source.ladys_grace and not _own_turn_started(state,target):
        modifiers = (*modifiers,QualityModifier(LADYS_GRACE_RULE_ID,TestQuality.GRIM))
    return replace(test,quality_modifiers=tuple(dict.fromkeys((*test.quality_modifiers,*modifiers)))) if modifiers else test


def martial_prowess_modifiers(state,defender_id,attacker_id,attack_skill):
    """A single additional die for opposing Melee, with an actual unengaged rank."""
    if attack_skill is not Skill.MELEE or state.battlefield is None:
        return ()
    source = actor_npc_support(state,defender_id)
    if source is None or not source.martial_prowess:
        return ()
    from towr.domain.pc_actor_models import pc_actor_side, pc_combatant_actor_ids, pc_attack_target_ids, pc_spatial_actor_id
    from towr.domain.pc_bilocation_combat import physical_spell_targets, bilocation_body_owners
    from towr.domain.pc_battlefield_models import battlefield_range
    side = pc_actor_side(state,defender_id)
    if pc_actor_side(state,attacker_id) is side:
        return ()
    battlefield = state.battlefield
    spatial = battlefield.spatial
    zone = spatial.placement_for(pc_spatial_actor_id(state,defender_id)).zone_id
    owners = bilocation_body_owners(state)
    enemies = physical_spell_targets(state,pc_attack_target_ids(state,defender_id))
    for placement in physical_spell_targets(state,pc_combatant_actor_ids(state,side)):
        actor = owners.get(placement,placement)
        if actor == defender_id:
            continue
        support = actor_npc_support(state,actor)
        if support is None or not support.martial_prowess:
            continue
        position = placement if placement in owners else pc_spatial_actor_id(state,placement)
        if spatial.placement_for(position).zone_id != zone:
            continue
        if not any(battlefield_range(battlefield,position,
                enemy if enemy in owners else pc_spatial_actor_id(state,enemy)) is RangedWeaponRange.CLOSE
                for enemy in enemies):
            return (DiceModifier(MARTIAL_PROWESS_RULE_ID,1),)
    return ()


def heard_it_all_before(state,target,bribe_confirmed):
    source = actor_npc_support(state,target)
    return source is not None and source.heard_it_all_before and not bribe_confirmed


def heard_it_all_before_test(state,test,targets):
    """One single-target or group Distract Test uses one quality of dice."""
    if not any(heard_it_all_before(state,target,bribe) for target,bribe in targets):
        return test
    modifier = QualityModifier(HEARD_IT_ALL_BEFORE_RULE_ID,TestQuality.GRIM)
    return replace(test,quality_modifiers=tuple(dict.fromkeys((*test.quality_modifiers,modifier))))

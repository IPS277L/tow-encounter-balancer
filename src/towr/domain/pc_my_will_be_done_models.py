"""Tomb King support for actual undead allies (GM1.1 VII173–174; PG1.4 V115)."""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.movement_models import MovementSpeed
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import DiceModifier, Skill

MY_WILL_RULE_ID = 'RULE-PROFILE-UNDEAD-005:my-will-be-done'
MY_WILL_MELEE_DIE = DiceModifier(MY_WILL_RULE_ID,1)


def validate_my_will_source(support, injury_policy, *, rider_kind=None, undead=None):
    if support is None or not support.my_will_be_done:
        return
    from towr.domain.pc_mount_models import RiderKind
    if (injury_policy is not TargetInjuryPolicy.CHAMPION or undead is False
            or rider_kind is not None and rider_kind is not RiderKind.TOMB_KING):
        raise ValueError('My Will Be Done requires an actual sentient undead Tomb King Champion source')


def actor_is_tomb_king(state, actor):
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_mount_models import RiderKind
    if actor in state.source.pc_activation_order:
        return state.source.participant(actor).rider_kind is RiderKind.TOMB_KING
    snapshot = next((row for row in state.source.npc_sources if row.state.actor_id==actor),None)
    if snapshot is None:
        snapshot = next((row.source.initial_snapshot for row in getattr(state,'reinforcements',())
            if row.source.actor_id==actor),None)
    if snapshot is None:
        return False
    source = npc_support_source(snapshot.definition)
    return bool(source is not None and (source.my_will_be_done or source.curse_of_necropolis)
        or getattr(snapshot.definition.generated_components,'rider_kind',None) is RiderKind.TOMB_KING)


def _has_king_source(state):
    return any(actor_is_tomb_king(state,actor) for actor in (*state.source.pc_activation_order,*state.source.npc_activation_order,
        *(row.source.actor_id for row in getattr(state,'reinforcements',()))))


def _king_positions(state,actor):
    """One actual ally may have two physical bodies, only one command source."""
    from towr.domain.pc_actor_models import pc_actor_side,pc_combatant_actor_ids,pc_spatial_actor_id
    from towr.domain.pc_bilocation_combat import physical_spell_targets
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_mount_models import _active_mount, CombatMount
    if state.battlefield is None:
        return ()
    subject = pc_spatial_actor_id(state,actor)
    if not any(row.entity_id==subject for row in state.battlefield.spatial.placements):
        return ()
    side = pc_actor_side(state,actor)
    positions=[]
    for ally in pc_combatant_actor_ids(state,side):
        if ally == actor or not actor_is_tomb_king(state,ally) or not _available_body(state,ally):
            continue
        mounted_dragon = _active_mount(state,ally) is CombatMount.BONE_DRAGON
        for physical in physical_spell_targets(state,(ally,)):
            positions.append((physical,mounted_dragon and physical==ally))
    return tuple(positions)


def _undead_ally(state,actor,*,require_profile):
    from towr.domain.pc_necromancy_models import _undead_identity
    if _undead_identity(state,actor)[0] is not True:
        return False
    if not require_profile:
        return True
    if actor in state.source.pc_activation_order:
        return False
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return pc_actor_npc_snapshot(state,actor).definition.injury_policy in (
        TargetInjuryPolicy.MINION,TargetInjuryPolicy.BRUTE)


def my_will_protection_modifiers(state,actor,incoming_attack_skill):
    """The bonus belongs to opposing actual Melee, whatever Protection Skill was chosen."""
    if (incoming_attack_skill is not Skill.MELEE or state.battlefield is None or not _has_king_source(state)
            or not _undead_ally(state,actor,require_profile=True)):
        return ()
    from towr.domain.pc_actor_models import pc_actor_injury,pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    if pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        return ()
    subject = pc_spatial_actor_id(state,actor)
    for king,medium in _king_positions(state,actor):
        distance = battlefield_range(state.battlefield,subject,king)
        if distance in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT) or medium and distance is RangedWeaponRange.MEDIUM:
            return (MY_WILL_MELEE_DIE,)
    return ()


def my_will_melee_test(state,actor,test):
    bonus = my_will_protection_modifiers(state,actor,Skill.MELEE)
    return replace(test,dice_modifiers=tuple(dict.fromkeys((*test.dice_modifiers,*bonus)))) if bonus else test


def my_will_manoeuvre_zones(state,actor,*,battlefield=None):
    """Only a live King's actual Zone within Medium grants Slow manoeuvre access."""
    if state.battlefield is None or not _has_king_source(state) or not _undead_ally(state,actor,require_profile=False):
        return ()
    from towr.domain.pc_actor_models import pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    field = state.battlefield if battlefield is None else battlefield
    subject = pc_spatial_actor_id(state,actor)
    return tuple(dict.fromkeys(field.spatial.placement_for(king).zone_id
        for king,_ in _king_positions(state,actor)
        if battlefield_range(field,subject,king) in (
            RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM)))


def my_will_manoeuvre_speed(state,actor,speed,destination,*,battlefield=None):
    """Give existing action owners their scoped permission without increasing actual Speed."""
    if speed is not MovementSpeed.SLOW:
        return speed
    field = state.battlefield if battlefield is None else battlefield
    if field is None:
        return speed
    origin = field.spatial.placement_for(actor).zone_id
    zones = my_will_manoeuvre_zones(state,actor,battlefield=field)
    if destination != origin and (origin in zones or destination in zones):
        return MovementSpeed.NORMAL
    return speed

"""Actual new falls and their frozen zone victims (GM1.1 VII185)."""
from dataclasses import dataclass

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.condition_models import Condition
from towr.domain.injury_models import injury_is_defeated
from towr.domain.monstrosity_models import MonstrosityReactionKind

UNSTEADY_RULE_ID = 'RULE-NPC-013'


@dataclass(frozen=True, slots=True)
class PcUnsteadyFall:
    event_id: str
    reactor_id: str
    history_index: int
    targets: tuple[tuple[str, BilocationImpactTarget | None], ...]

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.event_id,self.reactor_id)):
            raise ValueError('Unsteady fall requires its actual source')
        if type(self.history_index) is not int or self.history_index < 0:
            raise ValueError('Unsteady requires its actual transition index')
        if type(self.targets) is not tuple:
            raise TypeError('Unsteady retains its frozen ordered physical victims')
        if any(type(row) is not tuple or len(row) != 2 or type(row[0]) is not str
                or not row[0].strip() or row[1] is not None and type(row[1]) is not BilocationImpactTarget
                for row in self.targets):
            raise TypeError('Unsteady targets retain exact physical identities and body sources')
        placements = tuple(placement for placement, _ in self.targets)
        if self.reactor_id in placements or len(set(placements)) != len(placements):
            raise ValueError('Unsteady victims exclude the falling creature and cannot repeat')


def unsteady_falls_after(before, after):
    """Observe actual changed injuries, including non-reaction sources of Prone."""
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_bilocation_combat import physical_spell_targets, bilocation_targets_by_placement
    from towr.domain.pc_platter_models import platter_violent_targets
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    if before.enemies is after.enemies and before.reinforcements is after.reinforcements:
        return before.unsteady_falls
    sources = (*before.source.npc_sources, *(row.source.initial_snapshot for row in before.reinforcements))
    reactors = tuple(row.state.actor_id for row in sources
        if row.definition.monstrosity is not None
        and row.definition.monstrosity.reaction is MonstrosityReactionKind.UNSTEADY)
    if not reactors:
        return before.unsteady_falls
    live = pc_active_actor_ids(before)
    falls = []
    for actor in reactors:
        if actor not in live or pc_actor_injury(before, actor).conditions.has(Condition.PRONE):
            continue
        if not pc_actor_injury(after, actor).conditions.has(Condition.PRONE):
            continue
        from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone,pc_pet
        placements = physical_area_targets(after, pc_active_actor_ids(after),origin=actor)
        if after.battlefield is not None:
            spatial = after.battlefield.spatial
            zone = spatial.placement_for(actor).zone_id
            placements = tuple(target for target in placements
                if area_target_zone(after,target)==zone)
        victims = platter_violent_targets(after, actor, tuple(target for target in placements if target != actor))
        bodies = bilocation_targets_by_placement(after)
        owners = bilocation_body_owners(after)
        targets = []
        for target in victims:
            targets.append((target, bodies.get(target)))
            # The attached animal shares its rider's zone and has its own Test.
            if target not in owners and pc_pet(after,target) is None:
                targets.extend((animal, None) for animal in water_physical_subjects(after,target)[1:]
                    if not injury_is_defeated(pc_actor_injury(after,animal)))
        event = f'{after.source.id}:unsteady:{len(after.history)}:{actor}'
        falls.append(PcUnsteadyFall(event, actor, len(after.history)-1, tuple(targets)))
    return (*before.unsteady_falls, *falls) if falls else before.unsteady_falls


def current_unsteady_fall(state):
    from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof
    if not state.unsteady_falls or state.pending or state.pending_wound is not None:
        return None
    closed = {row.action_id for row in state.history if type(row) is PcWeaponAreaEndProof}
    return next((row for row in state.unsteady_falls if row.event_id not in closed),None)


def next_unsteady_target(state):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    fall = current_unsteady_fall(state)
    if fall is None:
        return None
    used = {proof.request.placement_id or proof.request.actor_id
        for proof in state.history if type(proof) is PcWeaponHazardProof
        and proof.request.event_id == fall.event_id}
    live = frozenset(pc_active_actor_ids(state)) | frozenset(
        row.snapshot.state.actor_id for row in state.companions
        if any(mount.actor_id == row.rider_id and mount.mounted for mount in state.mounts)
        and not injury_is_defeated(row.snapshot.state.injury))
    from towr.domain.pc_trained_pet_models import physically_present_pets
    live |= frozenset(row.actor_id for row in physically_present_pets(state))
    for placement, body in fall.targets:
        actor = placement if body is None else body.effect.caster_id
        if (placement not in used and actor in live
                and (body is None or frozen_bilocation_body_present(state, body))):
            return fall, placement, actor, body
    return None


def expected_unsteady_hazard(state):
    from towr.domain.pc_weapon_area_models import _hazard_request, PcWeaponAreaEndProof
    from towr.domain.test_models import Skill
    fall = current_unsteady_fall(state)
    if fall is None:
        return None
    target = next_unsteady_target(state)
    if target is None:
        return PcWeaponAreaEndProof(fall.event_id)
    _, placement, actor, body = target
    return _hazard_request(state, actor, fall.event_id, 3, UNSTEADY_RULE_ID,
        placement_id=placement if body is not None else None, skill=Skill.ATHLETICS)


def unsteady_hazard_disposition(state, request, result):
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_defeat_models import summon_attack_pair, _outcome
    from towr.domain.pc_raise_dead_models import raised_skeleton, skeleton_defeat_decision
    wound = result.profile_wound
    if (wound is None or not wound.wounds_inflicted or not wound.state.defeated
            or pc_companion(state, request.actor_id) is not None):
        return None
    actor = request.actor_id
    fall = next(row for row in state.unsteady_falls if row.event_id == request.event_id)
    if raised_skeleton(state, actor) is not None:
        return skeleton_defeat_decision(state, fall.reactor_id, actor).disposition
    if summon_attack_pair(state, fall.reactor_id, actor):
        return _outcome(state, fall.reactor_id, actor)
    return original_unsteady_disposition(state.source,fall.reactor_id,actor)


def original_unsteady_disposition(source,reactor,target):
    from towr.domain.pc_falling_models import falling_npc_disposition
    direct = next((row for row in source.npc_defeat_decisions
        if row.attacker_id == reactor and row.target_id == target and row.gm_approved),None)
    if direct is not None:
        return direct.disposition
    context = None if source.battlefield is None else source.battlefield.faith_context
    if context is not None and context.nearby_profile_defeat_disposition is not None:
        return context.nearby_profile_defeat_disposition
    return falling_npc_disposition(source,target)


def validate_unsteady_scene(source):
    from towr.domain.test_models import Skill
    from towr.domain.resolution_models import TargetInjuryPolicy
    reactors = tuple(row for row in source.npc_sources if row.definition.monstrosity is not None
        and row.definition.monstrosity.reaction is MonstrosityReactionKind.UNSTEADY)
    if not reactors:
        return
    for target in source.npc_sources:
        if len(reactors) == 1 and target == reactors[0]:
            continue
        if not any(row.skill is Skill.ATHLETICS for row in target.definition.protection):
            raise ValueError('Unsteady requires actual NPC Athletics for other possible zone victims')
        if target.definition.injury_policy is not TargetInjuryPolicy.CHAMPION:
            for reactor in reactors:
                if reactor != target:
                    original_unsteady_disposition(source,reactor.state.actor_id,target.state.actor_id)


def validate_unsteady_falls(state):
    from dataclasses import replace
    if type(state.unsteady_falls) is not tuple:
        raise TypeError('Unsteady requires an immutable ordered fall bank')
    events = set()
    for fall in state.unsteady_falls:
        if type(fall) is not PcUnsteadyFall:
            raise TypeError('Unsteady requires its exact fall source')
        replace(fall)
        if (fall.history_index >= len(state.history) or fall.event_id in events
                or fall.event_id != f'{state.source.id}:unsteady:{fall.history_index+1}:{fall.reactor_id}'):
            raise ValueError('Unsteady fall lost its ordered actual transition identity')
        events.add(fall.event_id)

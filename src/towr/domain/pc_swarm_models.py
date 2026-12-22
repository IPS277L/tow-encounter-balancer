"""One paid Swarm attack may strike each actual enemy with its selected Melee."""
from dataclasses import dataclass, replace

from towr.domain.swarm_models import SWARM_SERIES_RULE_ID
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.test_models import Skill
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionKind, ManoeuvreKind
from towr.domain.weapon_use_models import WeaponUse


@dataclass(frozen=True, slots=True)
class SwarmStrikeGrant:
    id: str
    source_execution: ActionExecutionReceipt
    target_id: str
    attack: NpcAttackProfile
    use: WeaponUse | None

    def __post_init__(self):
        if type(self.source_execution) is not ActionExecutionReceipt or type(self.attack) is not NpcAttackProfile:
            raise TypeError('Swarm strike requires its actual paid source and Attack profile')
        replace(self.source_execution)
        replace(self.attack)
        if (type(self.id) is not str or not self.id.startswith(self.source_execution.source_request_id+':swarm:')
                or type(self.target_id) is not str or not self.target_id.strip()):
            raise ValueError('Swarm strike requires its parent Attack and exact target')
        if (self.source_execution.declaration.kind is not CombatActionKind.ATTACK
                and self.source_execution.declaration.manoeuvre is not ManoeuvreKind.CHARGE):
            raise ValueError('Swarm strike requires a real committed Attack or Charge')
        if self.attack.skill is not Skill.MELEE or (self.attack.hands is None) != (self.use is None):
            raise ValueError('Swarm series retains its actual selected Melee source')
        if self.use is not None:
            if type(self.use) is not WeaponUse or self.use.actor_id != self.actor_id or self.use.skill is not Skill.MELEE:
                raise ValueError('Swarm strike retains its actual held Melee implement')
            replace(self.use)

    @property
    def actor_id(self):
        return self.source_execution.actor_id


def actor_swarm_source(state, actor):
    field = state.battlefield
    if field is None or actor not in field.swarm_actor_ids:
        return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return pc_actor_npc_snapshot(state,actor).definition.swarm


def actor_swarm_spreads(state,actor):
    field=state.battlefield
    return (field is not None and actor not in field.vehicle_swarm_actor_ids
        and actor_swarm_source(state,actor) is not None)


def validate_native_swarm_progress(state):
    """Every stored contribution belongs to one actual source-bound paid Test."""
    field = state.battlefield
    if field is None or not field.swarm_actor_ids:
        return
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_npc_source_registry import pc_npc_source
    from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
    from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalProof
    from towr.domain.swarm_models import complete_swarm_progress
    for actor in field.swarm_actor_ids:
        body = pc_actor_npc_snapshot(state,actor).state.injury
        initial = pc_npc_source(state,actor).state.injury
        expected = initial
        for recorded in state.history:
            proof = pc_melee_proof_event(recorded)
            if type(proof) is PcSwarmEnvironmentalProof and proof.target_id==actor:
                contribution=proof.contribution
                actor_id=proof.actor_id
                test=proof.execution.test_result
            elif type(proof) is PcAttackProof and proof.request.target_id==actor:
                result=proof.execution.resolution
                contribution=result.swarm_extermination
                actor_id=proof.request.actor_id
                test=result.attack.attacker_test
                if contribution is None:continue
            else:continue
            replace(contribution)
            if (contribution.source_request.contributor_id != actor_id
                    or contribution.test_result != test
                    or contribution.previous_progress != expected.swarm_progress):
                raise ValueError('Swarm progress changed its actual paid contributor or Test')
            expected = complete_swarm_progress(expected,contribution)
        if body.swarm_progress != expected.swarm_progress:
            raise ValueError('Swarm progress must match its actual ordered paid Tests')


def build_pc_swarm_strike(state, receipt, primary):
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof, PcImmediateStrikeRequest
    from towr.domain.pc_melee_result_models import prepare_pc_weapon_kernel, pc_melee_proof_event, pc_selected_npc_attack_profile
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available, _enemies
    from towr.domain.pc_mounted_monster_target_models import declared_mounted_monster_target
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    actor = receipt.actor_id
    if (not actor_swarm_spreads(state,actor) or primary.weapon_intent.attack_skill is not Skill.MELEE
            or primary.weapon_intent.mount_attack or primary.execution.resolution.swarm_extermination is not None):
        return None
    snapshot = pc_actor_npc_snapshot(state,actor)
    profile = pc_selected_npc_attack_profile(state,actor)
    if profile.skill is not Skill.MELEE or profile.damage is None:
        return None
    previous = tuple(event for row in state.history
        if type(event := pc_melee_proof_event(row)) is PcImmediateStrikeProof
        and type(event.request.grant) is SwarmStrikeGrant and event.request.grant.source_execution==receipt)
    targeted = {primary.request.target_id,*(proof.request.target_id for proof in previous)}
    targets = tuple(dict.fromkeys(declared_mounted_monster_target(state,actor,target) for target in _enemies(state,actor)))
    target = next((target for target in targets if target not in targeted
        and pc_enemy_range(state,actor,target) is RangedWeaponRange.CLOSE
        and pc_battlefield_attack_available(state,actor,target) and not platter_prevents_violence(state,actor,target)),None)
    if target is None:
        return None
    identifier = receipt.source_request_id + f':swarm:{len(previous)+1}'
    use = primary.weapon_intent.attack_use
    if use is not None:
        inventory = snapshot.state.weapon_inventory
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        if any(inventory.item(item_id).location is not WeaponItemLocation.HELD for item_id in use.item_ids):
            return None
        use = replace(use,inventory=inventory)
        intent = build_pc_explicit_attack_weapon_intent(state,actor,target,identifier,weapon_use=use)
    else:
        intent = build_pc_explicit_attack_weapon_intent(state,actor,target,identifier,natural_attack=profile)
    grant = SwarmStrikeGrant(identifier,receipt,target,profile,use)
    kernel,protection = prepare_pc_weapon_kernel(state,intent,identifier,series_charge=primary.request.charge_movement)
    return PcImmediateStrikeRequest(grant,state.round_state,kernel,intent),protection

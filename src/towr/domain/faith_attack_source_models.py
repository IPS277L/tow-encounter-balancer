"""Recorded physical weapon Attacks shared by concrete Faith effect owners.

This authenticates the complete K1 Test/impact witness without rolling dice.
Native owners still admit the selected Skill, physical item and Attack into
their actual combat/action prefix; this component grants no action or gate.
"""
from dataclasses import dataclass, replace

from towr.domain.attack_models import AttackRequest, AttackResult, DamageImpactSpec
from towr.domain.resolution_models import KernelAttackRequest, ResolutionResult
from towr.domain.test_models import Skill
from towr.domain.weapon_use_models import WeaponUse
from towr.domain.wound_expiry_models import _readmit_children


@dataclass(frozen=True, slots=True)
class FaithWeaponAttackWitness:
    battle_id: str
    use: WeaponUse
    skill: Skill
    request: KernelAttackRequest
    resolution: ResolutionResult

    def __post_init__(self):
        if type(self.battle_id) is not str or not self.battle_id.strip():
            raise TypeError('Faith Attack battle requires an exact nonempty identifier')
        if type(self.use) is not WeaponUse or replace(self.use) != self.use:
            raise TypeError('Faith Attack retains its exact actual held WeaponUse')
        if type(self.skill) is not Skill:
            raise TypeError('Faith Attack retains the actual typed Attack Skill')
        if self.skill is not self.use.skill:
            raise ValueError('Faith Attack cannot borrow another weapon mode Skill')
        if (type(self.request) is not KernelAttackRequest or type(self.resolution) is not ResolutionResult
                or type(self.request.attack) is not AttackRequest or type(self.resolution.attack) is not AttackResult):
            raise TypeError('Faith Attack requires its full actual Kernel Attack and result')
        if (not self.request.physical_attack or self.use.primary is None
                or type(self.request.attack.impact_spec) is not DamageImpactSpec):
            raise ValueError('Faith Attack requires a physical weapon Damage Attack')
        if self.request.target_id == self.use.actor_id:
            raise ValueError('Faith Attack source requires a different actual target')
        _readmit_children(self.request)
        _readmit_children(self.resolution)
        from towr.domain.faith_morr_attack_conditions_models import _wound_source
        _wound_source(self.request, self.resolution)
        if self.resolution.request_id != self.request.id:
            raise ValueError('Faith Attack result belongs to another actual Kernel Attack')

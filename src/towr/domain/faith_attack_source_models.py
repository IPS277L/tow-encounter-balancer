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


def _actual_impact(request,resolution):
    # A paid Martyr can defer a Wound after this actual HIT. The hit still
    # consumes Ulric/Hammer; retaining the original obligation never rolls or
    # credits a Wound to its original target. The native prefix owns payment.
    if resolution.deferred_character_wound is not None:
        from towr.domain._pc_attack_evidence import _canonical_attack
        from towr.domain.pc_martyr_models import canonical_pc_deferred_kernel
        _canonical_attack(request.attack,resolution.attack)
        canonical_pc_deferred_kernel(request,resolution)
    else:
        from towr.domain.faith_morr_attack_conditions_models import _wound_source
        _wound_source(request,resolution)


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
        _actual_impact(self.request,self.resolution)
        if self.resolution.request_id != self.request.id:
            raise ValueError('Faith Attack result belongs to another actual Kernel Attack')


@dataclass(frozen=True, slots=True)
class FaithMeleeAttackWitness:
    """An actual Melee Attack, including an unarmed Condition-impact Attack.

    The native owner binds the declared Skill and actor to its action prefix;
    an unarmed Attack does not invent a physical item merely to retain Faith.
    """
    battle_id: str
    actor_id: str
    use: WeaponUse | None
    request: KernelAttackRequest
    resolution: ResolutionResult

    @property
    def skill(self):
        return Skill.MELEE

    def __post_init__(self):
        if (type(self.battle_id) is not str or not self.battle_id.strip()
                or type(self.actor_id) is not str or not self.actor_id.strip()):
            raise TypeError('Faith Melee Attack requires its actual battle and actor identifiers')
        if self.use is not None:
            if type(self.use) is not WeaponUse or replace(self.use) != self.use:
                raise TypeError('Faith Melee Attack retains its actual held WeaponUse')
            if self.use.actor_id != self.actor_id or self.use.skill is not Skill.MELEE:
                raise ValueError('Faith Melee Attack cannot borrow another actor or weapon mode')
        if (type(self.request) is not KernelAttackRequest or type(self.resolution) is not ResolutionResult
                or type(self.request.attack) is not AttackRequest or type(self.resolution.attack) is not AttackResult):
            raise TypeError('Faith Melee Attack requires its full actual Kernel Attack and result')
        if not self.request.physical_attack or self.request.target_id == self.actor_id:
            raise ValueError('Faith Melee Attack requires a different actual physical target')
        _readmit_children(self.request)
        _readmit_children(self.resolution)
        _actual_impact(self.request,self.resolution)
        if self.resolution.request_id != self.request.id:
            raise ValueError('Faith Melee Attack result belongs to another actual Kernel Attack')

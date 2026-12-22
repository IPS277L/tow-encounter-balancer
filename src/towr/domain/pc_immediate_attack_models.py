"""Typed immediate weapon strikes, separate from ordinary action execution.

Bash Attack retains its actual parent slot; Interceptor retains its completed
retreat and committed reaction. Neither reserves or executes an ordinary slot.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.pc_bash_weapon_models import BashWeaponSelection
from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant, STAND_AND_SHOOT_RULE_ID
from towr.domain.talent_bash_attack_models import BashAttackGrant,BASH_ATTACK_RULE_ID
from towr.domain.talent_armour_bane_models import ArmourBaneApplication
from towr.domain.protection_models import ProtectionPreparationResult
from towr.domain.resolution_models import KernelAttackRequest,ResolutionResult
from towr.domain.turn_models import CombatRoundState
from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant
from towr.domain.pc_swarm_models import SwarmStrikeGrant
from towr.domain.monstrosity_models import BRUTE_NATURAL_ATTACK_RULE_ID, MONSTROSITY_ATTACK_RULE_ID
from towr.domain.pc_magic_weapon_models import PcMagicWeaponAttackReceipt
from towr.domain.help_models import HelpBonusApplicationResult
from towr.domain.automatic_help_models import AutomaticHelpBonusApplicationResult
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_blunderbuss_models import PcBlunderbussSnapshot
    from towr.domain.pc_throwing_inventory_models import PcThrowingInventoryReceipt
    from towr.domain.pc_weapon_area_models import PcWeaponAreaSnapshot
    from towr.domain.pc_hail_arrow_models import PcHailArrowShot
    from towr.domain.pc_weighted_net_models import PcNetThrowLanding


IMMEDIATE_ATTACK_RULE_ID='RULE-COMBAT-004:immediate-attack-execution'


@dataclass(frozen=True,slots=True)
class PcBashDecisionProof:
    source_index:int
    grant:BashAttackGrant
    selection:BashWeaponSelection|None

    def __post_init__(self):
        if type(self.source_index) is not int or self.source_index<0:
            raise TypeError('Bash decision requires its actual triggering journal index')
        if type(self.grant) is not BashAttackGrant:
            raise TypeError('Bash decision requires its complete actual permission')
        replace(self.grant)
        if self.selection is not None:
            if type(self.selection) is not BashWeaponSelection:
                raise TypeError('Bash decision requires its exact physical selection')
            replace(self.selection)
            if self.selection.use.actor_id!=self.grant.actor_id:
                raise ValueError('Bash selected another actor implements')
            identity=lambda inventory:tuple((item.id,item.source,item.initial_actor_id,item.source_item_id,item.unit_index)
                for item in inventory.items)
            if identity(self.selection.use.inventory)!=identity(self.grant.weapon_use.inventory):
                raise ValueError('Bash readiness cannot invent, replace or erase initial physical units')


@dataclass(frozen=True,slots=True)
class PcImmediateStrikeRequest:
    decision:PcBashDecisionProof | PcInterceptorDecisionProof | StandAndShootGrant | MonstrosityStrikeGrant | SwarmStrikeGrant
    source_round:CombatRoundState
    kernel_request:KernelAttackRequest
    weapon_intent:PcAttackWeaponIntent

    def __post_init__(self):
        from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
        if (type(self.decision) not in (PcBashDecisionProof,PcInterceptorDecisionProof,StandAndShootGrant,MonstrosityStrikeGrant,SwarmStrikeGrant) or type(self.source_round) is not CombatRoundState
                or type(self.kernel_request) is not KernelAttackRequest
                or type(self.weapon_intent) is not PcAttackWeaponIntent):
            raise TypeError('immediate strike requires its exact permission, clock, K1 and weapon intent')
        for value in (self.decision,self.source_round,self.kernel_request,self.weapon_intent):replace(value)
        if type(self.decision) is SwarmStrikeGrant:
            turn = self.source_round.active_turn
            intent = self.weapon_intent
            grant = self.grant
            if (turn is None or turn.actor_id != self.actor_id or not turn.action_slots
                    or turn.action_slots[-1].execution != grant.source_execution
                    or (intent.action_id,intent.actor_id,intent.target_id,intent.attack_skill)
                        != (self.id,self.actor_id,self.target_id,Skill.MELEE)
                    or intent.mount_attack or intent.attack_use != grant.use
                    or intent.natural_attack != (grant.attack if grant.use is None else None)
                    or self.kernel_request.id != self.id+':kernel' or self.kernel_request.target_id != self.target_id):
                raise ValueError('Swarm strike changed its paid parent, target or actual selected Melee source')
            return
        if type(self.decision) is MonstrosityStrikeGrant:
            turn = self.source_round.active_turn
            intent = self.weapon_intent
            mounted = self.grant.mount_body_id is not None
            if mounted:
                from towr.domain.pc_mount_attack_models import PcMountAttackAbility
                natural_matches = intent.mount_attack and intent.mount_weapon is PcMountAttackAbility(self.grant.natural.id)
            else:
                natural_matches = not intent.mount_attack and intent.natural_attack == self.grant.natural
            if (turn is None or turn.actor_id != self.actor_id or not turn.action_slots
                    or turn.action_slots[-1].execution != self.grant.source_execution
                    or (intent.action_id,intent.actor_id,intent.target_id,intent.attack_skill) != (
                        self.id,self.actor_id,self.target_id,self.grant.natural.skill)
                    or not natural_matches or intent.attack_use is not None
                    or self.kernel_request.id != self.id + ':kernel' or self.kernel_request.target_id != self.target_id):
                raise ValueError('Monstrosity strike changed its actual paid parent, target or natural attack')
            return
        if type(self.decision) is StandAndShootGrant:
            intent = self.weapon_intent
            if (self.source_round.active_turn is None or self.source_round.active_turn.actor_id != self.target_id
                    or self.source_round.round_number != self.grant.charge.round_state.round_number
                    or (intent.action_id,intent.actor_id,intent.target_id,intent.attack_skill,intent.attack_use) != (
                        self.id,self.actor_id,self.target_id,Skill.SHOOTING,self.grant.use)
                    or intent.mount_attack or self.kernel_request.id != self.id + ':kernel'
                    or self.kernel_request.target_id != self.target_id):
                raise ValueError('Stand and Shoot strike changed its Charge window, weapon or target')
            return
        if type(self.decision) is PcInterceptorDecisionProof:
            if self.decision.grant is None:
                raise ValueError('a declined Interceptor permission cannot strike')
            ordinary=replace(self.source_round,
                excluded_turn_entity_ids=self.grant.source_round.excluded_turn_entity_ids)
            if (ordinary!=self.grant.source_round or not set(self.grant.source_round.excluded_turn_entity_ids)
                    <=set(self.source_round.excluded_turn_entity_ids)):
                raise ValueError('Interceptor strike requires its actual committed unchanged clock')
            intent=self.weapon_intent
            ready=self.decision.use
            if ready is not None:
                actual=intent.attack_use
                if (type(actual) is not type(ready) or actual.actor_id!=ready.actor_id
                        or actual.primary_item_id!=ready.primary_item_id
                        or actual.contributor_item_ids!=ready.contributor_item_ids):
                    raise ValueError('Interceptor strike cannot draw or replace its committed ready implements')
            from towr.domain.pc_detachment_models import DetachmentPermission
            skill=self.grant.skill if type(self.grant) is DetachmentPermission else Skill.MELEE
            if (intent.action_id!=self.id or intent.actor_id!=self.actor_id or intent.target_id!=self.target_id
                    or intent.attack_skill is not skill or intent.mount_attack
                    or (ready is None and intent.attack_use is not None) or intent.natural_attack!=self.decision.natural
                    or self.kernel_request.id!=self.id+':kernel' or self.kernel_request.target_id!=self.target_id):
                raise ValueError('Interceptor strike changed its granted actor, target or ready Melee source')
            return
        choice=self.decision.selection
        if choice is None:
            raise ValueError('a declined Bash permission cannot execute an immediate strike')
        if self.source_round!=self.grant.source_execution.state:
            raise ValueError('Bash must use its completed parent clock without another action')
        if (self.weapon_intent.action_id!=self.id or self.weapon_intent.actor_id!=self.actor_id
                or self.weapon_intent.target_id!=self.target_id
                or self.weapon_intent.attack_skill is not Skill.MELEE or self.weapon_intent.mount_attack
                or self.weapon_intent.attack_use!=choice.use
                or self.kernel_request.target_id!=self.target_id
                or self.kernel_request.id!=self.id+':kernel'):
            raise ValueError('immediate strike changed its granted target or committed Melee implements')

    @property
    def grant(self):return self.decision if type(self.decision) in (StandAndShootGrant,MonstrosityStrikeGrant,SwarmStrikeGrant) else self.decision.grant
    @property
    def id(self):
        from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
        return self.grant.id+':strike' if type(self.decision) is PcInterceptorDecisionProof else self.grant.id
    @property
    def actor_id(self):return self.grant.actor_id
    @property
    def target_id(self):return self.grant.target_id
    @property
    def state(self):return self.source_round
    @property
    def slot_index(self):
        """Existing parent slot for follow-up provenance; never a fresh slot."""
        from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
        return self.grant.source_execution.slot_index if type(self.decision) in (PcBashDecisionProof,MonstrosityStrikeGrant,SwarmStrikeGrant) else None


@dataclass(frozen=True,slots=True)
class PcImmediateStrikeExecutionResult:
    source_request:PcImmediateStrikeRequest
    resolution:ResolutionResult

    def __post_init__(self):
        if type(self.source_request) is not PcImmediateStrikeRequest or type(self.resolution) is not ResolutionResult:
            raise TypeError('immediate execution requires its actual typed source and K1 result')
        if self.resolution.request_id!=self.source_request.kernel_request.id:
            raise ValueError('immediate K1 result belongs to another strike')

    @property
    def request_id(self):return self.source_request.id
    @property
    def actor_id(self):return self.source_request.actor_id
    @property
    def target_id(self):return self.source_request.target_id
    @property
    def previous_state(self):return self.source_request.source_round
    @property
    def state(self):return self.source_request.source_round
    @property
    def applied_rule_ids(self):
        from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
        from towr.domain.talent_interceptor_models import INTERCEPTOR_RULE_ID
        decision = self.source_request.decision
        if type(decision) is SwarmStrikeGrant:
            from towr.domain.swarm_models import SWARM_SERIES_RULE_ID
            return (SWARM_SERIES_RULE_ID,IMMEDIATE_ATTACK_RULE_ID)
        if type(decision) is MonstrosityStrikeGrant:
            rule = (BRUTE_NATURAL_ATTACK_RULE_ID if decision.natural.source_rule_id == BRUTE_NATURAL_ATTACK_RULE_ID
                    else MONSTROSITY_ATTACK_RULE_ID)
            return (rule, IMMEDIATE_ATTACK_RULE_ID)
        if type(decision) is StandAndShootGrant:
            return (STAND_AND_SHOOT_RULE_ID, IMMEDIATE_ATTACK_RULE_ID)
        from towr.domain.pc_detachment_models import DetachmentPermission,SUPPORTING_ACTION_RULE_ID,DETACHMENT_RULE_ID
        if type(decision) is PcInterceptorDecisionProof and type(decision.grant) is DetachmentPermission:
            return (SUPPORTING_ACTION_RULE_ID,DETACHMENT_RULE_ID,IMMEDIATE_ATTACK_RULE_ID)
        return (INTERCEPTOR_RULE_ID if type(decision) is PcInterceptorDecisionProof else BASH_ATTACK_RULE_ID,IMMEDIATE_ATTACK_RULE_ID)


@dataclass(frozen=True,slots=True)
class PcImmediateStrikeProof:
    request:PcImmediateStrikeRequest
    protection:ProtectionPreparationResult
    resolution:ResolutionResult
    fate_decline:PcFateDecline|None=None
    glorious:FateGloriousSpendResult|None=None
    help_applications:tuple[HelpBonusApplicationResult,...]=()
    npc_help_applications:tuple[AutomaticHelpBonusApplicationResult,...]=()
    magic_weapon:PcMagicWeaponAttackReceipt|None=field(default=None,kw_only=True)
    armour_bane:ArmourBaneApplication|None=field(default=None,kw_only=True)
    nearby_snapshot: PcBlunderbussSnapshot | None = field(default=None, kw_only=True)
    throwing_inventory: PcThrowingInventoryReceipt | None = field(default=None, kw_only=True)
    weapon_area: PcWeaponAreaSnapshot | None = field(default=None, kw_only=True)
    weighted_net_landing: PcNetThrowLanding | None = field(default=None, kw_only=True)
    hail_arrow: PcHailArrowShot | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if (type(self.request) is not PcImmediateStrikeRequest
                or type(self.protection) is not ProtectionPreparationResult
                or type(self.resolution) is not ResolutionResult):
            raise TypeError('immediate strike proof requires its exact physical/K1 sources')
        for value in (self.request,self.protection,self.resolution):replace(value)
        PcImmediateStrikeExecutionResult(self.request,self.resolution)

    @property
    def weapon_intent(self):return self.request.weapon_intent
    @property
    def execution(self):return PcImmediateStrikeExecutionResult(self.request,self.resolution)
    @property
    def mount_attack(self):return None
    @property
    def npc_glorious_source(self):return None

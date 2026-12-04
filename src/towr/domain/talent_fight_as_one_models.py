"""PG1.4 III76: typed mounted Attack permissions, never a generic third action."""
from __future__ import annotations

from dataclasses import dataclass,replace
from contextvars import ContextVar
from functools import wraps
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.wound_expiry_models import _readmit_children

if TYPE_CHECKING:
    from towr.domain.pc_companion_models import PcMountCompanionState
    from towr.domain.condition_models import ConditionState
    from towr.domain.action_execution_models import AttackActionExecutionRequest,AttackActionExecutionResult
    from towr.domain.pc_mount_models import PcMountedState
    from towr.domain.pc_mount_attack_models import PcMountAttackAbility,PcMountedAttackIntent
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
    from towr.domain.turn_models import CombatSide


_readmitting=ContextVar('fight_as_one_source_admission',default=None)


def _grant_admission(check):
    @wraps(check)
    def admitted(self):
        token=_readmitting.set(set()) if _readmitting.get() is None else None
        try:return check(self)
        finally:
            if token is not None:_readmitting.reset(token)
    return admitted


def _readmit_source(value):
    _readmit_children(value,_readmitting.get())


FIGHT_AS_ONE_RULE_ID='RULE-TALENT-002:fight-as-one'
FIGHT_AS_ONE_THIRD_RULE_ID=FIGHT_AS_ONE_RULE_ID+':crown-third-action'


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty ID')


@dataclass(frozen=True,slots=True)
class FightAsOneGrant:
    """One different-target, different-weapon mount Attack after an actual Attack."""
    actor_id:str
    round_number:int
    slot_request_id:str
    owned_talent:AcquiredTalent
    source_request:AttackActionExecutionRequest
    source_attack:AttackActionExecutionResult
    first_weapon_intent:PcAttackWeaponIntent
    source_mount:PcMountedState
    target_id:str
    mount_weapon:PcMountAttackAbility
    target_side:CombatSide
    first_mount_intent:PcMountedAttackIntent|None=None

    @_grant_admission
    def __post_init__(self):
        from towr.domain.action_execution_models import AttackActionExecutionRequest,AttackActionExecutionResult
        from towr.domain.pc_mount_models import PcMountedState
        from towr.domain.pc_mount_attack_models import PcMountAttackAbility,PcMountedAttackIntent
        from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
        from towr.domain.turn_models import CombatActionKind,CombatSide
        for value in (self.actor_id,self.slot_request_id,self.target_id):_id(value,'Fight As One')
        if type(self.round_number) is not int or self.round_number<1:
            raise TypeError('Fight As One requires its actual positive round')
        for value,kind in ((self.owned_talent,AcquiredTalent),(self.source_request,AttackActionExecutionRequest),(self.source_attack,AttackActionExecutionResult),
                (self.first_weapon_intent,PcAttackWeaponIntent),(self.source_mount,PcMountedState)):
            if type(value) is not kind:raise TypeError('Fight As One retains exact acquisition, Attack, weapon and mount sources')
            _readmit_source(value)
        if self.owned_talent.id is not TalentId.FIGHT_AS_ONE:
            raise ValueError('another Talent cannot grant Fight As One')
        if type(self.mount_weapon) is not PcMountAttackAbility:
            raise TypeError('Fight As One retains the actual natural mount weapon')
        from towr.domain.pc_mount_attack_models import pc_mount_attack_abilities
        if self.mount_weapon not in pc_mount_attack_abilities(self.source_mount.mount):
            raise ValueError('Fight As One cannot invent a weapon belonging to another mount')
        source=self.source_request
        receipt=self.first_execution
        if (receipt is None or source.actor_id!=self.actor_id or source.slot_index!=1
                or source.state.active_turn is None or len(source.state.active_turn.action_slots)!=1
                or source.state.active_turn.action_slots[source.slot_index-1].declaration.kind is not CombatActionKind.ATTACK
                or self.source_attack.request_id!=source.id or self.source_attack.previous_state!=source.state
                or self.source_attack.actor_id!=source.actor_id or self.source_attack.target_id!=source.target_id
                or self.source_attack.slot_index!=1 or self.source_attack.slot.index!=1
                or self.source_attack.state.active_turn is None
                or self.source_attack.state.active_turn.actor_id!=self.actor_id
                or self.source_attack.state.active_turn.action_slots[0]!=self.source_attack.slot
                or receipt.id!=source.id or receipt.actor_id!=self.actor_id or receipt.slot_index!=1
                or receipt.round_number!=self.round_number
                or receipt.executor_rule_id!='RULE-COMBAT-004:attack-action-execution'
                or receipt.source_request_id!=source.kernel_request.id
                or receipt.result_request_id!=self.source_attack.resolution.request_id):
            raise ValueError('Fight As One requires this actor and round first completed Attack action')
        intent=self.first_weapon_intent
        if (intent.action_id!=source.id.removesuffix(':execute') or intent.actor_id!=self.actor_id
                or intent.target_id!=source.target_id or intent.mount_attack!=(source.mount_attacker is not None)):
            raise ValueError('Fight As One changed the real first Attack weapon/target intent')
        if type(self.target_side) is not CombatSide or self.target_side is source.state.active_turn.side:
            raise ValueError('Fight As One requires its actual opposing target side')
        if self.target_id in (self.actor_id,source.target_id):
            raise ValueError('Fight As One requires another enemy than the original first target')
        if self.source_mount.actor_id!=self.actor_id or not self.source_mount.mounted:
            raise ValueError('Fight As One needs its actual currently ridden mount')
        if self.first_mount_intent is None:
            if intent.mount_attack:raise ValueError('the first natural Attack must retain its actual mount intent')
        else:
            if type(self.first_mount_intent) is not PcMountedAttackIntent:
                raise TypeError('Fight As One retains the first actual natural weapon intent')
            _readmit_source(self.first_mount_intent)
            first=self.first_mount_intent
            if not intent.mount_attack or first.actor_id!=self.actor_id or first.target_id!=source.target_id:
                raise ValueError('Fight As One changed its first natural weapon source')
            if not _same(first.source_mount,self.source_mount):
                raise ValueError('the first and second Attack require the same actual mounted body')
            if first.ability is self.mount_weapon:
                raise ValueError('Fight As One cannot repeat the first mount weapon')

    @property
    def first_execution(self):return self.source_attack.slot.execution
    @property
    def first_target_id(self):return self.source_request.target_id
    @property
    def weapon_instance_id(self):
        return self.actor_id+':mount:'+self.source_mount.mount.value+':'+self.mount_weapon.value


@dataclass(frozen=True,slots=True)
class MountedCrownGrant:
    """The mounted owner certifies a new Prone from this completed Attack/Charge."""
    actor_id:str
    round_number:int
    slot_request_id:str
    source_request:AttackActionExecutionRequest
    source_attack:AttackActionExecutionResult
    source_mount:PcMountedState|PcMountCompanionState
    target_id:str
    target_side:CombatSide
    prone_after:ConditionState

    @_grant_admission
    def __post_init__(self):
        from towr.domain.action_execution_models import AttackActionExecutionRequest,AttackActionExecutionResult
        from towr.domain.pc_mount_models import PcMountedState,CombatMount
        from towr.domain.pc_companion_models import PcMountCompanionState
        from towr.domain.turn_models import CombatActionKind,ManoeuvreKind,CombatSide
        from towr.domain.condition_models import Condition,ConditionState
        for value in (self.actor_id,self.slot_request_id,self.target_id):_id(value,'Mounted Crown')
        for value,kind in ((self.source_request,AttackActionExecutionRequest),(self.source_attack,AttackActionExecutionResult),
                (self.prone_after,ConditionState)):
            if type(value) is not kind:raise TypeError('Mounted Crown retains exact Attack, mount and actual new Prone')
            _readmit_source(value)
        if type(self.source_mount) not in (PcMountedState,PcMountCompanionState):
            raise TypeError('Crown retains its actual ridden source or own retained body')
        _readmit_source(self.source_mount)
        if self.is_companion:
            from towr.domain.pc_mount_companion_sources import mount_companion_profile
            body=self.source_mount
            sources=tuple(mount_companion_profile(CombatMount.GREAT_STAG,barding=barding).definition for barding in (False,True))
            valid_mount=(body.snapshot.state.actor_id==self.actor_id and body.retained_since_round is not None
                and any(_same(body.snapshot.definition,source) for source in sources)
                and not body.snapshot.state.injury.defeated)
        else:
            valid_mount=(self.source_mount.mount is CombatMount.GREAT_STAG and self.source_mount.mounted
                and self.source_mount.actor_id==self.actor_id)
        if type(self.round_number) is not int or self.round_number<1:raise TypeError('Mounted Crown needs its actual round')
        source=self.source_request;result=self.source_attack;receipt=self.first_execution
        if (not valid_mount or source.actor_id!=self.actor_id
                or source.target_id!=self.target_id or result.actor_id!=self.actor_id or result.target_id!=self.target_id
                or result.request_id!=source.id or result.previous_state!=source.state
                or result.slot_index!=source.slot_index or receipt is None
                or receipt.round_number!=self.round_number or receipt.slot_index not in (1,2)
                or receipt.executor_rule_id!='RULE-COMBAT-004:attack-action-execution'
                or receipt.source_request_id!=source.kernel_request.id or receipt.result_request_id!=result.resolution.request_id):
            raise ValueError('Mounted Crown changed its real Great Stag or causal Attack source')
        declaration=receipt.declaration
        if not (declaration.kind is CombatActionKind.ATTACK or declaration.kind is CombatActionKind.MANOEUVRE
                and declaration.manoeuvre is ManoeuvreKind.CHARGE):
            raise ValueError('Mounted Crown requires an actual Attack or Charge')
        if (source.kernel_request.target_state.conditions.has(Condition.PRONE)
                or not self.prone_after.has(Condition.PRONE)):
            raise ValueError('Mounted Crown requires a real newly Prone target')
        if type(self.target_side) is not CombatSide or self.target_side is source.state.active_turn.side:
            raise ValueError('Mounted Crown requires the actual enemy side')

    @property
    def is_companion(self):
        from towr.domain.pc_companion_models import PcMountCompanionState
        return type(self.source_mount) is PcMountCompanionState
    @property
    def first_execution(self):return self.source_attack.slot.execution
    @property
    def first_target_id(self):return self.target_id
    @property
    def mount_weapon(self):
        from towr.domain.pc_mount_attack_models import PcMountAttackAbility
        return PcMountAttackAbility.TRAMPLE
    @property
    def weapon_instance_id(self):return self.actor_id+':mount:great_stag:trample'
    @property
    def attack_id(self):return 'trample'


@dataclass(frozen=True,slots=True)
class FightAsOneThirdActionGrant:
    """Exactly one complementary Fight/Crown action after their actual first two."""
    slot_request_id:str
    fight:FightAsOneGrant
    crown:MountedCrownGrant
    second_request:AttackActionExecutionRequest
    second_attack:AttackActionExecutionResult

    @_grant_admission
    def __post_init__(self):
        from towr.domain.action_execution_models import AttackActionExecutionRequest,AttackActionExecutionResult
        from towr.domain.pc_mount_attack_models import PcMountAttackAbility
        _id(self.slot_request_id,'composite Fight/Crown')
        for value,kind in ((self.fight,FightAsOneGrant),(self.crown,MountedCrownGrant),
                (self.second_request,AttackActionExecutionRequest),(self.second_attack,AttackActionExecutionResult)):
            if type(value) is not kind:raise TypeError('third action retains both exact grants and actual second Attack')
            _readmit_source(value)
        fight,crown=self.fight,self.crown;source,result=self.second_request,self.second_attack
        if (fight.actor_id!=crown.actor_id or fight.round_number!=crown.round_number
                or not _same(fight.source_mount,crown.source_mount) or source.actor_id!=fight.actor_id
                or source.slot_index!=2 or result.slot_index!=2 or result.actor_id!=fight.actor_id
                or result.request_id!=source.id or result.previous_state!=source.state
                or result.target_id!=source.target_id or result.slot.execution is None
                or result.slot.execution.round_number!=fight.round_number
                or result.slot.execution.id!=source.id
                or result.slot.execution.executor_rule_id!='RULE-COMBAT-004:attack-action-execution'
                or result.slot.execution.source_request_id!=source.kernel_request.id
                or result.slot.execution.result_request_id!=result.resolution.request_id
                or source.state.active_turn.action_slots[0].execution!=fight.first_execution):
            raise ValueError('third action changed the actual mounted actor, round or completed second Attack')
        if fight.first_mount_intent is not None or fight.first_weapon_intent.mount_attack:
            raise ValueError('the accepted third-action chains start with the actual rider weapon Attack')
        if fight.mount_weapon is PcMountAttackAbility.TRAMPLE:
            raise ValueError('the third action must use a different second natural weapon')
        if crown.first_execution.slot_index==1:
            if (crown.first_execution!=fight.first_execution or result.slot.crown_of_antlers!=crown
                    or result.slot.fight_as_one is not None or source.target_id!=fight.first_target_id):
                raise ValueError('Crown then Fight requires the actual first-attack Crown Trample')
        else:
            if (result.slot.fight_as_one!=fight or result.slot.crown_of_antlers is not None
                    or crown.source_request!=source or crown.source_attack!=result
                    or crown.target_id!=fight.target_id):
                raise ValueError('Fight then Crown requires that actual second natural Attack to cause Prone')

    @property
    def actor_id(self):return self.fight.actor_id
    @property
    def round_number(self):return self.fight.round_number
    @property
    def first_execution(self):return self.fight.first_execution
    @property
    def second_execution(self):return self.second_attack.slot.execution
    @property
    def source_mount(self):return self.fight.source_mount
    @property
    def target_id(self):return self.fight.target_id if self.crown.first_execution.slot_index==1 else self.crown.target_id
    @property
    def target_side(self):return self.fight.target_side
    @property
    def mount_weapon(self):return self.fight.mount_weapon if self.crown.first_execution.slot_index==1 else self.crown.mount_weapon
    @property
    def weapon_instance_id(self):return self.actor_id+':mount:'+self.source_mount.mount.value+':'+self.mount_weapon.value

"""Source-bound second Attack of an actual natural fighter (GM1.1 VII136)."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.attack_models import AttackOutcome,DamageImpactSpec
from towr.domain.condition_models import Condition
from towr.domain.npc_natural_combat_models import natural_combat_source
from towr.domain.npc_roster_models import NpcDefinition
from towr.domain.turn_models import (ActionSlotGrant,CombatActionDeclaration,CombatActionKind,
    CombatActionSlotRequest,ManoeuvreKind,PIN_AND_TEAR_RULE_ID)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcAttackProof


@dataclass(frozen=True,slots=True)
class NaturalPinAndTearGrant:
    """The actual successful Jaws Charge and same-target Claws source."""
    definition:NpcDefinition
    first:PcAttackProof
    slot_request_id:str

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain._pc_attack_evidence import _canonical_attack
        from towr.rules.attack_action_execution import _complete_attack_action,_validate_attack_action_slot
        if type(self.definition) is not NpcDefinition or type(self.first) is not PcAttackProof:
            raise TypeError('Pin and Tear requires its actual creature source and first Attack proof')
        replace(self.definition)
        source=natural_combat_source(self.definition)
        if source is None or source.pin_and_tear is None:
            raise ValueError('Pin and Tear requires its complete actual natural ability')
        replace(source)
        request,execution=self.first.request,self.first.execution
        turn=request.state.active_turn
        jaws=next(row for row in self.definition.attacks if row.id==source.pin_and_tear[0])
        if (turn is None or turn.actor_id!=request.actor_id or request.slot_index!=1
                or len(turn.action_slots)!=1 or turn.action_slots[0].grant is not ActionSlotGrant.STANDARD
                or turn.action_slots[0].declaration.manoeuvre is not ManoeuvreKind.CHARGE
                or request.charge_movement is None or request.mount_attacker is not None
                or not _same(self.first.weapon_intent.natural_attack,jaws)
                or request.kernel_request.can_target_leave_zone
                or execution.resolution.attack.outcome is not AttackOutcome.HIT
                or type(self.slot_request_id) is not str or not self.slot_request_id.endswith(':attack2:reserve')):
            raise ValueError('Pin and Tear needs its actual successful first Jaws Charge')
        spatial=request.charge_movement.source_request.spatial_state
        if spatial.placement_for(request.actor_id).side_id==spatial.placement_for(request.target_id).side_id:
            raise ValueError('Pin and Tear cannot attack an ally')
        _validate_attack_action_slot(request)
        _canonical_attack(request.kernel_request.attack,execution.resolution.attack)
        if not _same(execution,_complete_attack_action(request,execution.resolution)):
            raise ValueError('Pin and Tear first Attack is detached from its actual execution')

    @property
    def actor_id(self):return self.first.request.actor_id
    @property
    def target_id(self):return self.first.request.target_id
    @property
    def round_number(self):return self.first.request.state.round_number
    @property
    def first_execution(self):return self.first.execution.slot.execution
    @property
    def rule_id(self):return PIN_AND_TEAR_RULE_ID
    @property
    def attack_profile(self):
        claws=natural_combat_source(self.definition).pin_and_tear[1]
        return next(row for row in self.definition.attacks if row.id==claws)


def build_natural_pin_and_tear_slot(state):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot,pc_opponent_ids
    from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_action_id,pc_melee_proof_event
    from towr.domain.pc_monstrosity_attack_models import natural_target_available
    from towr.domain.pc_golden_voice_models import _available_body
    turn=state.round_state.active_turn
    if (turn is None or turn.actor_id in state.source.pc_activation_order or len(turn.action_slots)!=1
            or not turn.action_slots[0].executed or turn.action_slots[0].declaration.manoeuvre is not ManoeuvreKind.CHARGE
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):return None
    actor=turn.actor_id
    definition=pc_actor_npc_snapshot(state,actor).definition
    source=natural_combat_source(definition)
    if (source is None or source.pin_and_tear is None or not _available_body(state,actor)
            or pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)):return None
    first=next((event for row in reversed(state.history) if type(event:=pc_melee_proof_event(row)) is PcAttackProof
        and event.execution.slot.execution==turn.action_slots[0].execution),None)
    if (first is None or first.weapon_intent.natural_attack is None
            or first.weapon_intent.natural_attack.id!=source.pin_and_tear[0]
            or first.execution.resolution.attack.outcome is not AttackOutcome.HIT):return None
    target=first.request.target_id
    if target not in pc_opponent_ids(state,actor):return None
    claws=next(row for row in definition.attacks if row.id==source.pin_and_tear[1])
    if not natural_target_available(state,actor,target,claws):return None
    identifier=pc_melee_action_id(state,actor)+':attack2:reserve'
    grant=NaturalPinAndTearGrant(definition,first,identifier)
    return CombatActionSlotRequest(identifier,state.round_state,actor,
        CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,grant.rule_id,pin_and_tear=grant)

"""Warrior Priest of Ulric's Battle Howl (GM1.1 VII117)."""
from __future__ import annotations

from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.test_models import QualityModifier,TestQuality

BATTLE_HOWL_RULE_ID='BOOK-GM-GUIDE:1.1:p117:warrior-priest-ulric:battle-howl'


@dataclass(frozen=True,slots=True)
class BattleHowlDeclaration:
    actor_id: str
    round_number: int
    listener_ids: tuple[str,...]
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.gm_confirmation_id)):
            raise TypeError('Battle Howl requires its actual source and GM confirmation')
        if type(self.round_number) is not int or self.round_number<1:
            raise ValueError('Battle Howl needs its actual positive combat round')
        if (type(self.listener_ids) is not tuple or not self.listener_ids
                or any(type(value) is not str or not value.strip() for value in self.listener_ids)
                or len(set(self.listener_ids))!=len(self.listener_ids) or self.actor_id in self.listener_ids):
            raise ValueError('Battle Howl retains ordered distinct allied listeners')


@dataclass(frozen=True,slots=True)
class PcBattleHowlProof:
    id: str
    declaration: BattleHowlDeclaration
    attack_id: str
    listener_ids: tuple[str,...]
    source_zone_id: str

    def __post_init__(self):
        if (type(self.declaration) is not BattleHowlDeclaration or type(self.listener_ids) is not tuple
                or any(type(value) is not str or not value.strip() for value in (self.id,self.attack_id,self.source_zone_id))
                or self.id != self.attack_id+':battle-howl'
                or tuple(value for value in self.declaration.listener_ids if value in self.listener_ids)!=self.listener_ids):
            raise ValueError('Battle Howl retains the exact attack identity and ordered heard allies')

    @property
    def actor_id(self):return self.declaration.actor_id

    @property
    def applied_rule_ids(self):return (BATTLE_HOWL_RULE_ID,)


@dataclass(frozen=True,slots=True)
class PcBattleHowlEchoProof:
    id: str
    actor_id: str
    howl_id: str
    round_number: int
    charge_id: str

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id,self.howl_id,self.charge_id))
                or type(self.round_number) is not int or self.round_number<1 or self.id!=self.charge_id+':battle-howl-echo'):
            raise ValueError('Battle Howl echo retains one actual Charge, source and round')

    @property
    def applied_rule_ids(self):return (BATTLE_HOWL_RULE_ID,)


def _successful_charge(proof,actor,round_number):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_detachment_models import DetachmentPermission
    from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant
    from towr.domain.attack_models import AttackOutcome
    if type(proof) is PcAttackProof:
        charge=proof.request.charge_movement is not None
    elif type(proof) is PcImmediateStrikeProof:
        grant=proof.request.grant
        charge=type(grant) is DetachmentPermission and grant.charge
        if type(grant) is MonstrosityStrikeGrant:
            # The source of a natural attack series is the actual paid action.
            from towr.domain.turn_models import ManoeuvreKind
            charge=grant.source_execution.declaration.manoeuvre is ManoeuvreKind.CHARGE
    else:return False
    return (charge and proof.request.actor_id==actor
        and proof.request.state.round_number==round_number
        and proof.execution.resolution.attack.outcome is AttackOutcome.HIT)


def expected_battle_howl(state):
    spec=state.source.battlefield
    if spec is None or not spec.battle_howls or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    from towr.domain.pc_actor_models import pc_actor_side,pc_combatant_actor_ids,pc_spatial_actor_id
    from towr.domain.pc_seance_models import has_spoken_voice
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_hold_line_models import hearing_from_zone
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    round_number=state.round_state.round_number
    announcements={row.actor_id:row for row in spec.battle_howls if row.round_number==round_number}
    if not announcements:return None
    consumed={proof.declaration for row in state.history if type(proof:=pc_melee_proof_event(row)) is PcBattleHowlProof}
    for row in reversed(state.history):
        proof=pc_melee_proof_event(row)
        if pc_turn_start_evidence(proof) is not None:break
        actor=getattr(getattr(proof,'request',None),'actor_id',None)
        declaration=announcements.get(actor)
        if declaration is None or declaration in consumed or not _successful_charge(proof,actor,round_number):continue
        source=actor_npc_support(state,actor)
        active=set(pc_combatant_actor_ids(state))
        if (source is None or not source.battle_howl or actor not in active or not _available_body(state,actor)
                or not has_spoken_voice(state,actor)):continue
        zone=state.battlefield.spatial.placement_for(pc_spatial_actor_id(state,actor)).zone_id
        listeners=tuple(listener for listener in declaration.listener_ids if listener in active
            and pc_actor_side(state,actor) is pc_actor_side(state,listener)
            and hearing_from_zone(state,zone,listener))
        identifier=proof.request.id+':battle-howl'
        return PcBattleHowlProof(identifier,declaration,proof.request.id,listeners,zone)
    return None


def project_battle_howl(state,proof):
    from towr.domain._pc_projection_common import _same
    expected=expected_battle_howl_echo(state) if type(proof) is PcBattleHowlEchoProof else expected_battle_howl(state)
    _same(proof,expected,'Battle Howl changed its actual Charge, round or hearing')
    return {}


def battle_howl_quality(state,actor,test,*,charge=True):
    if not charge or not _actual_echo(state,actor):
        return test
    from towr.domain.pc_actor_models import pc_actor_injury
    if pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        return test
    modifier=QualityModifier(BATTLE_HOWL_RULE_ID,TestQuality.GLORIOUS)
    if modifier in test.quality_modifiers:return test
    return replace(test,quality_modifiers=(*test.quality_modifiers,modifier))


def battle_howl_route_echo(state,plan):
    """Only the physical route of the Charge that actually echoed the howl."""
    actor=plan.actor_id
    if not _actual_echo(state,actor):return False
    from towr.domain.pc_portal_prayer_models import PortalMovementBudget
    if plan.budget in (PortalMovementBudget.MANOEUVRE,PortalMovementBudget.INTERCEPTOR):
        return True
    if plan.budget is not PortalMovementBudget.WATER_CONTINUATION:return False
    from towr.domain.pc_water_route_models import pending_pc_water_route,water_route_original_producer
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof
    from towr.domain.charge_models import ChargeMovementRequest
    pending=pending_pc_water_route(state)
    if pending is None or pending[1].request.plan.actor_id!=actor:return False
    producer=water_route_original_producer(state,pending[0])
    return (type(producer) is PcInterceptorMovementProof
        and producer.actor_id==actor or type(producer) is PcPortalManoeuvreProof
        and type(producer.request.intent) is ChargeMovementRequest)


def battle_howl_echo_available(state,actor):
    if state.source.battlefield is None or not state.source.battlefield.battle_howls:
        return False
    from towr.domain.pc_seance_models import has_spoken_voice
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    if not has_spoken_voice(state,actor):return False
    number=state.round_state.round_number
    return any(type(proof:=pc_melee_proof_event(row)) is PcBattleHowlProof and proof.declaration.round_number==number
            and actor in proof.listener_ids for row in state.history)


def _echo_charge(state,actor=None):
    from towr.domain.pc_interceptor_models import interceptor_commitment
    from towr.domain.pc_detachment_models import DetachmentPermission
    from towr.domain.turn_models import CombatActionKind,ManoeuvreKind
    commit=interceptor_commitment(state)
    if (commit is not None and type(commit.grant) is DetachmentPermission and commit.grant.charge
            and (actor is None or actor==commit.actor_id)):
        return commit.actor_id,commit.id
    if state.interceptions:return None
    turn=state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].declaration.kind is not CombatActionKind.MANOEUVRE
            or turn.action_slots[-1].declaration.manoeuvre is not ManoeuvreKind.CHARGE
            or actor is not None and actor!=turn.actor_id):return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return turn.actor_id,pc_melee_action_id(state,turn.actor_id)+':battlefield:charge'


def _actual_echo(state,actor):
    if state.source.battlefield is None or not state.source.battlefield.battle_howls:return False
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    charge=_echo_charge(state,actor)
    # Natural series retains the same Charge after the parent slot has closed.
    if charge is None:return False
    return any(type(proof:=pc_melee_proof_event(row)) is PcBattleHowlEchoProof
        and (proof.actor_id,proof.charge_id,proof.round_number)==(actor,charge[1],state.round_state.round_number)
        for row in state.history)


def expected_battle_howl_echo(state):
    if (state.source.battlefield is None or not state.source.battlefield.battle_howls or state.pending
            or state.pending_wound is not None or state.magic_pending is not None):return None
    charge=_echo_charge(state)
    if charge is None:return None
    actor,charge_id=charge
    if _actual_echo(state,actor) or not battle_howl_echo_available(state,actor):return None
    if state.interceptions:
        if state.interceptions[-1].movement_id is not None:return None
    else:
        turn=state.round_state.active_turn
        if turn.action_slots[-1].closed:return None
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        if current_pc_charge(state,actor) is not None:return None
        from towr.domain.pc_water_route_models import pending_pc_water_route
        if pending_pc_water_route(state) is not None:return None
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_actor_models import pc_actor_injury
    if not _available_body(state,actor) or pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    howl=next(proof for row in state.history if type(proof:=pc_melee_proof_event(row)) is PcBattleHowlProof
        and proof.declaration.round_number==state.round_state.round_number and actor in proof.listener_ids)
    return PcBattleHowlEchoProof(charge_id+':battle-howl-echo',actor,howl.id,state.round_state.round_number,charge_id)

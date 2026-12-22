"""Centigor's real Charge pre-Attack Stagger wave (GM1.1 VII149)."""
from dataclasses import dataclass,field,replace

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.charge_models import ChargeMovementResult
from towr.domain.condition_models import Condition
from towr.domain.turn_models import CombatActionAbandonment,CombatRoundState

DRUNKEN_RAMPAGE_RULE_ID='BOOK-GM-GUIDE:1.1:p149:drunken-rampage'
DRUNKEN_RAMPAGE_ABANDONED_RULE_ID=DRUNKEN_RAMPAGE_RULE_ID+':charge-abandoned'


@dataclass(frozen=True,slots=True)
class PcDrunkenRampageProof:
    charge: ChargeMovementResult
    target_ids: tuple[str,...]
    body_targets: tuple[tuple[str,BilocationImpactTarget],...]=field(default=(),kw_only=True)

    def __post_init__(self):
        if type(self.charge) is not ChargeMovementResult or not self.charge.attack_allowed:
            raise ValueError('Drunken Rampage requires its actual completed Charge movement')
        replace(self.charge)
        from towr.domain.pc_warped_form_models import validate_stagger_wave_targets
        validate_stagger_wave_targets(self.actor_id,self.target_ids,self.body_targets)

    @property
    def actor_id(self):return self.charge.actor_id

    @property
    def activation_id(self):return self.charge.source_request.id+':drunken-rampage'

    @property
    def id(self):return self.activation_id

    @property
    def applied_rule_ids(self):return (DRUNKEN_RAMPAGE_RULE_ID,)


def _actor(state):
    from towr.domain.pc_quickening_storm_models import _wave_ready
    turn=state.round_state.active_turn
    if not _wave_ready(state) or turn is None or turn.actor_id in state.source.pc_activation_order:return None
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    if not getattr(actor_npc_support(state,turn.actor_id),'drunken_rampage',False):return None
    return turn.actor_id


def rampage_target_unstaggered(state,target,body):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_bilocation_combat import bilocation_body_view,frozen_bilocation_body_present
    if body is not None:
        if not frozen_bilocation_body_present(state,body):return False
        state=bilocation_body_view(state,body)
        target=body.effect.caster_id
    return not pc_actor_injury(state,target).conditions.has(Condition.STAGGERED)


def expected_drunken_rampage(state):
    actor=_actor(state)
    if actor is None:return None
    from towr.domain.pc_warped_form_models import current_warped_form
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_companion
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_quickening_storm_models import _storm_targets
    if current_warped_form(state) is not None:return None
    charge=current_pc_charge(state,actor)
    if (charge is None or actor not in pc_combatant_actor_ids(state)
            or any(type(row:=pc_melee_proof_event(proof)) is PcDrunkenRampageProof
                and row.charge.source_request.id==charge.source_request.id for proof in state.history)):
        return None
    candidates,body_targets=_storm_targets(state,actor)
    physical=dict(body_targets)
    def close(target):
        body=pc_companion(state,target)
        position=target if body is None or body.retained_since_round is not None else body.rider_id
        return battlefield_range(state.battlefield,actor,position) is RangedWeaponRange.CLOSE
    targets=tuple(target for target in candidates
        if rampage_target_unstaggered(state,target,physical.get(target))
        and close(target))
    return PcDrunkenRampageProof(charge,targets,body_targets=tuple((target,physical[target])
        for target in targets if target in physical))


@dataclass(frozen=True,slots=True)
class PcDrunkenRampageAbandonedProof:
    activation_id:str
    abandonment:CombatActionAbandonment
    round_state:CombatRoundState

    def __post_init__(self):
        if (type(self.activation_id) is not str or not self.activation_id.strip()
                or type(self.abandonment) is not CombatActionAbandonment
                or type(self.round_state) is not CombatRoundState
                or self.abandonment.rule_id!=DRUNKEN_RAMPAGE_ABANDONED_RULE_ID
                or self.abandonment.source_id!=self.activation_id):
            raise ValueError('Drunken Rampage abandonment retains its actual Charge source and slot')
        replace(self.abandonment)
        replace(self.round_state)

    @property
    def actor_id(self):return self.abandonment.actor_id

    @property
    def id(self):return self.abandonment.id


def expected_drunken_abandonment(state):
    actor=_actor(state)
    if actor is None:return None
    from towr.domain.pc_warped_form_models import current_warped_form,PcWarpedFormEndProof
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_injury,pc_attack_target_ids
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    turn=state.round_state.active_turn
    if current_warped_form(state) is not None or not turn.action_slots or turn.action_slots[-1].closed:return None
    slot=turn.action_slots[-1]
    events=tuple(pc_melee_proof_event(row) for row in state.history)
    activation=next((row for row in reversed(events) if type(row) is PcDrunkenRampageProof
        and row.actor_id==actor and row.charge.round_state.round_number==state.round_state.round_number
        and row.charge.round_state.active_turn.action_slots[-1].index==slot.index),None)
    if activation is None or not any(type(row) is PcWarpedFormEndProof
            and row.activation_id==activation.activation_id for row in events):return None
    target=activation.charge.target_id
    if (actor in pc_combatant_actor_ids(state) and target in pc_attack_target_ids(state,actor)
            and battlefield_range(state.battlefield,actor,target) is RangedWeaponRange.CLOSE
            and current_pc_charge(state,actor) is not None
            and not any(pc_actor_injury(state,actor).conditions.has(value)
                for value in (Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN))):return None
    abandonment=CombatActionAbandonment(activation.id+':abandoned',activation.id,actor,
        state.round_state.round_number,slot.index,slot.declaration,rule_id=DRUNKEN_RAMPAGE_ABANDONED_RULE_ID)
    clock=replace(state.round_state,active_turn=replace(turn,action_slots=(
        *turn.action_slots[:-1],replace(slot,abandonment=abandonment))))
    return PcDrunkenRampageAbandonedProof(activation.id,abandonment,clock)

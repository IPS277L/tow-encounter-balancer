"""A real standard Recover while maintaining a patient's sole fatal ward.

No item interaction, pickup or treatment is added. Ordinary Recover benefits
and actual anatomical prices remain with the existing Recover/Morr owners.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverActionExecutionResult, RecoverConditionTarget,
    RecoverMode, RecoverStandardChoice,
)
from towr.domain.turn_models import CombatActionKind, CombatActionDeclaration, CombatActionSlotRequest, ActionSlotGrant

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.turn_models import CombatActionSlotResult
    from towr.domain.faith_morr_recover_models import MorrStandardRecover


def _values(state, actor):
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    from towr.domain.pc_melee_result_models import PcMeleeState, validate_pc_melee_state_source, pc_melee_action_id, _ready
    from towr.domain.pc_faith_tactics import pc_faith_contact_must_continue
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_character_body, pc_opponent_ids
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.magic_models import WizardMagicState
    from towr.domain.pc_prayer_rally_models import _ongoing
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    from towr.rules.turn_resolution import reserve_combat_action_slot
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
    from towr.domain.faith_morr_recover_models import MorrStandardRecover
    if type(state) is not PcMeleeState:
        raise TypeError('Faith vigil retains its exact complete native before-frame')
    validate_pc_melee_state_source(state)
    _ready(state)
    turn = state.round_state.active_turn
    if turn is None or turn.actor_id != actor or turn.action_slots or not pc_faith_contact_must_continue(state, actor):
        raise ValueError('Faith vigil requires its actual unreserved own turn and sole fatal contact')
    injury = pc_actor_injury(state, actor)
    if injury.conditions.has(Condition.DEFENCELESS) or injury.conditions.has(Condition.BROKEN):
        raise ValueError('incapacity or compulsory flight prohibits voluntary Faith vigil')
    identifier = pc_melee_action_id(state, actor) + ':faith-vigil'
    reservation = reserve_combat_action_slot(CombatActionSlotRequest(identifier + ':reserve',
        state.round_state, actor, CombatActionDeclaration(CombatActionKind.RECOVER), ActionSlotGrant.STANDARD))
    ongoing = _ongoing(state, actor, injury) | pc_ailment_conditions(state, actor)
    def target(condition):
        return (RecoverConditionTarget(actor, injury.conditions, None)
            if injury.conditions.has(condition) and condition not in ongoing else None)
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    enemies = any(spatial.placement_for(other).zone_id == origin for other in pc_opponent_ids(state, actor))
    request = RecoverActionExecutionRequest(identifier, reservation.state, actor, injury.conditions,
        enemies, reservation.slot.index, RecoverMode.STANDARD,
        RecoverStandardChoice(WizardMagicState(), staggered_target=target(Condition.STAGGERED),
            prone_target=dwellers_prone_target(state, target(Condition.PRONE))))
    result = expected_pc_standard_recover(request)
    body_facts = pc_actor_character_body(state, actor).body_facts if type(injury) is CharacterInjuryState else ()
    receipt = MorrStandardRecover(actor, injury, result, body_facts=body_facts)
    return reservation, result, receipt


@dataclass(frozen=True, slots=True)
class PcFaithVigilProof:
    source: PcMeleeState
    actor_id: str
    reservation: CombatActionSlotResult = field(init=False)
    result: RecoverActionExecutionResult = field(init=False)
    body: MorrStandardRecover = field(init=False)

    def __post_init__(self):
        for name, value in zip(('reservation', 'result', 'body'), _values(self.source, self.actor_id), strict=True):
            object.__setattr__(self, name, value)

    @property
    def id(self):
        return self.result.request_id


def apply_pc_faith_vigil(before, proof, updates):
    if type(proof) is not PcFaithVigilProof or not _same(proof.source, before) or not _same(proof, replace(proof)):
        raise ValueError('Faith vigil changed its actual current source, paid Recover or body')
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_morr_body_models import put_morr_body
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body
    from towr.domain.injury_models import CharacterInjuryState
    protections = tuple(append_morr_mortality(ledger, proof.body)
        if ledger.target_id == proof.actor_id else ledger for ledger in before.morr_protections)
    injury = next((ledger.state for ledger in protections if ledger.target_id == proof.actor_id), proof.body.state)
    updates['morr_protections'] = protections
    terminal=()
    if type(pc_actor_injury(before,proof.actor_id)) is CharacterInjuryState:
        protected=next((ledger for ledger in protections if ledger.target_id==proof.actor_id),None)
        terminal=(protected.terminal_wounds if protected is not None
            else pc_actor_character_body(before,proof.actor_id).terminal_body)
    put_morr_body(before, updates, proof.actor_id, injury=injury,terminal_body=terminal)
    updates['round_state'] = proof.result.round_state

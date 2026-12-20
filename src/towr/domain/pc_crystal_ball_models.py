"""A paid Crystal Ball study and its declared actual Attack Test (GM1.1 VI87)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.test_models import QualityModifier, Skill, TestQuality, TestRequest, TestResult
from towr.domain.turn_models import (
    ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind, CombatRoundState, ImproviseKind,
)

if TYPE_CHECKING:
    from towr.domain.arcane_item_models import CrystalBallStudy
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline

CRYSTAL_BALL_RULE_ID = 'RULE-MAGIC-ITEM-006:crystal-ball'
CRYSTAL_BALL_ACTION = CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.ABILITY, improvise_approach_id=CRYSTAL_BALL_RULE_ID)


def selected_crystal_ball_study(state):
    turn = state.round_state.active_turn
    if turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    if state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions:
        return None
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration != CRYSTAL_BALL_ACTION):
        return None
    from towr.domain.pc_magic_actor_models import actor_wizard, source_actor_wizard
    if turn.actor_id in (*state.source.pc_activation_order,*state.source.npc_activation_order):
        wizard = source_actor_wizard(state.source,turn.actor_id)
    else:
        wizard = actor_wizard(state,turn.actor_id)
    if wizard is None or not wizard.arcane_items.crystal_ball or not wizard.arcane_items.crystal_ball_studies:
        return None
    from towr.domain.pc_bilocation_combat import active_bilocation_channel, declared_bilocation_placement
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_golden_voice_models import _available_body
    if active_bilocation_channel(state) is not None or not _available_body(state,turn.actor_id):
        return None
    if any(pc_actor_injury(state,turn.actor_id).conditions.has(condition) for condition in (Condition.BLINDED,Condition.BROKEN)):
        return None
    study = next((row for row in wizard.arcane_items.crystal_ball_studies
        if row.round_number == state.round_state.round_number),None)
    if study is None or declared_bilocation_placement(state,turn.actor_id,study.body) != turn.actor_id:
        return None
    from towr.domain.pc_pit_of_despair_models import pit_burial
    if pit_burial(state,turn.actor_id) is not None:
        return None
    return study


def crystal_ball_test(state):
    study = selected_crystal_ball_study(state)
    if study is None:
        raise ValueError('Crystal Ball study requires the actual available bearer and declared turn')
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    return _social_test(state,actor,pc_melee_action_id(state,actor)+':crystal-ball',Skill.AWARENESS,
        None,sight_required=True,honour=False)


@dataclass(frozen=True, slots=True)
class PcCrystalBallProof:
    actor_id: str
    body_id: str
    study: CrystalBallStudy
    test: TestRequest
    result: TestResult
    previous_round: CombatRoundState
    round_state: CombatRoundState
    receipt: ActionExecutionReceipt
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def id(self): return self.receipt.id

    @property
    def tests(self): return ((self.actor_id,self.test,self.result),)


def complete_crystal_ball_study(state, test, result, decline, glorious):
    study = selected_crystal_ball_study(state)
    if study is None:
        raise ValueError('Crystal Ball study requires its actual source')
    previous = state.round_state
    turn = previous.active_turn
    if len(turn.action_slots) != 1 or turn.action_slots[0].closed or turn.action_slots[0].declaration != CRYSTAL_BALL_ACTION:
        raise ValueError('Crystal Ball study spends its actual reserved Improvise action')
    slot = turn.action_slots[0]
    receipt = ActionExecutionReceipt(test.id+':execute',CRYSTAL_BALL_RULE_ID,test.id,result.trace.request_id,
        turn.actor_id,previous.round_number,slot.index,slot.declaration)
    after = replace(previous,active_turn=replace(turn,action_slots=(replace(slot,execution=receipt),)))
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    return PcCrystalBallProof(turn.actor_id,portal_physical_body_id(state,turn.actor_id),study,test,result,
        previous,after,receipt,decline,glorious)


def project_crystal_ball_study(state, proof):
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain._pc_projection_common import _same
    updates = {}
    test = project_distract_test(state,updates,proof.actor_id,Skill.AWARENESS,crystal_ball_test(state),
        proof.result,proof.decline,proof.glorious,action=CombatActionKind.IMPROVISE,allow_honour=False)
    _same(proof,complete_crystal_ball_study(state,test,proof.result,proof.decline,proof.glorious),
          'Crystal Ball study changed the actual bearer, declaration, Test or paid action')
    updates['round_state'] = proof.round_state
    return updates


def _study_placement(state, proof):
    from towr.domain.pc_bilocation_combat import bilocation_body_targets, portal_physical_body_id
    if proof.actor_id in state.exited_npc_ids:
        return None
    targets = bilocation_body_targets(state,proof.actor_id)
    if targets:
        return next((placement for placement,target in targets.items() if target.body_id == proof.body_id),None)
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    if (portal_physical_body_id(state,proof.actor_id) != proof.body_id
            or injury_is_defeated(pc_actor_injury(state,proof.actor_id))):
        return None
    return proof.actor_id


def crystal_ball_attack_test(state, actor, target, test):
    """Read eligibility and successful study from the actual prefix; never spend during preparation."""
    if test.automatic_failure_rule_id is not None:
        return test
    owners = (*state.source.party,
        *(row.definition.generated_components for row in state.source.npc_sources),
        *(row.source.npc for row in getattr(state,'reinforcements',())))
    if not any(getattr(getattr(getattr(row,'wizard',None),'arcane_items',None),'crystal_ball_studies',())
            for row in owners):
        return test
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    studies = []
    started = set()
    for row in reversed(state.history):
        proof = pc_melee_proof_event(row)
        start = pc_turn_start_evidence(proof)
        if start is not None:
            started.add(start.turn.actor_id)
        if type(proof) is PcCrystalBallProof and proof.study.attack_id == test.id and proof.actor_id not in started:
            if proof.result.effective_successes > 0:
                studies.append(proof)
    if not studies:
        return test
    owners = bilocation_body_owners(state)
    actor_side = pc_actor_side(state,owners.get(actor,actor))
    target_side = pc_actor_side(state,owners.get(target,target))
    for proof in studies:
        bearer_side = pc_actor_side(state,proof.actor_id)
        if actor_side is bearer_side or target_side is not bearer_side:
            continue
        placement = _study_placement(state,proof)
        if placement is None:
            continue
        if state.battlefield is not None:
            distance = battlefield_range(state.battlefield,placement,target)
            if distance not in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM):
                continue
        # Scenes without a spatial graph are the existing Close/Short opening.
        return replace(test,quality_modifiers=(*test.quality_modifiers,
            QualityModifier(CRYSTAL_BALL_RULE_ID,TestQuality.GRIM)))
    return test

"""Golden Voice in the ordinary native clock, without a Faith journal."""
from dataclasses import dataclass, replace

from towr.domain.golden_voice_models import (
    GOLDEN_VOICE_RULE_ID, GoldenVoiceCost, GoldenVoiceSource,
    GoldenVoiceOpportunity, GoldenVoiceResult, use_golden_voice, validate_golden_voice_source,
)
from towr.domain.turn_models import (
    CombatActionKind, CombatActionDeclaration, ImproviseKind,
    ActionExecutionReceipt, CombatRoundState,
)


def _voice_owner(state, actor):
    from towr.domain.talent_actor_models import pc_talent_owner_facts, generated_talent_owner_facts
    if actor in state.source.pc_activation_order:
        owner = state.source.participant(actor)
        facts = pc_talent_owner_facts(owner)
    else:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        owner = pc_actor_npc_snapshot(state, actor).definition.generated_components
        if owner is None:
            return None
        facts = generated_talent_owner_facts(owner)
    voice = getattr(owner, 'voice', None)
    validate_golden_voice_source(owner.talents, facts, voice)
    return voice


def _available_body(state, actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import CharacterInjuryState, injury_is_defeated
    from towr.domain.condition_models import Condition
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    injury = pc_actor_injury(state, actor)
    if injury_is_defeated(injury) or injury.conditions.has(Condition.DEFENCELESS):
        return False
    if not returned_body_allows_actions(state, actor):
        return False
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_actor_models import pc_actor_character_body
        from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
        if not terminal_body_allows_actions(pc_actor_character_body(state, actor)):
            return False
    conscious = next((row.current_consciousness for row in getattr(state, 'faith_actors', ())
        if row.actor_id == actor), None)
    return conscious is None or conscious.conscious


def selected_pc_golden_voice(state, actor=None, cost=None):
    turn = state.round_state.active_turn
    if turn is None or actor is not None and actor != turn.actor_id:
        return None
    actor = turn.actor_id
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected, pc_broken_turn_blocked
    if pc_broken_turn_blocked(state) or pc_broken_run_selected(state) or not _available_body(state, actor):
        return None
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state, actor):
        return None
    voice = _voice_owner(state, actor)
    if voice is None or not voice.voice_available_confirmed:
        return None
    used = set()
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    for row in state.history:
        row = pc_melee_proof_event(row)
        if type(row) is PcGoldenVoiceProof and row.actor_id == actor:
            used.add(row.opportunity.id)
    candidates = tuple(row for row in voice.opportunities if row.id not in used
        and (cost is None or row.cost is cost))
    for row in candidates:
        if row.cost is GoldenVoiceCost.INCIDENTAL:
            if not turn.action_slots:
                return row
        elif not turn.action_slots or (len(turn.action_slots) == 1 and not turn.action_slots[0].closed
                and turn.action_slots[0].declaration == golden_voice_declaration(row)):
            return row
    return None


def golden_voice_declaration(opportunity):
    return CombatActionDeclaration(CombatActionKind.IMPROVISE, improvise_kind=ImproviseKind.ABILITY,
        improvise_approach_id=GOLDEN_VOICE_RULE_ID + ':' + opportunity.id)


@dataclass(frozen=True, slots=True)
class PcGoldenVoiceProof:
    id: str
    actor_id: str
    source: GoldenVoiceSource
    opportunity: GoldenVoiceOpportunity
    result: GoldenVoiceResult
    previous_round: CombatRoundState
    round_state: CombatRoundState
    receipt: ActionExecutionReceipt | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.id, self.actor_id)):
            raise TypeError('Golden Voice use retains its exact actual actor and execution identity')
        for value, kind in ((self.source, GoldenVoiceSource), (self.opportunity, GoldenVoiceOpportunity),
                (self.result, GoldenVoiceResult), (self.previous_round, CombatRoundState),
                (self.round_state, CombatRoundState)):
            if type(value) is not kind:
                raise TypeError('Golden Voice proof retains its exact complete source, outcome and clock')
            replace(value)
        if self.receipt is not None:
            if type(self.receipt) is not ActionExecutionReceipt:
                raise TypeError('paid Golden Voice retains its actual Improvise execution receipt')
            replace(self.receipt)
        if (self.receipt is None) != (self.opportunity.cost is GoldenVoiceCost.INCIDENTAL):
            raise ValueError('Golden Voice retains the actual GM-approved incidental or paid cost')


def build_pc_golden_voice(state, *, incidental=False):
    if type(incidental) is not bool:
        raise TypeError('Golden Voice cost phase requires its exact boolean')
    cost = GoldenVoiceCost.INCIDENTAL if incidental else GoldenVoiceCost.IMPROVISE
    opportunity = selected_pc_golden_voice(state, cost=cost)
    if opportunity is None:
        return None
    before = state.round_state
    turn = before.active_turn
    actor = turn.actor_id
    voice = _voice_owner(state, actor)
    identifier = state.source.id + ':golden-voice:' + actor + ':' + opportunity.id
    receipt = None
    after = before
    if not incidental:
        if len(turn.action_slots) != 1 or turn.action_slots[0].closed:
            raise ValueError('paid Golden Voice needs its actual unused standard Improvise slot')
        slot = turn.action_slots[0]
        receipt = ActionExecutionReceipt(identifier, GOLDEN_VOICE_RULE_ID, identifier, identifier,
            actor, before.round_number, slot.index, golden_voice_declaration(opportunity))
        after = replace(before, active_turn=replace(turn, action_slots=(replace(slot, execution=receipt),)))
    return PcGoldenVoiceProof(identifier, actor, voice, opportunity,
        use_golden_voice(voice, opportunity), before, after, receipt)


def project_pc_golden_voice(state, proof):
    if type(proof) is not PcGoldenVoiceProof:
        raise TypeError('Golden Voice projection requires its exact concrete proof')
    replace(proof)
    expected = build_pc_golden_voice(state,
        incidental=proof.opportunity.cost is GoldenVoiceCost.INCIDENTAL)
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if expected is None or proof != expected:
        raise ValueError('Golden Voice changed its actual source, opportunity, body, cost or once-only use')
    validate_pc_melee_source_types(proof, expected)
    return dict(round_state=expected.round_state)

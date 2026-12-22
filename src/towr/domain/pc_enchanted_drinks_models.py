"""Finite Tankard contents and borrowed breath, GM1.1 VI88."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.enchanted_item_models import (
    EnchantedItems, TankardEvent, TankardEventKind, WhisperBreath, WhisperBreathKind, WhisperUse,
)
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverActionExecutionResult
from towr.domain.turn_models import CombatActionKind
from towr.domain.weapon_inventory_models import WeaponGrip


def actor_enchanted_items(state, actor):
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids, pc_npc_creature_source
    if actor in state.source.pc_activation_order:
        return state.source.participant(actor).enchanted_items
    if actor in state.source.npc_activation_order:
        return getattr(state.source.npc(actor).definition.generated_components, 'enchanted_items', EnchantedItems())
    if getattr(state,'reinforcements',()) and actor in pc_npc_actor_ids(state):
        return getattr(pc_npc_creature_source(state, actor), 'enchanted_items', EnchantedItems())
    return EnchantedItems()


@dataclass(frozen=True, slots=True)
class TankardLiquid:
    id: str
    potable: bool

    @property
    def is_ale(self):
        return self.potable


@dataclass(frozen=True, slots=True)
class PcWhisperRecoverProof:
    use: WhisperUse
    actor_id: str
    body_id: str
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    hand: WeaponGrip
    before: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState

    @property
    def id(self):
        return self.request.id

    @property
    def applied_rule_ids(self):
        return (*self.result.applied_rule_ids,'RULE-MAGIC-ITEM-007:drowned-mans-whisper')


@dataclass(frozen=True, slots=True)
class PcEnchantedDrinkProof:
    id: str
    actor_id: str
    body_id: str
    event: TankardEvent | WhisperBreath | None
    before: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState
    liquid_before: TankardLiquid | None = None
    liquid_after: TankardLiquid | None = None
    speech: str | None = None
    hand: WeaponGrip | None = None

    @property
    def applied_rule_ids(self):
        return ('RULE-MAGIC-ITEM-007:clanners-tankard' if type(self.event) is TankardEvent
            else 'RULE-MAGIC-ITEM-007:drowned-mans-whisper',)

    @property
    def drunk_as_ale(self):
        return (type(self.event) is TankardEvent and self.event.kind is TankardEventKind.DRINK
            and self.liquid_before is not None and self.liquid_before.is_ale)


def _events(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    for row in state.history:
        proof = pc_melee_proof_event(row)
        if type(proof) in (PcWhisperRecoverProof, PcEnchantedDrinkProof):
            yield proof


def _breath_status(state, actor, *, body=None):
    """The actual physical body inherits effects present before Bilocation."""
    if not actor_enchanted_items(state, actor).whisper_uses:
        return None
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    status = None
    for _, proof in bilocation_body_history(state, actor, body=body):
        if type(proof) is PcWhisperRecoverProof and proof.actor_id == actor:
            status = 'held'
        elif type(proof) is PcEnchantedDrinkProof and proof.actor_id == actor:
            if proof.speech is not None or (type(proof.event) is WhisperBreath
                    and proof.event.kind is WhisperBreathKind.EXHALE):
                status = 'exhaled'
            elif type(proof.event) is WhisperBreath and proof.event.kind is WhisperBreathKind.BREATHE:
                status = None
    return status


def whisper_holds_breath(state, actor):
    return _breath_status(state, actor) == 'held'


def whisper_conditions(state, actor, *, body=None):
    return (frozenset((Condition.DRAINED,)) if _breath_status(state, actor, body=body) is not None
        else frozenset())


def _body_bound(state, actor, row):
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    return declared_bilocation_placement(state, actor, row.body) == actor


def _quiet_turn(state):
    return (state.round_state.active_turn is not None and not state.pending and state.pending_wound is None
        and state.magic_pending is None and state.casting_window is None
        and state.ongoing_dispel_window is None and not state.interceptions)


def _available_item_hand(state, actor):
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    if not _available_body(state, actor) or pit_burial(state, actor) is not None:
        return None
    hands = pc_actor_usable_hands(state, actor)
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_potion_models import pc_potion_hand
        hand = pc_potion_hand(state.participant(actor))
        if hand is not None and WeaponGrip(hand.value) in hands:
            return WeaponGrip(hand.value)
    return next(iter(hands), None)


def selected_whisper_use(state):
    if not _quiet_turn(state):
        return None
    turn = state.round_state.active_turn
    actor = turn.actor_id
    items = actor_enchanted_items(state, actor)
    if not items.whisper_uses:
        return None
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration.kind is not CombatActionKind.RECOVER):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import pc_broken_must_leave_zone, pc_broken_turn_blocked
    from towr.domain.pc_justice_models import pc_justice_empty_turn
    if (pc_justice_empty_turn(state) or pc_actor_injury(state, actor).conditions.has(Condition.BROKEN)
            and (pc_broken_must_leave_zone(state, actor) or pc_broken_turn_blocked(state))):
        return None
    used = {proof.use.id for proof in _events(state) if type(proof) is PcWhisperRecoverProof
        and proof.actor_id == actor}
    selection = next((row for row in items.whisper_uses if row.round_number == state.round_state.round_number
        and row.id not in used and _body_bound(state, actor, row)), None)
    if selection is None or whisper_holds_breath(state, actor) or _available_item_hand(state, actor) is None:
        return None
    return selection


def build_whisper_recover(state):
    from towr.domain.pc_actor_models import pc_actor_character_body, pc_actor_injury
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover, pc_recover_removable
    from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_heavy_wound_models import add_critical, restriction_sources
    from towr.domain.injury_models import WoundRestriction
    from towr.domain.pc_magic_actor_models import actor_magic_capable, actor_magic_state
    from towr.domain.magic_models import WizardMagicState
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.recover_models import (
        RecoverConditionTarget, RecoverMode, RecoverObjectInteractionFollowUp, RecoverStandardChoice,
    )
    use = selected_whisper_use(state)
    turn = state.round_state.active_turn
    if use is None or not turn.action_slots:
        raise ValueError('Whisper requires its actual finite bottle and reserved Recover')
    actor = turn.actor_id
    before = pc_actor_injury(state, actor)
    conditions = before.conditions

    def target(condition):
        if not conditions.has(condition):
            return None
        if type(before) is CharacterInjuryState and not pc_recover_removable(
                pc_actor_character_body(state, actor), condition, state=state):
            return None
        return RecoverConditionTarget(actor, conditions, None)

    magic = actor_magic_state(state, actor) if actor_magic_capable(state, actor) else WizardMagicState()
    identifier = pc_melee_action_id(state, actor) + ':drowned-whisper'
    choice = RecoverStandardChoice(magic, staggered_target=target(Condition.STAGGERED),
        prone_target=dwellers_prone_target(state, target(Condition.PRONE)),
        object_interaction=RecoverObjectInteractionFollowUp(identifier + ':inhale', actor, use.id, True))
    occupied, valour = recover_enemy_zone_source(state, actor, conditions, pc_has_close_enemy(state, actor))
    request = RecoverActionExecutionRequest(identifier, state.round_state, actor, conditions, occupied, 1,
        RecoverMode.STANDARD, choice, valour=valour)
    result = expected_pc_standard_recover(request)
    hand = _available_item_hand(state, actor)
    recovered = battlefield_recovered_injury(before, result)
    hand_price = pc_injury_after_hand_use(state, actor, CombatActionKind.RECOVER, (hand,))
    if type(before) is CharacterInjuryState:
        effects = tuple(effect for effect in hand_price.active_wound_effects if effect not in before.active_wound_effects)
        if effects:
            recovered = replace(recovered, active_wound_effects=(*recovered.active_wound_effects, *effects),
                conditions=recovered.conditions.with_condition(Condition.CRITICALLY_INJURED))
        if choice.prone_target is not None:
            recovered = add_critical(recovered, restriction_sources(before, WoundRestriction.REMOVING_PRONE_CAUSES_CRITICAL))
    injury = replace(recovered, conditions=recovered.conditions.with_condition(Condition.DRAINED))
    return PcWhisperRecoverProof(use, actor, portal_physical_body_id(state, actor), request, result, hand, before, injury)


def _tankard_contents(state, actor):
    return next((proof.liquid_after for proof in reversed(tuple(_events(state)))
        if type(proof) is PcEnchantedDrinkProof and proof.actor_id == actor and type(proof.event) is TankardEvent), None)


def _normal_breath_injury(state, actor, proof):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions, pc_ailment_independent_conditions
    from towr.domain.pc_condition_recover_models import _profile_wound_retains_drained
    view = MorrPhysicalView(state, {'history': (*state.history, proof)})
    before = proof.before
    retained = pc_ailment_conditions(view,actor) | pc_ailment_independent_conditions(view,actor)
    if (Condition.DRAINED in retained or type(before) is ProfileInjuryState
            and _profile_wound_retains_drained(state,actor,before)):
        return before
    return replace(before, conditions=before.conditions.without_condition(Condition.DRAINED))


def expected_enchanted_drink(state):
    if not _quiet_turn(state):
        return None
    turn = state.round_state.active_turn
    actor = turn.actor_id
    items = actor_enchanted_items(state, actor)
    if not items.events:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    from towr.domain.pc_golden_voice_models import _available_body
    if not _available_body(state, actor):
        return None
    used = {proof.event.id for proof in _events(state) if type(proof) is PcEnchantedDrinkProof
        and proof.actor_id == actor and proof.event is not None}
    before = pc_actor_injury(state, actor)
    body_id = portal_physical_body_id(state, actor)
    breath = _breath_status(state, actor)
    for event in items.whisper_breaths:
        if (event.round_number != state.round_state.round_number or event.id in used
                or not _body_bound(state,actor,event)):
            continue
        if (event.kind is WhisperBreathKind.EXHALE and breath == 'held'
                or event.kind is WhisperBreathKind.BREATHE and breath == 'exhaled'):
            proof = PcEnchantedDrinkProof(state.source.id + ':' + actor + ':' + event.id,actor,body_id,event,before,before)
            return replace(proof,injury=_normal_breath_injury(state,actor,proof)) if event.kind is WhisperBreathKind.BREATHE else proof
    if turn.action_slots or not items.tankard_events or _available_item_hand(state,actor) is None:
        return None
    if state.battlefield is not None and actor in state.battlefield.spatial.free_move_used_entity_ids:
        return None
    liquid = _tankard_contents(state,actor)
    for event in items.tankard_events:
        if (event.round_number != state.round_state.round_number or event.id in used
                or not _body_bound(state,actor,event)):
            continue
        if event.kind is TankardEventKind.FILL:
            if liquid is not None:
                return None
            after = TankardLiquid(event.liquid_id,event.potable)
        else:
            if liquid is None:
                return None
            after = None
        from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
        hand = _available_item_hand(state,actor)
        injury = pc_injury_after_hand_use(state,actor,None,(hand,))
        return PcEnchantedDrinkProof(state.source.id + ':' + actor + ':' + event.id,actor,body_id,event,before,injury,liquid,after,hand=hand)
    return None


def tankard_exposure_allowed(state, fact):
    """A linked alcohol exposure exists only after the actual transformed drink."""
    from towr.domain.iron_gut_models import IngestionKind
    items = actor_enchanted_items(state, fact.anchor_actor_id)
    linked = next((event for event in items.tankard_events if event.alcohol_exposure_id == fact.id), None)
    if linked is None:
        return True
    if (fact.kind is not IngestionKind.ALCOHOL or fact.target_id != fact.anchor_actor_id
            or fact.round_number != linked.round_number):
        raise ValueError('Tankard alcohol exposure requires its actual drinking actor and round')
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    body_id = portal_physical_body_id(state,fact.anchor_actor_id)
    return any(type(proof) is PcEnchantedDrinkProof and proof.actor_id == fact.anchor_actor_id
        and proof.body_id == body_id and proof.event == linked and proof.drunk_as_ale for proof in _events(state))


def _speech_proof(state, actor, speech):
    if not whisper_holds_breath(state, actor):
        return None
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state,actor):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    injury = pc_actor_injury(state,actor)
    body_id = portal_physical_body_id(state,actor)
    identifier = state.source.id + f':r{state.round_state.round_number}:{body_id}:whisper:{speech}'
    return PcEnchantedDrinkProof(identifier,actor,body_id,None,injury,injury,speech=speech)


def expected_whisper_speech_exhale(state, speech):
    if speech in ('battle_howl','battle_howl_echo'):
        from towr.domain.pc_battle_howl_models import expected_battle_howl,expected_battle_howl_echo
        proof=expected_battle_howl(state) if speech=='battle_howl' else expected_battle_howl_echo(state)
        return None if proof is None else _speech_proof(state,proof.actor_id,speech)
    if speech == 'magic_dialogue':
        return expected_whisper_magic_speech_exhale(state)
    if speech == 'hammerhand':
        return expected_whisper_hammerhand_exhale(state)
    if not _quiet_turn(state):
        return None
    turn = state.round_state.active_turn
    actor = turn.actor_id
    if not whisper_holds_breath(state, actor):
        return None
    if speech in ('golden_free','golden_paid'):
        from towr.domain.golden_voice_models import GoldenVoiceCost
        from towr.domain.pc_golden_voice_models import selected_pc_golden_voice
        paid = speech == 'golden_paid'
        selected = ((not paid or bool(turn.action_slots)) and selected_pc_golden_voice(state,
            cost=GoldenVoiceCost.IMPROVISE if paid else GoldenVoiceCost.INCIDENTAL) is not None)
    elif speech in ('spirit_free','spirit_paid'):
        from towr.domain.pc_earth_spirit_models import selected_earth_spirit_order
        paid = speech == 'spirit_paid'
        selected = ((not paid or bool(turn.action_slots)) and selected_earth_spirit_order(state,paid=paid) is not None)
    elif speech == 'skull':
        from towr.domain.pc_screaming_skull_models import selected_skull_order
        selected = selected_skull_order(state) is not None
    elif speech == 'skeleton':
        from towr.domain.pc_raise_dead_models import expected_skeleton_order
        selected = expected_skeleton_order(state) is not None
    elif speech == 'hold_line':
        from towr.domain.pc_hold_line_models import build_pc_hold_line_request
        selected = build_pc_hold_line_request(state) is not None
    elif speech == 'cunning_plan':
        from towr.domain.pc_cunning_plan_models import expected_cunning_plan_signal
        selected = expected_cunning_plan_signal(state) is not None
    elif speech == 'waaagh':
        from towr.domain.pc_waaagh_models import expected_waaagh
        selected = expected_waaagh(state) is not None
    elif speech == 'whistleblower':
        from towr.domain.pc_whistleblower_models import expected_whistleblower_signal
        selected = expected_whistleblower_signal(state) is not None
    elif speech == 'persuade':
        from towr.domain.pc_persuade_models import selected_persuade
        selected = bool(turn.action_slots and selected_persuade(state) is not None)
    elif speech == 'distract':
        from towr.domain.pc_distraction_models import selected_pc_distract
        from towr.domain.distraction_models import VERBAL_DISTRACT_SKILLS
        offer = selected_pc_distract(state)
        selected = bool(turn.action_slots and offer is not None and offer.skill in VERBAL_DISTRACT_SKILLS)
    elif speech in ('investigation_free','investigation_paid'):
        from towr.domain.pc_investigation_models import select_investigation
        from towr.domain.pc_arcane_observation_models import PcArcaneObservation, spoken_bargain_reason
        incidental = speech == 'investigation_free'
        offer = select_investigation(state,incidental=incidental)
        selected = bool((incidental or turn.action_slots) and type(offer) is PcArcaneObservation
            and spoken_bargain_reason(state,offer) is not None)
    elif speech == 'rally':
        from towr.domain.pc_condition_recover_models import build_condition_recover
        from towr.domain.test_models import Skill
        request = build_condition_recover(state)
        selected = request is not None and request.choice.test_skill is Skill.LEADERSHIP
    elif speech == 'apparition':
        from towr.domain.pc_apparition_models import selected_apparition_help
        selected = bool(turn.action_slots and selected_apparition_help(state) is not None)
    else:
        raise ValueError('Whisper exhale requires an actual committed speech source')
    if not selected:
        return None
    return expected_enchanted_drink(state) or _speech_proof(state,actor,speech)


def expected_whisper_hammerhand_exhale(state, commit=None):
    if state.casting_window is None or state.pending or state.pending_wound is not None:
        return None
    actor = state.casting_window.start.actor_id
    if not whisper_holds_breath(state,actor):
        return None
    if commit is None:
        from towr.domain.pc_countercasting_models import build_pc_casting_commit
        commit = build_pc_casting_commit(state)
    from towr.domain.pc_magic_source_models import PcSpellId
    if commit.casting.spell_id is PcSpellId.HAMMERHAND:
        return _speech_proof(state,actor,'hammerhand')
    return None


def expected_whisper_magic_speech_exhale(state):
    """Only a real released spoken effect can compel exhalation out of turn."""
    if state.pending or state.pending_wound is not None or state.magic_pending is None or not state.magic_pending.tasks:
        return None
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    task = state.magic_pending.tasks[0]
    if task.kind is PcMagicTaskKind.SEANCE:
        from towr.domain.pc_seance_models import seance_dialogue
        dialogue = seance_dialogue(state,task)
        actors = (dialogue.source.caster_id,*(question.speaker_id for question in dialogue.questions))
    elif task.kind is PcMagicTaskKind.SPECTRAL_STEED:
        source = next(row for row in state.source.battlefield.spectral_steeds if row.id == task.target_id)
        actors = (source.caster_id,)
    else:
        return None
    return next((proof for actor in actors if (proof := _speech_proof(state,actor,'magic_dialogue')) is not None),None)


def validate_whisper_speech_order(state, proof):
    """A cold proof cannot speak while preserving its prior stolen breath."""
    from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
    from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrderProof
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof
    from towr.domain.pc_raise_dead_models import PcSkeletonOrderProof
    from towr.domain.pc_hold_line_models import PcHoldLineProof
    from towr.domain.pc_distraction_models import PcDistractProof
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_persuade_models import PcPersuadeProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_whistleblower_models import PcWhistleblowerSignalProof
    from towr.domain.pc_battle_howl_models import PcBattleHowlProof,PcBattleHowlEchoProof
    from towr.domain.pc_waaagh_models import PcWaaaghProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanSignalProof
    from towr.domain.pc_investigation_models import PcInvestigationProof
    from towr.domain.pc_apparition_models import PcApparitionReassurance
    from towr.domain.pc_countercasting_models import PcCastingCommitProof
    from towr.domain.pc_magic_source_models import PcSpellId
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    from towr.domain.test_models import Skill
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    if type(proof) is PcGoldenVoiceProof:
        speech = 'golden_free' if proof.receipt is None else 'golden_paid'
    elif type(proof) is PcEarthSpiritOrderProof:
        speech = 'spirit_free' if proof.execution is None else 'spirit_paid'
    elif type(proof) is PcSkullAttackProof:
        speech = 'skull'
    elif type(proof) is PcSkeletonOrderProof:
        speech = 'skeleton'
    elif type(proof) is PcHoldLineProof and proof.result is not None:
        speech = 'hold_line'
    elif type(proof) is PcWhistleblowerSignalProof:
        speech = 'whistleblower'
    elif type(proof) is PcWaaaghProof:
        speech = 'waaagh'
    elif type(proof) is PcCunningPlanSignalProof:
        speech = 'cunning_plan'
    elif type(proof) is PcBattleHowlProof:
        speech = 'battle_howl'
    elif type(proof) is PcBattleHowlEchoProof:
        speech = 'battle_howl_echo'
    elif type(proof) is PcPersuadeProof:
        speech = 'persuade'
    elif type(proof) in (PcDistractProof,PcGroupDistractProof,PcCoolerHeadsActionProof):
        speech = 'distract'
    elif type(proof) is PcInvestigationProof:
        speech = 'investigation_free' if proof.test is None else 'investigation_paid'
    elif type(proof) is PcApparitionReassurance:
        speech = 'apparition'
    elif type(proof) is PcCastingCommitProof and proof.casting.spell_id is PcSpellId.HAMMERHAND:
        speech = 'hammerhand'
    elif type(proof) is PcConditionRecoverProof and proof.request.choice.test_skill is Skill.LEADERSHIP:
        speech = 'rally'
    elif type(proof) is PcMagicEffectProof and proof.task.kind in (PcMagicTaskKind.SEANCE,PcMagicTaskKind.SPECTRAL_STEED):
        speech = 'magic_dialogue'
    else:
        return
    if expected_whisper_speech_exhale(state,speech) is not None:
        raise ValueError('the actual spoken effect requires exhaling the borrowed breath first')

def project_enchanted_drink(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_actor_models import actor_magic_capable, actor_magic_update
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates = {}
    if type(proof) is PcWhisperRecoverProof:
        validate_enchanted_drink_order(state,proof)
        _same(proof,build_whisper_recover(state),'Whisper changed its actual bottle, Recover or injury')
        updates['round_state'] = proof.result.round_state
        updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
        if actor_magic_capable(state,proof.actor_id):
            updates.update(actor_magic_update(state,proof.actor_id,proof.result.resolution.magic_state))
    elif type(proof) is PcEnchantedDrinkProof:
        if proof.speech is not None and expected_enchanted_drink(state) is not None:
            raise ValueError('the actual declared enchanted drink event precedes speech')
        expected = (expected_enchanted_drink(state) if proof.speech is None
            else expected_whisper_speech_exhale(state,proof.speech))
        _same(proof,expected,'Enchanted drink changed its actual contents, body, breath or phase')
    else:
        raise TypeError('enchanted drink projection requires the actual typed proof')
    if proof.before != proof.injury:
        _put_injury(state,updates,proof.actor_id,proof.injury)
    return updates


from towr.domain.pc_gauntlet_models import PcGauntletChallengeProof,PcGauntletPickupProof


@dataclass(frozen=True, slots=True)
class MorrEnchantedDrink:
    source: object
    proof: PcWhisperRecoverProof | PcEnchantedDrinkProof | PcGauntletChallengeProof | PcGauntletPickupProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.proof) not in (PcWhisperRecoverProof,PcEnchantedDrinkProof,PcGauntletChallengeProof,PcGauntletPickupProof):
            raise TypeError('protected enchanted drink retains its actual before and proof')
        if type(self.proof) in (PcGauntletChallengeProof,PcGauntletPickupProof):
            from towr.domain.pc_gauntlet_models import project_gauntlet
            project_gauntlet(self.source,self.proof)
        else:
            project_enchanted_drink(self.source,self.proof)

    @property
    def target_id(self): return self.proof.actor_id
    @property
    def battle_id(self): return self.source.source.id
    @property
    def source_id(self): return self.proof.id + ':body:' + self.target_id
    @property
    def previous_state(self): return self.proof.before
    @property
    def state(self): return self.proof.injury


def validate_enchanted_drink_order(state, proof):
    """An actual declared drink and borrowed breath precede ordinary continuation."""
    if type(proof) is PcEnchantedDrinkProof:
        return
    if expected_enchanted_drink(state) is not None:
        raise ValueError('the actual enchanted drink event precedes ordinary action or clock continuation')
    from towr.domain.pc_melee_result_models import pc_proof_executes_action
    if (type(proof) is not PcWhisperRecoverProof and pc_proof_executes_action(proof)
            and selected_whisper_use(state) is not None):
        raise ValueError('the actual chosen Whisper bottle requires its complete Recover receipt')

"""Actual ordinary Scrutinise actions, source windows and paid final Tests."""
from dataclasses import dataclass, replace
from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState, injury_wound_count
from towr.domain.pc_social_expectation_models import PcSocialStanding
from towr.domain.scrutiny_models import (
    SCRUTINY_RULE_ID, ScrutinyOpportunity, ScrutinyRequest, ScrutinyResult, ScrutinySource,
    validate_scrutiny_source,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import (
    OpposedSide, Skill, TestQuality, TestRequest, TieBreak,
)
from towr.domain.turn_models import (
    ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind,
    CombatRoundState, ImproviseKind,
)


def _owner(state, actor):
    from towr.domain.talent_actor_models import pc_talent_owner_facts, generated_talent_owner_facts
    if actor in state.source.pc_activation_order:
        owner = state.source.participant(actor)
        return owner, pc_talent_owner_facts(owner)
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    snapshot = pc_actor_npc_snapshot(state, actor)
    owner = snapshot.definition.generated_components
    if owner is not None:
        return owner, generated_talent_owner_facts(owner)
    return snapshot.definition, snapshot.definition.talent_facts


def _source(state, actor):
    owner, facts = _owner(state, actor)
    source = getattr(owner, 'scrutiny', None)
    validate_scrutiny_source(owner.talents, facts, source)
    return owner, source


def scrutiny_declaration(opportunity):
    return CombatActionDeclaration(CombatActionKind.IMPROVISE,
        improvise_kind=ImproviseKind.SKILL,
        improvise_approach_id=SCRUTINY_RULE_ID+':'+opportunity.id)


def selected_pc_scrutiny(state, actor=None):
    turn = state.round_state.active_turn
    if turn is None or actor is not None and actor != turn.actor_id:
        return None
    return attainable_scrutiny(state,turn.actor_id,turn=turn)


def attainable_scrutiny(state, actor, *, turn=None):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected, pc_broken_turn_blocked
    from towr.domain.pc_golden_voice_models import _available_body
    if (turn is not None and (pc_broken_turn_blocked(state) or pc_broken_run_selected(state))
            or not _available_body(state, actor)):
        return None
    _, source = _source(state, actor)
    if source is None:
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    available = set(pc_active_actor_ids(state))
    used = {row.request.opportunity.id for entry in state.history
        if type(row := pc_melee_proof_event(entry)) is PcScrutinyProof and row.actor_id == actor}
    for raw in source.opportunities:
        if raw.id in used or not raw.closely_inspect_confirmed or raw.round_number != state.round_state.round_number:
            continue
        if turn is not None and turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
                or turn.action_slots[0].declaration != scrutiny_declaration(raw)):
            continue
        from towr.domain.pc_miracle_patient_models import miracle_patient_ids
        for target in miracle_patient_ids(state, actor, raw):
            if target not in available or target == actor:
                continue
            opportunity = replace(raw, target_id=target, target_source=None)
            injury = pc_actor_injury(state, target)
            if opportunity.target_wounds is not None and injury_wound_count(injury) != opportunity.target_wounds:
                continue
            if (opportunity.target_condition_snapshot is not None
                    and injury.conditions.conditions != frozenset(opportunity.target_condition_snapshot)):
                continue
            actor_conditions = pc_actor_injury(state, actor).conditions
            if opportunity.hearing_required and (actor_conditions.has(Condition.DEAFENED)
                    or injury.conditions.has(Condition.DEAFENED)):
                continue
            if opportunity.sight_required:
                from towr.domain.pc_scene_feature_models import scene_attack_visibility
                if actor_conditions.has(Condition.BLINDED) or not scene_attack_visibility(
                        state, actor, target, opportunity.skill).visible:
                    continue
            return opportunity
    return None


def _social_test(state, actor, identifier, skill, focus, *, sight_required=True, ignore_drained=False,
                 honour=True, assisted=False, detects_magic=False, profile_override=None):
    from towr.domain.pc_actor_models import pc_actor_injury
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import _pc_test
        test = _pc_test(state, actor, identifier, skill, weapon_use=None, focus_actor_id=focus,
            ignore_drained=ignore_drained, honour=honour, skill_help=assisted,profile_override=profile_override)
    else:
        from towr.domain.pc_actor_models import pc_companion,pc_actor_npc_snapshot
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        from towr.domain.pc_mount_companion_sources import MountCompanionProfile
        from towr.domain.faith_summon_models import WhiteWolfProfile
        companion=pc_companion(state,actor)
        from towr.domain.pc_summon_registry_models import pc_summon
        summoned=pc_summon(state,actor)
        if companion is not None:
            from towr.domain.pc_companion_effect_models import companion_profile
            description=companion_profile(state,actor)
        elif summoned is not None:
            description=summoned.source.profile
        else:
            description=pc_npc_creature_source(state,actor)
        from towr.domain.distraction_models import DISTRACT_SKILLS
        if profile_override is not None:
            profile=profile_override
        elif skill in (*DISTRACT_SKILLS,Skill.WILLPOWER,Skill.RECALL,Skill.ENDURANCE):
            from towr.domain.pc_distraction_models import distract_skill_profile
            definition = pc_actor_npc_snapshot(state,actor).definition if description is None else None
            profile = distract_skill_profile(description,skill,definition=definition)
        elif type(description) in (FullCreatureSource,MountCompanionProfile,WhiteWolfProfile):
            from towr.domain.test_models import TestProfile
            profile = TestProfile(description.characteristic_for_skill(skill),description.skill_rating(skill))
        elif skill is Skill.STEALTH:
            from towr.domain.pc_perception_models import declared_perception_stealth_profile
            profile=declared_perception_stealth_profile(description if description is not None
                else pc_actor_npc_snapshot(state,actor).definition)
        elif skill is Skill.AWARENESS and description is None:
            from towr.domain.pc_book_npc_test_sources import book_skulking_profile
            profile=book_skulking_profile(pc_actor_npc_snapshot(state,actor).definition,skill)
        else:
            profile = description.awareness_profile
        from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
        from towr.domain.pc_armour_models import actor_armour_test_modifiers
        from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
        from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
        from towr.domain.pc_oath_models import honour_quality_modifiers, filter_honour_test
        from towr.domain.test_models import QualityModifier
        dice, qualities = pc_ongoing_test_modifiers(state, actor, skill)
        body_dice, body_quality = ((),()) if companion is not None else npc_champion_test_modifiers(state, actor, skill)
        dice = (*dice, *body_dice, *actor_armour_test_modifiers(state, actor, skill),
            *pc_npc_distraction_test_modifiers(state, actor, focus))
        qualities = (*qualities, *body_quality, *(honour_quality_modifiers(state, actor) if honour else ()))
        conditions = pc_actor_injury(state, actor).conditions
        if (sight_required and conditions.has(Condition.BLINDED) and skill is not Skill.WILLPOWER
                and not any(row.rule_id=='RULE-HEALTH-008:blinded' for row in qualities)):
            qualities = (*qualities, QualityModifier('RULE-HEALTH-008:blinded', TestQuality.GRIM))
        drained = conditions.has(Condition.DRAINED) and not ignore_drained
        if drained:
            dice = tuple(row for row in dice if row.amount <= 0)
            qualities = tuple(row for row in qualities if row.quality is not TestQuality.GLORIOUS)
        from towr.domain.pc_npc_potion_models import npc_enhanced_profile
        test = TestRequest(identifier, npc_enhanced_profile(state,actor,skill,profile), dice, qualities)
        from towr.domain.pc_gauntlet_models import gauntlet_interference_test
        test=gauntlet_interference_test(state,actor,() if focus is None else (focus,),test)
        if assisted:
            from towr.domain.pc_help_models import apply_skill_help
            test = apply_skill_help(state,actor,skill,test,drained=drained)
        test = filter_honour_test(test)
        from towr.domain.pc_illusion_spell_models import illusion_skill_test
        test = illusion_skill_test(state,actor,skill,test)
    if not sight_required:
        test = replace(test, quality_modifiers=tuple(row for row in test.quality_modifiers
            if row.rule_id != 'RULE-HEALTH-008:blinded'))
    if detects_magic or skill is Skill.AWARENESS and sight_required:
        from towr.domain.miscast_effect_models import MiscastArcaneSightTestContext as ArcaneSightContext
        from towr.domain.pc_arcane_sight_models import pc_arcane_sight_test
        from towr.domain.pc_medical_models import effective_medical_injury

        context = (ArcaneSightContext.DETECT_MAGICAL_PHENOMENA if detects_magic
            else ArcaneSightContext.AFFECTED_NORMAL_AWARENESS)
        drained = effective_medical_injury(state,actor).conditions.has(Condition.DRAINED)
        test = pc_arcane_sight_test(state,actor,test,context,drained=drained)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,test)


def _scrutiny_tie_break(state, actor, target, *, initiator_skill=None, opponent_skill=None):
    from towr.domain.pc_musician_effect_models import active_music_sources
    from towr.domain.talent_tie_models import compose_talent_tie_break
    preferences = []
    for source in active_music_sources(state):
        for participant, winner in ((actor, OpposedSide.INITIATOR), (target, OpposedSide.OPPONENT)):
            if participant in source.beneficiary_ids:
                preferences.append(TieBreak('RULE-TALENT-002:battlefield-musician:'
                    +source.source_request.id+':'+participant, winner))
    if opponent_skill is not None:
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.domain.short_size_models import short_size_tie_preferences
        from towr.domain.talent_actor_models import actor_acquired_talents
        preferences.extend(short_size_tie_preferences(actor_acquired_talents(state, actor), initiator_skill,
            actor_acquired_talents(state, target), opponent_skill,
            enemy_action=pc_actor_side(state, actor) is not pc_actor_side(state, target)))
    return compose_talent_tie_break(TieBreak('RULE-TEST-002:initiator', OpposedSide.INITIATOR),
        tuple(preferences))


def prepare_pc_scrutiny(state):
    opportunity = selected_pc_scrutiny(state)
    if opportunity is None:
        return None
    actor = state.round_state.active_turn.actor_id
    owner, _ = _source(state, actor)
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_scrutiny_help_models import scrutiny_test_id
    identifier = pc_melee_action_id(state, actor)+':scrutinise:'+opportunity.id
    target_conditions = pc_actor_injury(state, opportunity.target_id).conditions
    actor_test = _social_test(state, actor, scrutiny_test_id(state,actor,opportunity), opportunity.skill,
        opportunity.target_id, sight_required=opportunity.sight_required, assisted=True)
    from towr.domain.pc_social_expectation_models import pc_social_standing, social_expectation_test
    actor_test = social_expectation_test(actor_test,
        pc_social_standing(state,actor,opportunity.target_id,opportunity.id,opportunity.skill))
    from towr.domain.pc_social_illusion_models import modify_social_illusion_test
    actor_test = modify_social_illusion_test(state,actor,opportunity.target_id,opportunity.id,opportunity.skill,actor_test)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    actor_test = prepare_luckstone_test(state,actor,actor_test)
    from towr.domain.pc_distraction_talent_models import select_snake_charmer_test
    ordinary = (_social_test(state,opportunity.target_id,identifier+':opposition',Skill.WILLPOWER,
        actor,sight_required=False) if opportunity.opposed and not target_conditions.has(Condition.DEFENCELESS) else None)
    snake, opposition = select_snake_charmer_test(state,actor,opportunity.target_id,ordinary)
    talent = next((row for row in owner.talents if row.id is TalentId.INTENSE_SCRUTINY), None)
    return ScrutinyRequest(identifier, actor, talent, opportunity, actor_test, opposition,
        target_conditions=target_conditions,snake_charmer=snake,
        tie_break=_scrutiny_tie_break(state,actor,opportunity.target_id,
            initiator_skill=opportunity.skill if snake is not None else None,
            opponent_skill=snake.opportunity.skill if snake is not None else None))


@dataclass(frozen=True, slots=True)
class PcScrutinyProof:
    request: ScrutinyRequest
    result: ScrutinyResult
    previous_round: CombatRoundState
    round_state: CombatRoundState
    receipt: ActionExecutionReceipt
    source: ScrutinySource
    decline: object | None = None
    glorious: object | None = None
    opposition_decline: object | None = None
    opposition_glorious: object | None = None
    social_standing: PcSocialStanding | None = None
    apparent_foe_reference_id: str | None = None

    @property
    def id(self):
        return self.request.id

    @property
    def actor_id(self):
        return self.request.actor_id

    def __post_init__(self):
        for value, kind in ((self.request, ScrutinyRequest), (self.result, ScrutinyResult),
                (self.previous_round, CombatRoundState), (self.round_state, CombatRoundState),
                (self.receipt, ActionExecutionReceipt), (self.source, ScrutinySource)):
            if type(value) is not kind or replace(value) != value:
                raise TypeError('Scrutinise proof retains its exact canonical source, result and paid clock')


def scrutiny_closed_clock(state, request):
    before = state.round_state
    turn = before.active_turn
    if (turn is None or turn.actor_id != request.actor_id or len(turn.action_slots) != 1
            or turn.action_slots[0].closed or turn.action_slots[0].declaration != scrutiny_declaration(request.opportunity)):
        raise ValueError('Scrutinise needs its actual unused standard Improvise slot')
    slot = turn.action_slots[0]
    receipt = ActionExecutionReceipt(request.id+':execute', SCRUTINY_RULE_ID, request.id, request.id,
        request.actor_id, before.round_number, slot.index, slot.declaration)
    after = replace(before, active_turn=replace(turn, action_slots=(replace(slot, execution=receipt),)))
    return before, after, receipt


def scrutiny_test_participants(proof):
    comparison = proof.result.comparison
    return ((proof.actor_id, comparison.source_request.actor_test, comparison.actor_test),
        *((() if comparison.source_request.opposition_test is None else
            ((proof.request.opportunity.target_id, comparison.source_request.opposition_test,
                comparison.opposition_test),))))


def scrutiny_apparent_foe(state,result):
    request = result.source_request
    if not result.comparison.won or not request.opportunity.sight_required:
        return None
    from towr.domain.pc_feared_foe_models import observed_feared_foe
    return observed_feared_foe(state,request.actor_id,request.opportunity.target_id)


def project_pc_scrutiny(state, proof):
    from towr.domain.pc_melee_result_models import _test_result, validate_pc_melee_source_types
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.rules.scrutiny_resolution import resolve_scrutiny
    if type(proof) is not PcScrutinyProof:
        raise TypeError('Scrutinise projection requires its actual source-bound proof')
    from towr.domain.pc_hatred_models import require_settled_hatred
    require_settled_hatred(state)
    replace(proof)
    expected = prepare_pc_scrutiny(state)
    if expected is None or proof.request != expected or proof.source != _source(state, proof.actor_id)[1]:
        raise ValueError('Scrutinise changed its actual source, opportunity, target, profiles, body window or once use')
    validate_pc_melee_source_types(proof.request, expected)
    if proof.apparent_foe_reference_id != scrutiny_apparent_foe(state,proof.result):
        raise ValueError('Scrutinise changed its actual perceived appearance')
    from towr.domain.pc_social_expectation_models import pc_social_standing
    opportunity = expected.opportunity
    standing = pc_social_standing(state,expected.actor_id,opportunity.target_id,opportunity.id,opportunity.skill)
    if proof.social_standing != standing:
        raise ValueError('Scrutinise changed its actual social standing')
    validate_pc_melee_source_types(proof.social_standing,standing)
    comparison = proof.result.comparison
    party = {row.actor_id: row for row in state.party}
    updates = {}
    for actor, skill, request, test, decline, glorious, action in (
        (expected.actor_id, expected.opportunity.skill, expected.actor_test, comparison.actor_test,
            proof.decline, proof.glorious, CombatActionKind.IMPROVISE),
        (expected.opportunity.target_id, expected.opposition_skill, expected.opposition_test, comparison.opposition_test,
            proof.opposition_decline, proof.opposition_glorious, None)):
        if request is None:
            if test is not None or decline is not None or glorious is not None:
                raise ValueError('Scrutinise cannot invent target opposition or target Fate')
            continue
        if actor in state.source.pc_activation_order:
            effective, fate = validate_pc_test_fate(state, actor, skill, request, test, decline, glorious)
        else:
            if decline is not None or glorious is not None:
                raise ValueError('NPC Scrutinise cannot own player Fate')
            _test_result(request, test)
            effective = request
        from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
        injury = (pc_injury_after_hand_use(state, actor, action, ()) if action is not None
            else pc_actor_injury(state, actor))
        if type(injury) is CharacterInjuryState:
            if actor in party:
                from towr.domain.pc_melee_result_models import pc_after_test
                injury = pc_after_test(state, actor, injury)
            else:
                from towr.domain.pc_npc_champion_models import npc_champion_after_test
                injury = npc_champion_after_test(state, actor, injury)
        if actor in party:
            party[actor] = replace(party[actor], injury=injury, fate=fate)
        else:
            from towr.domain.pc_npc_champion_models import _UpdatedView
            changed = pc_actor_npc_update(_UpdatedView(state, updates), actor, injury=injury)
            updates.update(changed)
        expected = replace(expected, **{'actor_test' if actor == expected.actor_id else 'opposition_test': effective})
    result = resolve_scrutiny(expected, comparison.actor_test, comparison.opposition_test)
    before, after, receipt = scrutiny_closed_clock(state, expected)
    if (proof.result != result or proof.previous_round != before
            or proof.round_state != after or proof.receipt != receipt):
        raise ValueError('Scrutinise changed its actual final questions, disclosure, price or clock')
    validate_pc_melee_source_types(proof.result, result)
    updates.update(party=tuple(party[row.actor_id] for row in state.party), round_state=after)
    return updates


def project_scrutiny_mortality(state, proof, updates, ledger):
    """Use existing exact Test/body-use receipts for the protected patient."""
    if type(proof) is not PcScrutinyProof or type(ledger.state) is not CharacterInjuryState:
        return ledger
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_test_models import MorrTestConsumption
    from towr.domain.faith_morr_body_use_models import MorrBodyUse, MorrBodyUseKind
    from towr.domain.injury_models import WoundRestriction, WoundRestrictionEffect
    for actor, request, result in scrutiny_test_participants(proof):
        if actor == ledger.target_id and any(type(effect) is WoundRestrictionEffect
                and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in ledger.state.active_wound_effects):
            ledger = append_morr_mortality(ledger, MorrTestConsumption(actor, ledger.state, request, result))
    if proof.actor_id == ledger.target_id:
        from towr.domain.pc_morr_body_models import morr_character_body
        body = morr_character_body(state, ledger.target_id)
        ledger = append_morr_mortality(ledger, MorrBodyUse(proof.id+':body-use', ledger.target_id,
            ledger.state, MorrBodyUseKind.IMPROVISE, (), body.body_facts))
    return ledger

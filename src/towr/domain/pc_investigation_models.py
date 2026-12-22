"""Finite GM facts for actual Clues, Insights and applicable Lore dice."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_favour_models import FaithFavourTestPurpose
from towr.domain.pc_arcane_observation_models import (
    ArcaneObservationKind, PcArcaneObservation, arcane_observation_skill, instinctive_spite_observation,
    spoken_bargain_reason,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier, QualityModifier, QualityModifierSource, Skill, TestQuality, TestRequest, TestResult
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline

INVESTIGATION_RULE_ID = 'RULE-INVESTIGATION-001'
LORE_DICE_RULE_ID = 'RULE-LORE-001:bonus-dice'
POLYMATH_RULE_ID = 'RULE-TALENT-002:polymath'
THIRST_RULE_ID = 'RULE-TALENT-002:thirst-for-knowledge'
INVESTIGATION_SKILLS = (Skill.AWARENESS,Skill.RECALL,Skill.CHARM,Skill.LEADERSHIP,
    Skill.DEXTERITY,Skill.BRAWN,Skill.ATHLETICS,Skill.STEALTH,Skill.ENDURANCE,Skill.WILLPOWER)


class InvestigationKind(str, Enum):
    CLUE = 'clue'
    INSIGHT = 'insight'
    LORE_TEST = 'lore_test'
    GAMBLING = 'gambling'


@dataclass(frozen=True, slots=True)
class PcInvestigationOpportunity:
    id: str
    actor_id: str
    round_number: int
    kind: InvestigationKind
    zone: int
    skill: Skill | None = None
    applicable_lore_ids: tuple[str, ...] = ()
    exchange_lore_dice: bool = False
    sight_required: bool = False
    gm_confirmation_id: str | None = None
    obstacle_confirmation_id: str | None = None
    wilderness_purpose: FaithFavourTestPurpose | None = None

    def __post_init__(self):
        if type(self.applicable_lore_ids) is not tuple:
            raise TypeError('applicable Lores require an immutable ordered source')
        if any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id,*self.applicable_lore_ids)):
            raise TypeError('investigation requires actual opportunity, actor and Lore IDs')
        if len(set(self.applicable_lore_ids)) != len(self.applicable_lore_ids):
            raise ValueError('one bonus die per applicable Lore')
        if type(self.round_number) is not int or self.round_number < 1 or type(self.zone) is not int:
            raise ValueError('investigation requires a real round and ground Zone')
        if type(self.kind) is not InvestigationKind or any(type(value) is not bool for value in
                (self.exchange_lore_dice,self.sight_required)):
            raise TypeError('investigation requires typed facts')
        if self.skill is not None and (type(self.skill) is not Skill or self.skill not in INVESTIGATION_SKILLS):
            raise ValueError('investigation requires a supported non-attack Skill')
        if self.obstacle_confirmation_id is not None and (self.skill is not Skill.BRAWN
                or type(self.obstacle_confirmation_id) is not str or not self.obstacle_confirmation_id.strip()
                or self.kind is InvestigationKind.GAMBLING):
            raise ValueError('inanimate obstacle requires its actual GM-confirmed Brawn check')
        if self.kind is InvestigationKind.CLUE and self.skill is not None:
            raise ValueError('a Clue cannot require a Test')
        if self.skill is None and (self.applicable_lore_ids or self.exchange_lore_dice):
            raise ValueError('only a real Test can use or exchange Lore dice')
        if self.kind is InvestigationKind.LORE_TEST and self.skill is None:
            raise ValueError('a Lore Test requires its actual Skill')
        if self.wilderness_purpose is not None:
            from towr.domain.pc_taal_priest_models import WILDERNESS_PURPOSES
            if (type(self.wilderness_purpose) is not FaithFavourTestPurpose or self.wilderness_purpose not in WILDERNESS_PURPOSES
                    or self.skill is None or self.kind is InvestigationKind.GAMBLING
                    or self.wilderness_purpose is FaithFavourTestPurpose.WILDERNESS_STEALTH and self.skill is not Skill.STEALTH
                    or type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip()):
                raise ValueError('wilderness purpose requires an actual confirmed qualifying Skill Test')
        elif self.kind is InvestigationKind.GAMBLING:
            if (self.skill is None or type(self.gm_confirmation_id) is not str
                    or not self.gm_confirmation_id.strip()):
                raise ValueError('gambling requires a GM-confirmed game of chance and its actual Skill')
        elif self.gm_confirmation_id is not None:
            raise ValueError('only gambling or a wilderness Test uses the GM confirmation')


def validate_investigation_scene(rows, last_zone):
    if type(rows) is not tuple or any(type(row) is not PcInvestigationOpportunity for row in rows):
        raise TypeError('investigation needs immutable typed GM opportunities')
    for row in rows:
        replace(row)
        if not -3 <= row.zone <= last_zone:
            raise ValueError('investigation must name an actual ground Zone')
    if len({row.id for row in rows}) != len(rows):
        raise ValueError('investigation opportunity IDs must be unique')


def validate_investigation_actors(scene, ids, max_rounds, descriptions):
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.pc_perception_models import declared_perception_stealth_profile
    for row in scene.investigation_opportunities:
        if row.actor_id not in ids or row.round_number > max_rounds:
            raise ValueError('investigation must name an actual initial actor and round')
        if row.wilderness_purpose is not None and not any(zone.index==row.zone and zone.wilderness
                for zone in scene.wilderness_zones):
            raise ValueError('wilderness Test requires its actual confirmed wilderness Zone')
        if row.skill is None or row.actor_id not in descriptions:
            continue
        description = descriptions[row.actor_id]
        if description is None and row.skill in (Skill.AWARENESS,Skill.ENDURANCE):
            raise ValueError('investigation requires the actual numeric NPC Skill profile')
        if row.skill is Skill.STEALTH:
            declared_perception_stealth_profile(description)
        elif row.skill is Skill.AWARENESS or row.skill is Skill.ENDURANCE:
            getattr(description,row.skill.value+'_profile')
        else:
            distract_skill_profile(description,row.skill)


def investigation_declaration(opportunity):
    return CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.SKILL,
        improvise_approach_id=INVESTIGATION_RULE_ID+':'+opportunity.id)


def select_investigation(state, *, incidental):
    turn = state.round_state.active_turn
    if turn is None:
        return None
    return attainable_investigation(state, turn.actor_id, incidental=incidental, turn=turn)


def attainable_investigation(state, actor, *, incidental, turn=None):
    scene = state.source.battlefield
    if (scene is None or not (scene.investigation_opportunities or scene.arcane_observations or scene.spites)
            or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    if not _available_body(state,actor) or turn is not None and pc_broken_turn_blocked(state):
        return None
    conditions = pc_actor_injury(state,actor).conditions
    if not incidental and conditions.has(Condition.BROKEN):
        return None
    slots = () if turn is None else turn.action_slots
    if incidental and slots:
        return None
    proofs = tuple(proof for entry in state.history
        if type(proof := pc_melee_proof_event(entry)) is PcInvestigationProof)
    used = {proof.opportunity.id for proof in proofs}
    zone = state.battlefield.spatial.placement_for(actor).zone_id
    ordinary = next((row for row in scene.investigation_opportunities if row.actor_id == actor
        and row.round_number == state.round_state.round_number and row.id not in used
        and (row.skill is None) is incidental and zone == f'{state.source.facts.zone_id}:zone:{row.zone}'
        and (not row.sight_required or not conditions.has(Condition.BLINDED))
        and (not slots or len(slots) == 1 and not slots[0].closed
            and slots[0].declaration == investigation_declaration(row))),None)
    if ordinary is not None:
        return ordinary
    observed = next((row for row in scene.arcane_observations if row.actor_id == actor
        and not row.observe_casting
        and row.round_number == state.round_state.round_number and row.id not in used
        and (not slots or len(slots) == 1 and not slots[0].closed
            and slots[0].declaration == investigation_declaration(row))
        and (skill := arcane_observation_skill(state, row)) is not False and (skill is None) is incidental), None)
    if observed is not None or not incidental:
        return observed
    discovered = {proof.opportunity.target_id for proof in proofs if proof.actor_id == actor
        and type(proof.opportunity) is PcArcaneObservation
        and proof.opportunity.kind is ArcaneObservationKind.SPITE and proof.discovered}
    return instinctive_spite_observation(state, actor, discovered)


def select_casting_observation(state):
    """Select one approved observation of the exact open Casting Test."""
    scene = state.source.battlefield
    window = state.casting_window
    if (scene is None or not scene.arcane_observations or window is None or window.reactions
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    candidates = tuple(row for row in scene.arcane_observations if row.observe_casting
        and row.round_number == state.round_state.round_number and row.target_id == window.start.actor_id)
    if not candidates:
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    used = {proof.opportunity.id for entry in state.history
        if type(proof := pc_melee_proof_event(entry)) is PcInvestigationProof}
    present = frozenset(pc_active_actor_ids(state))
    return next((row for row in candidates if row.id not in used and row.actor_id in present
        and _available_body(state,row.actor_id) and arcane_observation_skill(state,row) is Skill.AWARENESS),None)


def investigation_skill(state, opportunity):
    if type(opportunity) is PcArcaneObservation:
        return arcane_observation_skill(state, opportunity)
    return opportunity.skill


def investigation_test_id(state, opportunity):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action_id = pc_melee_action_id(state, opportunity.actor_id, round_number=opportunity.round_number)
    return f'{action_id}:investigate:{len(opportunity.id)}:{opportunity.id}:zone:{opportunity.zone}'


def investigation_test(state, opportunity):
    if type(opportunity) is PcArcaneObservation:
        from towr.domain.pc_scrutiny_models import _social_test
        skill = arcane_observation_skill(state, opportunity)
        if skill is None or skill is False:
            return None
        bargain = opportunity.kind is ArcaneObservationKind.BARGAIN
        paid_awareness = skill is Skill.AWARENESS and not opportunity.observe_casting
        if bargain:
            from towr.domain.pc_spite_bargain_help_models import spite_bargain_test_id
            identifier = spite_bargain_test_id(state, opportunity)
        elif paid_awareness:
            from towr.domain.pc_arcane_observation_help_models import arcane_observation_test_id
            identifier = arcane_observation_test_id(state, opportunity)
        else:
            identifier = f'{state.source.id}:{opportunity.id}:observe'
        test = _social_test(state, opportunity.actor_id, identifier, skill, None,
            sight_required=False, assisted=bargain or paid_awareness,
            detects_magic=opportunity.kind in (ArcaneObservationKind.SPELL,ArcaneObservationKind.SPITE))
        from towr.domain.pc_medical_models import effective_medical_injury
        drained = effective_medical_injury(state, opportunity.actor_id).conditions.has(Condition.DRAINED)
        if (opportunity.bargain is not None and opportunity.bargain.difficulty
                and (not drained or opportunity.bargain.difficulty < 0)):
            test = replace(test, dice_modifiers=(*test.dice_modifiers,
                DiceModifier('RULE-SOCIAL-003:gm-difficulty', opportunity.bargain.difficulty)))
        from towr.domain.pc_luckstone_models import prepare_luckstone_test
        return prepare_luckstone_test(state,opportunity.actor_id,test)
    if opportunity.skill is None:
        return None
    from towr.domain.hatred_models import HATRED_DISTRACTION_RULE_ID
    from towr.domain.pc_npc_distraction_models import DISTRACTED_TEST_RULE_ID
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.pc_scrutiny_models import _owner, _social_test
    from towr.domain.talent_actor_models import actor_has_talent
    actor = opportunity.actor_id
    conditions = effective_medical_injury(state,actor).conditions
    drained = conditions.has(Condition.DRAINED)
    thirst = actor_has_talent(state,actor,TalentId.THIRST_FOR_KNOWLEDGE)
    insight = opportunity.kind is InvestigationKind.INSIGHT
    insight_exception = thirst and insight
    identifier = (investigation_test_id(state,opportunity) if insight
        else f'{state.source.id}:{actor}:{opportunity.id}:investigate')
    test = _social_test(state,actor,identifier,opportunity.skill,None,
        sight_required=opportunity.sight_required,ignore_drained=insight_exception,assisted=insight)
    if opportunity.wilderness_purpose is not None:
        from towr.domain.pc_taal_priest_models import taal_wilderness_test
        test=taal_wilderness_test(state,actor,test,opportunity.wilderness_purpose,
            f'{state.source.facts.zone_id}:zone:{opportunity.zone}')
    if opportunity.kind is InvestigationKind.GAMBLING and not drained and actor_has_talent(state,actor,TalentId.LUCKY):
        from towr.domain.lucky_models import LUCKY_RULE_ID, LuckyGamblingTestPreparationRequest
        from towr.rules.lucky_resolution import prepare_lucky_gambling_test
        test = prepare_lucky_gambling_test(LuckyGamblingTestPreparationRequest(
            test.id+':lucky',actor,opportunity.id,test,(LUCKY_RULE_ID,))).test
    from towr.domain.pc_troll_hag_models import TROLL_BRAINZ_RULE_ID
    distraction_rules = (DISTRACTED_TEST_RULE_ID,HATRED_DISTRACTION_RULE_ID,TROLL_BRAINZ_RULE_ID)
    dice = test.dice_modifiers
    if insight_exception:
        dice = tuple(row for row in dice if row.rule_id not in distraction_rules)
    elif conditions.has(Condition.DISTRACTED) and not any(row.rule_id in distraction_rules for row in dice):
        dice = (*dice,DiceModifier(DISTRACTED_TEST_RULE_ID,-1))
    _, facts = _owner(state,actor)
    known = {row.id for row in facts.lores} if facts is not None else set()
    applicable = tuple(value for value in opportunity.applicable_lore_ids if value in known)
    bonus = () if drained and not thirst else tuple(DiceModifier(f'{LORE_DICE_RULE_ID}:{lore}',1) for lore in applicable)
    qualities = test.quality_modifiers
    if opportunity.obstacle_confirmation_id is not None:
        from towr.domain.pc_talisman_models import actor_talisman
        from towr.domain.talisman_models import passkey_obstacle_quality
        qualities = (*qualities,*passkey_obstacle_quality(actor_talisman(state,actor),drained=drained))
    if (opportunity.exchange_lore_dice and len(bonus) >= 2 and (not drained or insight_exception)
            and actor_has_talent(state,actor,TalentId.POLYMATH)):
        qualities = (*qualities,QualityModifier(POLYMATH_RULE_ID,TestQuality.GLORIOUS,
            QualityModifierSource.TALENT,TalentId.POLYMATH.value))
        bonus = ()
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,replace(test,dice_modifiers=(*dice,*bonus),quality_modifiers=qualities))


@dataclass(frozen=True, slots=True)
class PcInvestigationProof:
    opportunity: PcInvestigationOpportunity | PcArcaneObservation
    test: TestRequest | None = None
    result: TestResult | None = None
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None
    opposition: TestResult | None = None
    casting_request_id: str | None = None
    spoken_reason: str | None = None

    @property
    def actor_id(self):
        return self.opportunity.actor_id

    @property
    def id(self):
        return INVESTIGATION_RULE_ID+':'+self.opportunity.id if self.test is None else self.test.id

    @property
    def discovered(self):
        if type(self.opportunity) is PcArcaneObservation:
            if self.opposition is not None:
                from towr.domain.test_models import OpposedOutcome, OpposedTestRequest, OpposedSide, TieBreak
                from towr.rules.opposed_test import complete_opposed_test
                from towr.domain.test_models import TestProfile
                opposition = TestRequest(self.opposition.trace.request_id,
                    TestProfile(self.opposition.trace.base_dice, self.opposition.trace.threshold))
                test = self.test if self.glorious is None else self.glorious.test
                request = OpposedTestRequest(test.id + ':persuade', test, opposition,
                    TieBreak('RULE-TEST-002:initiator', OpposedSide.INITIATOR))
                return complete_opposed_test(request, self.result, self.opposition).outcome is OpposedOutcome.INITIATOR_WINS
            return self.result is None or self.result.succeeded
        return self.opportunity.kind in (InvestigationKind.CLUE,InvestigationKind.INSIGHT) and (
            self.result is None or self.result.succeeded)

    @property
    def secured_help(self):
        bargain = self.opportunity.bargain if type(self.opportunity) is PcArcaneObservation else None
        return bargain.help if bargain is not None and bargain.payment_confirmed and self.discovered else None

    @property
    def tests(self):
        if self.result is None:
            return ()
        test = self.test if self.glorious is None else self.glorious.test
        return ((self.actor_id,test,self.result),)


def _clue_recovery(state, actor):
    from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect, WoundEffectDuration
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_hatred_models import visible_hated_enemies
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.talent_actor_models import actor_acquired_talents
    injury = pc_actor_injury(state,actor)
    selected = frozenset((Condition.DRAINED,Condition.DISTRACTED))
    retained = pc_prayer_ongoing_conditions(state,actor) | external_magic_conditions(state,actor)
    if actor in state.source.pc_activation_order and state.participant(actor).hit_condition_sources:
        retained |= frozenset((Condition.DRAINED,))
    if actor not in state.source.pc_activation_order:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        from towr.domain.pc_npc_wound_models import pc_npc_wound_band_retains_drained
        if pc_npc_wound_band_retains_drained(pc_actor_npc_snapshot(state,actor).definition,injury):
            retained |= frozenset((Condition.DRAINED,))
    hatred = next((talent for talent in actor_acquired_talents(state,actor) if talent.id is TalentId.HATRED),None)
    if hatred is not None and visible_hated_enemies(state,actor,hatred) and injury.conditions.has(Condition.DISTRACTED):
        retained |= frozenset((Condition.DISTRACTED,))
    changes = {}
    if type(injury) is CharacterInjuryState:
        wounds = tuple(row for row in injury.active_wound_effects if not (type(row) is WoundConditionEffect
            and row.condition in selected and row.duration is WoundEffectDuration.UNTIL_REMOVED))
        changes['active_wound_effects'] = wounds
        retained |= frozenset(row.condition for row in wounds if type(row) is WoundConditionEffect)
    changes['conditions'] = injury.conditions.replacing(injury.conditions.conditions - (selected-retained))
    updates = {'npc_distractions':tuple(row for row in state.npc_distractions if row.actor_id != actor)}
    _put_injury(state,updates,actor,replace(injury,**changes))
    return updates


def clue_restarted_attention(state, proof, actor):
    from towr.domain.talent_actor_models import actor_has_talent
    return (type(proof) is PcInvestigationProof and proof.actor_id == actor
        and proof.opportunity.kind is InvestigationKind.CLUE and actor_has_talent(state,actor,TalentId.THIRST_FOR_KNOWLEDGE))


def project_investigation(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_hatred_models import require_settled_hatred
    from towr.domain.pc_ingestion_models import validate_pc_ingestion_order
    require_settled_hatred(state)
    validate_pc_ingestion_order(state,proof)
    turn = state.round_state.active_turn
    watching_cast = type(proof.opportunity) is PcArcaneObservation and proof.opportunity.observe_casting
    skill = investigation_skill(state, proof.opportunity)
    incidental = skill is None
    selected = select_casting_observation(state) if watching_cast else select_investigation(state,incidental=incidental)
    _same(proof.opportunity,selected,'investigation requires its actual opportunity')
    words = spoken_bargain_reason(state,proof.opportunity) if type(proof.opportunity) is PcArcaneObservation else None
    _same(proof.spoken_reason,words,'the bargain must retain the actual spoken reason')
    request_id = state.casting_window.start.request.id if watching_cast else None
    _same(proof.casting_request_id,request_id,'investigation changed the actual Casting Test source')
    test = investigation_test(state,proof.opportunity)
    _same(proof.test,test,'investigation changed the actual prepared Test')
    opposition = investigation_opposition(state, proof.opportunity)
    if opposition is not None:
        from towr.domain.pc_melee_result_models import _test_result
        _test_result(opposition,proof.opposition)
    elif proof.opposition is not None:
        raise ValueError('only an actual suspicious spite opposes Persuade')
    if incidental:
        if any(value is not None for value in (proof.result,proof.decline,proof.glorious)):
            raise ValueError('incidental investigation has no Test or Fate window')
        return _clue_recovery(state,proof.actor_id) if clue_restarted_attention(state,proof,proof.actor_id) else {}
    if watching_cast:
        updates = {}
        from towr.domain.pc_magic_models import consume_magic_modifiers
        updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
        project_distract_test(state,updates,proof.actor_id,skill,test,proof.result,proof.decline,proof.glorious)
        return updates
    if turn is None or not turn.action_slots:
        raise ValueError('an investigation Test requires its actual Improvise slot')
    updates = {}
    project_distract_test(state,updates,proof.actor_id,skill,test,proof.result,
        proof.decline,proof.glorious,action=CombatActionKind.IMPROVISE)
    slot = turn.action_slots[0]
    receipt = ActionExecutionReceipt(proof.id+':execute',INVESTIGATION_RULE_ID,proof.id,proof.result.trace.request_id,
        proof.actor_id,state.round_state.round_number,slot.index,slot.declaration)
    updates['round_state'] = replace(state.round_state,active_turn=replace(turn,action_slots=(replace(slot,execution=receipt),)))
    return updates


def investigation_opposition(state, opportunity):
    if type(opportunity) is not PcArcaneObservation or opportunity.bargain is None or not opportunity.bargain.opposed:
        return None
    spite = next(row for row in state.source.battlefield.spites if row.id == opportunity.target_id)
    return TestRequest(f'{state.source.id}:{opportunity.id}:oppose', spite.willpower)

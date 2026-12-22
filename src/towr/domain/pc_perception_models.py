"""Real exceptional perception opportunities in the native combat clock."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState, injury_wound_count
from towr.domain.perception_models import (
    PERCEPTION_RULE_ID, PerceptionCost, PerceptionKind, PerceptionSource,
    PerceptionRequest, PerceptionResult, validate_perception_source, perception_language_ids,
)
from towr.domain.test_models import Skill
from towr.domain.turn_models import (
    ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind,
    CombatRoundState, ImproviseKind,
)


def _perception_source(state, actor):
    from towr.domain.pc_scrutiny_models import _owner
    owner,facts=_owner(state,actor)
    source=getattr(owner,'perception',None)
    validate_perception_source(owner.talents,facts,source)
    return owner,source


def _agilulf_language_source(state, actor):
    from towr.domain.armour_models import active_agilulf
    from towr.domain.pc_armour_models import actor_armour
    armour = actor_armour(state,actor)
    return armour if armour is not None and active_agilulf(armour) else None


def _perception_rule(opportunity):
    if opportunity.kind is PerceptionKind.FAINT_SOUND:
        from towr.domain.exceptional_hearing_models import EXCEPTIONAL_HEARING_RULE_ID
        return EXCEPTIONAL_HEARING_RULE_ID
    return PERCEPTION_RULE_ID


def perception_declaration(opportunity):
    return CombatActionDeclaration(CombatActionKind.IMPROVISE,
        improvise_kind=ImproviseKind.SKILL,
        improvise_approach_id=_perception_rule(opportunity)+':'+opportunity.id)


def _perception_targets(state, actor, opportunity):
    from towr.domain.pc_miracle_patient_models import miracle_patient_ids
    return miracle_patient_ids(state,actor,opportunity)


def declared_perception_stealth_profile(description):
    """Read an actual fixed source; absence is never an invented default Skill."""
    from towr.domain.generated_npc_models import GeneratedNpc
    from towr.domain.pc_melee_models import PcMeleeDefinition
    from towr.domain.faith_creature_source_models import FullCreatureSource
    from towr.domain.faith_summon_models import WhiteWolfProfile
    from towr.domain.pc_mount_companion_sources import MountCompanionProfile
    from towr.domain.npc_roster_models import NpcDefinition
    from towr.domain.test_models import TestProfile
    if type(description) in (GeneratedNpc,PcMeleeDefinition):
        return description.stealth_profile
    if type(description) in (FullCreatureSource,WhiteWolfProfile,MountCompanionProfile):
        return TestProfile(description.characteristic_for_skill(Skill.STEALTH),description.skill_rating(Skill.STEALTH))
    if type(description) is NpcDefinition:
        if description.generated_components is not None:
            return declared_perception_stealth_profile(description.generated_components)
        from towr.domain.pc_book_npc_test_sources import book_skulking_profile
        printed=book_skulking_profile(description,Skill.STEALTH)
        if printed is not None:return printed
        actual=tuple(row.test_profile for row in description.protection if row.skill is Skill.STEALTH)
        if len(actual)==1:
            replace(actual[0])
            return actual[0]
    raise ValueError('opposed Perception requires its target actual declared Stealth profile')


def validate_perception_scenario_sources(scenario):
    """Validate fixed original/arrival resistance before any random trial.

    Optional absent generated slots remain inert. A typed reference names
    existing descriptors, without creating an arrival, mount or summon.
    """
    from towr.domain.faith_miracle_patient_models import MiraclePatientKind
    from towr.domain.faith_creature_source_models import FullCreatureSource
    context=None if scenario.battlefield is None else scenario.battlefield.faith_context
    offers=() if context is None else context.miracle_offers
    arrivals=tuple(spec.npc for offer in offers for spec in offer.reinforcements)
    fixed={row.actor_id:row.pc for row in scenario.party}
    fixed.update((row.state.actor_id,row.definition) for row in scenario.npc_sources)
    sources=(*((row.actor_id,row.perception) for row in scenario.party),
        *((row.state.actor_id,row.definition.perception) for row in scenario.npc_sources),
        *((None,row.definition.perception if type(row) is FullCreatureSource else row.perception) for row in arrivals))
    for owner,source in sources:
        if source is None:
            continue
        for opportunity in source.opportunities:
            if not opportunity.opposed:
                continue
            reference=opportunity.target_source
            if reference is None:
                if opportunity.target_id==owner:
                    raise ValueError('visual perception cannot oppose its own observation')
                if opportunity.target_id in fixed:
                    declared_perception_stealth_profile(fixed[opportunity.target_id])
            elif reference.kind is MiraclePatientKind.MIRACLE_REINFORCEMENT:
                reference.validate_offers(offers)
                offer=next(row for row in offers if row.id==reference.offer_id)
                selected=next(row.npc for row in offer.reinforcements if row.id==reference.reinforcement_id)
                declared_perception_stealth_profile(selected)
            elif reference.kind is MiraclePatientKind.PRAYER_SUMMON:
                from towr.domain.faith_summon_models import WhiteWolfProfile
                declared_perception_stealth_profile(WhiteWolfProfile())
            else:
                from towr.domain.pc_mount_companion_sources import mount_companion_profile
                descriptions=(*scenario.party,*(row.definition.generated_components for row in scenario.npc_sources),*arrivals)
                for description in descriptions:
                    if description is not None and getattr(description,'mount',None) is not None:
                        declared_perception_stealth_profile(mount_companion_profile(description.mount))


def pc_perception_revealed_target(state, observer, target):
    """Only a real successful observation grants this observer's knowledge."""
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    target_history = {index for index,_ in bilocation_body_history(state,target,since_creation=True)}
    return any(type(proof) is PcPerceptionProof and index in target_history
        and proof.actor_id==observer and proof.request.opportunity.target_id==target
        and proof.result.revealed_target for index,proof in bilocation_body_history(state,observer,since_creation=True))


def pc_perception_target_hidden(state, observer, target):
    """An explicit own hidden cause survives failed, unavailable or expired offers."""
    _,source=_perception_source(state,observer)
    return (source is not None and any(row.initially_hidden_from_observer_confirmed
        and target in _perception_targets(state,observer,row) for row in source.opportunities)
        and not pc_perception_revealed_target(state,observer,target))


def _independent_sight_available(state, actor, target):
    """Detecting a hidden creature never grants sight through a wall or darkness."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_scene_feature_models import scene_sight_clear
    return (not pc_actor_injury(state,actor).conditions.has(Condition.BLINDED)
        and scene_sight_clear(state,actor,target))


def selected_pc_perception(state, actor=None, cost=None):
    turn=state.round_state.active_turn
    if turn is None or actor is not None and actor!=turn.actor_id:
        return None
    return attainable_perception(state, turn.actor_id, cost=cost, turn=turn)


def attainable_perception(state, actor, *, cost, turn=None):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected,pc_broken_turn_blocked
    if (turn is not None and (pc_broken_turn_blocked(state) or pc_broken_run_selected(state))
            or not _available_body(state,actor)):
        return None
    owner,source=_perception_source(state,actor)
    if source is None:
        return None
    from towr.domain.keen_eyed_models import keen_eyed_available,keen_eyed_can_read_lips
    from towr.domain.exceptional_hearing_models import exceptional_hearing_available
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions=pc_actor_injury(state,actor).conditions
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    used={proof.request.opportunity.id for entry in state.history
        if type(proof:=pc_melee_proof_event(entry)) is PcPerceptionProof and proof.actor_id==actor}
    from towr.domain.pc_hatred_models import _physically_present
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    slots = () if turn is None else turn.action_slots
    for raw in source.opportunities:
        if (raw.id in used or raw.round_number!=state.round_state.round_number
                or not raw.observation_available_confirmed or cost is not None and raw.cost is not cost):
            continue
        auditory = raw.kind is PerceptionKind.FAINT_SOUND
        available = exceptional_hearing_available if auditory else keen_eyed_available
        if not available(owner.talents,conditions):
            continue
        if raw.cost is PerceptionCost.INCIDENTAL:
            if slots:
                continue
        elif slots and (len(slots)!=1 or slots[0].closed
                or slots[0].declaration!=perception_declaration(raw)):
            continue
        for target in _perception_targets(state,actor,raw):
            if target==actor and raw.opposed:
                continue
            from towr.domain.pc_actor_models import pc_actor_side
            try:
                pc_actor_side(state,target)
            except ValueError:
                continue
            injury=pc_actor_injury(state,target)
            if not _physically_present(state,target) or _confirmed_dead(state,target,injury):
                continue
            if raw.target_wounds is not None and injury_wound_count(injury)!=raw.target_wounds:
                continue
            if (raw.target_condition_snapshot is not None
                    and injury.conditions.conditions!=frozenset(raw.target_condition_snapshot)):
                continue
            if any(zone is not None and (state.source.facts.zone_id if state.battlefield is None
                    else state.battlefield.spatial.placement_for(body).zone_id)!=zone
                    for body,zone in ((actor,raw.observer_zone_id),(target,raw.target_zone_id))):
                continue
            if not auditory and not _independent_sight_available(state,actor,target):
                continue
            if raw.kind is PerceptionKind.LIP_READING and not keen_eyed_can_read_lips(
                    owner.talents,conditions,spoken_language=raw.language_id,
                    known_languages=perception_language_ids(source.known_languages,_agilulf_language_source(state,actor)),
                    lips_visible=raw.visible_lips_confirmed):
                continue
            return replace(raw,target_id=target,target_source=None)
    return None


def prepare_pc_perception(state, *, incidental=False):
    if type(incidental) is not bool:
        raise TypeError('visual perception selects its actual incidental or paid phase')
    cost=PerceptionCost.INCIDENTAL if incidental else PerceptionCost.IMPROVISE
    opportunity=selected_pc_perception(state,cost=cost)
    if opportunity is None:
        return None
    actor=state.round_state.active_turn.actor_id
    owner,source=_perception_source(state,actor)
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_perception_help_models import perception_test_id
    from towr.domain.pc_scrutiny_models import _social_test,_scrutiny_tie_break
    identifier=state.source.id+':perception:'+actor+':'+opportunity.id
    actor_conditions=pc_actor_injury(state,actor).conditions
    target_conditions=pc_actor_injury(state,opportunity.target_id).conditions
    test_id = identifier+':actor' if incidental else perception_test_id(state, actor, opportunity)
    test=(_social_test(state,actor,test_id,Skill.AWARENESS,
        opportunity.target_id,sight_required=opportunity.kind is not PerceptionKind.FAINT_SOUND,
        assisted=not incidental) if opportunity.test_required else None)
    opposition=(_social_test(state,opportunity.target_id,identifier+':opposition',Skill.STEALTH,actor)
        if opportunity.opposed and not target_conditions.has(Condition.DEFENCELESS) else None)
    from towr.domain.pc_distraction_talent_models import select_snake_charmer_test
    snake,opposition = select_snake_charmer_test(state,actor,opportunity.target_id,opposition)
    resistance = snake.opportunity.skill if snake is not None else Skill.STEALTH
    return PerceptionRequest(identifier,actor,next(row for row in owner.talents if row.id is opportunity.kind.talent_id),
        source.known_languages,opportunity,actor_conditions,target_conditions,test,opposition,snake_charmer=snake,
        agilulf_armour=_agilulf_language_source(state,actor) if opportunity.kind is PerceptionKind.LIP_READING else None,
        tie_break=_scrutiny_tie_break(state,actor,opportunity.target_id,
            initiator_skill=Skill.AWARENESS, opponent_skill=resistance if opposition is not None else None))


@dataclass(frozen=True, slots=True)
class PcPerceptionProof:
    request: PerceptionRequest
    result: PerceptionResult
    source: PerceptionSource
    previous_round: CombatRoundState
    round_state: CombatRoundState
    receipt: ActionExecutionReceipt | None = None
    decline: object | None = None
    glorious: object | None = None
    opposition_decline: object | None = None
    opposition_glorious: object | None = None
    apparent_foe_reference_id: str | None = None

    @property
    def id(self): return self.request.id

    @property
    def actor_id(self): return self.request.actor_id

    def __post_init__(self):
        for value,kind in ((self.request,PerceptionRequest),(self.result,PerceptionResult),
                (self.source,PerceptionSource),(self.previous_round,CombatRoundState),(self.round_state,CombatRoundState)):
            if type(value) is not kind or replace(value)!=value:
                raise TypeError('visual proof retains its exact source, final outcome and clock')
        if self.receipt is not None and (type(self.receipt) is not ActionExecutionReceipt
                or replace(self.receipt)!=self.receipt):
            raise TypeError('paid visual observation retains its actual Improvise receipt')
        if (self.receipt is None)!=(self.request.opportunity.cost is PerceptionCost.INCIDENTAL):
            raise ValueError('visual proof cannot change its actual approved action cost')


def perception_closed_clock(state, request):
    before=state.round_state
    if request.opportunity.cost is PerceptionCost.INCIDENTAL:
        if before.active_turn is None or before.active_turn.actor_id!=request.actor_id or before.active_turn.action_slots:
            raise ValueError('incidental observation must precede its actual ordinary action')
        return before,before,None
    turn=before.active_turn
    if (turn is None or turn.actor_id!=request.actor_id or len(turn.action_slots)!=1
            or turn.action_slots[0].closed or turn.action_slots[0].declaration!=perception_declaration(request.opportunity)):
        raise ValueError('paid visual observation needs its actual unused standard Improvise slot')
    slot=turn.action_slots[0]
    receipt=ActionExecutionReceipt(request.id+':execute',_perception_rule(request.opportunity),request.id,request.id,
        request.actor_id,before.round_number,slot.index,slot.declaration)
    return before,replace(before,active_turn=replace(turn,action_slots=(replace(slot,execution=receipt),))),receipt


def perception_apparent_foe(state,result):
    request = result.source_request
    if not result.success or request.opportunity.kind is PerceptionKind.FAINT_SOUND:
        return None
    from towr.domain.pc_feared_foe_models import observed_feared_foe
    return observed_feared_foe(state,request.actor_id,request.opportunity.target_id)


def perception_test_participants(proof):
    request=proof.result.source_request
    return (() if request.actor_test is None else (
        (proof.actor_id,request.actor_test,proof.result.actor_test),
        *((() if request.opposition_test is None else ((request.opportunity.target_id,
            request.opposition_test,proof.result.opposition_test),)))))


def project_pc_perception(state, proof):
    from towr.domain.pc_melee_result_models import _test_result,validate_pc_melee_source_types
    from towr.domain.pc_hatred_models import require_settled_hatred
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    if type(proof) is not PcPerceptionProof:
        raise TypeError('visual projection requires its actual source-bound proof')
    require_settled_hatred(state)
    replace(proof)
    incidental=proof.request.opportunity.cost is PerceptionCost.INCIDENTAL
    expected=prepare_pc_perception(state,incidental=incidental)
    if expected is None or proof.request!=expected or proof.source!=_perception_source(state,proof.actor_id)[1]:
        raise ValueError('visual observation changed its actual source, opportunity, body, language, sight or once use')
    validate_pc_melee_source_types(proof.request,expected)
    if proof.apparent_foe_reference_id != perception_apparent_foe(state,proof.result):
        raise ValueError('visual observation changed its actual perceived appearance')
    party={row.actor_id:row for row in state.party}
    updates={}
    for actor,skill,request,test,decline,glorious in (
            (expected.actor_id,Skill.AWARENESS,expected.actor_test,proof.result.actor_test,proof.decline,proof.glorious),
            (expected.opportunity.target_id,expected.opposition_skill,expected.opposition_test,
                proof.result.opposition_test,proof.opposition_decline,proof.opposition_glorious)):
        if request is None:
            if test is not None or decline is not None or glorious is not None:
                raise ValueError('visual observation cannot invent a Test or player resource')
            if actor!=expected.actor_id or skill is Skill.STEALTH:
                continue
        else:
            if actor in state.source.pc_activation_order:
                effective,fate=validate_pc_test_fate(state,actor,skill,request,test,decline,glorious)
            else:
                if decline is not None or glorious is not None:
                    raise ValueError('NPC visual observation cannot own player Fate')
                _test_result(request,test)
                effective=request
            expected=replace(expected,**{'actor_test' if actor==expected.actor_id else 'opposition_test':effective})
        injury=pc_actor_injury(state,actor)
        if actor==expected.actor_id and not incidental:
            from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
            injury=pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,())
        if request is not None and type(injury) is CharacterInjuryState:
            if actor in party:
                from towr.domain.pc_melee_result_models import pc_after_test
                injury=pc_after_test(state,actor,injury)
            else:
                from towr.domain.pc_npc_champion_models import npc_champion_after_test
                injury=npc_champion_after_test(state,actor,injury)
        if actor in party:
            party[actor]=replace(party[actor],injury=injury,
                **({'fate':fate} if request is not None else {}))
        else:
            from towr.domain.pc_npc_champion_models import _UpdatedView
            updates.update(pc_actor_npc_update(_UpdatedView(state,updates),actor,injury=injury))
    result=PerceptionResult(expected,proof.result.actor_test,proof.result.opposition_test)
    before,after,receipt=perception_closed_clock(state,expected)
    if (proof.result!=result or proof.previous_round!=before
            or proof.round_state!=after or proof.receipt!=receipt):
        raise ValueError('visual observation changed its actual truth, final Test, price or clock')
    validate_pc_melee_source_types(proof.result,result)
    updates.update(party=tuple(party[row.actor_id] for row in state.party),round_state=after)
    return updates


def project_perception_mortality(state, proof, updates, ledger):
    if type(proof) is not PcPerceptionProof or type(ledger.state) is not CharacterInjuryState:
        return ledger
    from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_test_models import MorrTestConsumption
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    for actor,request,result in perception_test_participants(proof):
        if actor==ledger.target_id and any(type(effect) is WoundRestrictionEffect
                and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for effect in ledger.state.active_wound_effects):
            ledger=append_morr_mortality(ledger,MorrTestConsumption(actor,ledger.state,request,result))
    if proof.actor_id==ledger.target_id and proof.receipt is not None:
        from towr.domain.pc_morr_body_models import morr_character_body
        body=morr_character_body(state,ledger.target_id)
        ledger=append_morr_mortality(ledger,MorrBodyUse(proof.id+':body-use',ledger.target_id,
            ledger.state,MorrBodyUseKind.IMPROVISE,(),body.body_facts))
    return ledger

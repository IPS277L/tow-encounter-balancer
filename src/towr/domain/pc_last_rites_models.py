"""Last Rites: real corpse objects and source-bound non-Attack health effects.

The paid Prayer owns its one action. Table Wounds retain the ordinary pending
Fate window; Profile Wounds and direct Minion destruction retain explicit
once-only acknowledgements before equipment/turn availability is settled.
"""
from __future__ import annotations

from towr.domain.talisman_protection_models import TalismanProtectionRoll, roll_talisman_protection, validate_talisman_protection
from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_undead_prayer_models import (
    FaithCorpseFact,LastRitesConsecration,LastRitesMinionDestruction,
    LastRitesUndeadFact,LastRitesWoundPreparation,corpse_necromancy_permitted,
)
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,CharacterWoundType,
    LastRitesMinionDestructionCause,ProfileInjuryState,ProfileNpcType,
    ProfileStateChangeRequest,ProfileWoundRequest,ProfileWoundResult,
    validate_profile_wound_result_provenance,
)
from towr.domain.minion_defeat_models import MinionDefeatDecision
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.wound_expiry_models import _readmit_children
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleRollResult,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.rules.dice import RandomSource
    from towr.rules.injury_resolution import WoundDecisionProvider


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Last Rites retains exact nonempty source identifiers')


def _canonical(value,kind):
    if type(value) is not kind:
        raise TypeError('Last Rites retains its exact complete typed source')
    # Native before frames have their own complete source/history owner.
    # These constructors bind that exact frame; replaying it recursively as a
    # generic receipt would reconstruct the same paid prefix many times.
    if kind in (PcLastRitesMinionAck,PcLastRitesProfileAck,PcCorpseObservationProof):
        canonical=replace(value)
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        from dataclasses import fields
        if canonical.source is not value.source:
            raise ValueError('Last Rites changed its actual native source identity')
        for item in fields(value):
            if item.name!='source':
                actual,expected=getattr(value,item.name),getattr(canonical,item.name)
                if actual!=expected:raise ValueError('Last Rites changed its canonical receipt fields')
                validate_pc_melee_source_types(actual,expected)
        return
    from towr.domain.pc_prayer_action_models import PcPrayerActionResult
    if kind is PcPrayerActionResult:
        # This constructor recomputes payment/body/Fate against the canonical
        # actual frame, including strict checks of all resulting children.
        canonical=replace(value)
        if canonical.source_request.source is not value.source_request.source:
            raise ValueError('Last Rites payment changed its actual native source identity')
        return
    _readmit_children(value)
    if not _same(value,replace(value)):
        raise ValueError('Last Rites changed its canonical complete source')


def _context(before):
    field=before.source.battlefield
    context=None if field is None else field.faith_context
    if context is None:raise ValueError('Last Rites requires its actual GM scene source')
    return context


def _put_injury(before,updates,target,injury):
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.pc_actor_models import pc_actor_character_body,pc_actor_npc_update
    view=MorrPhysicalView(before,updates)
    if type(injury) is CharacterInjuryState:
        body=pc_actor_character_body(view,target)
        put_morr_body(before,updates,target,injury=injury,terminal_body=body.terminal_body)
    else:updates.update(pc_actor_npc_update(view,target,injury=injury))


def _paid_view(before,action):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    updates={}
    _put_injury(before,updates,action.source_request.actor_id,action.actor_injury)
    return MorrPhysicalView(before,updates)


def _undead_fact(before,target):
    context=_context(before)
    from towr.domain.pc_summon_registry_models import pc_creature_undead_status
    status=pc_creature_undead_status(before,target)
    if status is False:raise ValueError('Last Rites cannot relabel a confirmed non-undead creature')
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    canonical=pc_undead_minion_source(before,target)
    if canonical is not None:
        return LastRitesUndeadFact(None,target,canonical_undead_source=canonical)
    if status is True:
        portal=context.portal_scene
        mind=None if portal is None else next((row for row in portal.undead_minds if row.actor_id==target),None)
        return LastRitesUndeadFact(context.gm_confirmation_id if mind is None else mind.gm_confirmation_id,target)
    raise ValueError('Last Rites requires actual GM undeath or the actual canonical Undead Minion source')


def _corpse(before,target):
    corpse=next((row for row in pc_last_rites_corpse_facts(before) if row.corpse_id==target),None)
    if corpse is None:return None
    from towr.domain.pc_actor_models import pc_actor_injury
    if _known_actor(before,target):
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        if not _confirmed_dead(before,target,pc_actor_injury(before,target)):
            raise ValueError('a GM corpse fact cannot kill a known living, protected or merely defeated actor')
    return corpse


@dataclass(frozen=True,slots=True)
class PcCorpseObservationProof:
    """An actual GM corpse/death observation; never a future combat outcome."""
    id:str
    source:PcMeleeState
    corpse:FaithCorpseFact

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        _id(self.id)
        if type(self.source) is not PcMeleeState:
            raise TypeError('a corpse observation retains its actual complete preceding frame')
        _canonical(self.corpse,FaithCorpseFact)


def pc_last_rites_corpse_facts(state):
    from towr.domain.pc_necromancy_corpse_models import declared_corpse_facts
    scene=state.source.battlefield
    context=None if scene is None else scene.faith_context
    world=None if context is None else context.world
    facts=list(() if world is None else world.corpses)
    known={row.corpse_id for row in facts}
    for proof in state.history:
        if type(proof) is not PcCorpseObservationProof:continue
        _canonical(proof.corpse,FaithCorpseFact)
        if proof.corpse.corpse_id in known:
            raise ValueError('a corpse observation cannot replace or replay an existing original corpse')
        facts.append(proof.corpse);known.add(proof.corpse.corpse_id)
    declared=declared_corpse_facts(state)
    for corpse in declared:
        original=next((row for row in facts if row.corpse_id==corpse.corpse_id
            or row.death_confirmation_id==corpse.death_confirmation_id),None)
        if original is None:
            facts.append(corpse)
        elif original!=corpse:
            raise ValueError('a necromancy declaration cannot replace an existing body or death')
    from towr.domain.pc_necromancy_battlefield_models import buried_by_dwellers
    from towr.domain.pc_raise_dead_models import PcSkeletonExpiryProof, raised_skeleton_arrival
    bodies={row.corpse_id:row for row in facts}
    for proof in state.history:
        if (arrival:=raised_skeleton_arrival(proof)) is not None:
            bodies.pop(arrival.corpse.corpse_id,None)
        elif type(proof) is PcSkeletonExpiryProof:
            bodies.update((corpse.corpse_id,corpse) for corpse in proof.corpses)
    return tuple(row for row in bodies.values() if not buried_by_dwellers(state, row.corpse_id))


def validate_pc_corpse_observation(before,proof):
    _canonical(proof,PcCorpseObservationProof)
    if proof.source is not before:
        raise ValueError('a corpse observation changed its actual preceding frame')
    if before.pending or before.pending_wound is not None:
        raise ValueError('actual health/Fate consequences must finish before a corpse observation')
    corpse=proof.corpse;field=before.battlefield;world=_context(before).world
    from towr.domain.pc_daemon_rift_models import manifested_daemon
    if manifested_daemon(before, corpse.corpse_id) is not None:
        raise ValueError('Daemon Rift leaves no corpse for rites')
    from towr.domain.pc_necromancy_battlefield_models import buried_by_dwellers
    if buried_by_dwellers(before, corpse.corpse_id):
        raise ValueError('a buried corpse is unavailable for surface rites')
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    if type(field) is not PcBattlefieldState:
        raise ValueError('a corpse observation requires its actual explicit battlefield')
    if any(row.corpse_id==corpse.corpse_id for row in pc_last_rites_corpse_facts(before)):
        raise ValueError('a corpse observation cannot overwrite an existing original corpse')
    from towr.domain.pc_raise_dead_models import RaisedSkeletonArrival
    if any(type(arrival:=row.source.arrival) is RaisedSkeletonArrival and not row.departed
            and (arrival.corpse.corpse_id==corpse.corpse_id
                or arrival.corpse.death_confirmation_id==corpse.death_confirmation_id)
            for row in before.reinforcements):
        raise ValueError('a corpse observation cannot recreate remains owned by a raised body')
    if not field.spatial.graph.contains(corpse.zone_id):
        raise ValueError('a corpse observation requires its actual scene Zone')
    actors={*before.source.pc_activation_order,*before.source.npc_activation_order,
        *(row.snapshot.state.actor_id for row in before.companions)}
    if world is not None:actors.update(world.actor_ids)
    if not set(corpse.ritual_access_actor_ids)<=actors:
        raise ValueError('a corpse observation cannot invent ritual participants')
    placement=next((row for row in field.spatial.placements if row.entity_id==corpse.corpse_id),None)
    if _known_actor(before,corpse.corpse_id):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        if not _confirmed_dead(before,corpse.corpse_id,pc_actor_injury(before,corpse.corpse_id)):
            raise ValueError('a corpse observation cannot replace known life, unconsciousness or Morr protection with death')
        if placement is None or placement.zone_id!=corpse.zone_id:
            raise ValueError('a corpse observation changed its actual independently placed dead body')
    if world is not None:
        from towr.domain.pc_prayer_world_models import PcWorldObservationProof
        from towr.domain.faith_world_models import LivingCensus
        census=next((row.event for row in reversed(before.history)
            if type(row) is PcWorldObservationProof and type(row.event) is LivingCensus),world.living_census)
        if (not _known_actor(before,corpse.corpse_id) and census is not None
                and any(row.id==corpse.corpse_id for row in census.individuals)):
            raise ValueError('a corpse observation contradicts the actual current living census')
        objects={*(row.ship_id for row in world.ships),*(row.id for row in world.fasteners),
            *(row.shelter_id for row in world.shelter_offers),*(row.eagle_id for row in world.eagle_views),
            *(row.batch_id for row in world.harvest_offers),
            *(food.id for row in world.harvest_offers for food in row.food)}
        if corpse.corpse_id in objects:
            raise ValueError('a corpse identity cannot replace an existing different physical world object')


def _known_actor(before,target):
    from towr.domain.pc_actor_models import pc_companion
    return (target in (*before.source.pc_activation_order,*before.source.npc_activation_order)
        or pc_companion(before,target) is not None
        or any(row.source.actor_id==target for row in (*before.summons,*before.reinforcements)))


def prepare_pc_last_rites(before,action):
    """The actual post-payment target body, without rolling or assuming death."""
    from towr.domain.pc_prayer_action_models import PcPrayerActionResult
    _canonical(action,PcPrayerActionResult)
    if action.source_request.source is not before:
        raise ValueError('Last Rites replaced its actual before-frame')
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    activation=source.activation
    if activation.prayer_id is not PrayerId.LAST_RITES or not source.active:
        raise ValueError('Last Rites requires its actual effective paid invocation')
    if len(activation.target_ids)!=1:raise ValueError('Last Rites chooses one actual corpse or undead creature')
    target=activation.target_ids[0]
    corpse=_corpse(before,target)
    if corpse is not None:return LastRitesConsecration(source,corpse)
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    if not _known_actor(before,target):
        raise ValueError('Last Rites Wound/destruction requires an actual independently targetable creature')
    if not any(row.entity_id==target for row in before.battlefield.spatial.placements):
        raise ValueError('a ridden non-Monstrosity is not a separate Last Rites target (PG124)')
    fact=_undead_fact(before,target)
    view=_paid_view(before,action)
    injury=pc_actor_injury(view,target)
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if _confirmed_dead(before,target,injury):
        raise ValueError('Last Rites cannot replace a dead creature with an invented corpse object')
    policy=(TargetInjuryPolicy.PLAYER if target in before.source.pc_activation_order else
        pc_actor_npc_snapshot(before,target).definition.injury_policy)
    if policy is TargetInjuryPolicy.MINION:
        permission=decision=None
        if injury.defeated:
            from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
            ledger=next((row for row in view.morr_protections if row.target_id==target and not row.dead),None)
            if ledger is not None:
                permission=MorrProfileHarmPermission(ledger,activation.activation_action_id+':last-rites')
            else:
                from towr.domain.pc_faith_journal_models import _actual_profile_disposition
                decision=_actual_profile_disposition(before,target)
        return LastRitesMinionDestruction(source,fact,injury,ProfileNpcType.MINION,
            living_profile_harm=permission,previous_defeat_decision=decision)
    from towr.domain.pc_oath_models import pc_oath_wound_options
    identifier=activation.activation_action_id+':last-rites:wound'
    options=pc_oath_wound_options(view,target)
    if type(injury) is CharacterInjuryState:
        from towr.domain.talent_actor_models import actor_acquired_talents
        from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
        wound=CharacterWoundRequest(identifier,injury,
            CharacterWoundType.PLAYER if policy is TargetInjuryPolicy.PLAYER else CharacterWoundType.CHAMPION,
            dice_modifiers=actor_wound_dice_modifiers(view,target,actor_acquired_talents(view,target)),
            negation_options=options)
    else:
        permission=None
        if injury.defeated:
            from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
            ledger=next((row for row in view.morr_protections if row.target_id==target and not row.dead),None)
            if ledger is None:raise ValueError('further Last Rites harm requires its actual living Profile permission')
            permission=MorrProfileHarmPermission(ledger,identifier)
        wound=ProfileWoundRequest(identifier,ProfileNpcType(policy.value),injury,target_id=target,
            negation_options=options,living_profile_harm=permission)
    return LastRitesWoundPreparation(source,fact,policy,wound)


@dataclass(frozen=True,slots=True)
class PcLastRitesWoundImpact:
    preparation:LastRitesWoundPreparation
    result:CharacterWoundLifecycleRollResult|ProfileWoundResult|FamiliarDestructionResult|None
    talisman_protection: TalismanProtectionRoll|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _canonical(self.preparation,LastRitesWoundPreparation)
        wound=self.preparation.wound
        if type(wound) is CharacterWoundRequest:
            if self.talisman_protection is not None:
                validate_talisman_protection(self.talisman_protection,wound.id,self.preparation.creature.actor_id,1)
                if self.talisman_protection.prevented:
                    if self.result is not None:raise ValueError('prevented Last Rites Wound cannot have effects')
                    return
            if type(self.result) is FamiliarDestructionResult:
                expected=CharacterWoundLifecycleRollRequest(wound.id+':lifecycle',self.preparation.creature.actor_id,wound)
                from towr.domain.familiar_wound_interception_models import validate_familiar_wound_interception
                validate_familiar_wound_interception(expected,self.result)
                return
            _canonical(self.result,CharacterWoundLifecycleRollResult)
            expected=CharacterWoundLifecycleRollRequest(wound.id+':lifecycle',
                self.preparation.creature.actor_id,wound)
            if not _same(self.result.source_request,expected):
                raise ValueError('Last Rites replaced its actual pending Character Wound/Fate source')
        else:
            if self.talisman_protection is not None:raise ValueError('profile protection belongs to its actual Wound result')
            validate_profile_wound_result_provenance(wound,self.result)

    @property
    def source(self):return self.preparation.source


@dataclass(frozen=True,slots=True)
class PcLastRitesPrayerEffect:
    effect:LastRitesConsecration|LastRitesMinionDestruction|PcLastRitesWoundImpact

    def __post_init__(self):
        if type(self.effect) not in (LastRitesConsecration,LastRitesMinionDestruction,PcLastRitesWoundImpact):
            raise TypeError('Last Rites requires its actual corpse, destruction or Wound effect')
        _canonical(self.effect,type(self.effect))

    @property
    def source(self):return self.effect.source


def execute_pc_last_rites_effect(before,action,rng:RandomSource,*,decisions:WoundDecisionProvider|None=None):
    """Resolve only this paid effect; no extra action and no corpse/Minion dice."""
    prepared=prepare_pc_last_rites(before,action)
    if type(prepared) is not LastRitesWoundPreparation:
        return PcLastRitesPrayerEffect(prepared)
    from towr.domain.pc_talisman_protection import pc_talisman_protection_decisions
    decisions=pc_talisman_protection_decisions(before,decisions)
    protection=None
    if type(prepared.wound) is CharacterWoundRequest:
        protection=roll_talisman_protection(prepared.wound.id,prepared.creature.actor_id,1,rng,decisions)
        if protection is not None and protection.prevented:
            return PcLastRitesPrayerEffect(PcLastRitesWoundImpact(prepared,None,talisman_protection=protection))
        from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle
        result=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest(
            prepared.wound.id+':lifecycle',prepared.creature.actor_id,prepared.wound),rng,decisions=decisions)
    else:
        from towr.rules.injury_resolution import resolve_profile_wound
        result=resolve_profile_wound(prepared.wound,rng,decisions=decisions)
    return PcLastRitesPrayerEffect(PcLastRitesWoundImpact(prepared,result,talisman_protection=protection))


def validate_pc_last_rites_effect(before,action,effect):
    _canonical(effect,PcLastRitesPrayerEffect)
    expected=prepare_pc_last_rites(before,action)
    actual=effect.effect.preparation if type(effect.effect) is PcLastRitesWoundImpact else effect.effect
    if not _same(actual,expected):
        raise ValueError('Last Rites changed its actual paid corpse/body/policy or complete GM source')
    if type(effect.effect) is PcLastRitesWoundImpact:
        from towr.domain.pc_talisman_models import actor_has_talisman
        from towr.domain.talisman_models import TalismanKind
        impact=effect.effect
        receipt=impact.talisman_protection or getattr(impact.result,'talisman_protection',None)
        if actor_has_talisman(before,impact.preparation.creature.actor_id,TalismanKind.PROTECTION)!=(receipt is not None):
            raise ValueError('Last Rites must retain actual item protection')
    if type(effect.effect) is PcLastRitesWoundImpact and type(effect.effect.result) is ProfileWoundResult:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        from towr.domain.pc_npc_wound_models import _first_wound
        definition=pc_actor_npc_snapshot(before,effect.effect.preparation.creature.actor_id).definition
        if _first_wound(effect.effect.result.state_change) and definition.id in (
                'pc-book-npc:dwarf_brewguard_warhammer','pc-book-npc:bestigor_massive_axe'):
            raise ValueError('Last Rites W1 requires its actual non-Attack focus/Glorious source owner')


def _effects(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    return tuple(proof for proof in state.history if type(proof) is PcPrayerEffectProof
        and type(proof.effect) is PcLastRitesPrayerEffect)


def pc_last_rites_wound_source(state,roll):
    for proof in reversed(_effects(state)):
        effect=proof.effect.effect
        if type(effect) is PcLastRitesWoundImpact and type(effect.result) is CharacterWoundLifecycleRollResult:
            if _same(effect.result,roll):return proof
    return None


def pc_last_rites_pending_actor(state):
    if state.pending_actor_id is None:return None
    target=state.pending_actor_id
    if state.pending_wound is not None:
        return target if pc_last_rites_wound_source(state,state.pending_wound) is not None else None
    if not state.pending:return None
    for proof in reversed(_effects(state)):
        if _acknowledged(state,proof.id,target):continue
        effect=proof.effect.effect
        if type(effect) is LastRitesMinionDestruction:
            if effect.creature.actor_id==target and _same(state.pending[0],effect.state.defeat_cause):return target
        elif type(effect) is PcLastRitesWoundImpact and type(effect.result) is ProfileWoundResult:
            if effect.preparation.creature.actor_id==target and _same(state.pending[0],effect.result.state_change):return target
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    for proof in reversed(state.history):
        if type(proof) is not PcWoundCompletionProof:continue
        completion=proof.completion
        if (completion.source_request.roll.source_request.target_id==target
                and pc_last_rites_wound_source(state,completion.source_request.roll) is not None
                and any(_same(state.pending,completion.follow_ups[index:])
                    for index in range(len(completion.follow_ups)))):return target
    return None


def _pending_effect(before,effect_id,target):
    if before.pending_wound is not None or not before.pending or before.pending_actor_id!=target:
        raise ValueError('Last Rites acknowledgement lacks its actual target-scoped pending source')
    proof=next((row for row in reversed(_effects(before)) if row.id==effect_id),None)
    if proof is None:raise ValueError('Last Rites acknowledgement lost its actual paid invocation')
    if _acknowledged(before,effect_id,target):
        raise ValueError('Last Rites cannot replay a consumed health/equipment acknowledgement')
    return proof


def _acknowledged(state,effect_id,target):
    return any(type(row) in (PcLastRitesMinionAck,PcLastRitesProfileAck)
        and row.effect_id==effect_id and row.target_id==target for row in state.history)


def _profile_decision(before,proof,result):
    if not result.state.defeated or not result.wounds_inflicted:return None
    from towr.domain.pc_actor_models import pc_companion
    target=proof.effect.effect.preparation.creature.actor_id
    if pc_companion(before,target) is not None:return None
    actor=proof.action.source_request.actor_id
    choices=(*(row for member in before.source.party for row in member.defeat_decisions),
        *before.source.npc_defeat_decisions)
    actual=next((row for row in choices if row.attacker_id==actor and row.target_id==target),None)
    if type(actual) is not MinionDefeatDecision or actual.gm_approved is not True:
        raise ValueError('Last Rites profile defeat requires its actual causer-approved GM disposition')
    return actual


@dataclass(frozen=True,slots=True)
class PcLastRitesMinionAck:
    source:PcMeleeState
    effect_id:str
    target_id:str
    cause:LastRitesMinionDestructionCause

    def __post_init__(self):
        _id(self.effect_id);_id(self.target_id)
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Last Rites ACK retains its actual before-frame')
        proof=_pending_effect(self.source,self.effect_id,self.target_id)
        actual=proof.effect.effect
        if (type(actual) is not LastRitesMinionDestruction or actual.creature.actor_id!=self.target_id
                or not _same(self.cause,actual.state.defeat_cause) or not _same(self.source.pending[0],self.cause)):
            raise ValueError('Last Rites destruction acknowledgement changed its actual paid cause')

    @property
    def id(self):return self.effect_id+':last-rites:minion-ack'


@dataclass(frozen=True,slots=True)
class PcLastRitesProfileAck:
    source:PcMeleeState
    effect_id:str
    target_id:str
    change:ProfileStateChangeRequest
    decision:MinionDefeatDecision|None

    def __post_init__(self):
        _id(self.effect_id);_id(self.target_id)
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Last Rites ACK retains its actual before-frame')
        proof=_pending_effect(self.source,self.effect_id,self.target_id)
        actual=proof.effect.effect
        if (type(actual) is not PcLastRitesWoundImpact or type(actual.result) is not ProfileWoundResult
                or actual.preparation.creature.actor_id!=self.target_id
                or not _same(self.change,actual.result.state_change)
                or not _same(self.source.pending[0],self.change)
                or not _same(self.decision,_profile_decision(self.source,proof,actual.result))):
            raise ValueError('Last Rites Profile acknowledgement changed its actual Wound/disposition')

    @property
    def id(self):return self.effect_id+':last-rites:profile-ack'


def expected_pc_last_rites_ack(state):
    if state.pending_wound is not None or not state.pending:return None
    target=state.pending_actor_id
    for proof in reversed(_effects(state)):
        if _acknowledged(state,proof.id,target):continue
        effect=proof.effect.effect
        if type(effect) is LastRitesMinionDestruction and effect.creature.actor_id==target:
            if _same(state.pending[0],effect.state.defeat_cause):
                return PcLastRitesMinionAck(state,proof.id,target,effect.state.defeat_cause)
        elif type(effect) is PcLastRitesWoundImpact and effect.preparation.creature.actor_id==target:
            if type(effect.result) is ProfileWoundResult and _same(state.pending[0],effect.result.state_change):
                return PcLastRitesProfileAck(state,proof.id,target,effect.result.state_change,
                    _profile_decision(state,proof,effect.result))
    return None


def validate_pc_last_rites_ack(before,proof):
    if type(proof) not in (PcLastRitesMinionAck,PcLastRitesProfileAck):
        raise TypeError('Last Rites requires its actual finite acknowledgement family')
    _canonical(proof,type(proof))
    expected=expected_pc_last_rites_ack(before)
    if (expected is None or proof.source is not before or type(proof) is not type(expected)
            or proof.effect_id!=expected.effect_id or proof.target_id!=expected.target_id
            or (type(proof) is PcLastRitesMinionAck and not _same(proof.cause,expected.cause))
            or (type(proof) is PcLastRitesProfileAck and not _same((proof.change,proof.decision),
                (expected.change,expected.decision)))):
        raise ValueError('Last Rites acknowledgement replaced its actual before-frame or source')


def pc_last_rites_profile_receipt(history,ack):
    """The actual non-Attack paid Wound preceding a target's one Profile ACK."""
    _canonical(ack,PcLastRitesProfileAck)
    if ack.source.history!=history:
        raise ValueError('Last Rites Profile source lost its actual paid prior history')
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    validate_pc_melee_source_types(ack.source.history,history)
    validate_pc_last_rites_ack(ack.source,ack)
    proof=_pending_effect(ack.source,ack.effect_id,ack.target_id)
    if proof.effect.effect.result.wounds_inflicted<1:
        raise ValueError('a negated Last Rites Wound cannot grant a first-Wound effect')
    return proof


def apply_pc_last_rites_effect(before,proof,updates):
    validate_pc_last_rites_effect(before,proof.action,proof.effect)
    effect=proof.effect.effect
    if type(effect) is LastRitesConsecration:return
    if type(effect) is LastRitesMinionDestruction:
        target=effect.creature.actor_id
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.faith_morr_last_rites_models import MorrLastRitesDestruction
        from towr.domain.faith_morr_death_models import append_morr_mortality
        view=MorrPhysicalView(before,updates)
        updates['morr_protections']=tuple(append_morr_mortality(row,MorrLastRitesDestruction(effect))
            if row.target_id==target else row for row in view.morr_protections)
        _put_injury(before,updates,target,effect.state)
        updates.update(pending=(effect.state.defeat_cause,),pending_actor_id=target)
        return
    target=effect.preparation.creature.actor_id;result=effect.result
    if result is None or type(result) is FamiliarDestructionResult:return
    if type(result) is CharacterWoundLifecycleRollResult:
        _put_injury(before,updates,target,result.wound_result.state)
        updates.update(pending=(),pending_wound=result,pending_actor_id=target)
    else:
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.faith_morr_death_models import append_morr_mortality,MorrProfileWound
        view=MorrPhysicalView(before,updates)
        updates['morr_protections']=tuple(append_morr_mortality(row,MorrProfileWound(target,
            effect.preparation.wound,result,_profile_decision(before,proof,result)))
            if row.target_id==target else row for row in view.morr_protections)
        _put_injury(before,updates,target,result.state)
        if result.wounds_inflicted:
            updates.update(pending=(result.state_change,),pending_actor_id=target)


def apply_pc_last_rites_ack(before,proof,updates):
    validate_pc_last_rites_ack(before,proof)
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update,pc_companion
    view=MorrPhysicalView(before,updates);target=proof.target_id
    enemy=pc_actor_npc_snapshot(view,target)
    if type(proof) is PcLastRitesMinionAck:
        from towr.domain.pc_minion_defeat_models import minion_defeat_equipment_snapshot
        changed=minion_defeat_equipment_snapshot(enemy)
        updates.update(pc_actor_npc_update(view,target,snapshot=changed))
        defeated=True
    else:
        defeated=proof.change.defeated
        injury=pc_last_rites_profile_aftermath(before,proof)
        updates.update(pc_actor_npc_update(view,target,injury=injury))
        protection=next((row for row in view.morr_protections if row.target_id==target),None)
        if protection is not None:
            from towr.domain.faith_morr_last_rites_models import MorrLastRitesProfileAftermath
            from towr.domain.faith_morr_death_models import append_morr_mortality
            protection=append_morr_mortality(protection,MorrLastRitesProfileAftermath(proof))
            updates['morr_protections']=tuple(protection if row.target_id==target else row for row in view.morr_protections)
    clock=updates.get('round_state',before.round_state)
    if (defeated and target in tuple(row.entity_id for row in clock.participants)
            and (clock.active_turn is None or clock.active_turn.actor_id!=target)
            and target not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)):
        clock=replace(clock,excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,target))
    updates.update(round_state=clock,pending=before.pending[1:])
    if not updates['pending']:updates['pending_actor_id']=None


def pc_last_rites_profile_aftermath(before,proof):
    """The actual Profile receipt owns only its existing printed Wound band."""
    validate_pc_last_rites_ack(before,proof)
    if type(proof) is not PcLastRitesProfileAck:raise TypeError('Profile aftermath requires its actual Wound ACK')
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_companion
    enemy=pc_actor_npc_snapshot(before,proof.target_id)
    if pc_companion(before,proof.target_id) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile_wound_injury
        return companion_profile_wound_injury(before,proof.target_id,proof.change)
    injury=enemy.state.injury
    if not proof.change.defeated:
        from towr.domain.pc_npc_wound_models import (
            official_profile_wound_state,elf_merchant_profile_wound_state,
            pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state,
        )
        for apply in (official_profile_wound_state,elf_merchant_profile_wound_state,
                pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state):
            injury=apply(enemy.definition,injury,proof.change)
    return injury


def pc_last_rites_consecrations(state,corpse:FaithCorpseFact):
    """Current same-owner observance, retaining each original actual corpse."""
    _canonical(corpse,FaithCorpseFact)
    actual=_corpse(state,corpse.corpse_id)
    if actual is None or not _same(actual,corpse):
        raise ValueError('native consecration query retains the actual declared corpse/death source')
    from towr.domain.pc_faith_models import actor_faith
    result=[]
    for proof in _effects(state):
        effect=proof.effect.effect
        if type(effect) is not LastRitesConsecration or effect.corpse.corpse_id!=corpse.corpse_id:continue
        owner=actor_faith(state,effect.source.activation.actor_id)
        if owner is None:raise ValueError('corpse consecration lost its actual original Faith owner')
        result.append(replace(effect,source=replace(effect.source,observance=owner.observance)))
    values=tuple(result)
    corpse_necromancy_permitted(corpse,values)
    return values


def pc_last_rites_necromancy_permitted(state,corpse):
    return corpse_necromancy_permitted(corpse,pc_last_rites_consecrations(state,corpse))


def pc_last_rites_minion_source(state,target,cause):
    """The one complete actual paid invocation behind this direct cause."""
    _canonical(cause,LastRitesMinionDestructionCause)
    matches=tuple(proof for proof in _effects(state)
        if type(proof.effect.effect) is LastRitesMinionDestruction
        and proof.effect.effect.creature.actor_id==target
        and _same(proof.effect.effect.state.defeat_cause,cause))
    if len(matches)!=1:raise ValueError('Last Rites destruction lost its one actual paid native source')
    proof=matches[0]
    validate_pc_last_rites_effect(proof.action.source_request.source,proof.action,proof.effect)
    return proof


def validate_pc_last_rites_minion_equipment(state,target,cause)->bool:
    """Authenticate destruction and its one later availability ACK.

    The common NPC equipment owner uses the returned acknowledgement flag;
    no Attack, Wound or item replacement is manufactured for this Prayer.
    """
    proof=pc_last_rites_minion_source(state,target,cause)
    actual=proof.effect.effect
    from towr.domain.pc_actor_models import pc_actor_injury
    expected_body=actual.state
    ledger=next((row for row in state.morr_protections if row.target_id==target),None)
    if ledger is not None:
        from towr.domain.faith_morr_last_rites_models import MorrLastRitesDestruction
        if not any(type(row) is MorrLastRitesDestruction and _same(row.destruction,actual) for row in ledger.entries):
            raise ValueError('Last Rites equipment lost its actual protected direct fatal cause')
        expected_body=ledger.state
    if not _same(pc_actor_injury(state,target),expected_body):
        raise ValueError('Last Rites destruction changed health after its actual non-Wound source')
    acknowledgements=tuple(row for row in state.history if type(row) is PcLastRitesMinionAck
        and row.effect_id==proof.id and row.target_id==target)
    if len(acknowledgements)>1:raise ValueError('Last Rites destruction cannot repeat its equipment acknowledgement')
    for ack in acknowledgements:
        _canonical(ack,PcLastRitesMinionAck)
        if not _same(ack.cause,cause):raise ValueError('Last Rites acknowledgement changed its actual destruction cause')
    expected=int(not acknowledgements)
    if state.pending.count(cause)!=expected or expected and state.pending_actor_id!=target:
        raise ValueError('Last Rites destruction must await exactly one real source-bound acknowledgement')
    return target in pc_last_rites_cleared_actor_ids(state)


def pc_last_rites_cleared_actor_ids(state)->tuple[str,...]:
    """Earlier real cleanup remains effective through later protected harm."""
    if not getattr(state,'faith_actors',()):return ()
    actors=[];seen=set()
    for ack in state.history:
        if type(ack) is not PcLastRitesMinionAck:continue
        _canonical(ack,PcLastRitesMinionAck)
        if ack.id in seen:raise ValueError('Last Rites cannot replay an earlier equipment acknowledgement')
        seen.add(ack.id)
        if ack.target_id not in actors:actors.append(ack.target_id)
    return tuple(actors)


def validate_pc_last_rites_companion_equipment(state,row):
    """An actual retained body loses availability from its paid source only."""
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    target=row.snapshot.state.actor_id
    cause=row.snapshot.state.injury.defeat_cause
    if type(cause) is LastRitesMinionDestructionCause:
        paid=pc_last_rites_minion_source(state,target,cause)
        cleared=validate_pc_last_rites_minion_equipment(state,target,cause)
        prior=pc_actor_npc_snapshot(paid.action.source_request.source,target)
        expected=(False,()) if cleared else (prior.state.wields_weapon,prior.state.available_attack_ids)
    elif target in pc_last_rites_cleared_actor_ids(state):expected=(False,())
    else:return
    if (row.snapshot.state.wields_weapon,row.snapshot.state.available_attack_ids)!=expected:
        raise ValueError('Last Rites companion availability lost its actual paid source or equipment ACK')

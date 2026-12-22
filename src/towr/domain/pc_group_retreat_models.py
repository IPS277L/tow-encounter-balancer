"""Native group Retreat, PG1.4 V120; declared GM facts and actual pursuit."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.retreat_models import (
    RetreatAlternativePrice,RetreatMarginalChoice,RetreatMarginalDecision,
    GroupRetreatDeclaration,RetreatAlternativePriceDecision,RetreatAlternativePriceResolutionResult,
    RetreatEscapeAttempt,RetreatEscapeMethod,RetreatEscapeOutcome,RetreatEscapeResult,
    RetreatPursuitResolutionRequest,RetreatPursuitResolutionResult,RetreatRearGuardResult,
    RunForYourLivesComplicationRollChoice,RunForYourLivesComplicationRollDecision,
    RunForYourLivesResolutionRequest,RunForYourLivesResolutionResult,
    _escape_test_succeeded,_escape_test_is_marginal,_pursuit_rule_ids,_validate_retreat_timing,
)
from towr.domain.pc_platter_models import PlatterArrivalSource
from towr.domain.turn_models import CombatSide,CombatTurnParticipant

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcFateDecline
    from towr.domain.fate_models import FateTacticalRetreatSpendResult,FateGloriousSpendResult
    from towr.domain.retreat_materiel_price_models import RetreatMaterielPriceApplicationResult
    from towr.domain.test_models import TestRequest,TestResult
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleRollResult
    from towr.domain.wound_interception_models import DeferredCharacterWound
    from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
    from towr.domain.talisman_protection_models import TalismanProtectionRoll


def _id(value):
    if type(value) is not str or not value.strip():raise ValueError('Retreat requires an actual nonempty identifier')


def _ids(values):
    if type(values) is not tuple or len(set(values))!=len(values):raise ValueError('Retreat needs distinct ordered identifiers')
    for value in values:_id(value)


@dataclass(frozen=True,slots=True)
class PcRetreatEscapeChoice:
    actor_id:str
    opponent_id:str|None=None
    lore_id:str|None=None
    lore_approval_id:str|None=None
    marginal_choice:RetreatMarginalChoice=RetreatMarginalChoice.CONTINUE_WITHOUT_COMPLICATION
    complication_id:str|None=None
    opponent_arrival:PlatterArrivalSource|None=None
    opponent_watch_call_id:str|None=None
    opponent_watch_reinforcement_id:str|None=None

    def __post_init__(self):
        _id(self.actor_id)
        if self.opponent_id is not None:_id(self.opponent_id)
        if self.opponent_arrival is not None:
            if type(self.opponent_arrival) is not PlatterArrivalSource:raise TypeError('Retreat opponent must retain actual arrival source')
            replace(self.opponent_arrival)
        if self.opponent_watch_call_id is not None:
            _id(self.opponent_watch_call_id);_id(self.opponent_watch_reinforcement_id)
        elif self.opponent_watch_reinforcement_id is not None:raise ValueError('Watch opponent needs actual declared call')
        opponents=(self.opponent_id,self.opponent_arrival,self.opponent_watch_call_id)
        if sum(value is not None for value in opponents)>1:raise ValueError('Retreat permits one actual opposing pursuer')
        if self.lore_id is not None:
            _id(self.lore_id);_id(self.lore_approval_id)
            if any(value is not None for value in opponents):raise ValueError('automatic Lore escape cannot be opposed')
        elif self.lore_approval_id is not None:raise ValueError('Lore approval belongs to actual Lore')
        RetreatMarginalDecision(self.marginal_choice,self.complication_id)


@dataclass(frozen=True,slots=True)
class PcRetreatAllyFate:
    actor_id:str
    outcome_id:str

    def __post_init__(self):_id(self.actor_id);_id(self.outcome_id)


@dataclass(frozen=True,slots=True)
class PcGroupRetreatDeclaration:
    id:str
    gm_confirmation_id:str
    round_number:int
    initiator_id:str
    consenting_pc_ids:tuple[str,...]
    pursuer_ids:tuple[str,...]=()
    escape_choices:tuple[PcRetreatEscapeChoice,...]=()
    rearguard_id:str|None=None
    alternative_price:RetreatAlternativePrice|None=None
    price_actor_id:str|None=None
    valuable_weapon_id:str|None=None
    misfortune_id:str|None=None
    roll_multiple_complications:bool=False
    ally_fates:tuple[PcRetreatAllyFate,...]=()
    arrival_pursuers:tuple[PlatterArrivalSource,...]=()
    watch_call_ids:tuple[str,...]=()

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.initiator_id):_id(value)
        if type(self.round_number) is not int or self.round_number<1:raise ValueError('Retreat needs its actual round')
        if type(self.roll_multiple_complications) is not bool:raise TypeError('Retreat complication roll needs exact GM choice')
        for ids in (self.consenting_pc_ids,self.pursuer_ids,self.watch_call_ids):_ids(ids)
        if self.initiator_id not in self.consenting_pc_ids:raise ValueError('Retreat initiator must consent')
        if self.rearguard_id is not None and self.rearguard_id not in self.consenting_pc_ids:
            raise ValueError('Retreat rearguard must be a consenting PC')
        for rows,kind in ((self.escape_choices,PcRetreatEscapeChoice),(self.ally_fates,PcRetreatAllyFate),(self.arrival_pursuers,PlatterArrivalSource)):
            if type(rows) is not tuple or any(type(row) is not kind for row in rows) or len(set(rows))!=len(rows):
                raise TypeError('Retreat declaration needs distinct exact immutable source rows')
            for row in rows:replace(row)
        for rows in (self.escape_choices,self.ally_fates):_ids(tuple(row.actor_id for row in rows))
        if any(row.actor_id not in self.consenting_pc_ids or row.opponent_id is not None and row.opponent_id not in self.pursuer_ids
               or row.opponent_arrival is not None and row.opponent_arrival not in self.arrival_pursuers
               or row.opponent_watch_call_id is not None and row.opponent_watch_call_id not in self.watch_call_ids
               for row in self.escape_choices):raise ValueError('Retreat escape needs its actual PC and declared pursuing opposition')
        if self.alternative_price is not None and type(self.alternative_price) is not RetreatAlternativePrice:
            raise TypeError('Retreat price must retain its exact book choice')
        price=self.alternative_price
        if price in (RetreatAlternativePrice.BLOOD,RetreatAlternativePrice.MATERIEL):
            if self.price_actor_id not in self.consenting_pc_ids:raise ValueError('Retreat price requires its actual PC')
        elif self.price_actor_id is not None:raise ValueError('this Retreat price has no PC target')
        if price is RetreatAlternativePrice.MATERIEL:_id(self.valuable_weapon_id)
        elif self.valuable_weapon_id is not None:raise ValueError('valuable weapon belongs to actual Materiel price')
        if price is RetreatAlternativePrice.MISFORTUNE:_id(self.misfortune_id)
        elif self.misfortune_id is not None:raise ValueError('GM opportunity belongs to actual Misfortune price')


def validate_group_retreat_scene(scene,pc_ids,npc_ally_ids,opposition_ids,max_rounds,descriptions=None):
    row=scene.group_retreat if scene is not None else None
    if row is None:return
    if type(row) is not PcGroupRetreatDeclaration:raise TypeError('Retreat requires exact GM declaration')
    replace(row)
    if set(row.consenting_pc_ids)!=set(pc_ids) or row.round_number>max_rounds:
        raise ValueError('Retreat needs unanimous source PC consent and existing battle round')
    if not set(row.pursuer_ids)<=set(opposition_ids) or not {fact.actor_id for fact in row.ally_fates}<=set(npc_ally_ids):
        raise ValueError('Retreat pursuers and NPC escort fates must refer to actual scene sides')
    all_ids=(*pc_ids,*npc_ally_ids,*opposition_ids)
    for arrival in row.arrival_pursuers:arrival.validate_scene(scene,all_ids)
    watch_calls={call.id:call for call in scene.whistleblower_calls if call.actor_id in opposition_ids}
    if not set(row.watch_call_ids)<=set(watch_calls):
        raise ValueError('Retreat requires its actual declared opposing Watch call')
    for choice in row.escape_choices:
        if choice.opponent_watch_call_id is not None and choice.opponent_watch_reinforcement_id not in {
                item.id for item in watch_calls[choice.opponent_watch_call_id].reinforcements}:
            raise ValueError('Retreat requires the actual declared Watch reinforcement')
    if descriptions is not None:
        from towr.domain.talent_actor_models import pc_talent_owner_facts
        from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
        for choice in row.escape_choices:
            if choice.lore_id is not None:
                owner=pc_talent_owner_facts(descriptions[choice.actor_id])
                if owner is None or choice.lore_id not in {lore.id for lore in owner.lores}:
                    raise ValueError('Retreat automatic success requires actual PC Lore')
        if row.valuable_weapon_id is not None:
            inventory=initial_pc_weapon_inventory(descriptions[row.price_actor_id])
            if row.valuable_weapon_id not in {item.id for item in inventory.items}:
                raise ValueError('Retreat Materiel needs the declared valuable physical weapon')


def _declared(state):
    scene=state.source.battlefield
    return None if scene is None else getattr(scene,'group_retreat',None)


def _actual_events(state):
    return tuple(row for row in state.history if type(row) in (PcRetreatCoverProof,PcGroupRetreatProof))


def retreat_departed_pc_ids(state):
    if _declared(state) is None:return ()
    proof=next((event for event in state.history if type(event) is PcGroupRetreatProof),None)
    return () if proof is None else proof.departed_pc_ids


def group_retreat_completed(state):
    return _declared(state) is not None and any(type(event) is PcGroupRetreatProof for event in state.history)


def _available(state):
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
    from towr.domain.pc_beast_command_models import pc_beast_departed_actor_ids
    excluded=(*pc_justice_defeated_actor_ids(state),*rift_departed_actor_ids(state),*pc_beast_departed_actor_ids(state))
    return tuple(member.actor_id for member in state.party if not member.injury.dead and member.actor_id not in excluded)


def _cover_request(state):
    fact=_declared(state)
    if fact is None or state.round_state.round_number!=fact.round_number or state.round_state.active_turn is not None:
        return None
    if state.round_state.round_complete or not state.live_party or not state.live_enemies:return None
    if _actual_events(state):return None
    try:_validate_retreat_timing(state.round_state)
    except ValueError:return None
    ids=_available(state)
    if not ids:return None
    from towr.domain.pc_gullet_models import gullet_containment
    if any(gullet_containment(state,actor) is not None for actor in ids):return None
    actor=fact.initiator_id if fact.initiator_id in ids else ids[0]
    return GroupRetreatDeclaration(f'{state.source.id}:{fact.id}',state.source.id,actor,ids,ids,state.round_state)


def _cover_result(state,source):
    from towr.domain.fate_models import FateTacticalRetreatSpendRequest,prepare_retreat_alternative_price
    from towr.rules.fate_resolution import spend_fate_for_tactical_retreat
    from towr.rules.retreat_resolution import resolve_retreat_alternative_price
    fact=_declared(state)
    choices=tuple(member.fate for member in state.party if member.actor_id in source.player_character_ids and member.fate.can_spend)
    if choices:
        rearguard=next((fate for fate in choices if fate.actor_id==fact.rearguard_id),choices[0])
        return spend_fate_for_tactical_retreat(FateTacticalRetreatSpendRequest(source.id+':rearguard',rearguard,source))
    if fact.alternative_price is None:return None
    if fact.price_actor_id is not None and fact.price_actor_id not in source.player_character_ids:return None
    if fact.alternative_price is RetreatAlternativePrice.MATERIEL:
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        item=state.participant(fact.price_actor_id).weapon_inventory.item(fact.valuable_weapon_id)
        if item.location not in (WeaponItemLocation.CARRIED,WeaponItemLocation.HELD):return None
    request=prepare_retreat_alternative_price(request_id=source.id+':price',retreat=source,
        fate_states=tuple(state.participant(actor).fate for actor in source.player_character_ids))
    return resolve_retreat_alternative_price(request,RetreatAlternativePriceDecision(source.id+':price-choice',fact.alternative_price))


def _materiel_price(state,cover):
    from towr.domain.inventory_models import CarriedInventoryState,TrappingSnapshot
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.retreat_materiel_price_models import RetreatMaterielPriceInventoryRequest
    from towr.rules.retreat_materiel_price_resolution import apply_retreat_materiel_price
    fact=_declared(state)
    actor=fact.price_actor_id
    inventory=state.participant(actor).weapon_inventory
    carried=CarriedInventoryState(actor,tuple(TrappingSnapshot(item.id,item.kind.value,actor,item.id==fact.valuable_weapon_id)
        for item in inventory.items if item.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED)))
    return apply_retreat_materiel_price(RetreatMaterielPriceInventoryRequest(cover.request_id+':materiel',cover,
        actor,fact.valuable_weapon_id,carried))


def _blood_request(state,cover):
    from towr.domain.retreat_blood_price_models import RetreatBloodPriceWoundRequest,_wound_lifecycle_request
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_oath_models import pc_oath_wound_options
    actor=_declared(state).price_actor_id
    return _wound_lifecycle_request(RetreatBloodPriceWoundRequest(cover.request_id+':blood',cover,
        actor,state.participant(actor).injury,actor_wound_dice_modifiers(state,actor,actor_acquired_talents(state,actor)),
        pc_oath_wound_options(state,actor)))


@dataclass(frozen=True,slots=True)
class PcRetreatBloodPrice:
    request:CharacterWoundLifecycleRollRequest
    result:CharacterWoundLifecycleRollResult|DeferredCharacterWound|FamiliarDestructionResult|None
    talisman_protection:TalismanProtectionRoll|None=None

    @property
    def pending_character_wound(self):
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult
        return self.result if type(self.result) is CharacterWoundLifecycleRollResult else None

    @property
    def deferred_character_wound(self):
        from towr.domain.wound_interception_models import DeferredCharacterWound
        return self.result if type(self.result) is DeferredCharacterWound else None

    @property
    def character_wound(self):
        return None if self.pending_character_wound is None else self.pending_character_wound.wound_result


def _validate_blood(state,cover,price):
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollResult
    from towr.domain.wound_interception_models import DeferredCharacterWound
    from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
    from towr.domain.pc_talisman_models import actor_has_talisman
    from towr.domain.talisman_models import TalismanKind
    from towr.domain.talisman_protection_models import validate_talisman_protection
    from towr.domain.pc_familiar_wound_models import PcFamiliarWoundDecisions
    from towr.domain.pc_martyr_models import PcMartyrDecisions
    from towr.domain.faith_prayer_test_models import _same
    request=_blood_request(state,cover)
    if type(price) is not PcRetreatBloodPrice or not _same(price.request,request):raise ValueError('Retreat blood price changed actual Wound')
    active=actor_has_talisman(state,request.target_id,TalismanKind.PROTECTION)
    if active!=(price.talisman_protection is not None):raise ValueError('Retreat blood price needs actual Talisman source')
    if active:
        validate_talisman_protection(price.talisman_protection,request.wound.id,request.target_id,1)
        if price.talisman_protection.prevented:
            if price.result is not None:raise ValueError('protected Retreat blood price cannot inflict another Wound')
            return
    familiar=PcFamiliarWoundDecisions(state,None).intercept_familiar_wound(request=request)
    if familiar is not None:
        if not _same(price.result,familiar):raise ValueError('Retreat blood price lost actual Familiar interception')
    elif PcMartyrDecisions(state,None).defer_character_wound(request=request):
        if not _same(price.result,DeferredCharacterWound(request)):raise ValueError('Retreat blood price lost actual Martyr obligation')
    elif (type(price.result) is not CharacterWoundLifecycleRollResult or not _same(price.result.source_request,request)
            or not _same(price.result,replace(price.result))):
        raise ValueError('Retreat blood price changed actual Wound lifecycle result')


def _roll_blood(state,cover,rng,decisions):
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    from towr.domain.talisman_protection_models import roll_talisman_protection
    from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle
    request=_blood_request(state,cover)
    decisions=pc_martyr_decisions(state,decisions)
    talisman=roll_talisman_protection(request.wound.id,request.target_id,1,rng,decisions)
    roll=None if talisman is not None and talisman.prevented else roll_character_wound_lifecycle(request,rng,decisions=decisions)
    return PcRetreatBloodPrice(request,roll,talisman)


@dataclass(frozen=True,slots=True)
class PcRetreatCoverProof:
    source:PcMeleeState
    funding:FateTacticalRetreatSpendResult|RetreatAlternativePriceResolutionResult
    blood:PcRetreatBloodPrice|None=None
    materiel:RetreatMaterielPriceApplicationResult|None=None
    misfortune_id:str|None=None

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.fate_models import FateTacticalRetreatSpendResult
        from towr.domain.faith_prayer_test_models import _same
        if type(self.source) is not PcMeleeState:raise TypeError('Retreat cover must retain exact native source')
        request=_cover_request(self.source)
        if request is None:raise ValueError('Retreat cover has no actual legal declaration window')
        funding=_cover_result(self.source,request)
        if funding is None or not _same(self.funding,funding):raise ValueError('Retreat cover changed actual Fate or GM price')
        if type(funding) is FateTacticalRetreatSpendResult:
            if any(row is not None for row in (self.blood,self.materiel,self.misfortune_id)):
                raise ValueError('Fate-funded Retreat cannot inflict an alternative price')
        else:
            fact=_declared(self.source)
            price=funding.decision.price
            if (self.blood is not None)!=(price is RetreatAlternativePrice.BLOOD) or (
                    self.materiel is not None)!=(price is RetreatAlternativePrice.MATERIEL) or (
                    self.misfortune_id is not None)!=(price is RetreatAlternativePrice.MISFORTUNE):
                raise ValueError('Retreat must retain exactly its selected alternative price')
            if self.blood is not None:_validate_blood(self.source,funding,self.blood)
            if self.materiel is not None and not _same(self.materiel,_materiel_price(self.source,funding)):
                raise ValueError('Retreat changed its actual valuable dropped item')
            if self.misfortune_id is not None and self.misfortune_id!=fact.misfortune_id:
                raise ValueError('Retreat misfortune changed its GM opportunity')

    @property
    def cover(self):
        from towr.domain.fate_models import FateTacticalRetreatSpendResult
        return self.funding.retreat_result if type(self.funding) is FateTacticalRetreatSpendResult else self.funding

    @property
    def id(self):return self.cover.request_id+':cover'

    @property
    def actor_id(self):return self.materiel.owner_actor_id if self.materiel is not None else None

    @property
    def result(self):return self.blood

    @property
    def applied_rule_ids(self):return self.funding.applied_rule_ids

    @property
    def weapon_drop(self):
        if self.materiel is None:return None
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon,_ground
        actor=self.materiel.owner_actor_id
        return PcBriarrootDroppedWeapon(actor,self.materiel.dropped_trapping.id,_ground(self.source,actor))

    @property
    def battlefield(self):
        from towr.domain.pc_briarroot_weapon_models import _add_marker
        drop=self.weapon_drop
        return self.source.battlefield if drop is None else _add_marker(self.source.battlefield,drop)


def _build_cover(state,rng,decisions):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    before=canonical_pc_bound_frame(state)
    request=_cover_request(before)
    funding=_cover_result(before,request)
    if funding is None:return None
    if type(funding) is not RetreatAlternativePriceResolutionResult:return PcRetreatCoverProof(before,funding)
    price=funding.decision.price
    return PcRetreatCoverProof(before,funding,
        blood=_roll_blood(before,funding,rng,decisions) if price is RetreatAlternativePrice.BLOOD else None,
        materiel=_materiel_price(before,funding) if price is RetreatAlternativePrice.MATERIEL else None,
        misfortune_id=_declared(before).misfortune_id if price is RetreatAlternativePrice.MISFORTUNE else None)


def _project_cover(state,proof):
    from towr.domain.fate_models import FateTacticalRetreatSpendResult
    from towr.domain.pc_melee_result_models import _party_update
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.pc_briarroot_weapon_models import _set_item
    updates={}
    if type(proof.funding) is FateTacticalRetreatSpendResult:
        updates['party']=_party_update(state,proof.funding.state.actor_id,fate=proof.funding.state)
    elif proof.blood is not None:
        price=proof.blood;actor=price.request.target_id
        if price.pending_character_wound is not None:
            roll=price.pending_character_wound
            updates.update(party=_party_update(state,actor,injury=roll.wound_result.state),pending_wound=roll,pending_actor_id=actor)
        elif price.deferred_character_wound is not None:
            updates.update(pending=(price.deferred_character_wound,),pending_actor_id=actor)
    elif proof.materiel is not None:
        drop=proof.weapon_drop
        inventory=state.participant(drop.owner_id).weapon_inventory
        item=inventory.item(drop.weapon_id)
        inventory=inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
        updates.update(party=_party_update(state,drop.owner_id,weapon_inventory=inventory),
            briarroot_dropped_weapons=_set_item(state.briarroot_dropped_weapons,drop),battlefield=proof.battlefield)
        from towr.domain._pc_projection_common import _inventory_conditions
        updates=_inventory_conditions(state,updates)
    return updates


def _current_cover(state):
    events=_actual_events(state)
    return events[0] if len(events)==1 and type(events[0]) is PcRetreatCoverProof else None


def _actual_pursuers(state):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
    fact=_declared(state)
    active=set(pc_combatant_actor_ids(state,CombatSide.OPPOSITION))
    # Pursuit is a GM decision, and physical arrivals may not yet have a turn
    # in the current round. Retain them only if admitted by their actual source.
    candidates=(*fact.pursuer_ids,*(value for row in fact.arrival_pursuers if (value:=row.actor(state)) is not None),
        *(arrival.actor_id for entry in state.history if type(entry) is PcWhistleblowerArrivalProof
            and entry.signal.call.id in fact.watch_call_ids for arrival in entry.arrivals))
    return tuple(dict.fromkeys(actor for actor in candidates if actor in active))


def _escape_choice(state,actor):
    return next((row for row in _declared(state).escape_choices if row.actor_id==actor),PcRetreatEscapeChoice(actor))


def _retreat_athletics(state,actor,identifier):
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.test_models import Skill
    if actor in state.source.pc_activation_order:
        return _social_test(state,actor,identifier,Skill.ATHLETICS,None)
    from towr.domain.pc_actor_models import pc_companion,pc_actor_npc_snapshot
    from towr.domain.pc_companion_effect_models import companion_profile
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.pc_distraction_models import distract_skill_profile
    companion=pc_companion(state,actor)
    summon=pc_summon(state,actor)
    source=(companion_profile(state,actor) if companion is not None else summon.source.profile if summon is not None
        else pc_npc_creature_source(state,actor))
    if source is not None:
        profile=distract_skill_profile(source,Skill.ATHLETICS)
    else:
        snapshot=pc_actor_npc_snapshot(state,actor)
        protection=next((row for row in snapshot.definition.protection if row.skill is Skill.ATHLETICS),None)
        if protection is None:raise ValueError('Retreat opponent requires actual Athletics source')
        profile=protection.test_profile
    return _social_test(state,actor,identifier,Skill.ATHLETICS,None,profile_override=profile)


def _retreat_attempt(state,cover,actor,pursuers):
    from towr.domain.test_models import Skill,OpposedTestRequest
    from towr.domain.pc_whistleblower_models import WHISTLEBLOWER_RETREAT_RULE_ID,whistleblower_grim_pursuers
    from towr.domain.test_models import QualityModifier,TestQuality
    fact=_escape_choice(state,actor)
    if fact.lore_id is not None:
        return RetreatEscapeAttempt(actor,RetreatEscapeMethod.LORE_AUTOMATIC_SUCCESS,
            lore_id=fact.lore_id,automatic_success_approval_id=fact.lore_approval_id)
    identifier=cover.request_id+':escape:'+actor
    opponent=fact.opponent_id
    if fact.opponent_arrival is not None:
        opponent=fact.opponent_arrival.actor(state)
    elif fact.opponent_watch_call_id is not None:
        from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
        opponent=next((arrival.actor_id for event in state.history if type(event) is PcWhistleblowerArrivalProof
            and event.signal.call.id==fact.opponent_watch_call_id for arrival in event.arrivals
            if arrival.spec.id==fact.opponent_watch_reinforcement_id),None)
    if opponent not in pursuers:opponent=None
    test=_retreat_athletics(state,actor,identifier+':athletics')
    if whistleblower_grim_pursuers(state,(() if not pursuers else (opponent,) if opponent else pursuers)):
        test=replace(test,quality_modifiers=(*test.quality_modifiers,
            QualityModifier(WHISTLEBLOWER_RETREAT_RULE_ID,TestQuality.GRIM)))
    from towr.domain.pc_oath_models import prepare_pc_honour_test
    test=prepare_pc_honour_test(state,actor,test)
    if opponent is None:return RetreatEscapeAttempt(actor,RetreatEscapeMethod.ATHLETICS_TEST,test,Skill.ATHLETICS)
    other=_retreat_athletics(state,opponent,identifier+':opposition:'+opponent)
    other=prepare_pc_honour_test(state,opponent,other)
    from towr.domain.pc_scrutiny_models import _scrutiny_tie_break
    tie=_scrutiny_tie_break(state,actor,opponent,initiator_skill=Skill.ATHLETICS,opponent_skill=Skill.ATHLETICS)
    return RetreatEscapeAttempt(actor,RetreatEscapeMethod.OPPOSED_ATHLETICS_TEST,
        OpposedTestRequest(identifier,test,other,tie),Skill.ATHLETICS,opponent)


def _marginal(state,attempt,result):
    if result is None or not _escape_test_succeeded(result) or not _escape_test_is_marginal(result):return None
    fact=_escape_choice(state,attempt.actor_id)
    return RetreatMarginalDecision(fact.marginal_choice,fact.complication_id)


def _escaped(state,attempt,rolled):
    if rolled is None:return RetreatEscapeResult(attempt,None,None,RetreatEscapeOutcome.AUTOMATIC_SUCCESS)
    marginal=_marginal(state,attempt,rolled)
    failed=not _escape_test_succeeded(rolled) or marginal is not None and marginal.choice is RetreatMarginalChoice.CHOOSE_FAILURE
    return RetreatEscapeResult(attempt,rolled,marginal,RetreatEscapeOutcome.FAILURE if failed else RetreatEscapeOutcome.SUCCESS)


def _retreat_test_updates(state,updates,actor,request,roll,decline=None,glorious=None):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_oath_models import advance_oath_test_resources
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.test_models import Skill
    view=MorrPhysicalView(state,updates)
    effective=project_distract_test(view,updates,actor,Skill.ATHLETICS,request,roll,decline,glorious)
    updates.update(advance_oath_test_resources(MorrPhysicalView(state,updates),actor,effective,roll))
    updates['magic_modifiers']=consume_magic_modifiers(view.magic_modifiers,roll)
    return effective


def _retreat_pursuit(state,current,rng=None,decisions=None,retained=None):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.test_models import Skill,OpposedTestResult,OpposedTestRequest
    from towr.engine.pc_test_execution import resolve_pc_test
    from towr.rules.test_resolution import resolve_test
    from towr.rules.opposed_test import complete_opposed_test
    from towr.domain.faith_prayer_test_models import _same
    cover=current.cover
    ids=tuple(actor for actor in cover.covered_player_character_ids if actor in _available(state))
    unavailable=tuple(actor for actor in cover.covered_player_character_ids if actor not in ids)
    pursuers=_actual_pursuers(state) if ids else ()
    updates={};attempts=[];results=[];fates=[];first_tests=[]
    rows=() if retained is None else retained.pursuit.escape_results
    receipts=() if retained is None else retained.fates
    for index,actor in enumerate(ids if pursuers else ()):
        view=MorrPhysicalView(state,updates)
        attempt=_retreat_attempt(view,cover,actor,pursuers)
        if attempt.method is RetreatEscapeMethod.LORE_AUTOMATIC_SUCCESS:
            if retained is not None and (index>=len(rows) or not _same(rows[index],_escaped(view,attempt,None))):
                raise ValueError('Retreat changed its actual Lore permission')
            attempts.append(attempt);results.append(_escaped(view,attempt,None));continue
        base=attempt.test.initiator if type(attempt.test) is OpposedTestRequest else attempt.test
        if retained is None:
            first,decline,glorious,effective=resolve_pc_test(view,actor,Skill.ATHLETICS,base,rng,decisions)
        else:
            if index>=len(rows) or len(fates)>=len(receipts):raise ValueError('Retreat omitted actual Athletics')
            first=rows[index].test_result
            if type(first) is OpposedTestResult:first=first.initiator
            decline,glorious=receipts[len(fates)]
        effective=_retreat_test_updates(state,updates,actor,base,first,decline,glorious)
        fates.append((decline,glorious))
        first_tests.append((actor,effective,first))
        if type(attempt.test) is OpposedTestRequest:
            opponent=attempt.opposing_enemy_id
            opposing=attempt.test.opponent
            view=MorrPhysicalView(state,updates)
            if retained is None:
                second=resolve_test(opposing,rng,decisions=decisions)
            else:second=rows[index].test_result.opponent
            _retreat_test_updates(state,updates,opponent,opposing,second)
            first_tests.append((opponent,opposing,second))
            effective_opposed=replace(attempt.test,initiator=effective)
            attempt=replace(attempt,test=effective_opposed)
            actual=complete_opposed_test(effective_opposed,first,second)
        else:
            attempt=replace(attempt,test=effective)
            actual=first
        attempts.append(attempt);results.append(_escaped(view,attempt,actual))
    request=RetreatPursuitResolutionRequest(cover.request_id+':pursuit',cover,pursuers,tuple(attempts),
        unavailable_actor_ids=unavailable,pursuit_round_state=state.round_state,additional_pursuers=tuple(
            CombatTurnParticipant(actor,CombatSide.OPPOSITION) for actor in pursuers
            if actor not in {row.entity_id for row in state.round_state.participants}))
    results=tuple(results)
    failed=tuple(row.attempt.actor_id for row in results if not row.succeeded)
    complications=tuple(row for row in results if row.complication_id is not None)
    pursuit=RetreatPursuitResolutionResult(request.id,request.rule_id,request,request.is_pursued,results,
        failed,tuple(row.attempt.actor_id for row in complications),tuple(row.complication_id for row in complications),
        len(failed),not failed and len(complications)>=2,_pursuit_rule_ids(request,results))
    return pursuit,tuple(fates),tuple(first_tests),updates,ids


def _table_request(state,pursuit):
    decision=None
    if pursuit.complication_table_roll_option_available:
        choice=RunForYourLivesComplicationRollChoice.ROLL if _declared(state).roll_multiple_complications else RunForYourLivesComplicationRollChoice.DO_NOT_ROLL
        decision=RunForYourLivesComplicationRollDecision(pursuit.request_id+':complications',choice)
    return RunForYourLivesResolutionRequest(pursuit.request_id+':run-for-your-lives',pursuit,decision)


@dataclass(frozen=True,slots=True)
class PcGroupRetreatProof:
    source:PcMeleeState
    pursuit:RetreatPursuitResolutionResult
    table:RunForYourLivesResolutionResult
    fates:tuple[tuple[PcFateDecline|None,FateGloriousSpendResult|None],...]
    tests:tuple[tuple[str,TestRequest,TestResult],...]
    departed_pc_ids:tuple[str,...]
    ally_fates:tuple[PcRetreatAllyFate,...]

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_actor_models import pc_active_actor_ids
        if type(self.source) is not PcMeleeState:raise TypeError('Retreat requires complete actual pursuit frame')
        cover=_current_cover(self.source)
        if cover is None or self.source.pending or self.source.pending_wound is not None or self.source.magic_pending is not None:
            raise ValueError('Retreat must settle actual payment before pursuit')
        pursuit,fates,tests,_,ids=_retreat_pursuit(self.source,cover,retained=self)
        if not _same((pursuit,fates,tests,ids),(self.pursuit,self.fates,self.tests,self.departed_pc_ids)):
            raise ValueError('Retreat changed its actual pursuit, Fate, Tests or surviving PCs')
        if (type(self.table) is not RunForYourLivesResolutionResult
                or not _same(self.table.source_request,_table_request(self.source,pursuit))
                or not _same(self.table,replace(self.table))):raise ValueError('Retreat changed actual Run For Your Lives result')
        allies=set(pc_active_actor_ids(self.source,CombatSide.PLAYERS_AND_ALLIES))-set(self.source.source.pc_activation_order)
        expected=tuple(row for row in _declared(self.source).ally_fates if row.actor_id in allies)
        if not _same(self.ally_fates,expected):raise ValueError('Retreat cannot invent NPC escort fate')

    @property
    def id(self):return self.pursuit.request_id+':resolved'

    @property
    def applied_rule_ids(self):return self.table.applied_rule_ids


def _build_pursuit(state,rng,decisions):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.rules.retreat_resolution import resolve_run_for_your_lives
    before=canonical_pc_bound_frame(state)
    pursuit,fates,tests,_,ids=_retreat_pursuit(before,_current_cover(before),rng,decisions)
    table=resolve_run_for_your_lives(_table_request(before,pursuit),rng)
    allies=set(pc_active_actor_ids(before,CombatSide.PLAYERS_AND_ALLIES))-set(before.source.pc_activation_order)
    ally_fates=tuple(row for row in _declared(before).ally_fates if row.actor_id in allies)
    return PcGroupRetreatProof(before,pursuit,table,fates,tests,ids,ally_fates)


def expected_group_retreat(state):
    if _declared(state) is None or state.pending or state.pending_wound is not None or state.magic_pending is not None or state.interceptions:
        return False
    if state.casting_window is not None or state.ongoing_dispel_window is not None:return False
    if _current_cover(state) is not None:return True
    source=_cover_request(state)
    return source is not None and _cover_result(state,source) is not None


def execute_group_retreat_step(state,rng,decisions):
    if not expected_group_retreat(state):return None
    return _build_pursuit(state,rng,decisions) if _current_cover(state) is not None else _build_cover(state,rng,decisions)


def project_group_retreat(state,proof):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.faith_prayer_test_models import _same
    if not _same(proof.source,canonical_pc_bound_frame(state)) or not _same(proof,replace(proof)):
        raise ValueError('Retreat cannot replay or replace its actual before-frame')
    if not expected_group_retreat(state):raise ValueError('Retreat requires its actual current boundary')
    if type(proof) is PcRetreatCoverProof:return _project_cover(state,proof)
    if type(proof) is PcGroupRetreatProof:
        return _retreat_pursuit(state,_current_cover(state),retained=proof)[3]
    raise TypeError('Retreat needs its exact native proof')


def validate_group_retreat_order(state,proof):
    from towr.domain.turn_models import CombatTurnStartResult,CombatRoundAdvanceResult
    if type(proof) in (CombatTurnStartResult,CombatRoundAdvanceResult) and expected_group_retreat(state):
        raise ValueError('actual declared group Retreat precedes its next ordinary turn')


def group_retreat_fate_after_proof(actor,fate,proof):
    from towr.domain.fate_models import FateTacticalRetreatSpendResult
    from towr.domain.faith_prayer_test_models import _same
    if type(proof) is PcRetreatCoverProof and type(proof.funding) is FateTacticalRetreatSpendResult:
        if proof.funding.previous_state.actor_id==actor:
            if not _same(proof.funding.previous_state,fate):raise ValueError('Retreat replaced actual PC Fate prefix')
            return proof.funding.state
    if type(proof) is PcGroupRetreatProof:
        for _,spend in proof.fates:
            if spend is not None and spend.previous_state.actor_id==actor:
                if not _same(spend.previous_state,fate):raise ValueError('Retreat Athletics replaced actual PC Fate prefix')
                fate=spend.state
    return fate

"""A confirmed initial humanoid disguise and real awareness of its nature (GM1.1 VII186)."""
from __future__ import annotations

from dataclasses import dataclass,replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.test_models import QualityModifier,Skill,TestQuality,TestRequest,TestResult
from towr.domain.talent_catalog import TalentId

if TYPE_CHECKING:
    from towr.domain.condition_models import ConditionState
    from towr.domain.npc_roster_models import NpcDefinition
    from towr.domain.pc_melee_result_models import PcFateDecline, PcMeleeState
    from towr.domain.npc_support_models import NpcSupportSource
    from towr.domain.brute_wound_models import BruteWoundSource
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.faith_creature_source_models import FullCreatureSource
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.pc_npc_shield_models import PcNpcShieldState
    from towr.domain.tool_inventory_models import ToolInventoryState

CHANGELING_RULE_ID='BOOK-GM-GUIDE:1.1:VII:186:changeling'

# PG III73–81. New choices require the active profile. A paid Wild Attack
# belongs to the actor until the next actual Melee Test (ADR-0141 C46).
DISGUISE_TALENTS = frozenset((
    TalentId.ACROBATIC, TalentId.ARMOUR_BANE, TalentId.BASH_ATTACK,
    TalentId.DEEP_FORMATION, TalentId.DEFENSIVE_STANCE,
    TalentId.EXCEPTIONAL_HEARING, TalentId.FEIGNED_FLIGHT, TalentId.FRIGHTENING, TalentId.HARDY,
    TalentId.INTERCEPTOR, TalentId.IRON_GUT, TalentId.KEEN_EYED, TalentId.LIGHTNING_REFLEXES,
    TalentId.MAGIC_RESISTANCE, TalentId.MIGHTY_BLOW, TalentId.NIGHT_DWELLER,
    TalentId.QUICK_THROW, TalentId.RAPID_RELOAD, TalentId.RESOLUTE, TalentId.RIPOSTE,
    TalentId.SHORT_SIZE, TalentId.STAND_AND_SHOOT, TalentId.UNBREAKABLE, TalentId.VALOUR_OF_AGES,
    TalentId.WILD_ATTACK,
))


@dataclass(frozen=True,slots=True)
class ChangelingObservation:
    observer_id:str
    round_number:int
    prepared:bool=False

    def __post_init__(self):
        if type(self.observer_id) is not str or not self.observer_id.strip():
            raise TypeError('Changeling scrutiny requires an actual observer')
        if type(self.round_number) is not int or self.round_number<1 or type(self.prepared) is not bool:
            raise ValueError('Changeling scrutiny requires its actual round and GM preparation fact')


@dataclass(frozen=True,slots=True)
class ChangelingDisguise:
    actor_id:str
    gm_confirmation_id:str
    humanoid_identity_id:str
    observations:tuple[ChangelingObservation,...]=()
    murder_aspect_round:int|None=None
    disguise_round:int|None=None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.actor_id,self.gm_confirmation_id,self.humanoid_identity_id)):
            raise ValueError('Changeling requires its confirmed actual humanoid profile and identity')
        if (type(self.observations) is not tuple or any(type(row) is not ChangelingObservation for row in self.observations)
                or any(row.observer_id==self.actor_id for row in self.observations)
                or len({(row.observer_id,row.round_number) for row in self.observations})!=len(self.observations)):
            raise ValueError('Changeling scrutiny has distinct actual observers and rounds')
        for row in self.observations:replace(row)
        if self.murder_aspect_round is not None and (type(self.murder_aspect_round) is not int or self.murder_aspect_round<1):
            raise ValueError('Changeling transformation requires its actual round')
        if self.disguise_round is not None and (type(self.disguise_round) is not int
                or self.murder_aspect_round is None or self.disguise_round<=self.murder_aspect_round):
            raise ValueError('Changeling return requires a later declared own turn')


def validate_changeling_disguises(scene, npc_profiles, actor_ids, max_rounds, *, generated_ids=()):
    rows=scene.changelings
    if type(rows) is not tuple or any(type(row) is not ChangelingDisguise for row in rows):
        raise TypeError('Changeling needs exact immutable initial disguise facts')
    if len({row.actor_id for row in rows})!=len(rows):
        raise ValueError('one confirmed initial humanoid disguise per actual actor')
    known=set(actor_ids)
    for row in rows:
        replace(row)
        source=npc_profiles.get(row.actor_id)
        if (row.actor_id not in generated_ids and (source is None or any(getattr(source,name,None) is not None
                for name in ('natural_combat','monstrosity','swarm')))):
            raise ValueError('Changeling disguise needs its actual complete humanoid NPC profile')
        if row.murder_aspect_round is not None:
            if row.murder_aspect_round>max_rounds or row.disguise_round is not None and row.disguise_round>max_rounds:
                raise ValueError('Changeling transformation requires its actual round')
            if row.actor_id not in generated_ids:
                validate_transformable_disguise(source)
        if any(observation.observer_id not in known or observation.round_number>max_rounds
                for observation in row.observations):
            raise ValueError('Changeling scrutiny needs actual observers and rounds in the scene')


@dataclass(frozen=True,slots=True)
class ChangelingObservationProof:
    disguise:ChangelingDisguise
    observation:ChangelingObservation
    test:TestRequest
    result:TestResult
    decline:PcFateDecline|None=None
    glorious:FateGloriousSpendResult|None=None

    @property
    def id(self):return self.test.id
    @property
    def actor_id(self):return self.observation.observer_id
    @property
    def recognized(self):return self.result.effective_successes>0
    @property
    def applied_rule_ids(self):return (CHANGELING_RULE_ID,*self.result.trace.applied_rule_ids)


def _observations(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return tuple(event for row in state.history if type(event:=pc_melee_proof_event(row)) is ChangelingObservationProof)


def changeling_recognized(state,observer,actor):
    scene=state.source.battlefield
    if scene is None or not scene.changelings:return False
    return any(row.actor_id==observer and row.disguise.actor_id==actor and row.recognized for row in _observations(state))


def prepare_changeling_observation(state):
    scene=state.source.battlefield
    if scene is None or not getattr(scene,'changelings',()):return None
    from towr.domain.pc_enchanted_drinks_models import _quiet_turn
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_social_illusion_models import _can_see_subject
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected,pc_broken_turn_blocked
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_magic_actor_models import actor_wizard
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_models import has_talent
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if not _quiet_turn(state) or active_bilocation_channel(state) is not None:return None
    turn=state.round_state.active_turn
    observer=turn.actor_id
    if (turn.action_slots or not _available_body(state,observer) or pc_broken_turn_blocked(state)
            or pc_broken_run_selected(state)):return None
    active=pc_active_actor_ids(state)
    history=_observations(state)
    for disguise in scene.changelings:
        if changeling_transformation(state,disguise.actor_id) is not None:continue
        if disguise.actor_id not in active or not _can_see_subject(state,observer,disguise.actor_id):continue
        offer=next((row for row in disguise.observations if row.observer_id==observer
            and row.round_number==state.round_state.round_number),None)
        if offer is None or any(row.disguise==disguise and row.actor_id==observer
                and (row.observation==offer or row.recognized) for row in history):continue
        prepared=(offer.prepared or actor_wizard(state,observer) is not None
            or has_talent(actor_acquired_talents(state,observer),TalentId.TOUCHED_BY_THE_WINDS))
        from towr.domain.pc_arcane_sight_models import pc_arcane_sight
        prepared=prepared or pc_arcane_sight(state,observer) is not None
        identity=pc_melee_action_id(state,observer)+':changeling:'+disguise.actor_id
        test=_social_test(state,observer,identity,Skill.AWARENESS,disguise.actor_id,honour=False,detects_magic=True)
        if not prepared:test=replace(test,quality_modifiers=(*test.quality_modifiers,
            QualityModifier(CHANGELING_RULE_ID,TestQuality.GRIM)))
        return disguise,offer,test
    return None


def execute_changeling_observation(state,rng,decisions):
    prepared=prepare_changeling_observation(state)
    if prepared is None:return None
    disguise,offer,test=prepared
    from towr.rules.pc_test_resolution import resolve_pc_test
    from towr.rules.test_resolution import resolve_test
    if offer.observer_id in state.source.pc_activation_order:
        result,decline,glorious,test=resolve_pc_test(state,offer.observer_id,Skill.AWARENESS,test,rng,decisions,allow_honour=False)
    else:
        result=resolve_test(test,rng,decisions=decisions)
        decline=glorious=None
    return ChangelingObservationProof(disguise,offer,test,result,decline,glorious)


def project_changeling_observation(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_magic_models import consume_magic_modifiers
    prepared=prepare_changeling_observation(state)
    if prepared is None:raise ValueError('Changeling scrutiny requires its actual scene, observer and visible body')
    disguise,offer,test=prepared
    updates={}
    test=project_distract_test(state,updates,offer.observer_id,Skill.AWARENESS,test,proof.result,
        proof.decline,proof.glorious,allow_honour=False)
    _same(proof,ChangelingObservationProof(disguise,offer,test,proof.result,proof.decline,proof.glorious),
        'Changeling scrutiny changed its actual observation or result')
    updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof)
    return updates


def changeling_support_allowed(source: NpcSupportSource) -> bool:
    """Only properties resolved from the active profile and current Conditions."""
    from towr.domain.npc_support_models import NpcSupportSource
    flags = dict(child_of_the_forest=source.child_of_the_forest, beastman=source.beastman,
        primal_spite=source.primal_spite, primal_rage=source.primal_rage, blood_rage=source.blood_rage,
        craven_opportunist=source.craven_opportunist, down_in_the_dark=source.down_in_the_dark,
        heard_it_all_before=source.heard_it_all_before, rapid_reload=source.rapid_reload,
        snipers_nest=source.snipers_nest, supporting_action=source.supporting_action,
        detachment=source.detachment)
    return any(flags.values()) and source == NpcSupportSource(source.gm_confirmation_id, **flags)


def changeling_bands_allowed(source: BruteWoundSource) -> bool:
    """Only wound thresholds, speed and attack modifiers on this body."""
    from towr.domain.brute_wound_models import BruteWoundSource
    return source == BruteWoundSource(source.gm_confirmation_id,
        broken_from_wounds=source.broken_from_wounds, staggered_from_wounds=source.staggered_from_wounds,
        prone_from_wounds=source.prone_from_wounds, drained_from_wounds=source.drained_from_wounds,
        glorious_next_attack=source.glorious_next_attack, melee_die_per_wound=source.melee_die_per_wound,
        must_choose_wound_at_zero=source.must_choose_wound_at_zero, cancel_aim=source.cancel_aim,
        speed=source.speed, wounded_speed=source.wounded_speed)


def validate_transformable_disguise(source):
    """Admit a humanoid with form-specific abilities and finite mundane weapons.

    Different injury families and independent magical, social or equipment
    owners cannot be converted by guessing their state in another form.
    """
    from towr.domain.armour_models import MUNDANE_BODY_ARMOUR,HelmetKind,ShieldKind
    from towr.domain.enchanted_item_models import EnchantedItems
    from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS
    from towr.domain.generated_npc_models import GeneratedAbility
    if (source is None or any(piece not in MUNDANE_BODY_ARMOUR for piece in source.armour.body)
            or source.armour.helmet not in (None,HelmetKind.HELMET) or source.armour.shield not in (None,ShieldKind.SHIELD)
            or any(talent.id not in DISGUISE_TALENTS for talent in source.talents)
            or any(value is not GeneratedAbility.DRAINED_ON_HIT for value in source.abilities)
            or source.support is not None and not changeling_support_allowed(source.support)
            or source.brute_wounds is not None and not changeling_bands_allowed(source.brute_wounds)
            or source.wizard is not None or source.faith is not None or source.familiar is not None
            or source.mount is not None or source.medical is not None or source.talisman is not None
            or source.oath_context is not None or source.voice is not None or source.scrutiny is not None
            or source.enchanted_items!=EnchantedItems() or source.consumables or source.groups
            or any(item.kind in MAGIC_WEAPON_KINDS for item in source.weapons)):
        raise ValueError('Changeling transformation needs a compatible humanoid profile and mundane equipment')


@dataclass(frozen=True,slots=True)
class ChangelingTransformationProof:
    id: str
    disguise: ChangelingDisguise
    aspect: FullCreatureSource|None
    before: NpcParticipantSnapshot
    after: NpcParticipantSnapshot
    weapon_drops: tuple[PcBriarrootDroppedWeapon,...]
    shield_before: PcNpcShieldState|None
    shield_drop: PcNpcShieldState|None
    tools_before: ToolInventoryState
    tools_after: ToolInventoryState
    battlefield_before: PcBattlefieldState
    battlefield: PcBattlefieldState

    @property
    def actor_id(self):return self.disguise.actor_id

    @property
    def applied_rule_ids(self):return (CHANGELING_RULE_ID,)


class ChangelingBlockReason(str, Enum):
    PROFILE_WOUNDS = 'profile_wounds'
    CHAMPION_WOUNDS = 'champion_wounds'
    MORR_LEDGER = 'morr_ledger'
    CHAMPION_HISTORY = 'champion_history'


@dataclass(frozen=True, slots=True)
class ChangelingBlockedProof:
    source: PcMeleeState
    disguise: ChangelingDisguise
    reason: ChangelingBlockReason

    @property
    def actor_id(self) -> str:
        return self.disguise.actor_id

    @property
    def round_number(self) -> int:
        return self.source.round_state.round_number

    @property
    def id(self) -> str:
        return f'{self.source.source.id}:changeling:{self.actor_id}:{self.round_number}'

    @property
    def applied_rule_ids(self):
        return (CHANGELING_RULE_ID,)


def _injury_block(state, actor: str, returning: bool) -> ChangelingBlockReason | None:
    from towr.domain.resolution_models import TargetInjuryPolicy
    if state.source.enemy(actor).definition.injury_policy is TargetInjuryPolicy.CHAMPION:
        return None
    if state.enemy(actor).state.injury.wounds:
        return ChangelingBlockReason.CHAMPION_WOUNDS if returning else ChangelingBlockReason.PROFILE_WOUNDS
    if any(row.target_id == actor for row in state.morr_protections):
        return ChangelingBlockReason.MORR_LEDGER
    if returning:
        metadata = next(row for row in state.npc_champions if row.actor_id == actor)
        if (metadata.daily_wounds.receipts or metadata.daily_wounds.is_closed
                or metadata.body_facts or metadata.timed_wounds or metadata.terminal_body):
            return ChangelingBlockReason.CHAMPION_HISTORY
    return None


def latest_changeling_transformation(state,actor,*,history=None):
    scene=state.source.battlefield
    if scene is None or not any(row.actor_id==actor and row.murder_aspect_round is not None for row in scene.changelings):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return next((event for row in reversed(state.history if history is None else history)
        if type(event:=pc_melee_proof_event(row)) is ChangelingTransformationProof and event.actor_id==actor),None)


def changeling_transformation(state,actor):
    """The active murder aspect, if the original disguise has not returned."""
    latest=latest_changeling_transformation(state,actor)
    return latest if latest is not None and latest.aspect is not None else None


def changeling_dropped_armour(state,actor,*,history=None):
    """Physical armour left at the first transformation remains off the body."""
    return latest_changeling_transformation(state,actor,history=history) is not None


def changeling_armour_ground_zone(state,actor):
    """The discarded mundane armour stays where the original aspect changed."""
    if not changeling_dropped_armour(state,actor):return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    first=next((event for row in state.history if type(event:=pc_melee_proof_event(row)) is ChangelingTransformationProof
        and event.actor_id==actor and event.aspect is not None),None)
    return None if first is None else first.battlefield_before.spatial.placement_for(actor).zone_id


def _aspect_conditions(conditions: ConditionState, definition: NpcDefinition) -> ConditionState:
    """Rebind profile immunities, preserving all other conditions and their ratings."""
    from towr.domain.talent_vow_models import actor_condition_immunities
    grants = actor_condition_immunities(definition.talents, definition)
    if grants == conditions.immunities:
        return conditions
    for grant in grants:
        if conditions.has(grant.condition):
            conditions = conditions.without_condition(grant.condition)
    return replace(conditions, immunities=grants)


def expected_changeling_transformation(state) -> ChangelingTransformationProof | ChangelingBlockedProof | None:
    scene=state.source.battlefield
    if scene is None or not any(row.murder_aspect_round is not None for row in scene.changelings):return None
    from towr.domain.pc_enchanted_drinks_models import _quiet_turn
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_bilocation_combat import bilocation_body_targets
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_vehicle_models import actor_combat_vehicle
    from towr.domain.pc_gullet_models import gullet_containment
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon,_ground,_add_marker
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.book_natural_creature_sources import fhomhair_murder_aspect_source
    if not _quiet_turn(state):return None
    turn=state.round_state.active_turn
    actor=turn.actor_id
    declaration=next((row for row in scene.changelings if row.actor_id==actor
        and state.round_state.round_number in (row.murder_aspect_round,row.disguise_round)),None)
    latest=latest_changeling_transformation(state,actor)
    returning=declaration is not None and declaration.disguise_round==state.round_state.round_number
    if (declaration is None or turn.action_slots
            or (latest is None if returning else latest is not None)
            or returning and latest.aspect is None
            or actor not in pc_active_actor_ids(state) or not _available_body(state,actor)
            or bilocation_body_targets(state,actor) or pc_is_mounted(state,actor)
            or actor_combat_vehicle(state,actor) is not None or gullet_containment(state,actor) is not None
            or pit_burial(state,actor) is not None):return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    if any(type(event := pc_melee_proof_event(row)) is ChangelingBlockedProof
            and event.actor_id == actor and event.round_number == state.round_state.round_number
            for row in state.history):
        return None
    reason = _injury_block(state, actor, returning)
    if reason is not None:
        from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
        return ChangelingBlockedProof(canonical_pc_bound_frame(state), declaration, reason)
    before=state.enemy(actor)
    injury=before.state.injury
    if returning:
        return _return_to_disguise(state,declaration,before)
    if type(injury) is ProfileInjuryState:
        injury=CharacterInjuryState(conditions=injury.conditions)
    # Keep every accepted Champion wound and anatomical effect unchanged.
    aspect=fhomhair_murder_aspect_source(declaration.gm_confirmation_id)
    after=aspect.initial_snapshot(actor,before.state.side)
    inventory=before.state.weapon_inventory
    if inventory is None:return None
    # A weapon bound to another body must first be released through its owner.
    if any(row.attacker_id==actor for row in state.briarroot_bindings):return None
    drops=[]
    battlefield=state.battlefield
    for item in inventory.items:
        if item.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):continue
        drop=PcBriarrootDroppedWeapon(actor,item.id,_ground(state,actor),before.state.available_attack_ids)
        drops.append(drop)
        battlefield=_add_marker(battlefield,drop)
        inventory=inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
    from towr.domain.pc_npc_shield_models import npc_shield_item,NpcShieldLocation,_drop_position,_add_marker as shield_marker
    shield=npc_shield_item(state,actor)
    shield_drop=None
    if shield is not None and shield.location is NpcShieldLocation.HELD:
        shield_drop=replace(shield,location=NpcShieldLocation.DROPPED,ground=_drop_position(state,actor))
        battlefield=shield_marker(battlefield,shield_drop)
    inventory=replace(inventory,active_item_id=None,shield_hand=None)
    tools=before.state.tool_inventory
    for item in tools.items:
        if item.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):
            tools=tools.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None,
                dropped_zone_id=_ground(state,actor).zone_id))
    from towr.domain.pc_inventory_conditions import reconcile_npc_inventory_burden
    # The existing inventory owner removes only a carrying-derived burden.
    carried=replace(before,state=replace(before.state,weapon_inventory=inventory))
    carried=reconcile_npc_inventory_burden(state,carried)
    injury=replace(injury,conditions=carried.state.injury.conditions)
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.condition_models import Condition
    if Condition.BURDENED in external_armour_conditions(state,actor):
        from towr.domain.pc_magic_models import external_magic_conditions
        from towr.domain.pc_briarroot_models import external_briarroot_conditions
        from towr.domain.pc_weighted_net_models import PcNetLocation
        from towr.domain.pc_heavy_wound_models import has_ongoing_condition
        independent=(has_ongoing_condition(injury,Condition.BURDENED)
            or any(item.location is PcNetLocation.BOUND and item.bound_target_id==actor for item in state.weighted_nets)
            or Condition.BURDENED in (external_magic_conditions(state,actor)|external_briarroot_conditions(state,actor)))
        if not independent:injury=replace(injury,conditions=injury.conditions.without_condition(Condition.BURDENED))
    injury=replace(injury,conditions=_aspect_conditions(injury.conditions,after.definition))
    after=replace(after,state=replace(after.state,injury=injury,weapon_inventory=inventory,tool_inventory=tools))
    proof=ChangelingTransformationProof(state.source.id+':changeling:'+actor+':'+str(declaration.murder_aspect_round),
        declaration,aspect,before,after,tuple(drops),shield,shield_drop,before.state.tool_inventory,tools,state.battlefield,battlefield)
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view=MorrPhysicalView(state,dict(history=(*state.history,proof),enemies=tuple(
        after if row.state.actor_id==actor else row for row in state.enemies)))
    resilience=npc_current_resilience(view,actor)
    return replace(proof,after=replace(after,state=replace(after.state,current_resilience=resilience)))


def _return_to_disguise(state,declaration,before):
    from towr.domain.injury_models import ProfileInjuryState
    from towr.domain.resolution_models import TargetInjuryPolicy
    from towr.domain.pc_npc_weapon_inventory import npc_inventory_attack_ids
    from towr.domain.pc_npc_shield_models import npc_shield_item
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience

    actor=declaration.actor_id
    original=state.source.enemy(actor)
    injury=before.state.injury
    injury=replace(injury,conditions=_aspect_conditions(injury.conditions,original.definition))
    if original.definition.injury_policy is not TargetInjuryPolicy.CHAMPION:
        # A profile counter cannot represent anatomical Wounds or a mortality ledger.
        injury=ProfileInjuryState(0,original.definition.wound_limit,injury.conditions)
    inventory=before.state.weapon_inventory
    tools=before.state.tool_inventory
    shield=npc_shield_item(state,actor)
    after=replace(original,state=replace(original.state,injury=injury,
        weapon_inventory=inventory,tool_inventory=tools,wields_weapon=False,holds_shield=False,
        available_attack_ids=npc_inventory_attack_ids(original.definition,inventory)))
    proof=ChangelingTransformationProof(state.source.id+':changeling:'+actor+':'+str(declaration.disguise_round),
        declaration,None,before,after,(),shield,None,tools,tools,state.battlefield,state.battlefield)
    view=MorrPhysicalView(state,dict(history=(*state.history,proof),enemies=tuple(
        after if row.state.actor_id==actor else row for row in state.enemies)))
    return replace(proof,after=replace(after,state=replace(after.state,current_resilience=npc_current_resilience(view,actor))))


def project_changeling_transformation(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_briarroot_weapon_models import _set_item
    from towr.domain.pc_npc_champion_models import initial_npc_champion_for_source
    expected=expected_changeling_transformation(state)
    _same(proof,expected,'Changeling transformation changed its actual aspect, body or equipment')
    if type(proof) is ChangelingBlockedProof:
        return {}
    actors=tuple(expected.after if row.state.actor_id==proof.actor_id else row for row in state.enemies)
    bank=state.briarroot_dropped_weapons
    for drop in expected.weapon_drops:bank=_set_item(bank,drop)
    existing={row.actor_id:row for row in state.npc_champions}
    from towr.domain.resolution_models import TargetInjuryPolicy
    if expected.after.definition.injury_policy is not TargetInjuryPolicy.CHAMPION:
        existing.pop(proof.actor_id,None)
    elif proof.actor_id not in existing:
        existing[proof.actor_id]=initial_npc_champion_for_source(expected.after,state.source.day_id)
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    champions=tuple(existing[actor] for actor in pc_npc_actor_ids(state) if actor in existing)
    shields=tuple(expected.shield_drop if expected.shield_drop is not None and row.actor_id==proof.actor_id else row
        for row in state.npc_shields)
    return dict(enemies=actors,npc_champions=champions,briarroot_dropped_weapons=bank,battlefield=expected.battlefield,npc_shields=shields)


def validate_native_changeling(state):
    """Cold state must bind changed definitions to one actual canonical aspect."""
    scene=state.source.battlefield
    if scene is None or not scene.changelings:
        if any(type(row) is ChangelingBlockedProof for row in state.history):
            raise ValueError('Changeling refusal requires a declared disguise')
        return
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain._pc_projection_common import _same
    from towr.domain.book_natural_creature_sources import fhomhair_murder_aspect_source
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
    from towr.domain.pc_melee_result_models import PcMeleeState
    seen={}
    blocked=set()
    for index,row in enumerate(state.history):
        event=pc_melee_proof_event(row)
        if type(event) is ChangelingBlockedProof:
            if type(event.source) is not PcMeleeState:
                raise TypeError('Changeling refusal requires its actual preceding frame')
            _same(event.source.source, state.source, 'Changeling refusal changed its battle')
            _same(event.source.history, state.history[:index], 'Changeling refusal changed its prefix')
            _same(event, expected_changeling_transformation(event.source),
                'Changeling refusal changed its injury source or reason')
            blocked.add(event.actor_id)
            continue
        if type(event) is not ChangelingTransformationProof:continue
        if event.actor_id in blocked:
            raise ValueError('Changeling cannot also complete a blocked change')
        offer=event.disguise
        actor=event.actor_id
        returning=event.aspect is None
        previous=seen.get(actor)
        if (offer not in scene.changelings or offer.murder_aspect_round is None
                or returning and (previous is None or previous.aspect is None or offer.disguise_round is None)
                or not returning and previous is not None):
            raise ValueError('Changeling changed its actual declaration or duplicated the transformation')
        seen[actor]=event
        round_number=offer.disguise_round if returning else offer.murder_aspect_round
        if (event.battlefield_before.spatial.round_number!=round_number
                or event.id!=state.source.id+':changeling:'+actor+':'+str(round_number)):
            raise ValueError('Changeling changed its actual declared round or identity')
        original=state.source.enemy(actor)
        canonical=fhomhair_murder_aspect_source(offer.gm_confirmation_id)
        if not returning:_same(event.aspect,canonical,'Changeling changed its full printed profile')
        _same(event.before.definition,canonical.definition if returning else original.definition,'Changeling changed its preceding profile')
        _same(event.after.definition,original.definition if returning else canonical.definition,'Changeling changed its actual new profile')
        if (event.before.state.actor_id!=actor or event.after.state.actor_id!=actor
                or event.before.state.side is not original.state.side or event.after.state.side is not original.state.side):
            raise ValueError('Changeling changed its physical actor or side')
        for snapshot in (event.before, event.after):
            conditions = snapshot.state.injury.conditions
            _same(conditions, _aspect_conditions(conditions, snapshot.definition),
                'Changeling changed profile immunity')
        if returning:
            old=event.before.state.injury;new=event.after.state.injury
            restored=_aspect_conditions(old.conditions,original.definition)
            if type(new) is ProfileInjuryState:
                if (old.wounds or new.wounds or new.defeated or old.dead or new.conditions!=restored
                        or new.wound_limit!=original.definition.wound_limit):
                    raise ValueError('Changeling return cannot erase actual Character Wounds or Conditions')
            else:_same(new,replace(old,conditions=restored),'Changeling return changed its actual Champion body')
            _same(event.after.state.weapon_inventory,event.before.state.weapon_inventory,'Changeling return changed physical weapons')
            _same(event.tools_after,event.tools_before,'Changeling return restored physical tools')
            _same(event.after.state.tool_inventory,event.before.state.tool_inventory,'Changeling return changed actual tool inventory')
            if event.after.state.wields_weapon or event.after.state.holds_shield:
                raise ValueError('Changeling return cannot restore held equipment')
            if event.weapon_drops or event.shield_drop is not None or event.battlefield!=event.battlefield_before:
                raise ValueError('Changeling return cannot invent a new equipment movement')
            continue
        if type(event.before.state.injury) is ProfileInjuryState:
            if event.before.state.injury.wounds or event.before.state.injury.defeated or event.after.state.injury.wounds:
                raise ValueError('Changeling cannot erase or invent profile Wounds')
        elif type(event.before.state.injury) is CharacterInjuryState:
            if (event.after.state.injury.wounds!=event.before.state.injury.wounds
                    or event.after.state.injury.active_wound_effects!=event.before.state.injury.active_wound_effects):
                raise ValueError('Changeling cannot erase or invent Character Wounds')
        inventory=event.before.state.weapon_inventory
        dropped=tuple(item for item in inventory.items if item.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED))
        if tuple(item.weapon_id for item in event.weapon_drops)!=tuple(item.id for item in dropped):
            raise ValueError('Changeling must preserve its actual dropped weapon membership')
        if any(item.available_attack_ids!=event.before.state.available_attack_ids for item in event.weapon_drops):
            raise ValueError('Changeling must retain actual pre-drop weapon attack availability')
        for item in dropped:inventory=inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
        _same(event.after.state.weapon_inventory,replace(inventory,active_item_id=None,shield_hand=None),'Changeling changed its finite weapon resources')
    _validate_disguise_combat_history(state)


def _validate_disguise_combat_history(state: PcMeleeState) -> None:
    """Bind each choice to its actual form, even after returning to the disguise."""
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    from towr.domain.pc_generated_talents import PcDefensiveStanceProof, PcWildAttackProof
    from towr.domain.pc_hoarfrost_wild_models import HoarfrostWildInterruption, PcHoarfrostWildInterruptionProof
    from towr.domain.pc_immediate_attack_models import PcBashDecisionProof, PcImmediateStrikeProof
    from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
    from towr.domain.talent_interceptor_models import InterceptorPermission
    from towr.domain.talent_models import has_talent
    from towr.domain.turn_models import CombatActionSlotResult

    profiles = {row.actor_id: state.source.enemy(row.actor_id).definition
        for row in state.source.battlefield.changelings if row.murder_aspect_round is not None}
    if not profiles:
        return
    since = dict.fromkeys(profiles, 0)
    used: set[tuple[str, TalentId, str]] = set()
    grants: dict[str, PcBashDecisionProof] = {}
    attacks: dict[str, tuple[int, str, str]] = {}
    attack_types = pc_kernel_attack_types()
    for index, row in enumerate(state.history):
        event = pc_melee_proof_event(row)
        if type(event) is ChangelingTransformationProof:
            if event.actor_id in grants:
                raise ValueError('Changeling cannot carry an immediate Bash strike into another form')
            profiles[event.actor_id] = event.after.definition
            since[event.actor_id] = index + 1
            continue
        if type(event) in attack_types:
            request = event.request
            if request.target_id in profiles:
                attacks[request.kernel_request.attack.id] = (index, request.actor_id, request.target_id)
            if (type(event) is PcImmediateStrikeProof and type(request.decision) is PcBashDecisionProof
                    and request.actor_id in profiles):
                _same(request.decision, grants.pop(request.actor_id, None),
                    'Changeling Bash requires an unused decision from the same form')
            if (type(event) is PcImmediateStrikeProof and type(request.decision) is StandAndShootGrant
                    and request.actor_id in profiles):
                shot = request.decision
                if (shot.talent not in profiles[shot.actor_id].talents
                        or not since[shot.actor_id] <= shot.route_index < index):
                    raise ValueError('Changeling Stand and Shoot lost its active form or Charge')
            continue
        if type(event) is PcHoarfrostWildInterruptionProof and event.kind is HoarfrostWildInterruption.BASH:
            actor = event.price.actor_id
            if actor in profiles:
                grant = grants.pop(actor, None)
                if grant is None or grant.grant.id != event.price.action_id:
                    raise ValueError('Changeling abandoned a different Bash strike')
            continue
        if type(event) is CombatActionSlotResult and event.slot.quick_throw is not None:
            throw = event.slot.quick_throw
            actor, talent, key = throw.actor_id, TalentId.QUICK_THROW, throw.throw_request.id
        elif type(event) is CombatActionSlotResult and event.slot.rapid_reload is not None:
            reload = event.slot.rapid_reload
            actor, talent, key = reload.actor_id, TalentId.RAPID_RELOAD, reload.source_reload.request_id
        elif type(event) is PcBashDecisionProof:
            actor, talent, key = event.grant.actor_id, TalentId.BASH_ATTACK, event.grant.id
        elif type(event) is PcWildAttackProof:
            actor, talent, key = event.actor_id, TalentId.WILD_ATTACK, event.action_id
        elif type(event) is PcDefensiveStanceProof:
            actor, talent, key = event.actor_id, TalentId.DEFENSIVE_STANCE, event.source.attack_id
        elif type(event) is PcRiposteProof:
            actor, talent, key = event.defender_id, TalentId.RIPOSTE, str(event.round_number)
        elif type(event) is PcFeignedFlightProof:
            actor, talent, key = event.actor_id, TalentId.FEIGNED_FLIGHT, event.id
        elif type(event) is PcInterceptorDecisionProof and type(event.grant) is InterceptorPermission:
            actor, talent, key = event.actor_id, TalentId.INTERCEPTOR, str(event.grant.round_number)
        else:
            continue
        if actor not in profiles:
            continue
        if (actor, talent, key) in used or (
                talent is not TalentId.RAPID_RELOAD and not has_talent(profiles[actor].talents, talent)):
            raise ValueError('Changeling combat Talent requires a unique choice in the owning form')
        used.add((actor, talent, key))
        if type(event) is CombatActionSlotResult:
            _validate_disguise_second_action(state, index, event, since[actor], profiles[actor])
        elif type(event) in (PcRiposteProof, PcFeignedFlightProof, PcInterceptorDecisionProof):
            _validate_disguise_reaction(state, index, event, since[actor])
        elif type(event) is PcWildAttackProof:
            if event.attack_weapon_intent is None or event.attack_weapon_intent.attack_skill is not Skill.MELEE:
                raise ValueError('Changeling Wild Attack requires its committed Melee intent')
        elif type(event) is PcDefensiveStanceProof:
            attack = attacks.get(key)
            if attack is None or attack[0] < since[actor] or attack[1:] != (event.attacker_id, actor):
                raise ValueError('Changeling Defensive Stance changed the attack or defending form')
        else:
            if (not since[actor] <= event.source_index < index or actor in grants
                    or event.grant.talent not in profiles[actor].talents):
                raise ValueError('Changeling Bash requires its own acquisition and earlier attack')
            parent = pc_melee_proof_event(state.history[event.source_index])
            if type(parent) is not PcAttackProof:
                raise ValueError('Changeling Bash requires its actual Brawn attack')
            _same((parent.request, parent.execution, parent.weapon_intent.attack_use),
                (event.grant.source_request, event.grant.source_execution, event.grant.weapon_use),
                'Changeling Bash changed its parent attack')
            if event.selection is not None:
                grants[actor] = event


def _validate_disguise_second_action(state: PcMeleeState, index: int, event, since: int,
        profile: NpcDefinition) -> None:
    """A second slot must follow the actual first action in this form and turn."""
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    throw = event.slot.quick_throw
    grant = throw or event.slot.rapid_reload
    if throw is None:
        from towr.domain.pc_rapid_reload_models import npc_rapid_reload_source
        _same(grant.owned_talent, npc_rapid_reload_source(profile),
            'Changeling Rapid Reload changed its Talent or profile ability')
    elif throw.talent not in profile.talents:
        raise ValueError('Changeling Quick Throw changed its Talent')
    turn = event.state.active_turn
    if (grant.slot_request_id != event.request_id
            or turn is None or turn.actor_id != grant.actor_id or len(turn.action_slots) != 2
            or event.state.round_number != grant.round_number):
        raise ValueError('Changeling second action changed the owning Talent or turn')
    _same(turn.action_slots[1], event.slot, 'Changeling changed the second action slot')
    for offset in range(index - 1, since - 1, -1):
        parent = pc_melee_proof_event(state.history[offset])
        if pc_turn_start_evidence(parent) is not None:
            break
        if throw is not None and type(parent) is PcAttackProof and parent.request.actor_id == grant.actor_id:
            _same((parent.request, parent.execution, parent.weapon_intent.attack_use),
                (throw.throw_request, throw.throw_execution, throw.throwing_weapon),
                'Changeling Quick Throw changed its Charge attack')
            return
        if throw is None and type(parent) is PcNpcRangedReloadProof and parent.request.actor_id == grant.actor_id:
            _same(parent.result, grant.source_reload, 'Changeling Rapid Reload changed its weapon or test')
            return
    raise ValueError('Changeling second action lost its earlier attack or reload')


def _validate_disguise_reaction(state: PcMeleeState, index: int, event, since: int) -> None:
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof, interceptor_opening
    if not _same(event.source.source, state.source) or not _same(event.source.history, state.history[:index]):
        raise ValueError('Changeling reaction changed its preceding battle history')
    if type(event) is PcInterceptorDecisionProof:
        trigger_index = interceptor_opening(event.source).trigger.history_index
    else:
        trigger_index = event.attack_index
    if not since <= trigger_index < index or not _same(event, replace(event)):
        raise ValueError('Changeling reaction changed its trigger or active form')

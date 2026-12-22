"""A confirmed initial humanoid disguise and real awareness of its nature (GM1.1 VII186)."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.test_models import QualityModifier,Skill,TestQuality,TestRequest,TestResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.faith_creature_source_models import FullCreatureSource
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.pc_npc_shield_models import PcNpcShieldState
    from towr.domain.tool_inventory_models import ToolInventoryState

CHANGELING_RULE_ID='BOOK-GM-GUIDE:1.1:VII:186:changeling'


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
    from towr.domain.talent_catalog import TalentId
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
    from towr.engine.pc_test_execution import resolve_pc_test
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


def validate_transformable_disguise(source):
    """Admit an independent, ordinary humanoid with finite mundane weapons.

    Different injury families and independent magical, social or equipment
    owners cannot be converted by guessing their state in another form.
    """
    from towr.domain.armour_models import MUNDANE_BODY_ARMOUR,HelmetKind,ShieldKind
    from towr.domain.enchanted_item_models import EnchantedItems
    from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS
    if (source is None or any(piece not in MUNDANE_BODY_ARMOUR for piece in source.armour.body)
            or source.armour.helmet not in (None,HelmetKind.HELMET) or source.armour.shield not in (None,ShieldKind.SHIELD)
            or source.talents or source.abilities
            or source.support is not None or source.brute_wounds is not None
            or source.wizard is not None or source.faith is not None or source.familiar is not None
            or source.mount is not None or source.medical is not None or source.talisman is not None
            or source.oath_context is not None or source.voice is not None or source.scrutiny is not None or source.perception is not None
            or source.enchanted_items!=EnchantedItems() or source.consumables or source.groups
            or any(item.kind in MAGIC_WEAPON_KINDS for item in source.weapons)):
        raise ValueError('Changeling transformation needs an independent ordinary mundane humanoid source')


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


def expected_changeling_transformation(state):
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
    before=state.enemy(actor)
    injury=before.state.injury
    if returning:
        return _return_to_disguise(state,declaration,before)
    if type(injury) is ProfileInjuryState:
        if injury.wounds or any(row.target_id==actor for row in state.morr_protections):return None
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
    if original.definition.injury_policy is not TargetInjuryPolicy.CHAMPION:
        # A profile counter cannot represent anatomical Wounds or a mortality ledger.
        if injury.wounds or any(row.target_id==actor for row in state.morr_protections):return None
        metadata=next(row for row in state.npc_champions if row.actor_id==actor)
        if (metadata.daily_wounds.receipts or metadata.daily_wounds.is_closed
                or metadata.body_facts or metadata.timed_wounds or metadata.terminal_body):return None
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
    if scene is None or not scene.changelings:return
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain._pc_projection_common import _same
    from towr.domain.book_natural_creature_sources import fhomhair_murder_aspect_source
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
    seen={}
    for row in state.history:
        event=pc_melee_proof_event(row)
        if type(event) is not ChangelingTransformationProof:continue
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
        if returning:
            old=event.before.state.injury;new=event.after.state.injury
            if type(new) is ProfileInjuryState:
                if (old.wounds or new.wounds or new.defeated or old.dead or new.conditions!=old.conditions
                        or new.wound_limit!=original.definition.wound_limit):
                    raise ValueError('Changeling return cannot erase actual Character Wounds or Conditions')
            else:_same(new,old,'Changeling return changed its actual Champion body')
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

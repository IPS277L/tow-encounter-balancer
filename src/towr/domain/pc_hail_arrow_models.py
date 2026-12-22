"""One declared Hail of Doom Arrow shot and its physical Zone victims (GM1.1 VI89)."""
from dataclasses import dataclass,replace

from towr.domain.attack_models import AttackOutcome, DamageImpactSpec, DamageProfile
from towr.domain.enchanted_item_models import HailArrowUse,HailArrowWindow
from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
from towr.domain.weapon_catalog import WeaponKind


HAIL_ARROW_RULE_ID = 'RULE-MAGIC-ITEM-007:hail-of-doom-arrow'
STURDY_BOW_KINDS = frozenset((WeaponKind.WARBOW, WeaponKind.LONGBOW, WeaponKind.DRAGON_BOW))
BOW_KINDS = STURDY_BOW_KINDS | {WeaponKind.SHORTBOW}


def hail_bow_eligible(kind, use):
    return kind in STURDY_BOW_KINDS or (
        kind in BOW_KINDS and use.sturdy_bow_confirmation_id is not None)


def is_hail_impact(impact):
    return (type(impact) is DamageImpactSpec and impact.damage == DamageProfile(6,0)
        and impact.magical_source and not impact.ignores_armour and not impact.damage_modifiers)


def hail_primary_impact(impact):
    return DamageImpactSpec(DamageProfile(6,0),impact.resilience,
        resilience_modifiers=impact.resilience_modifiers,magical_source=True)


@dataclass(frozen=True, slots=True)
class PcHailArrowShot:
    use: HailArrowUse
    actor_id: str
    item_id: str
    action_id: str
    hit: bool
    target_ids: tuple[str,...]
    tasks: tuple[PcMagicTask,...]

    def __post_init__(self):
        if type(self.use) is not HailArrowUse or type(self.hit) is not bool:
            raise TypeError('Hail of Doom requires its exact declared arrow and hit result')
        if any(type(value) is not str or not value.strip()
                for value in (self.actor_id,self.item_id,self.action_id)):
            raise ValueError('Hail of Doom requires exact actor, item and action IDs')
        if (type(self.target_ids) is not tuple
                or any(type(value) is not str or not value.strip() for value in self.target_ids)
                or len(set(self.target_ids)) != len(self.target_ids)):
            raise ValueError('Hail of Doom requires distinct physical recipients')
        if (type(self.tasks) is not tuple
                or any(type(task) is not PcMagicTask or task.kind is not PcMagicTaskKind.DAMAGE
                    or task.value != 6 for task in self.tasks)):
            raise ValueError('Hail of Doom requires its exact fixed Damage tasks')
        if self.hit:
            if self.use.target_id not in self.target_ids or len(self.tasks) != len(self.target_ids)-1:
                raise ValueError('Hail of Doom hit must retain the primary target and each collateral recipient')
        elif self.target_ids or self.tasks:
            raise ValueError('Hail of Doom miss cannot retain victims')

    @property
    def applied_rule_ids(self):
        return (HAIL_ARROW_RULE_ID,)


def _hail_shots(state):
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    return tuple(proof.hail_arrow for row in state.history
        if type(proof:=pc_melee_proof_event(row)) in (PcAttackProof,PcImmediateStrikeProof)
        and proof.hail_arrow is not None)


def _declared_hail_uses(state, actor,window=HailArrowWindow.ORDINARY):
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items
    rows = actor_enchanted_items(state,actor).hail_arrows
    if not rows:
        return ()
    used = {shot.use.id for shot in _hail_shots(state) if shot.actor_id==actor}
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    return tuple(row for row in rows if row.round_number == state.round_state.round_number
        and row.id not in used and row.window is window and declared_bilocation_placement(state,actor,row.body)==actor)


def declared_hail_target_body(state, actor, target):
    """The named physical recipient may differ from the ordinary nearest body."""
    return next((row.target_body for row in _declared_hail_uses(state,actor)
        if row.target_id == target),None)


def selected_hail_arrow(state,actor,target,use,*,window=HailArrowWindow.ORDINARY):
    from towr.domain.turn_models import CombatActionKind, ActionSlotGrant
    from towr.domain.pc_bilocation_combat import active_bilocation_channel, declared_bilocation_placement
    if use is None or use.primary is None or use.kind not in BOW_KINDS:
        return None
    turn = state.round_state.active_turn
    if window is HailArrowWindow.ORDINARY and (turn is None or turn.actor_id != actor
            or active_bilocation_channel(state) is not None
            or turn.action_slots and (len(turn.action_slots)!=1 or turn.action_slots[0].closed
                or turn.action_slots[0].declaration.kind is not CombatActionKind.ATTACK
                or turn.action_slots[0].grant is not ActionSlotGrant.STANDARD)):
        return None
    return next((row for row in _declared_hail_uses(state,actor,window)
        if row.target_id==target and row.weapon_source_id==use.primary.source_item_id
        and hail_bow_eligible(use.kind,row)
        and declared_bilocation_placement(state,target,row.target_body)==target),None)


def hail_attack_target(state):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side, pc_actor_injury
    from towr.domain.condition_models import Condition
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.test_models import Skill
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    turn=state.round_state.active_turn
    if turn is None or state.battlefield is None:
        return None
    actor=turn.actor_id
    rows=_declared_hail_uses(state,actor)
    if not rows or not returned_body_allows_actions(state,actor):
        return None
    injury=pc_actor_injury(state,actor)
    if injury.conditions.has(Condition.DEFENCELESS) or injury.conditions.has(Condition.BROKEN):
        return None
    live=pc_active_actor_ids(state)
    for row in rows:
        target=row.target_id
        if target not in live or pc_actor_side(state,target) is pc_actor_side(state,actor):
            continue
        use=(pc_attack_weapon_use(state,actor,target) if actor in state.source.pc_activation_order
            else npc_attack_weapon_use(state,actor,target))
        if (selected_hail_arrow(state,actor,target,use) is not None
                and pc_battlefield_attack_available(state,actor,target,weapon=use.kind)
                and oath_allows_attack(state,actor,Skill.SHOOTING,weapon_use=use)):
            return target
    return None


def hail_zone_victims(state,target):
    """Freeze the actual target Zone, including allies and the shooter."""
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone
    zone=state.battlefield.spatial.placement_for(target).zone_id
    return tuple(placement for placement in physical_area_targets(state,pc_active_actor_ids(state))
        if area_target_zone(state,placement)==zone)


def build_hail_arrow_shot(state, request, execution, use):
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeRequest
    from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
    from towr.domain.pc_detachment_models import DetachmentPermission
    window=HailArrowWindow.ORDINARY
    if type(request) is PcImmediateStrikeRequest:
        if type(request.grant) is StandAndShootGrant:window=HailArrowWindow.STAND_AND_SHOOT
        elif type(request.grant) is DetachmentPermission:window=HailArrowWindow.DETACHMENT
        else:return None
    arrow=selected_hail_arrow(state,request.actor_id,request.target_id,use,window=window)
    if arrow is None:
        return None
    if not is_hail_impact(request.kernel_request.attack.impact_spec) or request.kernel_request.attack.defender_test is not None:
        raise ValueError('Hail of Doom requires its exact fixed Damage and unopposed Shooting Test')
    hit=execution.resolution.attack.outcome is AttackOutcome.HIT
    from towr.domain.pc_bilocation_combat import freeze_bilocation_spell_tasks
    from towr.domain.pc_platter_models import platter_violent_targets
    victims=platter_violent_targets(state,request.actor_id,hail_zone_victims(state,request.target_id)) if hit else ()
    tasks=freeze_bilocation_spell_tasks(state,tuple(
        PcMagicTask(f'{request.id}:hail:{index}',PcMagicTaskKind.DAMAGE,placement,6)
        for index,placement in enumerate(victims) if placement!=request.target_id))
    return PcHailArrowShot(arrow,request.actor_id,use.primary.id,request.id,hit,victims,tasks)


def hail_tasks_from_attack(state,proof):
    shot=proof.hail_arrow
    if shot is None or not shot.tasks:
        return None
    if state.magic_pending is not None:
        raise ValueError('Hail of Doom cannot overwrite an existing consequence phase')
    from towr.domain.pc_magic_models import PcMagicPending
    return PcMagicPending(shot.actor_id,shot.action_id,shot.tasks)


def hail_task_shot(state,task):
    return next((shot for shot in reversed(_hail_shots(state)) if task in shot.tasks),None)


def committed_hail_task(state,task=None):
    phase=state.magic_pending
    if phase is None:
        return None
    shot=next((shot for shot in reversed(_hail_shots(state)) if shot.action_id==phase.source_id),None)
    if (shot is None or shot.actor_id!=phase.caster_id or not shot.hit
            or phase.miscast_request is not None or phase.miscast_roll is not None
            or phase.active_release_id is not None or task is not None and task not in shot.tasks):
        return None
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    completed = {proof.task.id for row in state.history if type(proof:=pc_melee_proof_event(row)) is PcMagicEffectProof}
    if phase.tasks != tuple(row for row in shot.tasks if row.id not in completed):
        return None
    return shot


def is_hail_pending(state):
    return committed_hail_task(state) is not None


REACTION_CHARGE_ABANDONMENT_RULE_ID = 'RULE-COMBAT-014:reaction-charge-abandoned'


@dataclass(frozen=True,slots=True)
class PcReactionChargeAbandonedProof:
    """A completed reaction made the original paid Charge Attack unavailable."""
    reaction_id: str
    charge_id: str
    abandonment: 'CombatActionAbandonment'
    round_state: 'CombatRoundState'

    def __post_init__(self):
        from towr.domain.turn_models import CombatActionAbandonment,CombatRoundState
        if (type(self.reaction_id) is not str or not self.reaction_id
                or type(self.charge_id) is not str or not self.charge_id
                or type(self.abandonment) is not CombatActionAbandonment
                or type(self.round_state) is not CombatRoundState
                or self.abandonment.source_id!=self.reaction_id
                or self.abandonment.rule_id!=REACTION_CHARGE_ABANDONMENT_RULE_ID):
            raise ValueError('reaction abandonment retains its actual completed reaction and Charge slot')

    @property
    def id(self):
        return self.abandonment.id

    @property
    def actor_id(self):
        return self.abandonment.actor_id


def expected_reaction_charge_abandonment(state):
    from towr.domain.turn_models import CombatActionKind,ManoeuvreKind,CombatActionAbandonment
    turn=state.round_state.active_turn
    if (state.battlefield is None or turn is None or not turn.action_slots
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.interceptions):
        return None
    slot=turn.action_slots[-1]
    if (slot.closed or slot.declaration.kind is not CombatActionKind.MANOEUVRE
            or slot.declaration.manoeuvre is not ManoeuvreKind.CHARGE):
        return None
    from towr.domain.pc_runtime_features import PcMechanism,pc_mechanism_active
    if not pc_mechanism_active(state,PcMechanism.MAGIC):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_magic_models import PcMagicCleanupProof
    from towr.domain.pc_detachment_models import detachment_is_charge_reaction
    from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
    actor=turn.actor_id
    events=[]
    charge=None
    for row in reversed(state.history):
        proof=pc_melee_proof_event(row)
        if pc_turn_start_evidence(proof) is not None:
            break
        events.append(proof)
        if charge is None and getattr(proof,'actor_id',None)==actor:
            if type(proof) is PcBattlefieldChargeProof:
                charge=proof.result
            elif type(proof) in (PcPortalManoeuvreProof,PcWaterManoeuvreCompletionProof):
                charge=proof.charge_movement
    if (charge is None or not charge.attack_allowed or charge.slot_index!=slot.index
            or charge.round_state.round_number!=state.round_state.round_number):
        return None
    target=charge.target_id
    for proof in events:
        if type(proof) is not PcImmediateStrikeProof or proof.hail_arrow is None or not proof.hail_arrow.hit:
            continue
        shot=proof.hail_arrow
        grant=proof.request.grant
        if type(grant) is StandAndShootGrant:
            linked=grant.charge.id==charge.source_request.id and grant.target_id==actor
        else:
            linked=detachment_is_charge_reaction(proof.execution,charge)
        if (linked and (actor in shot.target_ids or target in shot.target_ids)
                and (not shot.tasks or any(type(event) is PcMagicCleanupProof
                    and event.source_id==shot.action_id for event in events))):
            break
    else:
        return None
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_injury,pc_attack_target_ids,pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if (actor in pc_combatant_actor_ids(state) and target in pc_attack_target_ids(state,actor)
            and battlefield_range(state.battlefield,pc_spatial_actor_id(state,actor),
                pc_spatial_actor_id(state,target)) is RangedWeaponRange.CLOSE
            and not any(pc_actor_injury(state,actor).conditions.has(condition) for condition in (
                Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN))):
        return None
    abandonment=CombatActionAbandonment(charge.source_request.id+':reaction-abandoned',
        shot.action_id,actor,state.round_state.round_number,slot.index,slot.declaration,
        rule_id=REACTION_CHARGE_ABANDONMENT_RULE_ID)
    clock=replace(state.round_state,active_turn=replace(turn,action_slots=(
        *turn.action_slots[:-1],replace(slot,abandonment=abandonment))))
    return PcReactionChargeAbandonedProof(shot.action_id,charge.source_request.id,abandonment,clock)

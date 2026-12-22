"""Dragon Ogre's Quickening Storm, with actual Charge and magical Wound sources (GM1.1 VII148)."""
from dataclasses import dataclass, field, replace

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.charge_models import ChargeMovementResult
from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.turn_models import CombatActionAbandonment, CombatRoundState

QUICKENING_STORM_RULE_ID = 'RULE-PROFILE-MONSTER-012:quickening-storm'
QUICKENING_STORM_ABANDONMENT_RULE_ID = QUICKENING_STORM_RULE_ID + '-charge-abandoned'


@dataclass(frozen=True, slots=True)
class PcQuickeningStormActivationProof:
    charge: ChargeMovementResult
    target_ids: tuple[str, ...]
    body_targets: tuple[tuple[str, BilocationImpactTarget], ...] = field(default=(), kw_only=True)

    def __post_init__(self):
        if type(self.charge) is not ChargeMovementResult or not self.charge.attack_allowed:
            raise ValueError('Quickening Storm requires its actual completed Charge movement')
        replace(self.charge)
        from towr.domain.pc_warped_form_models import validate_stagger_wave_targets
        validate_stagger_wave_targets(self.actor_id, self.target_ids, self.body_targets)

    @property
    def actor_id(self):
        return self.charge.actor_id

    @property
    def activation_id(self):
        return self.charge.source_request.id + ':quickening-storm'

    @property
    def id(self):
        return self.activation_id

    @property
    def applied_rule_ids(self):
        return (QUICKENING_STORM_RULE_ID,)


@dataclass(frozen=True, slots=True)
class PcQuickeningStormCleanupProof:
    activation_id: str
    actor_id: str
    attack_id: str
    previous_injury: ProfileInjuryState
    injury: ProfileInjuryState

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.activation_id, self.actor_id, self.attack_id)):
            raise ValueError('Quickening Storm clearance retains actual activation, owner and Attack')
        for injury in (self.previous_injury, self.injury):
            if type(injury) is not ProfileInjuryState:
                raise TypeError('Quickening Storm clearance requires its actual profile injuries')
            replace(injury)
        removed = self.previous_injury.conditions.without_condition(Condition.STAGGERED)
        if self.injury not in (self.previous_injury, replace(self.previous_injury, conditions=removed)):
            raise ValueError('Quickening Storm may only clear Staggered after its actual Charge Attack')

    @property
    def id(self):
        return self.activation_id + ':cleanup'


@dataclass(frozen=True, slots=True)
class PcQuickeningStormChargeAbandonedProof:
    activation_id: str
    abandonment: CombatActionAbandonment
    round_state: CombatRoundState

    def __post_init__(self):
        if (type(self.activation_id) is not str or not self.activation_id.strip()
                or type(self.abandonment) is not CombatActionAbandonment
                or type(self.round_state) is not CombatRoundState):
            raise TypeError('Quickening Storm abandonment requires its actual activation and occupied action')
        replace(self.abandonment)
        replace(self.round_state)
        if (self.abandonment.rule_id != QUICKENING_STORM_ABANDONMENT_RULE_ID
                or self.abandonment.source_id != self.activation_id):
            raise ValueError('Quickening Storm abandonment lost its actual paid source')

    @property
    def actor_id(self):
        return self.abandonment.actor_id

    @property
    def id(self):
        return self.abandonment.id


def _attack_is_magical(proof):
    from towr.domain.attack_models import DamageImpactSpec
    from towr.domain.condition_models import magical_ignition
    attack = proof.request.kernel_request.attack
    impact = attack.impact_spec
    return (attack.magical_attack_talent is not None
        or type(impact) is DamageImpactSpec and (impact.magical_source
            or any(mod.magical_source and mod.amount > 0 for mod in impact.damage_modifiers))
        or any(magical_ignition(effect.rule_id) for effect in attack.secondary_effects))


def _magic_task_is_attack_or_spell(task, history, source):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_fire_spell_models import MUNDANE_FIRE_HAZARD_RULE_ID

    if task.kind is PcMagicTaskKind.SPELL_HAZARD_WOUND or task.kind is PcMagicTaskKind.STAGGER:
        origin = next((row.task for row in reversed(history) if type(row) is PcMagicEffectProof
            and row.task.kind is PcMagicTaskKind.SPELL_HAZARD
            and task.id in (row.task.id + ':hazard-harm', row.task.id + ':hazard:staggered')), None)
        if origin is not None:
            # A magically lit ordinary object creates a separate mundane fire.
            if origin.hazard_rule_id == MUNDANE_FIRE_HAZARD_RULE_ID:
                return False
            return (any(cast.source_id == origin.hazard_cast_id and cast.targets is not None
                for cast in completed_casting_proofs(history))
                or any(row.instance.preflight.source.resolution_id == origin.hazard_cast_id
                    for row in source.ongoing_spells))
    if any(type(row) is PcSkullAttackProof and row.destroyed and row.id + ':damage' == task.id
            or type(row) is PcAttackProof and row.hail_arrow is not None and task in row.hail_arrow.tasks
            for row in history):
        return True
    return any(cast.targets is not None and any(effect.resolution_id == (task.spell_effect_id or task.id)
        for effect in cast.targets.follow_ups) for cast in completed_casting_proofs(history))


def _producer_is_magical(proof, history, source):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof, PcCleavingStartProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
    if type(proof) in pc_kernel_attack_types():
        return _attack_is_magical(proof)
    if type(proof) is PcMagicEffectProof:
        return _magic_task_is_attack_or_spell(proof.task, history, source)
    if type(proof) is PcPortalGiveGroundProof:
        return _producer_is_magical(proof.request.pending.producer, history, source)
    if type(proof) is PcCleavingTargetProof:
        start = next(row for row in reversed(history) if type(row) is PcCleavingStartProof
            and row.wave_id == proof.wave_id)
        return _attack_is_magical(history[start.trigger.attack_index])
    if type(proof) is PcBlunderbussTargetProof:
        return _attack_is_magical(next(row for row in reversed(history)
            if type(row) in pc_kernel_attack_types() and row.request.kernel_request.id == proof.resolution_id))
    return False


def _acknowledged_wound_is_magical(history, index, source):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    from towr.domain.pc_melee_result_models import PcProfileWoundProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof, PcCleavingProfileProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussProfileProof, PcBlunderbussTargetProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProfileAck
    from towr.domain.pc_martyr_models import PcMartyrProfileAck, PcMartyrWoundProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    proof, prefix = history[index], history[:index]
    producer = proof
    if type(proof) is PcProfileWoundProof:
        producer = next(row for row in reversed(prefix) if type(row) in pc_kernel_attack_types())
    elif type(proof) is PcCleavingProfileProof:
        producer = next(row for row in reversed(prefix) if type(row) is PcCleavingTargetProof
            and row.wave_id == proof.wave_id and row.request.target_id == proof.target_id)
    elif type(proof) is PcBlunderbussProfileProof:
        producer = next(row for row in reversed(prefix) if type(row) is PcBlunderbussTargetProof
            and row.resolution_id == proof.resolution_id and row.request.target_id == proof.target_id)
    elif type(proof) is PcPortalGiveGroundProfileAck:
        from towr.domain.pc_portal_give_ground_models import pc_portal_give_ground_profile_receipt
        producer, _ = pc_portal_give_ground_profile_receipt(prefix, proof)
    elif type(proof) is PcMartyrProfileAck:
        transfer = next(row for row in reversed(prefix) if type(row) is PcMartyrWoundProof
            and row.id == proof.transfer_id)
        for row in reversed(prefix):
            if type(row) in pc_kernel_attack_types():
                result = pc_kernel_resolution(row)
            elif type(row) in (PcMagicEffectProof, PcCleavingTargetProof, PcBlunderbussTargetProof):
                result = row.result
            else:
                from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
                if type(row) is not PcPortalGiveGroundProof:
                    continue
                result = row.fallback_result
            if result is transfer.obligation or getattr(result, 'deferred_character_wound', None) == transfer.obligation:
                return _producer_is_magical(row, prefix, source)
        return False
    return _producer_is_magical(producer, prefix, source)


def quickening_storm_charged(state, actor):
    """The first Charge is charged; subsequent releases need an accepted magical Wound."""
    from towr.domain.pc_npc_wound_models import acknowledged_brute_crossing
    history = state.history
    last = next((i for i in range(len(history)-1, -1, -1)
        if type(history[i]) is PcQuickeningStormActivationProof and history[i].actor_id == actor), None)
    if last is None:
        return True
    for index in range(len(history)-1, last, -1):
        crossing = acknowledged_brute_crossing(history,index)
        if crossing is None:
            continue
        target, change, _ = crossing
        if (target == actor and change.current_wounds > change.previous_wounds
                and _acknowledged_wound_is_magical(history,index,state.source)):
            return True
    return False


def _wave_ready(state):
    return (state.battlefield is not None and not state.pending and state.pending_wound is None
        and state.magic_pending is None and state.casting_window is None
        and state.ongoing_dispel_window is None and not state.interceptions)


def _storm_targets(state, actor):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_spatial_actor_id, pc_actor_injury
    from towr.domain.pc_bilocation_combat import (physical_spell_targets, bilocation_body_owners,
        bilocation_targets_by_placement)
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.pc_platter_models import platter_violent_targets
    spatial = state.battlefield.spatial
    zone = spatial.placement_for(pc_spatial_actor_id(state,actor)).zone_id
    owners = bilocation_body_owners(state)
    bodies = bilocation_targets_by_placement(state)
    targets = []
    for placement in physical_spell_targets(state,pc_active_actor_ids(state),origin=actor,reachable=True):
        spatial_id = placement if placement in owners else pc_spatial_actor_id(state,placement)
        if spatial.placement_for(spatial_id).zone_id != zone:
            continue
        if placement != actor:
            targets.append(placement)
        if placement not in owners:
            targets.extend(animal for animal in water_physical_subjects(state,placement)[1:]
                if not injury_is_defeated(pc_actor_injury(state,animal)))
    targets = platter_violent_targets(state,actor,tuple(dict.fromkeys(targets)))
    return targets, tuple((target,bodies[target]) for target in targets if target in bodies)


def _storm_actor(state):
    if not _wave_ready(state):
        return None
    turn = state.round_state.active_turn
    if turn is None or turn.actor_id in state.source.pc_activation_order:
        return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.brute_wound_models import brute_wound_source
    source = brute_wound_source(pc_actor_npc_snapshot(state,turn.actor_id).definition)
    return turn.actor_id if source is not None and source.quickening_storm else None


def expected_quickening_storm_activation(state):
    from towr.domain.pc_warped_form_models import current_warped_form
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    actor = _storm_actor(state)
    if actor is None or current_warped_form(state) is not None:
        return None
    charge = current_pc_charge(state,actor)
    if (charge is None or actor not in pc_combatant_actor_ids(state)
            or any(type(row) is PcQuickeningStormActivationProof
                and row.charge.source_request.id == charge.source_request.id for row in state.history)
            or not quickening_storm_charged(state,actor)):
        return None
    targets, bodies = _storm_targets(state,actor)
    return PcQuickeningStormActivationProof(charge,targets,body_targets=bodies)


def _finished_storm(state):
    from towr.domain.pc_warped_form_models import current_warped_form, PcWarpedFormEndProof
    actor = _storm_actor(state)
    turn = state.round_state.active_turn
    if actor is None or current_warped_form(state) is not None or not turn.action_slots:
        return None
    slot = turn.action_slots[-1]
    activation = next((row for row in reversed(state.history) if type(row) is PcQuickeningStormActivationProof
        and row.actor_id == actor and row.charge.round_state.round_number == state.round_state.round_number
        and row.charge.round_state.active_turn.action_slots[-1].index == slot.index),None)
    if (activation is None or not any(type(row) is PcWarpedFormEndProof
            and row.activation_id == activation.activation_id for row in state.history)
            or any(type(row) in (PcQuickeningStormCleanupProof, PcQuickeningStormChargeAbandonedProof)
                and row.activation_id == activation.activation_id for row in state.history)):
        return None
    return activation


def expected_quickening_storm_cleanup(state):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_actor_models import pc_actor_injury, pc_combatant_actor_ids
    from towr.domain.pc_monstrosity_attack_models import build_pc_monstrosity_strike
    from towr.domain.pc_cleaving_blow_models import current_cleaving_wave, expected_cleaving_start
    from towr.domain.pc_blunderbuss_models import current_pc_blunderbuss_wave
    from towr.domain.pc_weapon_area_models import current_weapon_area
    activation = _finished_storm(state)
    if activation is None or not state.round_state.active_turn.action_slots[-1].closed:
        return None
    attack = next((row for row in reversed(state.history) if type(row) is PcAttackProof
        and row.request.charge_movement == activation.charge),None)
    if (attack is None or activation.actor_id not in pc_combatant_actor_ids(state)
            or current_cleaving_wave(state) is not None or expected_cleaving_start(state) is not None
            or current_pc_blunderbuss_wave(state) is not None or current_weapon_area(state) is not None
            or build_pc_monstrosity_strike(state) is not None):
        return None
    injury = pc_actor_injury(state,activation.actor_id)
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    after = injury if Condition.STAGGERED in _independent_conditions(state,activation.actor_id) else replace(
        injury, conditions=injury.conditions.without_condition(Condition.STAGGERED))
    return PcQuickeningStormCleanupProof(activation.activation_id,activation.actor_id,attack.request.id,injury,after)


def expected_quickening_storm_charge_abandonment(state):
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    from towr.domain.pc_actor_models import pc_combatant_actor_ids, pc_actor_injury, pc_attack_target_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    activation = _finished_storm(state)
    if activation is None:
        return None
    turn = state.round_state.active_turn
    slot = turn.action_slots[-1]
    if slot.closed:
        return None
    actor, target = activation.actor_id, activation.charge.target_id
    if (actor in pc_combatant_actor_ids(state) and target in pc_attack_target_ids(state,actor)
            and battlefield_range(state.battlefield,actor,target) is RangedWeaponRange.CLOSE
            and not any(pc_actor_injury(state,actor).conditions.has(condition) for condition in (
                Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN))
            and current_pc_charge(state,actor) is not None):
        return None
    abandonment = CombatActionAbandonment(activation.activation_id + ':abandoned',activation.activation_id,
        actor,state.round_state.round_number,slot.index,slot.declaration,
        rule_id=QUICKENING_STORM_ABANDONMENT_RULE_ID)
    clock = replace(state.round_state,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],
        replace(slot,abandonment=abandonment))))
    return PcQuickeningStormChargeAbandonedProof(activation.activation_id, abandonment, clock)

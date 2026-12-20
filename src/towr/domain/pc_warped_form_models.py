"""Source-bound Skin Wolf end phase; an ordered wave is not an Attack action."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_weighted_net_models import PcNetDrop
    from towr.domain.nearby_profile_defeat_models import NearbyProfileDefeatSource

from towr.domain.condition_models import Condition, StaggerChoice
from towr.domain.injury_models import ProfileInjuryState, ProfileStateChangeRequest
from towr.domain.minion_defeat_models import MinionDefeatDecision
from towr.domain.resolution_models import StaggerImpactRequest, StaggerImpactResult, TargetInjuryPolicy
from towr.domain.pc_npc_ability_models import pc_npc_stagger_defeat_spec
from towr.domain.pc_flagellant_models import pc_flagellant_first_stagger_spec

SKIN_WOLF_DEFINITION_ID = 'pc-book-npc:skin_wolf'
WARPED_FORM_RULE_ID = 'RULE-PROFILE-MONSTER-011:warped-form'


def _ids(*values):
    if any(type(value) is not str or not value.strip() for value in values):
        raise TypeError('Warped Form requires exact nonempty source IDs')


@dataclass(frozen=True, slots=True)
class PcWarpedFormActivationProof:
    activation_id: str
    actor_id: str
    previous_injury: ProfileInjuryState
    injury: ProfileInjuryState
    target_ids: tuple[str, ...]

    def __post_init__(self):
        _ids(self.activation_id, self.actor_id)
        if type(self.target_ids) is not tuple:
            raise TypeError('wave snapshot must be an exact ordered tuple')
        _ids(*self.target_ids)
        if len(set(self.target_ids)) != len(self.target_ids) or self.actor_id in self.target_ids:
            raise ValueError('wave snapshot cannot duplicate targets or include its caster')
        for injury in (self.previous_injury, self.injury):
            if type(injury) is not ProfileInjuryState:
                raise TypeError('Warped Form retains exact cost/heal injury states')
            replace(injury)


@dataclass(frozen=True, slots=True)
class PcWarpedFormTargetProof:
    activation_id: str
    request: StaggerImpactRequest
    result: StaggerImpactResult

    def __post_init__(self):
        _ids(self.activation_id)
        if type(self.request) is not StaggerImpactRequest or type(self.result) is not StaggerImpactResult:
            raise TypeError('wave target requires its exact Stagger impact receipt')
        replace(self.request)
        replace(self.result)


@dataclass(frozen=True, slots=True)
class PcWarpedFormProfileProof:
    activation_id: str
    target_id: str
    source: ProfileStateChangeRequest
    decision: MinionDefeatDecision | None
    defeat_source:NearbyProfileDefeatSource|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _ids(self.activation_id, self.target_id)
        if type(self.source) is not ProfileStateChangeRequest:
            raise TypeError('wave Wound ACK requires its exact profile change')
        replace(self.source)
        if self.defeat_source is not None:
            from towr.domain.nearby_profile_defeat_models import NearbyProfileDefeatSource
            if type(self.defeat_source) is not NearbyProfileDefeatSource or replace(self.defeat_source)!=self.defeat_source:
                raise TypeError('wave defeat retains its actual typed nearby GM source')
            if self.decision is not None or not self.source.defeated or self.defeat_source.target_id!=self.target_id:
                raise ValueError('nearby scene outcome is only a fallback for actual target defeat')
        if self.decision is not None:
            if type(self.decision) is not MinionDefeatDecision:
                raise TypeError('wave defeat requires its exact GM disposition')
            replace(self.decision)


@dataclass(frozen=True, slots=True)
class PcWarpedFormMinionDefeatProof:
    activation_id: str
    target_id: str
    weighted_net_drops: tuple[PcNetDrop, ...] = field(default=(),kw_only=True)

    def __post_init__(self):
        _ids(self.activation_id, self.target_id)


@dataclass(frozen=True, slots=True)
class PcWarpedFormEndProof:
    activation_id: str

    def __post_init__(self):
        _ids(self.activation_id)


def current_warped_form(state):
    """The single open activation, retained independently of the action target."""
    from towr.domain.pc_interceptor_models import interceptor_suspends_phase
    closed={proof.activation_id for proof in state.history if type(proof) is PcWarpedFormEndProof}
    for proof in reversed(state.history):
        if (type(proof) is PcWarpedFormActivationProof and proof.activation_id not in closed
                and not interceptor_suspends_phase(state,proof)):
            return proof
    return None


def _close_companion_targets(state, actor):
    """Freeze actual detached creatures after the explicitly ordered roster."""
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    active = set(pc_active_actor_ids(state))
    companions = tuple(row.snapshot.state.actor_id for row in state.companions
        if row.snapshot.state.actor_id in active)
    if not companions:
        return ()
    if state.battlefield is None:
        raise ValueError('retained wave targets require their actual battlefield Close geometry')
    return tuple(target for target in companions
        if battlefield_range(state.battlefield, actor, target) is RangedWeaponRange.CLOSE)


def expected_pc_warped_form_activation(state):
    if getattr(state,'interceptions',()):return None
    turn = state.round_state.active_turn
    if (turn is None or state.pending or state.pending_wound is not None
            or not turn.action_slots or not all(slot.closed for slot in turn.action_slots)):
        return None
    policy = next((p for p in state.source.npc_warped_form_policies if p.actor_id == turn.actor_id), None)
    if policy is None:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    activation_id = pc_melee_action_id(state, turn.actor_id) + ':warped-form'
    if any(type(p) is PcWarpedFormActivationProof and p.activation_id == activation_id for p in state.history):
        return None
    enemy = state.enemy(turn.actor_id)
    before = enemy.state.injury
    if (enemy.definition.id != SKIN_WOLF_DEFINITION_ID or before.defeated or before.wounds == 0
            or before.conditions.has(Condition.STAGGERED) or turn.actor_id in state.exited_npc_ids):
        return None
    # Admission permits fresh physical melee sources only: every Wound in this
    # scenario comes from physical weapons or their non-fire Stagger consequences.
    # Unknown initial Wounds, magic and external producers are excluded by source.
    after = replace(before, wounds=before.wounds-1,
        conditions=before.conditions.with_condition(Condition.STAGGERED))
    from towr.domain.pc_actor_models import pc_active_actor_ids
    live = set(pc_active_actor_ids(state))
    from towr.domain.pc_platter_models import platter_violent_targets
    return PcWarpedFormActivationProof(activation_id, turn.actor_id, before, after,
        platter_violent_targets(state,turn.actor_id,(*tuple(actor for actor in policy.close_actor_ids if actor in live),
            *_close_companion_targets(state, turn.actor_id))))


def next_warped_form_target(state):
    activation = current_warped_form(state)
    if activation is None or state.pending or state.pending_wound is not None:
        return None
    targets = tuple(p.request.target_id for p in state.history
        if type(p) is PcWarpedFormTargetProof and p.activation_id == activation.activation_id)
    if targets != activation.target_ids[:len(targets)]:
        raise ValueError('wave targets changed their committed snapshot order')
    if len(targets) == len(activation.target_ids):
        return None
    actor = activation.target_ids[len(targets)]
    if actor in state.source.pc_activation_order:
        injury = state.participant(actor).injury
        policy = TargetInjuryPolicy.PLAYER
        coward = first = None
    else:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_companion
        enemy = pc_actor_npc_snapshot(state, actor)
        injury = enemy.state.injury
        policy = enemy.definition.injury_policy
        if pc_companion(state, actor) is not None:
            from towr.domain.pc_undead_minion_models import pc_undead_minion_source
            from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec
            coward = undead_minion_stagger_defeat_spec(pc_undead_minion_source(state, actor), actor)
            first = None
        else:
            coward = pc_npc_stagger_defeat_spec(enemy.definition)
            first = pc_flagellant_first_stagger_spec(state, actor)
    from towr.domain.talent_injury_models import hardy_wound_dice_modifiers
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_oath_models import pc_oath_wound_options
    return StaggerImpactRequest(activation.activation_id+':target:'+actor, actor, policy, injury,
        state.source.facts.can_leave_zone, False, minion_stagger_defeat=coward, first_stagger_wound=first,
        wound_negation_options=pc_oath_wound_options(state,actor),
        living_profile_harm=_nearby_living_permission(state,actor,activation.activation_id+':target:'+actor,injury),
        wound_dice_modifiers=(hardy_wound_dice_modifiers(actor_acquired_talents(state,actor))
            if policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION) else ()))


def _nearby_living_permission(state,actor,identifier,injury):
    if type(injury) is not ProfileInjuryState or not injury.defeated:return None
    from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
    ledger=next((row for row in state.morr_protections if row.target_id==actor),None)
    if ledger is None:return None
    return MorrProfileHarmPermission(ledger,identifier+':wound')


def warped_form_profile_decision(state,activation,target):
    if not target.result.profile_wound.state_change.defeated:return None
    policy=next(row for row in state.source.npc_warped_form_policies if row.actor_id==activation.actor_id)
    return next((row for row in policy.npc_defeat_decisions if row.target_id==target.request.target_id),None)


def warped_form_profile_source(state,activation,target,decision):
    from towr.domain.nearby_profile_defeat_models import nearby_profile_defeat_source
    wound=target.result.profile_wound
    return nearby_profile_defeat_source(state,activation.activation_id,activation.actor_id,target.request.target_id,
        defeated=wound.state.defeated and wound.wounds_inflicted>0,exact_decision=decision)


class WarpedFormDecisions:
    def choose_repeated_stagger(self, *, request, allowed_choices):
        if StaggerChoice.SUFFER_WOUND not in allowed_choices:
            raise ValueError('wave requires the admitted suffer-Wound strategy')
        return StaggerChoice.SUFFER_WOUND

    def choose_wound_negation(self, *, request, table_roll, options):
        return self._negation(options)

    def choose_profile_wound_negation(self, *, request, options):
        return self._negation(options)

    def _negation(self, options):
        from towr.domain.pc_oath_models import LadyWoundDecisions
        selected = LadyWoundDecisions(None)._choice(options)
        if options and selected is None:
            raise ValueError('external Wound negations are outside this source')
        return selected


def canonical_warped_form_impact(request, recorded, *, state=None):
    """Retain the wave tactic, recorded dice and source-bound Martyr obligation.

    Native projections supply their actual before frame. Component replay
    authenticates the recorded obligation without claiming native admission.
    """
    from towr.rules.stagger_impact_resolution import resolve_stagger_impact
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.wound_expiry_models import _readmit_children
    if type(request) is not StaggerImpactRequest or type(recorded) is not StaggerImpactResult:
        raise TypeError('wave retains its actual typed Stagger impact and result')
    _readmit_children(request);_readmit_children(recorded)
    if not _same(request,replace(request)):
        raise ValueError('wave changed its actual Stagger impact preparation')
    values = tuple(recorded.character_wound.table_roll.values) if recorded.character_wound is not None else ()
    class Dice:
        index = 0
        def randint(self, lower, upper):
            if self.index == len(values):
                raise ValueError('wave receipt omitted a required Wound die')
            value = values[self.index]
            self.index += 1
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError('wave Wound dice require exact in-range integers')
            return value
    dice = Dice()
    class RecordedDecisions(WarpedFormDecisions):
        def talisman_protection(self, **kwargs):
            from towr.domain.talisman_protection_models import RecordedTalismanProtection
            return RecordedTalismanProtection(recorded).talisman_protection(**kwargs)

        def intercept_familiar_wound(self,*,request):
            from towr.domain.familiar_wound_interception_models import validate_familiar_wound_interception
            receipt=recorded.familiar_destruction
            if receipt is not None:validate_familiar_wound_interception(request,receipt)
            return receipt
        def defer_character_wound(self,*,request):
            marker=recorded.deferred_character_wound
            if marker is None:return False
            if not _same(request,marker.source_request):
                raise ValueError('wave changed its actual unrolled Wound source')
            return True
    from towr.domain.pc_oath_models import LadyWoundDecisions
    result = resolve_stagger_impact(request, dice, decisions=LadyWoundDecisions(RecordedDecisions()))
    if dice.index != len(values):
        raise ValueError('wave receipt invented unused Wound dice')
    if not _same(recorded,result):
        raise ValueError('wave changed its actual recorded impact or mandatory suffer-Wound tactic')
    if state is not None:
        from towr.domain.pc_martyr_models import validate_pc_martyr_interception
        validate_pc_martyr_interception(state,result,request.target_id)
    return result

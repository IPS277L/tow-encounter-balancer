"""Native Monstrosity Attack continuation (GM1.1 VII92,174)."""
from dataclasses import dataclass

from towr.domain.injury_models import MonstrosityImpactChoice
from towr.domain.monstrosity_models import MONSTROSITY_RULE_ID, MonstrosityReactionKind
from towr.domain.resolution_models import (
    MonstrosityReactionRequest, MonstrosityReactionResolutionRequest,
    MonstrosityReactionResolutionResult, UndeadMonstrosityReactionSpec,
    MonstrousFlightReactionSpec, MonstrousFlightReactionContext, GiveGroundDestinationPreference,
    UnsteadyReactionSpec, ReactorZoneHazardRequest, MonstrousRegenerationReactionSpec, SuppressRegenerationNextTurnRequest,
)
from towr.domain.test_models import Skill


def actor_monstrosity(state, actor):
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    actor = bilocation_body_owners(state).get(actor, actor)
    if actor in state.source.pc_activation_order:
        return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return pc_actor_npc_snapshot(state, actor).definition.monstrosity


def effective_actor_monstrosity(state,actor):
    from towr.domain.pc_mount_models import mounted_monster_body
    body=mounted_monster_body(state,actor)
    return actor_monstrosity(state,actor) if body is None else body.snapshot.definition.monstrosity


TERRIFYING_RULE_ID = 'RULE-NPC-005:terrifying'


def terrifying_attack_effects(state,actor):
    from towr.domain.pc_mount_models import mounted_monster_body
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.attack_models import ConditionOnGiveGroundOrWoundSpec
    from towr.domain.condition_models import Condition, EffectClassification
    body = mounted_monster_body(state,actor) or pc_companion(state,actor)
    from towr.domain.pc_troll_hag_models import actor_troll_hag
    source = actor_monstrosity(state,actor) if body is None else body.snapshot.definition.monstrosity
    if (source is None or not source.terrifying) and not actor_troll_hag(state,actor):return ()
    return (ConditionOnGiveGroundOrWoundSpec(Condition.BROKEN,TERRIFYING_RULE_ID,EffectClassification.PSYCHOLOGICAL),)


def undead_monstrosity(state, actor):
    source = actor_monstrosity(state, actor)
    return source is not None and source.reaction is MonstrosityReactionKind.UNDEAD


def monstrosity_reaction_spec(state, actor):
    source = actor_monstrosity(state, actor)
    return None if source is None else source.reaction_spec


def mounted_reaction_source(state,target):
    from towr.domain.pc_mount_models import mounted_monster_body
    from towr.domain.resolution_models import MountedMonstrosityReactionSource
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    body=mounted_monster_body(state,target)
    if body is None:return None
    actor=body.snapshot.state.actor_id
    return MountedMonstrosityReactionSource(actor,body.snapshot.definition.monstrosity.reaction_spec,
        body.snapshot.state.injury,pc_undead_psychological_immunities(state,actor))


def monstrosity_miss_immunity(state, actor, skill):
    if skill is Skill.MELEE and effective_actor_monstrosity(state, actor) is not None:
        return MONSTROSITY_RULE_ID
    return None


def monstrosity_impact_choice(state, request, target):
    relative_id = request.id.removeprefix(state.source.id + ':')
    selected = next((row for row in state.source.monstrosity_reactions
        if row.impact_id == relative_id and (row.target_id == target or row.arrival_source is not None
            and row.arrival_source.actor(state) == target)), None)
    return (MonstrosityImpactChoice.SUFFER_WOUND if selected is None
        else MonstrosityImpactChoice.TRIGGER_REACTION)


@dataclass(frozen=True, slots=True)
class PcMonstrosityReactionProof:
    request: MonstrosityReactionResolutionRequest
    result: MonstrosityReactionResolutionResult

    @property
    def id(self):
        return self.request.id


def build_monstrosity_reaction(state):
    if not state.pending or type(state.pending[0]) is not MonstrosityReactionRequest:
        return None
    from towr.domain.pc_demigryph_models import latest_pc_kernel_attack, pc_kernel_resolution
    from towr.domain.pc_actor_models import pc_actor_injury
    source = state.pending[0]
    attack = latest_pc_kernel_attack(state, kernel_request_id=source.resolution_id)
    target = source.target_id
    mounted=attack.request.kernel_request.mounted_monstrosity
    actual_target=attack.request.target_id if mounted is None else mounted.body_id
    if (source not in pc_kernel_resolution(attack).follow_ups or source.target_id != target
            or actual_target!=target
            or state.pending_actor_id != target or source.reaction != monstrosity_reaction_spec(state, target)):
        raise ValueError('Monstrosity reaction requires its actual target, impact and profile')
    if type(source.reaction) not in (UndeadMonstrosityReactionSpec, MonstrousFlightReactionSpec, UnsteadyReactionSpec, MonstrousRegenerationReactionSpec):
        raise ValueError('Monstrosity reaction requires its implemented native execution')
    return MonstrosityReactionResolutionRequest(source.resolution_id + ':reaction', source,
        pc_actor_injury(state, target), reaction_context(state,source,attack.request.actor_id))


def reaction_context(state, source, attacker, *, allow_friendly_source=False):
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    from towr.domain.pc_mount_models import _rider_source
    from towr.domain.resolution_models import UndeadMonstrosityReactionContext, BoneDragonRider
    body=pc_attached_monstrosity(state,source.target_id)
    if type(source.reaction) is UndeadMonstrosityReactionSpec and body is not None:
        from towr.domain.pc_give_ground_models import pc_give_ground_context
        context=pc_give_ground_context(state,source.target_id,attacker,allow_friendly_source=allow_friendly_source)
        return UndeadMonstrosityReactionContext(BoneDragonRider(_rider_source(state,body.rider_id).rider_kind.value),
            context.given_this_round,context.can_leave)
    if type(source.reaction) is not MonstrousFlightReactionSpec:
        return None
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    context = pc_give_ground_context(state, source.target_id, attacker,
        allow_friendly_source=allow_friendly_source,
        destination_preference=GiveGroundDestinationPreference.VERTICAL_MIDAIR_IF_ABLE)
    return MonstrousFlightReactionContext(context.given_this_round, context.can_leave)


def selected_undead_reaction(state,request,choices):
    from towr.domain.resolution_models import UndeadMonstrosityReactionChoice as Choice
    relative=request.source.resolution_id.removeprefix(state.source.id+':')+':monstrosity-impact'
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    body=pc_attached_monstrosity(state,request.source.target_id)
    targets=(request.source.target_id,) if body is None else (request.source.target_id,body.rider_id)
    declared=next((row.undead_outcome for row in state.source.monstrosity_reactions
        if row.impact_id==relative and (row.target_id in targets or row.arrival_source is not None
            and row.arrival_source.actor(state) in targets)),None)
    if declared is not None and declared in choices:return declared
    return Choice.GIVE_GROUND if Choice.GIVE_GROUND in choices else Choice.SUFFER_WOUND


class NativeMonstrosityDecisions:
    def __init__(self,state,base):self.state,self.base=state,base
    def __getattr__(self,name):return getattr(self.base,name)
    def choose_undead_monstrosity_reaction(self,*,request,owner,choices):
        return selected_undead_reaction(self.state,request,choices)


def monstrosity_pending_actor(state):
    if not state.pending:
        return None
    if type(state.pending[0]) is MonstrosityReactionRequest:
        request = build_monstrosity_reaction(state)
        return request.source.target_id
    reaction = current_monstrosity_reaction(state)
    return None if reaction is None else reaction.request.source.target_id


def current_monstrosity_reaction(state):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    reaction = None
    for proof in reversed(state.history):
        if type(proof) is PcMonstrosityReactionProof and reaction is None:
            reaction = proof
        if type(proof) in pc_kernel_attack_types():
            if reaction is None or reaction.request.source.resolution_id != proof.request.kernel_request.id:
                return None
            original = pc_kernel_resolution(proof).follow_ups
            source = reaction.request.source
            if source not in original:
                return None
            queue = (*reaction.result.follow_ups, *original[original.index(source)+1:])
            return reaction if state.pending and any(state.pending == queue[index:]
                for index in range(len(reaction.result.follow_ups))) else None
    return None


def resolve_pc_monstrosity_reaction(state, rng, decisions):
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.rules.monstrosity_reaction_resolution import resolve_monstrosity_reaction
    request = build_monstrosity_reaction(state)
    if request is None:
        return None
    result = resolve_monstrosity_reaction(request, rng,
        decisions=NativeMonstrosityDecisions(state,pc_martyr_decisions(state, LadyWoundDecisions(decisions))))
    return PcMonstrosityReactionProof(request, result)


def project_monstrosity_reaction(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_npc_update
    from towr.domain.pc_talisman_protection import validate_native_protection
    from towr.rules.kernel import _NoProfileImpactDice
    from towr.rules.monstrosity_reaction_resolution import resolve_monstrosity_reaction
    request = build_monstrosity_reaction(state)
    if request is None:
        raise ValueError('Monstrosity reaction is detached from its actual pending impact')
    _same(proof.request, request, 'Monstrosity reaction changed its actual source')
    target = request.source.target_id
    validate_native_protection(state, proof.result, target)
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    from towr.domain.talisman_protection_models import RecordedTalismanProtection
    class RecordedReaction(RecordedTalismanProtection):
        def choose_profile_wound_negation(self, **_):
            return self.result.negated_by_rule_id

    replay = RecordedReaction(proof.result.profile_wound)
    expected = resolve_monstrosity_reaction(request, _NoProfileImpactDice(),
        decisions=NativeMonstrosityDecisions(state,pc_martyr_decisions(state, LadyWoundDecisions(replay))))
    _same(proof.result, expected, 'Monstrosity reaction changed its actual consequences')
    pending = (*native_monstrosity_follow_ups(expected), *state.pending[1:])
    return dict(**pc_actor_npc_update(state, target, injury=expected.state),
        pending=pending, pending_actor_id=target if pending else None)


def native_monstrosity_follow_ups(result):
    # The actual new Prone state owns the zone wave for every fall source.
    return tuple(row for row in result.follow_ups if type(row) not in (ReactorZoneHazardRequest,SuppressRegenerationNextTurnRequest))


def actual_profile_attack_wound(state, attack):
    from towr.domain.pc_demigryph_models import pc_kernel_resolution
    reaction = current_monstrosity_reaction(state)
    if reaction is not None and reaction.request.source.resolution_id == attack.request.kernel_request.id:
        return reaction.result.profile_wound
    return pc_kernel_resolution(attack).profile_wound


def actual_profile_attack_target(state,attack):
    reaction=current_monstrosity_reaction(state)
    if reaction is not None and reaction.request.source.resolution_id==attack.request.kernel_request.id:
        return reaction.request.source.target_id
    return attack.request.target_id


def magic_monstrosity_impact(state, task):
    from towr.domain.injury_models import MonstrosityImpactRequest
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_models import _magic_resilience
    from towr.rules.monstrosity_resolution import resolve_monstrosity_impact
    resilience = _magic_resilience(state,task.target_id)
    request = MonstrosityImpactRequest(task.id+':monstrosity-impact',
        pc_actor_injury(state,task.target_id),task.value,
        resilience.without_armour if task.ignores_armour else resilience.total)

    class MagicChoice:
        def choose_monstrosity_impact(self, *, request, owner, choices):
            return monstrosity_impact_choice(state, request, task.target_id)

    return resolve_monstrosity_impact(request,decisions=MagicChoice())


def magic_monstrosity_request(state,task,wound):
    source = MonstrosityReactionRequest(task.id,monstrosity_reaction_spec(state,task.target_id),
        additional_profile_wounds=wound.additional_wounds,wound_negation_options=wound.negation_options,
        target_id=task.target_id)
    return MonstrosityReactionResolutionRequest(task.id,source,wound.state,
        reaction_context(state,source,magic_reaction_attacker(state,task),allow_friendly_source=True))


def magic_reaction_attacker(state, task):
    from towr.domain.pc_hail_arrow_models import hail_task_shot
    from towr.domain.pc_screaming_skull_models import committed_skull_hit
    hail = hail_task_shot(state,task)
    if hail is not None:
        return hail.actor_id
    skull = committed_skull_hit(state,task)
    if skull is not None:
        return skull.order.caster_id
    return state.magic_pending.caster_id

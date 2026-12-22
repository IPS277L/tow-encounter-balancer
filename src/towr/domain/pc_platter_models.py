"""Confirmed shared meal and its protection from violence (GM1.1 VI90)."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.pc_bilocation_models import BilocationBody


PLATTER_RULE_ID = 'RULE-MAGIC-ITEM-007:platter-of-peace'


class PlatterEndReason(str, Enum):
    EMPTY = 'empty'
    REMOVED = 'removed'


def _identifier(value):
    if type(value) is not str or not value.strip() or value != value.strip():
        raise ValueError('Platter of Peace requires an actual nonempty source identifier')


class PlatterArrivalKind(str, Enum):
    MOUNT_COMPANION = 'mount_companion'
    PRAYER_SUMMON = 'prayer_summon'
    MIRACLE_REINFORCEMENT = 'miracle_reinforcement'
    DAEMON_RIFT = 'daemon_rift'
    RAISED_SKELETON = 'raised_skeleton'
    SPECTRAL_STEED = 'spectral_steed'


@dataclass(frozen=True, slots=True)
class PlatterArrivalSource:
    kind: PlatterArrivalKind
    owner_id: str
    occurrence: int = 1
    source_id: str | None = None
    reinforcement_id: str | None = None

    def __post_init__(self):
        if type(self.kind) is not PlatterArrivalKind:
            raise TypeError('Platter arrival requires its exact source kind')
        _identifier(self.owner_id)
        if type(self.occurrence) is not int or self.occurrence < 1:
            raise ValueError('Platter arrival requires its positive occurrence')
        if self.kind in (PlatterArrivalKind.MIRACLE_REINFORCEMENT,PlatterArrivalKind.RAISED_SKELETON,
                PlatterArrivalKind.SPECTRAL_STEED):
            _identifier(self.source_id)
        elif self.source_id is not None:
            raise ValueError('Platter arrival kind has no separate source ID')
        if self.kind is PlatterArrivalKind.MIRACLE_REINFORCEMENT:
            _identifier(self.reinforcement_id)
        elif self.reinforcement_id is not None:
            raise ValueError('Platter reinforcement ID belongs to an actual Miracle offer')
        if self.kind is PlatterArrivalKind.MOUNT_COMPANION and self.occurrence != 1:
            raise ValueError('An original mount companion has one physical identity')

    def validate_scene(self,scene,actor_ids):
        if self.owner_id not in actor_ids:
            raise ValueError('Platter arrival requires its guaranteed original owner')
        context = scene.faith_context
        kind = self.kind
        if kind is PlatterArrivalKind.MIRACLE_REINFORCEMENT:
            if context is None or not any(offer.id == self.source_id
                    and (not offer.actor_ids or self.owner_id in offer.actor_ids)
                    and any(spec.id == self.reinforcement_id for spec in offer.reinforcements)
                    for offer in context.miracle_offers):
                raise ValueError('Platter arrival requires its actual Miracle offer and reinforcement spec')
        elif kind is PlatterArrivalKind.PRAYER_SUMMON:
            if context is None or context.summon_defeat_disposition is None:
                raise ValueError('Platter summon requires an actual declared Prayer summon scene')
        elif kind is PlatterArrivalKind.DAEMON_RIFT:
            if not any(row.caster_id == self.owner_id for row in scene.daemon_rifts):
                raise ValueError('Platter daemon requires its actual Rift declaration')
        elif kind is PlatterArrivalKind.RAISED_SKELETON:
            if not any(row.corpse_id == self.source_id and row.raising is not None
                    and self.owner_id in row.ritual_access_actor_ids for row in scene.necromancy_corpses):
                raise ValueError('Platter skeleton requires its actual declared corpse and caster access')
        elif kind is PlatterArrivalKind.SPECTRAL_STEED:
            if not any(row.id == self.source_id and row.caster_id == self.owner_id
                    for row in scene.spectral_steeds):
                raise ValueError('Platter spectral steed requires its actual declared source')

    def actor(self,state,*,require_present=True):
        """Count actual arrivals including departed predecessors, then check presence."""
        kind = self.kind
        owner = self.owner_id
        matches = ()
        if kind is PlatterArrivalKind.MOUNT_COMPANION:
            from towr.domain.pc_spectral_steed_models import spectral_rider
            from towr.domain.pc_mount_models import actor_source_mount, CombatMount
            original = (state.source.participant(owner) if owner in state.source.pc_activation_order
                else state.source.npc(owner).definition.generated_components)
            if type(actor_source_mount(original)) is not CombatMount or spectral_rider(state,owner) is not None:
                return None
            matches = tuple(row.snapshot.state.actor_id for row in state.companions
                if row.rider_id == owner and row.retained_since_round is not None)
        elif kind is PlatterArrivalKind.SPECTRAL_STEED:
            from towr.domain.pc_spectral_steed_models import arrivals_from_history,spectral_arrivals
            arrivals = tuple(row for row in arrivals_from_history(state.history)
                if row.source.caster_id == owner and row.source.id == self.source_id)
            if len(arrivals) < self.occurrence:
                return None
            arrival = arrivals[self.occurrence-1]
            if not any(row.effect_id==arrival.effect_id for row in spectral_arrivals(state)):
                return None
            actor = arrival.companion.snapshot.state.actor_id
            return actor if _present_diner(state,actor) else None
        elif kind is PlatterArrivalKind.PRAYER_SUMMON:
            matches = tuple(row.source.actor_id for row in state.summons if row.source.summoner_id == owner)
        else:
            from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival
            from towr.domain.pc_daemon_rift_models import PcDaemonArrival
            from towr.domain.pc_raise_dead_models import RaisedSkeletonArrival
            for row in state.reinforcements:
                source = row.source
                if source.summoner_id != owner:
                    continue
                arrival = source.arrival
                if (kind is PlatterArrivalKind.DAEMON_RIFT and type(arrival) is PcDaemonArrival
                    or kind is PlatterArrivalKind.RAISED_SKELETON and type(arrival) is RaisedSkeletonArrival
                        and arrival.corpse.corpse_id == self.source_id
                    or kind is PlatterArrivalKind.MIRACLE_REINFORCEMENT and type(arrival) is MiracleReinforcementArrival
                        and source.proof.offer.id == self.source_id and arrival.spec.id == self.reinforcement_id):
                    matches = (*matches,source.actor_id)
        if len(matches) < self.occurrence:
            return None
        actor = matches[self.occurrence-1]
        return actor if not require_present or _present_diner(state,actor) else None


def _present_diner(state,actor):
    from towr.domain.pc_miracle_patient_models import miracle_patient_present
    from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
    from towr.domain.pc_beast_command_models import pc_beast_departed_actor_ids
    return (actor not in state.exited_npc_ids and actor not in rift_departed_actor_ids(state)
        and actor not in pc_beast_departed_actor_ids(state) and miracle_patient_present(state,actor))


@dataclass(frozen=True, slots=True)
class PlatterDiner:
    actor_id: str | None = None
    first_round: int = 1
    last_round: int | None = None
    body: BilocationBody | None = None
    arrival_source: PlatterArrivalSource | None = None

    def __post_init__(self):
        if (self.actor_id is None) == (self.arrival_source is None):
            raise ValueError('Platter diner requires exactly one original actor or arrival source')
        if self.actor_id is not None:
            _identifier(self.actor_id)
        else:
            if type(self.arrival_source) is not PlatterArrivalSource or self.body is not None:
                raise ValueError('Platter arrival requires its exact independent physical source')
            replace(self.arrival_source)
        if type(self.first_round) is not int or self.first_round < 1:
            raise ValueError('Platter diner requires an actual positive first round')
        if self.last_round is not None and (type(self.last_round) is not int
                or self.last_round < self.first_round):
            raise ValueError('Platter diner requires an ordered participation interval')
        if self.body is not None and (type(self.body) is not BilocationBody
                or self.body.value not in ('first','second')):
            raise ValueError('Platter diner requires its actual physical body')


@dataclass(frozen=True, slots=True)
class PlatterOfPeace:
    id: str
    gm_confirmation_id: str
    diners: tuple[PlatterDiner,...]
    end_round: int | None = None
    end_reason: PlatterEndReason | None = None

    def __post_init__(self):
        _identifier(self.id)
        _identifier(self.gm_confirmation_id)
        if type(self.diners) is not tuple or len(self.diners) < 2:
            raise ValueError('Platter of Peace requires a confirmed shared meal')
        for diner in self.diners:
            if type(diner) is not PlatterDiner:
                raise TypeError('Platter of Peace requires typed immutable diner sources')
            replace(diner)
        for index, diner in enumerate(self.diners):
            for other in self.diners[index+1:]:
                if (diner.actor_id==other.actor_id and diner.body==other.body
                        and diner.arrival_source==other.arrival_source
                        and (diner.last_round is None or other.first_round<=diner.last_round)
                        and (other.last_round is None or diner.first_round<=other.last_round)):
                    raise ValueError('Platter diner participation intervals cannot overlap')
        if (self.end_round is None) != (self.end_reason is None):
            raise ValueError('Platter ending requires its round and actual reason')
        if self.end_round is not None and (type(self.end_round) is not int or self.end_round<1
                or type(self.end_reason) is not PlatterEndReason):
            raise ValueError('Platter ending requires a positive round and empty/removed source')
        if self.end_round is not None and any(row.first_round>=self.end_round for row in self.diners):
            raise ValueError('Platter participation cannot start after its confirmed ending')


def validate_platter_scene(platter, actor_ids, max_rounds, *, bilocated_ids=(), scene=None):
    if platter is None:
        return
    if type(platter) is not PlatterOfPeace:
        raise TypeError('Platter of Peace requires its complete typed scene source')
    replace(platter)
    if platter.end_round is not None and platter.end_round>max_rounds+1:
        raise ValueError('Platter ending must lie within the scene or its next round')
    for diner in platter.diners:
        if diner.arrival_source is not None:
            if scene is None:
                raise ValueError('Platter arrival requires its actual battlefield declaration')
            diner.arrival_source.validate_scene(scene,actor_ids)
        elif diner.actor_id not in actor_ids:
            raise ValueError('Platter diner must belong to the actual scene')
        if diner.first_round>max_rounds or diner.last_round is not None and diner.last_round>max_rounds:
            raise ValueError('Platter participation requires actual scene rounds')
        if diner.body is not None and diner.actor_id not in bilocated_ids:
            raise ValueError('Platter physical body requires its actual Bilocation source')


def _platter(state):
    scene = state.source.battlefield
    return None if scene is None else scene.platter_of_peace


def _diner_placement(state, diner):
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    if diner.arrival_source is not None:
        return diner.arrival_source.actor(state)
    return declared_bilocation_placement(state,diner.actor_id,diner.body)


def platter_diners(state):
    source = _platter(state)
    if source is None:
        return frozenset()
    number = state.round_state.round_number
    if source.end_round is not None and number>=source.end_round:
        return frozenset()
    return frozenset(placement for row in source.diners
        if row.first_round<=number and (row.last_round is None or number<=row.last_round)
        if (placement:=_diner_placement(state,row)) is not None)


def platter_prevents_violence(state,actor,target):
    if actor==target or actor is None or target is None:
        return False
    diners = platter_diners(state)
    if target not in diners:
        return False
    return actor in diners or controlled_violence_owner(state,actor) in diners


def controlled_violence_owner(state, actor):
    from towr.domain.pc_beast_command_models import pc_beast_command
    from towr.domain.faith_beast_goal_models import BeastGoalKind
    command = pc_beast_command(state,actor)
    if command is not None and command.goal is not None and command.goal.kind is BeastGoalKind.ATTACK:
        return command.result.source.activation.actor_id
    from towr.domain.pc_summon_registry_models import pc_summon
    summoned = pc_summon(state,actor)
    if summoned is not None:
        return summoned.source.summoner_id
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.pc_raise_dead_models import RaisedSkeletonArrival
    reinforcement = pc_reinforcement(state,actor)
    if reinforcement is not None and type(reinforcement.source.arrival) is RaisedSkeletonArrival:
        return reinforcement.source.summoner_id
    return None


def platter_attack_test(state,actor,target,test):
    if not platter_prevents_violence(state,actor,target):
        return test
    from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
    return replace(test,automatic_failure_rule_id=PLATTER_RULE_ID,luckstone=None,
        quality_modifiers=tuple(row for row in test.quality_modifiers
            if row.rule_id!=HONOUR_BOUND_GLORIOUS_RULE_ID),success_modifiers=())


def platter_violent_targets(state,actor,targets):
    diners=platter_diners(state)
    if not diners or actor not in diners and controlled_violence_owner(state,actor) not in diners:
        return targets
    return tuple(target for target in targets if target==actor or target not in diners)


def platter_prevents_body_harm(state, actor, target, *, body=None):
    """Match the particular physical recipient retained by a delayed task."""
    if body is not None:
        from towr.domain.pc_bilocation_combat import bilocation_body_targets
        target = next((placement for placement,actual in bilocation_body_targets(state,target).items()
            if actual.body_id==body.body_id),target)
    return platter_prevents_violence(state,actor,target)


@dataclass(frozen=True, slots=True)
class _FireCause:
    source: str | None
    magical: bool
    rating: int
    lifetime_effect_id: str | None = None


def platter_fire_rating(state, actor, conditions, *, body=None):
    """Fold admitted ignitions on physical bodies, preserving unrelated fire.

    The roster slot may exchange bodies during Bilocation. The fold follows
    those exchanges, copies the previous fire at appearance and keeps only
    the survivor's causes. No new Test or permanent state is created.
    """
    if _platter(state) is None:
        return None
    diners = platter_diners(state)
    if not diners:
        return None
    from towr.domain.condition_models import Condition, ConditionApplicationResult, magical_ignition
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    from towr.domain.pc_melee_result_models import pc_melee_proof_event, PcWoundCompletionProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_weapon_area_models import PcWeaponAreaConditionProof, PcWeaponHazardProof
    from towr.domain.pc_magic_models import PcMagicEffectProof, PcPettyHazardExposure
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof
    from towr.domain.pc_give_ground_models import PcAfterGiveGroundProof
    from towr.domain.pc_initial_material_models import PcInitialCombustion
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof, PcWaterHazardCompletionProof
    from towr.domain.pc_falling_models import PcFallingProof, PcFallingAcknowledgementProof
    from towr.domain.pc_ingestion_models import PcIngestionProof, PcIngestionCompletionProof
    from towr.domain.pc_martyr_models import PcMartyrReturnProof
    from towr.domain.pc_bilocation_combat import (PcBilocationAppearance, PcBilocationFocus,
        PcBilocationChannelStart, PcBilocationChannelEnd, PcBilocationRevealProof, PcBilocationEnd,
        _survivor_after_reveal)
    from towr.domain.pc_bilocation_combat import bilocation_body_view
    from towr.domain.pc_spatial_miscast_models import PcMiscastHazardZone
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    from towr.domain.pc_fire_spell_models import fire_ward_potency
    from towr.domain.pc_hazard_stagger_models import PcHazardConditionsProof, _pending_impact, hazard_stagger_origin
    from towr.domain.hazard_condition_phase_models import HazardConditionPhase
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    from towr.domain.pc_spectral_steed_models import spectral_arrival_from_proof, PcSpectralEnd
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_hit_condition_models import (pc_committed_attack_wound_source,
        expected_pc_attack_wound_conditions, pc_blast_wound_source, pc_attack_wound_condition_effects)
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome

    rows = tuple(pc_melee_proof_event(row) for row in state.history)
    placements = {}
    bindings = {}
    live = {}
    causes = {}
    casts = {}
    attacks = {}
    hazards = {}
    deferred_fire = False
    attack_types = pc_kernel_attack_types()
    hazard_types = (PcWaterHazardProof, PcFallingProof, PcIngestionProof, PcWeaponHazardProof)
    hazard_acks = (PcWaterHazardCompletionProof, PcFallingAcknowledgementProof, PcIngestionCompletionProof)

    def physical(placement):
        return placements.get(placement,placement)

    def body_key(target, binding=None):
        return physical(target) if binding is None else bindings.get(
            (binding.effect.source_cast_id,binding.body_id),binding.body_id)

    def add(target, binding, application, source, rating=2, *, lifetime=None):
        if application.condition is not Condition.ABLAZE or application.blocked:
            return
        recipient = body_key(target,binding)
        active = causes.setdefault(recipient,[])
        if not application.was_already_present:
            active.clear()
        active.append(_FireCause(source,magical_ignition(application.source_rule_id),rating,lifetime))

    def add_unknown(key, snapshot):
        active = causes.setdefault(key,[])
        for magical, rating in ((False,snapshot.ordinary_fire_rating),(True,snapshot.magical_fire_hazard_rating)):
            known = max((cause.rating for cause in active if cause.magical == magical),default=0)
            if rating > known:
                active.append(_FireCause(None,magical,rating))

    def apply_hazard(origin, result, *, tail=False):
        if result is None:
            return
        applications = result.condition_applications
        if not any(application.condition is Condition.ABLAZE for application in applications):
            return
        if type(origin) is not PcWeaponHazardProof:
            phase = HazardConditionPhase(result)
            applications = (applications[phase.application_index+1:] if tail else
                applications[:phase.application_index])
        for application in applications:
            add(origin.request.actor_id,getattr(origin.request,'bilocation_target',None),application,None)

    # Initial ongoing spells provide a source for their later ignitions,
    # even though their original Casting Test precedes this battle.
    for initial in state.source.ongoing_spells:
        casts[initial.instance.preflight.source.resolution_id] = initial.instance.caster_id

    for index,row in enumerate(rows):
        spectral = spectral_arrival_from_proof(row)
        if spectral is not None:
            actor_id = spectral.companion.snapshot.state.actor_id
            placements[actor_id] = spectral.effect_id
            continue
        if type(row) is PcSpectralEnd and row.disappears:
            actor_id = row.arrival.companion.snapshot.state.actor_id
            causes.pop(physical(actor_id),None)
            placements.pop(actor_id,None)
            continue
        if type(row) is PcBilocationAppearance:
            caster = row.bodies.source.caster_id
            first = physical(caster)
            second = row.bodies.second.placement.entity_id
            live[row.cast_id] = (caster,first,second)
            bindings[row.cast_id,caster] = first
            bindings[row.cast_id,second] = second
            placements[caster] = first
            placements[second] = second
            if not row.bodies.first.conditions.has(Condition.ABLAZE):
                causes.pop(first,None)
            else:
                add_unknown(first,row.bodies.first.conditions)
            causes[second] = list(causes.get(first,()))
            continue
        focus = row.focus if type(row) in (PcBilocationChannelStart,PcBilocationChannelEnd) else row
        if type(focus) is PcBilocationFocus:
            caster,first,second = live[focus.cast_id]
            placed,parked = ((first,second) if focus.body is BilocationBody.FIRST else (second,first))
            placements[caster] = placed
            placements[second] = parked
            if not focus.parked_conditions.has(Condition.ABLAZE):
                causes.pop(parked,None)
            else:
                add_unknown(parked,focus.parked_conditions)
            continue
        if type(row) in (PcBilocationRevealProof,PcBilocationEnd):
            survivor = _survivor_after_reveal(row) if type(row) is PcBilocationRevealProof else row.survivor
            caster,first,second = live.pop(survivor.effect.source_cast_id)
            key = body_key(caster,survivor)
            placements[caster] = key
            placements.pop(second,None)
            causes.pop(second if key == first else first,None)
            continue
        if type(row) is PcFascinatingRiftClose and row.parked_bilocation_id is not None:
            cast_id = next(cast for cast,(caster,_,_) in live.items() if caster == row.entrant_id)
            live.pop(cast_id)
            continue
        for cast in completed_casting_proofs((row,)):
            source = physical(cast.actor_id)
            casts[cast.source_id] = source
            if cast.targets is not None:
                casts.update((effect.resolution_id,source) for effect in cast.targets.follow_ups)
        if type(row) is PcExtinguishProof and row.result.resolution.removed:
            causes.pop(physical(row.request.actor_id),None)
        elif type(row) in attack_types:
            kernel = row.request.kernel_request
            result = pc_kernel_resolution(row)
            source = physical(row.request.actor_id)
            attacks[row.request.id] = (row,source)
            attacks[kernel.id] = (row,source)
            deferred_fire |= any(effect.condition is Condition.ABLAZE for effect in pc_attack_wound_condition_effects(kernel))
            for application in result.condition_applications:
                add(row.request.target_id,kernel.bilocation_target,application,source)
        elif type(row) is PcAfterGiveGroundProof:
            attack = row.attack
            add(row.actor_id,attack.request.kernel_request.bilocation_target,
                row.result.application,attacks[attack.request.id][1])
        elif type(row) is PcWeaponAreaConditionProof:
            attack,source = attacks[row.action_id]
            bodies = dict(attack.weapon_area.bodies)
            add(row.actor_id,bodies.get(row.placement_id),row.application,source)
        elif type(row) is PcInitialCombustion:
            add(row.task.target_id,row.task.bilocation_target,row.result,None,row.fact.potency)
        elif type(row) is PcSkullAttackProof:
            casts[row.id+':ablaze'] = physical(row.order.caster_id)
        elif type(row) is PcPettyHazardExposure and row.cast_id is not None:
            casts.setdefault(row.cast_id,physical(row.caster_id))
        elif type(row) is PcMagicEffectProof:
            task = row.task
            if type(row.result) is PcMiscastHazardZone:
                casts[row.result.id] = physical(row.result.caster_id)
            elif type(row.result) is ConditionApplicationResult:
                source = casts.get(task.spell_effect_id or task.id)
                if source is None:
                    source = casts.get(task.hazard_cast_id or task.ambient_hazard_id)
                add(task.target_id,task.bilocation_target,row.result,source,task.fire_hazard_rating or 2,
                    lifetime=(task.spell_effect_id or task.id) if task.spell_duration is not None else None)
        elif type(row) in hazard_types:
            hazards[row.request.id] = row
            apply_hazard(row,row.result)
        elif type(row) in hazard_acks:
            apply_hazard(hazards[row.source_id],row.result)
        elif type(row) is PcMartyrReturnProof and row.hazard_completion is not None:
            apply_hazard(hazards[row.hazard_completion.request_id],row.hazard_completion)
        elif type(row) is PcHazardConditionsProof:
            impact = _pending_impact(row.source,row.stagger_id)
            origin,phase = hazard_stagger_origin(row.source,impact.hazard_id)
            if not _confirmed_dead(row.source,row.target_id,pc_actor_injury(row.source,row.target_id)):
                apply_hazard(origin,phase.result,tail=True)
        elif (type(row) is PcWoundCompletionProof and deferred_fire
                and row.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED):
            roll = row.completion.source_request.roll
            prefix = MorrPhysicalView(state,{'history':rows[:index]})
            committed = pc_committed_attack_wound_source(prefix,roll)
            blast = None if committed is not None else pc_blast_wound_source(prefix,roll)
            kernel = committed[0] if committed is not None else blast[1] if blast is not None else None
            if kernel is not None:
                attack,source = attacks[kernel.id]
                _,applications = expected_pc_attack_wound_conditions(kernel,row.completion.state)
                for application in applications:
                    add(attack.request.target_id,kernel.bilocation_target,application,source)

    recipient = body_key(actor,body)
    diner_keys = {physical(placement) for placement in diners}
    if recipient not in diner_keys:
        return None
    # An independent ongoing disease or Wound is not an assault by a diner.
    view = state if body is None else bilocation_body_view(state,body)
    injury = pc_actor_injury(view,actor)
    if (Condition.ABLAZE in pc_ailment_conditions(view,actor)
            or type(injury) is CharacterInjuryState and has_ongoing_condition(injury,Condition.ABLAZE)):
        causes.setdefault(recipient,[]).append(_FireCause(None,False,2))
    add_unknown(recipient,conditions)
    active = causes.get(recipient,[])
    if any(cause.lifetime_effect_id is not None for cause in active):
        expired = {effect_id for lifetime in pc_cast_spell_lifetimes(view) for effect_id in lifetime.expired_effect_ids}
        active[:] = [cause for cause in active if cause.lifetime_effect_id not in expired]
    # Source bodies may have moved or swapped since ignition. Use their
    # current actual placements, never the transient ID recorded in a Test.
    ward = fire_ward_potency(view,actor)

    def protected(source):
        if source is None or source == recipient:
            return False
        if source in diner_keys:
            return True
        placement = next((name for name,key in placements.items() if key==source),source)
        return controlled_violence_owner(state,placement) in diners
    permitted = tuple(cause.rating for cause in causes.get(recipient,())
        if not protected(cause.source) and (cause.magical or not ward))
    return max(permitted,default=0)

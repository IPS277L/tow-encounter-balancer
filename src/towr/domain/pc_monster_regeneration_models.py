"""Regeneration: accepted Wounds, fire provenance and own-turn suppression."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import EffectClassification
from towr.domain.monstrosity_models import MonstrosityReactionKind
from towr.domain.npc_effect_models import (TrollRegenerationChoice, TrollRegenerationRequest,
    TrollRegenerationResult)
from towr.domain.resolution_models import (
    MonstrousRegenerationChoice, MonstrousRegenerationEndTurnRequest,
    MonstrousRegenerationEndTurnResult, SuppressRegenerationNextTurnRequest,
)

REGENERATION_RULE_ID = 'RULE-NPC-014'


@dataclass(frozen=True, slots=True)
class PcRegenerationWound:
    history_index: int
    fire: bool

    def __post_init__(self):
        if type(self.history_index) is not int or self.history_index < 0 or type(self.fire) is not bool:
            raise ValueError('regeneration Wound requires its actual transition and fire classification')


@dataclass(frozen=True, slots=True)
class PcRegenerationSuppression:
    source: SuppressRegenerationNextTurnRequest
    round_number: int

    def __post_init__(self):
        if type(self.source) is not SuppressRegenerationNextTurnRequest or self.source.rule_id != REGENERATION_RULE_ID:
            raise ValueError('regeneration suppression requires its actual reaction')
        replace(self.source)
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('regeneration suppression requires its actual next own turn')


@dataclass(frozen=True, slots=True)
class PcRegenerationState:
    actor_id: str
    wounds: tuple[PcRegenerationWound, ...] = ()
    suppressions: tuple[PcRegenerationSuppression, ...] = ()

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise ValueError('regeneration bank requires an actual actor')
        for rows, kind in ((self.wounds,PcRegenerationWound),(self.suppressions,PcRegenerationSuppression)):
            if type(rows) is not tuple or any(type(row) is not kind for row in rows):
                raise TypeError('regeneration retains immutable typed origins')
            for row in rows:
                replace(row)
        if tuple(sorted(row.history_index for row in self.wounds)) != tuple(row.history_index for row in self.wounds):
            raise ValueError('regeneration Wound origins cannot be reordered')
        rounds = tuple(row.round_number for row in self.suppressions)
        if rounds != tuple(sorted(set(rounds))):
            raise ValueError('one suppression per actual own turn')


@dataclass(frozen=True, slots=True)
class PcMonstrousRegenerationProof:
    request: MonstrousRegenerationEndTurnRequest
    result: MonstrousRegenerationEndTurnResult

    @property
    def actor_id(self):
        return self.request.target_id

    @property
    def id(self):
        return self.request.id


@dataclass(frozen=True, slots=True)
class PcTrollRegenerationProof:
    request: TrollRegenerationRequest
    result: TrollRegenerationResult

    @property
    def actor_id(self):
        return self.request.target_id

    @property
    def id(self):
        return self.request.id


def regeneration_bank(state, actor):
    return next((row for row in state.regeneration if row.actor_id == actor), PcRegenerationState(actor))


def regenerative_profile(definition):
    from towr.domain.brute_wound_models import brute_wound_source
    monster = definition.monstrosity
    bands = brute_wound_source(definition)
    return (monster is not None and monster.reaction is MonstrosityReactionKind.REGENERATION
        or bands is not None and bands.regeneration is not None)


def _regeneration_heal(proof, actor):
    from towr.domain.pc_warped_form_models import PcWarpedFormActivationProof
    return type(proof) in (PcMonstrousRegenerationProof, PcTrollRegenerationProof,
        PcWarpedFormActivationProof) and proof.actor_id == actor


def _attack_fire(state, proof):
    from towr.domain.pc_fire_spell_models import FLAMING_SWORD_RULE_ID
    from towr.domain.pc_ignite_missiles_models import IGNITE_MISSILES_RULE_ID
    from towr.domain.weapon_impact_preparation import DRAGON_FIRE_RULE_ID
    from towr.domain.faith_catalog import PrayerId
    from towr.domain.pc_prayer_effect_models import pc_prayer_weapon_effects
    kernel = proof.request.kernel_request
    from towr.domain.attack_models import HazardImpactSpec
    from towr.domain.pc_fire_spell_models import MUNDANE_FIRE_HAZARD_RULE_ID
    if type(kernel.attack.impact_spec) is HazardImpactSpec:
        return (kernel.attack.impact_spec.rule_id == MUNDANE_FIRE_HAZARD_RULE_ID
            or kernel.attack.impact_spec.classification is EffectClassification.MUNDANE_FIRE)
    if any(getattr(row,'rule_id',None) in (FLAMING_SWORD_RULE_ID,IGNITE_MISSILES_RULE_ID,DRAGON_FIRE_RULE_ID)
            for row in kernel.attack.secondary_effects):
        return True
    use = proof.weapon_intent.attack_use if proof.weapon_intent is not None else None
    return bool(getattr(state,'faith_actors',())) and any(row.source.active
        and row.source.activation.prayer_id is PrayerId.HAMMER_OF_SIGMAR
        and row.item_id == use.primary_item_id
        for row in pc_prayer_weapon_effects(state,use).sources)


def _magic_fire(state, proof):
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_source_models import PcSpellId
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof
    from towr.domain.pc_fire_spell_models import MUNDANE_FIRE_HAZARD_RULE_ID
    task = proof.task
    if task.kind is PcMagicTaskKind.SPELL_HAZARD_WOUND:
        origin = next((row.task for row in reversed(state.history) if type(row) is PcMagicEffectProof
            and row.task.id + ':hazard-harm' == task.id),None)
        return origin is not None and origin.hazard_rule_id == MUNDANE_FIRE_HAZARD_RULE_ID
    if task.kind is PcMagicTaskKind.STAGGER:
        origin = next((row.task for row in reversed(state.history) if type(row) is PcMagicEffectProof
            and row.task.id + ':hazard:staggered' == task.id),None)
        if origin is not None:
            return origin.hazard_rule_id == MUNDANE_FIRE_HAZARD_RULE_ID
    if task.kind not in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.RANDOM_WOUND,PcMagicTaskKind.STAGGER):
        return False
    if any(type(row) is PcSkullAttackProof and row.destroyed and row.id+':damage' == task.id
            for row in state.history):
        return True
    cast = next((row for row in reversed(completed_casting_proofs(state.history))
        if row.targets is not None and any(effect.resolution_id == (task.spell_effect_id or task.id)
            for effect in row.targets.follow_ups)),None)
    return cast is not None and (cast.spell_id in (PcSpellId.FIREBALL,PcSpellId.FIRE_BREATH)
        or type(cast.spell_id) is PcImprovisedSpell and cast.spell_id.fire)


def _wound_from_fire(state, proof, actor):
    """Classify the producer of a real counter increase, never the current Ablaze flag."""
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, latest_pc_kernel_attack
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, ABLAZE_HAZARD_RULE_ID
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof
    from towr.domain.pc_ingestion_models import PcIngestionProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,hazard_stagger_origin
    from towr.domain.pc_martyr_models import PcMartyrWoundProof
    if type(proof) is PcMartyrWoundProof:
        obligation = proof.obligation
        original_target = obligation.source_request.target_id
        for index in range(len(state.history)-1,-1,-1):
            producer = state.history[index]
            if type(producer) in pc_kernel_attack_types():
                from towr.domain.pc_demigryph_models import pc_kernel_resolution
                result = pc_kernel_resolution(producer)
            elif type(producer) is PcMagicEffectProof:
                result = producer.result
            elif type(producer) in (PcWeaponHazardProof,PcFallingProof,PcWaterHazardProof,PcIngestionProof,
                    PcHazardStaggerProof):
                result = producer.result
            elif type(producer) is PcPortalGiveGroundProof:
                result = producer.fallback_result
            else:
                continue
            if result == obligation or getattr(result,'deferred_character_wound',None) == obligation:
                # The actual paid Hammer/Spell source remains in the prefix.
                from towr.domain.pc_morr_body_models import MorrPhysicalView
                view = MorrPhysicalView(state,{'history':state.history[:index]})
                bound = next((row.source for row in state.faith_combat_steps if row.after_step_count==index),view)
                return _wound_from_fire(bound,producer,original_target)
        # Other finite Martyr producers (nearby Stagger, medical and prayer
        # consequences) cannot supply a direct fire Wound.
        return False
    if type(proof) is PcHazardStaggerProof:
        original,_ = hazard_stagger_origin(proof.source,proof.hazard_id)
        return _wound_from_fire(proof.source,original,actor)
    if type(proof) in pc_kernel_attack_types() and proof.request.target_id == actor:
        return _attack_fire(state,proof)
    if type(proof) is PcMonstrosityReactionProof and proof.request.source.target_id == actor:
        return _attack_fire(state,latest_pc_kernel_attack(state,kernel_request_id=proof.request.source.resolution_id))
    if type(proof) is PcMagicEffectProof and proof.task.target_id == actor:
        return _magic_fire(state,proof)
    if type(proof) is PcPortalGiveGroundProof and proof.actor_id == actor:
        producer = proof.request.pending.producer
        return _wound_from_fire(state,producer,actor)
    if type(proof) in (PcWeaponHazardProof,PcFallingProof,PcWaterHazardProof,PcIngestionProof) and proof.request.actor_id == actor:
        exposure = proof.request.exposure
        return exposure.rule_id == ABLAZE_HAZARD_RULE_ID or exposure.classification is EffectClassification.MUNDANE_FIRE
    return False


def _reaction_suppression(proof, actor):
    from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    result = None
    if type(proof) is PcMonstrosityReactionProof and proof.request.source.target_id == actor:
        result = proof.result
    elif type(proof) is PcMagicEffectProof and proof.task.target_id == actor:
        result = proof.monstrosity_reaction
    if result is None:
        return None
    return next((row for row in result.follow_ups if type(row) is SuppressRegenerationNextTurnRequest),None)


def _next_turn_round(state, actor):
    clock = state.round_state
    already_started = (actor in clock.completed_turn_entity_ids or actor in clock.excluded_turn_entity_ids
        or clock.active_turn is not None and clock.active_turn.actor_id == actor)
    return clock.round_number + int(already_started)


def regeneration_after(before, after, proof):
    from towr.domain.pc_actor_models import pc_actor_injury
    if (before.enemies is after.enemies and before.reinforcements is after.reinforcements
            and type(proof) is not PcMonstrousRegenerationProof):
        return before.regeneration
    sources = (*before.source.npc_sources, *(row.source.initial_snapshot for row in before.reinforcements))
    owners = tuple(row.state.actor_id for row in sources if regenerative_profile(row.definition))
    if not owners:
        return before.regeneration
    rows = {row.actor_id:row for row in before.regeneration}
    for actor in owners:
        previous = pc_actor_injury(before,actor)
        current = pc_actor_injury(after,actor)
        bank = regeneration_bank(before,actor)
        if len(bank.wounds) != previous.wounds:
            raise ValueError('regeneration bank lost its actual accepted Wounds')
        wounds, suppressions = bank.wounds, bank.suppressions
        delta = current.wounds - previous.wounds
        if delta > 0:
            wound = PcRegenerationWound(len(after.history)-1,_wound_from_fire(before,proof,actor))
            wounds += (wound,) * delta
        elif delta < 0:
            # General healing removes fire first; regeneration itself can only
            # remove a non-fire Wound. Preserve the order of the survivors.
            regeneration = _regeneration_heal(proof,actor)
            for _ in range(-delta):
                index = next((i for i,row in enumerate(wounds) if row.fire != regeneration),0)
                if regeneration and wounds[index].fire:
                    raise ValueError('regeneration cannot remove a fire Wound')
                wounds = (*wounds[:index],*wounds[index+1:])
        suppression = _reaction_suppression(proof,actor)
        if suppression is not None:
            number = _next_turn_round(before,actor)
            if not any(row.round_number == number for row in suppressions):
                suppressions = (*suppressions,PcRegenerationSuppression(suppression,number))
        if type(proof) is PcMonstrousRegenerationProof and proof.actor_id == actor:
            if proof.result.consumed_suppression is not None:
                suppressions = tuple(row for row in suppressions
                    if row.round_number > before.round_state.round_number)
        if wounds or suppressions or actor in rows:
            rows[actor] = PcRegenerationState(actor,wounds,suppressions)
    result = tuple(rows.values())
    return before.regeneration if result == before.regeneration else result


def expected_monstrous_regeneration(state):
    from towr.domain.pc_monstrosity_models import actor_monstrosity
    from towr.domain.pc_actor_models import pc_actor_injury
    turn = state.round_state.active_turn
    if (turn is None or turn.actor_id in state.source.pc_activation_order
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):
        return None
    actor = turn.actor_id
    source = actor_monstrosity(state,actor)
    if source is None or source.reaction is not MonstrosityReactionKind.REGENERATION:
        return None
    injury = pc_actor_injury(state,actor)
    if injury.defeated:
        return None
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    if actor in pc_justice_defeated_actor_ids(state):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier = pc_melee_action_id(state,actor)+':monstrous-regeneration'
    if any(type(row) is PcMonstrousRegenerationProof and row.id == identifier for row in state.history):
        return None
    bank = regeneration_bank(state,actor)
    if len(bank.wounds) != injury.wounds:
        raise ValueError('regeneration requires actual Wound origins')
    due = next((row.source for row in bank.suppressions if row.round_number <= state.round_state.round_number),None)
    if not injury.wounds and due is None:
        return None
    return MonstrousRegenerationEndTurnRequest(identifier,actor,injury,any(not row.fire for row in bank.wounds),
        due,REGENERATION_RULE_ID)


class _Regenerate:
    def choose_monstrous_regeneration(self, **_):
        return MonstrousRegenerationChoice.REGENERATE

    def choose_troll_regeneration(self, **_):
        return TrollRegenerationChoice.REGENERATE


def expected_pc_troll_regeneration(state):
    from towr.domain.brute_wound_models import brute_wound_source, BruteRegenerationKind
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    turn = state.round_state.active_turn
    if (turn is None or turn.actor_id in state.source.pc_activation_order
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):
        return None
    actor = turn.actor_id
    snapshot = pc_actor_npc_snapshot(state,actor)
    source = brute_wound_source(snapshot.definition)
    injury = snapshot.state.injury
    if source is None or source.regeneration is not BruteRegenerationKind.TROLL or injury.defeated:
        return None
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    if actor in pc_justice_defeated_actor_ids(state):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier = pc_melee_action_id(state,actor)+':troll-regeneration'
    if not injury.wounds or any(type(row) is PcTrollRegenerationProof and row.id == identifier for row in state.history):
        return None
    wounds = regeneration_bank(state,actor).wounds
    if len(wounds) != injury.wounds:
        raise ValueError('regeneration requires actual Wound origins')
    return TrollRegenerationRequest(identifier,actor,injury,any(not row.fire for row in wounds))


def expected_pc_regeneration(state):
    return expected_monstrous_regeneration(state) or expected_pc_troll_regeneration(state)


def resolve_pc_troll_regeneration(state):
    from towr.rules.troll_regeneration_resolution import resolve_troll_regeneration
    request = expected_pc_troll_regeneration(state)
    if request is None:
        return None
    return PcTrollRegenerationProof(request,resolve_troll_regeneration(request,decisions=_Regenerate()))


def resolve_pc_regeneration(state):
    from towr.rules.monstrous_regeneration_resolution import resolve_monstrous_regeneration_end_turn
    request = expected_monstrous_regeneration(state)
    if request is None:
        return resolve_pc_troll_regeneration(state)
    return PcMonstrousRegenerationProof(request,resolve_monstrous_regeneration_end_turn(request,decisions=_Regenerate()))


def project_pc_regeneration(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_npc_update
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    turn = state.round_state.active_turn
    if turn is None:
        raise ValueError('regeneration requires an actual own turn')
    if not _end_phase_ready(state):
        from towr.domain.pc_pit_of_despair_models import pit_burial,pit_turn_declaration
        from towr.domain.pc_miracle_life_models import returned_body_allows_actions
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
        actionless = not turn.action_slots and not state.pending and state.pending_wound is None and (
            pc_broken_turn_blocked(state) or not returned_body_allows_actions(state,turn.actor_id)
            or pit_burial(state,turn.actor_id) is not None and pit_turn_declaration(state,turn.actor_id) is None)
        if not actionless:
            raise ValueError('regeneration requires the actual end of its own turn')
    from towr.domain.pc_petty_hazard_models import expected_petty_hazard_exposure
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard, water_hazard_completion
    from towr.domain.pc_water_rescue_models import expected_pc_water_rescue
    from towr.domain.pc_water_route_models import pending_pc_water_route
    from towr.domain.pc_water_manoeuvre_models import pending_pc_water_manoeuvre
    if expected_petty_hazard_exposure(state) is not None:
        raise ValueError('settle the actual zone Hazard before regeneration')
    spec = state.source.battlefield
    if spec is not None and spec.water is not None and (
            expected_pc_water_hazard(state) is not None or water_hazard_completion(state) is not None
            or expected_pc_water_rescue(state) is not None or pending_pc_water_route(state) is not None
            or pending_pc_water_manoeuvre(state) is not None):
        raise ValueError('settle the actual water consequences before regeneration')
    expected = resolve_pc_regeneration(state)
    _same(proof,expected,'regeneration changed its actual source, Wound or suppression')
    from towr.domain.pc_npc_wound_models import after_brute_healing
    from towr.domain.pc_actor_models import pc_actor_injury
    injury = after_brute_healing(state,proof.actor_id,pc_actor_injury(state,proof.actor_id),proof.result.state)
    return pc_actor_npc_update(state,proof.actor_id,injury=injury)


def validate_regeneration_bank(state):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    if type(state.regeneration) is not tuple:
        raise TypeError('regeneration requires an immutable bank')
    actors = set()
    for row in state.regeneration:
        if type(row) is not PcRegenerationState or row.actor_id in actors:
            raise ValueError('regeneration requires distinct actual actor sources')
        replace(row)
        definition = pc_actor_npc_snapshot(state,row.actor_id).definition
        if not regenerative_profile(definition):
            raise ValueError('regeneration bank requires its actual profile')
        if row.suppressions and (definition.monstrosity is None
                or definition.monstrosity.reaction is not MonstrosityReactionKind.REGENERATION):
            raise ValueError('suppression requires an actual Monstrous Regeneration reaction')
        if any(wound.history_index >= len(state.history) for wound in row.wounds):
            raise ValueError('regeneration Wounds cannot refer to a future transition')
        actors.add(row.actor_id)


def validate_regeneration_wound_counts(state):
    """At public admission every accepted profile Wound must have an origin."""
    from towr.domain.pc_actor_models import pc_actor_injury
    sources = (*state.source.npc_sources, *(row.source.initial_snapshot for row in state.reinforcements))
    for row in sources:
        if regenerative_profile(row.definition):
            actor = row.state.actor_id
            if len(regeneration_bank(state,actor).wounds) != pc_actor_injury(state,actor).wounds:
                raise ValueError('regeneration requires actual Wound origins')

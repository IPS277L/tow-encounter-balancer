"""A source-bound Skeleton Warrior raised from one confirmed corpse."""
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import lru_cache
from typing import TYPE_CHECKING

from towr.domain.corruption_models import ChaosExposureDegree
from towr.domain.faith_creature_source_models import _id
from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide
from towr.domain.faith_undead_prayer_models import UndeadMind, FaithCorpseFact
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.undead_creature_models import UndeadForm

if TYPE_CHECKING:
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.spatial_models import SpatialEntityPlacement

RAISE_DEAD = PcSpellId.RAISE_THE_DEAD
SKELETON_RULE_ID = 'BOOK-GM-GUIDE:1.1:p168:skeleton-warrior'
SKELETON_FEARSOME = SKELETON_RULE_ID + ':fearsome'
SKELETON_HORDE = SKELETON_RULE_ID + ':horde'


class SkeletonWeapon(str, Enum):
    SPEAR = 'spear'
    WARBOW = 'warbow'


@dataclass(frozen=True, slots=True)
class SkeletonOrder:
    target_id: str | None = None

    def __post_init__(self):
        if self.target_id is not None:
            _id(self.target_id, 'Kill order target')


@dataclass(frozen=True, slots=True)
class RaiseDeadBody:
    weapon: SkeletonWeapon
    order: SkeletonOrder
    portal_sides: tuple[MiraclePortalSide, ...] = ()
    close_actor_ids: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.weapon) is not SkeletonWeapon or type(self.order) is not SkeletonOrder:
            raise TypeError('Raise the Dead needs the declared equipment and order')
        replace(self.order)
        if type(self.portal_sides) is not tuple or any(type(side) is not MiraclePortalSide for side in self.portal_sides):
            raise TypeError('a raised body needs its exact declared Portal sides')
        for side in self.portal_sides:
            replace(side)
        if len({side.boundary_id for side in self.portal_sides}) != len(self.portal_sides):
            raise ValueError('a raised body cannot repeat a Portal boundary')
        if type(self.close_actor_ids) is not tuple or len(set(self.close_actor_ids)) != len(self.close_actor_ids):
            raise ValueError('a raised body requires distinct declared Close actors')
        for actor in self.close_actor_ids:
            _id(actor, 'raised body Close actor')


@dataclass(frozen=True, slots=True)
class RaiseDeadOrder:
    caster_id: str
    corpse_id: str
    round_number: int
    order: SkeletonOrder
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.caster_id, self.corpse_id, self.gm_confirmation_id):
            _id(value, 'skeleton order source')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('skeleton order requires its exact positive round')
        if type(self.order) is not SkeletonOrder:
            raise TypeError('skeleton order needs its exact Guard or Kill instruction')
        replace(self.order)


@dataclass(frozen=True, slots=True)
class RaiseDeadCorruption:
    caster_id: str
    degree: ChaosExposureDegree
    gm_confirmation_id: str

    def __post_init__(self):
        _id(self.caster_id, 'Corruption caster')
        _id(self.gm_confirmation_id, 'Corruption GM confirmation')
        if type(self.degree) is not ChaosExposureDegree:
            raise TypeError('Corruption requires the GM-declared degree')


def validate_raise_dead_scene(scene):
    for rows, kind, key in (
            (scene.raise_dead_orders, RaiseDeadOrder, lambda row: (row.caster_id, row.corpse_id, row.round_number)),
            (scene.raise_dead_corruption, RaiseDeadCorruption, lambda row: row.caster_id)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('Raise the Dead retains exact immutable GM declarations')
        for row in rows:
            replace(row)
        if len({key(row) for row in rows}) != len(rows):
            raise ValueError('Raise the Dead cannot repeat a declaration for the same opportunity')


@lru_cache(maxsize=2)
def skeleton_warrior(weapon: SkeletonWeapon):
    """GM VII168 with the standard item mechanics for the printed attacks."""
    from towr.domain.armour_models import ArmourLoadout, ShieldKind
    from towr.domain.attack_models import ConditionImpactSpec, DamageProfile, ResilienceProfile
    from towr.domain.condition_models import Condition
    from towr.domain.faith_creature_source_models import (
        CreatureCharacteristics, CreatureRangedFacts, CreatureSkills, FullCreatureSource,
    )
    from towr.domain.movement_models import MovementSpeed
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile
    from towr.domain.npc_roster_models import NpcDefinition, NpcProtectionProfile
    from towr.domain.npc_support_models import NpcSupportSource, AutomaticHelpAbility
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands, RangedWeaponRange
    from towr.domain.resolution_models import TargetInjuryPolicy
    from towr.domain.test_models import InlineProfile, Skill
    from towr.domain.weapon_catalog import WeaponKind
    from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, WeaponItemSource
    from towr.domain.weapon_impact_preparation import UNARMED_IMPACT_RULE_ID

    if type(weapon) is not SkeletonWeapon:
        raise TypeError('Skeleton Warrior requires an exact declared equipment option')
    spear = weapon is SkeletonWeapon.SPEAR
    attack = NpcAttackProfile('rusted-spear' if spear else 'warbow', SKELETON_RULE_ID,
        Skill.MELEE if spear else Skill.SHOOTING, InlineProfile(2, 3), DamageProfile(3),
        RangedWeaponRange.CLOSE if spear else RangedWeaponRange.MEDIUM,
        RangedWeaponRange.SHORT if spear else RangedWeaponRange.LONG,
        RangedWeaponHands.ONE_HANDED if spear else RangedWeaponHands.TWO_HANDED)
    attacks = (attack, NpcAttackProfile('unarmed', UNARMED_IMPACT_RULE_ID, Skill.BRAWN, InlineProfile(3, 2),
        None, RangedWeaponRange.CLOSE, RangedWeaponRange.CLOSE, None,
        condition_impact=ConditionImpactSpec(Condition.STAGGERED, UNARMED_IMPACT_RULE_ID)))
    armour = ArmourLoadout(shield=ShieldKind.SHIELD if spear else None)
    protection = (NpcProtectionProfile(SKELETON_RULE_ID, Skill.ATHLETICS, InlineProfile(2, 2)),)
    definition = NpcDefinition('skeleton-warrior:' + weapon.value, SKELETON_RULE_ID,
        TargetInjuryPolicy.MINION, 1, ResilienceProfile(3, 1, armoured=True), attacks, protection,
        support=NpcSupportSource(SKELETON_RULE_ID,AutomaticHelpAbility.HORDE))
    return FullCreatureSource(SKELETON_RULE_ID, CreatureCharacteristics(2, 2, 3, 3, 2, 2, 1, 1),
        CreatureSkills(3, 2, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1),
        MovementSpeed.SLOW, definition,
        (WeaponItemSource(attack.id, WeaponKind.FOOT_SPEAR if spear else WeaponKind.WARBOW,
            WeaponItemLocation.HELD, WeaponGrip.RIGHT if spear else WeaponGrip.BOTH),),
        armour, (), WeaponGrip.LEFT if spear else None, True, False,
        usable_hands=(WeaponGrip.LEFT, WeaponGrip.RIGHT),
        ranged=None if spear else CreatureRangedFacts(True, None, None))


@dataclass(frozen=True, slots=True)
class RaisedSkeletonArrival:
    corpse: FaithCorpseFact
    declaration: RaiseDeadBody
    cast_id: str
    actor_id: str
    summoner_id: str
    battle_id: str
    round_number: int
    potency: int
    battlefield: 'PcBattlefieldState'
    initial_snapshot: 'NpcParticipantSnapshot'
    initial_placement: 'SpatialEntityPlacement'
    battlefield_after: 'PcBattlefieldState'
    corruption: RaiseDeadCorruption | None
    remaining_days: int | None = field(default=None, kw_only=True)
    undead_mind: UndeadMind = field(default=UndeadMind.MINDLESS, init=False)
    undead_form: UndeadForm = field(default=UndeadForm.SKELETON, init=False)

    def __post_init__(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldState
        from towr.domain.npc_roster_models import NpcParticipantSnapshot
        from towr.domain.spatial_models import SpatialEntityPlacement
        for value, kind in ((self.corpse, FaithCorpseFact), (self.declaration, RaiseDeadBody),
                (self.battlefield, PcBattlefieldState), (self.battlefield_after, PcBattlefieldState),
                (self.initial_snapshot, NpcParticipantSnapshot), (self.initial_placement, SpatialEntityPlacement)):
            if type(value) is not kind:
                raise TypeError('raised arrival requires its complete typed source and physical transition')
        for value in (self.cast_id, self.actor_id, self.summoner_id, self.battle_id):
            _id(value, 'raised arrival source')
        if (type(self.round_number) is not int or self.round_number < 1
                or type(self.potency) is not int or self.potency < 1
                or self.battlefield.spatial.round_number != self.round_number):
            raise ValueError('raised arrival requires its actual round and Potency')
        if (self.initial_snapshot.state.actor_id != self.actor_id
                or self.initial_snapshot.definition != self.npc.definition
                or self.initial_placement.entity_id != self.actor_id
                or self.initial_placement.zone_id != self.corpse.zone_id
                or self.battlefield_after.spatial.placement_for(self.actor_id) != self.initial_placement):
            raise ValueError('raised arrival changed its canonical profile or placement')
        if self.remaining_days is not None and (self.round_number != 1
                or type(self.remaining_days) is not int or not 1 <= self.remaining_days <= self.potency):
            raise ValueError('initial raised body requires its declared remaining days')
        if self.corruption is not None and (type(self.corruption) is not RaiseDeadCorruption
                or self.corruption.caster_id != self.summoner_id):
            raise ValueError('raised arrival Corruption belongs to its actual caster')

    @property
    def npc(self):
        return skeleton_warrior(self.declaration.weapon)

    @property
    def first_turn_round(self):
        return self.round_number + int(self.remaining_days is None)


def raise_dead_plan(state, caster, potency, priority, maximum_targets):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_magic_actor_models import actor_wizard
    from towr.domain.pc_magic_models import SpellChoice
    from towr.domain.pc_necromancy_corpse_models import available_necromancy_corpses

    scene = state.source.battlefield
    wizard = actor_wizard(state, caster)
    if scene is None or not scene.necromancy_corpses or wizard is None:
        return SpellChoice()
    living = frozenset(pc_active_actor_ids(state, pc_actor_side(state, caster)))
    controlled = sum(row.source.actor_id in living and row.source.summoner_id == caster
        and type(row.source.arrival) is RaisedSkeletonArrival for row in state.reinforcements)
    limit = min(wizard.wizard_level - controlled, potency)
    if maximum_targets is not None:
        limit = min(limit, maximum_targets)
    if limit <= 0:
        return SpellChoice()
    declarations = {row.corpse_id: row.raising for row in scene.necromancy_corpses if row.raising is not None}
    targets = tuple(row.corpse_id for row in available_necromancy_corpses(state, caster)
        if row.corpse_id in declarations and _raising_facts_available(state, caster, row, declarations[row.corpse_id]))
    if priority is not None:
        targets = tuple(actor for actor in priority if actor in targets)
    targets = targets[:limit]
    return SpellChoice(RAISE_DEAD, targets, 2. * len(targets)) if targets else SpellChoice()


def _raising_facts_available(state, caster, corpse, declaration):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_reinforcement_arrival_models import _actors
    context = state.source.battlefield.faith_context
    portal = None if context is None else context.portal_scene
    relevant = () if portal is None else tuple(row.shape.boundary_id
        for row in portal.boundaries if corpse.zone_id in row.shape.zone_ids)
    target = declaration.order.target_id
    return (set(relevant) == {row.boundary_id for row in declaration.portal_sides}
        and (target is None or target in _actors(state)
            and pc_actor_side(state, target) is not pc_actor_side(state, caster)))


def build_raised_skeleton(state, task):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_necromancy_corpse_models import available_necromancy_corpses

    caster = state.magic_pending.caster_id
    scene = state.source.battlefield
    declarations = {row.corpse_id: row.raising for row in scene.necromancy_corpses}
    if not raise_dead_plan(state, caster, task.value, (task.target_id,), 1).targets:
        raise ValueError('Raise the Dead has no free controlled slot')
    corpse = next(row for row in available_necromancy_corpses(state, caster) if row.corpse_id == task.target_id)
    declaration = declarations[task.target_id]
    cast = next(cast for cast in reversed(completed_casting_proofs(state.history))
        if cast.spell_id is RAISE_DEAD and cast.ongoing_origin is not None
        and any(effect.resolution_id == task.id for effect in cast.targets.follow_ups))
    return _build_skeleton_arrival(state, caster, corpse, declaration,
        cast.ongoing_origin.instance.id, task.id, task.value)


def _build_skeleton_arrival(state, caster, corpse, declaration, cast_id, effect_id, potency, *, remaining_days=None):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_reinforcement_arrival_models import _actors
    from towr.domain.spatial_models import SpatialEntityPlacement

    field = state.battlefield
    actor = effect_id + ':skeleton'
    if actor in _actors(state) or any(row.entity_id == actor for row in field.spatial.placements):
        raise ValueError('Raise the Dead cannot replace an existing actor or marker')
    side = pc_actor_side(state, caster)
    placement = SpatialEntityPlacement(actor, side.value, corpse.zone_id)
    snapshot = skeleton_warrior(declaration.weapon).initial_snapshot(actor, side)
    close = tuple((actor, row.entity_id) for row in field.spatial.placements
        if row.entity_id in declaration.close_actor_ids and row.zone_id == corpse.zone_id)
    after = replace(field, spatial=replace(field.spatial, placements=(*field.spatial.placements, placement)),
        close_pairs=(*field.close_pairs, *close))
    corruption = next((row for row in state.source.battlefield.raise_dead_corruption if row.caster_id == caster), None)
    return RaisedSkeletonArrival(corpse, declaration, cast_id,
        actor, caster, state.source.id, state.round_state.round_number, potency,
        field, snapshot, placement, after, corruption, remaining_days=remaining_days)


def validate_initial_raise_dead(scene, arena_id, caster, corpse_ids, actors, allies, seen):
    """Authenticate previous raising against the same physical corpse declarations."""
    corpses = {} if scene is None else {row.corpse_id: row for row in scene.necromancy_corpses}
    living = set(actors)
    context = None if scene is None else scene.faith_context
    world = None if context is None else context.world
    if world is not None and world.living_census is not None:
        living.update(row.id for row in world.living_census.individuals)
    portal = None if context is None else context.portal_scene
    for corpse_id in corpse_ids:
        corpse = corpses.get(corpse_id)
        if (corpse is None or corpse_id in living or corpse.raising is None
                or caster not in corpse.ritual_access_actor_ids or corpse_id in seen):
            raise ValueError('initial Raise the Dead needs distinct confirmed accessible remains with raising facts')
        target = corpse.raising.order.target_id
        if target is not None and (target not in actors or target in allies):
            raise ValueError('initial skeleton Kill order requires an actual enemy of the caster')
        zone = f'{arena_id}:zone:{corpse.zone}'
        relevant = () if portal is None else tuple(row.shape.boundary_id
            for row in portal.boundaries if zone in row.shape.zone_ids)
        if set(relevant) != {row.boundary_id for row in corpse.raising.portal_sides}:
            raise ValueError('initial raised body requires its exact Portal sides')
        if world is not None and any((fact.corpse_id == corpse_id or fact.death_confirmation_id == corpse.death_confirmation_id)
                and fact != corpse.fact(zone) for fact in world.corpses):
            raise ValueError('initial raised body cannot replace an existing corpse or death')
        seen.add(corpse_id)


@dataclass(frozen=True, slots=True)
class PcInitialSkeletonAppearance:
    arrival: RaisedSkeletonArrival

    def __post_init__(self):
        if type(self.arrival) is not RaisedSkeletonArrival or self.arrival.remaining_days is None:
            raise ValueError('initial appearance needs its complete previous raising source')

    @property
    def id(self):
        return self.arrival.actor_id + ':initial-appearance'


def expected_initial_skeleton_appearance(state):
    if not state.source.ongoing_spells or state.round_state.round_number != 1:
        return None
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance
    from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
    if state.history and type(state.history[-1]) not in (PcRanaldLuckPreludeProof, PcBilocationAppearance, PcInitialSkeletonAppearance):
        return None
    from towr.domain.pc_last_rites_models import pc_last_rites_corpse_facts
    opened = {row.arrival.actor_id for row in state.history if type(row) is PcInitialSkeletonAppearance}
    for row in state.source.ongoing_spells:
        if row.spell_id is not RAISE_DEAD:
            continue
        caster = row.instance.caster_id
        for effect in row.instance.execution.follow_ups:
            if effect.resolution_id + ':skeleton' in opened:
                continue
            corpse = next(item for item in pc_last_rites_corpse_facts(state) if item.corpse_id == effect.target_id)
            declaration = next(item.raising for item in state.source.battlefield.necromancy_corpses
                if item.corpse_id == effect.target_id)
            if not _raising_facts_available(state,caster,corpse,declaration):
                raise ValueError('initial raised body requires its actual Portal sides and enemy order')
            return PcInitialSkeletonAppearance(_build_skeleton_arrival(state,caster,corpse,declaration,
                row.instance.id,effect.resolution_id,effect.potency,remaining_days=row.remaining_days))
    return None


def project_initial_skeleton(state, proof):
    from towr.domain.pc_reinforcement_models import register_pc_reinforcement, PcReinforcementSource
    from towr.domain.turn_models import CombatTurnParticipant
    arrival = proof.arrival
    clock = state.round_state
    updates = dict(round_state=replace(clock,participants=(*clock.participants,
        CombatTurnParticipant(arrival.actor_id,arrival.initial_snapshot.state.side))))
    register_pc_reinforcement(state,(PcReinforcementSource(proof,0,len(state.history)),),updates)
    return updates


def raised_skeleton_arrival(proof):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    if type(proof) is PcInitialSkeletonAppearance:
        return proof.arrival
    return proof.result if (type(proof) is PcMagicEffectProof and proof.task.kind is PcMagicTaskKind.RAISE_DEAD
        and type(proof.result) is RaisedSkeletonArrival) else None


def raised_skeleton(state, actor):
    return next((row for row in getattr(state, 'reinforcements', ()) if row.source.actor_id == actor
        and type(row.source.arrival) is RaisedSkeletonArrival), None)


def skeleton_defeat_decision(state, actor, target):
    from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
    if raised_skeleton(state, target) is not None:
        return MinionDefeatDecision(actor, target, NpcDefeatDisposition.KILLED, True)
    row = raised_skeleton(state, actor)
    if row is None:
        return None
    caster = row.source.summoner_id
    if caster in state.source.pc_activation_order:
        candidates = state.source.participant(caster).defeat_decisions
    else:
        candidates = state.source.npc_defeat_decisions
    decision = next((row for row in candidates if row.attacker_id == caster and row.target_id == target), None)
    if decision is not None:
        return replace(decision, attacker_id=actor)
    return None


def skeleton_portal_sides(arrival, context):
    from towr.domain.faith_portal_scene_models import PortalActorSideFact
    return tuple(PortalActorSideFact(arrival.actor_id + ':arrival-side:' + row.boundary_id,
        context.gm_confirmation_id, row.boundary_id, arrival.actor_id, arrival.corpse.zone_id, row.side)
        for row in arrival.declaration.portal_sides)


def skeleton_fearsome_effects(state, actor, skill):
    from towr.domain.attack_models import ConditionAfterGiveGroundSpec
    from towr.domain.condition_models import Condition, EffectClassification
    from towr.domain.test_models import Skill
    if skill is Skill.MELEE and raised_skeleton(state, actor) is not None:
        return (ConditionAfterGiveGroundSpec(Condition.BROKEN, SKELETON_FEARSOME,
            EffectClassification.PSYCHOLOGICAL),)
    return ()


@dataclass(frozen=True, slots=True)
class PcSkeletonOrderProof:
    skeleton_id: str
    order: RaiseDeadOrder

    @property
    def id(self):
        return f'{self.skeleton_id}:order:r{self.order.round_number}'


def expected_skeleton_order(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.raise_dead_orders or turn is None or turn.action_slots
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):
        return None
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state,turn.actor_id):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_actor_side
    from towr.domain.condition_models import Condition
    alive = frozenset(pc_active_actor_ids(state))
    if turn.actor_id not in alive or pc_actor_injury(state, turn.actor_id).conditions.has(Condition.DEFENCELESS):
        return None
    seen = {proof.id for proof in state.history if type(proof) is PcSkeletonOrderProof}
    for order in scene.raise_dead_orders:
        if (order.caster_id, order.round_number) != (turn.actor_id, state.round_state.round_number):
            continue
        if order.order.target_id is not None and pc_actor_side(state, order.order.target_id) is turn.side:
            continue
        for row in state.reinforcements:
            arrival = row.source.arrival
            if (type(arrival) is RaisedSkeletonArrival and arrival.summoner_id == turn.actor_id
                    and arrival.corpse.corpse_id == order.corpse_id and row.source.actor_id in alive):
                proof = PcSkeletonOrderProof(arrival.actor_id, order)
                if proof.id not in seen:
                    return proof
    return None


def skeleton_order_targets(state, actor, opponents):
    order = current_skeleton_order(state, actor)
    if order is None:
        return opponents
    if order.target_id is not None:
        return (order.target_id,) if order.target_id in opponents else ()
    spatial = state.battlefield.spatial
    zone = spatial.placement_for(actor).zone_id
    return tuple(target for target in opponents if spatial.placement_for(target).zone_id == zone)


def current_skeleton_order(state, actor):
    row = raised_skeleton(state, actor)
    if row is None:
        return None
    arrival = row.source.arrival
    return next((proof.order.order for proof in reversed(state.history)
        if type(proof) is PcSkeletonOrderProof and proof.skeleton_id == actor), arrival.declaration.order)


@dataclass(frozen=True, slots=True)
class PcSkeletonExpiryProof:
    round_number: int
    skeleton_ids: tuple[str, ...]
    corpses: tuple[FaithCorpseFact, ...]

    @property
    def id(self):
        return f'raise-the-dead:expiry:r{self.round_number}:' + self.skeleton_ids[0]


def expected_skeleton_expiry(state):
    from towr.domain.pc_ongoing_lifetime_models import elapsed_spell_days
    if not state.reinforcements or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    from towr.domain.pc_ongoing_spell_models import _spell_ended_ids
    ended = _spell_ended_ids(state.source, state.history)
    rows = tuple(row for row in state.reinforcements
        if not row.departed and type(arrival := row.source.arrival) is RaisedSkeletonArrival
        and (arrival.cast_id in ended or elapsed_spell_days(state, 0 if arrival.remaining_days is not None else arrival.round_number)
            >= (arrival.potency if arrival.remaining_days is None else arrival.remaining_days)))
    if not rows:
        return None
    from towr.domain.injury_models import injury_is_defeated
    corpses = tuple(replace(row.source.arrival.corpse, zone_id=row.placement.zone_id,
        death_confirmation_id=row.source.actor_id + ':remains')
        for row in rows if not injury_is_defeated(row.snapshot.state.injury))
    return PcSkeletonExpiryProof(state.round_state.round_number,
        tuple(row.source.actor_id for row in rows), corpses)


def project_skeleton_expiry(state, proof):
    from towr.domain._pc_warped_form_projection import _exclude
    from towr.domain.pc_summon_models import summon_expired_battlefield
    combat = state.round_state
    for actor in proof.skeleton_ids:
        if combat.active_turn is not None and combat.active_turn.actor_id == actor:
            combat = replace(combat, active_turn=None)
        combat = _exclude(combat, actor)
    return dict(round_state=combat, battlefield=summon_expired_battlefield(state.battlefield, proof.skeleton_ids),
        reinforcements=tuple(replace(row, spell_expiry=proof) if row.source.actor_id in proof.skeleton_ids
            else row for row in state.reinforcements))


def raise_dead_exposures(state, caster):
    from towr.domain.corruption_models import ChaosExposure
    sources = {}
    for row in state.reinforcements:
        arrival = row.source.arrival
        if (type(arrival) is RaisedSkeletonArrival and arrival.summoner_id == caster
                and arrival.corruption is not None):
            sources[arrival.cast_id] = ChaosExposure(arrival.cast_id, arrival.corruption.degree)
    return tuple(sources.values())

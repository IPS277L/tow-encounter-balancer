"""Actual undead/corpse effects of Morr's Prayers, PG1.4 VII145/C40F–G.

The native owner binds GM geometry and body/Test sources to real movement
and combat history. A line inside one Zone does not invent a new Zone or an
actor position. Dawn is an actual GM boundary, never a guessed round count.
"""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, ConditionApplicationRequest, ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource, validate_paid_prayer_effect_source,paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import PrayerTestRequest, PrayerTestResult, _same
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundRequest, CharacterWoundType,
    LastRitesMinionDestructionCause, ProfileInjuryState, ProfileNpcType,
    ProfileWoundRequest, ProfileWoundResult, validate_profile_wound_result_provenance,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState, battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_tie_models import compose_talent_tie_break
from towr.domain.test_models import OpposedSide, OpposedTestRequest, OpposedTestResult, Skill, TieBreak
from towr.domain.wound_expiry_models import _readmit_children
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleCompletionResult
from towr.domain.undead_minion_models import UndeadMinionSource
from towr.rules.opposed_test import complete_opposed_test

if TYPE_CHECKING:
    from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
    from towr.domain.minion_defeat_models import MinionDefeatDecision
    from towr.domain.pc_mount_models import PcMountedState
    from towr.domain.pc_companion_models import PcMountCompanionState
    from towr.domain.pc_mount_companion_sources import MountCompanionProfile
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_portal_prayer_models import PortalPhysicalView
    from towr.domain.pc_vehicle_portal_models import PortalVehicleTractionBody


LAST_RITES_RULE_ID = 'RULE-FAITH-003:last-rites'
PORTAL_RULE_ID = 'RULE-FAITH-003:portals-threshold'


def _id(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label + ' requires an exact nonempty identifier')


def _ids(values, label):
    if type(values) is not tuple:
        raise TypeError(label + ' requires an exact immutable tuple')
    for value in values:
        _id(value, label)
    if len(set(values)) != len(values):
        raise ValueError(label + ' cannot repeat identifiers')


def _paid(source, prayer, *, effective=False):
    validate_paid_prayer_effect_source(source)
    if source.activation.prayer_id is not prayer:
        raise ValueError('this undead effect requires its own actually paid Prayer')
    if effective and not source.active:
        raise ValueError('a new undead Prayer effect requires current Strictures observance')


def _canonical(value, kind, label):
    if type(value) is not kind or not _same(value, replace(value)):
        raise TypeError(label + ' requires its exact canonical typed source')


def _willpower(value, actor):
    _canonical(value, PrayerTestRequest, 'Prayer Willpower')
    if value.actor_id != actor or value.skill is not Skill.WILLPOWER:
        raise ValueError('the opposed Prayer requires this actual actor Willpower source')


def _battlefield(value):
    _canonical(value, PcBattlefieldState, 'Prayer battlefield')
    from towr.domain.faith_prayer_models import _spatial
    _spatial(value.spatial)


class UndeadMind(str, Enum):
    MINDLESS = 'mindless'
    SENTIENT = 'sentient'


@dataclass(frozen=True, slots=True)
class FaithUndeadCreatureFact:
    gm_confirmation_id: str
    actor_id: str
    mind: UndeadMind

    def __post_init__(self):
        _id(self.gm_confirmation_id, 'undead GM fact')
        _id(self.actor_id, 'actual undead creature')
        if type(self.mind) is not UndeadMind:
            raise TypeError('an undead creature retains its exact confirmed mind classification')


@dataclass(frozen=True,slots=True)
class LastRitesUndeadFact:
    """Confirmed undeath; Last Rites does not need a guessed mind class."""
    gm_confirmation_id:str|None
    actor_id:str
    canonical_undead_source:UndeadMinionSource|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _id(self.actor_id,'Last Rites actual undead creature')
        if self.canonical_undead_source is None:
            _id(self.gm_confirmation_id,'Last Rites actual undead GM source')
        else:
            from towr.domain.undead_minion_models import validate_undead_minion_source
            validate_undead_minion_source(self.canonical_undead_source,self.actor_id)
            if self.gm_confirmation_id is not None:
                raise ValueError('canonical undeath does not invent an additional GM confirmation')


class PortalShapeKind(str, Enum):
    LINE = 'line'
    CIRCLE = 'circle'
    OTHER = 'other'


class PortalSide(str, Enum):
    FIRST = 'first'
    SECOND = 'second'


@dataclass(frozen=True, slots=True)
class PortalThresholdShape:
    boundary_id: str
    gm_confirmation_id: str
    kind: PortalShapeKind
    zone_ids: tuple[str, ...]

    def __post_init__(self):
        _id(self.boundary_id, 'physical threshold')
        _id(self.gm_confirmation_id, 'threshold geometry GM source')
        if type(self.kind) is not PortalShapeKind:
            raise TypeError('threshold shape requires its exact geometry kind')
        _ids(self.zone_ids, 'crossed or enclosed threshold Zone')
        if not 1 <= len(self.zone_ids) <= 2:
            raise ValueError('Portal\u2019s Threshold cannot cross or enclose more than two Zones')


@dataclass(frozen=True, slots=True)
class PortalThreshold:
    source: PaidPrayerEffectSource
    shape: PortalThresholdShape
    activation_willpower: PrayerTestRequest

    def __post_init__(self):
        _paid(self.source, PrayerId.PORTALS_THRESHOLD)
        _canonical(self.shape, PortalThresholdShape, 'threshold shape')
        _willpower(self.activation_willpower, self.source.activation.actor_id)
        if self.source.activation.target_ids != (self.shape.boundary_id,):
            raise ValueError('Portal Prayer must select its actual physical boundary')
        graph = self.source.activation_battlefield.spatial.graph
        if any(not graph.contains(zone) for zone in self.shape.zone_ids):
            raise ValueError('threshold geometry must belong to the actual activation scene')

    @property
    def id(self):
        return self.source.activation.instance_id


@dataclass(frozen=True, slots=True)
class PortalCrossingGeometry:
    gm_confirmation_id: str
    boundary_id: str
    actor_id: str
    from_side: PortalSide
    to_side: PortalSide
    origin_zone_id: str
    destination_zone_id: str
    crossing_zone_id: str

    def __post_init__(self):
        for name in ('gm_confirmation_id', 'boundary_id', 'actor_id', 'origin_zone_id',
                'destination_zone_id', 'crossing_zone_id'):
            _id(getattr(self, name), 'threshold crossing ' + name)
        if type(self.from_side) is not PortalSide or type(self.to_side) is not PortalSide:
            raise TypeError('a physical crossing retains its exact two sides')
        if self.from_side is self.to_side:
            raise ValueError('moving on the same side is not crossing a threshold')


class PortalCasterStatus(str, Enum):
    PRESENT = 'present'
    DEAD = 'dead'
    LEFT = 'left'


@dataclass(frozen=True, slots=True)
class PortalCasterPresence:
    gm_confirmation_id: str
    actor_id: str
    status: PortalCasterStatus

    def __post_init__(self):
        _id(self.gm_confirmation_id, 'threshold caster presence GM fact')
        _id(self.actor_id, 'threshold original caster')
        if type(self.status) is not PortalCasterStatus:
            raise TypeError('threshold caster presence requires its exact actual status')


@dataclass(frozen=True,slots=True)
class PortalAttachedBodySource:
    """The actual ridden animal, sharing its rider's physical placement.

    C47 qualifies both real bodies without creating a second combat entity,
    turn, target, resource bank, or replacement health for the mount.
    """
    rider_entity_id:str
    mounted:PcMountedState
    original_body:PcMountCompanionState
    current_body:PcMountCompanionState
    profile:MountCompanionProfile
    source:PcMeleeState|MorrPhysicalView|PortalPhysicalView=field(kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_mount_models import PcMountedState
        from towr.domain.pc_companion_models import PcMountCompanionState,mount_companion_actor_id
        from towr.domain.pc_mount_companion_sources import MountCompanionProfile,initial_mount_companion_snapshot
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_portal_prayer_models import PortalPhysicalView
        if type(self.source) not in (PcMeleeState,MorrPhysicalView,PortalPhysicalView):
            raise TypeError('Portal attached body retains its actual complete native or owner-local proposed source')
        root=self.source;seen=set()
        while type(root) in (MorrPhysicalView,PortalPhysicalView):
            if id(root) in seen:raise ValueError('Portal attached source cannot contain cyclic proposed views')
            seen.add(id(root));root=root.previous
        if type(root) is not PcMeleeState:
            raise TypeError('Portal attached source views must retain the actual complete native preceding frame')
        _id(self.rider_entity_id,'actual mounted Portal rider')
        for value,kind in ((self.mounted,PcMountedState),(self.original_body,PcMountCompanionState),
                (self.current_body,PcMountCompanionState),(self.profile,MountCompanionProfile)):
            _canonical(value,kind,'actual Portal attached body source')
        original=self.original_body;current=self.current_body;mount=self.mounted
        if (mount.actor_id!=self.rider_entity_id or not mount.mounted or mount.mount is not self.profile.kind
                or original.rider_id!=self.rider_entity_id or current.rider_id!=self.rider_entity_id
                or original.retained_since_round is not None or current.retained_since_round is not None
                or current.snapshot.state.actor_id!=mount_companion_actor_id(self.rider_entity_id)):
            raise ValueError('Portal attached body lost its one actual ridden relation and canonical identity')
        expected=PcMountCompanionState(self.rider_entity_id,initial_mount_companion_snapshot(
            self.actor_id,original.snapshot.state.side,mount.mount,barding=self.profile.barding))
        if not _same(original,expected):raise ValueError('Portal attached body changed its full original canonical source')
        if (not _same(current.snapshot.definition,original.snapshot.definition)
                or current.snapshot.state.side is not original.snapshot.state.side
                or current.snapshot.state.definition_id!=original.snapshot.state.definition_id):
            raise ValueError('Portal attached body cannot substitute another animal or its static profile')
        injury=current.snapshot.state.injury
        if injury.defeated or any(injury.conditions.has(value) for value in (Condition.PRONE,Condition.DEFENCELESS)):
            raise ValueError('an incapacitated mount needs its real dismount before voluntary Portal movement')
        from towr.domain.pc_actor_models import pc_companion
        from towr.domain.pc_mount_companion_owner import initial_pc_actor_companions
        from towr.domain.pc_companion_effect_models import companion_profile
        actual_mount=next((row for row in self.source.mounts if row.actor_id==self.rider_entity_id),None)
        actual_body=pc_companion(self.source,self.actor_id)
        actual_original=next((row for row in initial_pc_actor_companions(self.source)
            if row.rider_id==self.rider_entity_id),None)
        if (not _same(mount,actual_mount) or not _same(current,actual_body) or not _same(original,actual_original)
                or not _same(self.profile,companion_profile(self.source,self.actor_id))):
            raise ValueError('Portal attached body changed its actual relation, original source, current health or profile')

    @property
    def actor_id(self):return self.current_body.snapshot.state.actor_id


@dataclass(frozen=True, slots=True)
class PortalCrossingRequest:
    id: str
    threshold: PortalThreshold
    current_source: PaidPrayerEffectSource
    creature: FaithUndeadCreatureFact
    geometry: PortalCrossingGeometry
    battlefield: PcBattlefieldState
    creature_conditions: ConditionState
    caster_presence: PortalCasterPresence
    creature_willpower: PrayerTestRequest | None = None
    current_caster_willpower: PrayerTestRequest | None = None
    tie_break: TieBreak | None = None
    attached_subject:PortalAttachedBodySource|None=field(default=None,kw_only=True)
    traction_subject:PortalVehicleTractionBody|None=field(default=None,kw_only=True)
    physical_body_id:str|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _id(self.id, 'actual threshold crossing')
        _canonical(self.threshold, PortalThreshold, 'physical threshold')
        _canonical(self.creature, FaithUndeadCreatureFact, 'actual undead source')
        _canonical(self.geometry, PortalCrossingGeometry, 'actual threshold crossing')
        _canonical(self.caster_presence, PortalCasterPresence, 'threshold caster presence')
        _paid(self.current_source, PrayerId.PORTALS_THRESHOLD)
        original = self.threshold.source
        if (self.current_source.payment != original.payment
                or self.current_source.activation_battlefield != original.activation_battlefield):
            raise ValueError('crossing cannot replace the threshold actual paid activation')
        _battlefield(self.battlefield)
        _canonical(self.creature_conditions, ConditionState, 'crossing creature Conditions')
        _readmit_children(self.creature_conditions)
        activation = self.current_source.activation
        owner = activation.actor_id
        geometry = self.geometry
        if (geometry.boundary_id != self.threshold.shape.boundary_id
                or geometry.actor_id != self.creature.actor_id
                or geometry.crossing_zone_id not in self.threshold.shape.zone_ids):
            raise ValueError('crossing must bind this actual creature and threshold geometry')
        if self.battlefield.spatial.graph != original.activation_battlefield.spatial.graph:
            raise ValueError('threshold crossing cannot substitute a different scene graph')
        if self.battlefield.spatial.round_number < activation.activation_round:
            raise ValueError('a creature cannot cross a threshold before its invocation')
        spatial_actor=self.creature.actor_id
        if self.physical_body_id is not None:
            _id(self.physical_body_id,'actual Bilocation threshold body')
            if (self.attached_subject is not None or self.traction_subject is not None
                    or not self.physical_body_id.endswith(':bilocation-body')):
                raise ValueError('Portal crossing must identify the actual independent Bilocation body')
        if self.attached_subject is not None:
            _canonical(self.attached_subject,PortalAttachedBodySource,'actual attached threshold creature')
            attached=self.attached_subject
            if (attached.actor_id!=self.creature.actor_id
                    or not _same(attached.current_body.snapshot.state.injury.conditions,self.creature_conditions)):
                raise ValueError('Portal attached crossing replaced its actual animal identity or own Conditions')
            if attached.actor_id in tuple(row.entity_id for row in self.battlefield.spatial.placements):
                raise ValueError('a ridden body has no second independent Portal Placement')
            spatial_actor=attached.rider_entity_id
        if self.traction_subject is not None:
            from towr.domain.pc_vehicle_portal_models import PortalVehicleTractionBody
            from towr.domain.pc_mount_models import CombatMount
            traction = self.traction_subject
            _canonical(traction, PortalVehicleTractionBody, 'actual attached traction creature')
            if (self.attached_subject is not None or traction.actor_id != self.creature.actor_id
                    or traction.conditions != self.creature_conditions
                    or traction.animal.kind is not CombatMount.SKELETAL_STEED
                    or self.creature.mind is not UndeadMind.MINDLESS):
                raise ValueError('Portal traction crossing must retain the actual undead animal and own Conditions')
            if traction.actor_id in tuple(row.entity_id for row in self.battlefield.spatial.placements):
                raise ValueError('attached traction has no independent Portal Placement')
            spatial_actor = traction.driver_id
        placement = self.battlefield.spatial.placement_for(spatial_actor)
        if self.attached_subject is not None and placement.side_id!=self.attached_subject.current_body.snapshot.state.side.value:
            raise ValueError('attached Portal body must belong to its actual rider side')
        if self.traction_subject is not None and (placement.side_id != self.traction_subject.side_id
                or placement.zone_id != self.traction_subject.vehicle.zone_id):
            raise ValueError('Portal traction must retain its actual carriage side and Zone')
        if placement.zone_id != geometry.origin_zone_id:
            raise ValueError('threshold crossing changed the creature actual starting Zone')
        if not self.battlefield.spatial.graph.contains(geometry.destination_zone_id):
            raise ValueError('threshold crossing must end in an actual scene Zone')
        if self.caster_presence.actor_id != owner:
            raise ValueError('threshold caster fact belongs to another original caster')
        present_ids = {row.entity_id for row in self.battlefield.spatial.placements}
        if (self.caster_presence.status is PortalCasterStatus.PRESENT and owner not in present_ids
                or self.caster_presence.status is PortalCasterStatus.LEFT and owner in present_ids):
            raise ValueError('threshold caster presence contradicts actual current placements')
        needs_tests = self.current_source.active and self.creature.mind is UndeadMind.SENTIENT
        if not needs_tests:
            if any(value is not None for value in (self.creature_willpower,
                    self.current_caster_willpower, self.tie_break)):
                raise ValueError('an inactive threshold or mindless undead cannot invent an opposed Test')
            return
        _willpower(self.creature_willpower, self.creature.actor_id)
        if self.caster_presence.status is PortalCasterStatus.PRESENT:
            _willpower(self.current_caster_willpower, owner)
        elif self.current_caster_willpower is not None:
            raise ValueError('a dead or departed caster uses the frozen activation source, not a corpse action')
        if type(self.tie_break) is not TieBreak:
            raise TypeError('a sentient crossing requires the actual general opposed-Test tie source')
        compose_talent_tie_break(self.tie_break, ())
        if self.creature_willpower.test.id == self.opposing_willpower.test.id:
            raise ValueError('threshold opposition cannot alias the two actual Willpower Tests')

    @property
    def physical_actor_id(self):
        return self.physical_body_id or self.creature.actor_id

    @property
    def opposing_willpower(self):
        if not self.current_source.active or self.creature.mind is UndeadMind.MINDLESS:
            return None
        if self.caster_presence.status is PortalCasterStatus.PRESENT:
            return self.current_caster_willpower
        frozen = self.threshold.activation_willpower
        return replace(frozen, test=replace(frozen.test, id=self.id + ':frozen-caster-willpower'))


@dataclass(frozen=True, slots=True)
class PortalCrossingResult:
    request: PortalCrossingRequest
    creature_test: PrayerTestResult | None = None
    caster_test: PrayerTestResult | None = None
    opposed: OpposedTestResult | None = None
    passed: bool = field(init=False)

    def __post_init__(self):
        _canonical(self.request, PortalCrossingRequest, 'threshold crossing request')
        source = self.request
        if not source.current_source.active or source.creature.mind is UndeadMind.MINDLESS:
            if any(value is not None for value in (self.creature_test, self.caster_test, self.opposed)):
                raise ValueError('this threshold crossing has no actual opposed Tests')
            passed = not source.current_source.active
        else:
            for actual, expected in ((self.creature_test, source.creature_willpower),
                    (self.caster_test, source.opposing_willpower)):
                _canonical(actual, PrayerTestResult, 'threshold actual Willpower roll')
                if actual.source != expected:
                    raise ValueError('threshold opposition changed an actual prepared actor Test')
            opposed_request = OpposedTestRequest(source.id + ':opposed',
                source.creature_willpower.test, source.opposing_willpower.test, source.tie_break)
            expected = complete_opposed_test(opposed_request, self.creature_test.test, self.caster_test.test)
            if not _same(self.opposed, expected):
                raise ValueError('threshold opposition differs from its canonical actual Tests')
            passed = expected.winner is OpposedSide.INITIATOR
        object.__setattr__(self, 'passed', passed)


@dataclass(frozen=True, slots=True)
class PortalDrainedCause:
    crossing: PortalCrossingResult
    application: ConditionApplicationRequest = field(init=False)

    def __post_init__(self):
        _canonical(self.crossing, PortalCrossingResult, 'threshold Drained cause')
        if not self.crossing.passed or not self.crossing.request.current_source.active:
            raise ValueError('threshold Drained requires an actual successful effective crossing')
        request = self.crossing.request
        object.__setattr__(self, 'application', ConditionApplicationRequest(
            request.id + ':portal-drained', request.creature_conditions, Condition.DRAINED, PORTAL_RULE_ID))

    @property
    def actor_id(self):
        return self.crossing.request.creature.actor_id

    @property
    def source_id(self):
        return self.application.id


@dataclass(frozen=True, slots=True)
class PortalDawnBoundary:
    id: str
    gm_confirmation_id: str
    battle_id: str
    threshold_id: str

    def __post_init__(self):
        for name in ('id', 'gm_confirmation_id', 'battle_id', 'threshold_id'):
            _id(getattr(self, name), 'actual following dawn ' + name)


@dataclass(frozen=True, slots=True)
class PortalThresholdHistory:
    threshold: PortalThreshold
    events: tuple[PortalCrossingResult | PortalDawnBoundary, ...] = ()
    active: bool = field(init=False)
    drained_causes: tuple[PortalDrainedCause, ...] = field(init=False)
    removed_source_ids: tuple[str, ...] = field(init=False)

    def __post_init__(self):
        _canonical(self.threshold, PortalThreshold, 'threshold history')
        if type(self.events) is not tuple:
            raise TypeError('threshold history retains exact ordered actual crossings and dawns')
        causes = {}
        sides = {}
        seen = set()
        seen_tests = set()
        removed = []
        expired = False
        latest_round = self.threshold.source.activation.activation_round
        current_faith = self.threshold.source.observance
        for event in self.events:
            if type(event) is PortalDawnBoundary:
                _canonical(event, PortalDawnBoundary, 'actual dawn')
                if (expired or event.battle_id != self.threshold.source.activation.battle_id
                        or event.threshold_id != self.threshold.id or event.id in seen):
                    raise ValueError('threshold dawn is replayed or belongs to a different invocation')
                seen.add(event.id)
                expired = True
                # Accepted C41: this actual following dawn dissolves the
                # boundary and every Drained cause belonging to it together.
                removed.extend(cause.source_id for cause in causes.values())
                causes.clear()
                continue
            _canonical(event, PortalCrossingResult, 'ordered threshold crossing')
            request = event.request
            if expired or request.threshold != self.threshold or request.id in seen:
                raise ValueError('threshold crossing is replayed, foreign, or occurs after its actual dawn')
            if request.battlefield.spatial.round_number < latest_round:
                raise ValueError('threshold crossings retain their actual round order')
            latest_round = request.battlefield.spatial.round_number
            following = request.current_source.observance
            if (following.source != current_faith.source
                    or following.entries[:len(current_faith.entries)] != current_faith.entries):
                raise ValueError('threshold history cannot rewind current Faith observance')
            current_faith = following
            if event.creature_test is not None:
                test_ids = (event.creature_test.source.test.id, event.caster_test.source.test.id)
                if any(identifier in seen_tests for identifier in test_ids):
                    raise ValueError('a new threshold crossing cannot replay an earlier actual Willpower roll')
                seen_tests.update(test_ids)
            seen.add(request.id)
            actor = request.physical_actor_id
            side = sides.get(actor)
            if side is not None and side is not request.geometry.from_side:
                raise ValueError('threshold crossing changed the last actual side of its creature')
            sides[actor] = request.geometry.from_side
            if not event.passed:
                continue
            sides[actor] = request.geometry.to_side
            previous = causes.get(actor)
            if previous is not None:
                original = previous.crossing.request.geometry
                if (request.geometry.from_side is not original.to_side
                        or request.geometry.to_side is not original.from_side):
                    raise ValueError('threshold Drained expires only by returning across its original boundary')
                removed.append(previous.source_id)
                del causes[actor]
            elif request.current_source.active:
                causes[actor] = PortalDrainedCause(event)
        object.__setattr__(self, 'active', not expired and current_faith.benefits_active)
        object.__setattr__(self, 'drained_causes', tuple(causes.values()))
        object.__setattr__(self, 'removed_source_ids', tuple(removed))


@dataclass(frozen=True, slots=True)
class FaithCorpseFact:
    corpse_id: str
    zone_id: str
    gm_confirmation_id: str
    death_confirmation_id: str
    ritual_access_actor_ids: tuple[str, ...]

    def __post_init__(self):
        for name in ('corpse_id', 'zone_id', 'gm_confirmation_id', 'death_confirmation_id'):
            _id(getattr(self, name), 'actual corpse ' + name)
        _ids(self.ritual_access_actor_ids, 'confirmed corpse ritual actor')


@dataclass(frozen=True, slots=True)
class LastRitesConsecration:
    source: PaidPrayerEffectSource
    corpse: FaithCorpseFact

    def __post_init__(self):
        _paid(self.source, PrayerId.LAST_RITES)
        _canonical(self.corpse, FaithCorpseFact, 'actual corpse')
        activation = self.source.activation
        if (activation.target_ids != (self.corpse.corpse_id,)
                or activation.actor_id not in self.corpse.ritual_access_actor_ids):
            raise ValueError('Last Rites requires this actual corpse and confirmed ritual access')
        battlefield = self.source.activation_battlefield
        if not battlefield.spatial.graph.contains(self.corpse.zone_id):
            raise ValueError('a consecrated corpse must exist in the actual scene')
        placed = next((row for row in battlefield.spatial.placements
            if row.entity_id == self.corpse.corpse_id), None)
        if placed is not None and placed.zone_id != self.corpse.zone_id:
            raise ValueError('Last Rites cannot replace the corpse actual location')


def corpse_necromancy_permitted(corpse: FaithCorpseFact,
        consecrations: tuple[LastRitesConsecration, ...]) -> bool:
    """Effective consecration blocks Necromancy; this never raises a corpse."""
    _canonical(corpse, FaithCorpseFact, 'actual corpse')
    if type(consecrations) is not tuple:
        raise TypeError('corpse consecrations retain their exact immutable sources')
    identities = set()
    actions = set()
    slots = set()
    owners = {}
    permitted = True
    for row in consecrations:
        _canonical(row, LastRitesConsecration, 'actual consecration')
        activation = row.source.activation
        action = (activation.battle_id, activation.actor_id, activation.activation_action_id)
        slot=paid_prayer_slot_key(row.source)
        if activation.instance_id in identities or action in actions or slot in slots:
            raise ValueError('a consecration cannot recur under a copied source')
        identities.add(activation.instance_id)
        actions.add(action)
        slots.add(slot)
        owner = (activation.battle_id, activation.actor_id)
        if owner in owners and owners[owner] != row.source.observance:
            raise ValueError('one corpse Prayer owner cannot supply conflicting current Faith histories')
        owners[owner] = row.source.observance
        if (row.corpse.corpse_id, row.corpse.death_confirmation_id) != (
                corpse.corpse_id, corpse.death_confirmation_id):
            raise ValueError('corpse consecration belongs to another actual deceased body')
        if row.source.active:
            permitted = False
    return permitted


def _last_rites_target(source, creature):
    _paid(source, PrayerId.LAST_RITES, effective=True)
    _canonical(creature, LastRitesUndeadFact, 'Last Rites undead source')
    activation = source.activation
    if activation.target_ids != (creature.actor_id,):
        raise ValueError('Last Rites requires its actually selected undead target')
    if battlefield_range(source.activation_battlefield, activation.actor_id,
            creature.actor_id) is not RangedWeaponRange.CLOSE:
        raise ValueError('Last Rites against any undead creature requires actual Close Range')


@dataclass(frozen=True, slots=True)
class LastRitesMinionDestruction:
    source: PaidPrayerEffectSource
    creature: LastRitesUndeadFact
    previous_state: ProfileInjuryState
    npc_type: ProfileNpcType
    living_profile_harm:MorrProfileHarmPermission|None=field(default=None,kw_only=True)
    previous_defeat_decision:MinionDefeatDecision|None=field(default=None,kw_only=True)
    state: ProfileInjuryState = field(init=False)

    def __post_init__(self):
        _last_rites_target(self.source, self.creature)
        _canonical(self.previous_state, ProfileInjuryState, 'actual undead Minion body')
        _readmit_children(self.previous_state)
        if (type(self.npc_type) is not ProfileNpcType or self.npc_type is not ProfileNpcType.MINION
                or self.previous_state.wound_limit != 1):
            raise ValueError('instant Last Rites destruction requires an actual Minion body')
        cause = LastRitesMinionDestructionCause(self.source.activation.activation_action_id + ':last-rites')
        if self.previous_state.defeated:
            if self.living_profile_harm is not None:
                from towr.domain.morr_profile_harm_models import validate_living_profile_harm
                validate_living_profile_harm(self.living_profile_harm,target_id=self.creature.actor_id,
                    state=self.previous_state,source_id=cause.source_id)
                if self.previous_defeat_decision is not None:
                    raise ValueError('a real living Morr ledger cannot be replaced by an extra defeat decision')
            else:
                from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
                _canonical(self.previous_defeat_decision,MinionDefeatDecision,'actual previous nonlethal defeat')
                if (self.previous_defeat_decision.target_id!=self.creature.actor_id
                        or self.previous_defeat_decision.gm_approved is not True
                        or self.previous_defeat_decision.disposition is NpcDefeatDisposition.KILLED
                        or self.previous_state.defeat_cause is not None):
                    raise ValueError('Last Rites cannot resurrect a previously killed or destroyed Minion')
        elif self.living_profile_harm is not None or self.previous_defeat_decision is not None:
            raise ValueError('an undefeated Minion cannot invent a previous defeat/living-body permission')
        object.__setattr__(self, 'state', replace(self.previous_state, defeated=True, defeat_cause=cause))


@dataclass(frozen=True, slots=True)
class LastRitesWoundPreparation:
    source: PaidPrayerEffectSource
    creature: LastRitesUndeadFact
    policy: TargetInjuryPolicy
    wound: CharacterWoundRequest | ProfileWoundRequest

    def __post_init__(self):
        _last_rites_target(self.source, self.creature)
        if type(self.policy) is not TargetInjuryPolicy or self.policy is TargetInjuryPolicy.MINION:
            raise ValueError('other undead take their own actual injury policy, not instant Minion destruction')
        if type(self.wound) not in (CharacterWoundRequest, ProfileWoundRequest):
            raise TypeError('Last Rites retains the complete genuine one-Wound request')
        _readmit_children(self.wound)
        if self.wound.id != self.source.activation.activation_action_id + ':last-rites:wound':
            raise ValueError('Last Rites Wound must retain its actual paid Prayer source')
        if self.policy in (TargetInjuryPolicy.PLAYER, TargetInjuryPolicy.CHAMPION):
            subject = (CharacterWoundType.PLAYER if self.policy is TargetInjuryPolicy.PLAYER
                else CharacterWoundType.CHAMPION)
            if (type(self.wound) is not CharacterWoundRequest or self.wound.subject_type is not subject
                    or self.wound.fixed_entry is not None or self.wound.base_dice != 1 or self.wound.state.dead):
                raise ValueError('Last Rites uses the actual Character table Wound, without a fixed lethal result')
        else:
            npc_type = (ProfileNpcType.BRUTE if self.policy is TargetInjuryPolicy.BRUTE else ProfileNpcType.MONSTROSITY)
            if (type(self.wound) is not ProfileWoundRequest or self.wound.npc_type is not npc_type
                    or self.wound.base_wounds != 1 or self.wound.additional_wounds
                    or self.wound.decapitation_cause is not None
                    or self.wound.state.defeated and self.wound.living_profile_harm is None
                    or self.wound.target_id != self.creature.actor_id):
                raise ValueError('Last Rites causes exactly one own-type Profile Wound, without invented damage')


@dataclass(frozen=True, slots=True)
class LastRitesWoundResult:
    preparation: LastRitesWoundPreparation
    result: CharacterWoundLifecycleCompletionResult | ProfileWoundResult

    def __post_init__(self):
        _canonical(self.preparation, LastRitesWoundPreparation, 'actual Last Rites Wound')
        wound = self.preparation.wound
        if type(wound) is ProfileWoundRequest:
            validate_profile_wound_result_provenance(wound, self.result)
        else:
            _canonical(self.result, CharacterWoundLifecycleCompletionResult, 'actual completed Character Wound')
            _readmit_children(self.result)
            roll = self.result.source_request.roll.source_request
            if roll.wound != wound or roll.target_id != self.preparation.creature.actor_id:
                raise ValueError('Last Rites lost its actual table Wound or Near Miss window')


@dataclass(frozen=True, slots=True)
class LastRitesHistory:
    battle_id: str
    effects: tuple[LastRitesConsecration | LastRitesMinionDestruction | LastRitesWoundResult, ...] = ()

    def __post_init__(self):
        _id(self.battle_id, 'Last Rites battle')
        if type(self.effects) is not tuple:
            raise TypeError('Last Rites retains its exact ordered physical effect receipts')
        seen = set()
        actions = set()
        slots = set()
        previous_round = 0
        for effect in self.effects:
            if type(effect) not in (LastRitesConsecration, LastRitesMinionDestruction, LastRitesWoundResult):
                raise TypeError('Last Rites accepts only complete actual corpse, destruction or Wound receipts')
            _canonical(effect, type(effect), 'actual Last Rites effect')
            source = effect.preparation.source if type(effect) is LastRitesWoundResult else effect.source
            activation = source.activation
            action = (activation.actor_id, activation.activation_action_id)
            slot=paid_prayer_slot_key(source)
            if (activation.battle_id != self.battle_id or activation.instance_id in seen
                    or action in actions or slot in slots or activation.activation_round < previous_round):
                raise ValueError('Last Rites effect is foreign, duplicated, aliased or out of actual round order')
            seen.add(activation.instance_id)
            actions.add(action)
            slots.add(slot)
            previous_round = activation.activation_round

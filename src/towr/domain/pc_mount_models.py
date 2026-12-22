"""Shared trained mounts and forced dismounts (PG1.4 V124, GM1.1 VII92/174–180).

The mounted rider owns the shared turn; Monstrosity mounts have separate
physical injury and protection sources. Detachment preserves the admitted
body and its own turn policy. Worn armour remains a separate source fact.
"""
from __future__ import annotations

from towr.domain.injury_models import injury_is_defeated
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.attack_models import ProneBeforeGiveGroundSpec, ConditionAfterGiveGroundSpec, SecondaryEffectSpec
from towr.domain.condition_models import Condition,EffectClassification
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.movement_models import MovementSpeed
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import DiceModifier, Skill
from towr.domain.brawn_impact_models import BrawnDisplacementRequest, BrawnAttackEffect

if TYPE_CHECKING:
    from towr.domain.pc_melee_models import PcMeleeScenario
    from towr.domain.pc_melee_result_models import PcMeleeState


HORSE_NOBLE_STEED_RULE_ID = 'RULE-MOUNT-002:noble-steed'
PEGASUS_KNIGHTS_RULE_ID = 'BOOK-GM-GUIDE:1.1:p176:pegasus-knights'
ELVEN_STEED_RULE_ID = 'RULE-MOUNT-002:elven-steed'
DEMIGRYPH_FEARSOME_RULE_ID = 'BOOK-GM-GUIDE:1.1:p175:demigryph-knights:fearsome'
SKELETAL_STEED_FRIGHTENING_RULE_ID = 'BOOK-GM-GUIDE:1.1:p135:skeletal-steed:frightening'
GREAT_STAG_KNIGHTS_RULE_ID = 'BOOK-GM-GUIDE:1.1:p176:great-stag-knights'
GREAT_STAG_FEARSOME_RULE_ID = GREAT_STAG_KNIGHTS_RULE_ID + ':fearsome'
GREAT_STAG_CROWN_RULE_ID = 'BOOK-GM-GUIDE:1.1:p176:great-stag:crown-of-antlers'
GIANT_WOLF_RIDER_RULE_ID = 'BOOK-GM-GUIDE:1.1:p136:goblin-wolf-rider'
GIANT_SPIDER_RIDER_RULE_ID = 'BOOK-GM-GUIDE:1.1:p137:goblin-spider-rider'
GIANT_BOAR_RIDER_RULE_ID = 'BOOK-GM-GUIDE:1.1:p137:orc-boar-boyz'
GIANT_BOAR_TUSKS_RULE_ID = 'BOOK-GM-GUIDE:1.1:p137:goring-tusks'


class CombatMount(str, Enum):
    HORSE = 'horse'
    BRETONNIAN_WARHORSE = 'bretonnian_warhorse'
    ELVEN_STEED = 'elven_steed'
    SKELETAL_STEED = 'skeletal_steed'
    DEMIGRYPH = 'demigryph'
    PEGASUS = 'pegasus'
    GREAT_STAG = 'great_stag'
    BONE_DRAGON = 'bone_dragon'
    GRIFFON = 'griffon'
    FOREST_DRAGON = 'forest_dragon'
    WYVERN = 'wyvern'
    GIANT_WOLF = 'giant_wolf'
    GIANT_SPIDER = 'giant_spider'
    GIANT_BOAR = 'giant_boar'


class CarpetMount(str, Enum):
    FLYING_CARPET = 'flying_carpet'


class RiderKind(str, Enum):
    HUMAN = 'human'
    ELF = 'elf'
    OTHER = 'other'
    WOOD_ELF = 'wood_elf'
    LICHE = 'liche'
    TOMB_KING = 'tomb_king'
    ORC_BOSS = 'orc_boss'
    GOBLIN = 'goblin'
    ORC = 'orc'


# PG1.4 IV97–98. The Skeletal Steed uses the horse equipment family.
BARDING_MOUNTS = (CombatMount.HORSE, CombatMount.BRETONNIAN_WARHORSE,
    CombatMount.ELVEN_STEED, CombatMount.SKELETAL_STEED, CombatMount.DEMIGRYPH, CombatMount.PEGASUS)
MONSTROSITY_MOUNTS = (CombatMount.BONE_DRAGON, CombatMount.GRIFFON,
    CombatMount.FOREST_DRAGON, CombatMount.WYVERN)
GREENSKIN_MOUNTS=(CombatMount.GIANT_WOLF,CombatMount.GIANT_SPIDER,CombatMount.GIANT_BOAR)


def mount_rider_kinds(mount):
    return {
        CombatMount.DEMIGRYPH: (RiderKind.HUMAN,),
        CombatMount.PEGASUS: (RiderKind.HUMAN,RiderKind.ELF),
        CombatMount.GREAT_STAG: (RiderKind.HUMAN,RiderKind.ELF),
        CombatMount.GRIFFON: (RiderKind.HUMAN,RiderKind.ELF),
        CombatMount.FOREST_DRAGON: (RiderKind.WOOD_ELF,),
        CombatMount.WYVERN: (RiderKind.ORC_BOSS,),
        CombatMount.BONE_DRAGON: (RiderKind.LICHE,RiderKind.TOMB_KING),
        CombatMount.GIANT_WOLF: (RiderKind.GOBLIN,),
        CombatMount.GIANT_SPIDER: (RiderKind.GOBLIN,),
        CombatMount.GIANT_BOAR: (RiderKind.ORC,RiderKind.ORC_BOSS),
    }.get(mount,(None,))


def rider_origin_matches(kind, origin):
    from towr.domain.talent_catalog import TalentOrigin
    if kind is None or origin is None:return True
    human = (TalentOrigin.HUMAN,TalentOrigin.EMPIRE_HUMAN,TalentOrigin.BRETONNIAN_HUMAN)
    elf = (TalentOrigin.HIGH_ELF,TalentOrigin.WOOD_ELF)
    if kind is RiderKind.WOOD_ELF:return origin is TalentOrigin.WOOD_ELF
    if kind is RiderKind.HUMAN:return origin in human
    if kind is RiderKind.ELF:return origin in elf
    if kind is RiderKind.LICHE:return origin in human
    if kind in (RiderKind.TOMB_KING,RiderKind.ORC_BOSS,RiderKind.GOBLIN,RiderKind.ORC):return False
    return origin not in (*human,*elf)


def validate_mount_rider(mount: CombatMount | None, rider_kind: RiderKind | None) -> None:
    """Admit the explicit book eligibility, without an implicit Human default.

    Ordinary horses do not have a rider-kind requirement, so their source omits
    this conditional fact. The beastly rider benefits are restricted by GM175–176.
    """
    if mount is not None and type(mount) is not CombatMount:
        raise TypeError('mount requires its exact supported typed component or None')
    if rider_kind is not None and type(rider_kind) is not RiderKind:
        raise TypeError('rider kind requires its exact typed fact or None')
    if rider_kind not in mount_rider_kinds(mount):
        raise ValueError('mount requires its explicit eligible rider kind')


def mount_source_resilience_bonus(mount: CombatMount | None) -> int:
    """Base printed rider bonus; source admission separately checks rider kind.

    Barding is a distinct equipment source and is not implied by the mount.
    """
    if mount is not None and type(mount) is not CombatMount:
        raise TypeError('mount requires its exact supported typed component or None')
    if mount is None:return 0
    return {CombatMount.DEMIGRYPH:2,CombatMount.GREAT_STAG:2,CombatMount.GRIFFON:2,CombatMount.GIANT_BOAR:2,
        CombatMount.BONE_DRAGON:3,CombatMount.FOREST_DRAGON:4,CombatMount.WYVERN:3}.get(mount,1)


def _identifier(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(f'{label} requires an exact nonempty identifier')


@dataclass(frozen=True, slots=True)
class PcMountedState:
    actor_id: str
    mount: CombatMount | CarpetMount
    mounted: bool
    carpet_zone_id: str | None = field(default=None,kw_only=True)
    carpet_body_id: str | None = field(default=None,kw_only=True)

    def __post_init__(self):
        _identifier(self.actor_id, 'mounted actor')
        if type(self.mount) not in (CombatMount,CarpetMount):
            raise TypeError('mount requires its exact supported typed component')
        if self.mount is CarpetMount.FLYING_CARPET and not self.mounted:
            _identifier(self.carpet_zone_id,'detached Flying Carpet Zone')
        elif self.carpet_zone_id is not None:
            raise ValueError('only the detached carpet retains its separate Zone')
        if self.carpet_body_id is not None:
            if self.mount is not CarpetMount.FLYING_CARPET:
                raise ValueError('only the Flying Carpet retains a declared physical body')
            _identifier(self.carpet_body_id,'Flying Carpet physical body')
        if type(self.mounted) is not bool:
            raise TypeError('mounted requires an exact bool')


@dataclass(frozen=True, slots=True)
class PcDismountProof:
    actor_id: str
    source_id: str
    history_index: int
    previous: PcMountedState
    state: PcMountedState
    source_injury: CharacterInjuryState | ProfileInjuryState
    brawn_drag: BrawnDisplacementRequest | None = field(default=None, kw_only=True)
    gullet_attack_id: str | None = field(default=None,kw_only=True)
    mount_injury: ProfileInjuryState | None = field(default=None, kw_only=True)
    spectral_field: PcBattlefieldState | None = field(default=None, kw_only=True)
    spectral_previous_field: PcBattlefieldState | None = field(default=None, kw_only=True)
    spectral_round: int | None = field(default=None, kw_only=True)

    def __post_init__(self):
        if self.spectral_field is not None:
            from towr.domain.pc_battlefield_models import PcBattlefieldState
            if (type(self.spectral_field) is not PcBattlefieldState
                    or type(self.spectral_previous_field) is not PcBattlefieldState
                    or type(self.spectral_round) is not int or self.spectral_round < 1):
                raise TypeError('spectral dismount retains its actual placement and round')
        elif self.spectral_previous_field is not None or self.spectral_round is not None:
            raise ValueError('spectral dismount fields require their matching physical transition')
        _identifier(self.actor_id, 'dismounted actor')
        _identifier(self.source_id, 'dismount source')
        if type(self.history_index) is not int or self.history_index < 0:
            raise ValueError('dismount history index must be an exact nonnegative integer')
        for bank in (self.previous, self.state):
            if type(bank) is not PcMountedState:
                raise TypeError('dismount requires exact typed mount states')
            replace(bank)
        if (self.previous.actor_id != self.actor_id or self.state.actor_id != self.actor_id
                or self.previous.mount is not self.state.mount
                or not self.previous.mounted or self.state.mounted):
            raise ValueError('forced dismount must change this same mount from true to false')
        if type(self.source_injury) not in (CharacterInjuryState, ProfileInjuryState):
            raise TypeError('dismount requires its exact actual typed injury witness')
        replace(self.source_injury)
        if self.gullet_attack_id is not None:
            _identifier(self.gullet_attack_id,'successful Swallow Whole Attack')
            if self.mount_injury is not None or self.brawn_drag is not None:
                raise ValueError('swallowing dismount requires its own independent actual Attack')
        elif self.mount_injury is not None:
            if type(self.mount_injury) is not ProfileInjuryState:
                raise TypeError('incapacitated mount requires its own exact profile injury witness')
            replace(self.mount_injury)
            if self.brawn_drag is not None or not (self.mount_injury.defeated
                    or any(self.mount_injury.conditions.has(condition)
                        for condition in (Condition.PRONE, Condition.DEFENCELESS))):
                raise ValueError('body-driven dismount requires actual mount incapacity')
        elif self.brawn_drag is not None:
            if type(self.brawn_drag) is not BrawnDisplacementRequest:
                raise TypeError('dragged dismount requires its exact actual Brawn consequence')
            replace(self.brawn_drag)
            if self.brawn_drag.kind is not BrawnAttackEffect.DISMOUNT or self.brawn_drag.target_id != self.actor_id:
                raise ValueError('dragged dismount belongs to another actual target or alternative')
        elif not self.source_injury.conditions.has(Condition.PRONE) and not (
                self.previous.mount in MONSTROSITY_MOUNTS and injury_is_defeated(self.source_injury)):
            raise ValueError('forced dismount requires actual Prone after injury resolution')


def actor_source_mount(source):
    mount = getattr(source,'mount',None)
    validate_mount_rider(mount,getattr(source,'rider_kind',None))
    if getattr(getattr(source,'enchanted_items',None),'flying_carpet',False):
        if mount is not None:
            raise ValueError('Flying Carpet requires its own separate rider without another mount')
        return CarpetMount.FLYING_CARPET
    return mount


def validate_monster_rider_source(source, origin):
    mount = source.mount
    if source.armour is not None and source.armour.barding and mount not in BARDING_MOUNTS:
        raise ValueError('Barding requires a horse, Demigryph or Pegasus')
    if mount in GREENSKIN_MOUNTS:
        from towr.domain.generated_npc_models import GeneratedNpc
        if type(source) is not GeneratedNpc or origin is not None:
            raise ValueError('Greenskin mount requires its actual eligible NPC rider')
        support=source.support
        from towr.domain.npc_support_models import npc_support_flag
        if mount is CombatMount.GIANT_BOAR and npc_support_flag(support,'goblin') or mount in (CombatMount.GIANT_WOLF,CombatMount.GIANT_SPIDER) and npc_support_flag(support,'orc'):
            raise ValueError('Greenskin mount conflicts with the confirmed rider species')
        return
    if mount not in MONSTROSITY_MOUNTS:return
    if not rider_origin_matches(source.rider_kind,origin):
        raise ValueError('Monstrosity rider requires its actual compatible origin')


def initial_pc_mounts(source: PcMeleeScenario) -> tuple[PcMountedState, ...]:
    """Only explicit source components create mounts; names never select rules."""
    mounted = []
    for member in source.party:
        mount = actor_source_mount(member)
        if mount is not None:
            mounted.append(PcMountedState(member.actor_id, mount, True))
    for enemy in source.npc_sources:
        mount=initial_npc_mount_for_source(enemy)
        if mount is not None:mounted.append(mount)
    if len({member.actor_id for member in mounted}) != len(mounted):
        raise ValueError('mounted source actor IDs must be unique')
    if mounted and source.battlefield is None:
        raise ValueError('a mounted encounter requires its explicit battlefield')
    return tuple(mounted)


def initial_npc_mount_for_source(snapshot, *, creature_source=None)->PcMountedState|None:
    """One actual generated mount; natural full creatures are not riders."""
    from towr.domain.pc_actor_models import _readmit_actor_snapshot
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    if type(snapshot) is not NpcParticipantSnapshot:
        raise TypeError('NPC mount initialization requires its exact actual source snapshot')
    _readmit_actor_snapshot(snapshot)
    components=snapshot.definition.generated_components if creature_source is None else creature_source
    mount=actor_source_mount(components)
    return None if mount is None else PcMountedState(snapshot.state.actor_id,mount,True)


def _mounted_entry(state, actor):
    from towr.domain.pc_actor_models import pc_actor_side
    pc_actor_side(state,actor)
    return next((member for member in state.mounts if member.actor_id == actor), None)


def _rider_source(state, actor):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_creature_source
    pc_actor_side(state,actor)
    if actor in state.source.pc_activation_order:return state.source.participant(actor)
    return pc_npc_creature_source(state,actor) if actor in pc_npc_actor_ids(state) else None


def _active_mount(state, actor):
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor) is not None:return None
    member = _mounted_entry(state, actor)
    source = _rider_source(state, actor)
    mount = actor_source_mount(source)
    if member is None:
        if mount is not None:
            raise ValueError('mounted source must retain its actual mount state')
        return None
    replace(member)
    from towr.domain.pc_spectral_steed_models import spectral_rider
    spectral = spectral_rider(state,actor)
    if spectral is not None:
        mount = spectral.source.mount
    if member.mount is not mount:
        raise ValueError('mount state differs from the rider source component')
    if member.mount is CarpetMount.FLYING_CARPET:
        from towr.domain.pc_carpet_models import carpet_body_has_access
        if not carpet_body_has_access(state,member):return None
    body = next((row for row in state.companions if row.rider_id == actor), None)
    if body is not None:
        injury = body.snapshot.state.injury
        if injury.defeated or any(injury.conditions.has(condition)
                for condition in (Condition.PRONE, Condition.DEFENCELESS)):
            return None
    return member.mount if member.mounted else None


def pc_is_mounted(state: PcMeleeState, actor: str) -> bool:
    return _active_mount(state, actor) is not None


def mounted_monster_body(state, actor):
    """The living creature underneath this actual rider, if it is a Monstrosity."""
    mount = next((row for row in state.mounts if row.actor_id == actor and row.mounted),None)
    if mount is None or mount.mount not in MONSTROSITY_MOUNTS:return None
    body = next((row for row in state.companions if row.rider_id == actor),None)
    if body is None:raise ValueError('mounted Monstrosity lost its actual body')
    if body.snapshot.state.injury.defeated:return None
    return body


def mount_resilience_bonus(state: PcMeleeState, actor: str) -> int:
    """PG97: this bonus counts as armoured, but is not physically worn armour."""
    mount = _active_mount(state, actor)
    if mount is None or mount is CarpetMount.FLYING_CARPET:
        return 0
    from towr.domain.pc_spectral_steed_models import spectral_rider
    if spectral_rider(state, actor) is not None:
        return 1
    from towr.domain.armour_models import ArmourLoadout
    from towr.domain.pc_armour_models import actor_armour
    from towr.domain.pc_rust_models import armour_rust_damage, RustObjectKind, RustDamage
    armour = actor_armour(state,actor)
    if armour is not None:
        if type(armour) is not ArmourLoadout:
            raise TypeError('mounted armour requires its exact typed equipment source')
        replace(armour)
    barding = (armour is not None and armour.barding
        and armour_rust_damage(state,actor,RustObjectKind.BARDING) is not RustDamage.RUSTED)
    return mount_source_resilience_bonus(mount) + int(barding)


def mounted_armour_test_exemptions(state: PcMeleeState, actor: str, skill: Skill,
        *, oppose_attack: bool = False, control_mount: bool = False) -> dict[str, bool]:
    """Return only printed exemptions; they neither change Agility nor its cap."""
    if type(skill) is not Skill:
        raise TypeError('mounted Test requires its exact typed Skill')
    if type(oppose_attack) is not bool or type(control_mount) is not bool:
        raise TypeError('mounted Test context requires exact bool facts')
    mount = _active_mount(state, actor)
    bretonnian = (mount is CombatMount.BRETONNIAN_WARHORSE
        and (oppose_attack or control_mount))
    demigryph = mount is CombatMount.DEMIGRYPH
    return dict(ignore_heavy=bretonnian or demigryph,
        ignore_full_plate=demigryph, ignore_barding=bretonnian,
        mounted=mount is not None and mount is not CarpetMount.FLYING_CARPET)


def mounted_test_modifiers(state: PcMeleeState, actor: str, skill: Skill,
        *, oppose_attack: bool = False, control_mount: bool = False) -> tuple[DiceModifier, ...]:
    """PG124: an Elven Steed helps only Athletics control/opposition Tests."""
    if type(skill) is not Skill:
        raise TypeError('mounted Test requires its exact typed Skill')
    if type(oppose_attack) is not bool or type(control_mount) is not bool:
        raise TypeError('mounted Test context requires exact bool facts')
    mount = _active_mount(state, actor)
    return ((DiceModifier(ELVEN_STEED_RULE_ID, 1),)
        if mount is CombatMount.ELVEN_STEED and skill is Skill.ATHLETICS
            and (oppose_attack or control_mount) else ())


def mounted_can_fly(state: PcMeleeState, actor: str) -> bool:
    """Actual current Fly capability, distinct from permission for a move."""
    mount = _active_mount(state, actor)
    if mount is CarpetMount.FLYING_CARPET:
        return True
    from towr.domain.pc_spectral_steed_models import spectral_can_fly, spectral_rider
    spectral = spectral_rider(state,actor) if mount is not None else None
    if spectral is not None:
        return spectral_can_fly(state,spectral)
    if mount in MONSTROSITY_MOUNTS:
        body = mounted_monster_body(state,actor)
        if body is None:return False
        return actor_can_fly(state,body.snapshot.state.actor_id)
    if mount is not CombatMount.PEGASUS:
        return False
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_companion_models import mount_companion_actor_id
    row = pc_companion(state, mount_companion_actor_id(actor))
    # A remounted Pegasus retains its own W1 flight loss (GM176).
    return row is None or (not injury_is_defeated(row.snapshot.state.injury) and row.snapshot.state.injury.wounds == 0)


def actor_can_fly(state, actor):
    from towr.domain.pc_monstrosity_models import actor_monstrosity
    monster = actor_monstrosity(state, actor)
    if monster is not None and monster.has_flight:
        from towr.domain.pc_actor_models import pc_actor_injury
        injury = pc_actor_injury(state, actor)
        return (not injury_is_defeated(injury) and (monster.flight_lost_from_wounds is None
            or injury.wounds < monster.flight_lost_from_wounds))
    from towr.domain.brute_wound_models import brute_wound_source
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    if actor not in state.source.pc_activation_order:
        bands = brute_wound_source(pc_actor_npc_snapshot(state,actor).definition)
        if bands is not None and bands.fly:
            injury = pc_actor_npc_snapshot(state,actor).state.injury
            return not injury_is_defeated(injury) and (bands.flight_lost_from_wounds is None
                or injury.wounds < bands.flight_lost_from_wounds)
    from towr.domain.pc_actor_models import pc_companion
    row = pc_companion(state, actor)
    if row is None:
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        if actor in pc_npc_actor_ids(state):
            source=pc_npc_creature_source(state,actor)
            if type(source) is FullCreatureSource:
                return (source.can_fly or mounted_can_fly(state,actor)) and not injury_is_defeated(state.enemy(actor).state.injury)
        return mounted_can_fly(state, actor)
    mount = next(mount for mount in state.mounts if mount.actor_id == row.rider_id)
    from towr.domain.pc_spectral_steed_models import spectral_can_fly, spectral_rider
    spectral = spectral_rider(state,row.rider_id)
    if spectral is not None:
        return spectral_can_fly(state,spectral)
    return (mount.mount is CombatMount.PEGASUS and not injury_is_defeated(row.snapshot.state.injury)
        and row.snapshot.state.injury.wounds == 0)


def mounted_give_ground_broken(state: PcMeleeState, actor: str, attack_skill: Skill) -> bool:
    """GM175 Fearsome; GM135 Skeletal Steed grants Frightening, not all attacks."""
    if type(attack_skill) is not Skill:
        raise TypeError('mounted attack requires its exact typed Skill')
    mount = _active_mount(state, actor)
    return mount in (CombatMount.DEMIGRYPH, CombatMount.GREAT_STAG) or (mount is CombatMount.SKELETAL_STEED
        and attack_skill in (Skill.MELEE, Skill.BRAWN))


def pc_mount_speed(state: PcMeleeState, actor: str, base_speed: MovementSpeed) -> MovementSpeed:
    if type(base_speed) is not MovementSpeed:
        raise TypeError('mount speed needs the exact current base speed')
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    if actor in pc_npc_actor_ids(state):
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        snapshot = pc_actor_npc_snapshot(state, actor)
        from towr.domain.brute_wound_models import brute_wound_source
        bands = brute_wound_source(snapshot.definition)
        if bands is not None and bands.speed is not None:
            if base_speed is not MovementSpeed.SLOW:
                base_speed = bands.current_speed(snapshot.state.injury.wounds)
        elif base_speed is MovementSpeed.NORMAL:
            source=pc_npc_creature_source(state,actor)
            if type(source) is FullCreatureSource:base_speed=source.speed
            else:
                from towr.domain.npc_natural_combat_models import natural_combat_source
                natural=natural_combat_source(snapshot.definition)
                if natural is not None:base_speed=natural.speed
    mounted = pc_is_mounted(state, actor)
    # A current Slow restriction (for example an actual Wound) still applies.
    return MovementSpeed.FAST if mounted and base_speed is not MovementSpeed.SLOW else base_speed


def pc_mounted_attack_effects(state: PcMeleeState, actor: str, target: str,
        *, is_charge: bool, attack_skill: Skill = Skill.MELEE,
        using_mount_attack: bool = False) -> tuple[SecondaryEffectSpec, ...]:
    """The action owner supplies actual Charge, never a voluntary modifier flag."""
    from towr.domain.pc_actor_models import pc_actor_side
    pc_actor_side(state,target)
    if actor == target:
        raise ValueError('mounted attack target must differ from its actor')
    if type(is_charge) is not bool:
        raise TypeError('mounted attack needs an exact actual-Charge bool')
    if type(attack_skill) is not Skill:
        raise TypeError('mounted attack needs its exact actual Skill')
    if type(using_mount_attack) is not bool:
        raise TypeError('mounted effects retain their actual rider or mount Attack source')
    mount = _active_mount(state, actor)
    if mount is None or mount is CarpetMount.FLYING_CARPET:
        return ()
    if mount in GREENSKIN_MOUNTS:
        from towr.domain.attack_models import ConditionOnHitSpec
        return ((ConditionOnHitSpec(Condition.DRAINED,GIANT_SPIDER_RIDER_RULE_ID,EffectClassification.UNCLASSIFIED),)
            if mount is CombatMount.GIANT_SPIDER else ())
    if mount in MONSTROSITY_MOUNTS:
        from towr.domain.pc_monstrosity_models import terrifying_attack_effects
        return terrifying_attack_effects(state,actor)
    after_ground = ()
    if mounted_give_ground_broken(state, actor, attack_skill) and not (
            using_mount_attack and mount is CombatMount.SKELETAL_STEED):
        # PG76: Frightening does not affect an enemy that is Fearsome. The
        # current generated source grants Fearsome through a real Demigryph.
        from towr.domain.pc_frightening_models import pc_actor_fearsome
        immune = mount is CombatMount.SKELETAL_STEED and pc_actor_fearsome(state,target)
        if not immune:
            after_ground = (ConditionAfterGiveGroundSpec(Condition.BROKEN,
                (DEMIGRYPH_FEARSOME_RULE_ID if mount is CombatMount.DEMIGRYPH else
                 GREAT_STAG_FEARSOME_RULE_ID if mount is CombatMount.GREAT_STAG else SKELETAL_STEED_FRIGHTENING_RULE_ID),
                EffectClassification.UNCLASSIFIED if mount in (CombatMount.DEMIGRYPH,CombatMount.GREAT_STAG)
                    else EffectClassification.PSYCHOLOGICAL),)
    if mount is CombatMount.DEMIGRYPH or not is_charge:
        return after_ground
    unrestricted_charge = mount in (CombatMount.PEGASUS, CombatMount.GREAT_STAG)
    if not unrestricted_charge and target not in state.source.pc_activation_order:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        if pc_actor_npc_snapshot(state,target).definition.injury_policy is TargetInjuryPolicy.MONSTROSITY:
            return after_ground
    return (ProneBeforeGiveGroundSpec(
        (PEGASUS_KNIGHTS_RULE_ID if mount is CombatMount.PEGASUS else
         GREAT_STAG_KNIGHTS_RULE_ID if mount is CombatMount.GREAT_STAG else HORSE_NOBLE_STEED_RULE_ID),
        affects_monstrosities=unrestricted_charge), *after_ground)


def mounted_allows_give_ground(state,actor,skill):
    return skill is not Skill.MELEE or not any(row.actor_id==actor and row.mount is CombatMount.GIANT_WOLF
        and row.mounted for row in state.mounts) or _active_mount(state,actor) is not CombatMount.GIANT_WOLF


def mounted_boar_charge(state,actor,*,charging):
    return (charging and any(row.actor_id==actor and row.mount is CombatMount.GIANT_BOAR
        and row.mounted for row in state.mounts) and _active_mount(state,actor) is CombatMount.GIANT_BOAR)


def actor_has_scitter_scatter(state, actor):
    from towr.domain.pc_actor_models import pc_companion,pc_actor_npc_snapshot
    from towr.domain.pc_companion_effect_models import companion_profile
    companion=pc_companion(state,actor)
    if companion is not None:return companion_profile(state,actor).kind is CombatMount.GIANT_SPIDER
    if pc_is_mounted(state,actor):
        return _active_mount(state,actor) is CombatMount.GIANT_SPIDER
    if actor in state.source.pc_activation_order:return False
    definition=pc_actor_npc_snapshot(state,actor).definition
    return definition.id=='pc-book-npc:giant_spider' or getattr(definition.support,'scitter_scatter',False)


def actor_rider_kind(state,actor):
    """Source species remains true even after forced dismount."""
    source=_rider_source(state,actor)
    return getattr(source,'rider_kind',None)


def _spectral_dismount(state, proof):
    from towr.domain.pc_spectral_steed_models import spectral_rider
    if spectral_rider(state,proof.actor_id) is None:
        return proof
    from towr.domain.pc_mount_retention_models import _retained_battlefield
    body = next(row for row in state.companions if row.rider_id == proof.actor_id)
    field = _retained_battlefield(state.battlefield, proof.actor_id, body.snapshot.state.actor_id, body.stored_spatial_usage)
    return replace(proof, spectral_field=field, spectral_previous_field=state.battlefield,
        spectral_round=state.round_state.round_number)


def _source_id(source, actor, history_index):
    return f'{source.id}:dismount:{history_index}:{actor}'


def _injury(state, actor):
    return (state.participant(actor).injury if actor in state.source.pc_activation_order
        else state.enemy(actor).state.injury)


def detached_mount(state, member):
    if member.mount is CarpetMount.FLYING_CARPET:
        zone=state.battlefield.spatial.placement_for(member.actor_id).zone_id
        return replace(member,mounted=False,carpet_zone_id=zone)
    return replace(member,mounted=False)


def expected_pc_dismount(state: PcMeleeState) -> PcDismountProof | None:
    # Near Miss and queued injury consequences must settle first. A pending
    # spell, however, must not let an already-Prone rider retain Horse bonuses.
    if state.pending_wound is not None:
        return None
    from towr.domain.pc_brawn_displacement_models import _pending, _bound_displacement
    drag = _pending(state)
    if drag is not None and drag.kind is BrawnAttackEffect.DISMOUNT:
        _bound_displacement(state, drag)
        member = next((member for member in state.mounts if member.actor_id == drag.target_id), None)
        if member is None or not member.mounted:
            raise ValueError('actual Brawn drag requires its still-mounted target')
        if member.mount is CarpetMount.FLYING_CARPET:
            from towr.domain.pc_carpet_models import carpet_body_has_access
            if not carpet_body_has_access(state,member):
                raise ValueError('actual Brawn drag must target the body riding the Flying Carpet')
        index = len(state.history)
        return _spectral_dismount(state, PcDismountProof(member.actor_id, _source_id(state.source, member.actor_id, index),
            index, member, detached_mount(state,member), _injury(state, member.actor_id), brawn_drag=drag))
    if state.pending:
        return None
    from towr.domain.pc_gullet_models import pending_gullet_capture
    capture=pending_gullet_capture(state)
    if capture is not None:
        member=next((row for row in state.mounts if row.actor_id==capture.actor_id and row.mounted),None)
        if member is not None and pc_is_mounted(state,capture.actor_id):
            index=len(state.history)
            return _spectral_dismount(state,PcDismountProof(member.actor_id,_source_id(state.source,member.actor_id,index),
                index,member,detached_mount(state,member),_injury(state,member.actor_id),gullet_attack_id=capture.attack_id))
    for member in state.mounts:
        injury = _injury(state, member.actor_id)
        if member.mount is CarpetMount.FLYING_CARPET:
            from towr.domain.pc_carpet_models import carpet_body_has_access
            if not carpet_body_has_access(state,member):continue
        if member.mounted and (injury.conditions.has(Condition.PRONE) or (
                member.mount in MONSTROSITY_MOUNTS and injury_is_defeated(injury))):
            index = len(state.history)
            return _spectral_dismount(state, PcDismountProof(member.actor_id, _source_id(state.source, member.actor_id, index),
                index, member, detached_mount(state,member), injury))
        body = next((row for row in state.companions if row.rider_id == member.actor_id), None)
        if member.mounted and body is not None:
            own = body.snapshot.state.injury
            if own.defeated or any(own.conditions.has(condition)
                    for condition in (Condition.PRONE, Condition.DEFENCELESS)):
                index = len(state.history)
                return _spectral_dismount(state, PcDismountProof(member.actor_id, _source_id(state.source, member.actor_id, index),
                    index, member, replace(member, mounted=False), injury, mount_injury=own))
    return None


def updated_pc_mounts(state: PcMeleeState, proof: PcDismountProof) -> tuple[PcMountedState, ...]:
    if type(proof) is not PcDismountProof:
        raise TypeError('mount transition requires its exact forced-dismount proof')
    replace(proof)
    if proof != expected_pc_dismount(state):
        raise ValueError('dismount differs from its actual current Prone/drag source prefix')
    return tuple(proof.state if member.actor_id == proof.actor_id else member
        for member in state.mounts)


def validate_pc_mounts(state: PcMeleeState) -> None:
    """Replay the source-bound bank; the owner also checks actual injury prefixes."""
    from towr.domain.pc_spectral_steed_models import spectral_arrival_from_proof, PcSpectralEnd, PcSpectralMountProof
    from towr.domain.pc_spatial_miscast_models import miscast_transport_from_proof
    if type(state.mounts) is not tuple or any(type(member) is not PcMountedState
            for member in state.mounts):
        raise TypeError('mount bank requires an exact ordered tuple of typed states')
    for member in state.mounts:
        replace(member)
    bank = initial_pc_mounts(state.source)
    for index, proof in enumerate(state.history):
        from towr.domain.pc_carpet_models import carpet_mounts_after_bilocation
        bank=carpet_mounts_after_bilocation(state,bank,proof,index=index)
        from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
        if type(proof) is PcFascinatingRiftClose and proof.carpet_mount is not None:
            bank=tuple(proof.carpet_mount if row.actor_id==proof.entrant_id else row for row in bank)
            continue
        transport = miscast_transport_from_proof(proof)
        if transport is not None and (transport.companion is not None or transport.carpet_mount is not None):
            mounted = next(row for row in bank if row.actor_id == transport.actor_id)
            if not mounted.mounted:
                raise ValueError('Random Transport cannot leave behind an already detached mount')
            bank = tuple((transport.carpet_mount if transport.carpet_mount is not None else replace(row,mounted=False))
                if row is mounted else row for row in bank)
            continue
        if (arrival := spectral_arrival_from_proof(proof)) is not None:
            bank = (*bank,arrival.mount)
            continue
        if type(proof) is PcSpectralEnd and proof.disappears:
            bank = tuple(row for row in bank if row.actor_id != proof.actor_id)
            continue
        if type(proof) is PcSpectralMountProof:
            bank = tuple(replace(row,mounted=True) if row.actor_id == proof.actor_id else row for row in bank)
            continue
        from towr.domain.pc_miracle_models import PcMiracleProof
        if type(proof) is PcMiracleProof:
            from towr.domain.faith_prayer_test_models import _same
            if not _same(proof.source.history,state.history[:index]) or not _same(proof,replace(proof)):
                raise ValueError('arriving mount lost its actual paid source prefix')
            arrivals=tuple(mount for arrival in proof.reinforcements
                if (mount:=initial_npc_mount_for_source(arrival.initial_snapshot,creature_source=arrival.spec.npc)) is not None)
            if {row.actor_id for row in bank}&{row.actor_id for row in arrivals}:
                raise ValueError('arriving mount cannot duplicate an actual existing rider')
            bank=(*bank,*arrivals)
            continue
        from towr.domain.pc_daemon_rift_models import daemon_arrival_from_proof
        from towr.domain.pc_raise_dead_models import raised_skeleton_arrival
        arrival=daemon_arrival_from_proof(proof) or raised_skeleton_arrival(proof)
        if arrival is not None:
            mount=initial_npc_mount_for_source(arrival.initial_snapshot,creature_source=arrival.npc)
            if mount is not None:
                if any(row.actor_id==mount.actor_id for row in bank):
                    raise ValueError('arriving mount cannot duplicate an actual existing rider')
                bank=(*bank,mount)
            continue
        from towr.domain.pc_carpet_models import PcCarpetMoveProof
        if type(proof) is PcCarpetMoveProof:
            replace(proof)
            previous=next((row for row in bank if row.actor_id==proof.actor_id),None)
            if index!=proof.history_index or previous!=proof.previous_mount:
                raise ValueError('Flying Carpet movement changed its actual mounted source')
            bank=tuple(proof.mount if row.actor_id==proof.actor_id else row for row in bank)
            continue
        from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
        if type(proof) is PcPortalDismountMovementProof:
            from towr.domain.faith_prayer_test_models import _same
            replace(proof)
            previous=next((row for row in bank if row.actor_id==proof.actor_id),None)
            if index!=proof.history_index or not _same(previous,proof.previous_mount):
                raise ValueError('voluntary Portal dismount changed its actual mounted source prefix')
            bank=tuple(proof.mount if row.actor_id==proof.actor_id else row for row in bank)
            continue
        from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
        if type(proof) is PcCompanionDepartureProof:
            replace(proof)
            previous=next((row for row in bank if row.actor_id==proof.rider_id),None)
            if index != proof.history_index or previous != proof.previous_mount:
                raise ValueError('companion departure changed its actual mount prefix')
            bank=tuple(proof.mount if row.actor_id==proof.rider_id else row for row in bank)
            continue
        from towr.domain.pc_back_in_saddle_models import BACK_IN_SADDLE_REMOUNT_PROOFS
        if type(proof) in BACK_IN_SADDLE_REMOUNT_PROOFS:
            replace(proof)
            previous = next((row for row in bank if row.actor_id == proof.actor_id), None)
            if index != proof.history_index or previous != proof.previous_mount:
                raise ValueError('remount differs from its actual source-bound detached mount prefix')
            bank = tuple(proof.mount if row.actor_id == proof.actor_id else row for row in bank)
            continue
        if type(proof) is not PcDismountProof:
            continue
        replace(proof)
        if (proof.history_index != index
                or proof.source_id != _source_id(state.source, proof.actor_id, index)):
            raise ValueError('dismount proof must retain its exact source history position')
        previous = next((member for member in bank if member.actor_id == proof.actor_id), None)
        if previous != proof.previous:
            raise ValueError('dismount proof changes an unavailable or already-departed mount')
        expected_injury_type = (CharacterInjuryState
            if proof.actor_id in state.source.pc_activation_order
                or _npc_source_policy(state,proof.actor_id) is TargetInjuryPolicy.CHAMPION
            else ProfileInjuryState)
        if type(proof.source_injury) is not expected_injury_type:
            raise TypeError('dismount injury witness differs from the actual rider kind')
        if proof.gullet_attack_id is not None:
            from towr.domain.pc_gullet_models import valid_gullet_dismount_source
            if not valid_gullet_dismount_source(state.history[:index],proof.gullet_attack_id,proof.actor_id):
                raise ValueError('swallowing dismount history lacks its actual successful Attack')
        if proof.brawn_drag is not None:
            from towr.domain.pc_melee_result_models import PcAttackProof
            from towr.domain.pc_demigryph_models import pc_kernel_resolution
            request = proof.brawn_drag
            source = next((candidate for candidate in state.history[:index]
                if type(candidate) is PcAttackProof
                and candidate.request.kernel_request.id == request.resolution_id), None)
            if (source is None or source.request.actor_id != request.actor_id
                    or source.request.target_id != request.target_id
                    or request not in pc_kernel_resolution(source).follow_ups
                    or getattr(source.weapon_intent, 'brawn_effect', None) is not BrawnAttackEffect.DISMOUNT):
                raise ValueError('dragged mount history lacks its actual frozen successful Brawn Attack')
        bank = tuple(proof.state if member.actor_id == proof.actor_id else member for member in bank)
    if state.mounts != bank:
        raise ValueError('mount bank differs from the initial source and actual dismount history')


def _npc_source_policy(state,actor):
    from towr.domain.pc_npc_source_registry import pc_npc_current_source
    return pc_npc_current_source(state,actor).definition.injury_policy

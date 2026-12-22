"""Declared physical Enchanted Items (GM1.1 VI88–90)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from enum import Enum

from towr.domain.pc_bilocation_models import BilocationBody

if TYPE_CHECKING:
    from towr.domain.pc_taal_ring_models import RingOfTaal
    from towr.domain.pc_silver_horn_models import SilverHornUse


def _id(value):
    if type(value) is not str or not value.strip() or value != value.strip():
        raise ValueError('enchanted item requires an exact nonempty source identifier')


def _turn(round_number, body):
    if type(round_number) is not int or round_number < 1:
        raise ValueError('enchanted item use requires an actual positive round')
    if body is not None and (type(body) is not BilocationBody or body.value not in ('first','second')):
        raise TypeError('enchanted item use requires its actual physical body')


@dataclass(frozen=True, slots=True)
class WhisperUse:
    id: str
    round_number: int
    body: BilocationBody | None = None

    def __post_init__(self):
        _id(self.id)
        _turn(self.round_number,self.body)


class WhisperBreathKind(str, Enum):
    EXHALE = 'exhale'
    BREATHE = 'breathe'


@dataclass(frozen=True, slots=True)
class WhisperBreath:
    id: str
    round_number: int
    kind: WhisperBreathKind
    gm_confirmation_id: str
    body: BilocationBody | None = None

    def __post_init__(self):
        _id(self.id)
        _id(self.gm_confirmation_id)
        _turn(self.round_number,self.body)
        if type(self.kind) is not WhisperBreathKind:
            raise TypeError('Whisper breath requires its exact event kind')


class TankardEventKind(str, Enum):
    FILL = 'fill'
    DRINK = 'drink'
    POUR_OUT = 'pour_out'


@dataclass(frozen=True, slots=True)
class TankardEvent:
    id: str
    round_number: int
    kind: TankardEventKind
    gm_confirmation_id: str
    liquid_id: str | None = None
    potable: bool | None = None
    alcohol_exposure_id: str | None = None
    body: BilocationBody | None = None

    def __post_init__(self):
        _id(self.id)
        _id(self.gm_confirmation_id)
        _turn(self.round_number,self.body)
        if type(self.kind) is not TankardEventKind:
            raise TypeError('Tankard event requires its exact event kind')
        if self.kind is TankardEventKind.FILL:
            _id(self.liquid_id)
            if type(self.potable) is not bool:
                raise TypeError('Tankard fill requires confirmed potability')
        elif self.liquid_id is not None or self.potable is not None:
            raise ValueError('Tankard drink or pour uses its actual current contents')
        if self.alcohol_exposure_id is not None:
            _id(self.alcohol_exposure_id)
            if self.kind is not TankardEventKind.DRINK:
                raise ValueError('only actual Tankard drinking may trigger an alcohol exposure')


@dataclass(frozen=True, slots=True)
class GauntletChallenge:
    id: str
    round_number: int
    target_id: str
    body: BilocationBody | None = None
    target_body: BilocationBody | None = None

    def __post_init__(self):
        _id(self.id)
        _id(self.target_id)
        _turn(self.round_number,self.body)
        _turn(self.round_number,self.target_body)


@dataclass(frozen=True, slots=True)
class GauntletPickup:
    id: str
    round_number: int
    owner_id: str
    body: BilocationBody | None = None

    def __post_init__(self):
        _id(self.id)
        _id(self.owner_id)
        _turn(self.round_number,self.body)


class HailArrowWindow(str, Enum):
    ORDINARY = 'ordinary'
    STAND_AND_SHOOT = 'stand_and_shoot'
    DETACHMENT = 'detachment'


@dataclass(frozen=True, slots=True)
class HailArrowUse:
    id: str
    round_number: int
    weapon_source_id: str
    target_id: str
    sturdy_bow_confirmation_id: str | None = None
    body: BilocationBody | None = None
    target_body: BilocationBody | None = None
    window: HailArrowWindow = HailArrowWindow.ORDINARY

    def __post_init__(self):
        for value in (self.id,self.weapon_source_id,self.target_id):
            _id(value)
        _turn(self.round_number,self.body)
        _turn(self.round_number,self.target_body)
        if type(self.window) is not HailArrowWindow:
            raise TypeError('Hail of Doom requires its exact permitted shot window')
        if self.sturdy_bow_confirmation_id is not None:
            _id(self.sturdy_bow_confirmation_id)


@dataclass(frozen=True, slots=True)
class EnchantedItems:
    tankard: bool = False
    tankard_events: tuple[TankardEvent, ...] = ()
    whisper_uses: tuple[WhisperUse, ...] = ()
    whisper_breaths: tuple[WhisperBreath, ...] = ()
    flying_carpet: bool = False
    carpet_body: BilocationBody | None = None
    carpet_mount_rounds: tuple[int,...] = ()
    carpet_dismount_rounds: tuple[int,...] = ()
    gauntlet: bool = False
    gauntlet_challenges: tuple[GauntletChallenge,...] = ()
    gauntlet_pickups: tuple[GauntletPickup,...] = ()
    hail_arrows: tuple[HailArrowUse,...] = ()
    ring_of_taal: RingOfTaal | None = None
    silver_horn: bool = False
    silver_horn_uses: tuple[SilverHornUse,...] = ()

    def __post_init__(self):
        if any(type(value) is not bool for value in (self.tankard,self.flying_carpet,self.gauntlet,self.silver_horn)):
            raise TypeError('Enchanted Item possession requires explicit bool facts')
        for rounds in (self.carpet_mount_rounds,self.carpet_dismount_rounds):
            if type(rounds) is not tuple or any(type(number) is not int or number < 1 for number in rounds) or len(set(rounds)) != len(rounds):
                raise ValueError('Carpet boarding declarations require distinct positive rounds')
        if self.carpet_body is not None:
            _turn(1,self.carpet_body)
        if (self.carpet_mount_rounds or self.carpet_dismount_rounds or self.carpet_body is not None) and not self.flying_carpet:
            raise ValueError('Carpet movement requires the actual Flying Carpet')
        if set(self.carpet_mount_rounds)&set(self.carpet_dismount_rounds):
            raise ValueError('Carpet boarding and dismounting require separate declared rounds')
        if self.tankard_events and not self.tankard:
            raise ValueError('Tankard events require the actual item')
        for rows, kind in ((self.tankard_events,TankardEvent),(self.whisper_uses,WhisperUse),
                           (self.whisper_breaths,WhisperBreath),
                           (self.gauntlet_challenges,GauntletChallenge),(self.gauntlet_pickups,GauntletPickup),
                           (self.hail_arrows,HailArrowUse)):
            if type(rows) is not tuple or any(type(row) is not kind for row in rows):
                raise TypeError('enchanted item declarations require immutable typed rows')
            for row in rows:
                replace(row)
        if self.ring_of_taal is not None:
            from towr.domain.pc_taal_ring_models import RingOfTaal
            if type(self.ring_of_taal) is not RingOfTaal:
                raise TypeError('Ring of Taal needs its exact declared source')
            replace(self.ring_of_taal)
        if type(self.silver_horn_uses) is not tuple:
            raise TypeError('Silver Horn needs immutable declared uses')
        if self.silver_horn_uses:
            from towr.domain.pc_silver_horn_models import SilverHornUse
            if not self.silver_horn or any(type(row) is not SilverHornUse for row in self.silver_horn_uses):
                raise ValueError('Silver Horn use requires its actual source')
            for row in self.silver_horn_uses:
                replace(row)
            if len({row.round_number for row in self.silver_horn_uses})!=len(self.silver_horn_uses):
                raise ValueError('one declared Silver Horn action per round')
        all_rows = self.events
        if len({row.id for row in all_rows}) != len(all_rows):
            raise ValueError('enchanted item events require distinct actual IDs')
        if len({row.round_number for row in self.whisper_uses}) != len(self.whisper_uses):
            raise ValueError('one Whisper bottle can be consumed per identity per round')
        if len({row.round_number for row in self.hail_arrows}) != len(self.hail_arrows):
            raise ValueError('Hail of Doom Arrow requires one declared shot per round')
        exposures = tuple(row.alcohol_exposure_id for row in self.tankard_events if row.alcohol_exposure_id is not None)
        if len(set(exposures)) != len(exposures):
            raise ValueError('Tankard events cannot repeat the same actual alcohol exposure')
        current = None
        for row in sorted(self.tankard_events,key=lambda event:event.round_number):
            if row.kind is TankardEventKind.FILL:
                if current is not None:
                    raise ValueError('Tankard must be empty before a declared fill')
                current = row
            else:
                if current is None:
                    raise ValueError('Tankard drink or pour requires earlier declared filling')
                if row.alcohol_exposure_id is not None and not current.potable:
                    raise ValueError('Tankard alcohol exposure requires confirmed potable contents')
                current = None
        if self.whisper_breaths and not self.whisper_uses:
            raise ValueError('Whisper breath events require its finite bottle supply')

    @property
    def events(self):
        return (*self.tankard_events,*self.whisper_uses,*self.whisper_breaths,
            *self.gauntlet_challenges,*self.gauntlet_pickups,*self.hail_arrows,*self.silver_horn_uses,
            *(() if self.ring_of_taal is None else self.ring_of_taal.casts))


def validate_enchanted_items(source):
    if type(source) is not EnchantedItems:
        raise TypeError('enchanted items require their exact typed source')
    replace(source)


def validate_consumable_sources(items, occupied_ids=()):
    from towr.domain.potion_models import ConsumableItem
    if type(items) is not tuple or any(type(item) is not ConsumableItem for item in items):
        raise TypeError('consumables require an immutable ordered tuple of typed items')
    for item in items:
        replace(item)
    ids = {item.id for item in items}
    if len(ids) != len(items) or ids.intersection(occupied_ids):
        raise ValueError('consumables require distinct physical source IDs')

def validate_silver_horn_owner(source, facts, fellowship, leadership):
    if not source.silver_horn:
        return
    from towr.domain.talent_models import TalentLoreFact
    if (TalentLoreFact('music',False) not in getattr(facts,'lores',())
            or type(fellowship) is not int or fellowship<1
            or type(leadership) is not int or leadership<1):
        raise ValueError('Silver Horn requires actual Music Lore and Fellowship/Leadership')


def validate_enchanted_equipment(source, weapons, *, mount=None, barding=False):
    from towr.domain.weapon_catalog import WeaponKind
    if source.flying_carpet and (mount is not None or barding):
        raise ValueError('Flying Carpet cannot share an ordinary mount or Barding source')
    supported = {WeaponKind.WARBOW,WeaponKind.LONGBOW,WeaponKind.DRAGON_BOW}
    for arrow in source.hail_arrows:
        weapon = next((row for row in weapons if getattr(row,'source_item_id',row.id)==arrow.weapon_source_id),None)
        if weapon is None:
            raise ValueError('Hail of Doom Arrow requires its actual bow source')
        kind = WeaponKind(getattr(weapon,'kind',getattr(weapon,'weapon',None)).value)
        if kind not in supported and (kind is not WeaponKind.SHORTBOW or arrow.sturdy_bow_confirmation_id is None):
            raise ValueError('Hail of Doom Arrow requires a sturdy actual bow')


def validate_enchanted_scene_owner(source, actor, scene, max_rounds, *, arena_id=None):
    from towr.domain.ingestion_models import ToxinExposurePhase
    from towr.domain.iron_gut_models import IngestionKind
    exposures = {} if scene is None else {row.id:row for row in scene.toxin_exposures}
    bodies = set() if scene is None else {row.caster_id for row in scene.bilocations}
    if source.flying_carpet and (scene is None or scene.airspace is None):
        raise ValueError('Flying Carpet requires its actual open airspace scene')
    if source.flying_carpet and ((actor in bodies)!=(source.carpet_body is not None)):
        raise ValueError('Flying Carpet requires its declared physical body for Bilocation')
    if any(number > max_rounds for number in (*source.carpet_mount_rounds,*source.carpet_dismount_rounds)):
        raise ValueError('Carpet movement must be declared within actual battle rounds')
    if source.hail_arrows and scene is None:
        raise ValueError('Hail of Doom Arrow requires an actual target Zone')
    for event in source.events:
        if getattr(event,'target_body',None) is not None and event.target_id not in bodies:
            raise ValueError('enchanted item target body requires a real Bilocation source')
        if event.round_number > max_rounds or event.body is not None and actor not in bodies:
            raise ValueError('enchanted item requires its actual round and physical body declaration')
    if source.ring_of_taal is not None and any(row.round_number>max_rounds for row in source.ring_of_taal.observance_events):
        raise ValueError('Ring of Taal observance events require actual battle rounds')
    for row in source.silver_horn_uses:
        for recipient in row.recipients:
            if recipient.body is not None and recipient.actor_id not in bodies:
                raise ValueError('Silver Horn recipient needs declared Bilocation')
            if recipient.enemy_body is not None and recipient.enemy_id not in bodies:
                raise ValueError('Silver Horn enemy body needs declared Bilocation')
            if recipient.zone_id is not None:
                if scene is None:
                    raise ValueError('Silver Horn advance requires the actual battlefield')
                if arena_id is not None:
                    from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS
                    offset=_INITIAL_ZONE_OFFSETS[scene.initial_range]
                    layers=('zone','air') if scene.airspace is not None else ('zone',)
                    if recipient.zone_id not in {f'{arena_id}:{layer}:{number}'
                            for layer in layers for number in range(-3,offset+4)}:
                        raise ValueError('Silver Horn advance must name an actual Zone')
    for event in source.tankard_events:
        if event.alcohol_exposure_id is not None:
            exposure = exposures.get(event.alcohol_exposure_id)
            if (exposure is None or exposure.kind is not IngestionKind.ALCOHOL
                    or exposure.phase is not ToxinExposurePhase.BEFORE_TURN
                    or exposure.round_number != event.round_number
                    or exposure.target_id != actor or exposure.anchor_actor_id != actor):
                raise ValueError('Tankard alcohol requires the actual matching owner, round and alcohol exposure')


def validate_enchanted_scenario(scenario):
    scene = scenario.battlefield
    owners = tuple((member.actor_id,member.enchanted_items) for member in scenario.party)
    owners += tuple((row.state.actor_id,getattr(row.definition.generated_components,'enchanted_items',EnchantedItems()))
        for row in scenario.npc_sources)
    if scene is not None:
        owners += tuple((None,getattr(row.npc,'enchanted_items',EnchantedItems())) for row in scene.daemon_rifts)
        if scene.faith_context is not None:
            owners += tuple((None,getattr(row.npc,'enchanted_items',EnchantedItems()))
                for offer in scene.faith_context.miracle_offers for row in offer.reinforcements)
    if scene is not None and scene.platter_of_peace is not None:
        from towr.domain.pc_platter_models import validate_platter_scene
        validate_platter_scene(scene.platter_of_peace,(*scenario.pc_activation_order,*scenario.npc_activation_order),scenario.max_rounds,
            bilocated_ids=tuple(row.caster_id for row in scene.bilocations),scene=scene)
    if any(source.silver_horn_uses for _,source in owners) and scenario.music_acoustics is None:
        raise ValueError('Silver Horn requires actual hearing facts')
    validate_enchanted_targets(owners,scenario.pc_activation_order,scenario.npc_sources)
    for actor, source in owners:
        validate_enchanted_scene_owner(source,actor,scene,scenario.max_rounds,arena_id=scenario.facts.zone_id)


def validate_enchanted_targets(owners, pc_ids, npc_sources):
    from towr.domain.resolution_models import TargetInjuryPolicy
    from towr.domain.turn_models import CombatSide
    sides = {actor:CombatSide.PLAYERS_AND_ALLIES for actor in pc_ids}
    sides.update((row.state.actor_id,row.state.side) for row in npc_sources)
    champions=set(pc_ids)|{row.state.actor_id for row in npc_sources
        if row.definition.injury_policy is TargetInjuryPolicy.CHAMPION}
    gauntlets={actor for actor,source in owners if source.gauntlet}
    for actor,source in owners:
        for declaration in (*source.gauntlet_challenges,*source.hail_arrows):
            if declaration.target_id not in sides or actor == declaration.target_id or actor in sides and sides[actor] is sides[declaration.target_id]:
                raise ValueError('enchanted attack or challenge requires an actual opposing target')
            if type(declaration) is GauntletChallenge and declaration.target_id not in champions:
                raise ValueError('Gauntlet challenge requires an actual Champion or PC')
        for use in source.silver_horn_uses:
            for recipient in use.recipients:
                if recipient.actor_id not in sides or actor in sides and sides[actor] is not sides[recipient.actor_id]:
                    raise ValueError('Silver Horn recipient requires an actual ally or the user')
                if recipient.enemy_id is not None and (recipient.enemy_id not in sides
                        or sides[recipient.actor_id] is sides[recipient.enemy_id]):
                    raise ValueError('Silver Horn advance requires an actual opposing target')
        for declaration in source.gauntlet_pickups:
            if declaration.owner_id not in gauntlets:
                raise ValueError('Gauntlet pickup requires an actual source item owner')


"""Source-complete ongoing Prayers, PG1.4 VII138/140–141/145/148–149.

The native owner admits the action and supplies its currently effective bank:
observance, lifetime and the Shield's current Short Range are not guessed here.
This component implements accepted ADR-0141 C33B for two printed +1 effects;
it neither activates arbitrary Prayers nor defines an effect language.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState

from towr.domain.faith_catalog import PrayerDuration,PrayerId,prayer_definition
from towr.domain.faith_models import FaithAccess
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.weapon_use_models import WeaponUse


_NUMERIC_PRAYERS=frozenset((PrayerId.WINTERS_BITE,PrayerId.SHIELD_OF_MYRMIDIA))
_SUPPORTED_PRAYERS=_NUMERIC_PRAYERS|frozenset((PrayerId.STAGS_LEAP,PrayerId.MARTYR,PrayerId.STAY_MORRS_HAND))
_AXES=frozenset((WeaponKind.AXE,WeaponKind.GREATAXE,WeaponKind.THROWING_AXE,
    WeaponKind.HEADSMANS_AXE))


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True,slots=True)
class PrayerInstance:
    instance_id:str
    actor_id:str
    battle_id:str
    prayer_id:PrayerId
    target_ids:tuple[str,...]
    activation_round:int
    activation_turn_id:str
    source:FaithAccess=field(kw_only=True)
    activation_action_id:str=field(kw_only=True)
    weapon_use:WeaponUse|None=field(default=None,kw_only=True)

    def __post_init__(self):
        for name in ('instance_id','actor_id','battle_id','activation_turn_id','activation_action_id'):
            _id(getattr(self,name),'Prayer '+name)
        if type(self.prayer_id) is not PrayerId:
            raise TypeError('Prayer instance requires its exact typed Prayer')
        if self.prayer_id not in _SUPPORTED_PRAYERS:
            raise ValueError('this ongoing Prayer owner is not connected to the chosen Prayer')
        if type(self.activation_round) is not int or self.activation_round<1:
            raise ValueError('Prayer activation requires its positive actual round')
        if type(self.target_ids) is not tuple or not self.target_ids:
            raise TypeError('Prayer targets require a nonempty exact tuple')
        for target in self.target_ids:_id(target,'Prayer target')
        if len(set(self.target_ids))!=len(self.target_ids):
            raise ValueError('a Prayer cannot name the same target twice')
        if type(self.source) is not FaithAccess:
            raise TypeError('Prayer requires its complete typed Faith entitlement source')
        if replace(self.source)!=self.source:
            raise ValueError('cached Faith entitlement differs from its acquisitions')
        if self.prayer_id not in self.source.prayers:
            raise ValueError('Prayer is not granted by the actual Faith acquisitions')
        if self.prayer_id is PrayerId.WINTERS_BITE:
            if type(self.weapon_use) is not WeaponUse:
                raise TypeError('Winter\u2019s Bite requires the actual held axe source')
            replace(self.weapon_use)
            if self.weapon_use.actor_id!=self.actor_id or self.weapon_use.kind not in _AXES:
                raise ValueError('Winter\u2019s Bite requires the praying actor\u2019s held axe')
            if self.target_ids!=(self.weapon_use.primary_item_id,):
                raise ValueError('Winter\u2019s Bite targets one actual physical axe unit')
        elif self.weapon_use is not None:
            raise ValueError('this Prayer does not bless a physical weapon')
        elif self.prayer_id in (PrayerId.SHIELD_OF_MYRMIDIA,PrayerId.STAGS_LEAP):
            if self.target_ids!=(self.actor_id,):
                raise ValueError('this Prayer targets its owner; an aura derives current allies from the battlefield')
        elif len(self.target_ids)!=1:
            raise ValueError('this Prayer chooses exactly one actual target')

    @property
    def duration(self)->PrayerDuration:
        return prayer_definition(self.prayer_id).duration


def _instances(instances):
    if type(instances) is not tuple or any(type(value) is not PrayerInstance for value in instances):
        raise TypeError('active Prayer bank requires an exact tuple of typed instances')
    ids=set();actions=set();battle=None;owners={};previous_round=0
    for value in instances:
        if replace(value)!=value:
            raise ValueError('cached Prayer instance differs from its complete source')
        if battle is not None and value.battle_id!=battle:
            raise ValueError('active Prayer bank cannot combine different battles')
        battle=value.battle_id
        if value.activation_round<previous_round:
            raise ValueError('Prayer bank must retain the actual activation order')
        previous_round=value.activation_round
        prior=owners.get(value.actor_id)
        if prior is not None and (prior.talents!=value.source.talents
                or prior.miracles_spent>value.source.miracles_spent):
            raise ValueError('one Prayer owner cannot change acquisitions or restore lifetime Miracle uses')
        owners[value.actor_id]=value.source
        action=(value.actor_id,value.battle_id,value.activation_action_id)
        if value.instance_id in ids or action in actions:
            raise ValueError('Prayer activation cannot recur under duplicated or aliased identities')
        ids.add(value.instance_id);actions.add(action)


def prayer_bonus(instances:tuple[PrayerInstance,...],target_id:str,prayer_id:PrayerId,*,
        battlefield:PcBattlefieldState|None=None,battle_id:str|None=None)->int:
    """Maximum identical printed bonus, retaining every independent source.

    Winter's Bite targets the physical unit ID; Shield targets an actor ID.
    Shield requires actual current positions/sides and battle identity. Its
    frozen activation records no fixed allied roster (accepted C34C).
    """
    _instances(instances)
    _id(target_id,'Prayer bonus target')
    if type(prayer_id) is not PrayerId:
        raise TypeError('Prayer bonus requires its exact typed Prayer')
    if prayer_id not in _NUMERIC_PRAYERS:
        raise ValueError('this Prayer has no printed numeric bonus in this owner')
    if prayer_id is PrayerId.SHIELD_OF_MYRMIDIA:
        _id(battle_id,'Prayer bonus battle')
        from towr.domain.pc_battlefield_models import PcBattlefieldState,battlefield_range
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        if type(battlefield) is not PcBattlefieldState:
            raise TypeError('Shield requires the actual battlefield, including explicit Close relations')
        _spatial(battlefield.spatial)
        if replace(battlefield)!=battlefield:raise ValueError('Shield battlefield differs from its canonical source')
        spatial=battlefield.spatial
        if any(value.battle_id!=battle_id for value in instances):
            raise ValueError('Shield bank belongs to a different actual battle')
        target=spatial.placement_for(target_id)
        shields=tuple(value for value in instances if value.prayer_id is prayer_id)
        if any(value.activation_round>spatial.round_number for value in instances):
            raise ValueError('Shield cannot precede its actual activation round')
        owners=tuple((value,spatial.placement_for(value.actor_id)) for value in shields)
        return int(any(owner.side_id==target.side_id and battlefield_range(battlefield,value.actor_id,target_id) in (
            RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT) for value,owner in owners))
    return int(any(value.prayer_id is prayer_id and target_id in value.target_ids for value in instances))


def _spatial(spatial):
    if type(spatial) is not SpatialBattleState or type(spatial.graph) is not ZoneGraph:
        raise TypeError('Shield requires its exact actual spatial battle state')
    if type(spatial.placements) is not tuple or any(type(row) is not SpatialEntityPlacement for row in spatial.placements):
        raise TypeError('Shield retains immutable typed current placements')
    if replace(spatial.graph)!=spatial.graph:raise ValueError('Shield graph differs from its actual source')
    for row in spatial.placements:replace(row)
    if replace(spatial)!=spatial:raise ValueError('Shield positions differ from their canonical source')


def stags_leap_speed(instances:tuple[PrayerInstance,...],battle_id:str,actor_id:str,
        unrestricted_speed,injury):
    """C34A: Prayer grants Fast; actual wound Slow remains a constraint.

    This takes the original speed before gear/other movement constraints;
    those owners still apply their independent restrictions afterwards.
    """
    from towr.domain.movement_models import MovementSpeed
    from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,WoundRestrictionEffect,WoundRestriction
    _instances(instances)
    _id(battle_id,'Prayer movement battle');_id(actor_id,'Prayer movement actor')
    if any(value.battle_id!=battle_id for value in instances):raise ValueError('movement Prayer belongs to another battle')
    if type(unrestricted_speed) is not MovementSpeed:raise TypeError('Prayer movement requires the exact source Speed')
    if type(injury) not in (CharacterInjuryState,ProfileInjuryState):
        raise TypeError('Prayer movement requires its actual typed injury source')
    replace(injury)
    if type(injury) is CharacterInjuryState and any(type(effect) is WoundRestrictionEffect
            and effect.restriction is WoundRestriction.SPEED_IS_SLOW for effect in injury.active_wound_effects):
        return MovementSpeed.SLOW
    active=any(value.prayer_id is PrayerId.STAGS_LEAP and value.actor_id==actor_id for value in instances)
    return MovementSpeed.FAST if active else unrestricted_speed


def prayers_after_battle_end(instances:tuple[PrayerInstance,...],battle_id:str)->tuple[PrayerInstance,...]:
    """These supported ongoing Prayers end with their original battle."""
    _instances(instances)
    _id(battle_id,'ended battle')
    return tuple(value for value in instances if value.battle_id!=battle_id
        or value.duration not in (PrayerDuration.END_OF_BATTLE,PrayerDuration.DEFAULT_IF_ONGOING))

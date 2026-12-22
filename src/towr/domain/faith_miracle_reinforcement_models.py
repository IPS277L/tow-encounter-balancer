"""Pure explicit Miracle arrivals, PG1.4 VII140–141 / accepted C55.

The enclosing native invocation owns one real lifetime payment and admission
of all arrivals. A transition has no backpointer to that future proof. It
grants no turn, action, move, Fate or inferred Portal-side permission.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.faith_creature_source_models import (
    CreatureSource, _id, initial_creature_snapshot, validate_creature_source,
)
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_undead_prayer_models import PortalSide,UndeadMind
from towr.domain.npc_roster_models import NpcParticipantSnapshot
from towr.domain.spatial_models import SpatialEntityPlacement
from towr.domain.turn_models import CombatSide
from towr.domain.undead_creature_models import UndeadForm

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState


class CreatureNature(str,Enum):
    CORPOREAL='corporeal'
    SPECTRAL='spectral'


class MiracleReinforcementDisposition(str,Enum):
    REMAIN='remain'
    LEAVE_AT_BATTLE_END='leave_at_battle_end'


@dataclass(frozen=True,slots=True)
class MiraclePortalSide:
    boundary_id: str
    side: PortalSide

    def __post_init__(self):
        _id(self.boundary_id,'Miracle arrival Portal boundary')
        if type(self.side) is not PortalSide:
            raise TypeError('Miracle arrival needs an exact physical PortalSide')


@dataclass(frozen=True,slots=True)
class MiracleArrival:
    zone_id: str
    close_actor_ids: tuple[str,...]
    portal_sides: tuple[MiraclePortalSide,...]

    def __post_init__(self):
        _id(self.zone_id,'Miracle arrival Zone')
        if type(self.close_actor_ids) is not tuple:
            raise TypeError('Miracle arrival Close facts retain exact immutable actor IDs')
        for actor in self.close_actor_ids:_id(actor,'Miracle arrival Close actor')
        if len(set(self.close_actor_ids))!=len(self.close_actor_ids):
            raise ValueError('Miracle arrival cannot repeat a Close actor')
        if type(self.portal_sides) is not tuple or any(type(row) is not MiraclePortalSide for row in self.portal_sides):
            raise TypeError('Miracle arrival retains its exact immutable Portal-side witnesses')
        for row in self.portal_sides:
            if not _same(row,replace(row)):raise ValueError('Miracle arrival changed its canonical Portal fact')
        if len({row.boundary_id for row in self.portal_sides})!=len(self.portal_sides):
            raise ValueError('Miracle arrival cannot duplicate or contradict a Portal side')


@dataclass(frozen=True,slots=True)
class MiracleReinforcementSpec:
    id: str
    npc: CreatureSource
    arrival: MiracleArrival
    disposition: MiracleReinforcementDisposition
    nature: CreatureNature=field(kw_only=True)
    conscious: bool|None=field(default=None,kw_only=True)
    undead: bool|None=field(default=None,kw_only=True)
    undead_mind: UndeadMind|None=field(default=None,kw_only=True)
    undead_form: UndeadForm|None=field(default=None,kw_only=True)
    shallya_merciful: bool|None=field(default=None,kw_only=True)
    beast_or_monster: bool|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _id(self.id,'Miracle reinforcement')
        validate_creature_source(self.npc)
        if type(self.arrival) is not MiracleArrival or not _same(self.arrival,replace(self.arrival)):
            raise TypeError('Miracle reinforcement needs its exact actual arrival facts')
        if type(self.disposition) is not MiracleReinforcementDisposition or type(self.nature) is not CreatureNature:
            raise TypeError('Miracle reinforcement requires explicit typed nature and disposition')
        for value in (self.conscious,self.undead,self.shallya_merciful,self.beast_or_monster):
            if value is not None and type(value) is not bool:
                raise TypeError('Miracle creature GM facts require exact bool or absence')
        from towr.domain.faith_creature_source_models import FullCreatureSource
        if (self.shallya_merciful is True and type(self.npc) is FullCreatureSource
                and self.npc.white_wolf_abilities is not None):
            raise ValueError('a canonical White Wolf cannot be a merciful Human attacker')
        if (self.beast_or_monster is False and type(self.npc) is FullCreatureSource
                and self.npc.white_wolf_abilities is not None):
            raise ValueError('the confirmed White Wolf card establishes a beast')
        known=self.npc.undead if type(self.npc) is FullCreatureSource else self.undead
        if type(self.npc) is FullCreatureSource and self.undead is not None and self.undead is not known:
            raise ValueError('Miracle cannot contradict its complete creature undeath source')
        bands = getattr(self.npc,'brute_wounds',None)
        if bands is not None and bands.undead_warlord:
            if self.undead is False or self.undead_mind is UndeadMind.MINDLESS:
                raise ValueError('Undead Warlord requires its actual sentient undeath')
            known = True
        if self.undead_mind is not None:
            if type(self.undead_mind) is not UndeadMind or known is not True:
                raise ValueError('Miracle undead mind requires an explicitly undead creature source')
        if self.undead_form is not None:
            if type(self.undead_form) is not UndeadForm or known is not True:
                raise ValueError('Miracle undead form requires an explicitly undead creature source')


@dataclass(frozen=True,slots=True)
class MiracleReinforcementArrival:
    spec: MiracleReinforcementSpec
    invocation_id: str
    battle_id: str
    summoner_id: str
    side: CombatSide
    battlefield: PcBattlefieldState
    round_number: int
    actor_id: str=field(init=False)
    initial_snapshot: NpcParticipantSnapshot=field(init=False)
    initial_placement: SpatialEntityPlacement=field(init=False)
    battlefield_after: PcBattlefieldState=field(init=False)
    first_turn_round: int=field(init=False)

    def __post_init__(self):
        if type(self.spec) is not MiracleReinforcementSpec or not _same(self.spec,replace(self.spec)):
            raise TypeError('Miracle arrival retains its exact complete immutable GM spec')
        for value,label in ((self.invocation_id,'Miracle invocation'),(self.battle_id,'Miracle battle'),
                (self.summoner_id,'Miracle summoner')):_id(value,label)
        if type(self.side) is not CombatSide:
            raise TypeError('Miracle reinforcement derives its actual summoner CombatSide')
        if type(self.round_number) is not int or self.round_number<1:
            raise TypeError('Miracle arrival needs its exact positive actual round')
        from towr.domain.pc_battlefield_models import PcBattlefieldState
        if type(self.battlefield) is not PcBattlefieldState or not _same(self.battlefield,replace(self.battlefield)):
            raise TypeError('Miracle arrival retains its actual complete preceding battlefield')
        if self.battlefield.spatial.round_number!=self.round_number:
            raise ValueError('Miracle arrival cannot replace its actual spatial round')
        owner=self.battlefield.spatial.placement_for(self.summoner_id)
        actor=self.invocation_id+':reinforcement:'+self.spec.id
        if actor in {row.entity_id for row in self.battlefield.spatial.placements}:
            raise ValueError('Miracle reinforcement cannot replace an existing physical actor')
        arrival=self.spec.arrival
        if not self.battlefield.spatial.graph.contains(arrival.zone_id):
            raise ValueError('Miracle arrival must belong to the actual scene graph')
        for target in arrival.close_actor_ids:
            placement=self.battlefield.spatial.placement_for(target)
            if target==actor or placement.zone_id!=arrival.zone_id:
                raise ValueError('Miracle Close fact needs an actual distinct body in the same Zone')
        snapshot=initial_creature_snapshot(self.spec.npc,actor,self.side)
        placement=SpatialEntityPlacement(actor,owner.side_id,arrival.zone_id)
        after=replace(self.battlefield,spatial=replace(self.battlefield.spatial,
            placements=(*self.battlefield.spatial.placements,placement)),
            close_pairs=(*self.battlefield.close_pairs,*((actor,target) for target in arrival.close_actor_ids)))
        from towr.domain.pc_battlefield_models import add_arriving_mount_aliases
        after = add_arriving_mount_aliases(after,actor,self.spec.npc)
        for name,value in (('actor_id',actor),('initial_snapshot',snapshot),('initial_placement',placement),
                ('battlefield_after',after),('first_turn_round',self.round_number+1)):
            object.__setattr__(self,name,value)

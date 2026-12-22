"""Actual reinforcement bodies from Miracles or Raise the Dead.

Pure arrival transitions never point back at their invoking proof. This bank
supplies their provenance after invocation; the native journal owns
source/once admission and every subsequent physical transition.
"""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival
from towr.domain.faith_prayer_test_models import _same
from towr.domain.npc_roster_models import NpcParticipantSnapshot
from towr.domain.spatial_models import SpatialEntityPlacement
from towr.domain.wound_expiry_models import _readmit_children

if TYPE_CHECKING:
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_reinforcement_end_models import PcReinforcementEndReceipt
    from towr.domain.pc_raise_dead_models import PcSkeletonExpiryProof, PcInitialSkeletonAppearance
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture
    from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof


@dataclass(frozen=True,slots=True)
class PcReinforcementSource:
    proof:PcMiracleProof|PcMagicEffectProof|PcInitialSkeletonAppearance|PcWhistleblowerArrivalProof
    index:int
    raised_history_index:int|None=None

    def __post_init__(self):
        from towr.domain.pc_miracle_models import PcMiracleProof
        from towr.domain.pc_raise_dead_models import raised_skeleton_arrival, PcInitialSkeletonAppearance
        from towr.domain.pc_daemon_rift_models import daemon_arrival_from_proof
        from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
        if type(self.proof) is PcWhistleblowerArrivalProof:
            if (type(self.raised_history_index) is not int or self.raised_history_index < 0
                    or type(self.index) is not int or not 0 <= self.index < len(self.proof.arrivals)):
                raise ValueError('Whistleblower arrival must retain its actual next-turn history and body')
            replace(self.proof)
            return
        daemon = daemon_arrival_from_proof(self.proof)
        if daemon is not None:
            replace(daemon)
            if (type(self.raised_history_index) is not int or self.raised_history_index < 0
                    or type(self.index) is not int or self.index != 0
                    or self.proof.task.target_id != daemon.summoner_id):
                raise ValueError('Daemon arrival must retain its actual Miscast task and history')
            return
        raised=raised_skeleton_arrival(self.proof)
        if raised is not None:
            replace(raised)
            if type(self.raised_history_index) is not int or self.raised_history_index<0:
                raise ValueError('raised reinforcement requires its actual birth history index')
            if (type(self.index) is not int or self.index!=0
                    or (type(self.proof) is PcInitialSkeletonAppearance) != (raised.remaining_days is not None)
                    or type(self.proof) is not PcInitialSkeletonAppearance and self.proof.task.target_id!=raised.corpse.corpse_id):
                raise ValueError('raised reinforcement must bind its actual corpse effect')
            return
        if type(self.proof) is not PcMiracleProof:
            raise TypeError('reinforcement retains its exact native Miracle invocation')
        if self.raised_history_index is not None:
            raise ValueError('Miracle reinforcement already retains its actual birth history')
        if type(self.index) is not int or not 0<=self.index<len(self.proof.reinforcements):
            raise ValueError('reinforcement requires its actual arrival position in that invocation')
        arrival=self.arrival
        if type(arrival) is not MiracleReinforcementArrival or not _same(arrival,replace(arrival)):
            raise TypeError('reinforcement retains its complete canonical physical arrival')
        if (arrival.invocation_id!=self.proof.id or arrival.battle_id!=self.proof.source.source.id
                or arrival.summoner_id!=self.proof.actor_id
                or arrival.round_number!=self.proof.source.round_state.round_number):
            raise ValueError('reinforcement cannot borrow another invocation, battle, summoner or round')

    @property
    def arrival(self):
        from towr.domain.pc_raise_dead_models import raised_skeleton_arrival
        from towr.domain.pc_daemon_rift_models import daemon_arrival_from_proof
        from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
        if type(self.proof) is PcWhistleblowerArrivalProof:
            return self.proof.arrivals[self.index]
        arrival = raised_skeleton_arrival(self.proof) or daemon_arrival_from_proof(self.proof)
        return arrival if arrival is not None else self.proof.reinforcements[self.index]
    @property
    def history_index(self):
        return len(self.proof.source.history) if self.raised_history_index is None else self.raised_history_index
    @property
    def undead_mind(self):
        arrival=self.arrival
        return arrival.spec.undead_mind if type(arrival) is MiracleReinforcementArrival else arrival.undead_mind
    @property
    def undead_form(self):
        arrival=self.arrival
        return arrival.spec.undead_form if type(arrival) is MiracleReinforcementArrival else arrival.undead_form
    @property
    def actor_id(self):return self.arrival.actor_id
    @property
    def summoner_id(self):return self.arrival.summoner_id
    @property
    def initial_snapshot(self):return self.arrival.initial_snapshot
    @property
    def initial_placement(self):return self.arrival.initial_placement
    @property
    def first_turn_round(self):return self.arrival.first_turn_round
    @property
    def battle_id(self):return self.arrival.battle_id
    @property
    def npc(self):
        return self.arrival.spec.npc if type(self.arrival) is MiracleReinforcementArrival else self.arrival.npc
    @property
    def definition(self):return self.initial_snapshot.definition
    @property
    def profile(self):return self.npc
    @property
    def abilities(self):
        from towr.domain.faith_creature_source_models import FullCreatureSource
        return self.npc.white_wolf_abilities if type(self.npc) is FullCreatureSource else None


@dataclass(frozen=True,slots=True)
class PcReinforcementState:
    source:PcReinforcementSource
    snapshot:NpcParticipantSnapshot
    placement:SpatialEntityPlacement
    battle_end:PcReinforcementEndReceipt|None=None
    spell_expiry:PcSkeletonExpiryProof|None=None
    daemon_departure:PcDaemonDeparture|None=None

    def __post_init__(self):
        if type(self.source) is not PcReinforcementSource or not _same(self.source,replace(self.source)):
            raise TypeError('reinforcement retains its exact complete arrival source')
        if type(self.snapshot) is not NpcParticipantSnapshot or not _same(self.snapshot,replace(self.snapshot)):
            raise TypeError('reinforcement retains its exact independent current NPC body')
        _readmit_children(self.snapshot)
        original=self.source.initial_snapshot
        if (not _same(self.snapshot.definition,original.definition)
                or self.snapshot.state.actor_id!=self.source.actor_id
                or self.snapshot.state.definition_id!=original.state.definition_id
                or self.snapshot.state.side is not original.state.side):
            raise ValueError('reinforcement cannot change its actual definition, identity or side')
        if type(self.placement) is not SpatialEntityPlacement or not _same(self.placement,replace(self.placement)):
            raise TypeError('reinforcement retains its actual typed physical placement')
        if (self.placement.entity_id!=self.source.actor_id
                or self.placement.side_id!=self.source.initial_placement.side_id
                or not self.source.arrival.battlefield.spatial.graph.contains(self.placement.zone_id)):
            raise ValueError('reinforcement cannot replace its body/side or leave the scene graph')
        if self.battle_end is not None:
            from towr.domain.pc_reinforcement_end_models import PcReinforcementEndReceipt
            if (type(self.battle_end) is not PcReinforcementEndReceipt
                    or not _same(self.battle_end,replace(self.battle_end))
                    or self.battle_end.actor_id!=self.source.actor_id):
                raise ValueError('reinforcement help ends through its actual source-bound battle ending')
        if self.spell_expiry is not None:
            from towr.domain.pc_raise_dead_models import PcSkeletonExpiryProof,RaisedSkeletonArrival
            if (type(self.source.arrival) is not RaisedSkeletonArrival
                    or type(self.spell_expiry) is not PcSkeletonExpiryProof
                    or self.source.actor_id not in self.spell_expiry.skeleton_ids):
                raise ValueError('only a raised body can have its actual spell expiry receipt')

        if self.daemon_departure is not None:
            from towr.domain.pc_daemon_rift_models import PcDaemonArrival, PcDaemonDeparture
            if (type(self.source.arrival) is not PcDaemonArrival or type(self.daemon_departure) is not PcDaemonDeparture
                    or self.daemon_departure.actor_id != self.source.actor_id
                    or self.daemon_departure.manifestation_id != self.source.arrival.result.daemon_manifestation.resolution_id):
                raise ValueError('Daemon departure must retain its actual manifested body')

    @property
    def departed(self):
        return (self.daemon_departure is not None or self.spell_expiry is not None
            or self.battle_end is not None and self.battle_end.departed)


def pc_reinforcement_bank(state)->tuple[PcReinforcementState,...]:
    rows=getattr(state,'reinforcements',())
    if type(rows) is not tuple or any(type(row) is not PcReinforcementState for row in rows):
        raise TypeError('reinforcements retain their exact immutable body bank')
    if not rows:return ()
    occupied={*state.source.pc_activation_order,*state.source.npc_activation_order}
    occupied.update(row.snapshot.state.actor_id for row in getattr(state,'companions',()))
    occupied.update(row.source.actor_id for row in getattr(state,'summons',()))
    from towr.domain.pc_actor_models import _readmit_actor_reinforcement
    for row in rows:
        _readmit_actor_reinforcement(row)
        if row.source.actor_id in occupied:
            raise ValueError('reinforcement identity aliases another original or arrived physical actor')
        occupied.add(row.source.actor_id)
        if row.source.battle_id!=state.source.id:
            raise ValueError('reinforcement belongs to another actual encounter')
    return rows


def pc_reinforcement(state,actor:str)->PcReinforcementState|None:
    if type(actor) is not str or not actor.strip():
        raise TypeError('reinforcement query needs its exact actor identifier')
    return next((row for row in pc_reinforcement_bank(state) if row.source.actor_id==actor),None)


def reinforcement_arrivals_for_proof(proof):
    """The actual physical reinforcement births carried by one native proof."""
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
    from towr.domain.pc_raise_dead_models import raised_skeleton_arrival
    from towr.domain.pc_daemon_rift_models import daemon_arrival_from_proof
    if type(proof) is PcMiracleProof:
        return proof.reinforcements
    if type(proof) is PcWhistleblowerArrivalProof:
        return proof.arrivals
    arrival = raised_skeleton_arrival(proof) or daemon_arrival_from_proof(proof)
    return () if arrival is None else (arrival,)


def apply_pc_reinforcements(before,proof,updates):
    sources=tuple(PcReinforcementSource(proof,index)
        for index in range(len(proof.reinforcements)))
    register_pc_reinforcement(before,sources,updates)


def register_pc_reinforcement(before,sources,updates):
    if not sources:return
    bank=list(updates.get('reinforcements',getattr(before,'reinforcements',())))
    for source in sources:
        arrival=source.arrival
        bank.append(PcReinforcementState(source,arrival.initial_snapshot,arrival.initial_placement))
    updates['reinforcements']=tuple(bank)
    updates['battlefield']=sources[-1].arrival.battlefield_after
    from towr.domain.pc_npc_shield_models import initial_npc_shield_for_source
    from towr.domain.pc_npc_champion_models import initial_npc_champion_for_source
    from towr.domain.pc_mount_models import initial_npc_mount_for_source
    from towr.domain.pc_mount_companion_owner import initial_npc_mount_companion_for_source
    from towr.domain.pc_magic_actor_models import initial_npc_magic_for_source
    shields=list(updates.get('npc_shields',before.npc_shields))
    champions=list(updates.get('npc_champions',before.npc_champions))
    mounts=list(updates.get('mounts',before.mounts))
    companions=list(updates.get('companions',before.companions))
    magicians=list(updates.get('npc_magic',before.npc_magic))
    from towr.domain.pc_oath_models import initial_npc_oath_for_source
    oaths=list(updates.get('oaths',before.oaths))
    from towr.domain.pc_weighted_net_models import initial_npc_weighted_nets_for_source
    nets=list(updates.get('weighted_nets',before.weighted_nets))
    for source in sources:
        arrival=source.arrival
        nets.extend(initial_npc_weighted_nets_for_source(arrival.initial_snapshot))
        shield=initial_npc_shield_for_source(arrival.initial_snapshot,creature_source=source.npc)
        if shield is not None:shields.append(shield)
        champion=initial_npc_champion_for_source(arrival.initial_snapshot,before.source.day_id)
        if champion is not None:champions.append(champion)
        from towr.domain.pc_mount_models import CarpetMount
        mount=initial_npc_mount_for_source(arrival.initial_snapshot,creature_source=source.npc)
        if mount is not None:
            mounts.append(mount)
            if mount.mount is not CarpetMount.FLYING_CARPET:
                companions.append(initial_npc_mount_companion_for_source(arrival.initial_snapshot,mount))
        magician=initial_npc_magic_for_source(arrival.initial_snapshot,creature_source=source.npc)
        if magician is not None:magicians.append(magician)
        oath=initial_npc_oath_for_source(arrival.initial_snapshot,before.source.id,before.source.party[0].fate.session_id)
        if oath is not None:oaths.append(oath)
    updates['npc_shields']=tuple(shields)
    updates['npc_champions']=tuple(champions)
    updates['mounts']=tuple(mounts)
    updates['companions']=tuple(companions)
    updates['npc_magic']=tuple(magicians)
    updates['oaths']=tuple(oaths)
    updates['weighted_nets']=tuple(nets)
    from towr.domain.pc_familiar_models import arriving_npc_familiar
    familiars=list(updates.get('familiars',before.familiars))
    for source in sources:
        arrival=source.arrival
        component=arriving_npc_familiar(arrival.initial_snapshot,updates['battlefield'])
        if component is not None:
            if any(row.owner_id==component.owner_id or row.facts.id==component.facts.id for row in familiars):
                raise ValueError('arriving Familiar cannot duplicate another actual owner or component')
            familiars.append(component)
    updates['familiars']=tuple(familiars)


def refresh_pc_reinforcement_positions(values):
    rows=values.get('reinforcements',())
    if not rows:return
    field=values['battlefield']
    values['reinforcements']=tuple(row if row.departed else replace(row,
        placement=field.spatial.placement_for(row.source.actor_id)) for row in rows)


def validate_pc_reinforcements(state):
    rows=pc_reinforcement_bank(state)
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_raise_dead_models import raised_skeleton_arrival,PcSkeletonExpiryProof
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture, daemon_arrival_from_proof
    from towr.domain.pc_reinforcement_end_models import PcReinforcementBattleEndProof,PcReinforcementEndReceipt
    endings=tuple(proof for proof in state.history if type(proof) is PcReinforcementBattleEndProof)
    if len(endings)>1:raise ValueError('reinforcement help ends only once in the actual battle')
    from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
    expected=tuple((proof,index,position) for position,proof in enumerate(state.history)
        for index in range(len(proof.reinforcements) if type(proof) is PcMiracleProof
            else len(proof.arrivals) if type(proof) is PcWhistleblowerArrivalProof
            else int(raised_skeleton_arrival(proof) is not None or daemon_arrival_from_proof(proof) is not None)))
    if len(rows)!=len(expected):
        raise ValueError('each reinforcement body must bind one actual historical arrival')
    for row,(proof,index,position) in zip(rows,expected,strict=True):
        # Native construction/cold admission never inherits query-only reuse.
        if not _same(row,replace(row)):
            raise ValueError('reinforcement changed its canonical actual source or physical body')
        if row.source.index!=index or row.source.history_index!=position or not _same(row.source.proof,proof):
            raise ValueError('reinforcement changed its actual source or arrival ordering')
        receipt=None if not endings or row.source.actor_id not in endings[0].actor_ids else PcReinforcementEndReceipt(
            endings[0],row.source.actor_id)
        if not _same(row.battle_end,receipt):
            raise ValueError('reinforcement ending lost its actual historical terminal receipt')
        expiries=tuple(proof for proof in state.history if type(proof) is PcSkeletonExpiryProof
            and row.source.actor_id in proof.skeleton_ids)
        if len(expiries)>1 or not _same(row.spell_expiry,expiries[0] if expiries else None):
            raise ValueError('a raised body must retain its one actual spell expiry receipt')
        departures = tuple(proof for proof in state.history if type(proof) is PcDaemonDeparture
            and proof.actor_id == row.source.actor_id)
        if len(departures) > 1 or not _same(row.daemon_departure, departures[0] if departures else None):
            raise ValueError('Daemon departure must match its actual historical receipt')
        if not row.departed and row.placement!=state.battlefield.spatial.placement_for(row.source.actor_id):
            raise ValueError('reinforcement placement differs from its actual physical history')

"""PG75 Familiar protection retained independently of physical Armour/Prayer."""
from __future__ import annotations

from dataclasses import dataclass,replace

from towr.domain.attack_models import ResilienceProfile
from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_models import FamiliarAccess,familiar_resilience_bonus
from towr.domain.pc_familiar_models import PcFamiliarState,pc_familiar


@dataclass(frozen=True,slots=True)
class PcFamiliarResilienceWitness:
    """The actual complete Familiar at a physical protection transition."""
    familiar:PcFamiliarState

    def __post_init__(self):
        if type(self.familiar) is not PcFamiliarState or not _same(self.familiar,replace(self.familiar)):
            raise TypeError('Familiar protection retains its exact complete actual component')

    @property
    def actor_id(self):return self.familiar.owner_id

    def apply(self,base:ResilienceProfile)->ResilienceProfile:
        if type(base) is not ResilienceProfile or not _same(base,replace(base)):
            raise TypeError('Familiar protection requires its exact present Resilience')
        replace(self)
        bonus=familiar_resilience_bonus(self.familiar.access,self.familiar.facts)
        return (replace(base,bonus=base.bonus+bonus,non_armour_bonus=base.non_armour_bonus+bonus,
            armoured=base.is_armoured) if bonus else base)


def pc_familiar_resilience_witness(state,actor)->PcFamiliarResilienceWitness|None:
    familiar=pc_familiar(state,actor)
    return None if familiar is None else PcFamiliarResilienceWitness(familiar)


def pc_familiar_resilience(state,actor,base)->ResilienceProfile:
    witness=pc_familiar_resilience_witness(state,actor)
    return base if witness is None else witness.apply(base)


def initial_familiar_resilience_snapshots(source,snapshots,familiars):
    """Source-only initial composition, after the initial ongoing-spell layer.

    Rebuild the expected input from the descriptor rather than treating an
    already enhanced stored number as a new physical base.
    """
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    if type(snapshots) is not tuple or any(type(row) is not NpcParticipantSnapshot for row in snapshots):
        raise TypeError('initial Familiar protection retains exact NPC snapshots')
    if type(familiars) is not tuple or any(type(row) is not PcFamiliarState for row in familiars):
        raise TypeError('initial Familiar protection retains the complete component bank')
    if len({row.owner_id for row in familiars})!=len(familiars):
        raise ValueError('initial Familiar protection cannot repeat an owner')
    by_actor={row.owner_id:PcFamiliarResilienceWitness(row) for row in familiars}
    affected=tuple(row for row in snapshots if row.state.actor_id in by_actor)
    if not affected:return snapshots
    from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
    from towr.domain.pc_ongoing_spell_models import initial_ongoing_npc_snapshots
    original={row.state.actor_id:row for row in initial_ongoing_npc_snapshots(
        source,initial_pc_npc_weapon_inventories(source))}
    result=[]
    for row in snapshots:
        witness=by_actor.get(row.state.actor_id)
        if witness is not None:
            component=row.definition.generated_components
            if (component is None or not _same(witness.familiar.source,component.familiar)
                    or not _same(witness.familiar.access,FamiliarAccess(component.talents))):
                raise ValueError('initial Familiar protection differs from its actual NPC component')
            current=witness.familiar;declared=component.familiar
            names=('facts','readable_grimoire_confirmed','grimoire_transfer_reachable_confirmed',
                'speech_confirmed','focus_confirmed','sensory_facts')
            if any(not _same(getattr(current,name),getattr(declared,name)) for name in names):
                raise ValueError('initial Familiar protection cannot substitute later runtime facts for its initial source')
            if row.state.actor_id not in original or not _same(row,original[row.state.actor_id]):
                raise ValueError('initial Familiar protection requires its unmodified actual initial snapshot')
            row=replace(row,state=replace(row.state,current_resilience=witness.apply(row.state.current_resilience)))
        result.append(row)
    return tuple(result)


def refresh_pc_familiar_resilience(before,updates):
    """Recompose stored NPC protection after the canonical component update.

    PC protection is queried directly. NPC originals and real C55 arrivals
    retain their own storage banks, including defeated/departed source bodies.
    Recomposition also preserves this source through equipment/spell changes.
    """
    familiars=updates.get('familiars',getattr(before,'familiars',()))
    if not familiars:return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    owners={row.owner_id for row in familiars if row.owner_id not in before.source.pc_activation_order}
    if not owners:return
    view=MorrPhysicalView(before,updates)
    for name in ('enemies','reinforcements'):
        rows=getattr(view,name,())
        changed=[]
        for row in rows:
            snapshot=row if name=='enemies' else row.snapshot
            actor=snapshot.state.actor_id
            if actor in owners:
                resilience=npc_current_resilience(view,actor)
                if not _same(snapshot.state.current_resilience,resilience):
                    snapshot=replace(snapshot,state=replace(snapshot.state,current_resilience=resilience))
                    row=snapshot if name=='enemies' else replace(row,snapshot=snapshot)
            changed.append(row)
        if not _same(rows,tuple(changed)):updates[name]=tuple(changed)

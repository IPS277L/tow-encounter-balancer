"""Caller-owned, named opposing focus for a confirmed Miner encounter grudge."""
from dataclasses import dataclass,replace

from towr.domain.npc_support_models import npc_support_source
from towr.domain.turn_models import CombatSide


MINER_DEFINITION_ID='pc-book-npc:dwarf_miner_pickaxe'
GRUDGES_TO_SETTLE_RULE_ID='RULE-PROFILE-PEOPLES-004:grudges-to-settle'


@dataclass(frozen=True,slots=True)
class PcNpcGrudgePolicy:
    actor_id: str
    focus_actor_id: str

    def __post_init__(self):
        for value in (self.actor_id,self.focus_actor_id):
            if type(value) is not str or not value.strip():
                raise TypeError('NPC grudge actor and focus IDs must be exact nonempty strings')
        if self.actor_id==self.focus_actor_id:
            raise ValueError('NPC cannot select itself as its PC grudge focus')


def npc_has_grudges(definition):
    if definition.support is None and definition.id != MINER_DEFINITION_ID:return False
    support=npc_support_source(definition)
    return support is not None and support.grudges_to_settle


def validate_pc_npc_grudge_policies(source) -> None:
    if type(source.npc_grudge_policies) is not tuple:
        raise TypeError('NPC grudge policies require a canonical tuple')
    actors=[]
    for policy in source.npc_grudge_policies:
        if type(policy) is not PcNpcGrudgePolicy:
            raise TypeError('NPC grudge policy must be its exact typed pair')
        replace(policy)
        actor=source.npc(policy.actor_id)
        if not npc_has_grudges(actor.definition):
            raise ValueError('NPC grudge requires its confirmed Dwarf Miner ability')
        focus_side=(CombatSide.PLAYERS_AND_ALLIES if policy.focus_actor_id in source.pc_activation_order
            else source.npc(policy.focus_actor_id).state.side)
        if actor.state.side is focus_side:
            raise ValueError('NPC grudge focus must belong to the opposing side')
        actors.append(policy.actor_id)
    if len(set(actors))!=len(actors):
        raise ValueError('each Miner requires at most one named grudge focus')

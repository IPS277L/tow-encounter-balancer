"""Explicit C33/C38 scene facts, without deriving consciousness from Conditions.

Actor membership belongs to the scene owner. Terminal anatomy is a declared
GM outcome for a possible actual Wound, never an injury already inflicted.
"""
from dataclasses import dataclass,replace

from towr.domain.faith_terminal_wound_models import MorrTerminalWoundFacts


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True,slots=True)
class FaithConsciousnessFact:
    id:str
    actor_id:str
    conscious:bool

    def __post_init__(self):
        _id(self.id,'consciousness fact')
        _id(self.actor_id,'consciousness actor')
        if type(self.conscious) is not bool:
            raise TypeError('current consciousness requires an explicit exact boolean')


@dataclass(frozen=True,slots=True)
class FaithSceneContext:
    gm_confirmation_id:str
    consciousness:tuple[FaithConsciousnessFact,...]
    terminal_wounds:tuple[MorrTerminalWoundFacts,...]

    def __post_init__(self):
        _id(self.gm_confirmation_id,'Faith scene GM confirmation')
        if type(self.consciousness) is not tuple or type(self.terminal_wounds) is not tuple:
            raise TypeError('Faith scene facts require exact immutable tuples')
        ids=set();actors=set();outcomes=set()
        for fact in self.consciousness:
            if type(fact) is not FaithConsciousnessFact or replace(fact)!=fact:
                raise TypeError('Faith consciousness retains its exact canonical typed fact')
            if fact.id in ids or fact.actor_id in actors:
                raise ValueError('Faith consciousness cannot repeat an identity or actor')
            ids.add(fact.id);actors.add(fact.actor_id)
        for fact in self.terminal_wounds:
            if type(fact) is not MorrTerminalWoundFacts or replace(fact)!=fact:
                raise TypeError('terminal anatomy retains its exact canonical typed GM outcome')
            key=(fact.target_id,fact.entry_id)
            if fact.id in ids or key in outcomes:
                raise ValueError('Faith scene facts cannot alias identities or repeat a target Wound outcome')
            ids.add(fact.id);outcomes.add(key)

    def validate_actors(self,actor_ids:tuple[str,...])->None:
        """Bind every declared fact to the complete actual participant roster."""
        if replace(self)!=self:
            raise ValueError('Faith scene facts differ from their canonical source')
        if type(actor_ids) is not tuple:
            raise TypeError('Faith scene admission requires an exact participant tuple')
        for actor in actor_ids:_id(actor,'actual participant')
        if len(set(actor_ids))!=len(actor_ids):
            raise ValueError('actual participant identifiers cannot repeat')
        actual=set(actor_ids)
        if (any(fact.actor_id not in actual for fact in self.consciousness)
                or any(fact.target_id not in actual for fact in self.terminal_wounds)):
            raise ValueError('Faith scene fact references an actor outside the actual participants')

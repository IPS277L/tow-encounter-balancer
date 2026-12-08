"""Source-bound free strikes, separate from ordinary action observations.

The finite producers are Bash Attack, Interceptor and Stand and Shoot.
Bash requires a real ordinary Brawn action, Interceptor has its own round
limit, and Stand and Shoot consumes the actor's Aim from its previous turn.
The native replay owner, not these totals, proves and deduplicates each grant.
"""
from dataclasses import dataclass, replace

from towr.domain.talent_actor_models import npc_definition_acquired_talents
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import has_talent


@dataclass(frozen=True, slots=True)
class PcImmediateAttackCount:
    actor_id: str
    count: int

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('immediate Attack count requires its exact actor identifier')
        if type(self.count) is not int:
            raise TypeError('immediate Attack count requires an exact integer')
        if self.count < 0:
            raise ValueError('immediate Attack count cannot be negative')


def immediate_attack_count_actors(scenario) -> tuple[str, ...]:
    """Actual free-strike owners in complete PC then NPC source order."""
    def owner(talents):return any(has_talent(talents,id) for id in (
        TalentId.BASH_ATTACK,TalentId.INTERCEPTOR,TalentId.STAND_AND_SHOOT))
    return (tuple(member.actor_id for member in scenario.party
        if owner(member.talents))
        + tuple(enemy.state.actor_id for enemy in scenario.enemies
        if owner(npc_definition_acquired_talents(enemy.definition))))


def validate_immediate_attack_counts(counts, scenario, *, started_rounds: int, actions: int) -> None:
    """Validate observations without reserving or incrementing an action.

    Zero observations remain mandatory for every actual owner. The action
    bound refers to each Bash's distinct ordinary Brawn source, not payment
    for its free Melee strike. Full timeline/source ownership stays in replay.
    """
    for name, value in (('started rounds', started_rounds), ('actions', actions)):
        if type(value) is not int:
            raise TypeError('immediate Attack ' + name + ' requires an exact integer')
        if value < 0:
            raise ValueError('immediate Attack ' + name + ' cannot be negative')
    actors = immediate_attack_count_actors(scenario)
    if not actors:
        if counts is not None:
            raise ValueError('immediate Attack counts require an actual implemented permission owner')
        return
    if type(counts) is not tuple or any(type(row) is not PcImmediateAttackCount for row in counts):
        raise TypeError('immediate Attack counts require exact immutable typed rows')
    for row in counts:
        replace(row)
    if tuple(row.actor_id for row in counts) != actors:
        raise ValueError('immediate Attack counts require every owner in PC then NPC source order, including zeros')
    talents={member.actor_id:member.talents for member in scenario.party}
    talents.update((enemy.state.actor_id,npc_definition_acquired_talents(enemy.definition)) for enemy in scenario.enemies)
    minimum_bash=0
    for row in counts:
        bash=has_talent(talents[row.actor_id],TalentId.BASH_ATTACK)
        interceptor=has_talent(talents[row.actor_id],TalentId.INTERCEPTOR)
        stand_and_shoot=has_talent(talents[row.actor_id],TalentId.STAND_AND_SHOOT)
        if row.count>started_rounds*(int(bash)+int(interceptor)+int(stand_and_shoot)):
            raise ValueError('immediate Attack count exceeds its actual finite once-per-round permissions')
        minimum_bash+=max(0,row.count-(int(interceptor)+int(stand_and_shoot))*started_rounds)
    if minimum_bash > actions:
        raise ValueError('each Bash Attack requires a distinct actual ordinary Brawn action')

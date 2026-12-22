"""Source-bound free strikes, separate from ordinary action observations.

The finite producers are Bash Attack, Interceptor, Stand and Shoot, and
Monstrosity or multi-target Brute attacks.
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
    from towr.domain.pc_mount_models import MONSTROSITY_MOUNTS
    from towr.domain.pc_monstrosity_attack_models import monstrosity_extra_attack_budget
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_waaagh_models import furious_charge_source
    return (tuple(member.actor_id for member in scenario.party
        if owner(member.talents) or member.mount in MONSTROSITY_MOUNTS or furious_charge_source(member))
        + tuple(enemy.state.actor_id for enemy in scenario.enemies
        if owner(npc_definition_acquired_talents(enemy.definition))
            or (support:=npc_support_source(enemy.definition)) is not None and (support.detachment or support.supporting_action)
            or furious_charge_source(enemy.definition)
            or monstrosity_extra_attack_budget(enemy.definition,1,2)>0
            or getattr(enemy.definition.generated_components,'mount',None) in MONSTROSITY_MOUNTS))


def series_target_capacity(scenario, actions):
    """Original bodies plus finite scenario-authorized additions to the fight."""
    from towr.domain.pc_mount_models import initial_pc_mounts
    count = len(scenario.party) + len(scenario.npc_sources) + len(initial_pc_mounts(scenario))
    scene = scenario.battlefield
    if scene is None:
        return count
    count += len(scene.necromancy_corpses) + 2*len(scene.spectral_steeds)
    count += sum(len(call.reinforcements) for call in scene.whistleblower_calls)
    if scene.daemon_rifts or scene.faith_context is not None:
        from towr.simulation.pc_mounted_action_statistics import reinforcement_action_capacity
        count += reinforcement_action_capacity(scenario) + actions
    return count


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
    from towr.domain.pc_monstrosity_attack_models import monstrosity_extra_attack_budget,mounted_monstrosity_extra_attack_budget
    definitions = {enemy.state.actor_id:enemy.definition for enemy in scenario.enemies}
    mounts = {member.actor_id:member.mount for member in scenario.party}
    mounts.update((enemy.state.actor_id,getattr(enemy.definition.generated_components,'mount',None)) for enemy in scenario.enemies)
    from towr.domain.pc_waaagh_models import furious_charge_source
    owners={member.actor_id:member for member in scenario.party}
    owners.update(definitions)
    opponents = series_target_capacity(scenario,actions)
    minimum_bash=0
    for row in counts:
        bash=has_talent(talents[row.actor_id],TalentId.BASH_ATTACK)
        interceptor=has_talent(talents[row.actor_id],TalentId.INTERCEPTOR)
        stand_and_shoot=has_talent(talents[row.actor_id],TalentId.STAND_AND_SHOOT)
        series_actions = min(actions,2*started_rounds)
        series = (monstrosity_extra_attack_budget(definitions.get(row.actor_id),series_actions,opponents)
            + mounted_monstrosity_extra_attack_budget(mounts[row.actor_id],series_actions,opponents))
        from towr.domain.npc_support_models import npc_support_source
        support = npc_support_source(definitions[row.actor_id]) if row.actor_id in definitions else None
        # Each actual entry is finite; one mover can newly engage distinct
        # troopers in a turn, including off-turn movement. Replay proves each.
        reactions = actions*opponents if support is not None and (support.detachment or support.supporting_action) else 0
        if furious_charge_source(owners[row.actor_id]):
            reactions+=started_rounds
        if row.count>series+reactions+started_rounds*(int(bash)+int(interceptor)+int(stand_and_shoot)):
            raise ValueError('immediate Attack count exceeds its actual finite once-per-round permissions')
        minimum_bash+=max(0,row.count-series-reactions-(int(interceptor)+int(stand_and_shoot))*started_rounds)
    if minimum_bash > actions:
        raise ValueError('each Bash Attack requires a distinct actual ordinary Brawn action')

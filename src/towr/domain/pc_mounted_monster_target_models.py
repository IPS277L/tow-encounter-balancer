"""Declared direct attack on the actual Monstrosity underneath a rider (PG1.4 V124)."""
from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class MountedMonsterTarget:
    actor_id: str
    rider_id: str
    round_number: int
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.actor_id,self.rider_id,self.gm_confirmation_id)) or self.actor_id == self.rider_id:
            raise ValueError('mounted target needs actual distinct attacker, rider and GM confirmation')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('mounted target needs a positive actual round')


def validate_mounted_monster_targets(choices, players, enemies, mounted, rounds):
    if type(choices) is not tuple or any(type(row) is not MountedMonsterTarget for row in choices):
        raise TypeError('mounted targets require an immutable declared source')
    if len({(row.actor_id,row.round_number) for row in choices}) != len(choices):
        raise ValueError('one mounted target declaration per actor and round')
    for row in choices:
        replace(row)
        if (row.round_number > rounds or row.rider_id not in mounted
                or not (row.actor_id in players and row.rider_id in enemies
                    or row.actor_id in enemies and row.rider_id in players)):
            raise ValueError('mounted target needs a guaranteed opposing Monstrosity rider')


def declared_mounted_monster_rider(state,actor):
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    row=next((row for row in state.source.mounted_monster_targets if row.actor_id==actor
        and row.round_number==state.round_state.round_number),None)
    if row is None:return None
    return row.rider_id if pc_attached_monstrosity(state,row.rider_id+':mount') is not None else None


def declared_mounted_monster_target(state, actor, default_target):
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    from towr.domain.pc_companion_models import mount_companion_actor_id
    row = next((row for row in state.source.mounted_monster_targets if row.actor_id==actor
        and row.round_number==state.round_state.round_number and row.rider_id==default_target),None)
    if row is None:return default_target
    target = mount_companion_actor_id(row.rider_id)
    return target if pc_attached_monstrosity(state,target) is not None else default_target

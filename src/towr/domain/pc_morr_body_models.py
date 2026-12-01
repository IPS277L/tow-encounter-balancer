"""Canonical proposed actor data for the common Morr mortality owner.

This read-only view never constructs a provisional native battle frame.
The journal supplies admitted before evidence and the actual projected tuples.
"""
from dataclasses import dataclass,replace


@dataclass(frozen=True,slots=True)
class MorrPhysicalView:
    previous:object
    changes:dict

    def participant(self,actor):return next(row for row in self.party if row.actor_id==actor)
    def enemy(self,actor):return next(row for row in self.enemies if row.state.actor_id==actor)
    def __getattr__(self,name):
        return self.changes[name] if name in self.changes else getattr(self.previous,name)


def morr_character_body(state,actor):
    from towr.domain.pc_actor_models import pc_actor_character_body
    return pc_actor_character_body(state,actor)


def morr_strength(state,actor):
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_potion_models import pc_effective_definition
        return pc_effective_definition(state,actor).strength
    source=state.enemy(actor).definition.generated_components
    if source is None:raise ValueError('Morr Character anatomy needs its actual supplied Strength')
    return source.strength


def morr_independent_burden(state,body):
    if body.actor_id in state.source.pc_activation_order:
        from towr.domain.pc_inventory_conditions import pc_inventory_independent_burden
        return pc_inventory_independent_burden(state,body)
    from towr.domain.pc_npc_champion_models import npc_champion_expiry_independent_conditions
    from towr.domain.condition_models import Condition
    return frozenset(value for value in npc_champion_expiry_independent_conditions(state,body.actor_id)
        if value is Condition.BURDENED)


def put_morr_body(before,updates,actor,*,injury,terminal_body=()):
    """Replace only this actual actor, preserving prior changes to other bodies."""
    view=MorrPhysicalView(before,updates)
    if actor in before.source.pc_activation_order:
        updates['party']=tuple(replace(row,injury=injury,terminal_body=terminal_body)
            if row.actor_id==actor else row for row in view.party)
    else:
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_updates
        if is_npc_champion(view,actor):
            updates.update(npc_champion_updates(view,actor,injury=injury,terminal_body=terminal_body))
        else:
            updates['enemies']=tuple(replace(row,state=replace(row.state,injury=injury))
                if row.state.actor_id==actor else row for row in view.enemies)

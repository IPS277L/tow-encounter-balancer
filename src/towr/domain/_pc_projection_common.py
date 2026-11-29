"""Shared exact-source equality and inventory reconciliation for PC projections."""

from towr.domain.pc_melee_result_models import validate_pc_melee_source_types


def _same(actual, expected, message):
    if actual != expected:
        raise ValueError(message)
    validate_pc_melee_source_types(actual,expected)


def _inventory_conditions(state,updates):
    from towr.domain.pc_inventory_conditions import reconcile_pc_inventory_burden,reconcile_npc_inventory_burden
    if 'party' in updates:
        updates['party']=tuple(reconcile_pc_inventory_burden(state,member) for member in updates['party'])
    if 'enemies' in updates:
        updates['enemies']=tuple(reconcile_npc_inventory_burden(state,enemy,
            weighted_nets=updates.get('weighted_nets')) for enemy in updates['enemies'])
    return updates

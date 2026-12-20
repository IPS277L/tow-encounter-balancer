"""Upper bounds for second-body actions in aggregated results."""

from towr.domain.bilocation_impact_models import BILOCATION_RULE_ID


def _initial_bilocators(scenario):
    return {row.instance.caster_id for row in scenario.ongoing_spells
        if row.instance.preflight.definition.rule_id == BILOCATION_RULE_ID and row.instance.execution.follow_ups}


def bilocation_channel_budget(scenario, actor, started_rounds, *, trials):
    scene = scenario.battlefield
    if scene is None or not any(row.caster_id == actor for row in scene.bilocations):
        return 0
    if actor in _initial_bilocators(scenario):
        return started_rounds
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.pc_magic_source_models import PcSpellId, wizard_knows_spell
    if not wizard_knows_spell(source_actor_wizard(scenario,actor),PcSpellId.BILOCATION):
        return 0
    # The first casting spends the wizard’s normal action. A second body
    # can start an own channel phase only on a later round.
    return max(0, min(started_rounds - trials, trials * (scenario.max_rounds - 1)))


def bilocation_channels_in_budget(scenario, magic_counts, started_rounds, *, trials):
    allies = {row.state.actor_id for row in scenario.npc_allies}
    initial = _initial_bilocators(scenario) - allies
    return len(initial)*started_rounds + sum(min(bilocation_channel_budget(scenario,row.actor_id,started_rounds,trials=trials),
        row.spell_casts*(scenario.max_rounds-1))
        for row in magic_counts or () if row.actor_id not in allies and row.actor_id not in initial)

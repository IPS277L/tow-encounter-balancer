"""Resolve declared post-battle effects without extending the combat clock."""
from towr.domain.pc_aftermath_models import PcAftermathRoll, build_pc_aftermath, pc_aftermath_targets
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.test_resolution import resolve_test


def resolve_pc_aftermath(state, outcome, rng, decisions):
    def roll(view, actor, test):
        if actor in view.source.pc_activation_order:
            result, decline, glorious, _ = resolve_pc_test(
                view, actor, Skill.WILLPOWER, test, rng, decisions, allow_honour=False)
            return PcAftermathRoll(test, result, decline, glorious)
        return PcAftermathRoll(test, resolve_test(test, rng, decisions=decisions))

    return tuple(build_pc_aftermath(state, fact, actor, resolve_roll=roll)
        for fact, actor in pc_aftermath_targets(state, outcome))

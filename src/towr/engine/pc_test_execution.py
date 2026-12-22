"""Combat decisions and the shared Test/Fate entry points for engine phases."""
from towr.domain.condition_models import StaggerChoice
from towr.rules.pc_test_resolution import decline_pc_fate, resolve_pc_test
from towr.rules.test_resolution import RerollAllFailures

__all__ = ("PcCombatDecisions", "decline_pc_fate", "resolve_pc_test")


class PcCombatDecisions(RerollAllFailures):

    def choose_repeated_stagger(self, *, request, allowed_choices):
        if StaggerChoice.SUFFER_WOUND not in allowed_choices:
            raise ValueError('selected Wound strategy is unavailable')
        return StaggerChoice.SUFFER_WOUND

    def choose_wound_negation(self, *, request, table_roll, options):
        if options:
            raise ValueError('additional Wound negation is outside this PC scenario')
        return None

    def choose_monstrosity_impact(self, **kwargs):
        raise ValueError('Monstrosities are outside this PC scenario')

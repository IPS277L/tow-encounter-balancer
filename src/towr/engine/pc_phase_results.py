"""Control data returned by phases; final result construction stays in the runner."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from towr.domain.pc_melee_result_models import PcMeleeOutcome

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeUnsupported
    from towr.domain.pc_npc_wound_models import PcNpcBrokenTurnUnsupported, PcNpcBrokenWaveTurnUnsupported
    from towr.domain.pc_short_opening_models import PcRangedCloseUnsupported
    from towr.domain.pc_magic_models import PcMagicUnsupported


@dataclass(frozen=True, slots=True)
class PcEncounterStop:
    """A selected outcome, never a journal, admitted result or permission."""
    outcome: PcMeleeOutcome
    unsupported: (
        PcMeleeUnsupported | PcNpcBrokenTurnUnsupported | PcNpcBrokenWaveTurnUnsupported
        | PcRangedCloseUnsupported | PcMagicUnsupported | None
    ) = None

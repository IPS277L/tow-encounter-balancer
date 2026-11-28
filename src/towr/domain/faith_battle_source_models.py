"""Explicit current Faith facts, PG1.4 III75/VII138–139, ADR-0141 C33A.

Acquisitions determine deity and entitlement. This initial source records
neither a Prayer policy nor a divine intervention: native owners still have
to enforce current Strictures and execute any accepted Miracle scope.
"""
from dataclasses import dataclass,replace

from towr.domain.faith_models import FaithAccess,faith_access
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import (
    AcquiredTalent,TalentOwnerFacts,has_talent,validate_acquired_talents,
)


@dataclass(frozen=True,slots=True)
class FaithBattleSource:
    gm_confirmation_id:str
    strictures_observed:bool
    miracles_spent:int

    def __post_init__(self):
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise TypeError('current Faith facts require an exact nonempty GM confirmation identifier')
        if type(self.strictures_observed) is not bool:
            raise TypeError('current Strictures observance requires an exact bool')
        if type(self.miracles_spent) is not int or self.miracles_spent<0:
            raise TypeError('initial Miracle expenditure requires an exact nonnegative lifetime count')


def validate_faith_battle_source(talents:tuple[AcquiredTalent,...],source:FaithBattleSource|None,*,
        owner_facts:TalentOwnerFacts,caster_capable:bool=False)->FaithAccess|None:
    """Bind present GM facts to the complete actual acquisition source.

    Unobserved Strictures suspend benefits, not ownership or acquired resource
    history. Returned access therefore retains the full entitlement; the
    effect owner must also check ``source.strictures_observed``.
    """
    if type(owner_facts) is not TalentOwnerFacts:
        raise TypeError('Faith source requires the actual typed initial owner facts')
    if type(caster_capable) is not bool:
        raise TypeError('actual spellcasting capability requires an exact bool')
    replace(owner_facts)
    facts=replace(owner_facts,can_cast_spells=owner_facts.can_cast_spells or caster_capable)
    validate_acquired_talents(talents,facts)
    if not has_talent(talents,TalentId.FAITH):
        if source is not None:
            raise ValueError('current Faith facts require an actual acquired Faith Talent')
        return None
    if type(source) is not FaithBattleSource:
        raise TypeError('acquired Faith requires its explicit current FaithBattleSource')
    replace(source)
    return faith_access(talents,source.miracles_spent)

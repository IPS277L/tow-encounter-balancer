"""Ranald's real falling Hazard reduction, PG1.4 VII146, accepted C4."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.faith_observance_models import FaithObservanceLedger


@dataclass(frozen=True,slots=True)
class RanaldFallReduction:
    observance:FaithObservanceLedger
    base_rating:int
    rating:int=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_observance_models import FaithObservanceLedger
        from towr.domain.faith_favour_models import ranald_falling_hazard
        from towr.domain.talent_models import DeityId
        if type(self.observance) is not FaithObservanceLedger or replace(self.observance)!=self.observance:
            raise TypeError('Ranald fall reduction retains its complete current observance')
        if not self.observance.benefits_active or self.observance.source.access.deity is not DeityId.RANALD:
            raise ValueError('fall reduction requires current active Ranald Favour')
        if type(self.base_rating) is not int or self.base_rating<0:
            raise TypeError('fall reduction retains its actual nonnegative GM or preceding reduction rating')
        object.__setattr__(self,'rating',ranald_falling_hazard(self.observance.effective_favour_source,self.base_rating))

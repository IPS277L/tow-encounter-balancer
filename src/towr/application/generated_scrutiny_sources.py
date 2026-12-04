"""Permitted Intense Scrutiny acquisitions and concrete truthful GM sources."""
from dataclasses import dataclass, fields, replace

from towr.domain.scrutiny_models import ScrutinySource, validate_scrutiny_source
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts


@dataclass(frozen=True, slots=True)
class GeneratedScrutinySource:
    talents: tuple[AcquiredTalent, ...]
    scrutiny: ScrutinySource
    talent_facts: TalentOwnerFacts | None = None

    def __post_init__(self):
        if (type(self.talents) is not tuple or len(self.talents) != 1
                or type(self.talents[0]) is not AcquiredTalent
                or self.talents[0].id is not TalentId.INTENSE_SCRUTINY):
            raise TypeError('allowed Scrutinise retains its exact Intense Scrutiny acquisition')
        replace(self.talents[0])
        if type(self.scrutiny) is not ScrutinySource:
            raise TypeError('allowed Scrutinise requires its concrete complete opportunity source')
        if self.talent_facts is not None:
            if type(self.talent_facts) is not TalentOwnerFacts:
                raise TypeError('allowed Scrutinise retains exact acquisition facts')
            replace(self.talent_facts)
            for name in ('weapon_skill', 'ballistic_skill', 'strength', 'toughness',
                    'initiative', 'agility', 'reason', 'fellowship'):
                if getattr(self.talent_facts, name) is not None:
                    raise ValueError('allowed Scrutinise is provenance, not a prebuilt characteristic source')
        validate_scrutiny_source(self.talents, self.talent_facts, self.scrutiny)


def matches_scrutiny_source(npc, source):
    if type(source) is not GeneratedScrutinySource:
        raise TypeError('Scrutinise membership retains its exact permitted bundle')
    replace(source)
    if npc.scrutiny != source.scrutiny:
        return False
    if tuple(row for row in npc.talents if row.id is TalentId.INTENSE_SCRUTINY) != source.talents:
        return False
    if source.talent_facts is None:
        return True
    from towr.application.generated_faith_sources import origin_rider_choices
    if npc.rider_kind not in origin_rider_choices(source.talent_facts.origin, (npc.rider_kind,)):
        return False
    actual = npc.talent_facts or TalentOwnerFacts()
    for row in fields(TalentOwnerFacts):
        wanted, value = getattr(source.talent_facts, row.name), getattr(actual, row.name)
        if row.name in ('lores', 'equipment'):
            if any(item not in value for item in wanted):
                return False
        elif type(wanted) is bool:
            if wanted and not value:
                return False
        elif wanted is not None and wanted != value:
            return False
    return True

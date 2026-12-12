"""Permitted exceptional perception and truthful GM opportunities."""
from dataclasses import dataclass, fields, replace

from towr.domain.perception_models import PerceptionSource, validate_perception_source
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts


@dataclass(frozen=True, slots=True)
class GeneratedPerceptionSource:
    talents: tuple[AcquiredTalent, ...]
    perception: PerceptionSource
    talent_facts: TalentOwnerFacts | None = None

    def __post_init__(self):
        if (type(self.talents) is not tuple or not self.talents
                or any(type(row) is not AcquiredTalent or row.id not in (
                    TalentId.KEEN_EYED,TalentId.EXCEPTIONAL_HEARING) for row in self.talents)
                or len({row.id for row in self.talents}) != len(self.talents)):
            raise TypeError('allowed perception requires distinct actual sensory talents')
        for talent in self.talents:
            replace(talent)
        if type(self.perception) is not PerceptionSource:
            raise TypeError('allowed perception requires its concrete complete opportunity source')
        if self.talent_facts is not None:
            if type(self.talent_facts) is not TalentOwnerFacts:
                raise TypeError('allowed perception retains exact acquisition facts')
            replace(self.talent_facts)
            if any(getattr(self.talent_facts, name) is not None for name in (
                    'weapon_skill', 'ballistic_skill', 'strength', 'toughness',
                    'initiative', 'agility', 'reason', 'fellowship')):
                raise ValueError('allowed perception is provenance, not a prebuilt characteristic source')
        validate_perception_source(self.talents, self.talent_facts, self.perception)


def matches_perception_source(npc, source):
    if type(source) is not GeneratedPerceptionSource:
        raise TypeError('perception membership retains its exact permitted bundle')
    replace(source)
    supplied_ids = {entry.id for entry in source.talents}
    if (npc.perception != source.perception
            or tuple(row for row in npc.talents if row.id in supplied_ids) != source.talents):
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

"""Explicit permitted Faith acquisitions and current GM facts, PG75/138–149.

This is an entitlement bundle, not a preset NPC or a combat policy. Sampling
retains the real Origin, acquisition phase/funding, deity and devotional trial
facts; it never manufactures a Human Origin or grants NPC Fate.
"""
from dataclasses import dataclass, fields, replace

from towr.domain.faith_battle_source_models import FaithBattleSource, validate_faith_battle_source
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts
from towr.domain.pc_mount_models import RiderKind


@dataclass(frozen=True, slots=True)
class GeneratedFaithSource:
    talents: tuple[AcquiredTalent, ...]
    talent_facts: TalentOwnerFacts
    faith: FaithBattleSource

    def __post_init__(self):
        if (type(self.talents) is not tuple or len(self.talents) != 1
                or type(self.talents[0]) is not AcquiredTalent or self.talents[0].id is not TalentId.FAITH):
            raise TypeError('allowed Faith requires exactly its complete actual Faith acquisition bundle')
        if type(self.talent_facts) is not TalentOwnerFacts or type(self.faith) is not FaithBattleSource:
            raise TypeError('allowed Faith retains exact acquisition facts and current GM Faith source')
        replace(self.talents[0])
        replace(self.talent_facts)
        replace(self.faith)
        validate_faith_battle_source(self.talents, self.faith, owner_facts=self.talent_facts)


def matches_faith_source(npc, source: GeneratedFaithSource) -> bool:
    if type(source) is not GeneratedFaithSource or replace(source) != source:
        raise TypeError('Faith membership requires its canonical complete allowed source')
    if npc.faith != source.faith:
        return False
    if tuple(talent for talent in npc.talents if talent.id is TalentId.FAITH) != source.talents:
        return False
    if npc.rider_kind not in faith_rider_choices(source, (npc.rider_kind,)):
        return False
    actual = npc.talent_facts or TalentOwnerFacts()
    for row in fields(TalentOwnerFacts):
        wanted, got = getattr(source.talent_facts, row.name), getattr(actual, row.name)
        if row.name in ('lores', 'equipment'):
            if any(value not in got for value in wanted):
                return False
        elif type(wanted) is bool:
            if wanted and not got:
                return False
        elif wanted is not None and wanted != got:
            return False
    return True


def faith_rider_choices(source: GeneratedFaithSource | None, choices):
    """A known Realm/Origin cannot silently become another rider ancestry."""
    if source is None or source.talent_facts.origin is None:
        return choices
    origin = source.talent_facts.origin
    wanted = (RiderKind.HUMAN if origin in (TalentOrigin.HUMAN, TalentOrigin.EMPIRE_HUMAN,
        TalentOrigin.BRETONNIAN_HUMAN) else RiderKind.ELF if origin in (
        TalentOrigin.HIGH_ELF, TalentOrigin.WOOD_ELF) else RiderKind.OTHER)
    return tuple(choice for choice in choices if choice is None or choice is wanted)

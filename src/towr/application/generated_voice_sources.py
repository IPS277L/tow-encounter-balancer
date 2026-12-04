"""Complete permitted Golden Voice acquisition and scene sources."""
from dataclasses import dataclass, fields, replace

from towr.domain.golden_voice_models import GoldenVoiceSource, validate_golden_voice_source
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts
from towr.domain.talent_catalog import TalentId


@dataclass(frozen=True, slots=True)
class GeneratedVoiceSource:
    talents: tuple[AcquiredTalent, ...]
    voice: GoldenVoiceSource
    talent_facts: TalentOwnerFacts | None = None

    def __post_init__(self):
        if type(self.voice) is not GoldenVoiceSource:
            raise TypeError('allowed voice retains its exact complete actual voice source')
        if (type(self.talents) is not tuple or len(self.talents) != 1
                or type(self.talents[0]) is not AcquiredTalent
                or self.talents[0].id is not TalentId.GOLDEN_VOICE):
            raise TypeError('allowed voice retains its complete Golden Voice acquisition')
        replace(self.talents[0])
        if self.talent_facts is not None:
            if type(self.talent_facts) is not TalentOwnerFacts:
                raise TypeError('allowed voice retains exact acquisition and Lore facts')
            replace(self.talent_facts)
            for row in fields(TalentOwnerFacts):
                if row.name in ('weapon_skill', 'ballistic_skill', 'strength', 'toughness',
                        'initiative', 'agility', 'reason', 'fellowship') and getattr(self.talent_facts, row.name) is not None:
                    raise ValueError('allowed voice declares provenance rather than prebuilt Characteristics')
        validate_golden_voice_source(self.talents, self.talent_facts, self.voice)


def matches_voice_source(npc, source):
    if type(source) is not GeneratedVoiceSource:
        raise TypeError('voice membership retains its exact permitted bundle')
    replace(source)
    from towr.application.generated_faith_sources import origin_rider_choices
    if source.talent_facts is not None and npc.rider_kind not in origin_rider_choices(
            source.talent_facts.origin,(npc.rider_kind,)):
        return False
    if npc.voice != source.voice:
        return False
    if tuple(row for row in npc.talents if row.id is TalentId.GOLDEN_VOICE) != source.talents:
        return False
    if source.talent_facts is None:
        return True
    actual = npc.talent_facts or TalentOwnerFacts()
    for row in fields(TalentOwnerFacts):
        required, value = getattr(source.talent_facts, row.name), getattr(actual, row.name)
        if row.name in ('lores', 'equipment'):
            if any(item not in value for item in required):
                return False
        elif type(required) is bool:
            if required and not value:
                return False
        elif required is not None and required != value:
            return False
    return True

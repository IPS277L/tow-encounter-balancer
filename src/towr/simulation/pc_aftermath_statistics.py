"""One compact observation per declared opportunity, outside combat scoring."""
from dataclasses import dataclass, fields, replace

from towr.domain.corruption_models import CorruptionStage


@dataclass(frozen=True, slots=True)
class PcAftermathCount:
    opportunity_id: str
    treated_wounds: int = 0
    healed_wounds: int = 0
    accelerated_uses: int = 0
    corruption_checks: int = 0
    corruption_failures: int = 0
    newly_vulnerable: int = 0

    def __post_init__(self):
        if type(self.opportunity_id) is not str or not self.opportunity_id.strip():
            raise ValueError('aftermath observations require an opportunity ID')
        if any(type(getattr(self, row.name)) is not int or getattr(self, row.name) < 0
                for row in fields(self)[1:]):
            raise ValueError('aftermath observations require nonnegative integer counts')
        if self.accelerated_uses > self.healed_wounds:
            raise ValueError('each Accelerated Recovery use heals one Wound')
        if not self.newly_vulnerable <= self.corruption_failures <= self.corruption_checks:
            raise ValueError('aftermath corruption observations contradict their actual checks')


def aftermath_sources(scenario):
    return () if scenario.battlefield is None else scenario.battlefield.aftermath


def observe_aftermath(result):
    sources = aftermath_sources(result.source)
    if not sources:
        return None
    by_id = {}
    for row in result.aftermath:
        by_id.setdefault(row.opportunity.id, []).append(row)
    return tuple(_count_aftermath(source.id, by_id.get(source.id, ())) for source in sources)


def _count_aftermath(identifier, results):
    return PcAftermathCount(identifier,
        treated_wounds=sum(len(row.treatment.treated_wound_sequences) for row in results if row.treatment is not None),
        healed_wounds=sum(len(row.healing.healed_wound_sequences) for row in results if row.healing is not None),
        accelerated_uses=sum(row.accelerated for row in results),
        corruption_checks=sum(row.corruption_stage is not None for row in results),
        corruption_failures=sum(row.corruption_condition is not None for row in results),
        newly_vulnerable=sum(row.corruption_stage is CorruptionStage.VULNERABLE
            and row.opportunity.chaos.previous_stage is CorruptionStage.UNAFFECTED for row in results))


def validate_aftermath_counts(scenario, counts, trials):
    sources = aftermath_sources(scenario)
    if not sources:
        if counts is not None:
            raise ValueError('aftermath counts require a declared scene opportunity')
        return
    if type(counts) is not tuple or any(type(row) is not PcAftermathCount for row in counts):
        raise TypeError('aftermath counts must retain their exact ordered rows')
    if tuple(row.opportunity_id for row in counts) != tuple(row.id for row in sources):
        raise ValueError('aftermath counts changed declared opportunity identities')
    for source, row in zip(sources, counts, strict=True):
        replace(row)
        if ((trials == 0 and any(getattr(row, field.name) for field in fields(row)[1:]))
                or (source.chaos is None and source.raise_dead_failure_condition is None
                    and source.vitae_failure_condition is None and row.corruption_checks)
                or (source.chaos is not None and source.chaos.automatic_failure
                    and row.corruption_failures != row.corruption_checks)
                or (source.chaos is not None and source.chaos.previous_stage is not CorruptionStage.UNAFFECTED
                    and row.newly_vulnerable)
                or (not source.catch_your_breath and (row.healed_wounds or row.treated_wounds))
                or (not source.treatment_supplies and row.treated_wounds)
                or (source.accelerate_wound is None and row.accelerated_uses)
                or (source.target_id is not None and max(row.accelerated_uses, row.corruption_checks) > trials)):
            raise ValueError('aftermath counts exceed the source opportunities')


def sum_aftermath_counts(result):
    sources = aftermath_sources(result.source_request.scenario)
    if not sources:
        return None
    return tuple(PcAftermathCount(source.id, **{row.name:
        sum(getattr(trial.aftermath_counts[index], row.name) for trial in result.records)
        for row in fields(PcAftermathCount)[1:]}) for index, source in enumerate(sources))

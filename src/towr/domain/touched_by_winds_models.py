"""Common acquisition and Study Lore rules for Touched by the Winds."""
from dataclasses import dataclass, replace

from towr.domain.exacting_test_models import ExactingTestContribution, ExactingTestProgress
from towr.domain.talent_catalog import TalentId, talent_definition
from towr.domain.talent_models import AcquiredTalent, TalentFunding, TalentLoreFact
from towr.domain.test_models import DiceModifier, TestRequest

TOUCHED_BY_WINDS_RULE_ID = 'RULE-TALENT-002:touched-by-the-winds'


def touched_magic_lore(talents: tuple[AcquiredTalent, ...]) -> str | None:
    return next((row.acquisitions[0].choice.lore_id for row in talents
        if row.id is TalentId.TOUCHED_BY_THE_WINDS), None)


def generated_touched_talent(lore_id: str) -> AcquiredTalent:
    from towr.domain.talent_models import MagicLoreChoice, TalentAcquisition, TalentAcquisitionPhase
    return AcquiredTalent(TalentId.TOUCHED_BY_THE_WINDS,
        (TalentAcquisition(TalentAcquisitionPhase.ADVANCEMENT, TalentFunding.XP, MagicLoreChoice(lore_id)),))


def wizard_acquisition_cost(acquisition, *, touched_before_purchase: bool) -> int:
    """The acquisition owner supplies chronology, including free creation."""
    from towr.domain.talent_models import TalentAcquisition
    if type(acquisition) is not TalentAcquisition or type(touched_before_purchase) is not bool:
        raise TypeError('Wizard cost requires the actual acquisition and its chronology')
    replace(acquisition)
    if acquisition.funding is TalentFunding.FREE:
        return 0
    return talent_definition(TalentId.WIZARD).xp_cost - int(touched_before_purchase)


def magic_lore_study_test(test: TestRequest, talents: tuple[AcquiredTalent, ...],
        lores: tuple[TalentLoreFact, ...], lore_id: str, *, drained: bool) -> tuple[TestRequest, int]:
    """Prepare a real Study Lore Test from its known Lores and selected lesson."""
    from towr.domain.pc_magic_source_models import MAGIC_LORE_IDS
    if lore_id not in MAGIC_LORE_IDS or any(row.id == lore_id for row in lores):
        raise ValueError('Study Lore requires a new actual Magic Lore')
    selected = touched_magic_lore(talents)
    if selected is None and not any(row.id is TalentId.WIZARD for row in talents):
        raise ValueError('learning Magic Lore requires Wizard or Touched by the Winds')
    if type(drained) is not bool or any(row.rule_id == TOUCHED_BY_WINDS_RULE_ID for row in test.dice_modifiers):
        raise ValueError('Study Lore requires its original Test and exact Drained state')
    if drained:
        from towr.domain.test_models import TestQuality
        test = replace(test, dice_modifiers=tuple(row for row in test.dice_modifiers if row.amount < 0),
            quality_modifiers=tuple(row for row in test.quality_modifiers if row.quality is not TestQuality.GLORIOUS))
    elif selected == lore_id:
        test = replace(test, dice_modifiers=(*test.dice_modifiers, DiceModifier(TOUCHED_BY_WINDS_RULE_ID, 2)))
    return test, 4 * (1 + sum(row.magic for row in lores))


@dataclass(frozen=True, slots=True)
class MagicLoreStudy:
    actor_id: str
    lore_id: str
    tutor_id: str
    practice_place_id: str
    progress: ExactingTestProgress

    def __post_init__(self):
        from towr.domain.pc_magic_source_models import MAGIC_LORE_IDS
        if self.lore_id not in MAGIC_LORE_IDS or any(type(value) is not str or not value.strip()
                for value in (self.actor_id, self.tutor_id, self.practice_place_id)):
            raise ValueError('Study Lore requires a learner, actual Lore, tutor and safe or secret practice place')
        if type(self.progress) is not ExactingTestProgress:
            raise TypeError('Study Lore requires the actual Exacting progress')
        if any(type(row) is not ExactingTestContribution or row.contributor_id != self.actor_id
                for row in self.progress.contributions):
            raise ValueError('Study Lore progress belongs to a different learner or Test')


def study_magic_lore(study: MagicLoreStudy, test: TestRequest, talents: tuple[AcquiredTalent, ...],
        lores: tuple[TalentLoreFact, ...], rng, *, drained: bool, decisions=None):
    """One actual Endeavour contribution; the caller owns its campaign clock."""
    from towr.domain.exacting_test_models import ExactingTestContributionRequest
    from towr.rules.exacting_test_resolution import resolve_exacting_test_contribution
    if type(study) is not MagicLoreStudy:
        raise TypeError('Study Lore requires its actual Endeavour source')
    prepared, difficulty = magic_lore_study_test(test, talents, lores, study.lore_id, drained=drained)
    if study.progress.required_successes != difficulty:
        raise ValueError('Study Lore progress must match the actual known Magic Lores')
    request = ExactingTestContributionRequest(prepared.id + ':study-lore', study.progress, study.actor_id, prepared)
    result = resolve_exacting_test_contribution(request, rng, decisions=decisions)
    learned = (*lores, TalentLoreFact(study.lore_id, True)) if result.progress.completed else lores
    return replace(study, progress=result.progress), result, learned

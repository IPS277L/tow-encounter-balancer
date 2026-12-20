"""Declared opportunities after a completed battle, with auditable per-actor results."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.accelerated_recovery_models import (
    AcceleratedRecoveryChoice, AcceleratedRecoveryDowntime, AcceleratedRecoveryState,
    refresh_accelerated_recovery,
)
from towr.domain.condition_models import Condition, ConditionApplicationRequest, ConditionApplicationResult
from towr.domain.corruption_models import (
    CorruptionStage, DailyChaosExposure, EXPOSURE_TO_CHAOS_RULE_ID, prepare_chaos_exposure_test,
)
from towr.domain.faith_miracle_patient_models import MiraclePatientSource
from towr.domain.fate_models import FateGloriousSpendResult, FateSessionState
from towr.domain.injury_models import (
    CharacterInjuryState, HealingRequirement, ProfileInjuryState, WoundEffectDuration,
)
from towr.domain.recover_models import (
    EndBattleTreatmentContext, EndBattleWoundTreatmentRequest, EndBattleWoundTreatmentResult,
    RecoverWoundConditionSourceSnapshot,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier, Skill, TestRequest, TestResult
from towr.domain.wound_healing_models import (
    CatchYourBreathHealingRequest, CatchYourBreathHealingResult, EndEncounterHealingOpportunity,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from towr.domain.pc_melee_result_models import PcFateDecline


@dataclass(frozen=True, slots=True)
class PcAftermathOpportunity:
    id: str
    gm_confirmation_id: str
    target_id: str | None = None
    target_source: MiraclePatientSource | None = None
    catch_your_breath: bool = False
    treatment_supplies: bool = False
    accelerate_wound: int | str | None = None
    recovery_state: AcceleratedRecoveryState | None = None
    downtime: AcceleratedRecoveryDowntime | None = None
    chaos: DailyChaosExposure | None = None
    raise_dead_failure_condition: Condition | None = field(default=None, kw_only=True)
    vitae_failure_condition: Condition | None = field(default=None, kw_only=True)
    wyrdstone_failure_condition: Condition | None = field(default=None, kw_only=True)

    @property
    def patient_source(self) -> MiraclePatientSource | None:
        return self.target_source

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.id, self.gm_confirmation_id)):
            raise ValueError('aftermath requires its actual source and GM confirmation')
        if (self.target_id is None) == (self.target_source is None):
            raise ValueError('aftermath requires one exact target or declared arrival source')
        if self.target_id is not None and (type(self.target_id) is not str or not self.target_id.strip()):
            raise ValueError('aftermath requires its actual target ID')
        if self.target_source is not None:
            if type(self.target_source) is not MiraclePatientSource or self.target_source.owner_id is None:
                raise ValueError('aftermath arrival source requires its actual owner')
            replace(self.target_source)
        if any(type(value) is not bool for value in (self.catch_your_breath, self.treatment_supplies)):
            raise TypeError('aftermath requires exact respite and supplies facts')
        necromancy = tuple(condition for condition in (self.raise_dead_failure_condition, self.vitae_failure_condition, self.wyrdstone_failure_condition)
            if condition is not None)
        if not (self.catch_your_breath or self.chaos or self.downtime or necromancy):
            raise ValueError('aftermath must declare a respite, end of day or Downtime')
        conditions = necromancy if self.chaos is None else (*necromancy, self.chaos.failure_condition)
        if (self.raise_dead_failure_condition is not None or self.vitae_failure_condition is not None) and self.target_id is None:
            raise ValueError('Necromancy requires its named original caster')
        if necromancy and (any(type(condition) is not Condition for condition in conditions) or len(set(conditions)) != 1):
            raise ValueError('Actual corruption sources require one common GM failure condition')
        if not self.catch_your_breath and (self.treatment_supplies or self.accelerate_wound is not None):
            raise ValueError('treatment and accelerated healing require an actual respite')
        if self.accelerate_wound is not None and not (
                type(self.accelerate_wound) is str and self.accelerate_wound == 'first_eligible'
                or type(self.accelerate_wound) is int and self.accelerate_wound > 0):
            raise ValueError('accelerated healing selects a Wound sequence or first_eligible')
        for value, cls in ((self.recovery_state, AcceleratedRecoveryState),
                (self.downtime, AcceleratedRecoveryDowntime), (self.chaos, DailyChaosExposure)):
            if value is not None:
                if type(value) is not cls:
                    raise TypeError('aftermath requires exact source models')
                replace(value)
        if any(value is not None and value.actor_id != self.target_id
                for value in (self.recovery_state, self.downtime)):
            raise ValueError('recovery state and Downtime belong to the same named target')


def validate_aftermath_opportunities(rows: tuple[PcAftermathOpportunity, ...]) -> None:
    if type(rows) is not tuple or any(type(row) is not PcAftermathOpportunity for row in rows):
        raise TypeError('aftermath retains its immutable GM opportunities')
    for row in rows:
        replace(row)
    if len({row.id for row in rows}) != len(rows):
        raise ValueError('aftermath source IDs must be unique')
    if len({(row.target_id, row.target_source) for row in rows}) != len(rows):
        raise ValueError('declare one aftermath opportunity per target')


def validate_aftermath_actors(spec, actors, profiles, definitions, talents_by_actor):
    if spec is None or not spec.aftermath:
        return
    from towr.domain.faith_miracle_patient_models import MiraclePatientKind
    from towr.domain.pc_distraction_models import distract_skill_profile
    offers = () if spec.faith_context is None else spec.faith_context.miracle_offers
    for row in spec.aftermath:
        from towr.domain.corruption_models import ChaosExposureDegree
        exposure = next((source for source in spec.raise_dead_corruption if source.caster_id == row.target_id), None)
        if row.raise_dead_failure_condition is not None and exposure is None:
            raise ValueError('end-of-day Raise the Dead Corruption needs the declared caster exposure')
        vitae_degrees = () if row.vitae_failure_condition is None else tuple(
            vial.corruption_degree for vial in spec.blood_vials if vial.caster_id == row.target_id
            and vial.corruption_degree is not None)
        if row.vitae_failure_condition is not None and not vitae_degrees:
            raise ValueError('end-of-day Invigorating Vitae Corruption needs a declared vial exposure')
        needs_roll = (row.wyrdstone_failure_condition is not None
            or row.chaos is not None and not row.chaos.automatic_failure
            or row.raise_dead_failure_condition is not None and exposure.degree is not ChaosExposureDegree.SOUL_SEARING
            or any(degree is not ChaosExposureDegree.SOUL_SEARING for degree in vitae_degrees))
        if row.target_source is not None:
            source = row.target_source
            source.validate_actors(actors)
            source.validate_offers(offers)
            if needs_roll and source.kind is MiraclePatientKind.MIRACLE_REINFORCEMENT:
                offer = next(offer for offer in offers if offer.id == source.offer_id)
                npc = next(arrival.npc for arrival in offer.reinforcements if arrival.id == source.reinforcement_id)
                distract_skill_profile(npc, Skill.WILLPOWER)
        elif row.target_id not in actors:
            raise ValueError('aftermath target must be an admitted participant or a declared arrival')
        elif needs_roll and row.target_id in profiles:
            distract_skill_profile(profiles[row.target_id], Skill.WILLPOWER, definition=definitions.get(row.target_id))
        if (row.recovery_state is not None or row.downtime is not None) and (
                row.target_id not in talents_by_actor or not any(
                    talent.id is TalentId.ACCELERATED_RECOVERY for talent in talents_by_actor[row.target_id])):
            raise ValueError('recovery state requires a named owner with an Accelerated Recovery acquisition')
        if row.downtime is not None and row.recovery_state is not None:
            refresh_accelerated_recovery(row.recovery_state, row.downtime)


@dataclass(frozen=True, slots=True)
class PcAftermathRoll:
    test: TestRequest
    result: TestResult
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None


@dataclass(frozen=True, slots=True)
class PcAftermathResult:
    actor_id: str
    opportunity: PcAftermathOpportunity
    treatment: EndBattleWoundTreatmentResult | None
    healing: CatchYourBreathHealingResult | None
    recovery_state: AcceleratedRecoveryState | None
    corruption_roll: PcAftermathRoll | None
    corruption_condition: ConditionApplicationResult | None
    corruption_stage: CorruptionStage | None
    injury: CharacterInjuryState | ProfileInjuryState
    fate: FateSessionState | None

    @property
    def accelerated(self) -> bool:
        return self.healing is not None and self.healing.accelerated_recovery is not None


def pc_aftermath_targets(state, outcome):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import PcMeleeOutcome
    from towr.domain.pc_miracle_patient_models import miracle_patient_ids, miracle_patient_present
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    spec = state.source.battlefield
    if not spec or not spec.aftermath or outcome not in (
            PcMeleeOutcome.OBJECTIVE_ACHIEVED, PcMeleeOutcome.PARTY_DEFEATED):
        return ()
    result = []
    used = set()
    for fact in spec.aftermath:
        actors = ((fact.target_id,) if fact.target_source is None else
            miracle_patient_ids(state, fact.target_source.owner_id, fact))
        for actor in actors:
            injury = pc_actor_injury(state, actor)
            if _confirmed_dead(state, actor, injury):
                continue
            if fact.target_source is not None and not miracle_patient_present(state, actor):
                continue
            if actor in used:
                raise ValueError('aftermath cannot resolve the same actor twice')
            actual_fact = fact
            failure_condition = fact.raise_dead_failure_condition or fact.vitae_failure_condition or fact.wyrdstone_failure_condition
            if failure_condition is None and fact.chaos is not None:
                failure_condition = fact.chaos.failure_condition
            if failure_condition is not None:
                from towr.domain.pc_raise_dead_models import raise_dead_exposures
                from towr.domain.pc_vitae_models import vitae_exposures
                exposures = raise_dead_exposures(state, actor) if fact.raise_dead_failure_condition is not None else ()
                if fact.vitae_failure_condition is not None:
                    exposures += vitae_exposures(state, actor)
                from towr.domain.pc_arcane_casting_models import wyrdstone_exposures
                exposures += wyrdstone_exposures(state,actor)
                if exposures:
                    chaos = (DailyChaosExposure(exposures, failure_condition) if fact.chaos is None
                        else replace(fact.chaos, exposures=(*fact.chaos.exposures, *exposures)))
                    actual_fact = replace(fact, chaos=chaos)
                elif fact.chaos is None and not fact.catch_your_breath and fact.downtime is None:
                    continue
            used.add(actor)
            result.append((actual_fact, actor))
    return tuple(result)


def _medical_view(state, actor, injury):
    from towr.domain.pc_actor_models import pc_actor_character_body, pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_prayer_projection import put_pc_prayer_healed_body
    if pc_actor_injury(state, actor) == injury:
        return state
    updates = {}
    if type(injury) is CharacterInjuryState:
        body = pc_actor_character_body(state, actor)
        put_pc_prayer_healed_body(state, updates, actor, injury, body.terminal_body)
    else:
        _put_injury(state, updates, actor, injury)
    return MorrPhysicalView(state, updates)


def _condition_snapshots(state, actor, injury, sequences, *, treatment):
    from towr.domain.pc_ailment_prayer_models import _ordinary_application_conditions
    from towr.domain.pc_distraction_models import active_distract_source
    from towr.domain.pc_medical_models import medical_condition_snapshots
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions

    def removed(effect):
        if treatment:
            return effect.duration is WoundEffectDuration.UNTIL_TREATED
        return effect.duration is not WoundEffectDuration.PERMANENT

    effects = tuple(effect for effect in injury.active_wound_effects
        if effect.wound_sequence in sequences and removed(effect))
    extra = pc_prayer_ongoing_conditions(state, actor) | _ordinary_application_conditions(state, actor)
    if active_distract_source(state, actor) is not None:
        extra |= {Condition.DISTRACTED}
    return tuple(replace(row, has_other_active_source=True) if row.condition in extra else row
        for row in medical_condition_snapshots(state, actor, injury, effects))


def _recover_after_battle(state, actor, fact, injury, talents):
    from towr.rules.recover_resolution import apply_end_battle_wound_treatment
    from towr.rules.wound_healing_resolution import apply_catch_your_breath_healing, eligible_wound_sequences

    recovery = fact.recovery_state
    talent = next((value for value in talents if value.id is TalentId.ACCELERATED_RECOVERY), None)
    if talent is None:
        if recovery is not None or fact.downtime is not None:
            raise ValueError('recovery resource requires an actual Accelerated Recovery acquisition')
    else:
        recovery = recovery or AcceleratedRecoveryState(actor)

    prefix = f'{state.source.id}:{fact.id}:{actor}'
    treatment = healing = None
    if fact.catch_your_breath and type(injury) is CharacterInjuryState and not injury.dead:
        if fact.treatment_supplies and injury.untreated_wounds:
            context = EndBattleTreatmentContext(prefix + ':treat', state.source.id, actor, True, True)
            untreated = tuple(wound.sequence for wound in injury.wounds if not wound.treated)
            snapshots = _condition_snapshots(state, actor, injury, untreated, treatment=True)
            treatment = apply_end_battle_wound_treatment(EndBattleWoundTreatmentRequest(
                context.id + ':apply', context, actor, injury, True, tuple(
                    RecoverWoundConditionSourceSnapshot(row.condition, row.has_other_active_source)
                    for row in snapshots)))
            injury = treatment.state
        ready = eligible_wound_sequences(injury, HealingRequirement.CATCH_YOUR_BREATH)
        choice = None
        if fact.accelerate_wound is not None and recovery is not None and recovery.used_opportunity_id is None:
            eligible = eligible_wound_sequences(injury, HealingRequirement.NIGHTS_REST)
            selected = next(iter(eligible), None) if fact.accelerate_wound == 'first_eligible' else fact.accelerate_wound
            if selected in eligible:
                choice = AcceleratedRecoveryChoice(selected, talent, recovery)
                ready = tuple(sorted((*ready, selected)))
        if ready:
            opportunity = EndEncounterHealingOpportunity(
                prefix + ':respite', state.source.id, actor, injury, True, True, treatment)
            view = _medical_view(state, actor, injury) if treatment is not None else state
            snapshots = _condition_snapshots(view, actor, injury, ready, treatment=False)
            healing = apply_catch_your_breath_healing(CatchYourBreathHealingRequest(
                opportunity.id + ':heal', opportunity, actor, injury, ready, snapshots, accelerated=choice))
            injury = healing.state
            recovery = healing.accelerated_recovery or recovery
    return treatment, healing, recovery, injury


def build_pc_aftermath(state, fact: PcAftermathOpportunity, actor: str,
        resolve_roll: Callable[..., PcAftermathRoll] | None = None, *,
        recorded_roll: PcAftermathRoll | None = None) -> PcAftermathResult:
    """Produce or verify one outcome against the actual battle body and GM facts."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_melee_result_models import _test_result, pc_after_test, validate_pc_melee_source_types
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.pc_npc_champion_models import npc_champion_after_test
    from towr.domain.pc_npc_distraction_models import DISTRACTED_TEST_RULE_ID
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.rules.condition_effect_resolution import resolve_condition_application

    injury = pc_actor_injury(state, actor)
    talents = actor_acquired_talents(state, actor)
    treatment, healing, recovery, injury = _recover_after_battle(state, actor, fact, injury, talents)
    pc = actor in state.source.pc_activation_order
    fate = state.participant(actor).fate if pc else None
    chaos = fact.chaos
    stage = condition = roll = None
    if chaos is not None:
        identifier = f'{state.source.day_id}:{fact.id}:{actor}:corruption'
        failed = chaos.automatic_failure
        if not failed:
            view = _medical_view(state, actor, injury)
            test = _social_test(view, actor, identifier, Skill.WILLPOWER, None, sight_required=False,
                honour=False)
            conditions = effective_medical_injury(view, actor).conditions
            if (conditions.has(Condition.DISTRACTED)
                    and not any(row.rule_id == DISTRACTED_TEST_RULE_ID for row in test.dice_modifiers)):
                test = replace(test, dice_modifiers=(*test.dice_modifiers,
                    DiceModifier(DISTRACTED_TEST_RULE_ID, -1)))
            test = prepare_chaos_exposure_test(test, chaos, talents, drained=conditions.has(Condition.DRAINED))
            from towr.domain.pc_luckstone_models import prepare_luckstone_test
            test = prepare_luckstone_test(view,actor,test)
            roll = resolve_roll(view, actor, test) if resolve_roll is not None else recorded_roll
            if (type(roll) is not PcAftermathRoll or roll.test != test or type(roll.result) is not TestResult
                    or roll.result.honour_bound is not None):
                raise ValueError('Corruption Test changed its actual prepared roll')
            validate_pc_melee_source_types(roll.test, test)
            if pc:
                _, fate = validate_pc_test_fate(view, actor, Skill.WILLPOWER, test, roll.result,
                    roll.decline, roll.glorious, allow_honour=False)
                injury = pc_after_test(view, actor, injury)
            else:
                if roll.decline is not None or roll.glorious is not None:
                    raise ValueError('NPC Corruption Test cannot spend Fate')
                _test_result(test, roll.result)
                if type(injury) is CharacterInjuryState:
                    injury = npc_champion_after_test(view, actor, injury)
            failed = not roll.result.succeeded
        if failed:
            condition = resolve_condition_application(ConditionApplicationRequest(
                identifier + ':condition', injury.conditions, chaos.failure_condition, EXPOSURE_TO_CHAOS_RULE_ID))
            injury = replace(injury, conditions=condition.state)
        stage = chaos.stage_after(failed)
    if fact.downtime is not None:
        recovery = refresh_accelerated_recovery(recovery, fact.downtime)
    return PcAftermathResult(actor, fact, treatment, healing, recovery, roll, condition, stage, injury, fate)


def validate_pc_aftermath(state, outcome, results):
    from towr.domain._pc_projection_common import _same
    targets = pc_aftermath_targets(state, outcome)
    if type(results) is not tuple or len(results) != len(targets):
        raise ValueError('aftermath must settle all actual declared targets once')
    for (fact, actor), result in zip(targets, results):
        if type(result) is not PcAftermathResult:
            raise TypeError('aftermath requires exact typed results')
        expected = build_pc_aftermath(state, fact, actor, recorded_roll=result.corruption_roll)
        _same(result, expected, 'aftermath changed its actual target, clock, resource or outcome')

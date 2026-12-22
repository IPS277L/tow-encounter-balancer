"""Age and independently sourced Drained from PG VIII172."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.condition_models import Condition, ConditionApplicationResult
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.faith_creature_source_models import _id
from towr.domain.pc_magic_source_models import PcSpellId


if TYPE_CHECKING:
    from towr.domain.pc_magic_miscast_plan import PcMagicTask


CURSE = PcSpellId.CURSE_OF_YEARS
RULE_ID = 'RULE-SPELL-005:curse-of-years'


@dataclass(frozen=True, slots=True)
class PcAgeFact:
    actor_id: str
    age: int
    permanent_drained_age: int
    gm_confirmation_id: str

    def __post_init__(self):
        _id(self.actor_id, 'age target')
        _id(self.gm_confirmation_id, 'age confirmation')
        if type(self.age) is not int or type(self.permanent_drained_age) is not int:
            raise TypeError('age and threshold must be exact years')
        if self.age < 0 or self.permanent_drained_age <= self.age:
            raise ValueError('permanent Drained threshold must exceed the initial age')


@dataclass(frozen=True, slots=True)
class PcInitialAgeingFact:
    id: str
    caster_id: str
    actor_id: str
    dice: tuple[int, ...]
    gm_confirmation_id: str
    body: BilocationBody | None = None

    def __post_init__(self):
        if self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('initial ageing requires an exact physical body')
        for value in (self.id, self.caster_id, self.actor_id, self.gm_confirmation_id):
            _id(value, 'initial Curse of Years source')
        if type(self.dice) is not tuple or not self.dice or any(
                type(die) is not int or not 1 <= die <= 10 for die in self.dice):
            raise ValueError('initial Curse of Years requires confirmed d10 results')


@dataclass(frozen=True, slots=True)
class PcAgeing:
    source: PcAgeFact
    age_before: int
    dice: tuple[int, ...]
    application: ConditionApplicationResult

    @property
    def age_after(self):
        return self.age_before + sum(self.dice)

    @property
    def permanent(self):
        return self.age_after >= self.source.permanent_drained_age


def ageing_history(state, actor, *, body=None):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    return tuple(proof.result for _,proof in bilocation_body_history(state,actor,body=body)
        if type(proof) in (PcMagicEffectProof, PcInitialAgeing) and type(proof.result) is PcAgeing
        and proof.task.target_id == actor)


@dataclass(frozen=True, slots=True)
class PcInitialAgeing:
    fact: PcInitialAgeingFact
    task: PcMagicTask
    result: PcAgeing

    @property
    def id(self):
        return self.task.id


def expected_initial_ageing(state):
    scene = state.source.battlefield
    if scene is None or not scene.initial_ageing or state.round_state.round_number != 1:
        return None
    from towr.domain.pc_seance_models import initial_necromancy_prefix
    from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
    if not initial_necromancy_prefix(state):
        return None
    opened = {proof.fact.id for proof in state.history if type(proof) is PcInitialAgeing}
    from towr.domain.pc_bilocation_combat import initial_bilocation_target
    for fact in scene.initial_ageing:
        if fact.id in opened:
            continue
        task = PcMagicTask(fact.id + ':initial-ageing', PcMagicTaskKind.CURSE_OF_YEARS,
            fact.actor_id, len(fact.dice),bilocation_target=initial_bilocation_target(state,fact.actor_id,fact.body))
        return PcInitialAgeing(fact, task, _ageing_result(state, task, fact.dice))
    return None


def project_initial_ageing(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury

    _same(proof, expected_initial_ageing(state), 'initial ageing changed its actual prior source or dice')
    updates = {}
    actor = proof.fact.actor_id
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    if proof.task.bilocation_target is not None and proof.task.bilocation_target != current_bilocation_target(state,actor):
        return updates
    injury = pc_actor_injury(state, actor)
    _put_injury(state, updates, actor, replace(injury, conditions=proof.result.application.state))
    return updates


def curse_plan(state, caster, potency, priority, *, recast=False):
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_magic_models import SpellChoice, _spell_target_ids, spell_effect_potency
    from towr.domain.pc_magic_source_models import pc_spell_definition
    from towr.domain.pc_necromancy_models import _undead_identity
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    if state.source.battlefield is None or not state.source.battlefield.age_facts:
        return SpellChoice()
    eligible = {row.actor_id for row in state.source.battlefield.age_facts}
    from towr.domain.pc_bilocation_combat import physical_spell_targets, bilocation_body_owners
    from towr.domain.pc_actor_models import pc_active_actor_ids
    opponents = physical_spell_targets(state,pc_active_actor_ids(state) if recast else _spell_target_ids(state,caster),
        origin=caster,reachable=True)
    from towr.domain.pc_platter_models import platter_violent_targets
    opponents = platter_violent_targets(state,caster,opponents)
    owners = bilocation_body_owners(state)
    target = next((placement for placement in (opponents if priority is None else priority)
        if placement in opponents and (actor := owners.get(placement,placement)) in eligible
        and _undead_identity(state, actor)[0] is not True
        and battlefield_range(state.battlefield, caster, placement) in (RangedWeaponRange.CLOSE, RangedWeaponRange.SHORT)
        and spell_effect_potency(state, actor, pc_spell_definition(CURSE), potency)), None)
    return SpellChoice(CURSE, (target,), .95) if target is not None else SpellChoice()


def resolve_ageing(state, task, rng):
    dice = tuple(rng.randint(1, 10) for _ in range(task.value))
    return _ageing_result(state, task, dice)


def _ageing_result(state, task, dice):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_models import magic_condition_request
    from towr.rules.condition_effect_resolution import resolve_condition_application

    actor = task.target_id
    source = next(row for row in state.source.battlefield.age_facts if row.actor_id == actor)
    earlier = ageing_history(state, actor,body=task.bilocation_target)
    previous = earlier[-1].age_after if earlier else source.age
    if len(dice) != task.value or any(type(value) is not int or not 1 <= value <= 10 for value in dice):
        raise ValueError('Curse of Years requires actual d10 results')
    from towr.domain.pc_bilocation_combat import bilocation_body_view
    view = state if task.bilocation_target is None else bilocation_body_view(state,task.bilocation_target)
    conditions = pc_actor_injury(view, actor).conditions
    applied = resolve_condition_application(magic_condition_request(view,task,conditions))
    return PcAgeing(source, previous, dice, applied)


def ageing_conditions(state, actor, *, body=None):
    scene = state.source.battlefield
    if scene is None or not scene.age_facts:
        return frozenset()
    history = ageing_history(state, actor,body=body)
    if not history:
        return frozenset()
    from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
    if not any(not entry.application.blocked for entry in history):
        return frozenset()
    if history[-1].permanent or not any(type(proof) is PcOngoingBattleEndProof for proof in state.history):
        return frozenset((Condition.DRAINED,))
    return frozenset()


def end_temporary_ageing(state, updates):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions, pc_ailment_independent_conditions
    from towr.domain.pc_condition_recover_models import _profile_wound_retains_drained
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_portal_prayer_models import pc_portal_drained_conditions
    from towr.domain.injury_models import WoundConditionEffect
    from towr.domain.pc_medical_models import medical_suppressions
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources

    scene = state.source.battlefield
    if scene is None or not scene.age_facts:
        return updates
    for fact in scene.age_facts:
        actor = fact.actor_id
        history = ageing_history(state, actor)
        if not ageing_conditions(state, actor) or history[-1].permanent:
            continue
        view = MorrPhysicalView(state, updates)
        # Exclude the ageing source by looking at the already projected end.
        retained = (pc_ailment_conditions(view, actor) | pc_ailment_independent_conditions(view, actor)
            | pc_portal_drained_conditions(view, actor))
        injury = pc_actor_injury(view, actor)
        # A medically suppressed wound still has its own source, and NPC hit
        # conditions are recorded separately from a Character's condition bank.
        if type(injury) is CharacterInjuryState:
            retained |= frozenset(effect.condition for record in medical_suppressions(view).suppressions
                if record.target_id == actor for effect in record.suppressed_effects
                if type(effect) is WoundConditionEffect and not injury.wounds[effect.wound_sequence - 1].healed)
        retained |= frozenset(hit.condition for hit in active_hit_condition_sources(view, {actor}))
        if (Condition.DRAINED in retained or not injury.conditions.has(Condition.DRAINED)
                or type(injury) is ProfileInjuryState and _profile_wound_retains_drained(view, actor, injury)):
            continue
        from towr.domain.pc_prayer_condition_models import _put_receipt
        updates.setdefault('morr_protections', view.morr_protections)
        ward = next((row for row in view.morr_protections if row.target_id == actor), None)
        if ward is not None:
            _put_receipt(state, updates, MorrAgeingExpiry(state.source.id, actor, history[-1], injury))
        else:
            _put_injury(state, updates, actor,
                replace(injury, conditions=injury.conditions.without_condition(Condition.DRAINED)))
    return updates



@dataclass(frozen=True, slots=True)
class MorrAgeingExpiry:
    battle_id: str
    target_id: str
    ageing: PcAgeing
    previous_state: CharacterInjuryState | ProfileInjuryState

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        _injury(self.previous_state)
        if (type(self.ageing) is not PcAgeing or self.ageing.permanent
                or self.ageing.source.actor_id != self.target_id
                or not self.previous_state.conditions.has(Condition.DRAINED)):
            raise ValueError('ageing expiry requires the actual temporary condition and target')

    @property
    def source_id(self):
        return self.ageing.application.request_id + ':expiry'

    @property
    def state(self):
        return replace(self.previous_state, conditions=self.previous_state.conditions.without_condition(Condition.DRAINED))

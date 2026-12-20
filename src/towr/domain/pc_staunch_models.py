"""Immediate treatment or healing of an actual wound, PG1.4 VIII163."""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import (
    CharacterInjuryState, HealingRequirement, ProfileInjuryState, WoundConditionEffect,
    WoundConditionSourceSnapshot, WoundEffectDuration,
)
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.rules.wound_table import lookup_wound


def _wounds(injury):
    return tuple(wound for wound in injury.wounds if not wound.healed)


def staunch_choice(injury, potency):
    """Prefer a heal, then treatment of the most urgent untreated wound."""
    if type(injury) is ProfileInjuryState:
        return (None, True) if not injury.defeated and 0 < injury.wounds < potency else None
    if injury.dead:
        return None
    wounds = tuple(wound for wound in _wounds(injury) if wound.effect_resolved
        and not lookup_wound(wound.table_total).lethal)
    if potency > len(_wounds(injury)):
        healable = tuple(wound for wound in wounds
            if lookup_wound(wound.table_total).healing is not HealingRequirement.SURGERY_AND_RECOVERY)
        if healable:
            return max(healable, key=lambda wound: (not wound.treated, wound.table_total)).sequence, True
    untreated = tuple(wound for wound in wounds if not wound.treated)
    return (max(untreated, key=lambda wound: wound.table_total).sequence, False) if untreated else None


def staunch_plan(state, actor, potency, priority, *, recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_actor_side
    from towr.domain.pc_bilocation_combat import (
        physical_spell_targets, shared_spell_target_placements, spell_recipient_owner,
        bilocation_targets_by_placement, bilocation_body_view,
    )
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    eligible = pc_active_actor_ids(state, None if recast else pc_actor_side(state, actor))
    definition = pc_spell_definition(PcSpellId.STAUNCH)
    best = SpellChoice()
    bodies = bilocation_targets_by_placement(state)
    for candidate in physical_spell_targets(state,eligible) if priority is None else priority:
        owner = spell_recipient_owner(state,candidate)
        if owner not in eligible or candidate not in shared_spell_target_placements(state,actor,owner,
                (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG)):
            continue
        body = bodies.get(candidate)
        view = state if body is None else bilocation_body_view(state,body)
        effective = spell_effect_potency(view, owner, definition, potency)
        if not effective:
            continue
        injury = pc_actor_injury(view, owner)
        selection = staunch_choice(injury, effective)
        # A committed spell still resolves if resistance leaves insufficient
        # Potency to heal a profile wound, or no useful Character wound.
        has_wound = bool(injury.wounds if type(injury) is ProfileInjuryState else _wounds(injury))
        value = 0.0 if selection is None else 1.5 if selection[1] else 0.9
        if selection is not None and injury.conditions.has(Condition.CRITICALLY_INJURED):
            value += 1.0
        if value > best.value or (priority is not None and best.spell is None and has_wound):
            best = SpellChoice(PcSpellId.STAUNCH, (candidate,), value)
    return best


@dataclass(frozen=True, slots=True)
class PcStaunchWound:
    target_id: str
    potency: int
    before: CharacterInjuryState | ProfileInjuryState
    independent_conditions: frozenset[Condition]
    profile_drained_after: bool = False
    profile_drained_before: bool = False
    sequence: int | None = field(init=False)
    healed: bool = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        if (type(self.target_id) is not str or not self.target_id.strip()
                or type(self.potency) is not int or self.potency < 1):
            raise ValueError('Staunch requires its actual target and positive Potency')
        if type(self.before) not in (CharacterInjuryState, ProfileInjuryState):
            raise TypeError('Staunch requires an exact injury state')
        if type(self.independent_conditions) is not frozenset or any(
                type(condition) is not Condition for condition in self.independent_conditions):
            raise TypeError('Staunch requires actual independent Condition sources')
        if type(self.profile_drained_after) is not bool or type(self.profile_drained_before) is not bool:
            raise TypeError('Staunch profile bands are exact boolean facts')
        choice = staunch_choice(self.before, self.potency)
        sequence, healed = (None, False) if choice is None else choice
        after = self.before
        if choice is not None and type(after) is ProfileInjuryState:
            conditions = after.conditions
            if self.profile_drained_before and not self.profile_drained_after and Condition.DRAINED not in self.independent_conditions:
                conditions = conditions.without_condition(Condition.DRAINED)
            after = replace(after, wounds=after.wounds-1, conditions=conditions)
        elif choice is not None:
            after = _character_staunch(after, sequence, healed, self.independent_conditions)
        object.__setattr__(self, 'sequence', sequence)
        object.__setattr__(self, 'healed', healed)
        object.__setattr__(self, 'state', after)


def _character_staunch(injury, sequence, healed, independent):
    from towr.domain.recover_models import _expected_treatment_transition
    from towr.domain.wound_healing_models import expected_wound_healing_transition

    removed = tuple(effect for effect in injury.active_wound_effects if effect.wound_sequence == sequence
        and (effect.duration is not WoundEffectDuration.PERMANENT if healed
            else effect.duration is WoundEffectDuration.UNTIL_TREATED))
    retained = independent | frozenset(effect.condition for effect in injury.active_wound_effects
        if type(effect) is WoundConditionEffect and effect not in removed)
    snapshots = tuple(WoundConditionSourceSnapshot(condition, condition in retained)
        for condition in dict.fromkeys(effect.condition for effect in removed if type(effect) is WoundConditionEffect))
    if healed:
        injury = replace(injury, wounds=tuple(replace(wound, treated=True) if wound.sequence == sequence else wound
            for wound in injury.wounds))
        return expected_wound_healing_transition(injury, (sequence,), snapshots)[0]
    return _expected_treatment_transition(injury, (sequence,), snapshots)[0]


def _profile_drained(state, actor, injury):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_companion
    from towr.domain.pc_companion_effect_models import companion_profile, companion_wound_band_injury
    from towr.domain.condition_models import ConditionState
    from towr.domain.pc_npc_wound_models import pc_npc_wound_band_retains_drained
    if pc_companion(state, actor) is not None:
        return companion_wound_band_injury(companion_profile(state, actor),
            replace(injury, conditions=ConditionState())).conditions.has(Condition.DRAINED)
    return pc_npc_wound_band_retains_drained(pc_actor_npc_snapshot(state, actor).definition, injury)


def staunch_result(state, task):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    from towr.domain.pc_condition_recover_models import active_transient_conditions
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources
    target = task.target_id
    injury = pc_actor_injury(state, target)
    before_band = after_band = False
    if type(injury) is ProfileInjuryState and staunch_choice(injury, task.value) is not None:
        before_band = _profile_drained(state, target, injury)
        after_band = _profile_drained(state, target, replace(injury, wounds=injury.wounds-1))
    independent = (_independent_conditions(state, target) | active_transient_conditions(state, target)
        | frozenset(row.condition for row in active_hit_condition_sources(state, {target})))
    return PcStaunchWound(target, task.value, injury, independent,
        profile_drained_after=after_band, profile_drained_before=before_band)

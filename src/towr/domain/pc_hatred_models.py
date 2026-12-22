"""Source-bound passive Hatred in the actual encounter, PG76/123 and C65.

This owner reads semantic membership and physical visibility. It does not
manufacture a race from a name, choose an attack target, or grant an action.
"""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.hatred_models import (
    HATRED_DISTRACTION_RULE_ID, hatred_matches, hatred_melee_modifiers,
    validate_group_memberships, validate_group_catalog,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.test_models import DiceModifier, Skill
from towr.domain.pc_actor_models import _actor_query_operation


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Hatred keeps exact nonempty source and actor identities')


def _descriptions(state):
    """Actual retained source banks, including real paid arrivals, without forecasts."""
    return (*((row.actor_id,row) for row in state.source.party),
        *((row.state.actor_id,row.definition) for row in state.enemies),
        *((row.snapshot.state.actor_id,row.snapshot.definition) for row in state.companions),
        *((row.source.actor_id,row.snapshot.definition) for row in state.summons),
        *((row.source.actor_id,row.snapshot.definition) for row in state.reinforcements))


def _actor_sources(state):
    """All retained descriptions; physical presence is checked separately."""
    rows = [(actor,source.talents) for actor,source in _descriptions(state)]
    return tuple(rows)


def actor_group_memberships(state, actor):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    source = (state.source.participant(actor) if actor in state.source.pc_activation_order
        else pc_actor_npc_snapshot(state, actor).definition)
    groups = getattr(source, 'groups', ())
    validate_group_memberships(groups)
    return groups


def _talent(state, actor):
    from towr.domain.talent_actor_models import actor_acquired_talents
    return next((row for row in actor_acquired_talents(state, actor) if row.id is TalentId.HATRED), None)


def _external_focus(state, actor):
    from towr.domain.pc_distraction_models import active_distract_source
    return active_distract_source(state,actor) or next(
        (row for row in state.npc_distractions if row.actor_id == actor), None)


def visible_hated_enemies(state, actor, talent):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_side
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    # Turn eligibility is not physical life. In particular a visible living
    # Defenceless/knocked-out enemy still exists; confirmed death does not.
    present=tuple(other for other,_ in _descriptions(state) if _physically_present(state,other)
        and not _confirmed_dead(state,other,pc_actor_injury(state,other)))
    if actor not in present or pc_actor_injury(state, actor).conditions.has(Condition.BLINDED):
        return ()
    side = pc_actor_side(state, actor)
    return tuple(other for other in present if other != actor
        and pc_actor_side(state, other) is not side
        and hatred_matches(talent, actor_group_memberships(state, other))
        and scene_attack_visibility(state, actor, other, Skill.SHOOTING, check_arcane_sight=False).visible)


def _physically_present(state,actor):
    if actor in state.exited_npc_ids:
        return False
    companion=next((row for row in state.companions if row.snapshot.state.actor_id==actor),None)
    if companion is not None and companion.retained_since_round is None:
        return False
    if any(row.source.actor_id==actor and row.vanished for row in state.summons):
        return False
    if any(row.source.actor_id==actor and row.departed for row in state.reinforcements):
        return False
    return state.battlefield is None or any(row.entity_id==actor
        for row in state.battlefield.spatial.placements)


@dataclass(frozen=True, slots=True)
class PcHatredState:
    actor_id: str
    talent: AcquiredTalent
    visible_enemy_ids: tuple[str, ...]
    owns_condition: bool
    external_condition: bool
    replaced_by_focus: bool

    def __post_init__(self):
        _id(self.actor_id)
        if type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.HATRED:
            raise TypeError('Hatred state retains its actual complete acquired source')
        replace(self.talent)
        if type(self.visible_enemy_ids) is not tuple:
            raise TypeError('visible Hatred witnesses retain their immutable actual order')
        for actor in self.visible_enemy_ids:
            _id(actor)
        if len(set(self.visible_enemy_ids)) != len(self.visible_enemy_ids) or self.actor_id in self.visible_enemy_ids:
            raise ValueError('Hatred witnesses cannot repeat a body or include the owner')
        if any(type(value) is not bool for value in (
                self.owns_condition, self.external_condition, self.replaced_by_focus)):
            raise TypeError('Hatred ownership keeps exact booleans derived by its native proof')
        if self.replaced_by_focus and not self.external_condition:
            raise ValueError('A replacing focus requires an external Distracted condition')
        if self.owns_condition and (self.external_condition or not self.visible_enemy_ids):
            raise ValueError('Hatred cannot own another source or an absent visible cause')


@dataclass(frozen=True, slots=True)
class PcHatredConditionChange:
    actor_id: str
    before: ConditionState
    after: ConditionState

    def __post_init__(self):
        _id(self.actor_id)
        for value in (self.before, self.after):
            if type(value) is not ConditionState:
                raise TypeError('Hatred retains complete actual Condition snapshots')
            replace(value)
        if (self.before.immunities != self.after.immunities
                or self.before.conditions - {Condition.DISTRACTED} != self.after.conditions - {Condition.DISTRACTED}):
            raise ValueError('Hatred cannot alter an immunity or an unrelated Condition')


def _expected_rows(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_cooler_heads_models import persistent_distraction_without_hatred
    from towr.domain.pc_troll_stupidity_models import active_stupidity
    previous = {row.actor_id: row for row in getattr(state, 'hatred', ())}
    rows, changes = [], []
    for actor, talents in _actor_sources(state):
        talent = next((row for row in talents if row.id is TalentId.HATRED), None)
        if talent is None:
            continue
        injury = pc_actor_injury(state, actor)
        before = injury.conditions
        old = previous.get(actor)
        visible = visible_hated_enemies(state, actor, talent)
        # A visible group can keep Distracted continuously present across
        # focus expiry. Distinguish that handoff from an unrelated condition.
        distracted = before.has(Condition.DISTRACTED)
        focused = distracted and _external_focus(state, actor) is not None
        external = distracted and (focused or old is None or not old.owns_condition)
        if external and not focused and old is not None and old.replaced_by_focus:
            external = (persistent_distraction_without_hatred(state, actor, injury)
                or active_stupidity(state, actor))
        immune = before.immunity(Condition.DISTRACTED) is not None
        owns = bool(visible) and not external and not immune
        after = (before.with_condition(Condition.DISTRACTED) if owns else
            before.without_condition(Condition.DISTRACTED) if old is not None and old.owns_condition
                and not external else before)
        rows.append(PcHatredState(actor, talent, visible, owns, external, focused))
        if before != after:
            changes.append(PcHatredConditionChange(actor, before, after))
    return tuple(rows), tuple(changes)


@dataclass(frozen=True, slots=True)
class PcHatredProof:
    source: object
    rows: tuple[PcHatredState, ...] = field(init=False)
    changes: tuple[PcHatredConditionChange, ...] = field(init=False)

    @property
    def id(self):
        return self.source.source.id + ':hatred:' + str(len(self.source.history))

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Hatred refresh retains its complete canonical native before state')
        rows, changes = _expected_rows(self.source)
        if rows == self.source.hatred and not changes:
            raise ValueError('Hatred cannot invent a refresh without an actual source or physical change')
        object.__setattr__(self, 'rows', rows)
        object.__setattr__(self, 'changes', changes)


@_actor_query_operation
def expected_pc_hatred(state):
    validate_group_catalog(getattr(source,'groups',()) for _,source in _descriptions(state))
    if not state.hatred and not any(any(t.id is TalentId.HATRED for t in talents)
            for _, talents in _actor_sources(state)):
        return None
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    # Canonical Grudge encounters own their existing initial-only queue.
    # No passive journal entry may invalidate that queue's exact first phase.
    if state.source.npc_grudge_policies:
        from towr.domain.pc_npc_grudge_models import expected_pc_npc_grudge_encounter
        if expected_pc_npc_grudge_encounter(state) is not None:
            return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_faith_battle_end_models import PcFaithBattleEndProof
    # Accepted battle-end cleanup owns no further Tests/actions.
    if any(type(pc_melee_proof_event(row)) is PcFaithBattleEndProof for row in state.history):
        return None
    rows, changes = _expected_rows(state)
    if rows == state.hatred and not changes:
        return None
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    return PcHatredProof(canonical_pc_bound_frame(state))


def project_pc_hatred(state, proof):
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if type(proof) is not PcHatredProof:
        raise TypeError('Hatred requires its exact source-bound refresh proof')
    expected = expected_pc_hatred(state)
    if expected is None or not _same(proof, expected):
        raise ValueError('Hatred changed its actual group, source, sight, condition ownership or prefix')
    validate_pc_melee_source_types(proof, expected)
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_champion_models import is_npc_champion, npc_champion_updates
    updates = {'hatred': expected.rows}
    for change in expected.changes:
        view = MorrPhysicalView(state, updates)
        injury = replace(pc_actor_injury(view, change.actor_id), conditions=change.after)
        if change.actor_id in state.source.pc_activation_order:
            updates['party'] = tuple(replace(row, injury=injury) if row.actor_id == change.actor_id else row
                for row in view.party)
        elif is_npc_champion(view, change.actor_id):
            updates.update(npc_champion_updates(view, change.actor_id, injury=injury))
        else:
            updates.update(pc_actor_npc_update(view, change.actor_id, injury=injury))
    return updates


def validate_native_hatred(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event, validate_pc_melee_source_types
    validate_group_catalog(getattr(source,'groups',()) for _,source in _descriptions(state))
    if type(state.hatred) is not tuple or any(type(row) is not PcHatredState for row in state.hatred):
        raise TypeError('native Hatred requires exact immutable typed source rows')
    expected = ()
    for proof in state.history:
        actual = pc_melee_proof_event(proof)
        if type(actual) is PcHatredProof:
            expected = actual.rows
    if state.hatred != expected:
        raise ValueError('Hatred bank must retain its actual source-bound refresh history')
    validate_pc_melee_source_types(state.hatred, expected)
    for row in state.hatred:
        replace(row)
        if row.talent != _talent(state, row.actor_id):
            raise ValueError('Hatred cannot borrow another actor\'s or a changed acquisition source')


def pc_hatred_melee_modifiers(state, actor, opponent, skill):
    talent = _talent(state, actor)
    if talent is None or opponent is None:
        return ()
    from towr.domain.pc_actor_models import pc_actor_injury
    return hatred_melee_modifiers(talent, actor_group_memberships(state, opponent), skill,
        actual_opponent_id=opponent, drained=pc_actor_injury(state, actor).conditions.has(Condition.DRAINED))


def require_settled_hatred(state):
    if expected_pc_hatred(state) is not None:
        raise ValueError('the actual visible Hatred source must settle before an ordinary action')


def pc_hatred_distraction_modifiers(state, actor, focus_actor_ids=()):
    """One focused penalty; an actual replacing source owns its own modifier."""
    from towr.domain.pc_troll_stupidity_models import active_stupidity
    if active_stupidity(state,actor):return ()
    talent = _talent(state, actor)
    if talent is None or _external_focus(state, actor) is not None:
        return ()
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions = pc_actor_injury(state, actor).conditions
    if conditions.immunity(Condition.DISTRACTED) is not None or not visible_hated_enemies(state, actor, talent):
        return ()
    row = next((row for row in state.hatred if row.actor_id == actor), None)
    if row is not None and row.external_condition and conditions.has(Condition.DISTRACTED):
        return ()
    if type(focus_actor_ids) is not tuple:
        raise TypeError('Hatred Test focus retains its actual immutable actor tuple')
    if focus_actor_ids and all(hatred_matches(talent, actor_group_memberships(state, target))
            for target in focus_actor_ids):
        return ()
    return (DiceModifier(HATRED_DISTRACTION_RULE_ID, -1),)

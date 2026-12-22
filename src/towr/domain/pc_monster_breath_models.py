"""Native Dragon breaths and Troll Vomit hazards (GM1.1 VII174/179/182)."""
from dataclasses import dataclass, replace

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.condition_models import Condition, RepeatedConditionReplacement
from towr.domain.pc_mount_models import CombatMount
from towr.domain.soporific_breath_models import SOPORIFIC_BREATH_RULE_ID
from towr.domain.swamp_breath_models import TROLL_HAG_SWAMP_BREATH_RULE_ID
from towr.domain.test_models import Skill
from towr.domain.troll_vomit_models import TROLL_VOMIT_RULE_ID
from towr.domain.turn_models import (
    ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind, CombatRoundState, ImproviseKind,
)

DESICCATION_BREATH_RULE_ID = 'BOOK-GM-GUIDE:1.1:p174:bone_dragon:breath-of-desiccation'
MONSTER_BREATH_RULE_IDS = frozenset((DESICCATION_BREATH_RULE_ID, SOPORIFIC_BREATH_RULE_ID,
    TROLL_VOMIT_RULE_ID,TROLL_HAG_SWAMP_BREATH_RULE_ID))
_BREATH_MOUNTS = {CombatMount.BONE_DRAGON: DESICCATION_BREATH_RULE_ID,
    CombatMount.FOREST_DRAGON: SOPORIFIC_BREATH_RULE_ID}


@dataclass(frozen=True, slots=True)
class MonsterBreathDeclaration:
    actor_id: str
    round_number: int
    zone: int
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.gm_confirmation_id)):
            raise ValueError('Dragon breath requires the actual actor and GM confirmation')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Dragon breath requires an exact positive round')
        if type(self.zone) is not int:
            raise TypeError('Dragon breath requires an exact ground Zone index')


@dataclass(frozen=True, slots=True)
class TrollVomitDeclaration:
    actor_id: str
    round_number: int
    placement_id: str
    body: BilocationImpactTarget | None


def validate_monster_breath_declarations(choices, initial_range):
    from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS
    if type(choices) is not tuple or any(type(row) is not MonsterBreathDeclaration for row in choices):
        raise TypeError('Dragon breath requires an immutable ordered declaration source')
    if len({(row.actor_id,row.round_number) for row in choices}) != len(choices):
        raise ValueError('one Dragon breath declaration per actor and round')
    for row in choices:
        replace(row)
        if not -3 <= row.zone <= _INITIAL_ZONE_OFFSETS[initial_range] + 3:
            raise ValueError('Dragon breath requires an existing ground Zone')


def _source_breath_mounts(source):
    from towr.domain.pc_companion_models import mount_companion_actor_id
    mounts = {row.actor_id:row.mount for row in source.party if row.mount in _BREATH_MOUNTS}
    mounts.update((row.state.actor_id,row.definition.generated_components.mount)
        for row in source.npc_sources if getattr(row.definition.generated_components,'mount',None) in _BREATH_MOUNTS)
    return {actor:mount for rider,mount in mounts.items() for actor in (rider,mount_companion_actor_id(rider))}


def validate_monster_breath_scene(source):
    from towr.domain.brute_wound_models import brute_wound_source
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    from towr.domain.resolution_models import TargetInjuryPolicy
    vomiters = tuple(row for row in source.npc_sources
        if (bands := brute_wound_source(row.definition)) is not None and bands.vomit)
    for owner in vomiters:
        for target in source.npc_sources:
            if target.state.side is owner.state.side:
                continue
            if not any(row.skill is Skill.ENDURANCE for row in target.definition.protection):
                components = target.definition.generated_components
                if components is None:
                    from towr.domain.pc_book_npc_test_sources import book_prayer_endurance_profile
                    if book_prayer_endurance_profile(target.definition) is None:
                        raise ValueError('Troll Vomit requires actual enemy Endurance')
                else:
                    components.endurance_profile
            if target.definition.injury_policy is not TargetInjuryPolicy.CHAMPION:
                original_unsteady_disposition(source,owner.state.actor_id,target.state.actor_id)
    if source.battlefield is None or not source.battlefield.monster_breaths:
        return
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    from towr.domain.resolution_models import TargetInjuryPolicy
    choices = source.battlefield.monster_breaths
    validate_monster_breath_declarations(choices,source.battlefield.initial_range)
    mounts = _source_breath_mounts(source)
    from towr.domain.pc_troll_hag_models import troll_hag_source
    hag_ids={row.state.actor_id for row in source.npc_sources if troll_hag_source(row.definition.support)}
    skills = set()
    for row in choices:
        if row.actor_id not in (*mounts,*hag_ids) or row.round_number > source.max_rounds:
            raise ValueError('Monster breath requires its guaranteed Dragon or Troll Hag source and combat round')
        skills.add(Skill.WILLPOWER if mounts.get(row.actor_id) is CombatMount.BONE_DRAGON else Skill.ENDURANCE)
    for member in source.party:
        if Skill.WILLPOWER in skills:
            member.pc.willpower_profile
    for enemy in source.npc_sources:
        components = enemy.definition.generated_components
        for skill in skills:
            if any(row.skill is skill for row in enemy.definition.protection):
                continue
            if components is None:
                raise ValueError('Dragon breath requires actual NPC avoidance Skill sources')
            (components.willpower_profile if skill is Skill.WILLPOWER else components.endurance_profile)
        if enemy.definition.injury_policy is not TargetInjuryPolicy.CHAMPION:
            for actor in {row.actor_id for row in choices}:
                original_unsteady_disposition(source,actor,enemy.state.actor_id)


def _breath_body_and_rule(state,actor):
    from towr.domain.pc_troll_hag_models import actor_troll_hag
    if actor_troll_hag(state,actor):
        return actor,TROLL_HAG_SWAMP_BREATH_RULE_ID
    from towr.domain.pc_actor_models import pc_companion, pc_companion_turn_eligible
    from towr.domain.pc_companion_models import mount_companion_actor_id
    companion = pc_companion(state,actor)
    rider = actor if companion is None else companion.rider_id
    mount = next((row for row in state.mounts if row.actor_id == rider),None)
    if mount is None or mount.mount not in _BREATH_MOUNTS:
        return None
    if companion is None:
        if not mount.mounted:
            return None
        companion = pc_companion(state,mount_companion_actor_id(rider))
        if companion is None or companion.retained_since_round is not None:
            return None
    elif not pc_companion_turn_eligible(state,actor):
        return None
    return companion.snapshot.state.actor_id,_BREATH_MOUNTS[mount.mount]


def _action(rule_id):
    return CombatActionDeclaration(CombatActionKind.IMPROVISE,
        improvise_kind=ImproviseKind.ABILITY,improvise_approach_id=rule_id)


def _zone_id(state,declaration):
    return f'{state.source.facts.zone_id}:zone:{declaration.zone}'


def _selected_troll_vomit(state):
    from towr.domain.pc_brute_ability_models import actor_brute_source
    from towr.domain.pc_actor_models import pc_actor_injury,pc_attack_target_ids,pc_spatial_actor_id
    from towr.domain.pc_bilocation_combat import (active_bilocation_channel,physical_spell_targets,
        bilocation_targets_by_placement,parked_bilocation_bodies)
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_broken_battlefield_models import (pc_broken_run_selected,pc_broken_turn_blocked,
        pc_broken_standard_recover_selected)
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.pc_platter_models import platter_violent_targets
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    turn = state.round_state.active_turn
    actor = turn.actor_id
    source = actor_brute_source(state,actor)
    if source is None or not source.vomit:
        return None
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration != _action(TROLL_VOMIT_RULE_ID)):
        return None
    if (active_bilocation_channel(state) is not None or not _available_body(state,actor)
            or pc_broken_run_selected(state) or pc_broken_turn_blocked(state)
            or pc_broken_standard_recover_selected(state)):
        return None
    burial = pit_burial(state,actor)
    if burial is not None and not burial.monstrosity:
        return None
    priority = _enemies(state,actor)
    candidates = (*priority,*(target for target in pc_attack_target_ids(state,actor) if target not in priority))
    parked = {placement:conditions for _,placement,conditions in parked_bilocation_bodies(state)}
    bodies = bilocation_targets_by_placement(state)
    for placement in platter_violent_targets(state,actor,physical_spell_targets(state,candidates,origin=actor,reachable=True)):
        body = bodies.get(placement)
        target = placement if body is None else body.effect.caster_id
        conditions = parked.get(placement,pc_actor_injury(state,target).conditions)
        if not conditions.has(Condition.STAGGERED):
            continue
        distance = (pc_enemy_range(state,actor,target) if state.battlefield is None else
            battlefield_range(state.battlefield,pc_spatial_actor_id(state,actor),pc_spatial_actor_id(state,placement)
                if body is None else placement))
        if distance is RangedWeaponRange.CLOSE:
            return TrollVomitDeclaration(actor,state.round_state.round_number,placement,body)
    return None


def selected_monster_breath(state):
    spec = state.source.battlefield
    turn = state.round_state.active_turn
    if (turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    vomit = _selected_troll_vomit(state)
    if vomit is not None:
        return vomit
    if spec is None or not spec.monster_breaths or state.battlefield is None:
        return None
    declaration = next((row for row in spec.monster_breaths if row.actor_id == turn.actor_id
        and row.round_number == state.round_state.round_number),None)
    if declaration is None:
        return None
    source = _breath_body_and_rule(state,turn.actor_id)
    if source is None:
        return None
    body,rule_id = source
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration != _action(rule_id)):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected,pc_broken_turn_blocked
    from towr.domain.pc_battlefield_models import _zone_distance
    if (active_bilocation_channel(state) is not None or pc_broken_run_selected(state)
            or pc_broken_turn_blocked(state) or not _available_body(state,turn.actor_id)
            or not _available_body(state,body)):
        return None
    for actor in frozenset((turn.actor_id,body)):
        if pc_actor_injury(state,actor).conditions.has(Condition.STAGGERED):
            return None
        burial = pit_burial(state,actor)
        if burial is not None and not burial.monstrosity:
            return None
    spatial = state.battlefield.spatial
    if _zone_distance(spatial.graph,spatial.placement_for(turn.actor_id).zone_id,_zone_id(state,declaration)) > 1:
        return None
    return declaration


def monster_breath_action(state):
    declaration = selected_monster_breath(state)
    if declaration is None:
        return None
    return _action(_breath_rule(state,declaration))


def _breath_rule(state,declaration):
    if type(declaration) is TrollVomitDeclaration:
        return TROLL_VOMIT_RULE_ID
    return _breath_body_and_rule(state,declaration.actor_id)[1]


@dataclass(frozen=True, slots=True)
class PcMonsterBreathProof:
    id: str
    actor_id: str
    declaration: MonsterBreathDeclaration | TrollVomitDeclaration
    rule_id: str
    targets: tuple[tuple[str,BilocationImpactTarget | None], ...]
    previous_round: CombatRoundState
    round_state: CombatRoundState
    receipt: ActionExecutionReceipt

    @property
    def applied_rule_ids(self):
        return (self.rule_id,)


def _zone_targets(state,declaration):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_bilocation_combat import physical_spell_targets,bilocation_body_owners,bilocation_targets_by_placement
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_platter_models import platter_violent_targets
    from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone,pc_pet
    spatial = state.battlefield.spatial
    zone = _zone_id(state,declaration)
    owners = bilocation_body_owners(state)
    bodies = bilocation_targets_by_placement(state)
    targets = []
    for placement in physical_area_targets(state,pc_active_actor_ids(state),origin=declaration.actor_id):
        if area_target_zone(state,placement)!=zone:
            continue
        targets.append((placement,bodies.get(placement)))
        if placement not in owners and pc_pet(state,placement) is None:
            targets.extend((animal,None) for animal in water_physical_subjects(state,placement)[1:]
                if not injury_is_defeated(pc_actor_injury(state,animal)))
    permitted = platter_violent_targets(state,declaration.actor_id,tuple(row[0] for row in targets))
    return tuple(row for row in targets if row[0] in permitted)


def build_monster_breath(state):
    declaration = selected_monster_breath(state)
    if declaration is None:
        raise ValueError('Monster Hazard requires the available source and actual target')
    previous = state.round_state
    turn = previous.active_turn
    rule_id = _breath_rule(state,declaration)
    if len(turn.action_slots) != 1 or turn.action_slots[0].closed or turn.action_slots[0].declaration != _action(rule_id):
        raise ValueError('Monster Hazard requires its actual reserved Improvise slot')
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier = pc_melee_action_id(state,turn.actor_id)+':monster-breath'
    slot = turn.action_slots[0]
    receipt = ActionExecutionReceipt(identifier+':execute',rule_id,identifier,identifier,
        turn.actor_id,previous.round_number,slot.index,slot.declaration)
    after = replace(previous,active_turn=replace(turn,action_slots=(replace(slot,execution=receipt),)))
    targets = (((declaration.placement_id,declaration.body),) if type(declaration) is TrollVomitDeclaration
        else _zone_targets(state,declaration))
    return PcMonsterBreathProof(identifier,turn.actor_id,declaration,rule_id,targets,previous,after,receipt)


def project_monster_breath(state,proof):
    from towr.domain._pc_projection_common import _same
    expected = build_monster_breath(state)
    _same(proof,expected,'Monster Hazard changed its actual source, action or frozen victims')
    return dict(round_state=expected.round_state)


def current_monster_breath(state):
    if state.source.battlefield is None or not state.source.battlefield.monster_breaths:
        from towr.domain.pc_brute_ability_models import actor_brute_source
        turn = state.round_state.active_turn
        source = None if turn is None else actor_brute_source(state,turn.actor_id)
        if source is None or not source.vomit:
            return None
    from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof
    closed = {row.action_id for row in state.history if type(row) is PcWeaponAreaEndProof}
    return next((row for row in state.history if type(row) is PcMonsterBreathProof and row.id not in closed),None)


def next_monster_breath_target(state):
    if state.pending or state.pending_wound is not None:
        return None
    breath = current_monster_breath(state)
    if breath is None:
        return None
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    from towr.domain.injury_models import injury_is_defeated
    used = {row.request.placement_id or row.request.actor_id for row in state.history
        if type(row) is PcWeaponHazardProof and row.request.event_id == breath.id}
    live = frozenset(pc_active_actor_ids(state)) | frozenset(row.snapshot.state.actor_id for row in state.companions
        if any(mount.actor_id == row.rider_id and mount.mounted for mount in state.mounts)
        and not injury_is_defeated(row.snapshot.state.injury))
    from towr.domain.pc_trained_pet_models import physically_present_pets
    live |= frozenset(row.actor_id for row in physically_present_pets(state))
    for placement,body in breath.targets:
        actor = placement if body is None else body.effect.caster_id
        if (placement not in used and actor in live
                and (body is None or frozen_bilocation_body_present(state,body))):
            return breath,placement,actor,body
    return None


def expected_monster_breath_hazard(state):
    from towr.domain.pc_weapon_area_models import _hazard_request,PcWeaponAreaEndProof
    if state.pending or state.pending_wound is not None:
        return None
    breath = current_monster_breath(state)
    if breath is None:
        return None
    target = next_monster_breath_target(state)
    if target is None:
        return PcWeaponAreaEndProof(breath.id)
    _,placement,actor,body=target
    soporific = breath.rule_id == SOPORIFIC_BREATH_RULE_ID
    return _hazard_request(state,actor,breath.id,2 if soporific else 3,breath.rule_id,
        placement_id=placement if body is not None else None,
        skill=Skill.WILLPOWER if breath.rule_id == DESICCATION_BREATH_RULE_ID else Skill.ENDURANCE,
        failure_conditions=(Condition.DRAINED,) if soporific else (),
        repeated_condition_replacements=(RepeatedConditionReplacement(Condition.DRAINED,Condition.DEFENCELESS,
            SOPORIFIC_BREATH_RULE_ID),) if soporific else ())


def monster_breath_disposition(state,request,result):
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_defeat_models import summon_attack_pair,_outcome
    from towr.domain.pc_raise_dead_models import raised_skeleton,skeleton_defeat_decision
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    wound = result.profile_wound
    if (wound is None or not wound.wounds_inflicted or not wound.state.defeated
            or pc_companion(state,request.actor_id) is not None):
        return None
    breath = current_monster_breath(state)
    if breath is None or breath.id != request.event_id:
        raise ValueError('Monster Hazard disposition requires its actual source action')
    actor,target = breath.actor_id,request.actor_id
    if raised_skeleton(state,target) is not None:
        return skeleton_defeat_decision(state,actor,target).disposition
    if summon_attack_pair(state,actor,target):
        return _outcome(state,actor,target)
    return original_unsteady_disposition(state.source,actor,target)

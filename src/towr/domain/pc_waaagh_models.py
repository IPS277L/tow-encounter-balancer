"""An Orc Boss's once-per-battle cry during an actual Attack (GM1.1 VII164/180)."""
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.test_models import QualityModifier, Skill, TestQuality
from towr.domain.turn_models import CombatActionKind, ManoeuvreKind

if TYPE_CHECKING:
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent


WAAAGH_RULE_ID = 'BOOK-GM-GUIDE:1.1:p164:orc-boss:waaagh'
WYVERN_WAAAGH_RULE_ID = 'BOOK-GM-GUIDE:1.1:p180:wyvern-rider:waaagh'


def _support(state, actor):
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    if actor not in pc_npc_actor_ids(state):
        return None
    return actor_npc_support(state,actor)


def _orc_boss_rider(state, actor):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    from towr.domain.pc_mount_models import RiderKind
    if actor in state.source.pc_activation_order:
        return state.source.participant(actor).rider_kind is RiderKind.ORC_BOSS
    if actor not in pc_npc_actor_ids(state):
        return False
    components = pc_actor_npc_snapshot(state,actor).definition.generated_components
    return components is not None and components.rider_kind is RiderKind.ORC_BOSS


def actor_has_boss_ability(state, actor, ability):
    support = _support(state,actor)
    return _orc_boss_rider(state,actor) or support is not None and getattr(support,ability)


def actor_is_orc(state, actor):
    from towr.domain.pc_mount_models import actor_rider_kind,RiderKind
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    source = _support(state,actor)
    return actor_rider_kind(state,actor) in (RiderKind.ORC,RiderKind.ORC_BOSS) or source is not None and (
        source.orc or source.waaagh or source.spellcasting is NpcSpellcastingKind.WEIRDBOY)


def furious_charge_source(source):
    """The admitted component or definition can authorize one extra action per turn."""
    from towr.domain.pc_mount_models import RiderKind
    components = getattr(source,'generated_components',source)
    from towr.domain.npc_roster_models import NpcDefinition
    from towr.domain.npc_support_models import npc_support_source
    support=npc_support_source(source) if type(source) is NpcDefinition else getattr(source,'support',None)
    return (getattr(components,'rider_kind',None) is RiderKind.ORC_BOSS
        or getattr(support,'furious_charge',False))


def _zone(state, actor):
    from towr.domain.pc_actor_models import pc_spatial_actor_id
    if state.battlefield is None:
        # All combatants in the existing non-spatial Close/Short opening
        # occupy its one Zone.
        return None
    placement = pc_spatial_actor_id(state,actor)
    return state.battlefield.spatial.placement_for(placement).zone_id


@dataclass(frozen=True, slots=True)
class PcWaaaghProof:
    actor_id: str
    body_id: str
    round_number: int
    zone_id: str | None
    attack_intent: 'PcAttackWeaponIntent'

    def __post_init__(self):
        from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.body_id)):
            raise TypeError('Waaagh requires exact Boss and physical body identifiers')
        if self.zone_id is not None and (type(self.zone_id) is not str or not self.zone_id.strip()):
            raise TypeError('Waaagh requires the actual Zone or single implicit Zone')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Waaagh requires its actual positive round')
        if type(self.attack_intent) is not PcAttackWeaponIntent:
            raise TypeError('Waaagh requires its actual committed Attack intent')
        replace(self.attack_intent)
        if self.attack_intent.actor_id != self.actor_id or self.attack_intent.attack_skill not in (Skill.MELEE, Skill.BRAWN):
            raise ValueError('Waaagh requires an actual Boss Melee or Brawn Attack')

    @property
    def applied_rule_ids(self):
        return (WAAAGH_RULE_ID,)

    @property
    def id(self):
        return self.attack_intent.action_id + ':waaagh'


def _cry(state, actor):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return next((event for row in reversed(state.history)
        if type(event := pc_melee_proof_event(row)) is PcWaaaghProof and event.actor_id == actor), None)


def pending_waaagh(state):
    turn = state.round_state.active_turn
    if turn is None or not turn.action_slots or turn.action_slots[-1].closed:
        return None
    cry = _cry(state,turn.actor_id)
    if cry is None or cry.round_number != state.round_state.round_number:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    slot = turn.action_slots[-1].index
    action_id = pc_melee_action_id(state,turn.actor_id) + (f':attack{slot}' if slot > 1 else '')
    return cry if cry.attack_intent.action_id == action_id else None


def expected_waaagh(state, *, intent=None):
    """Auto-select the first eligible paid Attack; declaration spends no slot or RNG."""
    turn = state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    actor = turn.actor_id
    if not actor_has_boss_ability(state,actor,'waaagh') or _cry(state,actor) is not None:
        return None
    declaration = turn.action_slots[-1].declaration
    if declaration.kind is not CombatActionKind.ATTACK:
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        if (declaration.kind is not CombatActionKind.MANOEUVRE or declaration.manoeuvre is not ManoeuvreKind.CHARGE
                or current_pc_charge(state,actor) is None):
            return None
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_seance_models import has_spoken_voice
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected, pc_broken_turn_blocked
    if (not _available_body(state,actor) or not has_spoken_voice(state,actor)
            or pc_broken_run_selected(state) or pc_broken_turn_blocked(state)
            or pc_actor_injury(state,actor).conditions.has(Condition.DRAINED)):
        return None
    if intent is None:
        from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
        intent = build_pc_attack_weapon_intent(state)
    if intent.attack_skill not in (Skill.MELEE, Skill.BRAWN):
        return None
    if intent.vehicle_animal is not None:return None
    from towr.domain.pc_platter_models import platter_prevents_violence
    if platter_prevents_violence(state,actor,intent.target_id):
        return None
    if intent.mount_attack:
        from towr.domain.pc_mount_models import mounted_monster_body, CombatMount, _active_mount
        body = mounted_monster_body(state,actor)
        if (_active_mount(state,actor) is not CombatMount.WYVERN or body is None
                or body.snapshot.state.injury.conditions.has(Condition.DRAINED)):
            return None
    from towr.domain.pc_bilocation_combat import portal_physical_body_id
    return PcWaaaghProof(actor,portal_physical_body_id(state,actor),state.round_state.round_number,
        _zone(state,actor),intent)


def waaagh_attack_test(state, owner, test, skill, *, physical_body=None):
    """The active turn, physical Zone and finite cry govern actual attacks only."""
    if skill not in (Skill.MELEE,Skill.BRAWN):
        return test
    turn = state.round_state.active_turn
    if turn is None:
        return test
    boss = turn.actor_id
    if not actor_has_boss_ability(state,boss,'waaagh'):
        return test
    cry = _cry(state,boss)
    if cry is None or cry.round_number != state.round_state.round_number:
        return test
    from towr.domain.pc_actor_models import pc_actor_injury, pc_attached_monstrosity
    from towr.domain.pc_mount_models import CombatMount, _active_mount
    actual = physical_body or owner
    if pc_actor_injury(state,actual).conditions.has(Condition.DRAINED):
        return test
    if physical_body is not None and physical_body != owner:
        from towr.domain.pc_actor_models import pc_companion
        body = pc_companion(state,physical_body)
        eligible = (owner == boss and body is not None and body.rider_id == boss
            and pc_attached_monstrosity(state,physical_body) is not None
            and _active_mount(state,boss) is CombatMount.WYVERN)
        rule = WYVERN_WAAAGH_RULE_ID
    else:
        eligible = actor_is_orc(state,owner) and _zone(state,owner) == cry.zone_id
        rule = WAAAGH_RULE_ID
    if not eligible:
        return test
    quality = QualityModifier(rule,TestQuality.GLORIOUS)
    return replace(test,quality_modifiers=tuple(dict.fromkeys((*test.quality_modifiers,quality))))


def build_furious_charge_slot(state):
    """One follow-up action from the first successful strike in a real Charge series."""
    from towr.domain.attack_models import AttackOutcome
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_action_id, pc_melee_proof_event
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.turn_models import (
        ActionSlotGrant, CombatActionDeclaration, CombatActionSlotRequest,
        FuriousChargeGrant, FURIOUS_CHARGE_RULE_ID,
    )
    turn = state.round_state.active_turn
    if (turn is None or len(turn.action_slots) != 1 or not turn.action_slots[0].executed
            or turn.action_slots[0].declaration.manoeuvre is not ManoeuvreKind.CHARGE
            or not state.live_party or not state.live_enemies
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    actor = turn.actor_id
    if (not actor_has_boss_ability(state,actor,'furious_charge') or not _available_body(state,actor)
            or pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)):
        return None
    from towr.domain.pc_apparition_models import apparition_fleeing
    if apparition_fleeing(state,actor):
        return None
    receipt = turn.action_slots[0].execution
    if receipt.executor_rule_id != 'RULE-COMBAT-004:attack-action-execution':
        return None
    successful = None
    for row in state.history:
        proof = pc_melee_proof_event(row)
        if (type(proof) is PcAttackProof and proof.execution.slot.execution == receipt
                and proof.request.charge_movement is not None):
            resolution = proof.execution.resolution
        elif (type(proof) is PcImmediateStrikeProof and type(proof.request.decision) is MonstrosityStrikeGrant
                and proof.request.grant.source_execution == receipt):
            resolution = proof.resolution
        else:
            continue
        if resolution.attack.outcome is AttackOutcome.HIT:
            successful = proof
            break
    if successful is None:
        return None
    chosen = _furious_charge_target(state,actor,successful.request.target_id)
    if chosen is None:
        return None
    target, mount_attack = chosen
    identifier = pc_melee_action_id(state,actor) + ':attack2:reserve'
    grant = FuriousChargeGrant(actor,state.round_state.round_number,identifier,receipt,
        successful.request.id,successful.request.target_id,target,mount_attack)
    return CombatActionSlotRequest(identifier,state.round_state,actor,
        CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,
        FURIOUS_CHARGE_RULE_ID,furious_charge=grant)


def _furious_charge_target(state, actor, previous_target):
    from towr.domain.pc_battlefield_movement_models import _enemies, pc_battlefield_attack_available
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile, pc_attack_skill
    from towr.domain.pc_mount_models import mounted_monster_body
    from towr.domain.pc_mount_attack_models import mounted_monster_natural_available, available_pc_attack_mount
    from towr.domain.pc_mounted_monster_target_models import declared_mounted_monster_target
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_shallya_target_models import pc_shallya_preferred_targets
    skill = (pc_attack_skill(state,actor) if actor in state.source.pc_activation_order
        else pc_selected_npc_attack_profile(state,actor).skill)
    body = mounted_monster_body(state,actor) if available_pc_attack_mount(state,actor) is not None else None
    prone = pc_actor_injury(state,actor).conditions.has(Condition.PRONE)
    choices = []
    for candidate in _enemies(state,actor):
        target = declared_mounted_monster_target(state,actor,candidate)
        if (target == previous_target or pc_enemy_range(state,actor,target) is not RangedWeaponRange.CLOSE
                or platter_prevents_violence(state,actor,target)):
            continue
        if (not prone and skill in (Skill.MELEE,Skill.BRAWN)
                and pc_battlefield_attack_available(state,actor,target) and oath_allows_attack(state,actor,skill)):
            choices.append((target,False))
        elif body is not None and any(mounted_monster_natural_available(state,actor,target,row,body=body)
                for row in body.snapshot.definition.attacks):
            choices.append((target,True))
    preferred = pc_shallya_preferred_targets(state,actor,tuple(target for target,_ in choices))
    return next((row for row in choices if row[0] in preferred),None)

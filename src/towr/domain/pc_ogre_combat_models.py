"""One actual Ogre's paid second Attack after a successful Rough Shove Charge."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.attack_models import AttackOutcome
from towr.domain.condition_models import Condition
from towr.domain.ogre_models import OGRE_CHARGE_RULE_ID,ogre_source
from towr.domain.turn_models import ActionSlotGrant,CombatActionDeclaration,CombatActionKind,CombatActionSlotRequest,ManoeuvreKind
from towr.domain.weapon_use_models import WeaponUse

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcAttackProof


@dataclass(frozen=True,slots=True)
class OgreChargeGrant:
    first:PcAttackProof
    target_id:str
    slot_request_id:str
    weapon:WeaponUse

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain._pc_attack_evidence import _canonical_attack
        from towr.rules.attack_action_execution import _complete_attack_action,_validate_attack_action_slot
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID,OGRE_THROW_RULE_ID
        if type(self.first) is not PcAttackProof or type(self.weapon) is not WeaponUse:
            raise TypeError('Ogre Charge requires its real Rough Shove and physical weapon')
        request,execution=self.first.request,self.first.execution
        attack=request.kernel_request.attack
        if (request.charge_movement is None or request.slot_index!=1 or request.mount_attacker is not None
                or getattr(attack.impact_spec,'rule_id',None) not in (OGRE_SHOVE_RULE_ID,OGRE_THROW_RULE_ID)
                or execution.resolution.attack.outcome is not AttackOutcome.HIT
                or self.weapon.actor_id!=request.actor_id or self.weapon.primary is None
                or type(self.target_id) is not str or not self.target_id.strip() or self.target_id==request.actor_id
                or type(self.slot_request_id) is not str or not self.slot_request_id.endswith(':attack2:reserve')):
            raise ValueError('Ogre Charge needs its actual successful Rough Shove Charge and a different weapon')
        replace(self.weapon)
        _validate_attack_action_slot(request)
        _canonical_attack(attack,execution.resolution.attack)
        if not _same(execution,_complete_attack_action(request,execution.resolution)):
            raise ValueError('Ogre Charge first Attack is detached from its actual execution')

    @property
    def actor_id(self):return self.first.request.actor_id
    @property
    def round_number(self):return self.first.request.state.round_number
    @property
    def first_execution(self):return self.first.execution.slot.execution
    @property
    def first_target_id(self):return self.first.request.target_id
    @property
    def rule_id(self):return OGRE_CHARGE_RULE_ID
    @property
    def mount_attack(self):return False


def build_ogre_charge_slot(state):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_action_id,pc_melee_proof_event
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID,OGRE_THROW_RULE_ID
    turn=state.round_state.active_turn
    if (turn is None or turn.actor_id in state.source.pc_activation_order or len(turn.action_slots)!=1
            or not turn.action_slots[0].executed or turn.action_slots[0].declaration.manoeuvre is not ManoeuvreKind.CHARGE
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):return None
    actor=turn.actor_id
    if (not ogre_source(pc_actor_npc_snapshot(state,actor).definition) or not _available_body(state,actor)
            or pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)):return None
    first=next((event for row in reversed(state.history) if type(event:=pc_melee_proof_event(row)) is PcAttackProof
        and event.execution.slot.execution==turn.action_slots[0].execution),None)
    if (first is None or first.execution.resolution.attack.outcome is not AttackOutcome.HIT
            or getattr(first.request.kernel_request.attack.impact_spec,'rule_id',None) not in (OGRE_SHOVE_RULE_ID,OGRE_THROW_RULE_ID)):
        return None
    # The physical weapon remains readied during the natural Shove. Do not
    # conjure another item or a new free equip action after the first Attack.
    for target in _enemies(state,actor):
        use=npc_attack_weapon_use(state,actor,target)
        if use is None or use.primary is None or platter_prevents_violence(state,actor,target) or not oath_allows_attack(state,actor,use.skill,weapon_use=use):continue
        from towr.domain.pc_short_opening_models import pc_enemy_range,pc_has_close_enemy
        from towr.domain.pc_morr_body_models import morr_strength
        from towr.domain.weapon_range_models import WeaponRangeContext,assess_weapon_attack_range
        from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon,npc_ranged_is_loaded
        from towr.domain.pc_scene_feature_models import scene_attack_visibility
        visibility=scene_attack_visibility(state,actor,target,use.skill)
        if visibility.column_blocks_attack:continue
        if not assess_weapon_attack_range(use.kind,WeaponRangeContext(pc_enemy_range(state,actor,target),
                strength=morr_strength(state,actor),has_enemy_in_close_range=pc_has_close_enemy(state,actor),
                gm_shooting_maximum=None if state.battlefield is None else state.source.battlefield.two_handed_max_range,
                target_visible=visibility.visible)).allowed:
            continue
        shooting=pc_npc_ranged_weapon(state,actor)
        if shooting is not None and not npc_ranged_is_loaded(shooting):continue
        identifier=pc_melee_action_id(state,actor)+':attack2:reserve'
        grant=OgreChargeGrant(first,target,identifier,use)
        return CombatActionSlotRequest(identifier,state.round_state,actor,
            CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,grant.rule_id,furious_charge=grant)
    return None

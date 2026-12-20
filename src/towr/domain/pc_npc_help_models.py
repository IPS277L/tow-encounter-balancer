"""Named physical NPC Help bound to a later Melee or permitted Shooting Test."""
from dataclasses import dataclass,replace

from towr.domain.automatic_help_models import AutomaticHelpEffectKind
from towr.domain.condition_models import Condition
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.pc_raise_dead_models import SKELETON_HORDE, raised_skeleton
from towr.domain.test_models import Skill


PEASANT_HELP_RULE_ID='RULE-PROFILE-TALABEC-001:torches-and-pitchforks'
MILITIA_HELP_RULE_ID='RULE-PROFILE-IMPERIAL-001:strength-in-numbers'
HORDE_HELP_RULE_ID='RULE-PROFILE-GREENSKIN-001:horde'
WAAAGH_HELP_RULE_ID='RULE-PROFILE-GREENSKIN-004:power-of-the-waaagh'
CULTIST_HELP_RULE_ID='RULE-PROFILE-IMPERIAL-005:torches-and-pitchforks'
_HELP_RULE_IDS=(PEASANT_HELP_RULE_ID,MILITIA_HELP_RULE_ID,HORDE_HELP_RULE_ID,WAAAGH_HELP_RULE_ID,
    CULTIST_HELP_RULE_ID,SKELETON_HORDE)


@dataclass(frozen=True,slots=True)
class PcNpcHelpPolicy:
    helper_id: str
    beneficiary_id: str

    def __post_init__(self):
        for value in (self.helper_id,self.beneficiary_id):
            if type(value) is not str or not value.strip():
                raise TypeError('NPC Help actor IDs must be exact nonempty strings')
        if self.helper_id==self.beneficiary_id:
            raise ValueError('NPC cannot Help itself')


def pc_npc_automatic_help_rule(definition) -> str | None:
    validate_pc_book_npc_definition(definition)
    if definition.id=='pc-book-npc:empire_peasant':return PEASANT_HELP_RULE_ID
    if definition.id=='pc-book-npc:free_company_militia_blades':return MILITIA_HELP_RULE_ID
    if definition.id=='pc-book-npc:sigmarite_cultist_warhammer':return CULTIST_HELP_RULE_ID
    if definition.id in ('pc-book-npc:goblin_warrior_spear','pc-book-npc:night_goblin_spear','pc-book-npc:night_goblin_net_spear'):
        return HORDE_HELP_RULE_ID
    if definition.id in ('pc-book-npc:orc_boy_choppas','pc-book-npc:big_un_choppas',
            'pc-book-npc:orc_boy_spear_shield','pc-book-npc:big_un_spear_shield',
            'pc-book-npc:orc_boy_spear','pc-book-npc:big_un_spear'):
        return WAAAGH_HELP_RULE_ID
    return None


def pc_npc_automatic_help_effect(definition) -> AutomaticHelpEffectKind:
    rule=pc_npc_automatic_help_rule(definition)
    if rule is None:
        raise ValueError('NPC has no admitted automatic Help ability')
    return (AutomaticHelpEffectKind.FREE_SUCCESS if rule==WAAAGH_HELP_RULE_ID
        else AutomaticHelpEffectKind.BONUS_DIE_BEYOND_CAP)


def pc_npc_help_supports_skill(definition,skill: Skill) -> bool:
    rule = pc_npc_automatic_help_rule(definition)
    return rule is not None and (skill is Skill.MELEE
        or skill is Skill.SHOOTING and rule in (MILITIA_HELP_RULE_ID,HORDE_HELP_RULE_ID))


def validate_pc_npc_help_policies(source) -> None:
    if type(source.npc_help_policies) is not tuple:
        raise TypeError('NPC Help policies require a canonical tuple')
    helpers=[]
    recipients=[]
    for policy in source.npc_help_policies:
        if type(policy) is not PcNpcHelpPolicy:
            raise TypeError('NPC Help policy must be its exact typed pair')
        replace(policy)
        if (policy.helper_id not in source.npc_activation_order
                or policy.beneficiary_id not in source.npc_activation_order):
            raise ValueError('NPC Help must name two opposition actors in the source')
        from towr.domain.turn_models import CombatSide
        side=source.enemy(policy.helper_id).state.side
        if source.enemy(policy.beneficiary_id).state.side is not side:
            raise ValueError('NPC Help requires actors on the same side')
        if pc_npc_automatic_help_rule(source.enemy(policy.helper_id).definition) is None:
            raise ValueError('NPC Help requires an admitted canonical automatic Help ability')
        if not pc_npc_help_supports_skill(source.enemy(policy.helper_id).definition,
                source.enemy(policy.beneficiary_id).definition.attacks[0].skill):
            raise ValueError('NPC Help ability does not support the beneficiary attack Skill')
        order=source.player_activation_order if side is CombatSide.PLAYERS_AND_ALLIES else source.enemy_activation_order
        if order.index(policy.helper_id)>=order.index(policy.beneficiary_id):
            raise ValueError('NPC Help recipient must activate later in the same round')
        helpers.append(policy.helper_id)
        recipients.append(policy.beneficiary_id)
    if len(set(helpers))!=len(helpers):
        raise ValueError('each NPC helper requires one named recipient')
    if set(helpers)&set(recipients):
        raise ValueError('NPC Help chains are outside this policy')


def pc_npc_help_beneficiary(state) -> str | None:
    turn=state.round_state.active_turn
    if turn is None:return None
    actor=turn.actor_id
    if raised_skeleton(state,actor) is not None:
        return _skeleton_help_beneficiary(state,actor)
    policy=next((p for p in state.source.npc_help_policies if p.helper_id==actor),None)
    if policy is None:return None
    helper=state.enemy(actor).state.injury
    from towr.domain.injury_models import injury_is_defeated
    if injury_is_defeated(helper) or actor in state.exited_npc_ids or any(helper.conditions.has(c) for c in
            (Condition.DEAFENED,Condition.DEFENCELESS,Condition.BROKEN)):
        return None
    recipient=state.enemy(policy.beneficiary_id).state.injury
    unavailable=(*state.round_state.completed_turn_entity_ids,*state.round_state.excluded_turn_entity_ids,
        *state.exited_npc_ids)
    if (injury_is_defeated(recipient) or policy.beneficiary_id in unavailable
            or any(recipient.conditions.has(c) for c in (Condition.DEFENCELESS,Condition.BROKEN))):
        return None
    from towr.domain.pc_flagellant_models import pc_flagellant_recover_selected
    if pc_flagellant_recover_selected(state, policy.beneficiary_id):
        return None
    if (recipient.conditions.has(Condition.DRAINED)
            and pc_npc_automatic_help_effect(state.enemy(actor).definition)
                is AutomaticHelpEffectKind.BONUS_DIE_BEYOND_CAP):
        return None
    from towr.domain.pc_net_models import selected_pc_npc_net_attack
    if selected_pc_npc_net_attack(state,policy.beneficiary_id)=='weighted_net':
        return None
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
    weapon = pc_npc_ranged_weapon(state,policy.beneficiary_id)
    from towr.domain.reload_models import ranged_weapon_is_loaded
    if weapon is not None and not ranged_weapon_is_loaded(weapon):
        return None  # The named actor will Reload, not make this round's Attack Test.
    return policy.beneficiary_id


def _skeleton_help_beneficiary(state,actor):
    from towr.domain.pc_battlefield_movement_models import _enemies, pc_battlefield_attack_available
    from towr.domain.pc_help_models import help_side_order
    from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile
    from towr.domain.pc_raise_dead_models import skeleton_order_targets
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    targets = _enemies(state,actor)
    if (not targets or any(pc_battlefield_attack_available(state,actor,target) for target in targets)
            or any(pc_actor_injury(state,actor).conditions.has(condition)
                for condition in (Condition.DEAFENED, Condition.DEFENCELESS, Condition.BROKEN))):
        return None
    order=help_side_order(state,actor)
    if actor not in order:
        return None
    clock=state.round_state
    eligible={row.entity_id for row in clock.participants}-set(
        (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids))
    for ally in order[order.index(actor)+1:]:
        if (ally not in eligible or battlefield_range(state.battlefield,actor,ally) is not RangedWeaponRange.CLOSE
                or any(pc_actor_injury(state,ally).conditions.has(condition)
                    for condition in (Condition.DRAINED,Condition.BROKEN,Condition.DEFENCELESS))):
            continue
        skill=pc_attack_skill(state,ally) if ally in state.source.pc_activation_order else pc_selected_npc_attack_profile(state,ally).skill
        if (skill in (Skill.BRAWN,Skill.MELEE,Skill.SHOOTING,Skill.THROWING)
                and any(pc_battlefield_attack_available(state,ally,target)
                    for target in skeleton_order_targets(state,ally,targets))):
            return ally
    return None


def build_pc_npc_help_action(state):
    from towr.domain.automatic_help_models import AutomaticHelpActionRequest
    from towr.domain.pc_melee_result_models import pc_attack_skill,pc_melee_action_id,pc_selected_npc_attack_profile
    beneficiary=pc_npc_help_beneficiary(state)
    if beneficiary is None:
        raise ValueError('the named NPC Help policy has no eligible future attacker')
    actor=state.round_state.active_turn.actor_id
    horde=raised_skeleton(state,actor) is not None
    skill=(pc_attack_skill(state,beneficiary) if beneficiary in state.source.pc_activation_order
        else pc_selected_npc_attack_profile(state,beneficiary).skill)
    return AutomaticHelpActionRequest(pc_melee_action_id(state,actor)+':npc-help:execute',state.round_state,
        actor,state.enemy(actor).state.injury.conditions,beneficiary,
        pc_melee_action_id(state,beneficiary)+':attack',1,skill,
        SKELETON_HORDE if horde else pc_npc_automatic_help_rule(state.enemy(actor).definition),
        AutomaticHelpEffectKind.BONUS_DIE_BEYOND_CAP if horde else pc_npc_automatic_help_effect(state.enemy(actor).definition))


def build_pc_npc_attack_help(state,actor,test,*,skill=None):
    if not state.source.npc_help_policies and not state.reinforcements:return test,()
    from towr.domain.pc_melee_result_models import PcNpcHelpProof,pc_attack_skill,pc_selected_npc_attack_profile
    from towr.domain.automatic_help_models import (AutomaticHelpBonusApplicationRequest,
        AutomaticHelpBonusApplicationResult,_expected_automatic_help_application)
    if skill is None:
        skill = (pc_attack_skill(state,actor) if actor in state.source.pc_activation_order
            else pc_selected_npc_attack_profile(state,actor).skill)
    applications=[]
    for proof in state.history:
        if type(proof) is not PcNpcHelpProof:continue
        execution=proof.execution
        bonus=execution.bonus
        if (bonus.beneficiary_id!=actor or bonus.beneficiary_test_id!=test.id
                or bonus.beneficiary_skill is not skill):continue
        request=AutomaticHelpBonusApplicationRequest(test.id+':apply:'+execution.request_id,
            execution,actor,skill,test)
        updated,modifier=_expected_automatic_help_application(request)
        application=AutomaticHelpBonusApplicationResult(request.id,request,updated,modifier,
            (execution.source_request.rule_id,bonus.rule_id))
        applications.append(application)
        test=updated
    from towr.domain.pc_actor_models import pc_actor_injury
    if applications and pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        test=replace(test,dice_modifiers=tuple(m for m in test.dice_modifiers if m.amount<=0))
    return test,tuple(applications)


def pc_npc_attack_help_applications(state,attack,*,actor_id=None):
    turn=state.round_state.active_turn
    actor=actor_id if actor_id is not None else None if turn is None else turn.actor_id
    if actor is None or not state.source.npc_help_policies and not state.reinforcements:return ()
    from towr.domain.pc_mount_attack_models import pc_uses_mount_attack
    if pc_uses_mount_attack(state,actor):return ()
    from towr.domain.pc_net_models import is_net_impact
    if is_net_impact(attack.impact_spec):return ()
    test=attack.attacker_test
    base=replace(test,dice_modifiers=tuple(m for m in test.dice_modifiers
        if m.rule_id not in _HELP_RULE_IDS),success_modifiers=tuple(m for m in test.success_modifiers
        if m.rule_id not in _HELP_RULE_IDS))
    return build_pc_npc_attack_help(state,actor,base)[1]

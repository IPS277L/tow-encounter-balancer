"""Named physical NPC Help bound to a later Melee or permitted Shooting Test."""
from dataclasses import dataclass,replace

from towr.domain.automatic_help_models import AutomaticHelpEffectKind
from towr.domain.condition_models import Condition
from towr.domain.pc_raise_dead_models import SKELETON_HORDE, raised_skeleton
from towr.domain.npc_support_models import AutomaticHelpAbility, npc_support_source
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
    support = npc_support_source(definition)
    ability = None if support is None else support.automatic_help
    if ability is AutomaticHelpAbility.TORCHES_AND_PITCHFORKS:
        return CULTIST_HELP_RULE_ID if definition.id == 'pc-book-npc:sigmarite_cultist_warhammer' else PEASANT_HELP_RULE_ID
    if ability is AutomaticHelpAbility.STRENGTH_IN_NUMBERS:
        return MILITIA_HELP_RULE_ID
    if ability is AutomaticHelpAbility.HORDE:
        return SKELETON_HORDE if definition.id.startswith('skeleton-warrior:') else HORDE_HELP_RULE_ID
    if ability is AutomaticHelpAbility.POWER_OF_THE_WAAAGH:
        return WAAAGH_HELP_RULE_ID
    return None


def pc_npc_automatic_help_effect(definition) -> AutomaticHelpEffectKind:
    support = npc_support_source(definition)
    if support is None or support.automatic_help is None:
        raise ValueError('NPC has no admitted automatic Help ability')
    return support.automatic_help.effect


def pc_npc_help_supports_skill(definition,skill: Skill) -> bool:
    support = npc_support_source(definition)
    return support is not None and support.automatic_help is not None and support.automatic_help.supports_skill(skill)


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
                or policy.beneficiary_id not in (*source.npc_activation_order,*source.pc_activation_order)):
            raise ValueError('NPC Help must name two actors of the actual source')
        from towr.domain.turn_models import CombatSide
        side=source.enemy(policy.helper_id).state.side
        pc = policy.beneficiary_id in source.pc_activation_order
        recipient_side = CombatSide.PLAYERS_AND_ALLIES if pc else source.enemy(policy.beneficiary_id).state.side
        if recipient_side is not side:
            raise ValueError('NPC Help requires actors on the same side')
        if pc_npc_automatic_help_rule(source.enemy(policy.helper_id).definition) is None:
            raise ValueError('NPC Help requires an admitted canonical automatic Help ability')
        from towr.domain.weapon_catalog import weapon_profile
        skill = (weapon_profile(source.participant(policy.beneficiary_id).pc.weapon).skill if pc else
            source.enemy(policy.beneficiary_id).definition.attacks[0].skill)
        if not pc_npc_help_supports_skill(source.enemy(policy.helper_id).definition,skill):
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
    return automatic_help_choice(state,actor)


def _help_source(state,actor):
    original=next((row.definition for row in state.source.npc_sources if row.state.actor_id==actor),None)
    if original is None:
        original=next((row.source.initial_snapshot.definition for row in state.reinforcements
            if row.source.actor_id==actor),None)
    return original if original is not None and pc_npc_automatic_help_rule(original) is not None else None


def _within_help_range(state,actor,recipient,definition):
    if state.battlefield is None:
        return True
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    distance = battlefield_range(state.battlefield,actor,recipient)
    # Other cards do not specify a universal distance. A same-Zone ally can
    # participate in the common support tactic. Militia has an explicit Medium.
    maximum = RangedWeaponRange.MEDIUM if pc_npc_automatic_help_rule(definition) == MILITIA_HELP_RULE_ID else RangedWeaponRange.SHORT
    return tuple(RangedWeaponRange).index(distance) <= tuple(RangedWeaponRange).index(maximum)


def _help_eligible(state,actor,recipient,definition):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_help_models import help_side_order,_help_turn_eligible,help_recipient_attack
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_mount_attack_models import pc_uses_mount_attack
    helper = pc_actor_injury(state,actor)
    order = help_side_order(state,actor)
    if (actor not in order or recipient not in order or order.index(actor)>=order.index(recipient)
            or not _help_turn_eligible(state,actor) or not _help_turn_eligible(state,recipient)
            or pc_uses_mount_attack(state,recipient) or not _within_help_range(state,actor,recipient,definition)):
        return None
    if injury_is_defeated(helper) or actor in state.exited_npc_ids or any(helper.conditions.has(c) for c in
            (Condition.DEAFENED,Condition.DEFENCELESS,Condition.BROKEN)):
        return None
    injury=pc_actor_injury(state,recipient)
    unavailable=(*state.round_state.completed_turn_entity_ids,*state.round_state.excluded_turn_entity_ids,
        *state.exited_npc_ids)
    if (injury_is_defeated(injury) or recipient in unavailable
            or any(injury.conditions.has(c) for c in (Condition.DEFENCELESS,Condition.BROKEN))):
        return None
    if (injury.conditions.has(Condition.DRAINED)
            and pc_npc_automatic_help_effect(definition) is AutomaticHelpEffectKind.BONUS_DIE_BEYOND_CAP):
        return None
    if recipient not in state.source.pc_activation_order:
        from towr.domain.pc_flagellant_models import pc_flagellant_recover_selected
        from towr.domain.pc_net_models import selected_pc_npc_net_attack
        if pc_flagellant_recover_selected(state,recipient) or (recipient in state.source.npc_activation_order
                and selected_pc_npc_net_attack(state,recipient)=='weighted_net'):
            return None
    selected = help_recipient_attack(state,recipient)
    if selected is None or not pc_npc_help_supports_skill(definition,selected[1]):
        return None
    if state.battlefield is not None:
        from towr.domain.pc_battlefield_movement_models import _enemies,pc_battlefield_attack_available
        view=selected[0]
        if not any(pc_battlefield_attack_available(view,recipient,target) for target in _enemies(view,recipient)):
            return None
    return selected


def automatic_help_choice(state,actor):
    from towr.domain._pc_runtime_frame import pc_owned_query
    return pc_owned_query(state,'npc-automatic-help',(actor,),lambda:_automatic_help_in_operation(state,actor))


def _automatic_help_in_operation(state,actor):
    from towr.domain.pc_actor_models import _actor_query_tactics
    memo=_actor_query_tactics.get()
    key=('npc-automatic-help',id(state),actor)
    if memo is not None and key in memo:
        actual,choice=memo[key]
        if actual is state:return choice
    choice=_automatic_help_choice(state,actor)
    if memo is not None:memo[key]=(state,choice)
    return choice


def _automatic_help_choice(state,actor):
    definition = _help_source(state,actor)
    if definition is None:
        return None
    if raised_skeleton(state,actor) is not None:
        return _skeleton_help_beneficiary(state,actor)
    policy=next((p for p in state.source.npc_help_policies if p.helper_id==actor),None)
    if policy is not None:
        return policy.beneficiary_id if _help_eligible(state,actor,policy.beneficiary_id,definition) is not None else None
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    if pc_npc_creature_source(state,actor) is None:
        return None
    from towr.domain.pc_help_models import help_side_order,_help_turn_eligible
    from towr.domain.pc_npc_weapon_inventory import _utility
    from towr.domain.pc_ranged_advice import pc_attack_value
    from towr.domain.pc_npc_normal_help_models import npc_normal_help_choice
    # A paid preceding bonus is evidence of an intended Attack on this turn.
    # Preserve it in the forecast rather than choosing an avoidable Help chain.
    if has_incoming_automatic_help(state,actor):
        return None
    order=help_side_order(state,actor)
    if actor not in order or not _help_turn_eligible(state,actor):
        return None
    own=max(0.,_utility(state,actor))
    best,recipient=own,None
    rule=pc_npc_automatic_help_rule(definition)
    effect=pc_npc_automatic_help_effect(definition)
    choice=(rule,effect)
    for ally in order[order.index(actor)+1:]:
        selected=_help_eligible(state,actor,ally,definition)
        if selected is None:
            continue
        view,_,_,_=selected
        if ally not in state.source.pc_activation_order and (
                automatic_help_choice(state,ally) is not None or npc_normal_help_choice(state,ally) is not None):
            continue
        if ally in state.source.pc_activation_order:
            before=pc_attack_value(view,ally)[0]
            after=pc_attack_value(view,ally,automatic_help=choice)[0]
        else:
            before=_utility(view,ally)
            after=_utility(view,ally,automatic_help=choice)
        value=after-max(0.,before)
        if value>best+1e-12:
            best,recipient=value,ally
    return recipient


def has_incoming_automatic_help(state,actor):
    from towr.domain.pc_melee_result_models import PcNpcHelpProof,pc_melee_action_id
    intended = pc_melee_action_id(state,actor)+':attack'
    return any(type(proof) is PcNpcHelpProof and proof.execution.bonus.beneficiary_id == actor
        and proof.execution.bonus.beneficiary_test_id == intended for proof in state.history)


def forecast_automatic_help(state,actor,skill,test,choice=None):
    """Use actual paid bonuses plus one prospective innate modifier in advice."""
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.test_models import DiceModifier,SuccessModifier
    actual=test
    if has_incoming_automatic_help(state,actor):
        actual=replace(test,id=pc_melee_action_id(state,actor)+':attack')
        actual,_=build_pc_npc_attack_help(state,actor,actual,skill=skill)
        actual=replace(actual,id=test.id)
    if choice is None:
        return actual
    rule,effect=choice
    if effect is AutomaticHelpEffectKind.FREE_SUCCESS:
        return replace(actual,success_modifiers=(*actual.success_modifiers,SuccessModifier(rule,1)))
    if pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        return actual
    return replace(actual,dice_modifiers=(*actual.dice_modifiers,DiceModifier(rule,1,True)))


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
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    beneficiary=pc_npc_help_beneficiary(state)
    if beneficiary is None:
        raise ValueError('the named NPC Help policy has no eligible future attacker')
    actor=state.round_state.active_turn.actor_id
    from towr.domain.pc_help_models import help_recipient_attack
    selected=help_recipient_attack(state,beneficiary)
    if selected is None:
        raise ValueError('automatic Help requires the actual upcoming Attack Test')
    skill=selected[1]
    return AutomaticHelpActionRequest(pc_melee_action_id(state,actor)+':npc-help:execute',state.round_state,
        actor,state.enemy(actor).state.injury.conditions,beneficiary,
        pc_melee_action_id(state,beneficiary)+':attack',1,skill,
        pc_npc_automatic_help_rule(state.enemy(actor).definition),
        pc_npc_automatic_help_effect(state.enemy(actor).definition))


def build_pc_npc_attack_help(state,actor,test,*,skill=None):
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
    if actor is None:return ()
    from towr.domain.pc_mount_attack_models import pc_uses_mount_attack
    if pc_uses_mount_attack(state,actor):return ()
    from towr.domain.pc_net_models import is_net_impact
    if is_net_impact(attack.impact_spec):return ()
    test=attack.attacker_test
    base=replace(test,dice_modifiers=tuple(m for m in test.dice_modifiers
        if m.rule_id not in _HELP_RULE_IDS),success_modifiers=tuple(m for m in test.success_modifiers
        if m.rule_id not in _HELP_RULE_IDS))
    return build_pc_npc_attack_help(state,actor,base)[1]

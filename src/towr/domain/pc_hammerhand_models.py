"""Source-bound Hammerhand impacts shared by PC and generated NPC attacks.

PG1.4 VIII163 replaces Unarmed Staggered with S+Potency Damage. GM1.1
VII128 explicitly confirms that the same spell makes Unarmed Attacks magical.
The existing Unarmed abstraction chooses no limb or new hand prerequisite.
"""
from dataclasses import replace

from towr.domain.attack_models import DamageImpactSpec, DamageProfile, ResilienceProfile
from towr.domain.brawn_impact_models import BrawnAttackEffect
from towr.domain.magic_models import SpellEffectApplicationRequest
from towr.domain.test_models import Skill
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_use_models import WeaponUse


HAMMERHAND_RULE_ID = 'RULE-SPELL:hammerhand'


def validate_hammerhand_effect(effect, actor_id, use):
    """Validate the full spell source and its actual itemless Brawn recipient."""
    if type(effect) is not SpellEffectApplicationRequest:
        raise TypeError('Hammerhand requires its full actual spell effect source')
    replace(effect)
    if (effect.spell_rule_id != HAMMERHAND_RULE_ID or effect.lore_id != 'battle_magic'
            or effect.caster_id != actor_id or effect.target_id != actor_id):
        raise ValueError('Hammerhand must retain its real self-targeted Battle Magic source')
    if type(use) is not WeaponUse:
        raise TypeError('Hammerhand requires the actual frozen Unarmed use')
    replace(use)
    if (use.actor_id != actor_id or use.kind is not WeaponKind.UNARMED
            or use.skill is not Skill.BRAWN or use.item_ids):
        raise ValueError('Hammerhand replaces only the actual itemless Unarmed Brawn impact')


def selected_hammerhand_effect(state, actor_id, use, *, brawn_effect=BrawnAttackEffect.STAGGER):
    """Read the native active effect; displacement remains a distinct choice."""
    if type(brawn_effect) is not BrawnAttackEffect:
        raise TypeError('Hammerhand needs the actual selected Brawn effect')
    if (brawn_effect is not BrawnAttackEffect.STAGGER or type(use) is not WeaponUse
            or use.kind is not WeaponKind.UNARMED):
        return None
    from towr.domain.pc_ongoing_spell_models import active_hammerhand_effect
    effect = active_hammerhand_effect(state, actor_id)
    if effect is not None:
        validate_hammerhand_effect(effect, actor_id, use)
    return effect


def hammerhand_impact(effect, actor_id, use, strength, resilience):
    """Prepare magical S+Potency, preserving the normal success multiplier."""
    validate_hammerhand_effect(effect, actor_id, use)
    if type(strength) is not int or strength < 0:
        raise TypeError('Hammerhand needs the actual nonnegative Strength')
    if type(resilience) is not ResilienceProfile:
        raise TypeError('Hammerhand needs the actual full target Resilience')
    replace(resilience)
    return DamageImpactSpec(DamageProfile(strength + effect.potency), resilience,
        magical_source=True)


def hammerhand_cast_value(state, actor, potency) -> float:
    """Bounded benefit of future Unarmed attacks, without casting or rolling.

    Compare the actual current Brawn/protection distributions with the printed
    replacement Damage. Keep current targets and Conditions; forecast at most
    two future own turns, bounded by effective Duration and remaining rounds.
    Casting's action cost and magical risk belong to the caller's comparison.
    """
    if type(potency) is not int:
        raise TypeError('Hammerhand advice requires an integer proposed Potency')
    if potency < 1:
        return 0.0
    from towr.domain.pc_ongoing_spell_models import active_hammerhand_effect
    if active_hammerhand_effect(state, actor) is not None:
        return 0.0
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.condition_models import Condition
    from towr.domain.injury_models import injury_is_defeated
    injury=pc_actor_injury(state,actor)
    if injury_is_defeated(injury) or injury.conditions.has(Condition.DEFENCELESS):
        return 0.0
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
        from towr.domain.pc_potion_models import pc_effective_definition
        if state.source.participant(actor).pc.brawn is None:
            return 0.0
        use=pc_attack_weapon_use(state,actor)
        strength=pc_effective_definition(state,actor).strength
    else:
        from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
        components=state.enemy(actor).definition.generated_components
        if components is None or components.brawn is None:
            return 0.0
        use=npc_attack_weapon_use(state,actor)
        from towr.domain.pc_npc_potion_models import npc_potion_bonus
        strength=components.strength+npc_potion_bonus(state,actor,'strength')
    if (type(use) is not WeaponUse or use.kind is not WeaponKind.UNARMED
            or use.skill is not Skill.BRAWN or use.item_ids):
        return 0.0
    from towr.domain.pc_magic_models import _magic_potency_modifiers
    from towr.domain.magic_models import SpellPotencyRequest
    from towr.rules.spell_potency_resolution import resolve_spell_potency
    effective=resolve_spell_potency(SpellPotencyRequest('tactics:hammerhand:potency:'+actor,
        HAMMERHAND_RULE_ID,actor,potency,_magic_potency_modifiers(state,actor))).effective_potency
    turns=min(2,effective,max(0,state.source.max_rounds-state.round_state.round_number))
    if not turns:
        return 0.0
    from towr.domain.pc_battlefield_movement_models import _enemies,pc_battlefield_attack_available
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    from towr.domain.pc_melee_result_models import prepare_pc_weapon_kernel
    from towr.domain.pc_tactical_models import _distribution,_impact_value,stagger_attack_value
    from towr.domain.pc_bash_advice import bash_follow_up_value
    from towr.domain.test_models import OpposedSide
    best=0.0
    for target in _enemies(state,actor):
        if not pc_battlefield_attack_available(state,actor,target):
            continue
        if target not in state.source.pc_activation_order:
            from towr.domain.pc_actor_models import pc_actor_npc_snapshot
            if not any(option.skill in (Skill.ATHLETICS,Skill.ENDURANCE)
                    for option in pc_actor_npc_snapshot(state,target).definition.protection):
                continue
        identifier='tactics:hammerhand:'+actor+':'+target
        intent=build_pc_explicit_attack_weapon_intent(state,actor,target,identifier,weapon_use=use)
        if intent.brawn_effect is not BrawnAttackEffect.STAGGER:
            continue
        kernel,_=prepare_pc_weapon_kernel(state,intent,identifier)
        attack=_distribution(kernel.attack.attacker_test)
        defence=((1.0,) if kernel.attack.defender_test is None else _distribution(kernel.attack.defender_test))
        staggered=kernel.target_state.conditions.has(Condition.STAGGERED)
        defenceless=kernel.target_state.conditions.has(Condition.DEFENCELESS)
        ties=kernel.attack.tie_break is not None and kernel.attack.tie_break.winner is OpposedSide.OPPONENT
        ordinary=stagger_attack_value(attack,defence,staggered,defender_wins_ties=ties)
        from towr.domain.pc_magic_models import _magic_resilience
        resilience=_magic_resilience(state,target).total
        enhanced=_impact_value(attack,defence,strength+effective,resilience,
            1,staggered,defenceless,defender_wins_ties=ties)
        ordinary+=bash_follow_up_value(state,actor,target,attack,defence)
        enhanced+=bash_follow_up_value(state,actor,target,attack,defence,
            parent_damage=(strength+effective,1,resilience))
        gain=enhanced-ordinary
        if gain>best+1e-12:
            best=gain
    return best*turns

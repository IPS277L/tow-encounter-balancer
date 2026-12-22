"""Nehekharan Immortal and Fearsome from actual Liche/King sources (GM1.1 VII171/173)."""
from towr.domain.attack_models import ConditionAfterGiveGroundSpec
from towr.domain.condition_models import Condition, EffectClassification
from towr.domain.injury_models import CharacterInjuryState, WoundDiceModifier
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill

NEHEKHARAN_IMMORTAL_RULE_ID = 'RULE-PROFILE-UNDEAD-004:nehekharan-immortal'
NEHEKHARAN_FEARSOME_RULE_ID = 'RULE-PROFILE-UNDEAD-004:fearsome'


def validate_nehekharan_source(support, injury_policy, *, rider_kind=None, undead=None):
    if support is None:
        return
    from towr.domain.pc_mount_models import RiderKind
    king = support.curse_of_necropolis or support.my_will_be_done
    immortal = support.nehekharan_immortal or king
    if not immortal:
        return
    eligible = (RiderKind.TOMB_KING,) if king else (RiderKind.TOMB_KING,RiderKind.LICHE)
    if (injury_policy is not TargetInjuryPolicy.CHAMPION or undead is False
            or rider_kind is not None and rider_kind not in eligible):
        raise ValueError('Nehekharan Immortal requires its actual sentient undead Champion source')


def nehekharan_immortal(state,actor):
    from towr.domain.pc_my_will_be_done_models import actor_is_tomb_king
    from towr.domain.pc_mount_models import RiderKind
    from towr.domain.npc_support_models import npc_support_source
    if actor_is_tomb_king(state,actor):
        return True
    if actor in state.source.pc_activation_order:
        return state.source.participant(actor).rider_kind is RiderKind.LICHE
    original = next((row for row in state.source.npc_sources if row.state.actor_id==actor),None)
    if original is None:
        original = next((row.source.initial_snapshot for row in getattr(state,'reinforcements',())
            if row.source.actor_id==actor),None)
    if original is None:
        return False
    support = npc_support_source(original.definition)
    return bool(support is not None and support.nehekharan_immortal
        or getattr(original.definition.generated_components,'rider_kind',None) is RiderKind.LICHE)


def nehekharan_wound_dice_modifiers(state,target):
    from towr.domain.pc_actor_models import pc_actor_injury
    if not nehekharan_immortal(state,target) or type(pc_actor_injury(state,target)) is not CharacterInjuryState:
        return ()
    return (WoundDiceModifier(NEHEKHARAN_IMMORTAL_RULE_ID,-1),)


def actor_wound_dice_modifiers(state,target,talents):
    from towr.domain.talent_injury_models import hardy_wound_dice_modifiers
    return (*hardy_wound_dice_modifiers(talents),*nehekharan_wound_dice_modifiers(state,target))


def nehekharan_fearsome_effects(state,actor,skill,*,mounted_attack=False):
    from towr.domain.pc_vampire_models import vampire_fearsome_effects
    if mounted_attack or skill not in (Skill.MELEE,Skill.BRAWN) or not nehekharan_immortal(state,actor):
        return vampire_fearsome_effects(state,actor,skill,mounted_attack=mounted_attack)
    return (ConditionAfterGiveGroundSpec(Condition.BROKEN,NEHEKHARAN_FEARSOME_RULE_ID,
        EffectClassification.PSYCHOLOGICAL),)

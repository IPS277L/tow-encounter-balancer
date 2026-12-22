"""Explicit printed NPC attack modifiers for the admitted PC Melee scene."""
from towr.domain.attack_models import DamageModifier,DamageProfile
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.npc_roster_models import NpcDefinition
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.injury_models import MinionStaggerDefeatSpec,CharacterInjuryState,ProfileInjuryState,WoundDiceModifier
from towr.domain.test_models import DiceModifier,Skill


CRAVEN_OPPORTUNIST_RULE_ID = 'RULE-PROFILE-TALABEC-004:craven-opportunist'
GOR_PRIMAL_RAGE_RULE_ID = 'RULE-PROFILE-BEASTMEN-002:primal-rage'
GOR_DUAL_AXES_RULE_ID = 'RULE-PROFILE-BEASTMEN-002:dual-axes-damage'
UNGOR_PRIMAL_SPITE_RULE_ID = 'RULE-PROFILE-BEASTMEN-001:primal-spite'
GOBLIN_DIRTY_COWARD_RULE_ID = 'RULE-PROFILE-GREENSKIN-001:dirty-coward'
RAZORGOR_WOUNDED_MELEE_RULE_ID = 'RULE-PROFILE-CREATURE-009:wounded-melee'
MINOTAUR_WOUNDED_MELEE_RULE_ID = 'RULE-PROFILE-BEASTMEN-005:wounded-melee'
MINOTAUR_DUAL_AXES_RULE_ID = 'RULE-PROFILE-BEASTMEN-005:dual-axes-damage'
RAZORGOR_DEVOUR_RULE_ID = 'RULE-PROFILE-CREATURE-009:devour-the-fallen'
MINOTAUR_DEVOUR_RULE_ID = 'RULE-PROFILE-BEASTMEN-005:devour-the-fallen'
DARK_SPIRIT_RULE_ID = 'BOOK-GM-GUIDE:1.1:VII:186:dark-spirit'


def validate_pc_npc_ability_definition(definition):
    """Printed presets and the full source-defined summoned White Wolf."""
    if type(definition) is NpcDefinition and definition.id=='faith:white-wolf':
        from towr.domain.faith_summon_models import white_wolf_definition
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        expected=white_wolf_definition()
        validate_pc_melee_source_types(definition,expected)
        if definition!=expected:raise ValueError('summoned NPC changed its complete printed ability source')
        return
    validate_pc_book_npc_definition(definition)


def pc_npc_outnumbering_modifier(definition: NpcDefinition) -> DiceModifier:
    """Caller has established Melee, current numerical superiority and GM approval."""
    validate_pc_npc_ability_definition(definition)
    from towr.domain.npc_support_models import npc_support_source
    source=npc_support_source(definition)
    if definition.id == 'pc-book-npc:brigand_axe' or getattr(source,'craven_opportunist',False):
        return DiceModifier(CRAVEN_OPPORTUNIST_RULE_ID,2)
    return DiceModifier('RULE-COMBAT-007:outnumbering',1)


def pc_npc_allows_give_ground(definition: NpcDefinition) -> bool:
    """The Giant Wolf and Pinning Claws' actual victims cannot choose Give Ground."""
    validate_pc_npc_ability_definition(definition)
    return definition.id not in ('pc-book-npc:giant_wolf','pc-book-npc:chaos_warhound',
        'pc-book-npc:white_wolf_clamping_jaws')


def pc_npc_allows_enemy_higher_ground(definition: NpcDefinition) -> bool:
    validate_pc_npc_ability_definition(definition)
    from towr.domain.npc_support_models import npc_support_source
    return not getattr(npc_support_source(definition),'down_in_the_dark',False)


def pc_npc_wounded_melee_modifiers(definition: NpcDefinition,wounds: int) -> tuple[DiceModifier,...]:
    """GM1.1 VII138/147: current Wounds improve Melee Tests."""
    from towr.domain.brute_wound_models import brute_wound_source
    source = brute_wound_source(definition)
    if not wounds or source is None or not source.melee_die_per_wound:
        return ()
    rule = (RAZORGOR_WOUNDED_MELEE_RULE_ID if definition.id=='pc-book-npc:razorgor' else
        MINOTAUR_WOUNDED_MELEE_RULE_ID if definition.id.startswith('pc-book-npc:minotaur_') else
        'RULE-NPC-003:wounded-melee')
    return (DiceModifier(rule,wounds),)


def pc_npc_attack_modifiers(definition: NpcDefinition,conditions: ConditionState,
        *,target_conditions: ConditionState,attacker_wounds: int,skill: Skill = Skill.MELEE) -> tuple[DiceModifier,...]:
    validate_pc_npc_ability_definition(definition)
    if type(attacker_wounds) is not int:
        raise TypeError('NPC attack requires its exact actual Wound count')
    from towr.domain.resolution_models import TargetInjuryPolicy
    if attacker_wounds < 0 or (definition.injury_policy is not TargetInjuryPolicy.CHAMPION
            and attacker_wounds >= definition.wound_limit):
        raise ValueError('defeated or inconsistent NPC Wound count cannot prepare an attack')
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_npc_blood_rage_policy_models import BLOOD_RAGE_RULE_ID,SKIN_WOLF_BLOOD_RAGE_RULE_ID
    source=npc_support_source(definition)
    modifiers=list(pc_npc_wounded_melee_modifiers(definition,attacker_wounds) if skill is Skill.MELEE else ())
    if skill is Skill.MELEE and conditions.has(Condition.STAGGERED):
        if definition.id in ('pc-book-npc:gor_dual_axes','pc-book-npc:gor_axe_shield','pc-book-npc:gor_axe') or getattr(source,'primal_rage',False):
            modifiers.append(DiceModifier(GOR_PRIMAL_RAGE_RULE_ID,1))
        if definition.id=='pc-book-npc:skin_wolf':
            modifiers.append(DiceModifier(SKIN_WOLF_BLOOD_RAGE_RULE_ID,1))
        elif definition.id=='pc-book-npc:bestigor_massive_axe' or getattr(source,'blood_rage',False):
            modifiers.append(DiceModifier(BLOOD_RAGE_RULE_ID,1))
    if definition.id == 'pc-book-npc:flagellant_flails' and conditions.has(Condition.STAGGERED):
        from towr.domain.pc_flagellant_policy_models import FLAILS_STAGGERED_RULE_ID
        modifiers.append(DiceModifier(FLAILS_STAGGERED_RULE_ID,-2))
    if (definition.id=='pc-book-npc:ungor_spear' or getattr(source,'primal_spite',False)) and target_conditions.has(Condition.STAGGERED):
        modifiers.append(DiceModifier(UNGOR_PRIMAL_SPITE_RULE_ID,1))
    if getattr(source,'dark_spirit',False) and target_conditions.has(Condition.BROKEN):
        modifiers.append(DiceModifier(DARK_SPIRIT_RULE_ID,1))
    return tuple(modifiers)


def pc_npc_damage_modifiers(definition: NpcDefinition) -> tuple[DamageModifier,...]:
    validate_pc_npc_ability_definition(definition)
    if definition.id=='pc-book-npc:gor_dual_axes':
        return (DamageModifier(GOR_DUAL_AXES_RULE_ID,1),)
    if definition.id=='pc-book-npc:minotaur_dual_axes':
        return (DamageModifier(MINOTAUR_DUAL_AXES_RULE_ID,1),)
    return ()


def pc_npc_wound_dice_modifiers(definition: NpcDefinition,
        target_injury: CharacterInjuryState | ProfileInjuryState) -> tuple[WoundDiceModifier,...]:
    """Bind Devour to the actual target before Attack; never inspect the new Wound."""
    validate_pc_npc_ability_definition(definition)
    if type(target_injury) not in (CharacterInjuryState,ProfileInjuryState):
        raise TypeError('Devour requires the actual injury snapshot')
    wounded = (any(not w.healed for w in target_injury.wounds)
        if type(target_injury) is CharacterInjuryState else target_injury.wounds > 0)
    vulnerable=(target_injury.conditions.has(Condition.STAGGERED)
        or target_injury.conditions.has(Condition.PRONE) or wounded)
    from towr.domain.npc_support_models import npc_support_source
    support=npc_support_source(definition)
    modifiers=()
    if getattr(support,'dark_spirit',False) and target_injury.conditions.has(Condition.BROKEN):
        modifiers=(WoundDiceModifier(DARK_SPIRIT_RULE_ID,1),)
    if vulnerable:
        if definition.id=='pc-book-npc:razorgor':
            return (*modifiers,WoundDiceModifier(RAZORGOR_DEVOUR_RULE_ID,1))
        if definition.id in ('pc-book-npc:minotaur_axe','pc-book-npc:minotaur_dual_axes',
                'pc-book-npc:minotaur_greataxe'):
            return (*modifiers,WoundDiceModifier(MINOTAUR_DEVOUR_RULE_ID,1))
        if getattr(support,'devour_the_fallen',False):
            return (*modifiers,WoundDiceModifier(MINOTAUR_DEVOUR_RULE_ID,1))
    return modifiers


def pc_npc_damage_profile(definition: NpcDefinition,*,unopposed: bool) -> DamageProfile:
    """Backstabba uses the actual absence of opposition, not zero defender successes."""
    validate_pc_npc_ability_definition(definition)
    if type(unopposed) is not bool:
        raise TypeError('unopposed Attack eligibility must be an exact boolean')
    printed=definition.attacks[0].damage
    if definition.id=='pc-book-npc:nasty_skulker' and unopposed:
        return DamageProfile(printed.base,2)
    return printed


def pc_npc_stagger_defeat_spec(definition: NpcDefinition) -> MinionStaggerDefeatSpec | None:
    validate_pc_npc_ability_definition(definition)
    from towr.domain.npc_support_models import npc_support_source
    if getattr(npc_support_source(definition),'dirty_coward',False):
        return MinionStaggerDefeatSpec(GOBLIN_DIRTY_COWARD_RULE_ID)
    return None

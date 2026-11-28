"""Common magic queries keep PC/NPC roles, bodies and Fate ownership separate."""
from dataclasses import dataclass,replace

from towr.domain.magic_models import WizardMagicState
from towr.domain.test_models import Skill,TestRequest,TestProfile,TestQuality,QualityModifier
from towr.domain.condition_models import Condition


@dataclass(frozen=True,slots=True)
class PcNpcMagicState:
    actor_id:str
    magic:WizardMagicState

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():raise TypeError('NPC magic needs its actual actor')
        if type(self.magic) is not WizardMagicState:raise TypeError('NPC magic needs its exact own pool/state')
        replace(self.magic)


def source_actor_wizard(source,actor):
    if actor in source.pc_activation_order:return source.participant(actor).wizard
    npc=source.enemy(actor).definition.generated_components
    return None if npc is None else npc.wizard


def source_actor_magic_capable(source,actor):
    if source_actor_wizard(source,actor) is not None:return True
    from towr.domain.talent_models import has_talent
    from towr.domain.talent_catalog import TalentId
    talents=(source.participant(actor).talents if actor in source.pc_activation_order else source.enemy(actor).definition.talents)
    return has_talent(talents,TalentId.DISPELLER)


def initial_npc_magic(source):
    return tuple(PcNpcMagicState(npc.state.actor_id,WizardMagicState()) for npc in source.npc_sources
        if source_actor_magic_capable(source,npc.state.actor_id))


def validate_npc_magic(state):
    expected=tuple(row.actor_id for row in initial_npc_magic(state.source))
    if type(state.npc_magic) is not tuple or any(type(row) is not PcNpcMagicState for row in state.npc_magic):
        raise TypeError('NPC magic bank needs exact typed ordered rows')
    if tuple(row.actor_id for row in state.npc_magic)!=expected:raise ValueError('NPC magic bank changed complete source membership')
    for row in state.npc_magic:replace(row)


def actor_wizard(state,actor):return source_actor_wizard(state.source,actor)


def magic_count_actors(source):
    return tuple(actor for actor in (*source.pc_activation_order,*source.npc_activation_order)
        if source_actor_magic_capable(source,actor))


def actor_magic_state(state,actor):
    if actor in state.source.pc_activation_order:magic=state.participant(actor).magic
    else:magic=next((row.magic for row in state.npc_magic if row.actor_id==actor),None)
    if type(magic) is not WizardMagicState:raise ValueError('actor has no actual magic pool')
    return magic


def actor_magic_update(state,actor,magic):
    if type(magic) is not WizardMagicState:raise TypeError('magic update requires its exact actual state')
    replace(magic);actor_magic_state(state,actor)
    if actor in state.source.pc_activation_order:
        return dict(party=tuple(replace(member,magic=magic) if member.actor_id==actor else member for member in state.party))
    return dict(npc_magic=tuple(replace(row,magic=magic) if row.actor_id==actor else row for row in state.npc_magic))


def actor_magic_hand(state,actor):
    from towr.domain.pc_medical_models import medical_effective_body
    from towr.domain.pc_potion_models import pc_potion_hand
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_heavy_wound_models import usable_hands
    body=medical_effective_body(state,actor)
    if type(body.injury) is not CharacterInjuryState:return next(iter(usable_hands(body)),None)
    return pc_potion_hand(body)


def actor_willpower_test(state,actor,identifier,*,casting=False,magical_reaction=False):
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import _pc_test
        return _pc_test(state,actor,identifier,Skill.WILLPOWER,casting=casting,
            magical_reaction=magical_reaction)
    source=state.enemy(actor).definition.generated_components
    if source is None or source.reason is None or source.willpower is None:
        raise ValueError('NPC Willpower needs its real common Reason/Willpower')
    from towr.domain.pc_magic_models import magic_test_modifiers
    from towr.domain.pc_armour_models import actor_armour_test_modifiers
    from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.pc_oath_models import filter_honour_test
    dice,qualities=magic_test_modifiers(state,actor,Skill.WILLPOWER)
    body_dice,body_quality=npc_champion_test_modifiers(state,actor,Skill.WILLPOWER)
    dice=(*dice,*body_dice,*actor_armour_test_modifiers(state,actor,Skill.WILLPOWER),
        *pc_npc_distraction_test_modifiers(state,actor,None))
    qualities=(*qualities,*body_quality)
    if casting:
        from towr.domain.armour_models import armour_casting_grim
        from towr.domain.pc_npc_weapon_inventory import npc_has_working_shield
        if armour_casting_grim(source.armour,working_shield=npc_has_working_shield(state,actor)):
            qualities=(*qualities,QualityModifier('RULE-MAGIC-004:armoured-casting',TestQuality.GRIM))
    if effective_medical_injury(state,actor).conditions.has(Condition.DRAINED):
        dice=tuple(mod for mod in dice if mod.amount<=0)
        qualities=tuple(mod for mod in qualities if mod.quality is not TestQuality.GLORIOUS)
    return filter_honour_test(TestRequest(identifier,TestProfile(source.reason,source.willpower),dice,qualities))


def npc_magic_tactic(state,actor,*,with_utility=False):
    """Bounded value of a real Casting/Recover versus current NPC Attack/Help."""
    from towr.domain.turn_models import CombatActionKind
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    wizard=actor_wizard(state,actor)
    if wizard is None or actor in state.source.pc_activation_order:
        if with_utility:
            from towr.domain.pc_npc_weapon_inventory import _utility
            from towr.domain.pc_npc_normal_help_models import npc_normal_help_choice
            help_choice=npc_normal_help_choice(state,actor)
            return None,max(0.,_utility(state,actor),0. if help_choice is None else help_choice.utility)
        return None
    injury=pc_actor_injury(state,actor)
    if injury_is_defeated(injury) or injury.conditions.has(Condition.DEFENCELESS):return (None,0.) if with_utility else None
    magic=actor_magic_state(state,actor)
    from towr.domain.pc_npc_weapon_inventory import _utility
    from towr.domain.pc_npc_normal_help_models import npc_normal_help_choice
    ordinary=max(0.,_utility(state,actor))
    help_choice=npc_normal_help_choice(state,actor)
    if help_choice is not None:ordinary=max(ordinary,help_choice.utility)
    best=None;value=ordinary
    if (wizard.memorised_spells and wizard.arcane_paraphernalia and actor_magic_hand(state,actor) is not None):
        from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
        if not actor_bound_to_chivalric_combat(state,actor):
            from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
            from towr.domain.pc_tactical_models import _distribution
            from towr.domain.pc_magic_models import spell_choice,casting_lore_choice
            request=actor_willpower_test(state,actor,'tactics:npc:casting',casting=True)
            distribution=_distribution(replace(request,reroll_locks=(*request.reroll_locks,rule_of_nine_reroll_lock())))
            score=0.
            from towr.domain.pc_magic_source_models import pc_spell_definition
            lore=casting_lore_choice(state,actor)
            minimum_cv=min(pc_spell_definition(spell).casting_value for spell in wizard.memorised_spells
                if pc_spell_definition(spell).lore_id==lore)
            for successes,chance in enumerate(distribution):
                if magic.casting_successes+successes>=minimum_cv:
                    score+=chance*spell_choice(state,actor,successes,
                        lore_id=lore,available_successes=magic.casting_successes+successes)[2]
                elif state.round_state.round_number<state.source.max_rounds:
                    score+=chance*.6*sum(probability*spell_choice(state,actor,last,
                        lore_id=lore,available_successes=magic.casting_successes+successes+last)[2]
                        for last,probability in enumerate(distribution) if magic.casting_successes+successes+last>=minimum_cv)
            score*=1-min(.4,magic.miscast_dice/(wizard.wizard_level+1)*.2)
            if score>value+1e-12:best=CombatActionKind.IMPROVISE;value=score
    if magic.casting_lore_id is None and magic.miscast_dice:
        score=.2+.25*magic.miscast_dice/wizard.wizard_level
        if score>value+1e-12:best=CombatActionKind.RECOVER;value=score
    return (best,value) if with_utility else best

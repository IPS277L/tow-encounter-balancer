"""Common magic queries keep PC/NPC roles, bodies and Fate ownership separate."""
from dataclasses import dataclass,replace

from towr.domain.magic_models import WizardMagicState
from towr.domain.test_models import Skill,TestRequest,TestProfile,TestQuality,QualityModifier,DiceModifier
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
    definition=source.enemy(actor).definition
    return _npc_wizard(definition,definition.generated_components)


def _npc_wizard(definition,component):
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.npc_spellcasting_models import npc_spellcasting_profile
    return getattr(component,'wizard',None) or npc_spellcasting_profile(npc_support_source(definition))


def source_actor_magic_capable(source,actor):
    from towr.domain.pc_taal_ring_models import source_ring
    description=source.participant(actor) if actor in source.pc_activation_order else source.enemy(actor).definition.generated_components
    if source_ring(description) is not None or source_actor_wizard(source,actor) is not None:return True
    from towr.domain.talent_catalog import TalentId
    talents=(source.participant(actor).talents if actor in source.pc_activation_order else source.enemy(actor).definition.talents)
    return any(row.id in (TalentId.DISPELLER, TalentId.TOUCHED_BY_THE_WINDS) for row in talents)


def initial_npc_magic(source):
    return tuple(row for npc in source.npc_sources if (row:=initial_npc_magic_for_source(npc)) is not None)


def initial_npc_magic_for_source(snapshot, *, creature_source=None)->PcNpcMagicState|None:
    """One actual Wizard/Dispeller source; an ordinary NPC gets no pool."""
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    from towr.domain.pc_actor_models import _readmit_actor_snapshot
    from towr.domain.talent_catalog import TalentId
    if type(snapshot) is not NpcParticipantSnapshot:
        raise TypeError('NPC magic initialization requires its exact actual source snapshot')
    _readmit_actor_snapshot(snapshot)
    components=snapshot.definition.generated_components if creature_source is None else creature_source
    from towr.domain.pc_taal_ring_models import source_ring
    capable=(source_ring(components) is not None or _npc_wizard(snapshot.definition,components) is not None
        or any(row.id in (TalentId.DISPELLER, TalentId.TOUCHED_BY_THE_WINDS) for row in snapshot.definition.talents))
    return PcNpcMagicState(snapshot.state.actor_id,WizardMagicState()) if capable else None


def validate_npc_magic(state):
    from towr.domain.pc_npc_source_registry import pc_npc_source_snapshots,pc_npc_creature_source
    expected=tuple(row.actor_id for snapshot in pc_npc_source_snapshots(state)
        if (row:=initial_npc_magic_for_source(snapshot,creature_source=pc_npc_creature_source(state,snapshot.state.actor_id))) is not None)
    if type(state.npc_magic) is not tuple or any(type(row) is not PcNpcMagicState for row in state.npc_magic):
        raise TypeError('NPC magic bank needs exact typed ordered rows')
    if tuple(row.actor_id for row in state.npc_magic)!=expected:raise ValueError('NPC magic bank changed complete source membership')
    for row in state.npc_magic:replace(row)


def actor_wizard(state,actor):
    if actor in state.source.pc_activation_order:return source_actor_wizard(state.source,actor)
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_creature_source
    pc_actor_side(state,actor)
    if actor not in pc_npc_actor_ids(state):return None
    from towr.domain.pc_npc_source_registry import pc_npc_current_source
    return _npc_wizard(pc_npc_current_source(state,actor).definition,pc_npc_creature_source(state,actor))


def actor_magic_capable(state,actor):
    from towr.domain.pc_taal_ring_models import actor_ring
    if actor_ring(state,actor) is not None or actor_wizard(state,actor) is not None:return True
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.talent_catalog import TalentId
    talents=(state.source.participant(actor).talents if actor in state.source.pc_activation_order
        else pc_actor_npc_snapshot(state,actor).definition.talents)
    return any(row.id in (TalentId.DISPELLER, TalentId.TOUCHED_BY_THE_WINDS) for row in talents)


def actor_wizard_level(state, actor):
    wizard = actor_wizard(state, actor)
    return 0 if wizard is None else wizard.wizard_level


def magic_count_actors(source):
    return tuple(actor for actor in (*source.pc_activation_order,*source.npc_activation_order)
        if source_actor_magic_capable(source,actor))


def actual_magic_count_actors(state):
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    return tuple(actor for actor in (*state.source.pc_activation_order,*pc_npc_actor_ids(state))
        if actor_magic_capable(state,actor))


def actor_magic_state(state,actor):
    if actor in state.source.pc_activation_order:magic=state.participant(actor).magic
    else:magic=next((row.magic for row in state.npc_magic if row.actor_id==actor),None)
    if type(magic) is not WizardMagicState:raise ValueError('actor has no actual magic pool')
    return magic


def actor_magic_update(state,actor,magic,*,prior_updates=None):
    if type(magic) is not WizardMagicState:raise TypeError('magic update requires its exact actual state')
    replace(magic);actor_magic_state(state,actor)
    updates={} if prior_updates is None else prior_updates
    if actor in state.source.pc_activation_order:
        return dict(party=tuple(replace(member,magic=magic) if member.actor_id==actor else member
            for member in updates.get('party',state.party)))
    return dict(npc_magic=tuple(replace(row,magic=magic) if row.actor_id==actor else row
        for row in updates.get('npc_magic',state.npc_magic)))


def actor_magic_hand(state,actor):
    from towr.domain.pc_pit_of_despair_models import pit_burial
    if pit_burial(state,actor) is not None:
        return None
    from towr.domain.pc_medical_models import medical_effective_body
    from towr.domain.pc_potion_models import pc_potion_hand
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_actor_models import pc_actor_injury
    if type(pc_actor_injury(state,actor)) is not CharacterInjuryState:
        from towr.domain.pc_hand_use_models import pc_actor_usable_hands
        from towr.domain.pc_melee_models import PcWeaponHand
        # C120 asks for one usable hand, as for a Character, not an extra
        # empty hand beyond the one actually holding an open grimoire.
        return next((PcWeaponHand(hand.value) for hand in pc_actor_usable_hands(state,actor)),None)
    body=medical_effective_body(state,actor)
    return pc_potion_hand(body)


def actor_willpower_test(state,actor,identifier,*,casting=False,magical_reaction=False,magical_purpose=None,
        focus_actor_id=None,ring=False):
    from towr.domain.pc_familiar_magic_models import pc_familiar_dispel_modifiers
    from towr.domain.pc_taal_ring_models import TAAL_RING_PROFILE
    familiar_dice=pc_familiar_dispel_modifiers(state,actor,magical_purpose) if not ring else ()
    if casting and not ring:
        from towr.domain.pc_mount_models import _active_mount,_rider_source,CombatMount,RiderKind
        if _active_mount(state,actor) is CombatMount.BONE_DRAGON and _rider_source(state,actor).rider_kind is RiderKind.LICHE:
            familiar_dice=(*familiar_dice,DiceModifier('BOOK-GM-GUIDE:1.1:p174:bound-in-death',1))
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import _pc_test
        test = _pc_test(state,actor,identifier,Skill.WILLPOWER,familiar_dice,casting=casting,
            magical_reaction=magical_reaction,focus_actor_id=focus_actor_id,profile_override=TAAL_RING_PROFILE if ring else None)
        if casting and not ring:
            from towr.domain.pc_casting_choice_models import apply_mixing_winds
            test = apply_mixing_winds(state, actor, test)
        from towr.domain.pc_luckstone_models import prepare_luckstone_test
        return prepare_luckstone_test(state,actor,test)
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    source=pc_npc_creature_source(state,actor)
    if type(source) is FullCreatureSource:
        reason=source.characteristic_for_skill(Skill.WILLPOWER)
        willpower=source.skill_rating(Skill.WILLPOWER)
    else:
        reason=getattr(source,'reason',None);willpower=getattr(source,'willpower',None)
    if not ring and (reason is None or willpower is None):
        raise ValueError('NPC Willpower needs its real common Reason/Willpower')
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    from towr.domain.pc_armour_models import actor_armour, actor_armour_test_modifiers
    from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.pc_oath_models import filter_honour_test
    dice,qualities=pc_ongoing_test_modifiers(state,actor,Skill.WILLPOWER)
    body_dice,body_quality=npc_champion_test_modifiers(state,actor,Skill.WILLPOWER)
    dice=(*dice,*body_dice,*familiar_dice,*actor_armour_test_modifiers(state,actor,Skill.WILLPOWER),
        *pc_npc_distraction_test_modifiers(state,actor,focus_actor_id))
    qualities=(*qualities,*body_quality)
    if casting and not ring:
        from towr.domain.npc_spellcasting_models import intrinsic_casting_dice
        dice=(*dice,*intrinsic_casting_dice(state,actor))
        from towr.domain.pc_monstrosity_models import actor_monstrosity
        from towr.domain.pc_actor_models import pc_actor_injury
        monster = actor_monstrosity(state,actor)
        if monster is not None and monster.unwounded_casting_bonus and pc_actor_injury(state,actor).wounds == 0:
            dice = (*dice, DiceModifier('RULE-NPC-005:unwounded-casting',1))
    if casting:
        from towr.domain.armour_models import armour_casting_grim
        from towr.domain.pc_npc_weapon_inventory import npc_has_working_shield
        if armour_casting_grim(actor_armour(state,actor),working_shield=npc_has_working_shield(state,actor)):
            qualities=(*qualities,QualityModifier('RULE-MAGIC-004:armoured-casting',TestQuality.GRIM))
    if effective_medical_injury(state,actor).conditions.has(Condition.DRAINED):
        dice=tuple(mod for mod in dice if mod.amount<=0)
        qualities=tuple(mod for mod in qualities if mod.quality is not TestQuality.GLORIOUS)
    from towr.domain.pc_npc_potion_models import npc_enhanced_profile
    test = filter_honour_test(TestRequest(identifier,TAAL_RING_PROFILE if ring else npc_enhanced_profile(state,actor,Skill.WILLPOWER,TestProfile(reason,willpower)),dice,qualities))
    from towr.domain.pc_gauntlet_models import gauntlet_interference_test
    test=gauntlet_interference_test(state,actor,() if focus_actor_id is None else (focus_actor_id,),test)
    if casting:
        from towr.domain.pc_casting_help_models import apply_casting_help
        test = apply_casting_help(state, actor, test)
        if not ring:
            from towr.domain.pc_casting_choice_models import apply_mixing_winds
            test = apply_mixing_winds(state, actor, test)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,test)


def npc_magic_tactic(state,actor,*,with_utility=False):
    """Bounded value of a real Casting/Recover versus current NPC Attack/Help."""
    from towr.domain.turn_models import CombatActionKind
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    wizard=actor_wizard(state,actor)
    from towr.domain.pc_improvised_spell_models import actor_improvised_spells, casting_spells
    from towr.domain.pc_taal_ring_models import actor_ring
    if wizard is None and not actor_improvised_spells(state,actor) and actor_ring(state,actor) is None or actor in state.source.pc_activation_order:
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
    level = actor_wizard_level(state,actor)
    if casting_spells(state,actor,preparable=True) and actor_magic_hand(state,actor) is not None:
        from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
        if not actor_bound_to_chivalric_combat(state,actor):
            from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
            from towr.domain.pc_tactical_models import _distribution
            from towr.domain.pc_magic_models import casting_lore_choice
            from towr.domain.pc_casting_intent_models import prepare_casting_intent,casting_choice_value
            from towr.domain.pc_melee_result_models import pc_melee_action_id
            request=actor_willpower_test(state,actor,pc_melee_action_id(state,actor)+':willpower',casting=True)
            lore=casting_lore_choice(state,actor)
            intent,request=prepare_casting_intent(state,actor,lore,request,preparable=True)
            distribution=_distribution(replace(request,reroll_locks=(*request.reroll_locks,rule_of_nine_reroll_lock())))
            score=casting_choice_value(state,actor,distribution,lore,intent=intent,preparable=True)
            score*=1-min(.4,magic.miscast_dice/(level+1)*.2)
            if score>value+1e-12:best=CombatActionKind.IMPROVISE;value=score
    if magic.casting_lore_id is None and magic.miscast_dice:
        score=.2+.25*magic.miscast_dice/max(1,level)
        if score>value+1e-12:best=CombatActionKind.RECOVER;value=score
    return (best,value) if with_utility else best

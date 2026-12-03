"""Commit before an actual ward or physical formal-book reading.

This is voluntary scene tactics, not a change to PG156's general permission
to choose a spell after the Test. Memorised-only casting remains unchanged.
"""
from dataclasses import dataclass,field,replace

from towr.domain.faith_catalog import PrayerId
from towr.domain.magic_models import CastingTestRequest
from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition


@dataclass(frozen=True,slots=True)
class PcCastingIntent:
    spell_id:PcSpellId
    target_priority:tuple[str,...]
    zone_id:str|None=field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.spell_id) is not PcSpellId:
            raise TypeError('Casting intent requires its exact learned spell')
        if (type(self.target_priority) is not tuple or not self.target_priority
                or any(type(actor) is not str or not actor.strip() for actor in self.target_priority)
                or len(set(self.target_priority))!=len(self.target_priority)):
            raise ValueError('Casting intent retains its distinct actual targets in order')
        if self.zone_id is not None and (self.spell_id is not PcSpellId.FIRE_BREATH
                or type(self.zone_id) is not str or not self.zone_id.strip()):
            raise ValueError('only an actual area spell retains its selected Zone')


def _ward_sources(state):
    from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
    return tuple(source for source in pc_active_prayer_sources(state)
        if source.active and source.activation.prayer_id is PrayerId.HEED_NOT_THE_WITCH)


def _traits(state,actor,lore,test,targets,sources):
    if not sources:return ()
    from towr.domain.faith_ongoing_prayer_models import heed_not_the_witch_traits
    from towr.domain.pc_magic_actor_models import actor_magic_state
    # The ward inspects the actual targets, independently of Casting's own
    # Rule of Nine reroll lock, which its Test owner installs afterwards.
    probe=replace(test,reroll_locks=tuple(lock for lock in test.reroll_locks if lock.value!=9))
    casting=CastingTestRequest(test.id+':intent',actor,lore,probe,actor_magic_state(state,actor))
    return heed_not_the_witch_traits(sources,casting,targets,
        battle_id=state.source.id,battlefield=state.battlefield)


def committed_spell_choice(state,actor,potency,intent,*,available_successes=None,maximum_targets=None,preparable=False):
    """Only the committed spell/priority; failed funding never selects a cheaper spell."""
    from towr.domain.pc_magic_models import spell_choice
    targets=intent.target_priority
    if intent.zone_id is not None:
        present={row.entity_id for row in state.battlefield.spatial.placements}
        targets=tuple(target for target in targets
            if target in present and state.battlefield.spatial.placement_for(target).zone_id==intent.zone_id)
    return spell_choice(state,actor,potency,only_spell=intent.spell_id,
        target_priority=targets,available_successes=available_successes,
        maximum_targets=maximum_targets,lore_id=pc_spell_definition(intent.spell_id).lore_id,preparable=preparable)


def prepare_casting_intent(state,actor,lore,test,*,preparable=False):
    """Return the same deterministic intent and pre-roll quality for advice/execution."""
    sources=_ward_sources(state)
    from towr.domain.pc_grimoire_models import grimoire_available_spells,grimoire_unfamiliar_grim
    spells=grimoire_available_spells(state,actor,preparable=preparable)
    # Reading needs a pre-roll commitment: the actual book hand and foreign
    # Grim cannot be decided after the dice or imposed on memorised options.
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    reading=wizard is not None and any(spell not in wizard.memorised_spells for spell in spells)
    if not sources and not reading:return None,test
    from towr.domain.pc_magic_models import spell_choice
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_tactical_models import _distribution
    from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
    best=None;best_test=test;best_value=-1.
    for spell in spells:
        if pc_spell_definition(spell).lore_id!=lore:continue
        selected,targets,_=spell_choice(state,actor,max(1,len(pc_active_actor_ids(state))),
            only_spell=spell,lore_id=lore,preparable=preparable)
        if selected is None:continue
        # A protected first target means every nonempty Potency-limited prefix
        # really encounters the ward. Never impose Grim for an untouched
        # protected actor merely present elsewhere in the scene.
        targets=tuple(sorted(targets,key=lambda target:
            not bool(_traits(state,actor,lore,test,(target,),sources))))
        zone=(state.battlefield.spatial.placement_for(targets[0]).zone_id
            if spell is PcSpellId.FIRE_BREATH and state.battlefield is not None else None)
        intent=PcCastingIntent(spell,targets,zone_id=zone)
        qualities=_traits(state,actor,lore,test,targets,sources)
        if grimoire_unfamiliar_grim(state,actor,spell):
            from towr.domain.test_models import QualityModifier,TestQuality
            qualities=(*qualities,QualityModifier('RULE-GRIMOIRE:unfamiliar',TestQuality.GRIM))
        prepared=replace(test,quality_modifiers=(*test.quality_modifiers,*qualities))
        locked=replace(prepared,reroll_locks=(*prepared.reroll_locks,rule_of_nine_reroll_lock()))
        distribution=_distribution(locked)
        value=casting_choice_value(state,actor,distribution,lore,intent=intent,preparable=preparable)
        if value>best_value+1e-12:
            best,best_test,best_value=intent,prepared,value
    return best,best_test


def casting_choice_value(state,actor,distribution,lore,*,intent=None,preparable=False):
    """Existing bounded two-Test forecast, with the same committed targets."""
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state
    from towr.domain.pc_magic_models import spell_choice
    wizard=actor_wizard(state,actor)
    from towr.domain.pc_grimoire_models import grimoire_available_spells
    accumulated=actor_magic_state(state,actor).casting_successes
    minimum=(pc_spell_definition(intent.spell_id).casting_value if intent is not None else
        min(pc_spell_definition(spell).casting_value for spell in grimoire_available_spells(state,actor,preparable=preparable)
            if pc_spell_definition(spell).lore_id==lore))
    def utility(potency,total):
        if intent is not None:
            return committed_spell_choice(state,actor,potency,intent,available_successes=total,preparable=preparable)[2]
        return spell_choice(state,actor,potency,lore_id=lore,available_successes=total,preparable=preparable)[2]
    value=0.
    for successes,probability in enumerate(distribution):
        if accumulated+successes>=minimum:
            value+=probability*utility(successes,accumulated+successes)
        elif state.round_state.round_number<state.source.max_rounds:
            value+=probability*.6*sum(chance*utility(final,accumulated+successes+final)
                for final,chance in enumerate(distribution) if accumulated+successes+final>=minimum)
    return value

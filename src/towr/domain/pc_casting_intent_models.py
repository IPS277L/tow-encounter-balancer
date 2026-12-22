"""Commit before an actual ward or physical formal-book reading.

This is voluntary scene tactics, not a change to PG156's general permission
to choose a spell after the Test. Memorised-only casting remains unchanged.
"""
from dataclasses import dataclass,field,replace

from towr.domain.faith_catalog import PrayerId
from towr.domain.magic_models import CastingTestRequest
from towr.domain.pc_necromancy_item_models import NECROMANCY_ITEMS
from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS,PcSpellId,pc_spell_definition
from towr.domain.pc_spatial_illusion_models import BEAST,TWIN,spatial_illusion_definition
from towr.domain.pc_improvised_spell_models import PcImprovisedSpell, casting_spells


@dataclass(frozen=True,slots=True)
class PcCastingIntent:
    spell_id:PcSpellId | PcImprovisedSpell
    target_priority:tuple[str,...]
    zone_id:str|None=field(default=None,kw_only=True)
    wind_zones:tuple[str,...]=field(default=(),kw_only=True)
    use_ashur:bool=field(default=False,kw_only=True)

    def __post_init__(self):
        if type(self.spell_id) not in (PcSpellId, PcImprovisedSpell):
            raise TypeError('Casting intent requires its exact learned spell')
        if type(self.use_ashur) is not bool or self.use_ashur and type(self.spell_id) is not PcImprovisedSpell:
            raise ValueError('Book of Ashur commitment requires an actual Improvised Spell')
        if (type(self.target_priority) is not tuple
                or not self.target_priority and not (type(self.spell_id) is PcImprovisedSpell and self.spell_id.standing_hazard)
                or any(type(actor) is not str or not actor.strip() for actor in self.target_priority)
                or len(set(self.target_priority))!=len(self.target_priority)):
            raise ValueError('Casting intent retains its distinct actual targets in order')
        area = self.spell_id in (PcSpellId.FIRE_BREATH,PcSpellId.FLEETFOOT,PcSpellId.RALLY,
            PcSpellId.CURSE_OF_COWARDLY_FLIGHT,PcSpellId.PIT_OF_DESPAIR,PcSpellId.PLAGUE_OF_RUST,
            PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.GAZE_OF_GORK,PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.FOETID_WHIRLPOOL) or (
            type(self.spell_id) is PcImprovisedSpell and self.spell_id.area_effect)
        if self.zone_id is not None and (not area
                or type(self.zone_id) is not str or not self.zone_id.strip()):
            raise ValueError('only an actual area spell retains its selected Zone')
        if (type(self.wind_zones) is not tuple
                or any(type(zone) is not str or not zone.strip() for zone in self.wind_zones)
                or len(set(self.wind_zones)) != len(self.wind_zones)
                or bool(self.wind_zones) != (self.spell_id is PcSpellId.WIND_BLAST)):
            raise ValueError('only Wind Blast retains its ordered distinct connected Zones')


def _ward_sources(state):
    from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
    return tuple(source for source in pc_active_prayer_sources(state)
        if source.active and source.activation.prayer_id is PrayerId.HEED_NOT_THE_WITCH)


def _traits(state,actor,lore,test,targets,sources):
    if not sources:return ()
    from towr.domain.faith_ongoing_prayer_models import heed_not_the_witch_traits
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    from towr.domain.pc_magic_actor_models import actor_magic_state
    # The ward inspects the actual targets, independently of Casting's own
    # Rule of Nine reroll lock, which its Test owner installs afterwards.
    probe=replace(test,reroll_locks=tuple(lock for lock in test.reroll_locks if lock.value!=9))
    casting=CastingTestRequest(test.id+':intent',actor,lore,probe,actor_magic_state(state,actor))
    return heed_not_the_witch_traits(sources,casting,targets,
        battle_id=state.source.id,battlefield=state.battlefield,body_owners=bilocation_body_owners(state))


def committed_spell_choice(state,actor,potency,intent,*,available_successes=None,maximum_targets=None,preparable=False):
    """Only the committed spell/priority; failed funding never selects a cheaper spell."""
    choice=committed_spell_plan(state,actor,potency,intent,available_successes=available_successes,
        maximum_targets=maximum_targets,preparable=preparable)
    return choice.spell,choice.targets,choice.value


def committed_spell_plan(state,actor,potency,intent,*,available_successes=None,maximum_targets=None,preparable=False):
    from towr.domain.pc_magic_models import SpellChoice,spell_plan
    targets=intent.target_priority
    if intent.spell_id is PcSpellId.FIREBALL:
        targets=targets[:1]
    if intent.spell_id in (PcSpellId.PIT_OF_DESPAIR,PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.GAZE_OF_GORK,PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.FOETID_WHIRLPOOL):
        return spell_plan(state,actor,potency,only_spell=intent.spell_id,zone_id=intent.zone_id,
            available_successes=available_successes,lore_id=pc_spell_definition(intent.spell_id).lore_id,
            preparable=preparable)
    if intent.spell_id in (PcSpellId.PLAGUE_OF_RUST,PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES):
        return spell_plan(state,actor,potency,only_spell=intent.spell_id,zone_id=intent.zone_id,
            target_priority=targets,maximum_targets=maximum_targets,available_successes=available_successes,
            lore_id=pc_spell_definition(intent.spell_id).lore_id,preparable=preparable)
    if intent.zone_id is not None:
        present={row.entity_id for row in state.battlefield.spatial.placements}
        if intent.spell_id is PcSpellId.CURSE_OF_COWARDLY_FLIGHT:
            from towr.domain.pc_magic_models import _spell_target_ids
            from towr.domain.pc_bilocation_combat import physical_spell_targets
            targets = tuple(dict.fromkeys((*targets, *physical_spell_targets(state,_spell_target_ids(state, actor)))))
        if type(intent.spell_id) is PcImprovisedSpell:
            anchor = intent.spell_id.target_id
            if anchor not in present or state.battlefield.spatial.placement_for(anchor).zone_id != intent.zone_id:
                return SpellChoice()
        else:
            targets=tuple(target for target in targets
                if target in present and state.battlefield.spatial.placement_for(target).zone_id==intent.zone_id)
    return spell_plan(state,actor,potency,only_spell=intent.spell_id,wind_zones=intent.wind_zones,
        target_priority=targets,available_successes=available_successes,
        maximum_targets=maximum_targets,lore_id=pc_spell_definition(intent.spell_id).lore_id,preparable=preparable,use_ashur=intent.use_ashur)


def prepare_casting_intent(state,actor,lore,test,*,preparable=False):
    """Return the same deterministic intent and pre-roll quality for advice/execution."""
    sources=_ward_sources(state)
    from towr.domain.pc_arcane_casting_models import apply_wyrdstone
    test=apply_wyrdstone(state,actor,test)
    from towr.domain.pc_grimoire_models import grimoire_unfamiliar_grim,ashur_readable
    spells=casting_spells(state,actor,preparable=preparable)
    # Reading needs a pre-roll commitment: the actual book hand and foreign
    # Grim cannot be decided after the dice or imposed on memorised options.
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    reading=wizard is not None and any(type(spell) is PcSpellId and spell not in wizard.memorised_spells for spell in spells)
    smash = PcSpellId.SMASH in spells and state.battlefield is not None and any(
        row.caster_id == actor for row in state.source.battlefield.smash_objects)
    ashur=any(type(spell) is PcImprovisedSpell for spell in spells) and ashur_readable(state,actor,preparable=preparable)
    from towr.domain.pc_gauntlet_models import active_gauntlet_duels,gauntlet_interference_test
    duel_present=bool(active_gauntlet_duels(state))
    if not sources and not reading and not smash and not ashur and not duel_present:return None,test
    from towr.domain.pc_magic_models import spell_plan
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_tactical_models import _distribution
    from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
    best=None;best_test=test;best_value=-1.
    candidates = ((spell,use_ashur) for spell in spells
        for use_ashur in ((False,True) if ashur and type(spell) is PcImprovisedSpell else (False,)))
    for spell,use_ashur in candidates:
        if pc_spell_definition(spell).lore_id!=lore:continue
        probe_potency = max(1,len(pc_active_actor_ids(state)))
        if spell in (PcSpellId.DESTROY_UNDEAD,PcSpellId.VANHELS_DANSE_MACABRE,PcSpellId.NPC_VANHELS_DANSE_MACABRE,
                PcSpellId.INVOCATION_OF_NEHEK,PcSpellId.ARISE) and state.battlefield is not None:
            probe_potency = max(probe_potency, len(state.battlefield.spatial.placements) + len(state.companions))
        if spell in (PcSpellId.THE_FINAL_ACT,PcSpellId.RAISE_THE_DEAD,*NECROMANCY_ITEMS) and state.source.battlefield is not None:
            probe_potency = max(1, len(state.source.battlefield.necromancy_corpses))
        if spell is PcSpellId.SPECTRAL_STEED and state.source.battlefield is not None:
            probe_potency = max(1, len(state.source.battlefield.spectral_steeds))
        if spell in (PcSpellId.WIND_BLAST,PcSpellId.SPONTANEOUS_COMBUSTION):
            probe_potency = max(3,probe_potency)
        if spell in ENVIRONMENT_SPELLS:
            from towr.domain.pc_elemental_weather_models import environment_probe_potency
            probe_potency = environment_probe_potency(state,spell)
        if spell is PcSpellId.SMASH and state.battlefield is not None:
            probe_potency = max((threshold.minimum_potency for row in state.source.battlefield.smash_objects
                if row.caster_id == actor for threshold in row.thresholds), default=1)
        plan=spell_plan(state,actor,probe_potency,
            only_spell=spell,lore_id=lore,preparable=preparable,use_ashur=use_ashur)
        if plan.spell is None:continue
        targets=plan.targets
        affected=targets
        wind_zones=plan.wind_zones
        if spell is PcSpellId.WIND_BLAST and sources:
            spatial=state.battlefield.spatial
            protected=next((target for target in targets if _traits(state,actor,lore,test,(target,),sources)),None)
            if protected is not None:
                ordered=[spatial.placement_for(protected).zone_id]
                while len(ordered)<len(wind_zones):
                    ordered.append(next(zone for zone in wind_zones if zone not in ordered
                        and any(spatial.graph.are_adjacent(zone,prior) for prior in ordered)))
                wind_zones=tuple(ordered)
        if spell is PcSpellId.SPONTANEOUS_COMBUSTION and state.battlefield is not None:
            present={row.entity_id for row in state.battlefield.spatial.placements}
            affected=tuple(target for target in targets if target in present)
        if spell in ENVIRONMENT_SPELLS:
            from towr.domain.pc_elemental_weather_models import environment_affected_actors
            affected = environment_affected_actors(state,spell,targets)
        elif spell in (PcSpellId.IGNITE_MISSILES,PcSpellId.SMASH,PcSpellId.FLAMING_SWORD,
                PcSpellId.PLAGUE_OF_RUST,PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.FOOLS_GOLD,PcSpellId.THROW_VOICE,
                PcSpellId.THE_FINAL_ACT,PcSpellId.RAISE_THE_DEAD,PcSpellId.SEANCE_OF_THE_STOLEN_VOICE,PcSpellId.SPECTRAL_STEED,*NECROMANCY_ITEMS,BEAST,TWIN):
            affected = ()
        elif spell in (PcSpellId.THE_DWELLERS_BELOW,PcSpellId.NPC_THE_DWELLERS_BELOW):
            affected = tuple(row.entity_id for row in state.battlefield.spatial.placements
                if row.zone_id == targets[0])
        elif spell is PcSpellId.FOETID_WHIRLPOOL:
            from towr.domain.pc_troll_hag_models import _whirlpool_zones
            affected=tuple(row.entity_id for row in state.battlefield.spatial.placements
                if row.zone_id in _whirlpool_zones(state.battlefield.spatial.graph,targets[0]))
        elif spell is PcSpellId.FIERY_AEGIS and sources:
            from towr.domain.pc_actor_models import pc_companion
            present = {row.entity_id for row in state.battlefield.spatial.placements}
            attached = pc_companion(state,targets[0]) if targets[0] not in present else None
            if attached is not None:
                affected = (attached.rider_id,)
        # A protected first target means every nonempty Potency-limited prefix
        # really encounters the ward. Never impose Grim for an untouched
        # protected actor merely present elsewhere in the scene.
        if spell not in ENVIRONMENT_SPELLS and spell not in (PcSpellId.FIREBALL,PcSpellId.WIND_BLAST,PcSpellId.SPONTANEOUS_COMBUSTION,
                PcSpellId.OAKEN_SHIELD,PcSpellId.IGNITE_MISSILES,PcSpellId.SMASH,PcSpellId.FLAMING_SWORD,
                PcSpellId.FIERY_AEGIS,PcSpellId.PLAGUE_OF_RUST,PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.FOOLS_GOLD,
                PcSpellId.THROW_VOICE,PcSpellId.THE_DWELLERS_BELOW,PcSpellId.NPC_THE_DWELLERS_BELOW,
                PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,PcSpellId.FIST_OF_GORK,PcSpellId.FIST_OF_MORK,PcSpellId.GAZE_OF_GORK,PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.FOETID_WHIRLPOOL,
                PcSpellId.THE_FINAL_ACT,PcSpellId.RAISE_THE_DEAD,PcSpellId.SEANCE_OF_THE_STOLEN_VOICE,PcSpellId.SPECTRAL_STEED,*NECROMANCY_ITEMS,BEAST,TWIN):
            targets=tuple(sorted(targets,key=lambda target:
                not bool(_traits(state,actor,lore,test,(target,),sources))))
        zone = None if spell is PcSpellId.THE_DWELLERS_BELOW else plan.zone_id
        if state.battlefield is not None and (spell in (PcSpellId.FIRE_BREATH,PcSpellId.FLEETFOOT,PcSpellId.RALLY,
                PcSpellId.CURSE_OF_COWARDLY_FLIGHT) or
                type(spell) is PcImprovisedSpell and spell.area_effect):
            anchor = spell.target_id if type(spell) is PcImprovisedSpell else targets[0]
            zone = state.battlefield.spatial.placement_for(anchor).zone_id
        intent=PcCastingIntent(spell,targets,zone_id=zone,wind_zones=wind_zones,use_ashur=use_ashur)
        qualities=_traits(state,actor,lore,test,affected,sources) if affected else ()
        if grimoire_unfamiliar_grim(state,actor,spell,preparable=preparable):
            from towr.domain.test_models import QualityModifier,TestQuality
            qualities=(*qualities,QualityModifier('RULE-GRIMOIRE:unfamiliar',TestQuality.GRIM))
        prepared=replace(test,quality_modifiers=(*test.quality_modifiers,*qualities))
        from towr.domain.pc_grimoire_models import grimoire_item,ashur_item,_book_readable
        from towr.domain.pc_professional_pride_models import professional_pride_test
        if use_ashur:
            book=ashur_item(state,actor)
        elif wizard is not None and type(spell) is PcSpellId and spell not in wizard.memorised_spells:
            book=grimoire_item(state,actor,spell,preparable=preparable)
        else:book=None
        if _book_readable(state,actor,book):
            from towr.domain.pc_luckstone_models import prepare_luckstone_test
            prepared=prepare_luckstone_test(state,actor,professional_pride_test(state,actor,prepared,(book.id,)))
        if duel_present:
            prepared=gauntlet_interference_test(state,actor,affected,prepared)
        if use_ashur:
            from towr.domain.magic_models import BOOK_OF_ASHUR_RULE_ID
            from towr.domain.test_models import RerollLock
            prepared=replace(prepared,reroll_locks=(*prepared.reroll_locks,RerollLock(BOOK_OF_ASHUR_RULE_ID,10)))
        locked=replace(prepared,reroll_locks=(*prepared.reroll_locks,rule_of_nine_reroll_lock()))
        distribution=_distribution(locked)
        value=casting_choice_value(state,actor,distribution,lore,intent=intent,preparable=preparable)
        if value>best_value+1e-12:
            best,best_test,best_value=intent,prepared,value
    return best,best_test


def casting_choice_value(state,actor,distribution,lore,*,intent=None,preparable=False):
    """Estimate a release with the current pool and the same committed targets."""
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.pc_magic_models import spell_choice
    accumulated=actor_magic_state(state,actor).casting_successes
    minimum=(spatial_illusion_definition(state,actor,intent.spell_id,use_ashur=intent.use_ashur).casting_value if intent is not None else
        min(spatial_illusion_definition(state,actor,spell).casting_value for spell in casting_spells(state,actor,preparable=preparable)
            if pc_spell_definition(spell).lore_id==lore))
    def utility(potency,total):
        if intent is not None:
            return committed_spell_choice(state,actor,potency,intent,available_successes=total,preparable=preparable)[2]
        return spell_choice(state,actor,potency,lore_id=lore,available_successes=total,preparable=preparable)[2]
    best_roll = max((successes for successes, chance in enumerate(distribution) if chance), default=0)
    needed = minimum - accumulated
    if needed > 2 * best_roll:
        remaining_turns = state.source.max_rounds - state.round_state.round_number + 1
        return _long_casting_value(distribution, utility, accumulated, needed, best_roll, remaining_turns)
    value=0.
    for successes,probability in enumerate(distribution):
        if accumulated+successes>=minimum:
            value+=probability*utility(successes,accumulated+successes)
        elif state.round_state.round_number<state.source.max_rounds:
            value+=probability*.6*sum(chance*utility(final,accumulated+successes+final)
                for final,chance in enumerate(distribution) if accumulated+successes+final>=minimum)
    return value


def _long_casting_value(distribution, utility, accumulated, needed, best_roll, remaining_turns):
    """Propagate only pools that could still pay for their release."""
    if needed > best_roll * remaining_turns:
        return 0.
    rolls = tuple((successes, chance) for successes, chance in enumerate(distribution) if chance)
    pending = {0: 1.}
    value = 0.
    release_values = {}
    for turns_left in range(remaining_turns - 1, -1, -1):
        following = {}
        for progress, probability in pending.items():
            for successes, chance in rolls:
                total = progress + successes
                weight = probability * chance
                if total >= needed:
                    key = (successes, accumulated + total)
                    if key not in release_values:
                        release_values[key] = utility(*key)
                    value += weight * release_values[key]
                elif total + turns_left * best_roll >= needed:
                    following[total] = following.get(total, 0.) + .6 * weight
        pending = following
        if sum(pending.values()) < 1e-12:
            break
    return value

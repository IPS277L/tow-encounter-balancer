"""Bounded automatic Faith choices from actual present bodies and GM offers.

This is a deterministic combat policy, not a rule entitlement or future-roll
oracle. Native preparers retain payment, Tests, hands and consequence owners.
World opportunities are finite concrete sources; they are not idle actions to
repeat while an encounter waits for its round limit.
"""
from __future__ import annotations

from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId as P
from towr.domain.faith_world_prayer_models import WindsMode
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_side,pc_actor_inventory,pc_active_actor_ids
from towr.domain.pc_battlefield_models import battlefield_range,_zone_distance
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_prayer_intent_models import PcFaithPrayerChoice
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation


def _actor(state,*,ordinary=True):
    from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
    from towr.domain.pc_melee_models import PcMeleePolicy
    if type(state) is not PcMeleeState:raise TypeError('Faith tactics require the actual complete native frame')
    validate_pc_melee_state_source(state)
    if (state.battlefield is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or not state.live_party or not state.live_enemies):return None
    turn=state.round_state.active_turn
    if turn is not None:
        from towr.domain.pc_bilocation_combat import active_bilocation_channel
        if active_bilocation_channel(state) is not None:
            return None
        if any(not slot.closed for slot in turn.action_slots) or ordinary and turn.action_slots:return None
        actor=turn.actor_id
    else:
        if state.round_state.round_complete:return None
        eligible = state.round_state.next_turn_entity_ids
        actor=next((name for name in pc_active_actor_ids(state,state.round_state.next_side)
            if name in eligible),None)
        if actor is None:return None
    if actor in state.source.pc_activation_order and state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:
        return None
    owner=actor_faith(state,actor)
    if owner is None or not owner.observance.benefits_active:return None
    if owner.current_consciousness is not None and not owner.current_consciousness.conscious:return None
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids,pc_justice_pending_effect
    injury=pc_actor_injury(state,actor)
    if (_confirmed_dead(state,actor,injury) or injury.conditions.has(Condition.DEFENCELESS)
            or actor in pc_justice_defeated_actor_ids(state) or pc_justice_pending_effect(state) is not None
            or not returned_body_allows_actions(state,actor)):return None
    return actor


def choose_pc_faith_miracle(state,*,free_only=False):
    from towr.domain.pc_miracle_models import select_pc_miracle
    actor=_actor(state,ordinary=False)
    return None if actor is None else select_pc_miracle(state,actor,free_only=free_only)


def pc_faith_contact_must_continue(state,actor):
    """Keep the last actual contact holding an unresolved mortal cause alive."""
    from dataclasses import replace
    from towr.domain.faith_morr_death_models import MorrMortalityLedger
    from towr.domain.faith_prayer_test_models import _same
    for ward in state.morr_protections:
        if type(ward) is not MorrMortalityLedger or not _same(ward,replace(ward)):
            raise TypeError('Morr contact policy retains its actual canonical mortality ledger')
        if ward.dead or not ward.pending_causes:continue
        active=tuple(contact for contact in ward.current_contacts if contact.active)
        if active and all(contact.activation.actor_id==actor for contact in active):return True
    return False


def _context(state):return state.source.battlefield.faith_context


def _prayers(state,actor,prayer=None):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    return tuple(proof for proof in state.history if type(proof) is PcPrayerEffectProof
        and proof.action.source_request.actor_id==actor
        and (prayer is None or proof.action.source_request.prayer_id is prayer))


def _active(state,prayer,targets):
    from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
    return any(row.active and row.activation.prayer_id is prayer and row.activation.target_ids==targets
        for row in pc_active_prayer_sources(state))


def _living(state,actor,*,allied):
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    placed={row.entity_id for row in state.battlefield.spatial.placements}
    side=pc_actor_side(state,actor)
    return tuple(name for name in pc_active_actor_ids(state) if name in placed
        and (pc_actor_side(state,name) is side)==allied
        and not _confirmed_dead(state,name,pc_actor_injury(state,name)))


def _near(state,actor,target,maximum=R.LONG):
    if actor==target:return True
    order=(R.CLOSE,R.SHORT,R.MEDIUM,R.LONG,R.EXTREME)
    return order.index(battlefield_range(state.battlefield,actor,target))<=order.index(maximum)


def _has_profile(state,actor,*,endurance=False):
    """Unknown opaque stats are unavailable, never inferred from a name."""
    if actor in state.source.pc_activation_order:
        pc=state.source.participant(actor).pc
        characteristic=pc.toughness if endurance else getattr(pc,'reason',None)
        rating=pc.endurance if endurance else getattr(pc,'willpower',None)
        return characteristic is not None and characteristic>0 and rating is not None and rating>0
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_companion(state,actor) is not None or pc_summon(state,actor) is not None:return True
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source,pc_npc_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    source=pc_npc_creature_source(state,actor)
    if type(source) is FullCreatureSource:
        from towr.domain.test_models import Skill
        skill=Skill.ENDURANCE if endurance else Skill.WILLPOWER
        return source.characteristic_for_skill(skill)>0 and source.skill_rating(skill)>0
    if source is not None:
        rating=getattr(source,'endurance' if endurance else 'willpower',None)
        characteristic=getattr(source,'toughness' if endurance else 'reason',None)
        return rating is not None and rating>0 and characteristic is not None and characteristic>0
    if not endurance:return False
    from towr.domain.pc_book_npc_test_sources import book_prayer_endurance_profile
    from towr.domain.test_models import Skill
    definition=pc_npc_source(state,actor).definition
    return book_prayer_endurance_profile(definition) is not None or any(row.skill is Skill.ENDURANCE for row in definition.protection)


def _choice(actor,prayer,target=None,**extras):
    return PcFaithPrayerChoice(actor,prayer,(actor if target is None else target,),**extras)


def _tears(state,actor,allies):
    if not _has_profile(state,actor):return None
    from towr.domain.pc_prayer_effect_models import pc_prayer_healing_history,pc_prayer_injury_id
    history=pc_prayer_healing_history(state)
    candidates=[]
    for target in allies:
        injury=pc_actor_injury(state,target)
        if type(injury) is not CharacterInjuryState or not _near(state,actor,target,R.CLOSE):continue
        for wound in injury.wounds:
            if wound.healed or not wound.effect_resolved:continue
            identifier=pc_prayer_injury_id(state,target,wound.sequence)
            if not history.may_attempt(actor,target,identifier):continue
            context=_context(state)
            restoration=next((row for row in (() if context is None else context.terminal_restorations)
                if row.target_id==target and row.entry_id is wound.entry_id),None)
            if wound.table_total>=24 and restoration is None:continue
            candidates.append((wound.table_total,target,wound.sequence,None if restoration is None else restoration.id))
    if not candidates:return None
    _,target,sequence,restoration=max(candidates,key=lambda row:row[0])
    return _choice(actor,P.SHALLYAS_TEARS,target,wound_sequence=sequence,subject_id=restoration)


def _bitter(state,actor,allies):
    if _context(state) is None or not _has_profile(state,actor):return None
    from towr.domain.pc_bitter_hand_models import pc_bitter_hand_intent
    intent=pc_bitter_hand_intent(state,actor)
    if intent is not None:return _choice(actor,P.BITTER_CARTHASIS,intent.target_id,
        touch_hand=intent.touch_hand,ailment_ids=intent.ailment_ids,bitter_treatment_id=intent.treatment_id)
    from towr.domain.pc_ailment_prayer_models import pc_ailment_state
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    hands=pc_actor_usable_hands(state,actor)
    inventory=pc_actor_inventory(state,actor)
    if not hands or inventory is None:return None
    trapped={row.weapon_id for row in state.briarroot_bindings if row.attacker_id==actor}
    hands=tuple(hand for hand in hands if not any(item.id in trapped and item.location is WeaponItemLocation.HELD
        and item.grip in (hand,WeaponGrip.BOTH) for item in inventory.items))
    if not hands:return None
    for offer in _context(state).ailment_treatments:
        if offer.actor_id!=actor or offer.target_id==actor or offer.target_id not in allies:continue
        if not _near(state,actor,offer.target_id,R.CLOSE):continue
        current=pc_ailment_state(state,offer.target_id)
        selected=tuple(row.id for row in current.ailments if row.id in offer.available_ailment_ids)
        if (actor not in state.source.pc_activation_order and offer.complication_on_success_counts
                and offer.priest_defeat_disposition is None
                and any(Condition.STAGGERED in row.conditions for row in current.ailments if row.id in selected)):
            continue
        if selected:return _choice(actor,P.BITTER_CARTHASIS,offer.target_id,touch_hand=hands[0],
            ailment_ids=selected,bitter_treatment_id=offer.id)
    return None


def _morr(state,actor,allies):
    from towr.domain.pc_morr_hand_models import pc_morr_hand_intent
    intent=pc_morr_hand_intent(state,actor)
    if intent is not None:return _choice(actor,P.STAY_MORRS_HAND,intent.target_id)
    if pc_faith_contact_must_continue(state,actor):return None
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    owner=actor_faith(state,actor)
    if (owner.current_consciousness is None or len(pc_actor_usable_hands(state,actor))<2
            or pc_actor_inventory(state,actor) is None):return None
    if any(row.attacker_id==actor and row.weapon_id in {item.id for item in pc_actor_inventory(state,actor).items
            if item.location is WeaponItemLocation.HELD} for row in state.briarroot_bindings):return None
    for target in allies:
        if not _near(state,actor,target,R.CLOSE):continue
        injury=pc_actor_injury(state,target)
        if not injury.conditions.has(Condition.CRITICALLY_INJURED):continue
        if any(row.target_id==target and any(contact.active for contact in row.current_contacts)
                for row in state.morr_protections):continue
        return _choice(actor,P.STAY_MORRS_HAND,target)
    return None


def _beacon(state,actor,allies):
    if not _has_profile(state,actor):return None
    from towr.domain.pc_prayer_rally_models import _ongoing
    targets=[];useful=False
    for target in allies:
        if not _near(state,actor,target,R.SHORT):continue
        injury=pc_actor_injury(state,target)
        removable=injury.conditions.conditions-_ongoing(state,target,injury)
        if Condition.BROKEN in removable:useful=True
        if Condition.STAGGERED in removable:targets.append(target);useful=True
    if useful:return _choice(actor,P.BEACON_OF_RIGHTEOUS_VIRTUE,additional_ally_ids=tuple(targets))
    return None


def _weapon(state,actor,prayer,foes):
    if not foes:return None
    from towr.domain.faith_weapon_prayer_models import faith_prayer_weapon_kinds
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    inventory=pc_actor_inventory(state,actor)
    if inventory is None:return None
    usable=set(pc_actor_usable_hands(state,actor))
    for item in inventory.items:
        occupied={WeaponGrip.LEFT,WeaponGrip.RIGHT} if item.grip is WeaponGrip.BOTH else {item.grip}
        if (item.location is WeaponItemLocation.HELD and item.kind in faith_prayer_weapon_kinds(prayer)
                and occupied<=usable and not _active(state,prayer,(item.id,))):
            return _choice(actor,prayer,item.id)
    return None


def _world_used(state,actor,prayer,subject):
    for proof in _prayers(state,actor,prayer):
        result=getattr(proof.effect,'effect',None)
        if result is None:continue
        if prayer is P.LORD_OF_THE_WILD:
            # A recast Spectral Steed can reuse the rider's mount ID. The
            # finite GM offer, including its occurrence, owns this one attempt.
            from towr.domain.pc_beast_command_models import declared_beast_offer
            value=declared_beast_offer(proof.action.source_request.source,result)

        elif prayer is P.RHYAS_SHELTER:value=result.offer.shelter_id
        elif prayer is P.RHYAS_HARVEST:value=result.offer.batch_id
        elif prayer is P.RHYAS_CHILDREN:value=result.census
        elif prayer is P.WINDS_FAIR_AND_FOUL:value=(result.ship.ship_id,result.mode)
        elif prayer is P.RICH_MAN_POOR_MAN_BEGGAR_THIEF:value=result.setting.id
        elif prayer is P.SHACKLES_OF_TRUTH:value=result.gaze.connection_id
        elif prayer is P.EAGLES_EYES:value=result.initial_view.eagle_id
        elif prayer is P.AN_INVITATION:value=result.before.id
        elif prayer is P.TRUTH_WILL_OUT:value=result.facts
        else:raise ValueError('world policy requires its closed concrete Prayer family')
        if value==subject:return True
    return False


def _world_choice(state,actor,prayer):
    context=_context(state);world=None if context is None else context.world
    if world is None:return None
    if prayer is P.LORD_OF_THE_WILD:
        if not _has_profile(state,actor):return None
        from towr.domain.pc_beast_command_models import available_beast_offers
        for declared,row in available_beast_offers(state, actor):
            if (row.within_understanding and not row.great_danger and not row.far_from_hunting_grounds
                    and not _world_used(state,actor,prayer,declared)):
                return _choice(actor,prayer,row.beast_id,subject_id=row.intended_order_id)
    elif prayer is P.RHYAS_SHELTER:
        for row in world.shelter_offers:
            if row.actor_id==actor and row.in_wilderness and not _world_used(state,actor,prayer,row.shelter_id):
                return _choice(actor,prayer,subject_id=row.shelter_id)
    elif prayer is P.RHYAS_HARVEST:
        for row in world.harvest_offers:
            if row.actor_id==actor and not _world_used(state,actor,prayer,row.batch_id):
                return _choice(actor,prayer,subject_id=row.batch_id)
    elif prayer is P.RHYAS_CHILDREN:
        if world.living_census is not None and not _world_used(state,actor,prayer,world.living_census):
            return _choice(actor,prayer,optional_test=_has_profile(state,actor))
    elif prayer is P.WINDS_FAIR_AND_FOUL:
        for row in world.ships:
            if actor in row.blessing_access_actor_ids and not _world_used(state,actor,prayer,(row.ship_id,WindsMode.FAIR)):
                return _choice(actor,prayer,row.ship_id,winds_mode=WindsMode.FAIR)
            sight=next((sight for sight in world.ship_sights
                if sight.observer_id==actor and sight.ship_id==row.ship_id and sight.visible),None)
            if sight is not None and not _world_used(state,actor,prayer,(row.ship_id,WindsMode.FOUL)):
                return _choice(actor,prayer,row.ship_id,winds_mode=WindsMode.FOUL,subject_id=sight.id)
    elif prayer is P.RICH_MAN_POOR_MAN_BEGGAR_THIEF:
        for row in world.social_settings:
            if not _world_used(state,actor,prayer,row.id):
                allies=tuple(target for target in _living(state,actor,allied=True)
                    if target!=actor and _near(state,actor,target,R.SHORT))
                optional=bool(allies) and _has_profile(state,actor)
                return _choice(actor,prayer,subject_id=row.id,optional_test=optional,
                    additional_ally_ids=allies if optional else ())
    elif prayer is P.SHACKLES_OF_TRUTH:
        for row in world.gazes:
            if row.observer_id==actor and row.held and _near(state,actor,row.target_id,R.SHORT
                    ) and not _world_used(state,actor,prayer,row.connection_id):
                return _choice(actor,prayer,row.target_id,subject_id=row.id)
    elif prayer is P.EAGLES_EYES:
        for row in world.eagle_views:
            if row.owner_actor_id==actor and row.within_mile_confirmed and not _world_used(state,actor,prayer,row.eagle_id):
                return _choice(actor,prayer,subject_id=row.eagle_id)
    elif prayer is P.AN_INVITATION:
        from towr.domain.pc_object_prayer_models import pc_fastener_histories
        zone=state.battlefield.spatial.placement_for(actor).zone_id
        for history in pc_fastener_histories(state):
            row=history.current
            close=any(set(pair)=={actor,row.id} for pair in state.battlefield.close_pairs)
            if row.secured and (row.zone_id==zone or close):return _choice(actor,prayer,row.id)
    elif prayer is P.TRUTH_WILL_OUT:
        from towr.domain.pc_object_prayer_models import pc_current_deceptions
        facts=pc_current_deceptions(state)
        if any(actor in row.nearby_actor_ids for row in facts) and not _world_used(state,actor,prayer,facts):
            return _choice(actor,prayer)
    return None


def _combat_choice(state,actor,prayer,allies,foes):
    from towr.domain.pc_platter_models import platter_violent_targets
    if prayer in (P.BLAZING_SUN,P.DROWNED_MANS_FACE,P.LAST_RITES):
        foes=platter_violent_targets(state,actor,foes)
    if prayer is P.BLAZING_SUN:
        allies=platter_violent_targets(state,actor,allies)
    if prayer in (P.WINTERS_BITE,P.HAMMER_OF_SIGMAR,P.SWORD_OF_JUSTICE):return _weapon(state,actor,prayer,foes)
    if prayer is P.HOWL_OF_THE_WOLF:
        from towr.domain.pc_battlefield_models import battlefield_is_midair
        context=_context(state)
        if (context is None or not foes or _prayers(state,actor,prayer) or battlefield_is_midair(state.battlefield,actor)
                or context.summon_defeat_disposition is None):return None
        if context.portal_scene is not None:
            zone=state.battlefield.spatial.placement_for(actor).zone_id
            relevant=tuple(row.shape.boundary_id for row in context.portal_scene.boundaries if zone in row.shape.zone_ids)
            if relevant:
                if not context.summon_arrival_same_portal_side_confirmed:return None
                from towr.domain.pc_portal_prayer_models import pc_portal_sides
                sides=pc_portal_sides(state)
                if any(not any(row.actor_id==actor and row.boundary_id==boundary and row.zone_id==zone
                    for row in sides) for boundary in relevant):return None
        return _choice(actor,prayer)
    if prayer in (P.HOARFROSTS_CHILL,P.SHIELD_OF_MYRMIDIA,P.HEED_NOT_THE_WITCH,P.STAGS_LEAP,P.WATERWALK):
        if not foes or _active(state,prayer,(actor,)):return None
        if prayer is P.HEED_NOT_THE_WITCH:
            from towr.domain.pc_magic_actor_models import actor_magic_capable
            if not any(actor_magic_capable(state,target) for target in foes):return None
        elif prayer is P.STAGS_LEAP:
            from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
            from towr.domain.movement_models import MovementSpeed
            if pc_battlefield_actor_speed(state,actor) is MovementSpeed.FAST:return None
            if all(_near(state,actor,target,R.CLOSE) for target in foes):return None
        elif prayer is P.WATERWALK:
            context=_context(state)
            world=None if context is None else context.world
            water=state.source.battlefield.water
            zone=state.battlefield.spatial.placement_for(actor).zone_id
            wet=water is not None and (any(row.zone_id==zone for row in water.zones)
                or any(row.origin_zone_id==zone for row in water.passages)
                    and any(not _near(state,actor,target,R.CLOSE) for target in foes))
            if not wet and (world is None or not any(row.actor_id==actor
                    and (row.at_sea or row.fallen_into_open_water) for row in world.manann_water)):return None
        elif prayer is P.SHIELD_OF_MYRMIDIA:
            from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
            placed={row.entity_id for row in state.battlefield.spatial.placements}
            if any(row.active and row.activation.prayer_id is prayer
                    and row.activation.actor_id in placed
                    and pc_actor_side(state,row.activation.actor_id) is pc_actor_side(state,actor)
                    and _near(state,actor,row.activation.actor_id,R.SHORT) for row in pc_active_prayer_sources(state)):return None
        return _choice(actor,prayer)
    if prayer is P.TANGLEFOOT:
        context=_context(state)
        world=None if context is None else context.world
        if world is None:return None
        origin=state.battlefield.spatial.placement_for(actor).zone_id
        for row in world.vegetation:
            if (row.vegetation_present and _zone_distance(state.battlefield.spatial.graph,origin,row.zone_id)<=2
                    and any(state.battlefield.spatial.placement_for(target).zone_id==row.zone_id for target in foes)
                    and not _active(state,prayer,(row.zone_id,))):return _choice(actor,prayer,row.zone_id)
    elif prayer is P.DROWNED_MANS_FACE:
        if _has_profile(state,actor):
            for target in foes:
                if _near(state,actor,target) and _has_profile(state,target,endurance=True):return _choice(actor,prayer,target)
    elif prayer is P.BLAZING_SUN:
        zone=state.battlefield.spatial.placement_for(actor).zone_id
        affected=tuple(target for target in foes if state.battlefield.spatial.placement_for(target).zone_id==zone
            and not pc_actor_injury(state,target).conditions.has(Condition.BLINDED))
        harm=tuple(target for target in allies if target!=actor and state.battlefield.spatial.placement_for(target).zone_id==zone
            and not pc_actor_injury(state,target).conditions.has(Condition.BLINDED))
        if affected and len(affected)>len(harm):return _choice(actor,prayer)
    elif prayer is P.MARTYR:
        from towr.domain.pc_martyr_prayer_models import pc_active_martyr_sources
        for target in allies:
            if target==actor or not _near(state,actor,target):continue
            injury=pc_actor_injury(state,target)
            if type(injury) is CharacterInjuryState and any(not wound.healed for wound in injury.wounds) and not any(
                    row.activation.target_ids==(target,) for row in pc_active_martyr_sources(state)):
                context=_context(state)
                if type(pc_actor_injury(state,actor)) is not CharacterInjuryState and (
                        context is None or context.martyr_defeat_disposition is None):continue
                return _choice(actor,prayer,target)
    elif prayer is P.LAST_RITES:
        from towr.domain.pc_summon_registry_models import pc_creature_undead_status
        for target in foes:
            from towr.domain.pc_undead_minion_models import pc_undead_minion_source
            if (pc_creature_undead_status(state,target) is True or pc_undead_minion_source(state,target) is not None
                    ) and _near(state,actor,target,R.CLOSE):
                return _choice(actor,prayer,target)
        from towr.domain.pc_last_rites_models import pc_last_rites_corpse_facts,pc_last_rites_necromancy_permitted
        for corpse in pc_last_rites_corpse_facts(state):
            if actor in corpse.ritual_access_actor_ids and pc_last_rites_necromancy_permitted(state,corpse):
                return _choice(actor,prayer,corpse.corpse_id)
    elif prayer is P.PORTALS_THRESHOLD:
        context=_context(state)
        scene=None if context is None else context.portal_scene
        if scene is None or not _has_profile(state,actor):return None
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        existing={row.threshold.shape.boundary_id for row in pc_portal_histories(state) if row.active}
        for offer in scene.boundaries:
            if actor in offer.accessible_actor_ids and offer.shape.boundary_id not in existing:
                return _choice(actor,prayer,offer.shape.boundary_id)
    return None


PRAYER_PRIORITY=(P.SHALLYAS_TEARS,P.BITTER_CARTHASIS,P.STAY_MORRS_HAND,
    P.BEACON_OF_RIGHTEOUS_VIRTUE,P.LAST_RITES,P.SHIELD_OF_MYRMIDIA,P.HEED_NOT_THE_WITCH,
    P.HOARFROSTS_CHILL,P.WINTERS_BITE,P.HAMMER_OF_SIGMAR,P.SWORD_OF_JUSTICE,P.HOWL_OF_THE_WOLF,
    P.MARTYR,P.STAGS_LEAP,P.WATERWALK,P.TANGLEFOOT,P.PORTALS_THRESHOLD,
    P.BLAZING_SUN,P.DROWNED_MANS_FACE,P.LORD_OF_THE_WILD,P.AN_INVITATION,P.TRUTH_WILL_OUT,
    P.RHYAS_SHELTER,P.RHYAS_HARVEST,P.RHYAS_CHILDREN,P.WINDS_FAIR_AND_FOUL,
    P.RICH_MAN_POOR_MAN_BEGGAR_THIEF,P.SHACKLES_OF_TRUTH,P.EAGLES_EYES)
_WORLD_PRAYERS=frozenset((P.LORD_OF_THE_WILD,P.AN_INVITATION,P.TRUTH_WILL_OUT,
    P.RHYAS_SHELTER,P.RHYAS_HARVEST,P.RHYAS_CHILDREN,P.WINDS_FAIR_AND_FOUL,
    P.RICH_MAN_POOR_MAN_BEGGAR_THIEF,P.SHACKLES_OF_TRUTH,P.EAGLES_EYES))


def _prayer_choice(state,actor,prayer,allies,foes):
    if prayer is P.SHALLYAS_TEARS:return _tears(state,actor,allies)
    if prayer is P.BITTER_CARTHASIS:return _bitter(state,actor,allies)
    if prayer is P.STAY_MORRS_HAND:return _morr(state,actor,allies)
    if prayer is P.BEACON_OF_RIGHTEOUS_VIRTUE:return _beacon(state,actor,allies)
    if prayer in _WORLD_PRAYERS:return _world_choice(state,actor,prayer)
    if prayer in PRAYER_PRIORITY:return _combat_choice(state,actor,prayer,allies,foes)
    raise ValueError('automatic action selection requires one of the 29 action Prayers')


def choose_pc_faith_prayer(state)->PcFaithPrayerChoice|None:
    actor=_actor(state)
    if actor is None:return None
    granted=actor_faith(state,actor).observance.miracles.access.prayers
    if not granted:return None
    allies=_living(state,actor,allied=True);foes=_living(state,actor,allied=False)
    if pc_actor_injury(state,actor).conditions.has(Condition.BROKEN):
        if any(state.battlefield.spatial.placement_for(target).zone_id==state.battlefield.spatial.placement_for(actor).zone_id
                for target in foes):return None
        return _beacon(state,actor,allies) if P.BEACON_OF_RIGHTEOUS_VIRTUE in granted else None
    from towr.domain.pc_pit_of_despair_models import pit_allows_prayer
    from towr.domain.pc_morr_hand_models import pc_morr_hand_intent
    from towr.domain.pc_bitter_hand_models import pc_bitter_hand_intent
    if pit_allows_prayer(state,actor,P.STAY_MORRS_HAND) and pc_morr_hand_intent(state,actor) is not None:
        return _morr(state,actor,allies)
    if pit_allows_prayer(state,actor,P.BITTER_CARTHASIS) and pc_bitter_hand_intent(state,actor) is not None:
        return _bitter(state,actor,allies)
    for prayer in PRAYER_PRIORITY:
        if prayer not in granted or not pit_allows_prayer(state,actor,prayer):continue
        choice=_prayer_choice(state,actor,prayer,allies,foes)
        if choice is not None:return choice
    return None

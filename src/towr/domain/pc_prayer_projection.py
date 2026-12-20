"""Concrete native payment and Prayer effects, before frame materialization.

The journal owns ordering/source admission. Each change here uses the same
actual body and physical inventory as ordinary combat, including Morr wards.
"""
from dataclasses import replace


def apply_pc_prayer_effect(before,proof,updates):
    from towr.domain.pc_prayer_effect_models import PcTearsPrayerEffect
    from towr.domain.pc_morr_body_models import morr_character_body,put_morr_body
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.injury_models import CharacterInjuryState
    action=proof.action;actor=action.source_request.actor_id
    protections=list(updates['morr_protections'])
    for index,ledger in enumerate(protections):
        if ledger.target_id==actor and type(ledger.state) is CharacterInjuryState:
            touch=action.source_request.touch_hand
            price=MorrBodyUse(proof.id+':body-use',actor,ledger.state,MorrBodyUseKind.PRAYER,
                () if touch is None else (touch,),
                morr_character_body(before,actor).body_facts)
            ledger=append_morr_mortality(ledger,price)
            if ledger.state!=action.actor_injury:
                raise ValueError('native Prayer body price differs from its actual protected actor')
            protections[index]=ledger
    updates['morr_protections']=tuple(protections)
    put_morr_body(before,updates,actor,injury=action.actor_injury,
        terminal_body=next((row.terminal_wounds for row in protections if row.target_id==actor),()))
    updates['round_state']=action.prayer.round_state
    if actor in before.source.pc_activation_order:
        updates['party']=tuple(replace(row,fate=action.actor_fate) if row.actor_id==actor else row for row in updates['party'])
    if type(proof.effect) is PcTearsPrayerEffect:
        _apply_tears(before,proof,updates)
    from towr.domain.pc_prayer_rally_models import PcBeaconPrayerEffect,apply_pc_beacon_effect
    if type(proof.effect) is PcBeaconPrayerEffect:
        apply_pc_beacon_effect(before,proof,updates)
    from towr.domain.pc_prayer_condition_models import PcBlazingPrayerEffect,apply_pc_blazing_effect
    if type(proof.effect) is PcBlazingPrayerEffect:
        apply_pc_blazing_effect(before,proof,updates)
    from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect,apply_pc_world_effect
    if type(proof.effect) is PcWorldPrayerEffect:
        apply_pc_world_effect(before,proof,updates)
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect,apply_pc_drowned_effect
    if type(proof.effect) is PcDrownedPrayerEffect:
        apply_pc_drowned_effect(before,proof,updates)
    from towr.domain.pc_object_prayer_models import PcObjectPrayerEffect,apply_pc_object_effect
    if type(proof.effect) is PcObjectPrayerEffect:
        apply_pc_object_effect(before,proof,updates)
    from towr.domain.pc_ailment_prayer_models import PcBitterPrayerEffect,apply_pc_bitter_effect
    if type(proof.effect) is PcBitterPrayerEffect:
        apply_pc_bitter_effect(before,proof,updates)
    from towr.domain.pc_last_rites_models import PcLastRitesPrayerEffect,apply_pc_last_rites_effect
    if type(proof.effect) is PcLastRitesPrayerEffect:
        apply_pc_last_rites_effect(before,proof,updates)
    from towr.domain.pc_portal_prayer_models import PcPortalPrayerEffect,apply_pc_portal_effect
    if type(proof.effect) is PcPortalPrayerEffect:
        apply_pc_portal_effect(before,proof,updates)
    from towr.domain.pc_summon_models import PcSummonPrayerEffect,apply_pc_summon
    if type(proof.effect) is PcSummonPrayerEffect:
        apply_pc_summon(before,proof,updates)
    from towr.domain.pc_prayer_test_fate_models import apply_pc_prayer_test_fates
    apply_pc_prayer_test_fates(before,proof,updates)
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates['magic_modifiers']=consume_magic_modifiers(before.magic_modifiers,proof)


def _apply_tears(before,proof,updates):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_prayer_healing_models import MorrPrayerHealing
    from towr.domain.pc_prayer_effect_models import pc_prayer_healing_history
    from towr.domain.faith_healing_prayer_models import ShallyaHealingHistory,ShallyaTearsOutcome
    from towr.domain.pc_heavy_wound_models import PcBodyFactKind
    effect=proof.effect;healing=effect.healing;target=healing.target_id
    consume_pc_prayer_test(before,updates,healing.test)
    protections=list(updates['morr_protections'])
    ledger=next((row for row in protections if row.target_id==target),None)
    injury=healing.after
    terminal=pc_actor_character_body(MorrPhysicalView(before,updates),target).terminal_body
    if ledger is not None and healing.outcome is ShallyaTearsOutcome.IMMEDIATE:
        history=ShallyaHealingHistory((*pc_prayer_healing_history(before).events,healing))
        ledger=append_morr_mortality(ledger,MorrPrayerHealing(healing,history,restoration=effect.restoration))
        injury=ledger.state;terminal=ledger.terminal_wounds
        protections=[ledger if row.target_id==target else row for row in protections]
    updates['morr_protections']=tuple(protections)
    put_pc_prayer_healed_body(before,updates,target,injury,terminal)


def put_pc_prayer_healed_body(before,updates,target,injury,terminal):
    """One actual healing owner for immediate/deferred body cleanup, without pickups."""
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.pc_heavy_wound_models import PcBodyFactKind
    view=MorrPhysicalView(before,updates)
    body=pc_actor_character_body(view,target)
    from towr.domain.pc_terminal_body_models import retain_returned_body
    terminal=retain_returned_body(body,terminal)
    healed_sequences={row.sequence for row in injury.wounds if row.healed}
    facts=tuple(row for row in body.body_facts if row.wound_sequence not in healed_sequences
        or row.kind in (PcBodyFactKind.LOST_ARM,PcBodyFactKind.LOST_LEG))
    timed=tuple(row for row in body.timed_wounds if row.effect in injury.active_wound_effects)
    body=replace(body,injury=injury,body_facts=facts,timed_wounds=timed,terminal_body=terminal)
    if target in before.source.pc_activation_order:
        updates['party']=tuple(body if row.actor_id==target else row for row in view.party)
    else:
        from towr.domain.pc_npc_champion_models import npc_champion_updates
        updates.update(npc_champion_updates(view,target,body=body))


def consume_pc_prayer_test(before,updates,test):
    """Commit a real Prayer Test's next-Test price to its actual actor body."""
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_character_body
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_test_models import MorrTestConsumption
    from towr.domain.injury_models import CharacterInjuryState,WoundRestrictionEffect,WoundRestriction
    from towr.domain.pc_magic_models import consume_magic_modifiers
    modifiers = updates.get('magic_modifiers',before.magic_modifiers)
    remaining = consume_magic_modifiers(modifiers,test.test)
    if remaining != modifiers:
        updates['magic_modifiers'] = remaining
    actor=test.source.actor_id
    view=MorrPhysicalView(before,updates)
    original=pc_actor_injury(view,actor)
    if type(original) is not CharacterInjuryState or not any(type(row) is WoundRestrictionEffect
            and row.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for row in original.active_wound_effects):return
    receipt=MorrTestConsumption(actor,original,test.source.test,test.test)
    protections=list(updates['morr_protections'])
    caster_ledger=next((row for row in protections if row.target_id==actor),None)
    if caster_ledger is not None:
        caster_ledger=append_morr_mortality(caster_ledger,receipt)
        protections=[caster_ledger if row.target_id==actor else row for row in protections]
    updates['morr_protections']=tuple(protections)
    put_morr_body(before,updates,actor,injury=receipt.state,terminal_body=pc_actor_character_body(view,actor).terminal_body)

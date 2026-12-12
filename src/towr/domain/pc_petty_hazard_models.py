"""Settle declared magic Hazards using admitted movement and combat turns."""
from towr.domain.pc_improvised_spell_models import PcPettySpell, PettyEffect, PettyHazardTrigger


def validate_petty_hazard_order(state, proof):
    """Prevent voluntary progress from skipping a due exposure in replay."""
    spec = state.source.battlefield
    if spec is None or not (any(spell.standing_hazard for spell in spec.petty_spells)
            or any(row.hazard is not None for row in spec.combustible_objects)):
        return
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_melee_result_models import PcTurnEndProof, PcIncapacitatedTurnEndProof, pc_proof_executes_action
    from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
    from towr.domain.pc_faith_battle_end_models import PcFaithBattleEndProof
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.turn_models import CombatActionSlotResult, CombatTurnStartResult, CombatRoundAdvanceResult
    if (type(proof) in (CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult,PcSpellRoundAdvanceProof,
            PcTurnEndProof,PcIncapacitatedTurnEndProof,PcCompanionWaitProof,PcBeastTurnEndProof,PcOngoingBattleEndProof,
            PcFaithBattleEndProof,PcMiracleProof,PcMorrPrayerResult,PcPrayerEffectProof)
            or pc_proof_executes_action(proof)):
        exposure=expected_petty_hazard_exposure(state)
        if exposure is not None:
            source='Petty' if exposure.task.hazard_rule_id is None else 'burning object'
            raise ValueError(f'settle the actual {source} Hazard exposure before continuing the turn')


def _entered_zones_for_proof(proof, before, after):
    from towr.domain.pc_battlefield_manoeuvre_models import (
        PcBattlefieldCarefulProof, PcBattlefieldChargeProof, PcBattlefieldRunProof,
    )
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_beast_movement_models import PcBeastMovementProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof
    from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_summon_models import PcSummonPrayerEffect
    from towr.domain.pc_water_hazard_models import _movement_segments
    paths = {}
    if type(proof) is PcBattlefieldMoveProof and proof.movement_result is not None:
        paths[proof.actor_id] = proof.movement_result.traversed_zone_ids
    elif type(proof) is PcBrokenMoveProof:
        paths[proof.actor_id] = proof.result.traversed_zone_ids
    elif type(proof) is PcFaithFreeMoveResult:
        paths[proof.request.actor_id] = proof.movement_result.traversed_zone_ids
    elif type(proof) is PcBeastMovementProof:
        paths[proof.actor_id] = proof.intent.traversed_zone_ids
    elif type(proof) is PcShortSizeHidingProof and proof.result.free_movement_result is not None:
        paths[proof.actor_id] = proof.result.free_movement_result.traversed_zone_ids
    elif type(proof) is PcBattlefieldCarefulProof:
        paths[proof.actor_id] = proof.result.traversed_zone_ids
    elif type(proof) is PcBattlefieldRunProof:
        paths[proof.actor_id] = (proof.result.destination_zone_id,)
        if proof.extension_result is not None and proof.extension_result.athletics_test_result.succeeded:
            paths[proof.actor_id] += (proof.extension_result.destination_zone_id,)
    elif type(proof) is PcBattlefieldChargeProof:
        paths[proof.actor_id] = tuple(zone for zone in (proof.request.intermediate_zone_id,
            after.spatial.placement_for(proof.actor_id).zone_id) if zone is not None)
    segments = _movement_segments(proof)
    for segment in segments:
        actor = segment.request.plan.actor_id
        paths[actor] = (*paths.get(actor,()), *segment.completed_zone_ids)
    old = {row.entity_id: row.zone_id for row in before.spatial.placements}
    arrivals = ()
    if type(proof) is PcMiracleProof:
        arrivals = tuple(arrival.actor_id for arrival in proof.reinforcements)
    elif type(proof) is PcPrayerEffectProof and type(proof.effect) is PcSummonPrayerEffect:
        arrivals = (proof.effect.creature.actor_id,)
    for row in after.spatial.placements:
        if row.entity_id in old and old[row.entity_id]!=row.zone_id:
            paths.setdefault(row.entity_id,(row.zone_id,))
        elif row.entity_id in arrivals:
            paths.setdefault(row.entity_id,(row.zone_id,))
    return tuple((actor,old.get(actor),path) for actor,path in paths.items() if actor in old or actor in arrivals)


def _hazard_zones(state, lifetime, spell):
    anchor = lifetime.instance.preflight.selected_target_id
    return frozenset((anchor, *(f'{state.source.facts.zone_id}:zone:{zone}' for zone in spell.extra_zones)))


def expected_petty_hazard_exposure(state):
    """Return one actual outstanding entry or end-of-turn exposure."""
    spec = state.source.battlefield
    if (spec is None or not (any(spell.standing_hazard for spell in spec.petty_spells)
            or any(row.hazard is not None for row in spec.combustible_objects))
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_battlefield_models import build_pc_battlefield
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_after_history_entry
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
    from towr.domain.pc_magic_models import PcPettyHazardExposure, spell_effect_potency
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    active = []
    for lifetime in pc_cast_spell_lifetimes(state):
        cast, = completed_casting_proofs((state.history[lifetime.creation_history_index],))
        spell = cast.spell_id
        if type(spell) is PcPettySpell and spell.effect is PettyEffect.HAZARD and lifetime.active:
            active.append((lifetime,cast,spell,_hazard_zones(state,lifetime,spell)))
    live = frozenset(pc_active_actor_ids(state))
    exposed = {proof.id for proof in state.history if type(proof) is PcPettyHazardExposure}

    def exposure(cast,spell,actor,event):
        if actor not in live or not spell.affects_side(pc_actor_side(state,cast.actor_id),pc_actor_side(state,actor)):
            return None
        identifier = f'{cast.request.id}:hazard:{event}:{len(actor)}:{actor}'
        if identifier in exposed:
            return None
        if not spell_effect_potency(state,actor,cast.ongoing_origin.instance.preflight.definition,
                cast.ongoing_origin.instance.preflight.source.base_potency):
            return None
        task = PcMagicTask(identifier,PcMagicTaskKind.SPELL_HAZARD,actor,spell_hazard=spell.hazard,
            hazard_cast_id=cast.request.id,hazard_defeat_disposition=spell.hazard.profile_defeat_disposition)
        return PcPettyHazardExposure(cast.request.id,cast.actor_id,task)

    from towr.domain.pc_formal_spell_scene_models import combustible_hazard_task, ground_zone_id
    from towr.domain.pc_magic_models import PcMagicEffectProof
    fires = []
    objects = {row.id: row for row in spec.combustible_objects if row.hazard is not None}
    if objects:
        casts = completed_casting_proofs(state.history)
        for index, proof in enumerate(state.history):
            if type(proof) is not PcMagicEffectProof or proof.task.kind is not PcMagicTaskKind.IGNITE_OBJECT:
                continue
            obj = objects.get(proof.task.target_id)
            if obj is None:
                continue
            cast = next(row for row in casts if row.targets is not None and row.targets.selected_target_id==obj.id
                and any(effect.resolution_id==proof.task.id for effect in row.targets.follow_ups))
            fires.append((index,cast,obj.hazard,ground_zone_id(state,obj.zone)))
    if not active and not fires:
        return None

    def fire_exposure(cast,hazard,actor,event):
        if actor not in live:
            return None
        task=combustible_hazard_task(cast,hazard,actor,event)
        if task.id in exposed:
            return None
        return PcPettyHazardExposure(cast.request.id,cast.actor_id,task)

    by_entry = tuple(row for row in active if PettyHazardTrigger.ENTRY in row[2].hazard.triggers)
    fire_entry = tuple(row for row in fires if PettyHazardTrigger.ENTRY in row[2].triggers)
    if by_entry or fire_entry:
        from towr.domain.pc_terminal_equipment_models import native_terminal_equipment_changes
        terminal = native_terminal_equipment_changes(state)
        field = build_pc_battlefield(spec,state.source.player_activation_order,state.source.enemy_activation_order,
            state.source.facts.zone_id)
        for index, proof in enumerate(state.history):
            after = pc_battlefield_after_history_entry(state,field,index,proof,terminal.get(index,()))
            if after is not field:
                for actor,origin,path in _entered_zones_for_proof(proof,field,after):
                    for lifetime,cast,spell,zones in by_entry:
                        if index <= lifetime.creation_history_index:
                            continue
                        for leg,(previous,destination) in enumerate(zip((origin,*path),path)):
                            if previous not in zones and destination in zones:
                                due = exposure(cast,spell,actor,f'entry:{index}:{leg}')
                                if due is not None:
                                    return due
                    for ignition,cast,hazard,zone in fire_entry:
                        if index <= ignition:
                            continue
                        for leg,(previous,destination) in enumerate(zip((origin,*path),path)):
                            if previous!=zone and destination==zone:
                                due=fire_exposure(cast,hazard,actor,f'entry:{index}:{leg}')
                                if due is not None:
                                    return due
            field = after
    if _end_phase_ready(state):
        actor = state.round_state.active_turn.actor_id
        position = next((row.zone_id for row in state.battlefield.spatial.placements if row.entity_id == actor),None)
        for _,cast,spell,zones in active:
            if position in zones and PettyHazardTrigger.TURN_END in spell.hazard.triggers:
                due = exposure(cast,spell,actor,f'turn-end:{state.round_state.round_number}')
                if due is not None:
                    return due
        for _,cast,hazard,zone in fires:
            if position==zone and PettyHazardTrigger.TURN_END in hazard.triggers:
                due=fire_exposure(cast,hazard,actor,f'turn-end:{state.round_state.round_number}')
                if due is not None:
                    return due
    return None

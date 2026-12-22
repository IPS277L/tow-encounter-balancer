"""Reserved PC encounter actions: resolve proofs, leave journal ownership to the loop."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState, PcMeleeProof
    from towr.rules.dice import RandomSource
    from towr.rules.test_resolution import TestDecisionProvider

from dataclasses import replace
from towr.domain.condition_models import Condition
from towr.domain.pc_aim_models import PcAimProof, build_pc_aim
from towr.domain.pc_battlefield_manoeuvre_models import (
    PcBattlefieldChargeProof,
    PcBattlefieldRunProof,
    battlefield_after_manoeuvre,
    build_pc_battlefield_charge,
    build_pc_battlefield_run,
    build_pc_battlefield_run_extension,
    current_pc_charge,
    proposed_pc_battlefield_manoeuvre,
)
from towr.domain.pc_battlefield_movement_models import (
    PcBattlefieldRecoverProof,
    battlefield_recovered_injury,
    build_pc_battlefield_npc_recover,
    pc_battlefield_npc_recover_selected,
)
from towr.domain.pc_battlefield_musician_models import (
    PcMusicianRecoverProof,
    build_pc_musician_action,
    build_pc_musician_recover,
)
from towr.domain.pc_bestigor_models import expected_pc_npc_blood_rage, pc_bestigor_glorious_source
from towr.domain.pc_blunderbuss_models import pc_blunderbuss_snapshot
from towr.domain.pc_bound_object_models import selected_bound_weapon_instance
from towr.domain.pc_briarroot_models import PcBriarrootReleaseProof, build_briarroot_release
from towr.domain.pc_briarroot_weapon_models import (
    build_briarroot_weapon_pickup,
    can_pickup_briarroot_weapon,
    complete_briarroot_pc_pickup,
    complete_briarroot_weapon_pickup,
)
from towr.domain.pc_demigryph_models import expected_pc_demigryph_intent
from towr.domain.pc_flagellant_models import (
    PcNpcRecoverProof,
    build_pc_npc_recover,
    flagellant_recovered_injury,
)
from towr.domain.pc_generated_talents import expected_wild_attack, pending_wild_attack
from towr.domain.pc_help_models import build_pc_help_action, pc_attack_help_applications
from towr.domain.pc_magic_models import build_pc_casting_request, guarded_casting_test
from towr.domain.pc_medical_tactics import MedicalActionKind
from towr.domain.pc_melee_result_models import (
    PcAttackProof,
    PcHelpProof,
    PcNpcHelpProof,
    PcRecoverProof,
    build_pc_melee_attack,
    build_pc_melee_recover,
    pc_is_casting_action,
    pc_melee_briarroot_recovery,
    pc_melee_briarroot_weapon_recovery,
    pc_melee_net_recovery,
    pc_melee_selected_action,
)
from towr.domain.pc_musician_effect_models import PcMusicianActionProof
from towr.domain.pc_musician_equipment_models import plan_musician_equipment
from towr.domain.pc_net_models import expected_pc_npc_net_draw
from towr.domain.pc_npc_aim_models import PcNpcAimProof, build_npc_aim
from towr.domain.pc_npc_help_models import build_pc_npc_help_action, pc_npc_attack_help_applications
from towr.domain.pc_npc_ranged_models import (
    PcNpcRangedReloadProof,
    build_pc_npc_ranged_reload,
    complete_pc_npc_ranged_shot,
)
from towr.domain.pc_npc_shield_models import build_npc_shield_pickup, complete_npc_shield_pickup
from towr.domain.pc_ongoing_spell_models import is_ongoing_dispel_action
from towr.domain.pc_potion_models import build_pc_potion_recover, selected_pc_potion
from towr.domain.pc_ranged_models import (
    PcRangedReloadProof,
    build_pc_ranged_reload,
    complete_pc_ranged_shot,
)
from towr.domain.pc_shield_models import complete_pc_shield_pickup
from towr.domain.pc_weighted_net_models import (
    PcNetPickupProof,
    PcNetRecoverKind,
    PcNetReleaseProof,
    build_weighted_net_pickup,
    build_weighted_net_release,
    complete_weighted_net_throw,
    weighted_net_item,
    weighted_net_pickup_item,
    weighted_net_release_item,
)
from towr.domain.recover_models import _expected_recover_execution
from towr.domain.reload_models import _complete_reload_action_after_test
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind, ManoeuvreKind
from towr.engine.pc_test_execution import resolve_pc_test as _resolve_pc_test
from towr.rules.aim_resolution import execute_aim_action
from towr.rules.attack_action_execution import _complete_attack_action, _validate_attack_action_slot
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.automatic_help_resolution import execute_automatic_help_action
from towr.rules.battlefield_musician_resolution import complete_battlefield_musician_action
from towr.rules.charge_action_execution import _complete_charge_movement_after_test
from towr.rules.help_resolution import _complete_help_action
from towr.rules.kernel import _resolve_kernel_attack_after_test
from towr.rules.protection_preparation import prepare_protection
from towr.rules.recover_resolution import (
    _complete_condition_removal_after_test,
    execute_recover_action,
)
from towr.rules.run_action_execution import (
    _complete_run_athletics_extension_after_test,
    execute_run_action,
)
from towr.rules.test_resolution import RerollAllFailures, resolve_test


def resolve_reserved_pc_step(state: PcMeleeState, rng: RandomSource, decisions: TestDecisionProvider) -> PcMeleeProof:
    """Resolve one step of the reserved action; never mutate state or journal."""
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    decisions=pc_martyr_decisions(state,decisions)
    turn = state.round_state.active_turn
    if turn is None or not turn.action_slots or turn.action_slots[-1].closed:
        raise ValueError('action execution requires an unexecuted reserved slot')
    actor = turn.actor_id
    declaration = turn.action_slots[-1].declaration
    from towr.domain.pc_fascinating_rift_models import rift_run_selected
    if declaration.manoeuvre is ManoeuvreKind.RUN and rift_run_selected(state):
        return _resolve_manoeuvre_step(state, rng, decisions)
    if declaration.manoeuvre is ManoeuvreKind.MOVE_QUIETLY:
        from towr.engine.pc_short_size_execution import execute_short_size_hiding
        proof = execute_short_size_hiding(state, rng, decisions)
        if proof is None:
            raise ValueError('reserved Move Quietly requires its actual hiding opportunity')
        return proof
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:
        kind=declaration.kind
        if kind is CombatActionKind.MANOEUVRE:
            return _resolve_manoeuvre_step(state,rng,decisions)
        if kind is CombatActionKind.RECOVER:
            return _resolve_bilocation_recover(state,rng,decisions)
        if kind is CombatActionKind.AIM:
            return _resolve_aim_step(state,rng,decisions)
        if kind is CombatActionKind.IMPROVISE:
            from towr.domain.turn_models import ImproviseKind
            if declaration.improvise_kind is ImproviseKind.SKILL:
                return _resolve_reload_step(state,rng,decisions)
            proof=_resolve_magic_step(state,rng,decisions)
            if proof is not None:
                return proof
        raise ValueError('Bilocation action requires its actual non-interacting body')
    from towr.domain.pc_vehicle_models import execute_vehicle_reserved
    vehicle=execute_vehicle_reserved(state,rng,decisions)
    if vehicle is not None:return vehicle
    from towr.domain.pc_innate_priest_models import INNATE_BEACON_DECLARATION,resolve_innate_beacon
    if declaration==INNATE_BEACON_DECLARATION:return resolve_innate_beacon(state,rng,decisions)
    from towr.domain.pc_taal_priest_models import TAAL_INNATE_TANGLEFOOT_DECLARATION,build_innate_tanglefoot
    if declaration==TAAL_INNATE_TANGLEFOOT_DECLARATION:return build_innate_tanglefoot(state)
    from towr.domain.pc_charging_bull_models import CHARGING_BULL_DECLARATION,resolve_charging_bull
    if declaration==CHARGING_BULL_DECLARATION:return resolve_charging_bull(state,rng,decisions)
    from towr.domain.pc_swarm_environment_models import SWARM_ENVIRONMENT_DECLARATION,resolve_swarm_environment_test
    if declaration==SWARM_ENVIRONMENT_DECLARATION:return resolve_swarm_environment_test(state,rng,decisions)
    from towr.domain.pc_cooler_heads_models import COOLER_HEADS_DECLARATION, resolve_cooler_heads_action
    if declaration == COOLER_HEADS_DECLARATION:
        return resolve_cooler_heads_action(state,rng,decisions)
    from towr.domain.pc_monster_breath_models import monster_breath_action,build_monster_breath
    if declaration.kind is CombatActionKind.IMPROVISE and declaration==monster_breath_action(state):
        return build_monster_breath(state)
    from towr.domain.pc_apparition_models import REASSURE
    if turn.action_slots[-1].declaration == REASSURE:
        from towr.engine.pc_apparition_execution import execute_apparition_reassurance
        return execute_apparition_reassurance(state,rng,decisions)
    if declaration.kind is CombatActionKind.RECOVER:
        from towr.domain.pc_enchanted_drinks_models import selected_whisper_use, build_whisper_recover
        if selected_whisper_use(state) is not None:
            return build_whisper_recover(state)
        from towr.domain.pc_gauntlet_models import selected_gauntlet_pickup,build_gauntlet_pickup
        if selected_gauntlet_pickup(state) is not None:
            return build_gauntlet_pickup(state)
    if declaration.kind is CombatActionKind.RECOVER:
        from towr.domain.pc_vitae_models import build_vitae, selected_vitae
        if selected_vitae(state) is not None:
            return build_vitae(state)
        from towr.domain.pc_spectral_steed_models import build_spectral_mount, spectral_mount_available
        if spectral_mount_available(state) is not None:
            return build_spectral_mount(state)
    if turn.action_slots[-1].declaration.kind is CombatActionKind.ATTACK:
        from towr.engine.pc_necromancy_item_execution import execute_skull_strike
        skull_strike = execute_skull_strike(state,rng,decisions)
        if skull_strike is not None:
            return skull_strike
        from towr.engine.pc_spatial_illusion_execution import execute_beast_action
        illusion = execute_beast_action(state,rng,decisions,paid=True)
        if illusion is not None:
            return illusion
    from towr.domain.pc_earth_spirit_models import EARTH_SPIRIT_COMMAND
    if turn.action_slots[-1].declaration == EARTH_SPIRIT_COMMAND:
        from towr.engine.pc_earth_spirit_execution import execute_earth_spirit_order
        from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
        exhale=expected_whisper_speech_exhale(state,'spirit_paid')
        if exhale is not None:return exhale
        return execute_earth_spirit_order(state,rng,decisions)
    from towr.domain.pc_pit_of_despair_models import PIT_DIG, PIT_ESCAPE, PcPitRelease, pit_release_source
    if turn.action_slots[-1].declaration in (PIT_DIG,PIT_ESCAPE):
        source = pit_release_source(state)
        if source is None:
            raise ValueError('reserved Pit release requires its actual buried creature')
        identifier,burial,test = source
        if test is None:
            return PcPitRelease(identifier,actor,burial)
        if actor in state.source.pc_activation_order:
            result,decline,glorious,_ = _resolve_pc_test(state,actor,Skill.BRAWN,test,rng,decisions,allow_honour=False)
        else:
            result,decline,glorious = resolve_test(test,rng,decisions=decisions),None,None
        return PcPitRelease(identifier,actor,burial,result,decline,glorious)
    if turn.action_slots[-1].declaration.manoeuvre is ManoeuvreKind.CHARIOT_CONTROL:
        from towr.domain.pc_chariot_models import (
            PcChariotControlProof, chariot_control_test, selected_pc_chariot_crossing,
        )
        crossing = selected_pc_chariot_crossing(state)
        if crossing is None:
            raise ValueError('reserved chariot manoeuvre requires its actual available crossing')
        test = chariot_control_test(state,crossing)
        if actor in state.source.pc_activation_order:
            roll,decline,glorious,test = _resolve_pc_test(state,actor,Skill.DEXTERITY,test,rng,decisions)
        else:
            roll,decline,glorious = resolve_test(test,rng,decisions=decisions),None,None
        return PcChariotControlProof(crossing,test,roll,decline,glorious)
    if turn.action_slots[-1].quick_throw is not None:
        from towr.domain.pc_npc_shield_models import expected_npc_shield_drop
        from towr.domain.pc_npc_weapon_inventory import expected_npc_weapon_equip
        from towr.domain.pc_shield_models import expected_pc_shield_release
        from towr.domain.pc_weapon_inventory import expected_pc_weapon_swap
        return (expected_npc_shield_drop(state) or expected_pc_shield_release(state)
            or expected_pc_weapon_swap(state) or expected_npc_weapon_equip(state)
            or expected_wild_attack(state)
            or _resolve_attack_step(state, rng, decisions))
    from towr.domain.pc_help_models import selected_scene_help
    if (turn.action_slots[-1].declaration.kind is CombatActionKind.HELP
            and selected_scene_help(state) is not None):
        return _resolve_help_step(state, rng, decisions)
    from towr.domain.pc_medical_tactics import committed_medical_intent, MedicalActionKind
    medical_intent = committed_medical_intent(state)
    if medical_intent is not None and medical_intent.choice.kind is MedicalActionKind.SURGERY:
        return _resolve_medical_step(state, rng, decisions, medical_intent)
    from towr.domain.pc_golden_voice_models import build_pc_golden_voice
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale=expected_whisper_speech_exhale(state,'golden_paid')
    if exhale is not None:return exhale
    voice=build_pc_golden_voice(state)
    if voice is not None:return voice
    from towr.engine.pc_scrutiny_execution import execute_pc_scrutiny
    from towr.engine.pc_perception_execution import execute_pc_perception
    perception=execute_pc_perception(state,rng,decisions)
    if perception is not None:return perception
    scrutiny=execute_pc_scrutiny(state,rng,decisions)
    if scrutiny is not None:return scrutiny
    from towr.engine.pc_persuade_execution import execute_persuade
    persuasion=execute_persuade(state,rng,decisions)
    if persuasion is not None:return persuasion
    from towr.engine.pc_distraction_execution import execute_pc_distract
    distract = execute_pc_distract(state, rng, decisions)
    if distract is not None:
        return distract
    from towr.domain.pc_crystal_ball_models import CRYSTAL_BALL_ACTION
    from towr.domain.pc_silver_horn_models import SILVER_HORN_ACTION
    from towr.domain.pc_brayhorn_models import BRAYHORN_ACTION
    if declaration in (SILVER_HORN_ACTION,BRAYHORN_ACTION):
        from towr.engine.pc_silver_horn_execution import execute_silver_horn_action
        return execute_silver_horn_action(state,rng,decisions)
    if declaration == CRYSTAL_BALL_ACTION:
        from towr.engine.pc_crystal_ball_execution import execute_crystal_ball_study
        return execute_crystal_ball_study(state,rng,decisions)
    from towr.engine.pc_investigation_execution import execute_pc_investigation
    investigation = execute_pc_investigation(state,rng,decisions,incidental=False)
    if investigation is not None:
        return investigation
    from towr.domain.pc_condition_recover_models import build_condition_recover
    recovery = build_condition_recover(state)
    if recovery is not None:
        return resolve_condition_recover(state,recovery,rng,decisions)
    from towr.domain.pc_hold_line_models import expected_pc_hold_line_intent
    hold_line_intent=expected_pc_hold_line_intent(state)
    if hold_line_intent is not None:return hold_line_intent
    from towr.engine.pc_beast_execution import resolve_pc_beast_reserved
    beast=resolve_pc_beast_reserved(state,rng,decisions)
    if beast is not None:return beast
    if medical_intent is not None:
        return _resolve_medical_step(state, rng, decisions, medical_intent)
    from towr.domain.pc_oath_models import lady_prayer_selected, build_pc_lady_prayer, PcLadyPrayerProof
    if lady_prayer_selected(state):
        from towr.domain.talent_lady_prayer_models import execute_lady_prayer
        return PcLadyPrayerProof(execute_lady_prayer(build_pc_lady_prayer(state)))
    demigryph_intent = expected_pc_demigryph_intent(state)
    if demigryph_intent is not None:
        return demigryph_intent
    wild = expected_wild_attack(state)
    if wild is not None:
        return wild
    if pc_melee_selected_action(state) is CombatActionKind.MANOEUVRE and current_pc_charge(state, actor) is None:
        return _resolve_manoeuvre_step(state, rng, decisions)
    from towr.domain.pc_musician_tactics import committed_musician_intent
    music = committed_musician_intent(state)
    if music is not None:
        return _resolve_musician_step(state, rng, decisions, music)
    magic = _resolve_magic_step(state, rng, decisions)
    if magic is not None:
        return magic
    if pc_melee_selected_action(state) is CombatActionKind.AIM:
        return _resolve_aim_step(state, rng, decisions)
    if pc_melee_selected_action(state) is CombatActionKind.IMPROVISE:
        return _resolve_reload_step(state, rng, decisions)
    if pc_melee_selected_action(state) is CombatActionKind.RECOVER:
        return _resolve_recover_step(state, rng, decisions)
    if pc_melee_selected_action(state) is CombatActionKind.HELP:
        return _resolve_help_step(state, rng, decisions)
    return _resolve_attack_step(state, rng, decisions)


def _resolve_medical_step(state, rng, decisions, medical_intent):
    """Execute the committed medical choice; retain its physical proof."""
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    choice = medical_intent.choice
    from towr.domain.pc_medical_models import build_medical_treatment, complete_medical_treatment, build_medical_surgery, complete_medical_surgery, PcMedicalTreatmentProof, PcMedicalSurgeryProof
    if choice.pickup_tool:
        from towr.domain.pc_medical_equipment_models import build_medical_tool_recover, complete_medical_tool_recover
        request = build_medical_tool_recover(state)
        return complete_medical_tool_recover(state, execute_recover_action(request, rng))
    else:
        surgery = choice.kind is MedicalActionKind.SURGERY
        if surgery:
            request, hand = build_medical_surgery(state, choice.target_id, choice.wound_sequence)
            test_request = request.dexterity_test
            skill = Skill.DEXTERITY
        else:
            request = build_medical_treatment(state, choice.target_id, choice.wound_sequence)
            test_request = request.test
            skill = Skill.RECALL
        test = decline = glorious = None
        effective = test_request
        if test_request is not None:
            if actor in scenario.pc_activation_order:
                test, decline, glorious, effective = _resolve_pc_test(state, actor, skill, test_request, rng, decisions)
            else:
                test = resolve_test(test_request, rng, decisions=decisions)
        if surgery:
            result = complete_medical_surgery(replace(request, dexterity_test=effective), test)
            return PcMedicalSurgeryProof(request, hand, result, decline, glorious)
        else:
            prepared = request if effective is test_request else replace(request, recover=replace(request.recover, choice=replace(request.recover.choice, recall_test=effective)))
            return PcMedicalTreatmentProof(request, complete_medical_treatment(prepared, test), decline, glorious)


def _resolve_manoeuvre_step(state, rng, decisions):
    """Execute the reserved movement with its actual scene and Tests."""
    from towr.domain.pc_portal_manoeuvre_models import (
        pc_portal_manoeuvre_pending,build_pc_portal_manoeuvre,execute_pc_portal_manoeuvre,
    )
    if pc_portal_manoeuvre_pending(state):
        return execute_pc_portal_manoeuvre(build_pc_portal_manoeuvre(state),rng,decisions)
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    proposal = proposed_pc_battlefield_manoeuvre(state)
    if proposal is None:
        raise ValueError('reserved Manoeuvre lost its actual positioning proposal')
    target = proposal.target_id
    previous = state.battlefield
    decline = glorious = None
    if proposal.kind is ManoeuvreKind.MOVE_CAREFULLY:
        from towr.domain.pc_battlefield_manoeuvre_models import build_pc_battlefield_careful, PcBattlefieldCarefulProof
        from towr.rules.move_carefully_resolution import execute_move_carefully_action
        request = build_pc_battlefield_careful(state, target)
        result = execute_move_carefully_action(request)
        return PcBattlefieldCarefulProof(request, result, previous, battlefield_after_manoeuvre(state, result, target), target_id=target)
    elif proposal.kind is ManoeuvreKind.CHARGE:
        request = build_pc_battlefield_charge(state, target)
        effective = request.athletics_test
        test = None
        if effective is not None:
            if actor in scenario.pc_activation_order:
                test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.ATHLETICS, request.athletics_test, rng, decisions)
            else:
                test = resolve_test(effective, rng, decisions=decisions)
        result = _complete_charge_movement_after_test(replace(request, athletics_test=effective), test)
        return PcBattlefieldChargeProof(request, result, previous, battlefield_after_manoeuvre(state, result, target), decline, glorious)
    else:
        request = build_pc_battlefield_run(state, target)
        result = execute_run_action(request)
        extension = build_pc_battlefield_run_extension(state, result, target)
        completed = None
        if extension is not None:
            effective = extension.athletics_test
            if actor in scenario.pc_activation_order:
                test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.ATHLETICS, extension.athletics_test, rng, decisions)
            else:
                test = resolve_test(effective, rng, decisions=decisions)
            completed = _complete_run_athletics_extension_after_test(replace(extension, athletics_test=effective), test)
        return PcBattlefieldRunProof(request, result, previous, battlefield_after_manoeuvre(state, result, target, extension_result=completed), extension_request=extension, extension_result=completed, fate_decline=decline, glorious=glorious, target_id=target)


def _resolve_musician_step(state, rng, decisions, music):
    """Execute the committed musician choice without journal ownership."""
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    if music is not None and music.choice.music_pickup:
        request = build_pc_musician_recover(state)
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        result = expected_pc_standard_recover(request)
        equipment = plan_musician_equipment(state, actor, music.choice.music_item_id, pickup=True)
        if equipment is None:
            raise ValueError('committed music pickup lost its actual dropped instrument')
        return PcMusicianRecoverProof(result, equipment)
    elif music is not None:
        request = build_pc_musician_action(state, item_id=music.choice.music_item_id)
        if actor in scenario.pc_activation_order:
            test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.LEADERSHIP, request.leadership_test, rng, decisions)
            result = complete_battlefield_musician_action(replace(request, leadership_test=effective), test)
            return PcMusicianActionProof(result, decline, glorious)
        else:
            test = resolve_test(request.leadership_test, rng, decisions=decisions)
            return PcMusicianActionProof(complete_battlefield_musician_action(request, test))


def _resolve_magic_step(state, rng, decisions):
    """Resolve the selected casting, bound-object or ongoing-dispel step."""
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_grimoire_models import grimoire_pickup_selected,build_grimoire_recover,complete_grimoire_recover
    if grimoire_pickup_selected(state,actor):
        return complete_grimoire_recover(state,execute_recover_action(build_grimoire_recover(state),rng))
    if pc_is_casting_action(state):
        request = build_pc_casting_request(state)
        if actor in scenario.pc_activation_order:
            test, decline, glorious, _ = _resolve_pc_test(state, actor, Skill.WILLPOWER, guarded_casting_test(request.casting_request), rng, decisions)
        else:
            test = resolve_test(guarded_casting_test(request.casting_request), rng, decisions=decisions)
            decline = glorious = None
        from towr.domain.pc_countercasting_models import complete_pc_casting_test
        return complete_pc_casting_test(state, test, decline, glorious)
    elif selected_bound_weapon_instance(state) is not None:
        from towr.domain.pc_bound_object_models import build_pc_bound_weapon_destruction, complete_pc_bound_weapon_destruction
        request = build_pc_bound_weapon_destruction(state)
        test = decline = glorious = None
        if request.test is not None:
            if actor in scenario.pc_activation_order:
                test, decline, glorious, _ = _resolve_pc_test(state, actor, Skill.BRAWN, request.test, rng, decisions)
            else:
                test = resolve_test(request.test, rng, decisions=decisions)
        return complete_pc_bound_weapon_destruction(state, test, decline, glorious)
    elif is_ongoing_dispel_action(state):
        from towr.domain.pc_ongoing_spell_models import selected_ongoing_dispel, build_ongoing_dispel_test, complete_ongoing_dispel_test
        from towr.domain.magic_willpower_models import guarded_magic_willpower_test
        instance_id = selected_ongoing_dispel(state)
        request = build_ongoing_dispel_test(state, instance_id)
        guarded = guarded_magic_willpower_test(request)
        if actor in scenario.pc_activation_order:
            test, decline, glorious, _ = _resolve_pc_test(state, actor, Skill.WILLPOWER, guarded, rng, decisions)
        else:
            test = resolve_test(guarded, rng, decisions=decisions)
            decline = glorious = None
        return complete_ongoing_dispel_test(state, instance_id, test, decline, glorious)


def _resolve_aim_step(state, rng, decisions):
    """Resolve Aim for its actual PC/NPC actor."""
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    from towr.domain.talent_careful_aim_models import careful_aim_application
    if actor not in scenario.pc_activation_order:
        request = build_npc_aim(state)
        result = execute_aim_action(request, rng, decisions=decisions)
        return PcNpcAimProof(request, result, careful_aim=careful_aim_application(state, result))
    else:
        request = build_pc_aim(state)
        from towr.rules.aim_resolution import _complete_aim_action_after_test
        test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.AWARENESS, request.awareness_test, rng, decisions)
        result = _complete_aim_action_after_test(replace(request, awareness_test=effective), test)
        return PcAimProof(request, result, decline, glorious=glorious, careful_aim=careful_aim_application(state, result))


def _resolve_reload_step(state, rng, decisions):
    """Resolve the selected Reload and retain PC Fate separately."""
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    if actor not in scenario.pc_activation_order:
        request = build_pc_npc_ranged_reload(state)
        test = resolve_test(request.dexterity_test, rng, decisions=decisions)
        return PcNpcRangedReloadProof(request, _complete_reload_action_after_test(request, test))
    else:
        request = build_pc_ranged_reload(state)
        test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.DEXTERITY, request.dexterity_test, rng, decisions)
        result = _complete_reload_action_after_test(replace(request, dexterity_test=effective), test)
        return PcRangedReloadProof(request, result, decline, glorious)


def resolve_condition_recover(state, request, rng, decisions):
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    if request.choice.test_skill is Skill.LEADERSHIP:
        from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
        exhale=expected_whisper_speech_exhale(state,'rally')
        if exhale is not None:return exhale
    test = request.choice.test
    decline = glorious = None
    if request.actor_id in state.source.pc_activation_order:
        result, decline, glorious, test = _resolve_pc_test(
            state,request.actor_id,request.choice.test_skill,test,rng,decisions)
    else:
        result = resolve_test(test,rng,decisions=decisions)
    choice = replace(request.choice,test=test)
    completed = _expected_recover_execution(replace(request,choice=choice),
        _complete_condition_removal_after_test(choice,result))
    return PcConditionRecoverProof(request,completed,decline,glorious)


def _resolve_recover_step(state, rng, decisions):
    """Resolve the selected Recover variant before projecting its proof."""
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_thieving_blighter_models import expected_stolen_item_pickup
    stolen=expected_stolen_item_pickup(state,paid=True)
    if stolen is not None:return stolen
    from towr.domain.pc_summoned_attack_models import pc_wolf_current_body
    natural_wolf=pc_wolf_current_body(state,actor)
    from towr.domain.pc_magic_weapon_models import pc_hammer_retrieval_selected
    if natural_wolf is None and pc_hammer_retrieval_selected(state):
        from towr.domain.pc_hammer_recover_models import build_pc_hammer_retrieval, complete_pc_hammer_retrieval
        from towr.rules.recover_resolution import _complete_hammer_retrieval_after_test
        request = build_pc_hammer_retrieval(state)
        if actor in scenario.pc_activation_order:
            test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.BRAWN, request.choice.test, rng, decisions)
        else:
            effective = request.choice.test
            test = resolve_test(effective, rng, decisions=decisions)
            decline = glorious = None
        actual = replace(request, choice=replace(request.choice, test=effective))
        result = _expected_recover_execution(actual, _complete_hammer_retrieval_after_test(actual.choice, test))
        return complete_pc_hammer_retrieval(state, request, actual, result, decline, glorious)
    from towr.domain.pc_scarab_recover_models import selected_scarab_healing, build_scarab_healing
    if selected_scarab_healing(state) is not None:
        return build_scarab_healing(state)
    from towr.domain.pc_extinguish_models import pc_extinguish_selected
    if pc_extinguish_selected(state):
        return _resolve_extinguish(state,rng,decisions)
    recovery = pc_melee_net_recovery(state)
    weapon_recovery = pc_melee_briarroot_weapon_recovery(state)
    briarroot = pc_melee_briarroot_recovery(state)
    if briarroot is not None:
        request = build_briarroot_release(state, briarroot.id)
        decline = glorious = None
        effective = request.choice.test
        if actor in scenario.pc_activation_order:
            test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.BRAWN, request.choice.test, rng, decisions)
        else:
            test = resolve_test(effective, rng, decisions=decisions)
        choice = replace(request.choice, test=effective)
        result = _expected_recover_execution(replace(request, choice=choice), _complete_condition_removal_after_test(choice, test))
        bindings = tuple((item for item in state.briarroot_bindings if item.id != briarroot.id))
        return PcBriarrootReleaseProof(request, result, briarroot.id, state.briarroot_bindings, bindings if result.resolution.removed else state.briarroot_bindings, decline, glorious)
    if actor not in scenario.pc_activation_order and weapon_recovery is not None and can_pickup_briarroot_weapon(state, actor, weapon_recovery.weapon_id):
        request = build_briarroot_weapon_pickup(state, actor, weapon_recovery.weapon_id)
        actual = execute_recover_action(request, rng)
        return complete_briarroot_weapon_pickup(state, request, actual, weapon_recovery.weapon_id)
    from towr.engine.pc_distraction_execution import execute_distract_recovery
    distracted = execute_distract_recovery(state,rng,decisions)
    if distracted is not None:
        return distracted
    shield_pickup = build_npc_shield_pickup(state)
    if shield_pickup is not None:
        return complete_npc_shield_pickup(state, shield_pickup, execute_recover_action(shield_pickup, rng))
    elif recovery is not None and (not recovery.requires_approach):
        item = weighted_net_item(state, recovery.item_id)
        if recovery.kind is PcNetRecoverKind.RELEASE:
            request = build_weighted_net_release(state, recovery.target_id, recovery.item_id)
            decline = glorious = None
            effective = request.choice.test
            if actor in scenario.pc_activation_order:
                test, decline, glorious, effective = _resolve_pc_test(state, actor, Skill.BRAWN, request.choice.test, rng, decisions)
            else:
                test = resolve_test(effective, rng, decisions=decisions)
            choice = replace(request.choice, test=effective)
            result = _expected_recover_execution(replace(request, choice=choice), _complete_condition_removal_after_test(choice, test))
            after, battlefield = weighted_net_release_item(state, item.item_id, result)
            return PcNetReleaseProof(request, result, item.item_id, item, after, state.battlefield, battlefield, decline, glorious)
        else:
            request = build_weighted_net_pickup(state, recovery.item_id)
            result = execute_recover_action(request, rng, decisions=decisions)
            after, battlefield = weighted_net_pickup_item(state, item.item_id)
            return PcNetPickupProof(request, result, item.item_id, item, after, state.battlefield, battlefield)
    from towr.domain.pc_npc_potion_models import selected_npc_potion, build_npc_potion_recover
    if selected_npc_potion(state) is not None:
        return build_npc_potion_recover(state)
    if selected_pc_potion(state) is not None:
        return build_pc_potion_recover(state)
    if natural_wolf is not None:
        from towr.domain.pc_summon_tactics_models import build_pc_summon_recover
        request = build_pc_summon_recover(state)
        before = state.enemy(actor).state.injury
        actual = execute_recover_action(request, rng)
        return PcBattlefieldRecoverProof(request, actual, before, battlefield_recovered_injury(before, actual))
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if actor in pc_npc_actor_ids(state):
        magical = _resolve_npc_body_recover(state,rng)
        if magical is not None:
            return magical
        from towr.domain.pc_flagellant_models import pc_flagellant_recover_selected
        if not pc_flagellant_recover_selected(state,actor) and pc_battlefield_npc_recover_selected(state):
            request = build_pc_battlefield_npc_recover(state)
            before = state.enemy(actor).state.injury
            actual = execute_recover_action(request, rng)
            return PcBattlefieldRecoverProof(request, actual, before, battlefield_recovered_injury(before, actual))
        request = build_pc_npc_recover(state)
        before = state.enemy(actor).state.injury
        execution = execute_recover_action(request, rng)
        return PcNpcRecoverProof(request, execution, before, flagellant_recovered_injury(before, execution))
    else:
        request = build_pc_melee_recover(state)
        actual = execute_recover_action(request, rng, decisions=decisions)
        return PcRecoverProof(actual, briarroot_weapon_pickup=complete_briarroot_pc_pickup(state, actual), pc_shield_pickup=complete_pc_shield_pickup(state, actual))


def _resolve_extinguish(state,rng,decisions):
    from towr.domain.pc_extinguish_models import build_pc_extinguish, PcExtinguishProof
    request = build_pc_extinguish(state)
    effective = request.choice.test
    decline = glorious = None
    if request.actor_id in state.source.pc_activation_order:
        test,decline,glorious,effective = _resolve_pc_test(state,request.actor_id,Skill.ATHLETICS,
            effective,rng,decisions)
    else:
        test = resolve_test(effective,rng,decisions=decisions)
    choice = replace(request.choice,test=effective)
    result = _expected_recover_execution(replace(request,choice=choice),_complete_condition_removal_after_test(choice,test))
    return PcExtinguishProof(request,result,decline,glorious)


def _resolve_bilocation_recover(state,rng,decisions):
    from towr.domain.pc_enchanted_drinks_models import selected_whisper_use, build_whisper_recover
    if selected_whisper_use(state) is not None:
        return build_whisper_recover(state)
    from towr.domain.pc_condition_recover_models import build_condition_recover
    from towr.domain.pc_extinguish_models import pc_extinguish_selected
    from towr.domain.pc_medical_tactics import committed_medical_intent
    medical = committed_medical_intent(state)
    if medical is not None:
        return _resolve_medical_step(state,rng,decisions,medical)
    if pc_extinguish_selected(state):
        return _resolve_extinguish(state,rng,decisions)
    from towr.domain.pc_vitae_models import build_vitae, selected_vitae
    if selected_vitae(state) is not None:
        return build_vitae(state)
    condition = build_condition_recover(state)
    if condition is not None:
        return resolve_condition_recover(state,condition,rng,decisions)
    from towr.domain.pc_npc_potion_models import selected_npc_potion, build_npc_potion_recover
    if selected_npc_potion(state) is not None:
        return build_npc_potion_recover(state)
    if state.round_state.active_turn.actor_id in state.source.pc_activation_order:
        if selected_pc_potion(state) is not None:
            return build_pc_potion_recover(state)
        return PcRecoverProof(execute_recover_action(build_pc_melee_recover(state),rng,decisions=decisions))
    proof = _resolve_npc_body_recover(state,rng)
    if proof is None:
        raise ValueError('Bilocation Recover requires the actual NPC Wizard')
    return proof


def _resolve_npc_body_recover(state,rng):
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_npc_champion_models import is_npc_champion, npc_champion_recover_request, npc_champion_body, PcNpcChampionRecoverProof
    if is_npc_champion(state, actor):
        from towr.domain.pc_heavy_wound_models import critical_for_action
        request = npc_champion_recover_request(state)
        before = npc_champion_body(state, actor)
        actual = execute_recover_action(request, rng)
        injury = battlefield_recovered_injury(before.injury, actual)
        injury = critical_for_action(replace(before, injury=injury), CombatActionKind.RECOVER, removes_prone=before.injury.conditions.has(Condition.PRONE) and (not injury.conditions.has(Condition.PRONE)))
        return PcNpcChampionRecoverProof(request, actual, before.injury, injury)
    from towr.domain.pc_magic_models import npc_magic_recover_request, PcNpcMagicRecoverProof, _npc_magic_recovered_injury
    magic_recover = npc_magic_recover_request(state)
    if magic_recover is not None:
        before = state.enemy(actor).state.injury
        actual = execute_recover_action(magic_recover, rng)
        return PcNpcMagicRecoverProof(magic_recover, actual, before, _npc_magic_recovered_injury(before, actual))
    return None


def _resolve_help_step(state, rng, decisions):
    """Resolve the selected Help and its actual weapon/source effects."""
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_allies_in_arms_models import build_allies_in_arms_application
    from towr.domain.pc_help_models import selected_scene_help
    from towr.domain.pc_npc_help_models import pc_npc_help_beneficiary
    scene_help = selected_scene_help(state) is not None
    if not scene_help and pc_npc_help_beneficiary(state) is not None:
        request = build_pc_npc_help_action(state)
        return PcNpcHelpProof(request, execute_automatic_help_action(request))
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
        if actor in pc_npc_actor_ids(state):
            from towr.domain.pc_npc_normal_help_models import build_npc_normal_help_action, npc_normal_help_choice, npc_help_weapon_use, complete_npc_ranged_help
            request = build_npc_normal_help_action(state)
            test = resolve_test(request.help_test, rng)
            execution = _complete_help_action(request, test)
            decline = glorious = None
            weapon_use = npc_help_weapon_use(state, actor, request.help_skill)
            item = None if scene_help else npc_normal_help_choice(state).beneficiary_weapon_item_id
            ranged_use = complete_npc_ranged_help(state, request, execution)
        else:
            request = build_pc_help_action(state)
            test, decline, glorious, effective = _resolve_pc_test(state, actor, request.help_skill, request.help_test, rng, decisions)
            execution = _complete_help_action(replace(request, help_test=effective), test)
            from towr.domain.pc_help_models import pc_help_beneficiary_weapon, pc_selected_help_policy, pc_help_weapon_use
            from towr.domain.pc_ranged_models import complete_pc_ranged_help
            weapon_use = pc_help_weapon_use(state)
            item = None if scene_help else pc_help_beneficiary_weapon(state, pc_selected_help_policy(state))
            ranged_use = complete_pc_ranged_help(state, request, replace(request, help_test=effective), execution)
        return PcHelpProof(request, execution, decline, glorious, weapon_use=weapon_use, beneficiary_weapon_item_id=item, ranged_use=ranged_use, allies_in_arms=build_allies_in_arms_application(state, execution))


def _resolve_attack_step(state, rng, decisions):
    """Resolve the selected Attack or its next required preparation proof."""
    from towr.domain.pc_giant_models import execute_giant_roll,expected_giant_jump,expected_giant_unavailable
    giant_roll=execute_giant_roll(state,rng)
    if giant_roll is not None:return giant_roll
    jump=expected_giant_jump(state)
    if jump is not None:return jump
    unavailable=expected_giant_unavailable(state)
    if unavailable is not None:return unavailable
    scenario = state.source
    actor = state.round_state.active_turn.actor_id
    blood_rage = expected_pc_npc_blood_rage(state)
    if blood_rage is not None:
        return blood_rage
    net_draw = expected_pc_npc_net_draw(state)
    if net_draw is not None:
        return net_draw
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    weapon_intent = build_pc_attack_weapon_intent(state)
    request, protection_request = build_pc_melee_attack(state, weapon_intent=weapon_intent)
    from towr.domain.pc_glamourweave_models import attack_glamourweave, GlamourAttackKind
    glamour = attack_glamourweave(state,weapon_intent,GlamourAttackKind.ORDINARY)
    if glamour is not None:
        return glamour
    from towr.domain.pc_waaagh_models import expected_waaagh
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    cry = expected_waaagh(state,intent=weapon_intent)
    if cry is not None:
        return expected_whisper_speech_exhale(state,'waaagh') or cry
    from towr.domain.pc_mount_attack_models import pc_uses_mount_attack, build_pc_mounted_attack_intent
    mount_attack = build_pc_mounted_attack_intent(state, actor, request.target_id,mount_weapon=weapon_intent.mount_weapon) if weapon_intent.mount_attack else None
    protection = prepare_protection(protection_request)
    _validate_attack_action_slot(request)
    pc_actor = actor if actor in scenario.pc_activation_order else request.target_id if request.target_id in scenario.pc_activation_order else None
    traction_attack=weapon_intent.vehicle_animal is not None
    pc_test = None if pc_actor is None else request.kernel_request.attack.attacker_test if actor == pc_actor else request.kernel_request.attack.defender_test
    decline, glorious = (None, None)
    defender_decline=defender_glorious=None
    attack_request = request.kernel_request.attack
    if actor == pc_actor and traction_attack:
        attacker=resolve_test(attack_request.attacker_test,rng,decisions=decisions)
        if request.target_id in scenario.pc_activation_order and attack_request.defender_test is not None:
            defender,defender_decline,defender_glorious,effective_defender=_resolve_pc_test(state,
                request.target_id,protection.source_request.selected_skill,attack_request.defender_test,rng,decisions)
            attack_request=replace(attack_request,defender_test=effective_defender)
        else:defender=None if attack_request.defender_test is None else resolve_test(attack_request.defender_test,rng,decisions=decisions)
    elif actor == pc_actor:
        from towr.domain.pc_oath_models import attack_has_area_followups
        skill = weapon_intent.attack_skill
        attacker, decline, glorious, effective = _resolve_pc_test(state, pc_actor, skill, pc_test, rng, decisions, area_attack=attack_has_area_followups(attack_request))
        attack_request = replace(attack_request, attacker_test=effective)
        if request.target_id in scenario.pc_activation_order and attack_request.defender_test is not None:
            defender,defender_decline,defender_glorious,effective_defender=_resolve_pc_test(state,
                request.target_id,protection.source_request.selected_skill,attack_request.defender_test,rng,decisions)
            attack_request=replace(attack_request,defender_test=effective_defender)
        else:defender = None if attack_request.defender_test is None else resolve_test(attack_request.defender_test, rng, decisions=decisions)
    else:
        npc_glorious_source = None if traction_attack else pc_bestigor_glorious_source(state, actor)
        attacker = resolve_test(attack_request.attacker_test, rng, decisions=RerollAllFailures() if npc_glorious_source is not None or pending_wild_attack(state) is not None else decisions)
        if pc_actor is None:
            defender = None if attack_request.defender_test is None else resolve_test(attack_request.defender_test, rng, decisions=decisions)
        elif pc_test is None:
            defender = None
        else:
            skill = protection.source_request.selected_skill
            defender, decline, glorious, effective = _resolve_pc_test(state, pc_actor, skill, pc_test, rng, decisions)
            attack_request = replace(attack_request, defender_test=effective)
    attack = _resolve_attack_after_tests(attack_request, attacker, defender)
    effective_kernel = replace(request.kernel_request, attack=attack_request)
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    resolution = _resolve_kernel_attack_after_test(effective_kernel, attack, rng, decisions=pc_attack_decisions(state, request, decisions))
    execution = _complete_attack_action(replace(request, kernel_request=effective_kernel), resolution)
    ranged_shot = complete_pc_ranged_shot(state, request, replace(request, kernel_request=effective_kernel), execution) if mount_attack is None and actor == pc_actor and weapon_intent.attack_skill is Skill.SHOOTING else None
    npc_ranged_shot = complete_pc_npc_ranged_shot(state, request, replace(request, kernel_request=effective_kernel), execution) if mount_attack is None and actor != pc_actor and (weapon_intent.attack_skill is Skill.SHOOTING) else None
    proof = PcAttackProof(request, protection, execution, decline, glorious, pc_attack_help_applications(state, request.kernel_request.attack, mount_attack=mount_attack is not None or traction_attack, weapon_intent=weapon_intent),
        () if traction_attack else pc_npc_attack_help_applications(state, request.kernel_request.attack), npc_glorious_source=None if traction_attack else pc_bestigor_glorious_source(state, actor), ranged_shot=ranged_shot, npc_ranged_shot=npc_ranged_shot, mount_attack=mount_attack, weapon_intent=weapon_intent)
    proof=replace(proof,defender_fate_decline=defender_decline,defender_glorious=defender_glorious)
    proof = replace(proof, weighted_net_landing=complete_weighted_net_throw(state, request, execution))
    from towr.domain.pc_throwing_inventory_models import prepare_throwing_inventory
    from towr.domain.pc_weapon_area_models import weapon_area_snapshot
    proof = replace(proof, throwing_inventory=prepare_throwing_inventory(state, request, execution, weapon_intent.attack_use), weapon_area=weapon_area_snapshot(state, request, execution, weapon_intent.attack_use))
    from towr.domain.pc_hail_arrow_models import build_hail_arrow_shot
    proof=replace(proof,hail_arrow=build_hail_arrow_shot(state,request,execution,weapon_intent.attack_use))
    from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
    proof = replace(proof, magic_weapon=prepare_magic_weapon_attack(state, request, execution, weapon_intent))
    from towr.domain.pc_armour_bane_models import build_armour_bane_application
    proof = replace(proof, armour_bane=build_armour_bane_application(state, request, execution, weapon_intent.attack_use if mount_attack is None else None))
    return replace(proof, nearby_snapshot=pc_blunderbuss_snapshot(state, proof))

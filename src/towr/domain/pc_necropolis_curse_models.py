"""An actual Tomb King's defeat and its immediate Willpower Hazard (GM1.1 VII173)."""
from dataclasses import dataclass

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, injury_is_defeated

NECROPOLIS_CURSE_RULE_ID = 'RULE-PROFILE-UNDEAD-005:curse-of-the-necropolis'


def source_is_tomb_king(source,definition=None):
    from towr.domain.pc_mount_models import RiderKind
    from towr.domain.npc_support_models import npc_support_source
    definition=definition or getattr(source,'definition',None)
    support=getattr(source,'support',None) if definition is None else npc_support_source(definition)
    return bool(getattr(source,'rider_kind',None) is RiderKind.TOMB_KING
        or getattr(support,'my_will_be_done',False) or getattr(support,'curse_of_necropolis',False))


def validate_necropolis_scene(source):
    """Potential enemies have actual Willpower, including declared arrival bodies."""
    from towr.domain.turn_models import CombatSide
    from towr.domain.test_models import Skill
    from towr.domain.pc_faith_admission_models import _sources,_require_test,_npc_source
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    from towr.domain.miscast_effect_models import MiscastDaemonInitialCourse
    scene=source.battlefield
    context=None if scene is None else scene.faith_context
    daemons=() if scene is None else tuple(row for row in scene.daemon_rifts
        if row.course is MiscastDaemonInitialCourse.ACT_IMMEDIATELY)
    watch=() if scene is None else scene.whistleblower_calls
    miracles=() if context is None else tuple(spec for offer in context.miracle_offers for spec in offer.reinforcements)
    if not (any(source_is_tomb_king(member) for member in source.party)
            or any(source_is_tomb_king(row.definition.generated_components,row.definition) for row in source.npc_sources)
            or any(source_is_tomb_king(row.npc) for row in (*daemons,*miracles))):
        return
    bodies=_sources(source,context)
    sides={row.actor_id:row.side for row in bodies if row.actor_id is not None}
    for row in daemons:
        side=next(side for side in CombatSide if side is not sides[row.caster_id])
        bodies=(*bodies,_npc_source('Daemon Rift of '+row.caster_id,side,None,row.npc,
            getattr(row.npc,'definition',None)))
    for call in watch:
        bodies=(*bodies,*(_npc_source('Whistleblower '+call.id+'/'+row.id,sides[call.actor_id],None,
            row.npc,getattr(row.npc,'definition',None)) for row in call.reinforcements))
    kings=tuple(row for row in bodies if source_is_tomb_king(row.pc or row.npc,row.definition))
    for body in bodies:
        opponents=tuple(king for king in kings if king.side is not body.side)
        if not opponents:
            continue
        if body.pc is None and body.npc is None:
            from towr.domain.pc_book_npc_test_sources import book_distract_profile
            if book_distract_profile(body.definition,Skill.WILLPOWER) is None:
                raise ValueError('Curse of the Necropolis requires actual NPC Willpower for '+body.label)
        else:
            _require_test(body,Skill.WILLPOWER,'Curse of the Necropolis')
        if body.character:
            continue
        for king in opponents:
            if king.arrival is not None or body.arrival is not None:
                if context is None or context.summon_defeat_disposition is None:
                    raise ValueError('Curse of the Necropolis requires a declared Miracle profile defeat outcome')
            elif body.actor_id is not None and king.actor_id is not None:
                if king.pc is not None:
                    king.pc.defeat_decision(body.actor_id)
                else:
                    original_unsteady_disposition(source,king.actor_id,body.actor_id)


@dataclass(frozen=True, slots=True)
class PcNecropolisCurse:
    id: str
    king_id: str
    enemy_id: str
    history_index: int
    cause_id: str
    body_target: BilocationImpactTarget | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.id,self.king_id,self.enemy_id,self.cause_id)) or self.king_id==self.enemy_id:
            raise ValueError('Curse of the Necropolis retains distinct actual defeat and enemy identities')
        if type(self.history_index) is not int or self.history_index<0:
            raise ValueError('Curse of the Necropolis requires its actual defeating transition')
        if self.body_target is not None and (type(self.body_target) is not BilocationImpactTarget
                or self.body_target.effect.caster_id!=self.enemy_id):
            raise ValueError('Curse of the Necropolis retains its actual enemy physical body')


def _magic_causer(state,proof):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    task=proof.task
    if task.ambient_hazard_id is not None or task.note is not None:
        return None
    if task.hazard_cast_id is not None:
        cast=next((row for row in reversed(completed_casting_proofs(state.history))
            if row.source_id==task.hazard_cast_id),None)
        return None if cast is None else cast.actor_id
    phase=state.magic_pending
    if phase is not None and phase.miscast_roll is None and proof.task in phase.tasks:
        return phase.caster_id
    from towr.domain.pc_hail_arrow_models import hail_task_shot
    shot=hail_task_shot(state,task)
    if shot is not None:return shot.actor_id
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof
    from towr.domain.pc_pit_of_despair_models import PcPitDeadline
    for row in reversed(state.history):
        if type(row) is PcSkullAttackProof and task.id==row.id+':damage':
            return row.order.caster_id
        if type(row) is PcPitDeadline and task.id==row.id+':death':
            return row.burial.caster_id
    effect_id=task.spell_effect_id or task.id
    for cast in reversed(completed_casting_proofs(state.history)):
        if cast.targets is not None and any(effect.resolution_id==effect_id
                or effect.resolution_id+':hazard-harm'==effect_id for effect in cast.targets.follow_ups):
            return cast.actor_id
    return None


def _hazard_causer(state,proof):
    from towr.domain.pc_weapon_area_models import ABLAZE_HAZARD_RULE_ID
    from towr.domain.pc_unsteady_models import UNSTEADY_RULE_ID
    from towr.domain.pc_monster_breath_models import MONSTER_BREATH_RULE_IDS,PcMonsterBreathProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    rule=proof.request.exposure.rule_id
    event=proof.request.event_id
    if rule==NECROPOLIS_CURSE_RULE_ID:
        return next((row.king_id for row in state.necropolis_curses if row.id==event),None)
    if rule==UNSTEADY_RULE_ID:
        return next((row.reactor_id for row in state.unsteady_falls if row.event_id==event),None)
    if rule in MONSTER_BREATH_RULE_IDS:
        return next((row.actor_id for row in state.history if type(row) is PcMonsterBreathProof and row.id==event),None)
    if rule!=ABLAZE_HAZARD_RULE_ID:
        return next((row.request.actor_id for row in state.history if type(row) in pc_kernel_attack_types()
            and getattr(row,'weapon_area',None) is not None and row.weapon_area.action_id==event),None)
    return None  # No unique living enemy is implied by persistent fire.


def _wave_causer(state,proof):
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof,PcCleavingStartProof
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof,STAGGER_WAVE_ACTIVATION_TYPES
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    if type(proof) is PcCleavingTargetProof:
        return next((row.trigger.actor_id for row in reversed(state.history)
            if type(row) is PcCleavingStartProof and row.wave_id==proof.wave_id),None)
    if type(proof) is PcWarpedFormTargetProof:
        return next((row.actor_id for row in reversed(state.history)
            if type(row) in STAGGER_WAVE_ACTIVATION_TYPES and row.activation_id==proof.activation_id),None)
    if type(proof) is PcBlunderbussTargetProof:
        return next((row.request.actor_id for row in reversed(state.history)
            if type(row) in pc_kernel_attack_types() and row.request.kernel_request.id==proof.resolution_id),None)
    return None


def _kernel_causer(proof):
    from towr.domain.pc_companion_models import mount_companion_actor_id
    return (mount_companion_actor_id(proof.request.actor_id) if proof.weapon_intent.mount_attack
        else proof.request.actor_id)


def _enemy_present(state,actor):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_companion
    if actor in pc_active_actor_ids(state):
        return True
    companion=pc_companion(state,actor)
    return (companion is not None and not injury_is_defeated(companion.snapshot.state.injury)
        and any(row.actor_id==companion.rider_id and row.mounted for row in state.mounts))


def _wound_producer(state,roll):
    """Find the precise rolled source, including a transferred Wound's unrolled obligation."""
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_martyr_models import PcMartyrWoundProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
    from towr.domain.pc_last_rites_models import pc_last_rites_wound_source
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
    obligation=None
    for proof in reversed(state.history):
        if type(proof) is PcMartyrWoundProof and proof.result==roll:
            obligation=proof.obligation
        elif type(proof) in pc_kernel_attack_types():
            result=pc_kernel_resolution(proof)
            if result.pending_character_wound==roll or obligation is not None and result.deferred_character_wound==obligation:
                return _kernel_causer(proof),proof.request.id
        elif type(proof) is PcMagicEffectProof:
            result=proof.result
            if (result==roll or obligation is not None and result==obligation
                    or getattr(result,'pending_character_wound',None)==roll):
                return _magic_causer(state,proof),proof.task.id
        elif type(proof) is PcWeaponHazardProof:
            if (proof.result.pending_character_wound==roll or obligation is not None
                    and proof.result.deferred_character_wound==obligation):
                return _hazard_causer(state,proof),proof.request.id
        elif type(proof) is PcPortalGiveGroundProof and proof.fallback_result is not None:
            if proof.fallback_result.pending_character_wound==roll:
                return proof.request.pending.inflictor_id,proof.id
        elif type(proof) is PcRiposteProof and proof.result.pending_character_wound==roll:
            return proof.defender_id,proof.id
        elif type(proof) in (PcCleavingTargetProof,PcWarpedFormTargetProof,PcBlunderbussTargetProof):
            if proof.result.pending_character_wound==roll:
                return _wave_causer(state,proof),proof.request.id
        elif type(proof) is PcPrayerEffectProof and type(proof.effect) is PcDrownedPrayerEffect:
            impact=proof.effect.impact
            if impact is not None and impact.pending_character_wound==roll:
                return proof.effect.source.activation.actor_id,proof.id
    last_rites=pc_last_rites_wound_source(state,roll)
    if last_rites is not None:
        return last_rites.effect.source.activation.actor_id,last_rites.id
    return None,None


def _defeat_cause(before,after,proof,king):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof,PcProfileWoundProof
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_justice_models import PcJusticeDefeatProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
    injury=pc_actor_injury(after,king)
    if type(proof) is PcJusticeDefeatProof and proof.target_id==king:
        return proof.effect.source.source.activation.actor_id,proof.id
    if type(injury) is CharacterInjuryState:
        # A lethal result may exist briefly before the Near Miss/ward choice.
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        if not _confirmed_dead(after,king,injury):
            return None,None
        if type(proof) is PcWoundCompletionProof:
            completion=proof.completion
            roll=completion.source_request.roll
            if roll.source_request.target_id==king and completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED:
                return _wound_producer(before,roll)
        if type(proof) is PcMagicEffectProof and proof.task.target_id==king and before.pending_wound is None and after.pending_wound is None:
            if not pc_actor_injury(before,king).dead:
                return _magic_causer(before,proof),proof.task.id
        if not pc_actor_injury(before,king).dead:
            from towr.domain.faith_morr_death_models import MorrCharacterWound
            old=next((row for row in before.morr_protections if row.target_id==king),None)
            new=next((row for row in after.morr_protections if row.target_id==king),None)
            if old is not None and new is not None and not old.dead and new.dead:
                # Morr can delay a real lethal Wound. Only a single causal
                # identity may survive that delay, with its actual original roll.
                candidates=tuple(_wound_producer(before,row.completion.source_request.roll)
                    for row in new.pending_causes if type(row) is MorrCharacterWound and row.fatal)
                if len(new.pending_causes)==1 and len(candidates)==1 and candidates[0][0] is not None:
                    return candidates[0]
        return None,None
    if not injury.defeated or injury_is_defeated(pc_actor_injury(before,king)):
        return None,None
    if type(proof) is PcProfileWoundProof and proof.decision is not None and proof.decision.target_id==king:
        attack=next((row for row in reversed(before.history) if type(row) in pc_kernel_attack_types()
            and row.request.target_id==king and getattr(pc_kernel_resolution(row).profile_wound,'state_change',None)==proof.source),None)
        return (_kernel_causer(attack),attack.request.id) if attack is not None else (None,None)
    if type(proof) in pc_kernel_attack_types() and proof.request.target_id==king:
        return _kernel_causer(proof),proof.request.id
    if type(proof) is PcMagicEffectProof and proof.task.target_id==king:
        return _magic_causer(before,proof),proof.task.id
    if type(proof) is PcWeaponHazardProof and proof.request.actor_id==king:
        return _hazard_causer(before,proof),proof.request.id
    if type(proof) is PcRiposteProof and proof.request.target_id==king:
        return proof.defender_id,proof.id
    if type(proof) in (PcCleavingTargetProof,PcWarpedFormTargetProof,PcBlunderbussTargetProof) and proof.request.target_id==king:
        return _wave_causer(before,proof),proof.request.id
    return None,None


def necropolis_curses_after(before,after,proof):
    from towr.domain.pc_my_will_be_done_models import actor_is_tomb_king
    from towr.domain.pc_actor_models import pc_actor_side
    existing=before.necropolis_curses
    roster=(*before.source.pc_activation_order,*before.source.npc_activation_order,
        *(row.source.actor_id for row in before.reinforcements))
    kings = tuple(actor for actor in roster if actor_is_tomb_king(before,actor))
    if not kings:
        return existing
    events=[]
    for king in kings:
        from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
        if any(row.king_id==king for row in existing) and king in pc_justice_defeated_actor_ids(before):
            continue
        enemy,cause=_defeat_cause(before,after,proof,king)
        if enemy is None or cause is None or enemy==king:
            continue
        if pc_actor_side(before,king) is pc_actor_side(before,enemy):
            continue
        if any(row.king_id==king and row.cause_id==cause for row in existing):
            continue
        index=len(after.history)-1
        body=_causer_body(before,after,proof,enemy,cause)
        if not _enemy_present(after,enemy) and body is None:continue
        events.append(PcNecropolisCurse(f'{after.source.id}:necropolis:{index}:{king}',king,enemy,index,cause,
            body))
    return (*existing,*events) if events else existing


def _causer_body(before,after,proof,enemy,cause):
    """Freeze the acting body of the real defeating attack or spell release."""
    from towr.domain.pc_bilocation_combat import current_bilocation_target,surviving_bilocation_target
    if not any(row.caster_id==enemy for row in (before.source.battlefield.bilocations if before.source.battlefield else ())):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_countercasting_models import PcCastingTestProof,completed_casting_proofs
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    events=tuple(pc_melee_proof_event(row) for row in after.history)
    if type(proof) is PcMagicEffectProof:
        magic=proof
    else:
        magic=next((row for row in reversed(events) if type(row) is PcMagicEffectProof and row.task.id==cause),None)
    if magic is not None:
        source_id=magic.task.hazard_cast_id
        if source_id is None:
            cast=next((row for row in reversed(completed_casting_proofs(before.history))
                if row.actor_id==enemy and row.targets is not None and any(
                    effect.resolution_id==(magic.task.spell_effect_id or magic.task.id)
                    for effect in row.targets.follow_ups)),None)
            source_id=None if cast is None else cast.source_id
        if source_id is not None:
            for index,row in enumerate(events):
                if (type(row) is PcCastingTestProof and row.request.id==source_id and row.actor_id==enemy
                        or any(cast.source_id==source_id and cast.actor_id==enemy
                            for cast in completed_casting_proofs((row,)))):
                    view=MorrPhysicalView(before,{'history':before.history[:index]})
                    return current_bilocation_target(view,enemy) or surviving_bilocation_target(view,enemy)
        from towr.domain.pc_hail_arrow_models import hail_task_shot
        shot=hail_task_shot(before,magic.task)
        if shot is not None:cause=shot.action_id
    for index,row in enumerate(events):
        if type(row) in pc_kernel_attack_types() and row.request.id==cause:
            view=MorrPhysicalView(before,{'history':before.history[:index]})
            return current_bilocation_target(view,enemy) or surviving_bilocation_target(view,enemy)
    return current_bilocation_target(before,enemy) or surviving_bilocation_target(before,enemy)


def current_necropolis_curse(state):
    from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof
    if state.pending or state.pending_wound is not None or not state.necropolis_curses:
        return None
    ended={row.action_id for row in state.history if type(row) is PcWeaponAreaEndProof}
    return next((row for row in state.necropolis_curses if row.id not in ended),None)


def _needs_exposure(state,curse):
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present,bilocation_body_targets,bilocation_body_view
    from towr.domain.pc_platter_models import platter_prevents_body_harm
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    if curse.body_target is not None and curse.body_target in bilocation_body_targets(state,curse.enemy_id).values():
        present=_enemy_present(bilocation_body_view(state,curse.body_target),curse.enemy_id)
    else:
        present=_enemy_present(state,curse.enemy_id)
    return (present
        and (curse.body_target is None or frozen_bilocation_body_present(state,curse.body_target))
        and not platter_prevents_body_harm(state,curse.king_id,curse.enemy_id,body=curse.body_target)
        and not any(type(row) is PcWeaponHazardProof and row.request.event_id==curse.id for row in state.history))


def expected_necropolis_focus(state):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    curse=current_necropolis_curse(state)
    return None if curse is None or not _needs_exposure(state,curse) else focus_for_bilocation_target(state,curse.body_target)


def expected_necropolis_curse(state):
    from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof,_hazard_request
    from towr.domain.test_models import Skill
    curse=current_necropolis_curse(state)
    if curse is None:
        return None
    if not _needs_exposure(state,curse):
        return PcWeaponAreaEndProof(curse.id)
    if expected_necropolis_focus(state) is not None:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion
    injury=pc_actor_injury(state,curse.enemy_id)
    if type(injury) is ProfileInjuryState and injury.wound_limit-injury.wounds<=3 and pc_companion(state,curse.enemy_id) is None:
        _profile_outcome(state,curse)
    return _hazard_request(state,curse.enemy_id,curse.id,3,NECROPOLIS_CURSE_RULE_ID,skill=Skill.WILLPOWER)


def necropolis_curse_disposition(state,request,result):
    from towr.domain.pc_actor_models import pc_companion
    wound=result.profile_wound
    if (wound is None or not wound.wounds_inflicted or not wound.state.defeated
            or pc_companion(state,request.actor_id) is not None):
        return None
    curse=current_necropolis_curse(state)
    if curse is None or curse.id!=request.event_id:
        raise ValueError('Necropolis profile disposition lost its actual defeat source')
    return _profile_outcome(state,curse)


def _profile_outcome(state,curse):
    from towr.domain.pc_summon_defeat_models import summon_attack_pair,_outcome
    from towr.domain.pc_unsteady_models import original_unsteady_disposition
    from towr.domain.pc_raise_dead_models import raised_skeleton,skeleton_defeat_decision
    if raised_skeleton(state,curse.enemy_id) is not None:
        return skeleton_defeat_decision(state,curse.king_id,curse.enemy_id).disposition
    if summon_attack_pair(state,curse.king_id,curse.enemy_id):
        return _outcome(state,curse.king_id,curse.enemy_id)
    if curse.king_id in state.source.pc_activation_order:
        return state.source.participant(curse.king_id).defeat_decision(curse.enemy_id).disposition
    return original_unsteady_disposition(state.source,curse.king_id,curse.enemy_id)


def validate_necropolis_curses(state):
    from towr.domain.pc_my_will_be_done_models import actor_is_tomb_king
    from towr.domain.pc_actor_models import pc_actor_side
    if type(state.necropolis_curses) is not tuple:
        raise TypeError('Necropolis curse bank requires its exact immutable sources')
    ids=set()
    for curse in state.necropolis_curses:
        if (type(curse) is not PcNecropolisCurse or curse.history_index>=len(state.history)
                or curse.id in ids or curse.id!=f'{state.source.id}:necropolis:{curse.history_index}:{curse.king_id}'
                or not actor_is_tomb_king(state,curse.king_id)
                or pc_actor_side(state,curse.king_id) is pc_actor_side(state,curse.enemy_id)):
            raise ValueError('Necropolis curse lost its actual ordered enemy-defeat source')
        ids.add(curse.id)

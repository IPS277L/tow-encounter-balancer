"""Daemonologist intrinsic grimoire spells, GM1.1 VII131."""
from dataclasses import dataclass,field,replace

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.condition_models import Condition,EffectClassification
from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition
from towr.domain.test_models import QualityModifier,Skill,TestQuality

SUMMONING=PcSpellId.THE_SUMMONING
DARKNESS=PcSpellId.GATHERING_DARKNESS
VESSEL=PcSpellId.DAEMONIC_VESSEL
DAEMONOLOGIST_SPELLS=(SUMMONING,DARKNESS,VESSEL)
SUMMONING_RULE_ID='RULE-NPC-MAGIC:the-summoning'
VESSEL_RULE_ID='RULE-NPC-MAGIC:daemonic-vessel'


def daemonologist_spell_definition(spell):
    from towr.domain.magic_models import FormalSpellDefinition,SpellDuration,SpellRange,SpellTargetKind
    rows={SUMMONING:(1,SpellRange.LONG),DARKNESS:(2,SpellRange.MEDIUM),VESSEL:(3,SpellRange.CLOSE)}
    cv,distance=rows[spell]
    return FormalSpellDefinition('RULE-NPC-MAGIC:'+spell.value.replace('_','-'),'daemonology',cv,
        SpellTargetKind.CREATURE,distance,SpellDuration.INSTANT)


def _potential_daemonologist(state):
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    from towr.domain.npc_support_models import npc_support_source
    if not getattr(state,'npc_magic',()):return False
    return any(getattr(npc_support_source(row.definition),'spellcasting',None) is NpcSpellcastingKind.DAEMONOLOGIST
        for row in (*state.source.npc_sources,*(row.source.initial_snapshot for row in state.reinforcements)))


def _actual_attacker(state,proof):
    from towr.domain.pc_companion_attack_models import kernel_condition_actor
    return kernel_condition_actor(state,proof)


def _vessel_attack_evidence(state,proof):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_screaming_skull_models import PcSkullBreakProof
    from towr.domain.pc_spatial_illusion_models import PcShimmeringBeastProof
    from towr.domain.pc_vehicle_models import PcVehicleAttackProof
    if type(proof) in pc_kernel_attack_types() and proof.weapon_intent.attack_skill is Skill.MELEE:
        return _actual_attacker(state,proof),proof.request.id
    if type(proof) in (PcShimmeringBeastProof,PcSkullBreakProof,PcVehicleAttackProof) and proof.receipt is not None:
        from towr.domain.pc_actor_models import pc_actor_inventory
        from towr.domain.weapon_catalog import weapon_profile
        inventory=pc_actor_inventory(state,proof.actor_id)
        if inventory is None:return None
        weapon=next((row for row in inventory.items if row.id==proof.weapon_id),None)
        if weapon is not None and weapon_profile(weapon.kind).skill is Skill.MELEE:
            return proof.actor_id,proof.id
    return None


def _vessel_attack_used(state,proof,actor):
    evidence=_vessel_attack_evidence(state,proof)
    return evidence is not None and evidence[0]==actor


def _vessel_window_open(state,caster,actor,round_number):
    clock=state.round_state
    if clock.round_number!=round_number or actor in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids):
        return False
    # An attached fighting animal uses the rider's actual turn, even though
    # the test and price belong to the animal's own body.
    from towr.domain.pc_actor_models import pc_companion
    row=pc_companion(state,actor)
    anchor=row.rider_id if row is not None and row.retained_since_round is None else actor
    return (any(row.entity_id==anchor for row in clock.participants)
        and anchor not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids))


def pending_daemon_vessel(state,actor):
    """The next own-turn actual Melee within the original release round."""
    if not _potential_daemonologist(state):return ()
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_bilocation_combat import formal_effect_placements,bilocation_body_history
    last_use=max((index for index,proof in bilocation_body_history(state,actor)
        if _vessel_attack_used(state,proof,actor)),default=-1)
    effects=[]
    for index,row in enumerate(state.history[last_use+1:],last_use+1):
        for cast in completed_casting_proofs((row,)):
            if cast.spell_id is not VESSEL or cast.targets is None:
                continue
            round_number=_cast_round(state,index)
            if not _vessel_window_open(state,cast.actor_id,actor,round_number):
                continue
            effects.extend((cast.actor_id,effect) for effect in cast.targets.follow_ups
                if actor in formal_effect_placements(state,effect,creation_index=index))
    return tuple(effects)


def _cast_round(state,index):
    from towr.domain.pc_ongoing_lifetime_models import _clock_events
    for proof in reversed(state.history[:index]):
        clocks=_clock_events(proof)
        if clocks:return clocks[-1][0].round_number
    return 1


def daemon_vessel_attack_quality(state,actor,skill):
    from towr.domain.pc_actor_models import pc_actor_injury
    if skill is not Skill.MELEE or not _potential_daemonologist(state) or pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        return ()
    # Keep every real grant ID in the Test source. The quality remains one
    # Glorious die quality, even when two pending spells supply it.
    return tuple(QualityModifier(effect.resolution_id,TestQuality.GLORIOUS)
        for _,effect in pending_daemon_vessel(state,actor))


def daemonologist_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,*,zone_id=None,recast=False):
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_greenskin_magic_models import _recipient_positions
    from towr.domain.pc_magic_models import SpellChoice,_magic_body_view,_damage_value,spell_effect_potency
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    definition=pc_spell_definition(spell)
    positions,owners=_recipient_positions(state)
    field=state.battlefield
    side=pc_actor_side(state,actor)
    origin=None if field is None else field.spatial.placement_for(actor).zone_id
    candidates=[]
    ranges=(RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG)
    maximum_range=3 if spell is SUMMONING else 2 if spell is DARKNESS else 0
    for placement in positions if target_priority is None else target_priority:
        anchor=positions.get(placement)
        if anchor is None:continue
        target=owners.get(placement,placement)
        allied=pc_actor_side(state,target) is side
        if spell is VESSEL and not allied or spell is not VESSEL and allied and not recast:
            continue
        if spell is not VESSEL and platter_prevents_violence(state,actor,placement):continue
        distance=RangedWeaponRange.CLOSE if field is None or anchor==actor else battlefield_range(field,actor,anchor)
        if distance not in ranges[:maximum_range+1]:continue
        if spell is VESSEL and field is not None and field.spatial.placement_for(anchor).zone_id!=origin:continue
        view,actual=_magic_body_view(state,placement)
        effective=spell_effect_potency(view,actual,definition,potency)
        if not effective:continue
        if spell is SUMMONING:
            value=_damage_value(state,spell,placement,effective)
            if pc_actor_injury(view,actual).conditions.has(Condition.STAGGERED):value+=.6
        elif spell is DARKNESS:
            value=.65 if not any(row.target_id==actual and row.kind.value=='next_test_grim' for row in state.magic_modifiers) else 0.
        else:
            if not _vessel_window_open(state,actor,actual,state.round_state.round_number):continue
            value=.85 if actual!=actor and not pending_daemon_vessel(view,actual) else 0.
        candidates.append((placement,value))
    if target_priority is None:candidates.sort(key=lambda row:-row[1])
    quota=1 if spell is SUMMONING else potency
    if maximum_targets is not None:quota=min(quota,maximum_targets)
    selected=tuple(candidates[:quota])
    return SpellChoice(spell,tuple(target for target,_ in selected),sum(value for _,value in selected)) if selected else SpellChoice()


def daemonologist_release_tasks(proof,state):
    from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
    effects=proof.targets.follow_ups
    if proof.spell_id is SUMMONING:
        return tuple(PcMagicTask(row.resolution_id,PcMagicTaskKind.DAMAGE,row.target_id,3+row.potency) for row in effects)
    if proof.spell_id is DARKNESS:
        return tuple(PcMagicTask(row.resolution_id,PcMagicTaskKind.NEXT_TEST_GRIM,row.target_id) for row in effects)
    return ()


def _summoning_release(state,task):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    pending=state.magic_pending
    if pending is None:return None
    return next((cast for cast in reversed(completed_casting_proofs(state.history))
        if cast.source_id==pending.spell_source_id and cast.spell_id is SUMMONING and cast.targets is not None
        and any(row.resolution_id==task.id for row in cast.targets.follow_ups)),None)


def summoning_ground_context(state,task):
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    cast=_summoning_release(state,task)
    return None if cast is None else pc_give_ground_context(state,task.target_id,cast.actor_id,allow_friendly_source=True)


def summoning_stagger_effects(state,task):
    from towr.domain.attack_models import ConditionAfterGiveGroundSpec
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    if _summoning_release(state,task) is None:return (),()
    return (ConditionAfterGiveGroundSpec(Condition.BROKEN,SUMMONING_RULE_ID,EffectClassification.PSYCHOLOGICAL),),pc_undead_psychological_immunities(state,task.target_id)


@dataclass(frozen=True,slots=True)
class PcDaemonVesselPriceProof:
    activation_id: str
    actor_id: str
    attack_id: str
    target_ids: tuple[str,...]
    body_targets: tuple[tuple[str,BilocationImpactTarget],...]=field(default=(),kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.activation_id,self.actor_id,self.attack_id)):
            raise ValueError('Daemonic Vessel price needs actual cast, attack and recipient')
        if len(self.target_ids)!=1:
            raise ValueError('Daemonic Vessel price targets exactly the actual attacker')
        from towr.domain.pc_warped_form_models import validate_stagger_wave_targets
        validate_stagger_wave_targets(None,self.target_ids,self.body_targets)

    @property
    def id(self):return self.activation_id


def expected_daemon_vessel_price(state):
    if (not _potential_daemonologist(state) or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.interceptions):return None
    from towr.domain.pc_warped_form_models import current_warped_form
    if current_warped_form(state) is not None:return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_bilocation_combat import current_bilocation_target,bilocation_targets_by_placement
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    done={row.attack_id for row in state.history if type(row) is PcDaemonVesselPriceProof}
    for index,row in enumerate(state.history):
        proof=pc_melee_proof_event(row)
        evidence=_vessel_attack_evidence(state,proof)
        if evidence is None or evidence[1] in done:
            continue
        actor,attack_id=evidence
        from towr.domain.pc_ongoing_lifetime_models import _clock_events
        clock=next((events[-1][0] for before in reversed(state.history[:index]) if (events:=_clock_events(before))),state.round_state)
        # Consumption is known from the actual prepared Test. The historical
        # receipt binds the grant's body and source even if the actor has since
        # finished its turn or switched the visible Bilocation body.
        prefix=MorrPhysicalView(state,{'history':state.history[:index],'round_state':clock})
        grants=pending_daemon_vessel(prefix,actor)
        if not grants or injury_is_defeated(pc_actor_injury(state,actor)):
            continue
        caster,effect=grants[0]
        # The grant remains consumed by this actual strike, including a miss.
        body=current_bilocation_target(prefix,actor)
        if body is not None:
            current=next((placement for placement,target in bilocation_targets_by_placement(state).items() if target==body),None)
            if current is None:continue
            targets=(current,);bodies=((current,body),)
        else:
            targets=(actor,);bodies=()
        return PcDaemonVesselPriceProof(effect.resolution_id+':price',caster,attack_id,targets,body_targets=bodies)
    return None

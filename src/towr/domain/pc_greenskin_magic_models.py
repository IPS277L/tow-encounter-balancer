"""Intrinsic Orc and Goblin spell effects (GM1.1 VII162)."""
from dataclasses import dataclass,field,replace

from towr.domain.attack_models import ResilienceProfile
from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition
from towr.domain.test_models import DiceModifier,Skill

FISTS=(PcSpellId.FIST_OF_GORK,PcSpellId.FIST_OF_MORK)
EVIL_SUN=PcSpellId.EVIL_SUN_SHININ
GAZE=PcSpellId.GAZE_OF_GORK
BAD_MOON=PcSpellId.BAD_MOON_RIZIN
CURSE=PcSpellId.MORKS_CURSE
GREENSKIN_DAMAGE_SPELLS=(*FISTS,GAZE)
GREENSKIN_ZONE_SPELLS=(GAZE,)
GREENSKIN_SPELLS=(*GREENSKIN_DAMAGE_SPELLS,EVIL_SUN,BAD_MOON,CURSE)


def greenskin_spell_definition(spell):
    from towr.domain.magic_models import FormalSpellDefinition,SpellDuration,SpellRange,SpellTargetKind
    rows={
        PcSpellId.FIST_OF_GORK:('gork',1,SpellTargetKind.CREATURE,SpellRange.CLOSE,SpellDuration.INSTANT),
        EVIL_SUN:('gork',2,SpellTargetKind.CREATURE,SpellRange.MEDIUM,SpellDuration.INSTANT),
        GAZE:('gork',3,SpellTargetKind.ZONE,SpellRange.MEDIUM,SpellDuration.INSTANT),
        PcSpellId.FIST_OF_MORK:('mork',1,SpellTargetKind.CREATURE,SpellRange.CLOSE,SpellDuration.INSTANT),
        BAD_MOON:('mork',2,SpellTargetKind.CREATURE,SpellRange.MEDIUM,SpellDuration.INSTANT),
        CURSE:('mork',3,SpellTargetKind.CREATURE,SpellRange.LONG,SpellDuration.PERMANENT),
    }
    return FormalSpellDefinition('BOOK-GM-GUIDE:1.1:p162:'+spell.value.replace('_','-'),*rows[spell])


def chosen_casting_dice(state,actor,kind):
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_spatial_actor_id
    from towr.domain.pc_waaagh_models import actor_is_orc
    from towr.domain.pc_skulking_models import actor_is_goblin
    if kind is NpcSpellcastingKind.WEIRDBOY:
        minimum,is_kind,name=3,actor_is_orc,'gork'
    elif kind is NpcSpellcastingKind.ODDGIT:
        minimum,is_kind,name=5,actor_is_goblin,'mork'
    else:
        return ()
    spatial=None if state.battlefield is None else state.battlefield.spatial
    origin=None if spatial is None else spatial.placement_for(pc_spatial_actor_id(state,actor)).zone_id
    others=sum(1 for other in pc_active_actor_ids(state) if other!=actor and is_kind(state,other)
        and (spatial is None or spatial.placement_for(pc_spatial_actor_id(state,other)).zone_id==origin))
    return (DiceModifier('BOOK-GM-GUIDE:1.1:p162:chosen-of-'+name,1),) if others>=minimum else ()


def _recipient_positions(state, caster=None):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_injury
    from towr.domain.pc_bilocation_combat import physical_spell_targets,bilocation_body_owners
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.injury_models import injury_is_defeated
    active=pc_active_actor_ids(state)
    positions={body:body for body in physical_spell_targets(state,active)}
    if state.battlefield is not None:
        for anchor in active:
            positions.update((body,anchor) for body in water_physical_subjects(state,anchor)
                if body!=anchor and not injury_is_defeated(pc_actor_injury(state,body)))
        present={row.entity_id for row in state.battlefield.spatial.placements}
        positions={body:anchor for body,anchor in positions.items() if anchor in present}
    if caster is not None:
        from towr.domain.pc_gullet_models import gullet_area_target_allowed
        positions={body:anchor for body,anchor in positions.items()
            if body==caster or gullet_area_target_allowed(state,caster,body)}
    return positions,bilocation_body_owners(state)


def _visible(state,caster,target):
    from towr.domain.pc_magic_models import _magic_body_view
    from towr.domain.pc_scene_feature_models import scene_attack_visibility,scene_light_allows_sight
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_actor_models import pc_companion,pc_attached_monstrosity
    from towr.domain.condition_models import Condition
    from towr.domain.pc_arcane_sight_models import pc_arcane_sight
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    view,target=_magic_body_view(state,target)
    # Ordinary attached animals share their actual rider's sight line. A
    # separately targetable Monstrosity already resolves its own position.
    companion=pc_companion(view,target)
    if companion is not None and companion.retained_since_round is None and pc_attached_monstrosity(view,target) is None:
        target=companion.rider_id
    if target==caster:
        return (not pc_actor_injury(view,caster).conditions.has(Condition.BLINDED)
            and pc_arcane_sight(view,caster) is None and (view.battlefield is None
                or scene_light_allows_sight(view,caster,view.battlefield.spatial.placement_for(caster).zone_id,
                    RangedWeaponRange.CLOSE)))
    return scene_attack_visibility(view,caster,target,Skill.SHOOTING).visible


def greenskin_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,*,zone_id=None,recast=False):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_magic_models import SpellChoice,_magic_body_view,_damage_value,spell_effect_potency,_magic_resilience
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_platter_models import platter_prevents_violence
    definition=pc_spell_definition(spell)
    positions,owners=_recipient_positions(state,actor)
    field=state.battlefield
    side=pc_actor_side(state,actor)
    candidates=[]
    fixed=spell in (*FISTS,GAZE)
    targets=positions if fixed or target_priority is None else target_priority
    ranges=(RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG)
    maximum_range=0 if spell in FISTS else 3 if spell is CURSE else 2
    for placement in targets:
        if placement not in positions:continue
        from towr.domain.pc_gullet_models import gullet_area_target_allowed
        if spell in (*FISTS,GAZE) and not gullet_area_target_allowed(state,actor,placement):continue
        target=owners.get(placement,placement)
        allied=pc_actor_side(state,target) is side
        if spell is EVIL_SUN and (not allied and not recast or target==actor):continue
        if spell in (*FISTS,BAD_MOON,CURSE) and allied and (spell in FISTS or not recast):continue
        if spell is not EVIL_SUN and target!=actor and platter_prevents_violence(state,actor,target):continue
        anchor=positions[placement]
        distance=RangedWeaponRange.CLOSE if field is None or anchor==actor else battlefield_range(field,actor,anchor)
        if distance not in ranges[:maximum_range+1]:continue
        zone=None if field is None else field.spatial.placement_for(anchor).zone_id
        if spell is GAZE and (zone_id is not None and zone!=zone_id or not _visible(state,actor,placement)):
            continue
        view,actual=_magic_body_view(state,placement)
        effective=spell_effect_potency(view,actual,definition,potency)
        if spell in GREENSKIN_DAMAGE_SPELLS:
            value=_damage_value(state,spell,placement,effective) if effective else 0.
            if allied:value*=-1
        elif spell is EVIL_SUN:
            value=.25*effective if not greenskin_pending_effect(view,actual,EVIL_SUN) else 0.
        elif spell is BAD_MOON:
            value=.25*effective if not greenskin_pending_effect(view,actual,BAD_MOON) else 0.
        else:
            resilience=_magic_resilience(view,actual)
            value=.35+.25*min(effective,max(0,resilience.bonus-resilience.non_armour_bonus)) if effective else 0.
        candidates.append((placement,zone,value))
    if spell in FISTS:
        return SpellChoice(spell,tuple(target for target,_,_ in candidates),sum(value for _,_,value in candidates)) if candidates else SpellChoice()
    if spell is GAZE:
        if field is None:return SpellChoice()
        groups={}
        for target,zone,value in candidates:groups.setdefault(zone,[]).append((target,value))
        choice=max(groups.items(),key=lambda row:sum(value for _,value in row[1]),default=None)
        if choice is None:return SpellChoice()
        zone,recipients=choice
        return SpellChoice(spell,tuple(target for target,_ in recipients),sum(value for _,value in recipients)-.25,zone_id=zone)
    if target_priority is None:candidates.sort(key=lambda row:-row[2])
    quota=1 if spell is CURSE else potency
    if maximum_targets is not None:quota=min(quota,maximum_targets)
    chosen=candidates[:quota]
    return SpellChoice(spell,tuple(target for target,_,_ in chosen),sum(value for _,_,value in chosen)) if chosen else SpellChoice()


def greenskin_release_tasks(proof,state):
    from towr.domain.pc_magic_models import _effective_spell_damage
    from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
    from towr.domain.condition_models import Condition
    effects=proof.targets.follow_ups
    if proof.spell_id in GREENSKIN_DAMAGE_SPELLS:
        whole_zone=is_gaze_whole_zone(state,proof)
        tasks=tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.DAMAGE,effect.target_id,amount,
                whole_zone_spell=whole_zone)
            for effect in effects if (amount:=_effective_spell_damage(state,proof.spell_id,effect.target_id,effect.potency)))
        if proof.spell_id is GAZE:
            tasks=(*tasks,PcMagicTask(proof.source_id+':gaze-stagger',PcMagicTaskKind.STAGGER,proof.actor_id))
        return tasks
    if proof.spell_id is CURSE:
        return tuple(task for effect in effects for task in (
            PcMagicTask(effect.resolution_id,PcMagicTaskKind.MORK_CURSE_ARMOUR,effect.target_id,effect.potency),
            PcMagicTask(effect.resolution_id+':distracted',PcMagicTaskKind.SPELL_CONDITION,effect.target_id,
                spell_condition=Condition.DISTRACTED,spell_condition_rule_id=effect.spell_rule_id)))
    return ()


def is_gaze_whole_zone(state,cast):
    if cast.spell_id is not GAZE or cast.targets is None or state.battlefield is None:return False
    positions,_=_recipient_positions(state)
    zone=cast.targets.selected_target_id
    targets={row.target_id for row in cast.targets.targets}
    spatial=state.battlefield.spatial
    return all(body in targets for body,anchor in positions.items() if spatial.placement_for(anchor).zone_id==zone)


def _actual_attacker(proof):
    intent=proof.weapon_intent
    if intent.mount_attack:
        from towr.domain.pc_companion_models import mount_companion_actor_id
        return mount_companion_actor_id(proof.request.actor_id)
    return proof.request.actor_id


def _consumes_spell_buff(proof,actor,spell):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof
    if spell is BAD_MOON and type(proof) is PcSkullAttackProof:
        return proof.order.target_id==actor and proof.result.defender_test is not None
    if type(proof) not in pc_kernel_attack_types():return False
    if spell is EVIL_SUN:
        return (_actual_attacker(proof)==actor and proof.weapon_intent.attack_skill is Skill.MELEE
            and proof.request.kernel_request.attack.attacker_test.automatic_failure_rule_id is None)
    return (proof.request.target_id==actor
        and pc_kernel_resolution(proof).attack.defender_test is not None)


def _potential_greenskin_magic(state):
    # Most battles contain no intrinsic Wizard at all. The registry includes
    # admitted arrivals; avoid scanning history for each ordinary Test.
    if not getattr(state,'npc_magic',()):return False
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    from towr.domain.npc_support_models import npc_support_source
    definitions=(*(row.definition for row in state.source.npc_sources),
        *(row.source.initial_snapshot.definition for row in getattr(state,'reinforcements',())))
    return any(getattr(npc_support_source(definition),'spellcasting',None) in (
        NpcSpellcastingKind.WEIRDBOY,NpcSpellcastingKind.ODDGIT) for definition in definitions)


def greenskin_pending_effect(state,actor,spell):
    if not _potential_greenskin_magic(state):return 0
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_bilocation_combat import formal_effect_placements,bilocation_body_history
    last_use=max((index for index,proof in bilocation_body_history(state,actor)
        if _consumes_spell_buff(proof,actor,spell)),default=-1)
    return max((effect.potency for index,row in enumerate(state.history[last_use+1:],last_use+1)
        for cast in completed_casting_proofs((row,)) if cast.spell_id is spell and cast.targets is not None
        for effect in cast.targets.follow_ups if actor in formal_effect_placements(state,effect,creation_index=index)),default=0)


def greenskin_attack_modifiers(state,actor,skill):
    if skill is not Skill.MELEE:return ()
    potency=greenskin_pending_effect(state,actor,EVIL_SUN)
    if not potency:return ()
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.condition_models import Condition
    if pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):return ()
    return (DiceModifier(pc_spell_definition(EVIL_SUN).rule_id,potency,bypasses_pool_cap=True),)


def greenskin_protection_modifiers(state,actor):
    potency=greenskin_pending_effect(state,actor,BAD_MOON)
    return (DiceModifier(pc_spell_definition(BAD_MOON).rule_id,-potency),) if potency else ()


@dataclass(frozen=True,slots=True)
class PcMorksCurseArmour:
    task_id:str
    target_id:str
    potency:int
    original_physical:ResilienceProfile
    loss:int=field(init=False)
    result_physical:ResilienceProfile=field(init=False)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.task_id,self.target_id)):
            raise ValueError('Mork Curse retains its actual task and target')
        if type(self.potency) is not int or self.potency<1 or type(self.original_physical) is not ResilienceProfile:
            raise ValueError('Mork Curse needs its actual positive Potency and armour contribution')
        replace(self.original_physical)
        loss=min(self.potency,self.original_physical.bonus-self.original_physical.non_armour_bonus)
        object.__setattr__(self,'loss',loss)
        object.__setattr__(self,'result_physical',_apply_loss(self.original_physical,loss))


def _apply_loss(base,loss):
    if not loss:return base
    reduction=min(loss,base.bonus-base.non_armour_bonus)
    return replace(base,bonus=base.bonus-reduction,
        armoured=False if base.bonus-reduction==base.non_armour_bonus else base.armoured)


def morks_curse_armour_resilience(state,actor,base):
    if not _potential_greenskin_magic(state):return base
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    losses=sum(row.result.loss for _,row in bilocation_body_history(state,actor)
        if type(row) is PcMagicEffectProof and type(row.result) is PcMorksCurseArmour and row.result.target_id==actor)
    return _apply_loss(base,losses)


def morks_curse_armour_result(state,task):
    from towr.domain.pc_shield_models import pc_physical_equipment_resilience
    from towr.domain.pc_npc_resilience_models import npc_base_equipment_resilience
    before=(pc_physical_equipment_resilience(state,task.target_id) if task.target_id in state.source.pc_activation_order
        else npc_base_equipment_resilience(state,task.target_id))
    return PcMorksCurseArmour(task.id,task.target_id,task.value,before)


def apply_morks_curse_armour(state,task,result,updates):
    if result!=morks_curse_armour_result(state,task):
        raise ValueError('Mork Curse changed its actual physical armour contribution')
    if task.target_id in state.source.pc_activation_order:return updates
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view=MorrPhysicalView(state,dict(updates,history=(*state.history,PcMagicEffectProof(task,result))))
    current=pc_actor_npc_snapshot(view,task.target_id)
    after=replace(current,state=replace(current.state,current_resilience=npc_current_resilience(view,task.target_id)))
    return dict(updates,**pc_actor_npc_update(view,task.target_id,snapshot=after))

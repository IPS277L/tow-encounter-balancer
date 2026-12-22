"""Invocation of Nehek and Arise! heal actual undead bodies (GM1.1 VII133,170–171)."""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.rules.wound_table import lookup_wound


NPC_HEAL_SPELLS = (PcSpellId.INVOCATION_OF_NEHEK, PcSpellId.ARISE)


def _undead_minion(state,actor):
    if actor in state.source.pc_activation_order:
        return False
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return pc_actor_npc_snapshot(state,actor).definition.injury_policy is TargetInjuryPolicy.MINION


def _reanimation_allowed(state,actor,injury):
    """The actual corpse or magically disrupted body must still be available."""
    from towr.domain.injury_models import LastRitesMinionDestructionCause,ProfileDirectDeathCause
    from towr.domain.pc_miracle_life_models import morr_return_forbidden
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
    from towr.domain.pc_beast_command_models import pc_beast_departed_actor_ids
    from towr.domain.pc_necromancy_battlefield_models import buried_by_dwellers
    from towr.domain.pc_last_rites_models import pc_last_rites_corpse_facts,pc_last_rites_necromancy_permitted
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if (type(injury) is not ProfileInjuryState or not injury.defeated or not _undead_minion(state,actor)
            or injury.swarm_progress is not None or actor in state.exited_npc_ids
            or actor in rift_departed_actor_ids(state) or actor in pc_beast_departed_actor_ids(state)
            or type(injury.defeat_cause) is LastRitesMinionDestructionCause
            or (type(injury.defeat_cause) is ProfileDirectDeathCause and injury.defeat_cause.rule_id=='RULE-MISCAST-TABLE:catastrophic_death')
            or morr_return_forbidden(state,actor) or buried_by_dwellers(state,actor)):
        return False
    arrived=pc_reinforcement(state,actor)
    if arrived is not None and arrived.departed:
        return False
    if any(row.target_id==actor and not row.dead for row in state.morr_protections):
        return False  # The protected creature is still alive.
    corpse=next((row for row in pc_last_rites_corpse_facts(state) if row.corpse_id==actor),None)
    if corpse is not None and _confirmed_dead(state,actor,injury) and not pc_last_rites_necromancy_permitted(state,corpse):
        return False
    return True


def _healable_character_wound(injury):
    if injury.dead:
        return None
    eligible=tuple(wound for wound in injury.wounds if not wound.healed and wound.effect_resolved
        and not lookup_wound(wound.table_total).lethal)
    return max(eligible,key=lambda wound:wound.table_total).sequence if eligible else None


def _healing_choice(state,actor,injury):
    if type(injury) is CharacterInjuryState:
        return (int(_healable_character_wound(injury) is not None),False)
    if injury.swarm_progress is not None:
        return (0,False)
    if injury.defeated:
        return (0,_reanimation_allowed(state,actor,injury))
    return (int(injury.wounds>0),False)


def _recipient_positions(state,caster,recast):
    from towr.domain.pc_actor_models import pc_actor_side,pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import physical_spell_targets
    from towr.domain.pc_water_movement_models import water_physical_subjects
    side=pc_actor_side(state,caster)
    active=pc_active_actor_ids(state,None if recast else side)
    roster=(*state.source.npc_activation_order,*(row.source.actor_id for row in state.reinforcements))
    fallen=tuple(actor for actor in roster if actor not in active and (recast or pc_actor_side(state,actor) is side))
    positions={body:body for body in physical_spell_targets(state,(*active,*fallen))}
    if state.battlefield is not None:
        for anchor in active:
            positions.update((actor,anchor) for actor in water_physical_subjects(state,anchor) if actor!=anchor)
        present={row.entity_id for row in state.battlefield.spatial.placements}
        positions={body:anchor for body,anchor in positions.items() if anchor in present}
    from towr.domain.pc_gullet_models import gullet_area_target_allowed
    return {body:anchor for body,anchor in positions.items()
        if body==caster or gullet_area_target_allowed(state,caster,body)}


def npc_necromancy_heal_plan(state,actor,spell,potency,target_priority,maximum_targets=None,*,recast=False):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_models import SpellChoice,_magic_body_view,spell_effect_potency
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_necromancy_models import _undead_identity
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if spell not in NPC_HEAL_SPELLS:
        raise ValueError('necromantic healing requires its actual intrinsic spell')
    positions=_recipient_positions(state,actor,recast)
    definition=pc_spell_definition(spell)
    candidates=[]
    for body in positions if target_priority is None else target_priority:
        if body not in positions:
            continue
        if state.battlefield is not None and battlefield_range(state.battlefield,actor,positions[body]) not in (
                RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM):
            continue
        view,target=_magic_body_view(state,body)
        if _undead_identity(view,target)[0] is not True:
            continue
        injury=pc_actor_injury(view,target)
        heal,revive=_healing_choice(view,target,injury)
        if not (heal or revive):
            continue
        effective=spell_effect_potency(view,target,definition,potency)
        value=(2.0 if revive else 1.5+float(injury.conditions.has(Condition.CRITICALLY_INJURED))) if effective else 0.
        candidates.append((body,value))
    if target_priority is None:
        candidates.sort(key=lambda row:-row[1])
    quota=potency if maximum_targets is None else min(potency,maximum_targets)
    chosen=candidates[:quota]
    return SpellChoice(spell,tuple(body for body,_ in chosen),sum(value for _,value in chosen)) if chosen else SpellChoice()


@dataclass(frozen=True, slots=True)
class PcNecromancyHeal:
    target_id: str
    potency: int
    before: CharacterInjuryState | ProfileInjuryState
    independent_conditions: frozenset[Condition]
    reanimation_allowed: bool = False
    profile_drained_before: bool = False
    profile_drained_after: bool = False
    sequence: int | None = field(init=False)
    revived: bool = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_staunch_models import _character_staunch
        if type(self.target_id) is not str or not self.target_id.strip() or type(self.potency) is not int or self.potency<1:
            raise ValueError('necromantic healing requires its actual recipient and positive Potency')
        if type(self.before) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('necromantic healing requires its actual body')
        replace(self.before)
        if type(self.independent_conditions) is not frozenset or any(type(row) is not Condition for row in self.independent_conditions):
            raise TypeError('necromantic healing retains independently sustained Conditions')
        if any(type(value) is not bool for value in (self.reanimation_allowed,self.profile_drained_before,self.profile_drained_after)):
            raise TypeError('necromantic healing profile declarations require exact booleans')
        after=self.before
        sequence=None
        revived=False
        if type(after) is CharacterInjuryState:
            if self.reanimation_allowed:
                raise ValueError('only a defeated profile Minion can reanimate via this spell')
            sequence=_healable_character_wound(after)
            if sequence is not None:
                after=_character_staunch(after,sequence,True,self.independent_conditions)
        elif self.reanimation_allowed:
            if not after.defeated or after.wound_limit!=1 or after.swarm_progress is not None:
                raise ValueError('reanimation requires an actual defeated Minion')
            conditions=after.conditions
            if Condition.STAGGERED not in self.independent_conditions:
                conditions=conditions.without_condition(Condition.STAGGERED)
            after=replace(after,wounds=0,defeated=False,defeat_cause=None,conditions=conditions)
            revived=True
        elif not after.defeated and after.swarm_progress is None and after.wounds:
            after=replace(after,wounds=after.wounds-1)
        if type(after) is ProfileInjuryState and self.profile_drained_before and not self.profile_drained_after and Condition.DRAINED not in self.independent_conditions:
            after=replace(after,conditions=after.conditions.without_condition(Condition.DRAINED))
        object.__setattr__(self,'sequence',sequence)
        object.__setattr__(self,'revived',revived)
        object.__setattr__(self,'state',after)


def npc_necromancy_heal_result(state,task):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    from towr.domain.pc_condition_recover_models import active_transient_conditions
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources
    from towr.domain.pc_staunch_models import _profile_drained
    from towr.domain.pc_necromancy_models import _undead_identity
    target=task.target_id
    injury=pc_actor_injury(state,target)
    if _undead_identity(state,target)[0] is not True:
        raise ValueError('necromantic healing requires its actual undead recipient')
    heal,revive=_healing_choice(state,target,injury)
    before_band=after_band=False
    if type(injury) is ProfileInjuryState and (heal or revive):
        before_band=_profile_drained(state,target,injury)
        after_band=_profile_drained(state,target,replace(injury,wounds=max(0,injury.wounds-1),
            defeated=False,defeat_cause=None))
    independent=(_independent_conditions(state,target)|active_transient_conditions(state,target)
        |frozenset(row.condition for row in active_hit_condition_sources(state,{target})))
    return PcNecromancyHeal(target,task.value,injury,independent,revive,before_band,after_band)


def apply_npc_necromancy_heal(state,task,result,updates):
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_character_body
    if result!=npc_necromancy_heal_result(state,task):
        raise ValueError('necromantic healing changed its actual target body or wound')
    _put_injury(state,updates,task.target_id,result.state)
    view=MorrPhysicalView(state,updates)
    if type(result.state) is CharacterInjuryState and result.sequence is not None:
        from towr.domain.pc_prayer_projection import put_pc_prayer_healed_body
        body=pc_actor_character_body(view,task.target_id)
        put_pc_prayer_healed_body(state,updates,task.target_id,result.state,body.terminal_body)
    if result.revived:
        # Never restore an already closed turn or grant a second turn this round.
        # Existing roster admission picks up this same actor next round.
        clock=view.round_state
        if (task.target_id in tuple(row.entity_id for row in clock.participants)
                and task.target_id not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)):
            updates['round_state']=replace(clock,excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,task.target_id))
        updates['morr_protections']=tuple(row for row in view.morr_protections if row.target_id!=task.target_id)
    return updates


NPC_VANHEL = PcSpellId.NPC_VANHELS_DANSE_MACABRE
DJAF = PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES
USEKHP = PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION
NPC_BUFF_SPELLS = (NPC_VANHEL,DJAF,USEKHP)


def djaf_melee_modifiers(state,actor):
    from towr.domain.pc_formal_buff_models import active_formal_effects
    from towr.domain.test_models import DiceModifier
    return (DiceModifier(pc_spell_definition(DJAF).rule_id,1),) if active_formal_effects(state,DJAF,actor) else ()


def npc_necromancy_buff_plan(state,caster,spell,potency,target_priority,maximum_targets,*,zone_id=None,recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_side,pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range,_zone_distance
    from towr.domain.pc_bilocation_combat import physical_spell_targets,bilocation_body_owners
    from towr.domain.pc_magic_models import SpellChoice,spell_effect_potency,_magic_body_view
    from towr.domain.pc_formal_buff_models import active_formal_sources
    from towr.domain.pc_necromancy_models import _undead_identity,necromancy_plan
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.turn_models import CombatSide
    if spell is NPC_VANHEL:
        return necromancy_plan(state,caster,spell,potency,target_priority,maximum_targets,recast=recast)
    if spell not in (DJAF,USEKHP):
        raise ValueError('intrinsic necromancy Buff requires its actual spell')
    side=pc_actor_side(state,caster)
    roster=pc_active_actor_ids(state)
    field=state.battlefield
    definition=pc_spell_definition(spell)
    if spell is DJAF:
        if field is None:
            return SpellChoice()
        origin=field.spatial.placement_for(caster).zone_id
        candidates={}
        positions=_recipient_positions(state,caster,True)
        owners=bilocation_body_owners(state)
        for placement,anchor in positions.items():
            from towr.domain.pc_gullet_models import gullet_area_target_allowed
            if not gullet_area_target_allowed(state,caster,placement):continue
            target=owners.get(placement,placement)
            from towr.domain.injury_models import injury_is_defeated
            if injury_is_defeated(pc_actor_injury(state,target)) or target not in roster and placement==anchor:
                continue
            if _undead_identity(state,target)[0] is not True:
                continue
            zone=field.spatial.placement_for(anchor).zone_id
            if zone_id is not None and zone!=zone_id or _zone_distance(field.spatial.graph,origin,zone)>1:
                continue
            effective=spell_effect_potency(state,target,definition,potency)
            active=active_formal_sources(state,DJAF,placement)
            bonus=0. if effective==0 or active else .4*min(effective,3)
            if pc_actor_side(state,target) is not side:
                bonus=-bonus
            candidates.setdefault(zone,[]).append((placement,bonus))
        if not candidates:
            return SpellChoice()
        zone,rows=max(candidates.items(),key=lambda item:sum(value for _,value in item[1]))
        return SpellChoice(DJAF,tuple(target for target,_ in rows),sum(value for _,value in rows),zone_id=zone)
    targets=roster if recast else pc_active_actor_ids(state,next(other for other in CombatSide if other is not side))
    positions={body:body for body in physical_spell_targets(state,targets)}
    if field is not None:
        from towr.domain.pc_water_movement_models import water_physical_subjects
        from towr.domain.injury_models import injury_is_defeated
        for anchor in targets:
            positions.update((body,anchor) for body in water_physical_subjects(state,anchor)
                if body!=anchor and not injury_is_defeated(pc_actor_injury(state,body)))
    candidates=[]
    for placement in positions if target_priority is None else target_priority:
        from towr.domain.pc_gullet_models import gullet_area_target_allowed
        if (placement not in positions or not gullet_area_target_allowed(state,caster,placement)
                or platter_prevents_violence(state,caster,placement)):
            continue
        if field is not None and battlefield_range(field,caster,positions[placement]) not in (
                RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM):
            continue
        view,target=_magic_body_view(state,placement)
        body=pc_actor_injury(view,target)
        effective=spell_effect_potency(view,target,definition,potency)
        if body.conditions.has(Condition.DRAINED) or body.conditions.immunity(Condition.DRAINED) is not None:
            value=0.
        else:
            value=.6*min(3,effective)
        candidates.append((placement,value))
    if target_priority is None:
        candidates.sort(key=lambda row:-row[1])
    quota=potency if maximum_targets is None else min(potency,maximum_targets)
    rows=candidates[:quota]
    return SpellChoice(USEKHP,tuple(target for target,_ in rows),sum(value for _,value in rows)) if rows else SpellChoice()


def npc_desiccation_tasks(state,effects):
    from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
    from towr.domain.pc_improvised_spell_models import PettyDuration
    return tuple(PcMagicTask(effect.resolution_id,PcMagicTaskKind.SPELL_CONDITION,effect.target_id,
        spell_condition=Condition.DRAINED,spell_duration=PettyDuration(0,effect.potency),
        spell_condition_rule_id=effect.spell_rule_id) for effect in effects)

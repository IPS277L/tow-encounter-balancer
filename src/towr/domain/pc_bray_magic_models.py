"""Bray-Shaman's intrinsic magic, GM1.1 VII151."""
from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition
from towr.domain.test_models import DiceModifier,Skill

MANTLE=PcSpellId.MANTLE_OF_GHOROK
VILETIDE=PcSpellId.VILETIDE
DEVOLVE=PcSpellId.DEVOLVE
BRAY_SPELLS=(MANTLE,VILETIDE,DEVOLVE)
BORN_INTO_MAGIC_RULE_ID='RULE-NPC-MAGIC:born-into-magic'


def bray_spell_definition(spell):
    from towr.domain.magic_models import FormalSpellDefinition,SpellDuration,SpellRange,SpellTargetKind
    rows={MANTLE:(1,SpellTargetKind.ZONE,SpellRange.CLOSE,SpellDuration.INSTANT),
        VILETIDE:(2,SpellTargetKind.ZONE,SpellRange.MEDIUM,SpellDuration.INSTANT),
        DEVOLVE:(4,SpellTargetKind.CREATURE,SpellRange.MEDIUM,SpellDuration.OTHER)}
    return FormalSpellDefinition('RULE-NPC-MAGIC:'+spell.value.replace('_','-'),'beastmen',*rows[spell])


def born_into_magic_dice(state,actor):
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    for other in pc_active_actor_ids(state):
        if actor_wizard(state,other) is None or not actor_magic_state(state,other).miscast_dice:
            continue
        if (other==actor or state.battlefield is None or
                battlefield_range(state.battlefield,pc_spatial_actor_id(state,actor),pc_spatial_actor_id(state,other))
                is not RangedWeaponRange.EXTREME):
            return (DiceModifier(BORN_INTO_MAGIC_RULE_ID,1),)
    return ()


def _devolve_blocked(state,actor):
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    return bool(pc_undead_psychological_immunities(state,actor))


def bray_spell_plan(state,actor,spell,potency,target_priority,maximum_targets,*,zone_id=None,recast=False):
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_greenskin_magic_models import _recipient_positions
    from towr.domain.pc_magic_models import SpellChoice,_magic_body_view,_magic_resilience,spell_effect_potency
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.condition_models import Condition
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    definition=pc_spell_definition(spell)
    positions,owners=_recipient_positions(state,actor)
    field=state.battlefield
    if field is None and spell is not DEVOLVE:
        return SpellChoice()
    side=pc_actor_side(state,actor)
    spatial=None if field is None else field.spatial
    origin=None if spatial is None else spatial.placement_for(actor).zone_id
    candidates={}
    targets=positions if spell is not DEVOLVE or target_priority is None else target_priority
    for placement in targets:
        anchor=positions.get(placement)
        if anchor is None:
            continue
        from towr.domain.pc_gullet_models import gullet_area_target_allowed
        if spell in (MANTLE,VILETIDE) and not gullet_area_target_allowed(state,actor,placement):
            continue
        target=owners.get(placement,placement)
        allied=pc_actor_side(state,target) is side
        view,actual=_magic_body_view(state,placement)
        injury=pc_actor_injury(view,actual)
        if injury_is_defeated(injury) or target!=actor and platter_prevents_violence(state,actor,placement):
            continue
        distance=RangedWeaponRange.CLOSE if field is None or anchor==actor else battlefield_range(field,actor,anchor)
        if distance not in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM):
            continue
        zone=None if spatial is None else spatial.placement_for(anchor).zone_id
        effective=spell_effect_potency(view,actual,definition,potency)
        if spell is DEVOLVE:
            if allied and not recast or _devolve_blocked(view,actual) or devolved(view,actual):
                continue
            value=1.5+min(3,effective)*.4 if effective else 0.
        else:
            if spell is MANTLE and zone!=origin or zone_id is not None and zone!=zone_id:
                continue
            will_wound=injury.conditions.has(Condition.STAGGERED)
            if spell is VILETIDE:
                will_wound=will_wound or effective>_magic_resilience(view,actual).without_armour
            value=1.0 if will_wound else .5
            value=value if effective else 0.
            if allied:value*=-1
        candidates.setdefault(zone,[]).append((placement,value))
    if not candidates:
        return SpellChoice()
    if spell is DEVOLVE:
        ordered=tuple(row for rows in candidates.values() for row in rows)
        picked=ordered[0] if recast and target_priority is not None else max(ordered,key=lambda row:row[1])
        return SpellChoice(spell,(picked[0],),picked[1])
    zone,recipients=max(candidates.items(),key=lambda item:sum(value for _,value in item[1]))
    return SpellChoice(spell,tuple(target for target,_ in recipients),sum(value for _,value in recipients),zone_id=zone)


def bray_release_tasks(proof,state):
    from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    effects=proof.targets.follow_ups
    if proof.spell_id is MANTLE:
        return tuple(PcMagicTask(row.resolution_id,PcMagicTaskKind.STAGGER,row.target_id) for row in effects)
    if proof.spell_id is VILETIDE:
        return tuple(PcMagicTask(row.resolution_id,PcMagicTaskKind.DAMAGE,row.target_id,row.potency,
            ignores_armour=True,whole_zone_spell=True) for row in effects)
    owners=bilocation_body_owners(state)
    return tuple(PcMagicTask(row.resolution_id,PcMagicTaskKind.DEVOLVE_RESISTANCE,row.target_id,row.potency)
        for row in effects if not _devolve_blocked(state,owners.get(row.target_id,row.target_id)))


def devolve_test(state,task):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_scrutiny_models import _social_test
    target=task.target_id
    if injury_is_defeated(pc_actor_injury(state,target)) or _devolve_blocked(state,target):
        return None
    return _social_test(state,target,task.id+':willpower',Skill.WILLPOWER,state.magic_pending.caster_id,
        sight_required=False,honour=False)


def project_devolve_test(state,proof):
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.test_models import TestResult
    task=proof.task
    test=devolve_test(state,task)
    if test is None:
        if proof!=PcMagicEffectProof(task):
            raise ValueError('Devolve cannot alter an immune or absent body')
        return {}
    if (type(proof.result) is not TestResult or proof.result.honour_bound is not None
            or proof.previous_injury is not None or proof.decision is not None or proof.gm_disposition is not None):
        raise ValueError('Devolve requires its actual Willpower Test')
    updates={}
    project_distract_test(state,updates,task.target_id,Skill.WILLPOWER,test,proof.result,
        proof.fate_decline,proof.glorious,allow_honour=False)
    return updates


def devolved_placements(state,lifetime):
    from towr.domain.pc_bilocation_combat import formal_effect_placements
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.test_models import TestResult
    failed={proof.task.id for row in state.history if type(proof:=pc_melee_proof_event(row)) is PcMagicEffectProof
        and proof.task.kind is PcMagicTaskKind.DEVOLVE_RESISTANCE and type(proof.result) is TestResult
        and proof.result.effective_successes<proof.task.value}
    return tuple(placement for effect in lifetime.active_effects if effect.resolution_id in failed
        for placement in formal_effect_placements(state,effect,creation_index=lifetime.creation_history_index))


def devolved(state,actor):
    """Only a failed actual resistance and its retained physical spell body count."""
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    from towr.domain.npc_support_models import npc_support_source
    if not any(getattr(npc_support_source(row.definition),'spellcasting',None) is NpcSpellcastingKind.BRAY_SHAMAN
            for row in (*state.source.npc_sources,*(row.source.initial_snapshot for row in state.reinforcements))):
        return False
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    if not any(row.spell_id is DEVOLVE for row in completed_casting_proofs(state.history)):
        return False
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    return any(actor in devolved_placements(state,lifetime) for lifetime in pc_cast_spell_lifetimes(state)
        if lifetime.instance.preflight.definition.rule_id==pc_spell_definition(DEVOLVE).rule_id)


def validate_bray_magic_scene(source):
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_faith_admission_models import _sources,_require_test,_npc_source
    from towr.domain.pc_book_npc_test_sources import book_distract_profile
    scene=source.battlefield
    context=None if scene is None else scene.faith_context
    def bray(definition):
        support=npc_support_source(definition)
        return getattr(support,'spellcasting',None) in (NpcSpellcastingKind.BRAY_SHAMAN,NpcSpellcastingKind.HERMIT_WITCH) and support.arcane_paraphernalia
    def creature_bray(npc):
        if npc is None:return False
        definition=getattr(npc,'definition',None)
        support=getattr(npc,'support',None)
        return (bray(definition) if definition is not None else
            getattr(support,'spellcasting',None) in (NpcSpellcastingKind.BRAY_SHAMAN,NpcSpellcastingKind.HERMIT_WITCH) and support.arcane_paraphernalia)
    arrivals=() if context is None else tuple(spec.npc for offer in context.miracle_offers for spec in offer.reinforcements)
    if scene is not None:
        arrivals=(*arrivals,*(row.npc for row in scene.daemon_rifts),
            *(row.npc for call in scene.whistleblower_calls for row in call.reinforcements))
    if not any(bray(row.definition) for row in source.npc_sources) and not any(creature_bray(row) for row in arrivals):
        return
    bodies=_sources(source,context)
    sides={row.actor_id:row.side for row in bodies if row.actor_id is not None}
    if scene is not None:
        from towr.domain.miscast_effect_models import MiscastDaemonInitialCourse
        from towr.domain.turn_models import CombatSide
        for row in scene.daemon_rifts:
            if row.course is MiscastDaemonInitialCourse.ACT_IMMEDIATELY:
                side=next(side for side in CombatSide if side is not sides[row.caster_id])
                bodies=(*bodies,_npc_source('Daemon Rift '+row.caster_id,side,None,row.npc,getattr(row.npc,'definition',None)))
        for call in scene.whistleblower_calls:
            bodies=(*bodies,*(_npc_source('Whistleblower '+call.id+'/'+row.id,sides[call.actor_id],None,
                row.npc,getattr(row.npc,'definition',None)) for row in call.reinforcements))
    casters={row.side for row in bodies if (row.definition is not None and bray(row.definition)) or creature_bray(row.npc)}
    for body in bodies:
        if not any(side is not body.side for side in casters):continue
        if body.pc is None and body.npc is None:
            if book_distract_profile(body.definition,Skill.WILLPOWER) is None:
                raise ValueError('Intrinsic hostile spell requires its actual NPC Willpower for '+body.label)
        else:
            _require_test(body,Skill.WILLPOWER,'Devolve / Mind Razor')

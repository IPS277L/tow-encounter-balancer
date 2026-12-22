"""Battle Magic beneficiaries and duration queries for PG1.4 VIII162–163."""
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition


def active_formal_sources(state, spell, actor):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects, pc_cast_spell_lifetimes
    from towr.domain.pc_bilocation_combat import formal_effect_placements
    from towr.domain.pc_initial_spell_models import BODY_SCOPED_INITIAL_SPELLS
    rule_id = pc_spell_definition(spell).rule_id
    scoped = spell in BODY_SCOPED_INITIAL_SPELLS
    initial = tuple((row,effect) for row in state.source.ongoing_spells
        if row.instance.preflight.definition.rule_id == rule_id
        for effect in active_initial_spell_effects(state,row)
        if actor in (formal_effect_placements(state,effect,initial=row) if scoped else (effect.target_id,)))
    if not any(row.spell_id is spell for row in completed_casting_proofs(state.history)):
        return initial
    runtime = tuple((row,effect) for row in pc_cast_spell_lifetimes(state)
        if row.instance.preflight.definition.rule_id == rule_id
        for effect in row.active_effects
        if actor in (formal_effect_placements(state,effect,creation_index=row.creation_history_index)
            if scoped else (effect.target_id,)))
    return (*initial,*runtime)


def active_formal_effects(state, spell, actor):
    return tuple(effect for _,effect in active_formal_sources(state,spell,actor))


def formal_buff_plan(state, actor, spell, potency, priority, maximum_targets, *, recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    definition=pc_spell_definition(spell)
    allies = (pc_active_actor_ids(state) if recast and spell is PcSpellId.FLEETFOOT
        else pc_active_actor_ids(state, pc_actor_side(state, actor)))
    from towr.domain.pc_bilocation_combat import physical_spell_targets, bilocation_targets_by_placement, bilocation_body_view
    from towr.domain.pc_gullet_models import gullet_area_target_allowed
    allies = physical_spell_targets(state,allies)
    bodies = bilocation_targets_by_placement(state)
    candidates=[]
    for target in allies if priority is None else priority:
        if target not in allies:
            continue
        if target!=actor and not gullet_area_target_allowed(state,actor,target):
            continue
        distance=battlefield_range(state.battlefield,actor,target) if state.battlefield is not None else RangedWeaponRange.CLOSE
        body = bodies.get(target)
        recipient = target if body is None else body.effect.caster_id
        view = state if body is None else bilocation_body_view(state,body)
        effective=spell_effect_potency(view,recipient,definition,potency)
        if spell is PcSpellId.OAKEN_SHIELD:
            from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
            if distance not in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT):
                continue
            value=0.75 if effective and not ongoing_armour_sources(view,recipient) else 0.0
        elif spell is PcSpellId.FLEETFOOT:
            from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
            from towr.domain.movement_models import MovementSpeed
            from towr.domain.injury_models import CharacterInjuryState,WoundRestriction
            from towr.domain.pc_heavy_wound_models import restriction_sources
            if distance is RangedWeaponRange.EXTREME:
                continue
            injury=pc_actor_injury(view,recipient)
            slow_wound=type(injury) is CharacterInjuryState and restriction_sources(injury,WoundRestriction.SPEED_IS_SLOW)
            value=0.45 if (effective and not slow_wound
                and pc_battlefield_actor_speed(view,recipient) is not MovementSpeed.FAST) else 0.0
        else:
            from towr.domain.pc_broken_battlefield_models import _broken_removable
            from towr.domain.pc_condition_recover_models import _recovery_profile_available
            from towr.domain.test_models import Skill
            if distance is RangedWeaponRange.EXTREME:
                continue
            value=1.0 if (effective and _recovery_profile_available(view,recipient,Skill.WILLPOWER)
                and _broken_removable(view,recipient,pc_actor_injury(view,recipient))) else 0.0
        candidates.append((target,value))
    if priority is None:
        candidates.sort(key=lambda row:-row[1])
    if spell is PcSpellId.OAKEN_SHIELD:
        own=next((pair for pair in candidates if pair[0]==actor),None)
        if own is None:
            return SpellChoice()
        count=potency if maximum_targets is None else max(0,min(potency,maximum_targets-1))
        group=(own,*tuple(pair for pair in candidates if pair[0]!=actor)[:count])
        return SpellChoice(spell,tuple(target for target,_ in group),sum(value for _,value in group))
    quota=potency if maximum_targets is None else min(potency,maximum_targets)
    spatial=None if state.battlefield is None else state.battlefield.spatial
    groups={}
    for target,value in candidates:
        zone=state.source.facts.zone_id if spatial is None else spatial.placement_for(target).zone_id
        groups.setdefault(zone,[]).append((target,value))
    selected=max((group[:quota] for group in groups.values()),key=lambda group:sum(value for _,value in group),default=())
    return SpellChoice(spell,tuple(target for target,_ in selected),sum(value for _,value in selected)) if selected else SpellChoice()


def rally_test(state, task):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import _broken_removable, broken_recovery_test
    from towr.domain.pc_condition_recover_models import _recovery_profile_available
    from towr.domain.pc_oath_models import filter_honour_test
    from towr.domain.test_models import Skill
    actor=task.target_id
    if (not _broken_removable(state,actor,pc_actor_injury(state,actor))
            or not _recovery_profile_available(state,actor,Skill.WILLPOWER)):
        return None
    return filter_honour_test(broken_recovery_test(state, actor, task.id+':willpower'))


def project_rally_test(state, proof):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import recovered_broken_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.test_models import Skill, TestResult
    test=rally_test(state,proof.task)
    if test is None:
        if proof!=PcMagicEffectProof(proof.task):
            raise ValueError('Rally cannot record a Test for a recipient without removable Broken')
        return {}
    if (type(proof.result) is not TestResult or proof.result.honour_bound is not None
            or proof.previous_injury is not None or proof.decision is not None or proof.gm_disposition is not None):
        raise ValueError('Rally needs the actual recipient’s Willpower result')
    changes={}
    actor=proof.task.target_id
    project_distract_test(state,changes,actor,Skill.WILLPOWER,test,proof.result,proof.fate_decline,proof.glorious)
    if proof.result.effective_successes >= pc_actor_injury(state,actor).conditions.broken_recovery_threshold:
        view=MorrPhysicalView(state,changes)
        injury=pc_actor_injury(view,actor)
        _put_injury(state, changes, actor, recovered_broken_injury(injury))
    return changes

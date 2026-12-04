"""Native weapon and medical Favours from current observance and actual facts."""
from towr.domain.talent_models import DeityId
from towr.domain.weapon_catalog import WeaponKind


def pc_faith_weapon_damage(state,use,target_id):
    if use is None or not state.faith_actors:return ()
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.faith_favour_models import faith_favour_weapon_damage
    owner=actor_faith(state,use.actor_id)
    if owner is None:return ()
    source=owner.observance.effective_favour_source
    undead=False
    if (source.active and source.access.deity is DeityId.MORR
            and use.kind is not WeaponKind.UNARMED):
        context=None if state.source.battlefield is None else state.source.battlefield.faith_context
        from towr.domain.pc_summon_registry_models import pc_creature_undead_status
        status=pc_creature_undead_status(state,target_id)
        from towr.domain.pc_undead_minion_models import pc_undead_minion_source
        canonical=pc_undead_minion_source(state,target_id)
        if canonical is not None:
            if status is False:raise ValueError('Morr Favour cannot relabel a canonical Undead Minion as living')
            status=True
        if status is None:
            raise ValueError('Morr weapon Favour requires its actual target creature fact')
        undead=status
    return faith_favour_weapon_damage(source,use,target_undead=undead)


def pc_faith_weapon_impact(state,use,target_id,impact):
    """Compose actual Prayer and Favour sources once after item preparation.

    The caller prepares intrinsic contributions with the actual enchanted
    item IDs. Blessing another contributor never changes the primary source.
    """
    from dataclasses import replace
    from towr.domain.attack_models import DamageImpactSpec
    if type(impact) is DamageImpactSpec and use is not None:
        from towr.domain.talent_actor_models import actor_acquired_talents
        from towr.domain.talent_vow_models import vow_magical_impact
        impact=vow_magical_impact(impact,actor_acquired_talents(state,use.actor_id))
    if type(impact) is not DamageImpactSpec or use is None or not getattr(state,'faith_actors',()):
        return impact
    from towr.domain.pc_prayer_effect_models import pc_prayer_weapon_impact
    impact=pc_prayer_weapon_impact(state,use,impact)
    favour=pc_faith_weapon_damage(state,use,target_id)
    if favour:impact=replace(impact,damage_modifiers=(*impact.damage_modifiers,*favour))
    return vow_magical_impact(impact,actor_acquired_talents(state,use.actor_id))


def pc_faith_medical_test(state,actor,test):
    """The medical owner supplies a genuine treatment Test, never a Skill label."""
    if not getattr(state,'faith_actors',()):return test
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.faith_favour_models import faith_favour_test,FaithFavourTestPurpose
    owner=actor_faith(state,actor)
    if owner is None:return test
    return faith_favour_test(owner.observance.effective_favour_source,test,
        FaithFavourTestPurpose.TREAT_INJURY_OR_ILLNESS,effective_medical_injury(state,actor).conditions)

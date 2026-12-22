"""Admit Undead Minion rules from a Skeletal Steed or raised Skeleton (GM VII168)."""
from towr.domain.pc_actor_models import pc_companion
from towr.domain.pc_mount_models import CombatMount
from towr.domain.undead_minion_models import UndeadMinionSource


def pc_undead_minion_source(state, actor):
    from towr.domain.pc_raise_dead_models import raised_skeleton
    if raised_skeleton(state, actor) is not None:
        return UndeadMinionSource(actor)
    row = pc_companion(state, actor)
    if row is None:
        return None
    mount = next(mount for mount in state.mounts if mount.actor_id == row.rider_id)
    return UndeadMinionSource(actor) if mount.mount is CombatMount.SKELETAL_STEED else None


def pc_undead_psychological_immunities(state, actor):
    from towr.domain.pc_social_illusion_models import confirmed_skeleton
    from towr.domain.undead_minion_models import undead_minion_effect_immunities
    source = pc_undead_minion_source(state, actor)
    if source is None and confirmed_skeleton(state.source.battlefield,actor):
        source = UndeadMinionSource(actor)
    from towr.domain.pc_monstrosity_models import undead_monstrosity, monstrosity_reaction_spec
    from towr.domain.condition_models import EffectClassification, EffectImmunity
    from towr.domain.pc_brute_ability_models import actor_is_undead_warlord,UNDEAD_WARLORD_RULE_ID
    from towr.domain.pc_nehekharan_models import nehekharan_immortal,NEHEKHARAN_IMMORTAL_RULE_ID
    from towr.domain.pc_vampire_models import actor_vampire,LAHMIA_RULE_ID
    if actor_vampire(state,actor):
        return (EffectImmunity(EffectClassification.PSYCHOLOGICAL,LAHMIA_RULE_ID),)
    if nehekharan_immortal(state,actor):
        return (EffectImmunity(EffectClassification.PSYCHOLOGICAL,NEHEKHARAN_IMMORTAL_RULE_ID),)
    if actor_is_undead_warlord(state,actor):
        return (EffectImmunity(EffectClassification.PSYCHOLOGICAL,UNDEAD_WARLORD_RULE_ID),)
    if undead_monstrosity(state, actor):
        return (EffectImmunity(EffectClassification.PSYCHOLOGICAL,
            monstrosity_reaction_spec(state,actor).rule_id),)
    return undead_minion_effect_immunities(source,actor)


def undead_physiological_immunity(state,actor):
    from towr.domain.pc_monstrosity_models import undead_monstrosity
    from towr.domain.pc_brute_ability_models import actor_is_undead_warlord
    from towr.domain.pc_nehekharan_models import nehekharan_immortal
    from towr.domain.pc_vampire_models import actor_vampire
    return undead_monstrosity(state,actor) or actor_is_undead_warlord(state,actor) or nehekharan_immortal(state,actor) or actor_vampire(state,actor)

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
    return undead_minion_effect_immunities(source,actor)

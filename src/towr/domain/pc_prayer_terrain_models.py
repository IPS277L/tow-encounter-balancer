"""Paid Tanglefoot effects on actual movement, PG1.4 VII141."""


def pc_prayer_terrain_difficult(state,actor,zone)->bool:
    if not getattr(state,'faith_actors',()):return False
    from towr.domain.pc_taal_priest_models import innate_taal_favour
    from towr.domain.pc_mount_models import pc_is_mounted
    if innate_taal_favour(state,actor) and not pc_is_mounted(state,actor):return False
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect,pc_active_prayer_sources
    from towr.domain.faith_catalog import PrayerId
    vegetation={}
    for proof in state.history:
        if (type(proof) is PcPrayerEffectProof and type(proof.effect) is PcOngoingPrayerEffect
                and proof.effect.source.activation.prayer_id is PrayerId.TANGLEFOOT):
            fact=proof.effect.vegetation
            previous=vegetation.get(fact.zone_id)
            if previous is not None and previous.vegetation_present!=fact.vegetation_present:
                raise ValueError('paid Tanglefoot sources cannot contradict actual Zone vegetation')
            vegetation[fact.zone_id]=fact
    if not vegetation:return False
    from towr.domain.faith_ongoing_prayer_models import tanglefoot_difficult
    sources=tuple(row for row in pc_active_prayer_sources(state) if row.activation.prayer_id is PrayerId.TANGLEFOOT)
    return tanglefoot_difficult(sources,tuple(vegetation.values()),actor,zone,
        battle_id=state.source.id,battlefield=state.battlefield,
        current_observances=tuple(row.observance for row in state.faith_actors))

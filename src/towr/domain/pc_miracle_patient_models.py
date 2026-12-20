"""Physical availability of a healing patient, distinct from archived bodies.

An actor bank retains bodies for provenance after departure or disappearance.
That history is not permission to heal an absent body or create a separate
target for a still-attached mount (accepted C47).
"""


def miracle_patient_present(state,target):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    # Validate actual membership even if a stale spatial marker survived.
    pc_actor_injury(state,target)
    summoned=pc_summon(state,target)
    if summoned is not None and summoned.vanished:return False
    arrival=pc_reinforcement(state,target)
    if arrival is not None and arrival.departed:return False
    companion=pc_companion(state,target)
    if companion is not None and companion.retained_since_round is None:return False
    return any(row.entity_id==target for row in state.battlefield.spatial.placements)


def miracle_patient_ids(state,actor,recovery):
    """Resolve only actual bodies from the declared finite source, in bank order."""
    from towr.domain.faith_miracle_patient_models import MiraclePatientKind
    from towr.domain.pc_actor_models import pc_actor_side
    source=recovery.patient_source
    if source is None:return (recovery.target_id,)
    pairs=()
    if source.kind is MiraclePatientKind.MOUNT_COMPANION:
        from towr.domain.pc_actor_models import _companions
        pairs=tuple((row.snapshot.state.actor_id,row.rider_id) for row in _companions(state))
    elif source.kind is MiraclePatientKind.PRAYER_SUMMON:
        from towr.domain.pc_summon_registry_models import pc_summon_bank
        pairs=tuple((row.source.actor_id,row.source.summoner_id) for row in pc_summon_bank(state))
    else:
        from towr.domain.pc_reinforcement_models import pc_reinforcement_bank
        from towr.domain.pc_miracle_models import PcMiracleProof
        pairs=tuple((row.source.actor_id,row.source.summoner_id) for row in pc_reinforcement_bank(state)
            if type(row.source.proof) is PcMiracleProof and row.source.proof.offer.id==source.offer_id
            and row.source.arrival.spec.id==source.reinforcement_id)
    side=pc_actor_side(state,actor)
    return tuple(target for target,owner in pairs if (source.owner_id is None or owner==source.owner_id)
        and (not source.same_side_only or pc_actor_side(state,target) is side))


def miracle_profile_wound_conditions(state,target):
    """Current printed Drained bands, GM93/136/175–176, from actual body sources.

    An ACK applies the band when a Wound is gained. True numeric healing can
    remove its cause; unrelated Conditions are not ordinary Recover benefits.
    """
    from towr.domain.condition_models import Condition
    from towr.domain.injury_models import ProfileInjuryState
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion
    injury=pc_actor_injury(state,target)
    if type(injury) is not ProfileInjuryState or not injury.conditions.has(Condition.DRAINED):return frozenset()
    companion=pc_companion(state,target)
    if companion is not None:
        from towr.domain.pc_companion_effect_models import companion_profile
        from towr.domain.pc_mount_companion_sources import MountCompanionWoundBand
        band=companion_profile(state,target).wound_band
        if (band is MountCompanionWoundBand.DRAINED_1_2 and 1<=injury.wounds<=2
                or band is MountCompanionWoundBand.DRAINED_2 and injury.wounds==2):
            return frozenset((Condition.DRAINED,))
        return frozenset()
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    creature=pc_summon(state,target) or pc_reinforcement(state,target)
    if creature is not None and creature.source.abilities is not None:
        from towr.domain.faith_summon_models import validate_white_wolf_combat_source
        validate_white_wolf_combat_source(creature.source)
        if injury.wounds==1:return frozenset((Condition.DRAINED,))
    return frozenset()

"""Paid native Martyr activation and its current ordered sources, PG VII149.

Only activation needs Long Range. Recipient availability and the one incoming
Wounds Table obligation belong to the separate Martyr routing owner.
"""
from dataclasses import dataclass,replace

from towr.domain.faith_catalog import PrayerDuration,PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source
from towr.domain.faith_prayer_test_models import _same
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


@dataclass(frozen=True,slots=True)
class PcMartyrPrayerEffect:
    source:PaidPrayerEffectSource

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        activation=self.source.activation
        if (activation.prayer_id is not PrayerId.MARTYR
                or activation.duration is not PrayerDuration.END_OF_BATTLE
                or not self.source.active):
            raise ValueError('Martyr requires its actual active paid invocation until battle end')
        if len(activation.target_ids)!=1:
            raise ValueError('Martyr chooses exactly one actual creature')
        if battlefield_range(self.source.activation_battlefield,activation.actor_id,
                activation.target_ids[0]) not in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,
                    RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG):
            raise ValueError('Martyr requires its actual target within Long Range at activation')


def prepare_pc_martyr(before,action)->PcMartyrPrayerEffect:
    from towr.domain.pc_prayer_action_models import PcPrayerActionResult
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if type(action) is not PcPrayerActionResult or not _same(action,replace(action)):
        raise TypeError('Martyr retains its complete actual native paid Prayer')
    if action.source_request.source is not before:
        raise ValueError('Martyr payment changed its actual native before frame')
    effect=PcMartyrPrayerEffect(PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield))
    target=effect.source.activation.target_ids[0]
    injury=pc_actor_injury(before,target)
    if _confirmed_dead(before,target,injury):
        raise ValueError('Martyr requires a living actual creature at activation')
    return effect


def validate_pc_martyr_effect(before,action,effect):
    if type(effect) is not PcMartyrPrayerEffect:
        raise TypeError('Martyr requires its exact connected paid effect')
    if not _same(effect,prepare_pc_martyr(before,action)):
        raise ValueError('Martyr changed its actual target, payment or activation geometry')


def pc_active_martyr_sources(state)->tuple[PaidPrayerEffectSource,...]:
    """Retain real invocation order; no range maintenance or guessed expiry.

    A dead or defeated caster does not erase the paid source. The routing
    owner checks its own actual recipient body before transferring a Wound.
    """
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.faith_ongoing_prayer_models import _sources
    from towr.domain.pc_faith_battle_end_models import pc_faith_prayer_source_current
    if not getattr(state,'faith_actors',()):return ()
    values=[]
    for proof in state.history:
        if type(proof) is not PcPrayerEffectProof or type(proof.effect) is not PcMartyrPrayerEffect:continue
        effect=proof.effect
        if not _same(effect,replace(effect)):
            raise ValueError('Martyr bank changed an actual paid activation')
        paid=effect.source
        if not pc_faith_prayer_source_current(state,paid):continue
        owner=actor_faith(state,paid.activation.actor_id)
        if owner is None:raise ValueError('Martyr source lost its actual current Faith owner')
        values.append(replace(paid,observance=owner.observance))
    sources=tuple(values)
    _sources(sources,state.source.id,state.battlefield)
    return tuple(source for source in sources if source.active)

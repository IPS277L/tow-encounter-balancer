"""Actual externally owned Stagger sources for Hoarfrost's Chill.

This inventory reads admitted physical receipts. It neither attributes the
automatic price of a MISS to a defender. C46 includes the priest's actual
Wild Attack self-price. Kernel, wave and voluntary prices remain distinct.
"""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition,StaggerOutcome
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_chill_prayer_models import HoarfrostOwnedStagger,HoarfrostKernelStagger,HoarfrostWildStagger
from towr.domain.faith_prayer_test_models import _same


@dataclass(frozen=True,slots=True)
class PcHoarfrostStagger:
    source_index:int
    effect:HoarfrostOwnedStagger|HoarfrostKernelStagger|HoarfrostWildStagger

    def __post_init__(self):
        if type(self.source_index) is not int or self.source_index<0:
            raise TypeError('Hoarfrost source retains its exact nonnegative producer position')
        if type(self.effect) not in (HoarfrostOwnedStagger,HoarfrostKernelStagger,HoarfrostWildStagger):
            raise TypeError('Hoarfrost source retains its actual Kernel or explicit Stagger impact')
        if not _same(replace(self.effect),self.effect) or not self.effect.triggered:
            raise ValueError('Hoarfrost source requires a canonical actual new owned Staggered application')

    @property
    def id(self):return self.effect.impact_id
    @property
    def target_id(self):return self.effect.target_id
    @property
    def inflictor_actor_id(self):return self.effect.inflictor_actor_id


def hoarfrost_producer_before(state,index):
    """The real native before-frame retained by its concrete action owner."""
    from towr.domain.pc_melee_result_models import PcMeleeState
    record=next((row for row in state.faith_combat_steps if row.after_step_count==index),None)
    if record is not None:return record.source
    proof=state.history[index]
    before=getattr(proof,'source',None)
    if type(before) is PcMeleeState:return before
    request=getattr(proof,'source_request',None)
    before=None if request is None else getattr(request,'source',None)
    if type(before) is PcMeleeState:return before
    raise ValueError('Hoarfrost producer lost its actual admitted preceding combat frame')


def _paid(before,actor):
    from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
    return next((source for source in pc_active_prayer_sources(before)
        if source.active and source.activation.actor_id==actor
        and source.activation.prayer_id is PrayerId.HOARFROSTS_CHILL),None)


def pc_hoarfrost_staggers(state):
    """Known real inflictors; no inference from changed Conditions or names."""
    if not getattr(state,'faith_actors',()):return ()
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
    if not any(type(proof) is PcPrayerEffectProof and type(proof.effect) is PcOngoingPrayerEffect
            and proof.effect.source.activation.prayer_id is PrayerId.HOARFROSTS_CHILL
            for proof in state.history):return ()
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof,PcBlunderbussNearbyProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingStartProof,PcCleavingTargetProof
    from towr.domain.pc_warped_form_models import STAGGER_WAVE_ACTIVATION_TYPES,PcWarpedFormTargetProof
    from towr.domain.pc_generated_talents import PcWildAttackProof,WildAttackBodyPrice
    attacks={proof.request.kernel_request.id:proof for proof in state.history
        if type(proof) in pc_kernel_attack_types()}
    cleaving={proof.wave_id:proof.trigger.actor_id for proof in state.history if type(proof) is PcCleavingStartProof}
    warped={proof.activation_id:proof.actor_id for proof in state.history if type(proof) in STAGGER_WAVE_ACTIVATION_TYPES}
    found=[]

    def add(index,actor,request,result):
        if (request.target_state.conditions.has(Condition.STAGGERED)
                or not result.state.conditions.has(Condition.STAGGERED)):return
        source=_paid(hoarfrost_producer_before(state,index),actor)
        if source is not None:
            effect=HoarfrostOwnedStagger(source,actor,request,result)
            if effect.triggered:found.append(PcHoarfrostStagger(index,effect))

    for index,proof in enumerate(state.history):
        if type(proof) is PcWildAttackProof:
            before=hoarfrost_producer_before(state,index)
            source=_paid(before,proof.actor_id)
            if source is not None:
                from towr.domain.pc_actor_models import pc_actor_injury
                price=WildAttackBodyPrice(proof,pc_actor_injury(before,proof.actor_id))
                found.append(PcHoarfrostStagger(index,HoarfrostWildStagger(source,price)))
        elif type(proof) in pc_kernel_attack_types():
            result=pc_kernel_resolution(proof)
            if result.stagger is None or result.stagger.outcome is not StaggerOutcome.CONDITION_ADDED:continue
            actor=proof.request.actor_id
            source=_paid(hoarfrost_producer_before(state,index),actor)
            if source is not None:
                effect=HoarfrostKernelStagger(source,actor,proof.request.kernel_request,result)
                if effect.triggered:found.append(PcHoarfrostStagger(index,effect))
        elif type(proof) is PcBlunderbussTargetProof:
            attack=attacks.get(proof.resolution_id)
            if attack is None:raise ValueError('Hoarfrost nearby target lost its actual physical Attack')
            add(index,attack.request.actor_id,proof.request,proof.result)
        elif type(proof) is PcBlunderbussNearbyProof:
            attack=attacks.get(proof.request.source.resolution_id)
            if attack is None:raise ValueError('Hoarfrost nearby batch lost its actual physical Attack')
            targets={row.target_id:row.impact for row in proof.request.targets}
            for row in proof.result.targets:add(index,attack.request.actor_id,targets[row.target_id],row.impact)
        elif type(proof) is PcCleavingTargetProof:
            if proof.wave_id not in cleaving:raise ValueError('Hoarfrost Cleaving impact lost its actual Wound owner')
            add(index,cleaving[proof.wave_id],proof.request,proof.result)
        elif type(proof) is PcWarpedFormTargetProof:
            if proof.activation_id not in warped:raise ValueError('Hoarfrost Warped Form impact lost its actual owner')
            add(index,warped[proof.activation_id],proof.request,proof.result)
    return tuple(found)

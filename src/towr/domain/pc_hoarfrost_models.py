"""Immediate Hoarfrost reactions to actual owned non-Wound Stagger sources.

C46 excludes automatic MISS attribution and includes an actual self-price.
Current fresh Stagger producers do not also inflict a Wound on that target.
A reaction is a real target Test, never another Attack or action.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_chill_prayer_models import HoarfrostReaction,HoarfrostKernelStagger,HoarfrostWildStagger
from towr.domain.faith_prayer_test_models import PrayerTestRequest,_same
from towr.domain.pc_hoarfrost_sources import PcHoarfrostStagger,pc_hoarfrost_staggers
from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate,validate_pc_prayer_test_fate
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def pending_pc_hoarfrost(state):
    if state.pending or state.pending_wound is not None:return None
    consumed={proof.trigger.id for proof in state.history if type(proof) is PcHoarfrostReactionProof}
    for trigger in pc_hoarfrost_staggers(state):
        if trigger.id in consumed:continue
        effect=trigger.effect
        if type(effect) is HoarfrostWildStagger:return trigger
        result=effect.result if type(effect) is HoarfrostKernelStagger else effect.impact_result
        # A hypothetical mixed producer needs its own explicit admission owner.
        if result.character_wound is not None or result.profile_wound is not None:continue
        return trigger
    return None


def validate_pc_hoarfrost_choices(state,proof):
    """Reject an unsupported hypothetical mixed producer; C46 is selected."""
    from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
    from towr.domain.faith_catalog import PrayerId
    active={row.activation.actor_id for row in pc_active_prayer_sources(state)
        if row.active and row.activation.prayer_id is PrayerId.HOARFROSTS_CHILL}
    if not active:return
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    if type(proof) in pc_kernel_attack_types() and proof.request.actor_id in active:
        result=pc_kernel_resolution(proof)
        old=proof.request.kernel_request.target_state.conditions
        if (result.stagger is not None and not old.has(Condition.STAGGERED)
                and result.target_state.conditions.has(Condition.STAGGERED)
                and (result.character_wound is not None or result.profile_wound is not None)):
            raise ValueError('Hoarfrost does not admit a mixed fresh Staggered and Wound producer')


def pc_hoarfrost_test_request(state,trigger=None):
    actual=pending_pc_hoarfrost(state)
    if actual is None:return None
    if trigger is not None and (type(trigger) is not PcHoarfrostStagger
            or trigger.source_index!=actual.source_index or not _same(trigger.effect,actual.effect)):
        raise ValueError('Hoarfrost reaction replaced the next actual inflictor, target or impact')
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    return PrayerTestRequest(actual.target_id,Skill.WILLPOWER,
        actor_willpower_test(state,actual.target_id,actual.id+':hoarfrost-willpower'))


@dataclass(frozen=True,slots=True)
class PcHoarfrostReactionProof:
    source:PcMeleeState
    trigger:PcHoarfrostStagger
    test_fate:PcPrayerTestFate
    result:HoarfrostReaction=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Hoarfrost reaction retains its exact preceding native combat frame')
        expected=pc_hoarfrost_test_request(self.source,self.trigger)
        if type(self.test_fate) is not PcPrayerTestFate:
            raise TypeError('Hoarfrost reaction retains its common complete actual Prayer Test/Fate receipt')
        if expected is None or not _same(expected,self.test_fate.base):
            raise ValueError('Hoarfrost reaction changed its actual immediate target Willpower preparation')
        object.__setattr__(self,'result',HoarfrostReaction(self.trigger.effect,self.test_fate.result))
        _test_fate(self.source,self)

    @property
    def id(self):return self.trigger.id+':hoarfrost-reaction'
    @property
    def actor_id(self):return self.trigger.target_id
    @property
    def request(self):return self.test_fate.base
    @property
    def fate_decline(self):return self.test_fate.decline
    @property
    def glorious(self):return self.test_fate.glorious
    @property
    def test_fates(self):return (self.test_fate,)


def _test_fate(before,proof):
    return validate_pc_prayer_test_fate(before,proof.test_fate)


def apply_pc_hoarfrost_reaction(before,proof,updates):
    if (type(proof) is not PcHoarfrostReactionProof
            or proof.source is not before and not _same(proof.source,before)):
        raise ValueError('Hoarfrost reaction replaced its exact preceding native frame')
    replace(proof)
    from towr.domain.pc_prayer_projection import consume_pc_prayer_test
    consume_pc_prayer_test(before,updates,proof.result.willpower)
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_prayer_rally_models import _put_conditions
    from towr.domain.faith_morr_hoarfrost_models import MorrHoarfrostCondition
    from towr.domain.faith_morr_death_models import append_morr_mortality
    view=MorrPhysicalView(before,updates)
    receipt=MorrHoarfrostCondition(proof.result,pc_actor_injury(view,proof.actor_id))
    _put_conditions(before,updates,proof.actor_id,receipt.state.conditions)
    updates['morr_protections']=tuple(append_morr_mortality(row,receipt)
        if row.target_id==proof.actor_id else row for row in updates['morr_protections'])
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
    resources=pc_prayer_test_resource_updates(before,proof.test_fate)
    if 'oaths' in resources:updates['oaths']=resources['oaths']
    if 'party' in resources:
        paid={row.actor_id:row.fate for row in resources['party']}
        current=MorrPhysicalView(before,updates)
        updates['party']=tuple(replace(row,fate=paid[row.actor_id]) for row in current.party)

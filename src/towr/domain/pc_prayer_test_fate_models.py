"""One actual prepared/effective Prayer Test and its PC resource choice.

The pure Prayer result continues to authenticate its effective request and
dice. This native receipt additionally retains the unmodified preparation,
so Glorious never becomes permission to replace a characteristic or Skill.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import PrayerTestRequest, PrayerTestResult, _same

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult, FateSessionState
    from towr.domain.pc_melee_result_models import PcFateDecline


def validate_pc_prayer_test_oath_scope(state,base: PrayerTestRequest) -> None:
    """Authenticate the actual current Oath mode before its first random die.

    This is the ordinary acquired Oath owner, including its finite use bank.
    A structural receipt has no current bank; the native physical owner must
    additionally validate it against the real post-payment view.
    """
    if type(base) is not PrayerTestRequest:
        raise TypeError('Prayer Oath admission retains its exact prepared actor Test')
    from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
    markers=tuple(row for row in base.test.quality_modifiers
        if row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID)
    if len(markers)>1:
        raise ValueError('one Prayer Test cannot borrow multiple Honour Bound sources')
    if state is None:return
    from towr.domain.pc_oath_models import (
        honour_quality_modifiers,prepare_pc_honour_test,filter_honour_test,
    )
    ordinary=replace(base.test,quality_modifiers=tuple(row for row in base.test.quality_modifiers
        if row.rule_id!=HONOUR_BOUND_GLORIOUS_RULE_ID))
    candidate=filter_honour_test(replace(ordinary,quality_modifiers=(
        *ordinary.quality_modifiers,*honour_quality_modifiers(state,base.actor_id))))
    current=prepare_pc_honour_test(state,base.actor_id,candidate)
    if not _same(base.test,current):
        raise ValueError('Prayer Oath Test changed its actual current prepared mode or resource prefix before RNG')


@dataclass(frozen=True, slots=True)
class PcPrayerTestFate:
    base: PrayerTestRequest
    result: PrayerTestResult
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    def __post_init__(self):
        from towr.domain.fate_models import FateGloriousSpendResult
        from towr.domain.pc_melee_result_models import PcFateDecline
        if type(self.base) is not PrayerTestRequest or not _same(self.base, replace(self.base)):
            raise TypeError('Prayer Fate retains its exact unmodified prepared Test')
        if type(self.result) is not PrayerTestResult or not _same(self.result, replace(self.result)):
            raise TypeError('Prayer Fate retains its exact actual effective Test and dice')
        validate_pc_prayer_test_oath_scope(None,self.base)
        validate_pc_prayer_test_oath_scope(None,self.result.source)
        if self.decline is not None and (type(self.decline) is not PcFateDecline
                or not _same(self.decline, replace(self.decline))):
            raise TypeError('Prayer Fate decline is an actual typed PC decision')
        if self.glorious is not None and (type(self.glorious) is not FateGloriousSpendResult
                or not _same(self.glorious, replace(self.glorious))):
            raise TypeError('Prayer Glorious retains its actual spend and initial dice')
        if (self.result.source.actor_id != self.base.actor_id
                or self.result.source.skill is not self.base.skill
                or self.result.source.test.id != self.base.test.id):
            raise ValueError('Prayer Fate cannot replace its actual actor, Skill or Test identity')


def pc_prayer_test_resource_updates(before, receipt: PcPrayerTestFate) -> dict:
    """Validate one actual Test and propose its current Fate/Oath banks.

    The before view includes the real action payment and all earlier Tests.
    No intermediate native frame or history entry is manufactured here.
    """
    if type(receipt) is not PcPrayerTestFate or not _same(receipt, replace(receipt)):
        raise TypeError('Prayer Fate needs its complete actual prepared/effective receipt')
    base=receipt.base
    validate_pc_prayer_test_oath_scope(before,base)
    changes={}
    if base.actor_id in before.source.pc_activation_order:
        from towr.domain.pc_fate_test_models import validate_pc_test_fate
        effective,fate=validate_pc_test_fate(before,base.actor_id,base.skill,
            base.test,receipt.result.test,receipt.decline,receipt.glorious)
        if fate!=before.participant(base.actor_id).fate:
            changes['party']=tuple(replace(row,fate=fate) if row.actor_id==base.actor_id else row
                for row in before.party)
    else:
        if receipt.decline is not None or receipt.glorious is not None:
            raise ValueError('an NPC Prayer Test cannot borrow a PC Fate decision or spend')
        if receipt.result.test.honour_bound is not None:
            raise ValueError('an NPC Prayer Test cannot borrow a PC Honour Bound Fate outcome')
        from towr.domain.talent_test_source import validate_completed_talent_test
        validate_completed_talent_test(base.test,receipt.result.test)
        effective=base.test
    if not _same(receipt.result.source,replace(base,test=effective)):
        raise ValueError('Prayer Fate changed its actual effective Test profile or modifiers')
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_oath_models import advance_oath_test_resources
    changes.update(advance_oath_test_resources(MorrPhysicalView(before,changes),base.actor_id,
        effective,receipt.result.test))
    return changes


def validate_pc_prayer_test_fate(before, receipt: PcPrayerTestFate) -> FateSessionState | None:
    """Return the canonical PC Fate bank; multi-Test owners retain all updates."""
    changes=pc_prayer_test_resource_updates(before,receipt)
    if receipt.base.actor_id not in before.source.pc_activation_order:return None
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    return MorrPhysicalView(before,changes).participant(receipt.base.actor_id).fate


def effective_pc_prayer_test(base: PrayerTestRequest, receipts: tuple[PcPrayerTestFate, ...]):
    """Resolve one already retained source; native admission validates its bank."""
    if type(receipts) is not tuple or any(type(row) is not PcPrayerTestFate for row in receipts):
        raise TypeError('Prayer Fate sources retain an exact immutable receipt tuple')
    matching = tuple(row for row in receipts if row.base.test.id == base.test.id)
    if len(matching) > 1:
        raise ValueError('one Prayer Test cannot consume more than one Fate decision')
    if not matching:
        return base
    if not _same(matching[0].base, base):
        raise ValueError('Prayer Fate replaced its actual frozen unmodified preparation')
    return matching[0].result.source


def pc_prayer_effect_tests(effect) -> tuple[PrayerTestResult, ...]:
    """Finite actual Tests, in their physical execution order; no source walk."""
    from towr.domain.pc_prayer_effect_models import PcTearsPrayerEffect
    from towr.domain.pc_prayer_rally_models import PcBeaconPrayerEffect
    from towr.domain.pc_ailment_prayer_models import PcBitterPrayerEffect
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect,pc_drowned_test_results
    from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect
    if type(effect) is PcTearsPrayerEffect:return (effect.healing.test,)
    if type(effect) in (PcBeaconPrayerEffect,PcBitterPrayerEffect):return (effect.result.test,)
    if type(effect) is PcDrownedPrayerEffect:return pc_drowned_test_results(effect.result)
    if type(effect) is PcWorldPrayerEffect:
        result=getattr(effect.effect,'willpower',None)
        return () if result is None else (result,)
    return ()


def pc_prayer_post_payment_view(action):
    """Actual paid body, clock and Fate; this read-only view is not admission."""
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_drowned_prayer_models import _put_injury
    before=action.source_request.source;actor=action.source_request.actor_id
    updates={'round_state':action.prayer.round_state}
    _put_injury(before,updates,actor,action.actor_injury)
    if actor in before.source.pc_activation_order:
        view=MorrPhysicalView(before,updates)
        updates['party']=tuple(replace(row,fate=action.actor_fate) if row.actor_id==actor else row for row in view.party)
    return MorrPhysicalView(before,updates)


def pc_prayer_effect_resource_updates(action,effect,receipts):
    """Actual PC/NPC Tests consume their resources in physical order."""
    if type(receipts) is not tuple or any(type(row) is not PcPrayerTestFate for row in receipts):
        raise TypeError('native Prayer Tests retain an immutable tuple of actual Fate choices')
    before=action.source_request.source
    tests=pc_prayer_effect_tests(effect)
    pc_tests=tuple(row for row in tests if row.source.actor_id in before.source.pc_activation_order)
    if len(receipts)!=len(pc_tests) or len({row.base.test.id for row in receipts})!=len(receipts):
        raise ValueError('each actual PC Prayer Test requires exactly one explicit Fate receipt')
    ordered=iter(receipts)
    current=pc_prayer_post_payment_view(action)
    updates=dict(current.changes)
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    for actual in tests:
        if actual.source.actor_id in before.source.pc_activation_order:
            receipt=next(ordered)
            if receipt is None or not _same(actual,receipt.result):
                raise ValueError('Prayer Fate receipt replaced an actual completed Test or its execution order')
        else:
            receipt=PcPrayerTestFate(actual.source,actual)
        current=MorrPhysicalView(before,updates)
        updates.update(pc_prayer_test_resource_updates(current,receipt))
    return updates


def validate_pc_prayer_effect_test_fates(action,effect,receipts):
    """Retain the existing PC Fate return shape; validate NPC Oath use too."""
    updates=pc_prayer_effect_resource_updates(action,effect,receipts)
    before=action.source_request.source
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    current=MorrPhysicalView(before,updates)
    actors=dict.fromkeys(row.source.actor_id for row in pc_prayer_effect_tests(effect)
        if row.source.actor_id in before.source.pc_activation_order)
    return tuple((actor,current.participant(actor).fate) for actor in actors)


def apply_pc_prayer_test_fates(before,proof,updates):
    proposed=pc_prayer_effect_resource_updates(proof.action,proof.effect,proof.test_fates)
    # Physical injury/clock changes already belong to this transition's owner.
    # Only the actual resources advance here; do not restore a pre-effect body.
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    current=MorrPhysicalView(before,updates)
    fate_by_actor={row.actor_id:row.fate for row in proposed.get('party',())}
    if fate_by_actor:
        updates['party']=tuple(replace(row,fate=fate_by_actor[row.actor_id])
            if row.actor_id in fate_by_actor else row for row in current.party)
    if 'oaths' in proposed:updates['oaths']=proposed['oaths']


def pc_prayer_fate_after_proof(actor,fate,proof):
    """History fold after the action's already validated Second Action spend."""
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    if type(proof) is not PcPrayerEffectProof:return fate
    for receipt in proof.test_fates:
        if receipt.base.actor_id!=actor:continue
        spend=receipt.glorious
        if spend is not None:
            if not _same(spend.previous_state,fate):
                raise ValueError('Prayer Test Fate must extend the actual preceding resource history')
            fate=spend.state
        grant=receipt.result.test.honour_bound
        if grant is not None:
            activation=grant.activation
            if activation.spend.id in {row.id for row in fate.spends}:continue
            if not _same(activation.source_request.fate_state,fate):
                raise ValueError('Prayer Honour Bound Fate must extend the actual preceding resource history')
            fate=activation.fate_state
    return fate

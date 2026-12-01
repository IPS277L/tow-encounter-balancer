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
    """Stop an unconnected Oath enhancement before its first random die.

    This is a finite native admission boundary, not a restriction on acquiring
    either Talent. Ordinary Tests by an Oath owner remain legal when neither
    an actual prepared Glorious marker nor the automatic paid mode applies.
    ``None`` checks only a saved, nonacting opposition's structural source.
    The common Oath use-bank consumer must be connected before these modes
    can become part of a Prayer/Portal multi-Test transition.
    """
    if type(base) is not PrayerTestRequest:
        raise TypeError('Prayer Oath admission retains its exact prepared actor Test')
    from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
    if any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers):
        raise ValueError('Honour Bound Prayer Tests require their connected Oath use-bank consumer before RNG')
    if state is not None and getattr(state,'oaths',()):
        from towr.domain.pc_oath_models import (pc_can_honour_unmitigated,honour_quality_modifiers,
            prepare_pc_honour_test,filter_honour_test)
        # A caller cannot retain a former paid-mode preparation after its
        # action depleted Fate and thereby hide the now applicable free mode.
        # Reuse the existing owner; do not make a second mode-selection rule.
        ordinary=replace(base.test,quality_modifiers=tuple(row for row in base.test.quality_modifiers
            if row.rule_id!=HONOUR_BOUND_GLORIOUS_RULE_ID))
        candidate=filter_honour_test(replace(ordinary,quality_modifiers=(
            *ordinary.quality_modifiers,*honour_quality_modifiers(state,base.actor_id))))
        current=prepare_pc_honour_test(state,base.actor_id,candidate)
        if any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in current.quality_modifiers):
            raise ValueError('Honour Bound Prayer Tests require their connected Oath use-bank consumer before RNG')
        if pc_can_honour_unmitigated(state,base.actor_id):
            from towr.domain.test_models import _expected_initial_roll_parameters
            prepared=_expected_initial_roll_parameters(base.test)
            delta=sum(row.amount for row in base.test.success_modifiers)
            # The existing automatic outcome owner only activates after
            # zero successes and only when its legal maximum is positive.
            # Keep Tests where that mode cannot apply, even for this owner.
            if prepared[6]<10 and delta<=0 and prepared[5]+delta>0:
                raise ValueError('Honour Bound Prayer Tests require their connected Oath use-bank consumer before RNG')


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
        if self.result.test.honour_bound is not None:
            raise ValueError('Honour Bound Prayer outcome requires its actual connected Oath use-bank consumer')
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


def validate_pc_prayer_test_fate(before, receipt: PcPrayerTestFate) -> FateSessionState | None:
    """Validate against the actual current bank; return only its canonical bank.

    ``before`` may be the native owner's read-only post-payment view. A later
    Test uses a view containing every earlier accepted spend, without creating
    an intermediate combat frame or restoring a payment's old Fate value.
    """
    if type(receipt) is not PcPrayerTestFate or not _same(receipt, replace(receipt)):
        raise TypeError('Prayer Fate needs its complete actual prepared/effective receipt')
    base = receipt.base
    validate_pc_prayer_test_oath_scope(before,base)
    if base.actor_id in before.source.pc_activation_order:
        from towr.domain.pc_fate_test_models import validate_pc_test_fate
        effective, fate = validate_pc_test_fate(before, base.actor_id, base.skill,
            base.test, receipt.result.test, receipt.decline, receipt.glorious)
    else:
        if receipt.decline is not None or receipt.glorious is not None:
            raise ValueError('an NPC Prayer Test cannot borrow a PC Fate decision or spend')
        from towr.domain.talent_test_source import validate_completed_talent_test
        validate_completed_talent_test(base.test, receipt.result.test)
        effective, fate = base.test, None
    if not _same(receipt.result.source, replace(base, test=effective)):
        raise ValueError('Prayer Fate changed its actual effective Test profile or modifiers')
    return fate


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


def validate_pc_prayer_effect_test_fates(action,effect,receipts):
    """Every actual PC Test owns one choice against its current paid bank."""
    if type(receipts) is not tuple or any(type(row) is not PcPrayerTestFate for row in receipts):
        raise TypeError('native Prayer Tests retain an immutable tuple of actual Fate choices')
    before=action.source_request.source
    tests=tuple(row for row in pc_prayer_effect_tests(effect) if row.source.actor_id in before.source.pc_activation_order)
    if len(receipts)!=len(tests) or len({row.base.test.id for row in receipts})!=len(receipts):
        raise ValueError('each actual PC Prayer Test requires exactly one explicit Fate receipt')
    current=pc_prayer_post_payment_view(action)
    updates=dict(current.changes);changed={}
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    for actual,receipt in zip(tests,receipts):
        if not _same(actual,receipt.result):
            raise ValueError('Prayer Fate receipt replaced an actual completed Test or its execution order')
        current=MorrPhysicalView(before,updates)
        fate=validate_pc_prayer_test_fate(current,receipt)
        if fate is not None:
            actor=receipt.base.actor_id;changed[actor]=fate
            updates['party']=tuple(replace(row,fate=fate) if row.actor_id==actor else row for row in current.party)
    return tuple(changed.items())


def apply_pc_prayer_test_fates(before,proof,updates):
    changes=dict(validate_pc_prayer_effect_test_fates(proof.action,proof.effect,proof.test_fates))
    if changes:
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        current=MorrPhysicalView(before,updates)
        updates['party']=tuple(replace(row,fate=changes[row.actor_id]) if row.actor_id in changes else row for row in current.party)


def pc_prayer_fate_after_proof(actor,fate,proof):
    """History fold after the action's already validated Second Action spend."""
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    if type(proof) is not PcPrayerEffectProof:return fate
    for receipt in proof.test_fates:
        spend=receipt.glorious
        if spend is None or receipt.base.actor_id!=actor:continue
        if not _same(spend.previous_state,fate):
            raise ValueError('Prayer Test Fate must extend the actual preceding resource history')
        fate=spend.state
    return fate

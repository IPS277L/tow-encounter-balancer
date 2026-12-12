"""Native Beacon: actual allies, paid action, ordered Test and body recovery."""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,_same
from towr.domain.faith_rally_prayer_models import (
    BeaconConditionTarget,BeaconPreparation,BeaconRallyResult,BeaconRallyHistory,
)
from towr.domain.injury_models import CharacterInjuryState


@dataclass(frozen=True,slots=True)
class PcBeaconPrayerEffect:
    result:BeaconRallyResult

    def __post_init__(self):
        if type(self.result) is not BeaconRallyResult or not _same(replace(self.result),self.result):
            raise TypeError('native Beacon retains its canonical complete paid recovery result')

    @property
    def source(self):return self.result.source.preparation.source


def _ongoing(state,actor,injury):
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_magic_models import external_magic_conditions
    # Only Broken and Staggered can be removed here. Inventory, nets and
    # armour supply other Conditions, which this literal effect preserves.
    wound=frozenset(condition for condition in injury.conditions.conditions
        if type(injury) is CharacterInjuryState and has_ongoing_condition(injury,condition))
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    return (wound|external_magic_conditions(state,actor)|pc_prayer_ongoing_conditions(state,actor))&injury.conditions.conditions


def _confirmed_dead(state,actor,injury):
    protection=next((row for row in state.morr_protections if row.target_id==actor),None)
    # A real ward can keep a normally lethal accepted source alive. Its
    # chronological current death value has priority over a raw old result.
    if protection is not None:return protection.dead
    if type(injury) is CharacterInjuryState:return injury.dead
    if not injury.defeated:return False
    from towr.domain.pc_npc_distraction_models import _confirmed_death_source
    return _confirmed_death_source(state.history,actor) is not None


def prepare_pc_beacon(before,action)->BeaconPreparation:
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    actor=paid.activation.actor_id
    owner=before.battlefield.spatial.placement_for(actor)
    roster={row.entity_id for row in paid.payment.round_state.participants}
    targets=[];excluded=[]
    for placement in before.battlefield.spatial.placements:
        target=placement.entity_id
        if target not in roster:continue
        injury=pc_actor_injury(before,target)
        if _confirmed_dead(before,target,injury):
            excluded.append(target)
            continue
        if (target in roster and placement.side_id==owner.side_id
                and battlefield_range(before.battlefield,actor,target) in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT)):
            targets.append(BeaconConditionTarget(target,injury.conditions,_ongoing(before,target,injury)))
    return BeaconPreparation(paid,tuple(targets),excluded_dead_actor_ids=tuple(excluded))


def _put_conditions(before,updates,actor,conditions):
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    view=MorrPhysicalView(before,updates)
    injury=pc_actor_injury(view,actor)
    after=replace(injury,conditions=conditions)
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_actor_models import pc_actor_character_body
        body=pc_actor_character_body(view,actor)
        put_morr_body(before,updates,actor,injury=after,terminal_body=body.terminal_body)
    else:updates.update(pc_actor_npc_update(view,actor,injury=after))


def pc_beacon_test_request(before,action,preparation)->PrayerTestRequest:
    """Prepare only after Broken recovery, with the actual non-Recover price.

    The temporary read-only physical view is not a battle frame or journal
    admission. The native effect validator authenticates its complete inputs.
    """
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.test_models import Skill
    if not _same(preparation,prepare_pc_beacon(before,action)):
        raise ValueError('Beacon Willpower changed its actual allied preparation')
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_post_payment_view
    updates=dict(pc_prayer_post_payment_view(action).changes)
    actor=action.source_request.actor_id
    _put_conditions(before,updates,actor,action.actor_injury.conditions)
    # The real action's body price, including next-Test effects, is retained.
    view=MorrPhysicalView(before,updates)
    if type(action.actor_injury) is CharacterInjuryState:
        from towr.domain.pc_morr_body_models import put_morr_body
        from towr.domain.pc_actor_models import pc_actor_character_body
        put_morr_body(before,updates,actor,injury=action.actor_injury,
            terminal_body=pc_actor_character_body(view,actor).terminal_body)
    for row,after in zip(preparation.targets,preparation.after_broken):
        conditions=pc_actor_injury(MorrPhysicalView(before,updates),row.actor_id).conditions
        if row.conditions.has(Condition.BROKEN) and not after.conditions.has(Condition.BROKEN):
            conditions=conditions.without_condition(Condition.BROKEN)
        _put_conditions(before,updates,row.actor_id,conditions)
    rally_view=MorrPhysicalView(before,updates)
    test=actor_willpower_test(rally_view,actor,action.source_request.id+':willpower')
    if any(row.conditions.has(Condition.STAGGERED) and Condition.STAGGERED not in row.ongoing_conditions
            for row in preparation.after_broken):
        test=longbeard_recovery_test(rally_view,actor,test)
    return PrayerTestRequest(actor,Skill.WILLPOWER,test)


def validate_pc_beacon_effect(before,action,effect,*,test_fates=())->None:
    if type(effect) is not PcBeaconPrayerEffect or not _same(replace(effect),effect):
        raise TypeError('native Beacon requires its actual typed effect result')
    expected=prepare_pc_beacon(before,action)
    if not _same(effect.result.source.preparation,expected):
        raise ValueError('native Beacon replaced its current actual allied Conditions or ongoing causes')
    test=pc_beacon_test_request(before,action,expected)
    from towr.domain.pc_prayer_test_fate_models import effective_pc_prayer_test
    test=effective_pc_prayer_test(test,test_fates)
    if not _same(effect.result.source.test,test):
        raise ValueError('native Beacon replaced its real post-Broken Willpower profile or modifiers')
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    earlier=tuple(proof.effect.result for proof in before.history
        if type(proof) is PcPrayerEffectProof and type(proof.effect) is PcBeaconPrayerEffect)
    BeaconRallyHistory((*earlier,effect.result))


def apply_pc_beacon_effect(before,proof,updates)->None:
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_prayer_conditions_models import MorrBeaconConditionChange,MorrBeaconPhase
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_prayer_projection import consume_pc_prayer_test
    result=proof.effect.result
    for phase in (MorrBeaconPhase.BEFORE_TEST,MorrBeaconPhase.AFTER_TEST):
        if phase is MorrBeaconPhase.AFTER_TEST:consume_pc_prayer_test(before,updates,result.test)
        for target in result.source.preparation.targets:
            view=MorrPhysicalView(before,updates)
            receipt=MorrBeaconConditionChange(result,target.actor_id,pc_actor_injury(view,target.actor_id),phase)
            protections=list(updates['morr_protections'])
            for index,ledger in enumerate(protections):
                if ledger.target_id==target.actor_id:
                    protections[index]=append_morr_mortality(ledger,receipt)
            updates['morr_protections']=tuple(protections)
            _put_conditions(before,updates,target.actor_id,receipt.state.conditions)

"""Finite native Prayer execution using the existing paid effect owners.

Choices and GM sources are frozen before dice. Temporary physical views keep
payment, Fate and Oath resources in execution order; they are never frames.
"""
from dataclasses import replace

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_prayer_intent_models import PcFaithPrayerChoice
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof, PcOngoingPrayerEffect
from towr.domain.pc_prayer_test_fate_models import (
    pc_prayer_post_payment_view, pc_prayer_test_resource_updates,
)
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test


_ONGOING = frozenset((PrayerId.HOARFROSTS_CHILL, PrayerId.STAGS_LEAP,
    PrayerId.HEED_NOT_THE_WITCH, PrayerId.WATERWALK, PrayerId.SHIELD_OF_MYRMIDIA))
_WEAPON = frozenset((PrayerId.WINTERS_BITE, PrayerId.HAMMER_OF_SIGMAR, PrayerId.SWORD_OF_JUSTICE))
_WORLD = frozenset((PrayerId.LORD_OF_THE_WILD, PrayerId.RHYAS_SHELTER,
    PrayerId.RHYAS_HARVEST, PrayerId.RHYAS_CHILDREN, PrayerId.WINDS_FAIR_AND_FOUL,
    PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF, PrayerId.SHACKLES_OF_TRUTH, PrayerId.EAGLES_EYES))


def _one(rows, predicate, label):
    matching = tuple(row for row in rows if predicate(row))
    if len(matching) != 1:
        raise ValueError(label+' requires one actual unambiguous declared source')
    return matching[0]


def _target(choice):
    if len(choice.target_ids) != 1:
        raise ValueError('this Prayer requires one frozen actual target')
    return choice.target_ids[0]


class _PrayerTests:
    def __init__(self, action, rng, decisions):
        self.before = action.source_request.source
        self.updates = dict(pc_prayer_post_payment_view(action).changes)
        self.rng, self.decisions = rng, decisions
        self.receipts = []

    @property
    def view(self):
        return MorrPhysicalView(self.before, self.updates)

    def roll(self, request):
        receipt = resolve_pc_prayer_test(self.view, request, self.rng, self.decisions)
        self.updates.update(pc_prayer_test_resource_updates(self.view, receipt))
        # A following physical Test/heal must see the actual next-Test price.
        from towr.domain.pc_prayer_projection import consume_pc_prayer_test
        self.updates.setdefault('morr_protections', self.before.morr_protections)
        consume_pc_prayer_test(self.before, self.updates, receipt.result)
        if request.actor_id in self.before.source.pc_activation_order:
            self.receipts.append(receipt)
        return receipt.result


def _world_source(before, choice):
    """Select only declared sources, before any optional/required Test."""
    from towr.domain.pc_prayer_world_models import _world
    from towr.domain.faith_world_prayer_models import WindsMode
    world = _world(before)
    actor, prayer, subject = choice.actor_id, choice.prayer_id, choice.subject_id
    target = _target(choice)
    if prayer is PrayerId.LORD_OF_THE_WILD:
        offer = _one(world.beast_orders, lambda row: row.beast_id == target
            and row.intended_order_id == subject and actor in row.accessible_actor_ids, 'beast order')
        from towr.domain.pc_beast_command_models import validate_pc_beast_offer
        validate_pc_beast_offer(before, offer)
        return offer
    if prayer is PrayerId.RHYAS_SHELTER:
        return _one(world.shelter_offers, lambda row: row.actor_id == actor
            and row.shelter_id == subject, 'natural shelter')
    if prayer is PrayerId.RHYAS_HARVEST:
        return _one(world.harvest_offers, lambda row: row.actor_id == actor
            and row.batch_id == subject, 'harvest batch')
    if prayer is PrayerId.RHYAS_CHILDREN:
        if world.living_census is None:
            raise ValueError('Rhya\u2019s Children requires its declared living census')
        return world.living_census
    if prayer is PrayerId.WINDS_FAIR_AND_FOUL:
        ship = _one(world.ships, lambda row: row.ship_id == target, 'ship')
        sight = None if choice.winds_mode is WindsMode.FAIR else _one(world.ship_sights,
            lambda row: row.ship_id == target and row.observer_id == actor and row.visible
                and (subject is None or row.id == subject), 'visible ship')
        return ship, sight
    if prayer is PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF:
        setting = _one(world.social_settings, lambda row: row.id == subject, 'social setting')
        from towr.domain.pc_battlefield_models import battlefield_range
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        owner = before.battlefield.spatial.placement_for(actor)
        for ally in choice.additional_ally_ids:
            if (ally == actor or before.battlefield.spatial.placement_for(ally).side_id != owner.side_id
                    or battlefield_range(before.battlefield, actor, ally)
                        not in (RangedWeaponRange.CLOSE, RangedWeaponRange.SHORT)):
                raise ValueError('appearance priority requires actual distinct allies within Short')
        if choice.additional_ally_ids and not choice.optional_test:
            raise ValueError('additional appearance allies require the chosen optional Test')
        return setting
    if prayer is PrayerId.SHACKLES_OF_TRUTH:
        return _one(world.gazes, lambda row: row.observer_id == actor and row.target_id == target
            and row.held and (subject is None or row.id == subject), 'maintained gaze')
    return _one(world.eagle_views, lambda row: row.owner_actor_id == actor
        and row.eagle_id == subject and row.within_mile_confirmed, 'spectral eagle')


def _world_effect(before, action, paid, choice, source, tests):
    from towr.domain.faith_world_prayer_models import (
        LordOfTheWildResult, RhyaShelterResult, RhyaHarvestResult, RhyaChildrenResult,
        WindsPrayerResult, RichManPrayerResult, ShacklesTruthResult, EaglesEyesResult,
        _sensed_living,
    )
    from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect, pc_world_prayer_test_request
    prayer = choice.prayer_id
    if prayer in (PrayerId.LORD_OF_THE_WILD, PrayerId.RHYAS_CHILDREN,
            PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF):
        rolling = prayer is PrayerId.LORD_OF_THE_WILD or choice.optional_test
        request = pc_world_prayer_test_request(before, action) if rolling else None
        if prayer is PrayerId.RHYAS_CHILDREN:
            # Validate precisely the census that even the largest legal result
            # can query, without drawing or fabricating a Test result.
            from towr.domain.test_models import _expected_initial_roll_parameters
            maximum = (max(0, _expected_initial_roll_parameters(request.test)[5]
                + sum(row.amount for row in request.test.success_modifiers)) if rolling else 0)
            _sensed_living(source, before.battlefield, choice.actor_id,
                maximum if choice.optional_test else 0)
        test = tests.roll(request) if rolling else None
        if prayer is PrayerId.LORD_OF_THE_WILD:
            from towr.domain.faith_beast_goal_models import beast_order_for_offer
            result = LordOfTheWildResult(paid, beast_order_for_offer(source, test), test)
        elif prayer is PrayerId.RHYAS_CHILDREN:
            result = RhyaChildrenResult(paid, source, test)
        else:
            allies = choice.additional_ally_ids[:test.test.effective_successes] if test is not None else ()
            result = RichManPrayerResult(paid, source, allies, test)
    elif prayer is PrayerId.RHYAS_SHELTER:
        result = RhyaShelterResult(paid, source)
    elif prayer is PrayerId.RHYAS_HARVEST:
        result = RhyaHarvestResult(paid, source)
    elif prayer is PrayerId.WINDS_FAIR_AND_FOUL:
        result = WindsPrayerResult(paid, source[0], choice.winds_mode, source[1])
    elif prayer is PrayerId.SHACKLES_OF_TRUTH:
        result = ShacklesTruthResult(paid, source)
    else:
        result = EaglesEyesResult(paid, source)
    return PcWorldPrayerEffect(result)


def _beacon_effect(before, action, choice, tests):
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import (
        prepare_pc_beacon, pc_beacon_test_request, _put_conditions, PcBeaconPrayerEffect,
    )
    from towr.domain.faith_rally_prayer_models import BeaconWillpowerSource, BeaconRallyResult
    preparation = prepare_pc_beacon(before, action)
    eligible = {row.actor_id for row in preparation.after_broken
        if row.conditions.has(Condition.STAGGERED) and Condition.STAGGERED not in row.ongoing_conditions}
    if not set(choice.additional_ally_ids) <= eligible:
        raise ValueError('Beacon priority requires actual removable allied Staggered')
    request = pc_beacon_test_request(before, action, preparation)
    for row, after in zip(preparation.targets, preparation.after_broken):
        conditions = pc_actor_injury(tests.view, row.actor_id).conditions
        if row.conditions.has(Condition.BROKEN) and not after.conditions.has(Condition.BROKEN):
            conditions = conditions.without_condition(Condition.BROKEN)
        _put_conditions(before, tests.updates, row.actor_id, conditions)
    result = tests.roll(request)
    source = BeaconWillpowerSource(preparation, result.source, preparation.owner_conditions_after_broken)
    return PcBeaconPrayerEffect(BeaconRallyResult(source, result,
        choice.additional_ally_ids[:result.test.effective_successes]))


def _drowned_effect(before, action, rng, decisions, tests):
    from towr.domain.pc_drowned_prayer_models import (
        prepare_pc_drowned, pc_drowned_impact_request, PcDrownedPrayerEffect,
    )
    from towr.domain.faith_prayer_condition_models import DrownedManPrayerResult
    from towr.rules.opposed_test import complete_opposed_test
    from towr.rules.stagger_impact_resolution import resolve_stagger_impact
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    prepared = prepare_pc_drowned(before, action)
    left = tests.roll(prepared.willpower)
    right = tests.roll(prepared.endurance)
    effective = replace(prepared, willpower=left.source, endurance=right.source,
        opposed=replace(prepared.opposed, initiator=left.source.test, opponent=right.source.test))
    result = DrownedManPrayerResult(effective, complete_opposed_test(effective.opposed, left.test, right.test))
    impact_request = pc_drowned_impact_request(before, action, result)
    impact = None if impact_request is None else resolve_stagger_impact(impact_request, rng,
        decisions=pc_martyr_decisions(before, decisions))
    return PcDrownedPrayerEffect(result, impact_request, impact)


def _tears_effect(before, action, paid, choice, tests):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_character_body
    from towr.domain.pc_prayer_effect_models import (
        _independent_conditions, pc_prayer_injury_id, pc_prayer_healing_history, PcTearsPrayerEffect,
    )
    from towr.domain.pc_prayer_healing_lifecycle_models import pc_prayer_current_period
    from towr.domain.faith_healing_prayer_models import (
        _heal, ShallyaTearsAttempt, ShallyaTearsOutcome,
    )
    from towr.domain.pc_prayer_action_models import _pc_prayer_test_request
    from towr.domain.faith_favour_models import FaithFavourTestPurpose
    from towr.domain.test_models import Skill
    from towr.domain.faith_terminal_wound_models import MorrTerminalPrayerRestoration
    target, sequence = _target(choice), choice.wound_sequence
    injury_id = pc_prayer_injury_id(before, target, sequence)
    independent = _independent_conditions(before, target)
    _heal(pc_actor_injury(tests.view, target), sequence, independent)
    pc_prayer_healing_history(before).validate_next_attempt(choice.actor_id,target,injury_id)
    body = pc_actor_character_body(before, target)
    terminal = tuple(row for row in body.terminal_body if getattr(row, 'wound_sequence', None) == sequence)
    restoration = None
    outcome = None
    if terminal:
        outcome = _one(before.source.battlefield.faith_context.terminal_restorations,
            lambda row: row.target_id == target and row.entry_id is terminal[0].facts.entry_id
                and row.id == choice.subject_id, 'terminal restoration')
    request = _pc_prayer_test_request(tests.view, choice.actor_id, action.id+':willpower', Skill.WILLPOWER,
        purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
    test = tests.roll(request)
    healing = ShallyaTearsAttempt(paid, target, injury_id, pc_prayer_current_period(before),
        pc_actor_injury(tests.view, target), sequence, test, independent)
    if outcome is not None and healing.outcome is ShallyaTearsOutcome.IMMEDIATE:
        restoration = MorrTerminalPrayerRestoration(terminal[0].facts, healing, outcome)
    return PcTearsPrayerEffect(healing, restoration)


def execute_pc_prayer_choice(state, choice: PcFaithPrayerChoice, rng, decisions):
    """Pay and resolve one frozen Prayer through its canonical finite owner."""
    if type(choice) is not PcFaithPrayerChoice or replace(choice) != choice:
        raise TypeError('Prayer execution requires its complete immutable choice')
    prayer = choice.prayer_id
    if prayer is PrayerId.STAY_MORRS_HAND:
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer, execute_pc_morr_prayer
        return execute_pc_morr_prayer(build_pc_morr_prayer(state, choice.actor_id, _target(choice)))
    world_source = _world_source(state, choice) if prayer in _WORLD else None
    action = execute_pc_prayer_action(build_pc_prayer_action(state, choice.actor_id, prayer, choice.target_ids,
        touch_hand=choice.touch_hand, ailment_ids=choice.ailment_ids, bitter_treatment_id=choice.bitter_treatment_id))
    paid = PaidPrayerEffectSource(action.prayer, action.prayer.observance, state.battlefield)
    tests = _PrayerTests(action, rng, decisions)
    if prayer in _ONGOING:
        effect = PcOngoingPrayerEffect(paid)
    elif prayer is PrayerId.TANGLEFOOT:
        world = state.source.battlefield.faith_context.world
        vegetation = _one(() if world is None else world.vegetation,
            lambda row: row.zone_id == _target(choice) and row.vegetation_present, 'vegetated Zone')
        effect = PcOngoingPrayerEffect(paid, vegetation)
    elif prayer in _WEAPON:
        from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
        effect = FaithWeaponPrayerSource(paid, paid.activation.weapon_use)
    elif prayer in _WORLD:
        effect = _world_effect(state, action, paid, choice, world_source, tests)
    elif prayer is PrayerId.HOWL_OF_THE_WOLF:
        from towr.domain.pc_summon_models import prepare_pc_summon
        effect = prepare_pc_summon(state, action)
    elif prayer is PrayerId.MARTYR:
        from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
        effect = prepare_pc_martyr(state, action)
    elif prayer is PrayerId.PORTALS_THRESHOLD:
        from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect
        effect = prepare_pc_portal_effect(state, action)
    elif prayer is PrayerId.BLAZING_SUN:
        from towr.domain.pc_prayer_condition_models import prepare_pc_blazing, PcBlazingPrayerEffect
        effect = PcBlazingPrayerEffect(prepare_pc_blazing(state, action))
    elif prayer is PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE:
        effect = _beacon_effect(state, action, choice, tests)
    elif prayer is PrayerId.DROWNED_MANS_FACE:
        effect = _drowned_effect(state, action, rng, decisions, tests)
    elif prayer is PrayerId.LAST_RITES:
        from towr.domain.pc_last_rites_models import execute_pc_last_rites_effect
        from towr.domain.pc_martyr_models import pc_martyr_decisions
        effect = execute_pc_last_rites_effect(state, action, rng, decisions=pc_martyr_decisions(state, decisions))
    elif prayer in (PrayerId.AN_INVITATION, PrayerId.TRUTH_WILL_OUT):
        from towr.domain.pc_object_prayer_models import (
            PcObjectPrayerEffect, pc_fastener_histories, pc_current_deceptions,
        )
        from towr.domain.faith_object_prayer_models import FaithFastenerOpening, FaithTruthFinding
        if prayer is PrayerId.AN_INVITATION:
            history = _one(pc_fastener_histories(state), lambda row: row.current.id == _target(choice), 'fastener')
            effect = PcObjectPrayerEffect(FaithFastenerOpening(paid, history.current))
        else:
            effect = PcObjectPrayerEffect(FaithTruthFinding(paid, pc_current_deceptions(state)))
    elif prayer is PrayerId.BITTER_CARTHASIS:
        from towr.domain.pc_ailment_prayer_models import (
            pc_bitter_test_request, pc_bitter_treatment, pc_ailment_state, PcBitterPrayerEffect,
        )
        from towr.domain.faith_ailment_prayer_models import BitterCarthasisResult
        from towr.domain.pc_prayer_healing_lifecycle_models import pc_prayer_current_period
        treatment = pc_bitter_treatment(state, choice.actor_id, _target(choice), choice.ailment_ids, choice.bitter_treatment_id)
        test = tests.roll(pc_bitter_test_request(state, action))
        effect = PcBitterPrayerEffect(BitterCarthasisResult(paid, treatment.gm_confirmation_id,
            pc_ailment_state(state, _target(choice)), pc_ailment_state(state, choice.actor_id), choice.ailment_ids,
            test, treatment.complication_for(test), period_id=pc_prayer_current_period(state)),
            state.source.battlefield.faith_context.gm_confirmation_id)
    elif prayer is PrayerId.SHALLYAS_TEARS:
        effect = _tears_effect(state, action, paid, choice, tests)
    else:
        raise ValueError('Prayer has no ordinary action execution owner')
    return PcPrayerEffectProof(action, effect, test_fates=tuple(tests.receipts))

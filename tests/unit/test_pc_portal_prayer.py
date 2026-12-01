"""Native Portal preparation binds real payment, geometry and frozen actor stats."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import FaithPortalScene,PortalBoundaryOffer
from towr.domain.faith_undead_prayer_models import PortalThresholdShape,PortalShapeKind
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect,validate_pc_portal_effect
from towr.domain.test_models import TestProfile


def preparation():
    base=description(PrayerId.PORTALS_THRESHOLD);member=base.party[0]
    base=replace(base,party=(replace(member,pc=replace(member.pc,reason=3,willpower=5)),))
    field=prepare_pc_melee_state(base).battlefield
    zone=field.spatial.placement_for('pc').zone_id
    shape=PortalThresholdShape('actual:circle','gm:shape',PortalShapeKind.CIRCLE,(zone,))
    context=base.battlefield.faith_context
    context=replace(context,portal_scene=FaithPortalScene(context.gm_confirmation_id,
        (PortalBoundaryOffer(shape,('pc',),()),)))
    before=prepare_pc_melee_state(replace(base,battlefield=replace(base.battlefield,faith_context=context)))
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.PORTALS_THRESHOLD,(shape.boundary_id,)))
    return before,action,prepare_pc_portal_effect(before,action)


class NativePortalPreparationTests(TestCase):
    def test_within_zone_positioning_cannot_claim_a_crossing_without_its_physical_side_intent(self):
        from tests.integration.test_pc_portal_prayer import scene
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.pc_portal_prayer_models import build_pc_portal_movement
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.rules.turn_resolution import start_combat_turn
        before=prepare_pc_melee_state(scene().source)
        before=commit(before,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(before,'pc')+':start',before.round_state,'pc')))
        zone=before.battlefield.spatial.placement_for('pc').zone_id
        intent=PcBattlefieldMoveProof('pc',pc_melee_action_id(before,'pc'),'minion1',before.round_state,
            before.battlefield,before.participant('pc').injury.conditions,pc_battlefield_actor_speed(before,'pc'),
            (),None,None,with_actor_placement(before.battlefield,'pc',zone))
        with self.assertRaisesRegex(ValueError,'explicit actual local path'):
            build_pc_portal_movement(before,intent)

    def test_voluntary_preparation_does_not_override_known_unconsciousness_or_broken(self):
        from tests.integration.test_pc_portal_prayer import scene
        from towr.domain.pc_portal_prayer_models import PcPortalLocalMoveIntent,_compile_movement_plan
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.condition_models import Condition
        from towr.domain.faith_undead_prayer_models import PortalSide
        before=scene();zone=before.battlefield.spatial.placement_for('pc').zone_id
        intent=PcPortalLocalMoveIntent('test:local','pc','actual:circle',zone,PortalSide.FIRST,PortalSide.SECOND)
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.rules.turn_resolution import start_combat_turn
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        source=before.source;context=source.battlefield.faith_context
        context=replace(context,consciousness=tuple(replace(fact,conscious=False)
            if fact.actor_id=='pc' else fact for fact in context.consciousness))
        asleep=prepare_pc_melee_state(replace(source,battlefield=replace(source.battlefield,faith_context=context)))
        asleep=commit(asleep,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(asleep,'pc')+':start',asleep.round_state,'pc')))
        with self.assertRaisesRegex(ValueError,'unconsciousness'):
            _compile_movement_plan(asleep,intent)
        body=before.participant('pc')
        broken=replace(body,injury=replace(body.injury,conditions=body.injury.conditions.with_condition(Condition.BROKEN)))
        with self.assertRaisesRegex(ValueError,'mandatory movement phase'):
            _compile_movement_plan(MorrPhysicalView(before,{'party':(broken,)}),intent)
        # A proposed view checks this adapter's source boundary; it is not
        # admitted as a replacement native body or an actual GM observation.

    def test_incidental_movement_price_preserves_actual_fixed_wound_health_and_resources(self):
        from tests.integration.test_pc_portal_prayer import scene
        from tests.unit.test_faith_morr_death import fixed_wound
        from towr.domain.pc_portal_prayer_models import _portal_movement_body_price
        from towr.domain.condition_models import Condition
        before=scene();body=before.participant('pc')
        wound=fixed_wound(14,body.injury,target_id='pc',daily_wounds=body.daily_wounds)
        # A proposed body from one complete real K1 lifecycle is preparation,
        # not a forged native frame or a claim that movement inflicted it.
        injured=replace(body,injury=wound.state,daily_wounds=wound.daily_wounds)
        changes={'party':(injured,),'morr_protections':before.morr_protections}
        _portal_movement_body_price(before,changes,'pc','actual:movement-price')
        after=changes['party'][0]
        self.assertTrue(after.injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(after.injury.wounds,injured.injury.wounds)
        self.assertEqual(after.daily_wounds,injured.daily_wounds)
        self.assertEqual(after.fate,body.fate)
        self.assertEqual(after.weapon_inventory,body.weapon_inventory)

    def test_native_movement_rejects_mutated_typed_update_cache_and_unknown_undeath(self):
        from copy import deepcopy
        from tests.integration.test_pc_portal_prayer import scene,local
        from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
        before=scene();proof=local(before)
        forged=deepcopy(proof.result)
        body=forged.updates['party'][0]
        # False compares equal to numeric zero in Python. Its type is not an
        # admitted Fate rating or an excuse to trust a mutable derived cache.
        object.__setattr__(body.fate,'rating',False)
        with self.assertRaises((TypeError,ValueError)):
            PcPortalMovementProof(proof.request,forged)
        source=before.source;context=source.battlefield.faith_context
        portal=replace(context.portal_scene,undead_minds=())
        original=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,portal_scene=portal)))
        initial=prepare_pc_melee_state(original)
        action=execute_pc_prayer_action(build_pc_prayer_action(initial,'pc',PrayerId.PORTALS_THRESHOLD,('actual:circle',)))
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_melee_result_models import PcMeleeStep
        unknown=PcMeleeStep(initial,PcPrayerEffectProof(action,prepare_pc_portal_effect(initial,action))).state
        with self.assertRaisesRegex(ValueError,'non-undead status'):
            local(unknown)

    def test_actual_paid_invocation_freezes_real_willpower_without_a_fake_test_roll(self):
        before,action,effect=preparation()
        validate_pc_portal_effect(before,action,effect)
        self.assertEqual(effect.threshold.activation_willpower.test.profile,TestProfile(3,5))
        self.assertEqual(effect.source.payment,action.prayer)
        self.assertEqual(effect.source.activation_battlefield,before.battlefield)
        self.assertEqual(before.history,())
        self.assertTrue(action.prayer.slot.executed)
        self.assertFalse(hasattr(effect,'test_result'))
        self.assertEqual(action.actor_fate,before.participant('pc').fate)

    def test_foreign_geometry_and_frozen_stats_are_not_repaired_or_admitted(self):
        before,action,effect=preparation()
        frozen=effect.threshold.activation_willpower
        false=replace(effect,threshold=replace(effect.threshold,activation_willpower=
            replace(frozen,test=replace(frozen.test,profile=TestProfile(6,6)))))
        with self.assertRaises(ValueError):validate_pc_portal_effect(before,action,false)
        with self.assertRaises(ValueError):validate_pc_portal_effect(replace(before),action,effect)
        with self.assertRaises((TypeError,ValueError)):
            replace(effect,threshold=replace(effect.threshold,
                shape=replace(effect.threshold.shape,boundary_id='unoffered')))

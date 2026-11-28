"""C34A/C: real current range and actual Wound restrictions, no guessed aura."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_prayer_instances import shield_instance
from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_models import faith_access
from towr.domain.faith_prayer_models import PrayerInstance,prayer_bonus,stags_leap_speed
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,WoundRecord,WoundEntryId,WoundEffectRequest,
)
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection
from towr.domain.talent_models import DeityId
from towr.rules.wound_effect_resolution import resolve_wound_effect


def battlefield():
    graph=ZoneGraph(('near','middle','far'),(ZoneConnection('near','middle'),ZoneConnection('middle','far')))
    placements=tuple(SpatialEntityPlacement(actor,side,zone) for actor,side,zone in (
        ('priest','allies','near'),('ally','allies','near'),('new-ally','allies','middle'),
        ('enemy','enemies','near'),('enemy-priest','enemies','near')))
    return PcBattlefieldState(SpatialBattleState(graph,placements),())


def leap():
    return PrayerInstance('prayer:leap','priest','battle',PrayerId.STAGS_LEAP,('priest',),1,'turn:leap',
        source=faith_access(faith_talents(2,deity=DeityId.TAAL)),activation_action_id='action:leap')


def shield_bonus(rows,actor,state):
    return prayer_bonus(rows,actor,PrayerId.SHIELD_OF_MYRMIDIA,battlefield=state,battle_id='battle')


class FaithPrayerSpatialTests(TestCase):
    def test_ally_leaves_and_returns_and_new_ally_enters_without_rewriting_activation(self):
        source=shield_instance()
        bank=(source,)
        state=battlefield()
        self.assertEqual(shield_bonus(bank,'ally',state),1)
        self.assertEqual(shield_bonus(bank,'new-ally',state),0)
        outside=with_actor_placement(state,'ally','middle')
        self.assertEqual(shield_bonus(bank,'ally',outside),0)
        returned=with_actor_placement(outside,'ally','near')
        self.assertEqual(shield_bonus(bank,'ally',returned),1)
        entered=with_actor_placement(returned,'new-ally','near')
        self.assertEqual(shield_bonus(bank,'new-ally',entered),1)
        self.assertEqual(source.target_ids,('priest',))
        self.assertEqual(bank,(source,))
        self.assertEqual(shield_bonus(bank,'enemy',entered),0)

    def test_aura_moves_with_owner_and_respects_current_sides_and_max_bonus(self):
        source=shield_instance()
        other=shield_instance(actor='enemy-priest',invocation='other')
        state=battlefield()
        self.assertEqual(shield_bonus((source,other),'enemy',state),1)
        self.assertEqual(shield_bonus((source,other),'ally',state),1)
        repeated=replace(source,instance_id='prayer:again',activation_action_id='action:again')
        self.assertEqual(shield_bonus((source,repeated),'ally',state),1)
        moved=with_actor_placement(state,'priest','middle')
        self.assertEqual(shield_bonus((source,),'ally',moved),0)
        self.assertEqual(shield_bonus((source,),'new-ally',moved),1)
        self.assertEqual(shield_bonus((source,),'priest',moved),1)
        self.assertEqual(shield_bonus((),'new-ally',moved),0)

    def test_explicit_close_across_zone_boundary_is_included_in_short_aura(self):
        state=with_actor_placement(battlefield(),'new-ally','middle',close_to_ids=('priest',))
        self.assertEqual(shield_bonus((shield_instance(),),'new-ally',state),1)
        separated=with_actor_placement(state,'new-ally','middle')
        self.assertEqual(shield_bonus((shield_instance(),),'new-ally',separated),0)

    def test_missing_or_foreign_or_noncanonical_spatial_sources_are_not_replaced_by_defaults(self):
        source=shield_instance()
        with self.assertRaises(TypeError):
            prayer_bonus((source,),'ally',PrayerId.SHIELD_OF_MYRMIDIA,battle_id='battle')
        with self.assertRaises(ValueError):
            shield_bonus((shield_instance(battle='other-battle'),),'ally',battlefield())
        with self.assertRaises(ValueError):
            shield_bonus((replace(source,activation_round=2),),'ally',battlefield())
        with self.assertRaises(ValueError):
            shield_bonus((source,replace(source,instance_id='future',activation_action_id='future:action',
                activation_round=2)),'ally',battlefield())
        with self.assertRaises(ValueError):
            shield_bonus((source,shield_instance(actor='absent',invocation='absent')),'ally',battlefield())
        forged=deepcopy(battlefield())
        object.__setattr__(forged.spatial,'placements',list(forged.spatial.placements))
        with self.assertRaises(TypeError):shield_bonus((source,),'ally',forged)

    def test_stags_leap_fast_is_limited_by_the_real_permanent_leg_wound(self):
        from towr.domain.injury_models import WoundRestriction
        wound=WoundRecord(1,WoundEntryId.SEVERED_LEG,21,(10,10,1))
        body=CharacterInjuryState((wound,))
        body=resolve_wound_effect(WoundEffectRequest('actual:effect',1,WoundEntryId.SEVERED_LEG,
            'RULE-HEALTH-007'),body).state
        self.assertTrue(any(getattr(effect,'restriction',None) is WoundRestriction.SPEED_IS_SLOW
            for effect in body.active_wound_effects))
        prayer=leap()
        self.assertIs(stags_leap_speed((prayer,),'battle','priest',MovementSpeed.NORMAL,
            CharacterInjuryState()),MovementSpeed.FAST)
        self.assertIs(stags_leap_speed((prayer,),'battle','priest',MovementSpeed.NORMAL,body),MovementSpeed.SLOW)
        self.assertIs(stags_leap_speed((),'battle','priest',MovementSpeed.NORMAL,body),MovementSpeed.SLOW)
        self.assertEqual(body.wounds[0].entry_id,WoundEntryId.SEVERED_LEG)
        self.assertIs(stags_leap_speed((prayer,),'battle','another',MovementSpeed.NORMAL,
            CharacterInjuryState()),MovementSpeed.NORMAL)
        self.assertIs(stags_leap_speed((prayer,),'battle','priest',MovementSpeed.NORMAL,
            ProfileInjuryState(0,1)),MovementSpeed.FAST)
        with self.assertRaises(ValueError):stags_leap_speed((prayer,),'other','priest',MovementSpeed.NORMAL,body)
        with self.assertRaises(TypeError):stags_leap_speed((prayer,),'battle','priest','fast',body)

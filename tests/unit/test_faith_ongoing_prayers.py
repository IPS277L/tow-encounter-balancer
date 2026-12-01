"""Paid/current Faith sources and literal ongoing effects, not native admission."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.unit.test_faith_prayer_catalog_actions import prepared_prayer
from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_observance_models import FaithObservanceLedger,FaithObservanceEvent,FaithObservanceKind,observe_faith_event,spend_faith_miracle
from towr.domain.faith_ongoing_prayer_models import (VegetatedPrayerZone,tanglefoot_difficult,
    waterwalk_allows_water_traversal,heed_not_the_witch_traits,paid_shield_bonus,paid_stags_leap_speed)
from towr.domain.faith_prayer_action_models import execute_faith_prayer
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.injury_models import CharacterInjuryState,WoundRecord,WoundEntryId,WoundEffectRequest
from towr.domain.magic_models import CastingTestRequest,WizardMagicState
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection
from towr.domain.talent_models import DeityId
from towr.domain.test_models import TestRequest,TestProfile,QualityModifier,TestQuality
from towr.rules.wound_effect_resolution import resolve_wound_effect


def battlefield(*,round_number=1):
    graph=ZoneGraph(('a','b','c','d'),tuple(ZoneConnection(first,second) for first,second in (('a','b'),('b','c'),('c','d'))))
    placements=tuple(SpatialEntityPlacement(actor,side,zone) for actor,side,zone in (
        ('pc','players','a'),('ally','players','a'),('npc','enemies','c'),('other','enemies','a')))
    return PcBattlefieldState(SpatialBattleState(graph,placements,round_number=round_number),())


def source(prayer,*,actor='pc',targets=None,field=None):
    request=prepared_prayer(prayer,actor=actor)
    if targets is None:
        targets=('c',) if prayer is PrayerId.TANGLEFOOT else (actor,)
    request=replace(request,activation=replace(request.activation,target_ids=targets,
        instance_id='instance:'+actor+':'+prayer.value))
    payment=execute_faith_prayer(request)
    return PaidPrayerEffectSource(payment,payment.observance,battlefield() if field is None else field)


def breached(value):
    ledger=observe_faith_event(value.observance,FaithObservanceEvent('breach',value.activation.actor_id,
        'battle',FaithObservanceKind.BREACH,'actual:breach'))
    return replace(value,observance=ledger)


def casting(*,caster='other',quality=()):
    return CastingTestRequest('casting',caster,'elementalism',
        TestRequest('actual:test',TestProfile(3,5),quality_modifiers=quality),WizardMagicState())


class PaidPrayerEffectSourceTests(TestCase):
    def test_actual_payment_current_prefix_and_pickle_are_preserved(self):
        value=source(PrayerId.WATERWALK)
        self.assertEqual(value.activation,value.payment.prayers[-1])
        self.assertTrue(value.active)
        self.assertEqual(pickle.loads(pickle.dumps(value)),value)
        spent=spend_faith_miracle(value.observance,use_id='miracle',action_id='later',scope_id='offer',gm_scope_confirmed=True)
        continued=replace(value,observance=spent)
        self.assertTrue(continued.active)
        self.assertEqual(continued.observance.miracles.access.miracles_spent,1)
        self.assertFalse(breached(continued).active)

    def test_foreign_current_owner_battle_source_and_rewritten_prefix_are_rejected(self):
        value=source(PrayerId.WATERWALK)
        other=source(PrayerId.WATERWALK,actor='npc')
        with self.assertRaises(ValueError):replace(value,observance=other.observance)
        with self.assertRaises(ValueError):replace(value,observance=replace(value.observance,
            source=replace(value.observance.source,battle_id='foreign')))
        paid_ledger=spend_faith_miracle(value.observance,use_id='paid:prior',action_id='prior',scope_id='offer',gm_scope_confirmed=True)
        request=replace(value.payment.source_request,observance=paid_ledger,
            activation=replace(value.activation,source=paid_ledger.miracles.access))
        paid=execute_faith_prayer(request)
        after=PaidPrayerEffectSource(paid,paid.observance,value.activation_battlefield)
        with self.assertRaises(ValueError):replace(after,observance=value.observance)
        alternative=spend_faith_miracle(value.observance,use_id='rewritten',action_id='different',scope_id='offer',gm_scope_confirmed=True)
        with self.assertRaises(ValueError):replace(after,observance=alternative)

    def test_current_sources_reject_forged_paid_cache_or_activation_positions(self):
        value=source(PrayerId.WATERWALK)
        forged=deepcopy(value)
        object.__setattr__(forged.payment,'prayers',())
        with self.assertRaises(ValueError):replace(forged)
        with self.assertRaises(ValueError):replace(value,activation_battlefield=battlefield(round_number=2))
        missing=replace(value.activation_battlefield.spatial,placements=tuple(row for row in value.activation_battlefield.spatial.placements if row.entity_id!='pc'))
        with self.assertRaises((ValueError,KeyError)):replace(value,activation_battlefield=PcBattlefieldState(missing,()))
        forged=deepcopy(value)
        object.__setattr__(forged.observance,'benefits_active',False)
        with self.assertRaises(ValueError):_ = forged.active

    def test_activation_and_current_positions_reject_nested_mutability_and_untyped_graph_rows(self):
        value=source(PrayerId.WATERWALK)
        for mutation in ('placements','graph','row'):
            with self.subTest(mutation=mutation):
                field=deepcopy(value.activation_battlefield)
                if mutation=='placements':object.__setattr__(field.spatial,'placements',list(field.spatial.placements))
                elif mutation=='graph':object.__setattr__(field.spatial,'graph','forged')
                else:object.__setattr__(field.spatial,'placements',('forged',))
                with self.assertRaises(TypeError):replace(value,activation_battlefield=field)
                with self.assertRaises(TypeError):waterwalk_allows_water_traversal((value,),'pc',
                    battle_id='battle',battlefield=field)


class OngoingPrayerEffectTests(TestCase):
    def test_tanglefoot_uses_selected_vegetated_zone_and_actual_activation_long(self):
        value=source(PrayerId.TANGLEFOOT)
        facts=(VegetatedPrayerZone('gm:vegetation','c',True),)
        def difficult(actor,zone,**kw):
            return tanglefoot_difficult((value,),facts,actor,zone,battle_id='battle',battlefield=battlefield(),
                current_observances=(),**kw)
        self.assertTrue(difficult('npc','c'))
        self.assertTrue(difficult('ally','c'))
        self.assertFalse(difficult('npc','b'))
        self.assertFalse(difficult('pc','c'))
        moved=replace(value,activation_battlefield=with_actor_placement(battlefield(),'pc','d'))
        self.assertTrue(tanglefoot_difficult((moved,),facts,'npc','c',battle_id='battle',
            battlefield=battlefield(),current_observances=()))
        outside=source(PrayerId.TANGLEFOOT,targets=('d',))
        with self.assertRaises(ValueError):tanglefoot_difficult((outside,),(VegetatedPrayerZone('gm','d',True),),
            'npc','d',battle_id='battle',battlefield=battlefield(),current_observances=())

    def test_tanglefoot_requires_real_vegetation_and_preserves_taal_observance_exception(self):
        value=source(PrayerId.TANGLEFOOT)
        facts=(VegetatedPrayerZone('gm:vegetation','c',True),)
        def check(rows=(),vegetation=facts,source_value=value):
            return tanglefoot_difficult((source_value,),vegetation,'ally','c',battle_id='battle',
                battlefield=battlefield(),current_observances=rows)
        for vegetation in ((),(VegetatedPrayerZone('gm','c',False),),(VegetatedPrayerZone('gm','b',True),)):
            with self.assertRaises(ValueError):check(vegetation=vegetation)
        template=value.observance.source
        ally=FaithObservanceLedger(replace(template,actor_id='ally',talents=faith_talents(1,deity=DeityId.TAAL)))
        self.assertFalse(check((ally,)))
        suspended=observe_faith_event(ally,FaithObservanceEvent('breach','ally','battle',FaithObservanceKind.BREACH,'actual:breach'))
        self.assertTrue(check((suspended,)))
        other=FaithObservanceLedger(replace(template,actor_id='ally',talents=faith_talents(1,deity=DeityId.ULRIC)))
        self.assertTrue(check((other,)))
        self.assertFalse(check(source_value=breached(value)))
        with self.assertRaises(TypeError):VegetatedPrayerZone('gm','c',1)
        with self.assertRaises(ValueError):check(vegetation=facts*2)

    def test_two_taal_priests_keep_their_source_proven_favour_without_duplicate_external_facts(self):
        first=source(PrayerId.TANGLEFOOT)
        second=source(PrayerId.TANGLEFOOT,actor='npc')
        facts=(VegetatedPrayerZone('gm:vegetation','c',True),)
        def difficult(actor,extra=()):return tanglefoot_difficult((first,second),facts,actor,'c',
            battle_id='battle',battlefield=battlefield(),current_observances=extra)
        self.assertFalse(difficult('pc'))
        self.assertFalse(difficult('npc'))
        self.assertTrue(difficult('ally'))
        self.assertFalse(difficult('pc',(first.observance,)))
        with self.assertRaises(ValueError):difficult('pc',(first.observance,first.observance))
        with self.assertRaises(ValueError):difficult('pc',(breached(first).observance,))

    def test_waterwalk_only_permits_actual_owner_water_traversal_without_granting_movement(self):
        value=source(PrayerId.WATERWALK)
        def allowed(rows,actor='pc',**kw):return waterwalk_allows_water_traversal(rows,actor,battle_id='battle',
            battlefield=battlefield(),**kw)
        self.assertTrue(allowed((value,)))
        self.assertFalse(allowed((value,),'ally'))
        self.assertFalse(allowed((breached(value),)))
        self.assertEqual(value.payment.round_state.active_turn.action_slots[-1],value.payment.slot)
        self.assertFalse(hasattr(value,'fly'))
        wrong=source(PrayerId.WATERWALK,targets=('ally',))
        with self.assertRaises(ValueError):allowed((wrong,))
        # No generic duration is guessed, even at a later actual round.
        self.assertTrue(waterwalk_allows_water_traversal((value,),'pc',battle_id='battle',battlefield=battlefield(round_number=3)))

    def test_ward_uses_current_ally_range_including_close_across_zone_edges(self):
        value=source(PrayerId.HEED_NOT_THE_WITCH)
        def traits(targets,field=None,rows=(value,),cast=None):return heed_not_the_witch_traits(rows,
            casting() if cast is None else cast,targets,battle_id='battle',battlefield=battlefield() if field is None else field)
        self.assertEqual(traits(('pc',))[0].quality,TestQuality.GRIM)
        self.assertEqual(traits(('ally',))[0].quality,TestQuality.GRIM)
        self.assertEqual(traits(('other',)),())
        medium=with_actor_placement(battlefield(),'ally','b')
        self.assertEqual(traits(('ally',),medium),())
        close=with_actor_placement(battlefield(),'ally','b',close_to_ids=('pc',))
        self.assertEqual(traits(('ally',),close)[0].quality,TestQuality.GRIM)
        self.assertEqual(traits(('ally',),rows=(breached(value),)),())
        # There is no hostile-spell filter: beneficial allied Casting is Grim too.
        self.assertEqual(traits(('ally',),cast=casting(caster='pc'))[0].quality,TestQuality.GRIM)

    def test_ward_preserves_actual_casting_quality_and_does_not_suppress_grim_for_drained(self):
        value=source(PrayerId.HEED_NOT_THE_WITCH)
        original=casting(quality=(QualityModifier('actual:drained-grim',TestQuality.GRIM),))
        traits=heed_not_the_witch_traits((value,),original,('ally',),battle_id='battle',battlefield=battlefield())
        self.assertEqual(len(traits),1)
        self.assertEqual(traits[0].quality,TestQuality.GRIM)
        self.assertEqual(original.test.quality_modifiers,(QualityModifier('actual:drained-grim',TestQuality.GRIM),))
        with self.assertRaises(TypeError):heed_not_the_witch_traits((value,),original.test,('ally',),battle_id='battle',battlefield=battlefield())
        for targets in ([],(),('ally',None)):
            with self.assertRaises(TypeError):heed_not_the_witch_traits((value,),original,targets,battle_id='battle',battlefield=battlefield())
        with self.assertRaises(ValueError):heed_not_the_witch_traits((value,),original,('ally','ally'),battle_id='battle',battlefield=battlefield())

    def test_shield_and_leap_reuse_actual_current_helpers_and_preserve_wound_slow(self):
        shield=source(PrayerId.SHIELD_OF_MYRMIDIA)
        self.assertEqual(paid_shield_bonus((shield,),'ally',battle_id='battle',battlefield=battlefield()),1)
        self.assertEqual(paid_shield_bonus((breached(shield),),'ally',battle_id='battle',battlefield=battlefield()),0)
        far=with_actor_placement(battlefield(),'ally','b')
        self.assertEqual(paid_shield_bonus((shield,),'ally',battle_id='battle',battlefield=far),0)
        leap=source(PrayerId.STAGS_LEAP)
        healthy=CharacterInjuryState()
        self.assertIs(paid_stags_leap_speed((leap,),'pc',MovementSpeed.NORMAL,healthy,
            battle_id='battle',battlefield=battlefield()),MovementSpeed.FAST)
        body=CharacterInjuryState((WoundRecord(1,WoundEntryId.SEVERED_LEG,21,(10,10,1)),))
        body=resolve_wound_effect(WoundEffectRequest('wound',1,WoundEntryId.SEVERED_LEG,'RULE-HEALTH-007'),body).state
        self.assertIs(paid_stags_leap_speed((leap,),'pc',MovementSpeed.NORMAL,body,
            battle_id='battle',battlefield=battlefield()),MovementSpeed.SLOW)
        self.assertIs(paid_stags_leap_speed((breached(leap),),'pc',MovementSpeed.NORMAL,healthy,
            battle_id='battle',battlefield=battlefield()),MovementSpeed.NORMAL)

    def test_even_an_empty_shield_bank_requires_an_actual_current_target(self):
        self.assertEqual(paid_shield_bonus((),'ally',battle_id='battle',battlefield=battlefield()),0)
        with self.assertRaises((ValueError,KeyError)):
            paid_shield_bonus((),'absent',battle_id='battle',battlefield=battlefield())
        with self.assertRaises(TypeError):paid_shield_bonus((),None,battle_id='battle',battlefield=battlefield())

    def test_query_banks_reject_duplicates_future_rounds_foreign_battles_and_current_history_aliases(self):
        value=source(PrayerId.WATERWALK)
        for rows in ((value,value),[value]):
            with self.assertRaises((TypeError,ValueError)):waterwalk_allows_water_traversal(rows,'pc',battle_id='battle',battlefield=battlefield())
        with self.assertRaises(ValueError):waterwalk_allows_water_traversal((value,),'pc',battle_id='foreign',battlefield=battlefield())
        changed=PcBattlefieldState(SpatialBattleState(ZoneGraph(('a',)),(SpatialEntityPlacement('pc','players','a'),)),())
        with self.assertRaises(ValueError):waterwalk_allows_water_traversal((value,),'pc',battle_id='battle',battlefield=changed)

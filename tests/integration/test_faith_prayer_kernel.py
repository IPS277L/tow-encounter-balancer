"""Paid K1 Prayer action→real effect component; whole Faith admission stays shut."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_faith_prayer_spatial import battlefield
from tests.unit.test_faith_prayer_instances import axe_instance
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_models import PrayerInstance,prayer_bonus,stags_leap_speed
from towr.domain.faith_prayer_action_models import (
    FaithPrayerActionRequest,faith_prayer_declaration,execute_faith_prayer,
)
from towr.domain.faith_martyr_models import MartyrTransferRequest,MartyrProfileRecipient,route_martyr_wound
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,CharacterWoundType,
    ProfileWoundRequest,ProfileInjuryState,ProfileNpcType,
)
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts,DeityId
from towr.domain.turn_models import (
    CombatSide,CombatRoundState,CombatTurnParticipant,CombatTurnStartRequest,CombatActionSlotRequest,
    ActionSlotGrant,
)
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def execute(prayer,*,side=CombatSide.PLAYERS_AND_ALLIES):
    deity={PrayerId.WINTERS_BITE:DeityId.ULRIC,PrayerId.SHIELD_OF_MYRMIDIA:DeityId.MYRMIDIA,
        PrayerId.STAGS_LEAP:DeityId.TAAL,PrayerId.MARTYR:DeityId.SHALLYA}[prayer]
    source=FaithFavourSource('priest','battle',faith_talents(2,deity=deity),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:faith',True,0))
    ledger=FaithObservanceLedger(source)
    opposite=CombatSide.OPPOSITION if side is CombatSide.PLAYERS_AND_ALLIES else CombatSide.PLAYERS_AND_ALLIES
    clock=CombatRoundState(1,(CombatTurnParticipant('priest',side),CombatTurnParticipant('ally',opposite)),
        side_order=(side,opposite))
    start=start_combat_turn(CombatTurnStartRequest('actual:turn',clock,'priest'))
    clock=reserve_combat_action_slot(CombatActionSlotRequest('actual:reserve',start.state,'priest',
        faith_prayer_declaration(prayer),ActionSlotGrant.STANDARD)).state
    if prayer is PrayerId.WINTERS_BITE:
        activation=replace(axe_instance(),instance_id='actual:prayer',activation_turn_id=start.request_id,
            activation_action_id='actual:commune',source=ledger.miracles.access)
    else:
        activation=PrayerInstance('actual:prayer','priest','battle',prayer,
            ('ally',) if prayer is PrayerId.MARTYR else ('priest',),1,start.request_id,
            source=ledger.miracles.access,activation_action_id='actual:commune')
    request=FaithPrayerActionRequest('actual:commune',ledger,clock,start,
        ConditionState(frozenset((Condition.DEAFENED,))),1,activation,())
    return request,execute_faith_prayer(request)


class FaithPrayerKernelTests(TestCase):
    def test_each_prepared_prayer_pays_one_actual_action_on_either_side(self):
        for prayer in (PrayerId.WINTERS_BITE,PrayerId.SHIELD_OF_MYRMIDIA,PrayerId.STAGS_LEAP,PrayerId.MARTYR):
            for side in CombatSide:
                with self.subTest(prayer=prayer,side=side):
                    request,result=execute(prayer,side=side)
                    self.assertEqual(len(result.round_state.active_turn.action_slots),1)
                    self.assertTrue(result.round_state.active_turn.action_slots[0].executed)
                    self.assertEqual(result.prayers,(request.activation,))
                    self.assertEqual(result.observance,request.observance)
                    self.assertEqual(result.observance.miracles.access.available_miracles,0)
                    self.assertFalse(hasattr(result.observance,'fate'))
                    self.assertEqual(execute_faith_prayer(request),result)
                    with self.assertRaises(ValueError):
                        execute_faith_prayer(replace(request,round_state=result.round_state,
                            previous_prayers=result.prayers))

    def test_paid_shield_effect_reads_new_ally_and_returning_ally_current_positions(self):
        _,result=execute(PrayerId.SHIELD_OF_MYRMIDIA)
        state=battlefield()
        def bonus(actor,view):return prayer_bonus(result.prayers,actor,PrayerId.SHIELD_OF_MYRMIDIA,
            battlefield=view,battle_id='battle')
        self.assertEqual(bonus('ally',state),1)
        away=with_actor_placement(state,'ally','middle')
        self.assertEqual(bonus('ally',away),0)
        returned=with_actor_placement(away,'ally','near')
        self.assertEqual(bonus('ally',returned),1)
        arrived=with_actor_placement(returned,'new-ally','near')
        self.assertEqual(bonus('new-ally',arrived),1)
        self.assertTrue(result.slot.executed)

    def test_paid_leap_and_axe_use_their_own_actual_effect_sources(self):
        _,leap=execute(PrayerId.STAGS_LEAP)
        self.assertIs(stags_leap_speed(leap.prayers,'battle','priest',MovementSpeed.NORMAL,
            CharacterInjuryState()),MovementSpeed.FAST)
        request,axe=execute(PrayerId.WINTERS_BITE)
        self.assertEqual(prayer_bonus(axe.prayers,request.activation.weapon_use.primary_item_id,
            PrayerId.WINTERS_BITE),1)
        self.assertEqual(prayer_bonus(axe.prayers,'another-axe',PrayerId.WINTERS_BITE),0)

    def test_paid_martyr_routes_to_champions_own_table_source_without_pc_fate(self):
        _,result=execute(PrayerId.MARTYR,side=CombatSide.OPPOSITION)
        victim=CharacterWoundLifecycleRollRequest('actual:victim','ally',CharacterWoundRequest(
            'actual:victim:wound',CharacterInjuryState(),CharacterWoundType.PLAYER,base_dice=3))
        recipient=CharacterWoundLifecycleRollRequest('actual:recipient','priest',CharacterWoundRequest(
            'actual:recipient:wound',CharacterInjuryState(),CharacterWoundType.CHAMPION,base_dice=1))
        transfer=route_martyr_wound(MartyrTransferRequest('actual:transfer','battle',victim,
            result.prayers,(victim,recipient)))
        self.assertEqual(transfer.target_id,'priest')
        self.assertEqual(transfer.preparation,recipient)
        self.assertEqual(transfer.original_roll,victim)
        self.assertEqual(transfer.preparation.wound.base_dice,1)

    def test_paid_martyr_preserves_a_minions_own_one_wound_defeat_without_table(self):
        from towr.rules.injury_resolution import resolve_profile_wound
        _,result=execute(PrayerId.MARTYR,side=CombatSide.OPPOSITION)
        victim=CharacterWoundLifecycleRollRequest('actual:victim','ally',CharacterWoundRequest(
            'actual:victim:wound',CharacterInjuryState(),CharacterWoundType.PLAYER,base_dice=3))
        recipient=MartyrProfileRecipient('priest',ProfileWoundRequest('actual:profile-wound',
            ProfileNpcType.MINION,ProfileInjuryState(0,1)))
        transfer=route_martyr_wound(MartyrTransferRequest('actual:transfer','battle',victim,
            result.prayers,(victim,recipient)))
        self.assertEqual(transfer.target_id,'priest')
        self.assertEqual(transfer.preparation,recipient)
        wound=resolve_profile_wound(transfer.preparation.wound)
        self.assertEqual(wound.wounds_inflicted,1)
        self.assertTrue(wound.state_change.defeated)
        self.assertEqual(transfer.original_roll,victim)
        self.assertEqual(len(transfer.hops),1)

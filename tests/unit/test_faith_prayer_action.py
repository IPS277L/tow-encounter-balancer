"""PG138: four actual paid Prayer actions, not full Faith scene admission."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_observance_models import (
    FaithObservanceKind,FaithObservanceEvent,FaithObservanceLedger,observe_faith_event,spend_faith_miracle,
)
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.faith_prayer_action_models import (
    FAITH_PRAYER_ACTION_RULE_ID,FaithPrayerActionRequest,execute_faith_prayer,faith_prayer_declaration,
)
from towr.domain.fate_models import FateSecondActionSpendRequest,FateSessionState
from towr.domain.magic_models import WizardMagicState
from towr.domain.recover_models import RecoverActionExecutionRequest,RecoverMode,RecoverStandardChoice
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.turn_models import (
    ActionSlotGrant,CombatRoundState,CombatSide,CombatTurnParticipant,CombatTurnStartRequest,
    CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,CombatTurnEndRequest,CombatRoundAdvanceRequest,
)
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import initial_weapon_inventory
from towr.domain.weapon_use_models import build_weapon_use
from towr.rules.fate_resolution import spend_fate_for_second_action
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot,end_combat_turn,advance_combat_round


DEITIES={PrayerId.WINTERS_BITE:DeityId.ULRIC,PrayerId.SHIELD_OF_MYRMIDIA:DeityId.MYRMIDIA,
    PrayerId.STAGS_LEAP:DeityId.TAAL,PrayerId.MARTYR:DeityId.SHALLYA}
PARTICIPANTS=(CombatTurnParticipant('pc',CombatSide.PLAYERS_AND_ALLIES),
    CombatTurnParticipant('npc',CombatSide.OPPOSITION))


def observance(prayer,actor='pc',*,active=True,spent=0):
    return FaithObservanceLedger(FaithFavourSource(actor,'battle',faith_talents(3,deity=DEITIES[prayer]),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:observance',active,spent)))


def started(actor='pc',*,round=1):
    side=next(row.side for row in PARTICIPANTS if row.entity_id==actor)
    opposite=CombatSide.OPPOSITION if side is CombatSide.PLAYERS_AND_ALLIES else CombatSide.PLAYERS_AND_ALLIES
    return start_combat_turn(CombatTurnStartRequest(f'turn:{round}:{actor}',
        CombatRoundState(round,PARTICIPANTS,side_order=(side,opposite)),actor))


def activation(prayer,ledger,start,*,action='prayer',id='instance'):
    actor=ledger.source.actor_id
    use=None
    if prayer is PrayerId.WINTERS_BITE:
        inventory=initial_weapon_inventory(actor,initial_generated_weapons(WeaponKind.AXE))
        use=build_weapon_use(actor,inventory,inventory.items[0].id)
    targets=(use.primary_item_id,) if use is not None else (('patient',) if prayer is PrayerId.MARTYR else (actor,))
    return PrayerInstance(id,actor,'battle',prayer,targets,start.state.round_number,start.request_id,
        source=ledger.miracles.access,activation_action_id=action,weapon_use=use)


def request(prayer=PrayerId.SHIELD_OF_MYRMIDIA,*,actor='pc',ledger=None,start=None,conditions=None):
    ledger=observance(prayer,actor) if ledger is None else ledger
    start=started(actor) if start is None else start
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserve:prayer',start.state,actor,
        faith_prayer_declaration(prayer),ActionSlotGrant.STANDARD))
    prepared=activation(prayer,ledger,start)
    return FaithPrayerActionRequest('prayer',ledger,reserved.state,start,
        ConditionState() if conditions is None else conditions,1,prepared,())


def actual_recover(start):
    actor=start.turn.actor_id
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserve:recover',start.state,actor,
        CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
    return execute_recover_action(RecoverActionExecutionRequest('recover',reserved.state,actor,
        ConditionState(),True,1,RecoverMode.STANDARD,RecoverStandardChoice(WizardMagicState())),SequenceRandom([]))


class FaithPrayerActionTests(TestCase):
    def test_all_four_prayers_execute_one_actual_reserved_action_on_either_side(self):
        for prayer in DEITIES:
            for actor in ('pc','npc'):
                with self.subTest(prayer=prayer,actor=actor):
                    prepared=request(prayer,actor=actor)
                    result=execute_faith_prayer(prepared)
                    self.assertTrue(result.slot.executed)
                    self.assertEqual(result.slot.execution.actor_id,actor)
                    self.assertEqual(result.slot.execution.executor_rule_id,FAITH_PRAYER_ACTION_RULE_ID)
                    self.assertEqual(result.prayers,(prepared.activation,))
                    self.assertEqual(result.observance,prepared.observance)
                    self.assertFalse(hasattr(result.observance,'fate'))
                    self.assertEqual(result.observance.miracles.access.available_miracles,1)
                    self.assertFalse(prepared.round_state.active_turn.action_slots[0].executed)
                    self.assertEqual(pickle.loads(pickle.dumps(result)),result)
                    self.assertEqual(replace(result),result)

    def test_prayer_is_not_restricted_to_first_own_turn_or_to_unimpaired_hearing(self):
        for prayer in DEITIES:
            with self.subTest(prayer=prayer):
                prepared=request(prayer,start=started(round=3),
                    conditions=ConditionState(frozenset((Condition.DEAFENED,Condition.BLINDED,Condition.DRAINED))))
                self.assertTrue(execute_faith_prayer(prepared).slot.executed)
        # No generic hand-count/held-book requirement is introduced for
        # meditation or symbols; only Winter's Bite has a concrete held Axe.
        self.assertIsNone(request(PrayerId.STAGS_LEAP).activation.weapon_use)

    def test_a_second_actual_own_turn_can_repeat_the_prayer_preserving_both_sources(self):
        first=execute_faith_prayer(request())
        after_pc=end_combat_turn(CombatTurnEndRequest('end:pc',first.round_state,'pc')).state
        npc=start_combat_turn(CombatTurnStartRequest('turn:1:npc',after_pc,'npc'))
        recovered=actual_recover(npc)
        after_npc=end_combat_turn(CombatTurnEndRequest('end:npc',recovered.round_state,'npc')).state
        second_round=advance_combat_round(CombatRoundAdvanceRequest('advance:2',after_npc,PARTICIPANTS)).state
        second=start_combat_turn(CombatTurnStartRequest('turn:2:pc',second_round,'pc'))
        reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserve:prayer:2',second.state,'pc',
            faith_prayer_declaration(PrayerId.SHIELD_OF_MYRMIDIA),ActionSlotGrant.STANDARD))
        prepared=FaithPrayerActionRequest('prayer:2',first.observance,reserved.state,second,ConditionState(),1,
            activation(PrayerId.SHIELD_OF_MYRMIDIA,first.observance,second,action='prayer:2',id='instance:2'),first.prayers)
        result=execute_faith_prayer(prepared)
        self.assertEqual(result.prayers[0],first.prayers[0])
        self.assertEqual(tuple(value.activation_round for value in result.prayers),(1,2))
        self.assertEqual(len(result.prayers),2)
        self.assertTrue(result.slot.executed)

    def test_action_cannot_execute_again_under_a_repeated_or_aliased_identity(self):
        prepared=request()
        result=execute_faith_prayer(prepared)
        with self.assertRaises(ValueError):replace(prepared,round_state=result.round_state)
        with self.assertRaises(ValueError):replace(prepared,round_state=result.round_state,
            id='alias',activation=replace(prepared.activation,instance_id='alias',activation_action_id='alias'))
        with self.assertRaises(ValueError):replace(prepared,round_state=prepared.turn_start.state)
        with self.assertRaises(ValueError):replace(prepared,previous_prayers=result.prayers)

    def test_fate_second_action_uses_only_the_already_reserved_paid_slot(self):
        start=started()
        recovered=actual_recover(start)
        ledger=observance(PrayerId.SHIELD_OF_MYRMIDIA)
        slot_request=CombatActionSlotRequest('reserve:second',recovered.round_state,'pc',
            faith_prayer_declaration(PrayerId.SHIELD_OF_MYRMIDIA),ActionSlotGrant.FATE)
        fate=spend_fate_for_second_action(FateSecondActionSpendRequest('spend:fate',
            FateSessionState('session','pc',1,1),slot_request))
        prepared=FaithPrayerActionRequest('prayer',ledger,fate.slot_result.state,start,ConditionState(),2,
            activation(PrayerId.SHIELD_OF_MYRMIDIA,ledger,start),())
        result=execute_faith_prayer(prepared)
        self.assertEqual(result.slot.grant,ActionSlotGrant.FATE)
        self.assertEqual(len(result.round_state.active_turn.action_slots),2)
        self.assertEqual(result.round_state.active_turn.action_slots[0],recovered.slot)
        self.assertEqual(len(fate.state.spends),1)
        self.assertEqual(result.observance,ledger)
        self.assertFalse(hasattr(result,'fate'))

    def test_unexecuted_preceding_slot_or_ability_grant_cannot_pay_a_prayer(self):
        start=started()
        first=reserve_combat_action_slot(CombatActionSlotRequest('reserve:first',start.state,'pc',
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
        second=CombatActionSlotRequest('reserve:second',first.state,'pc',
            faith_prayer_declaration(PrayerId.SHIELD_OF_MYRMIDIA),ActionSlotGrant.FATE)
        paid=spend_fate_for_second_action(FateSecondActionSpendRequest('fate',FateSessionState('s','pc',1,1),second))
        ledger=observance(PrayerId.SHIELD_OF_MYRMIDIA)
        with self.assertRaises(ValueError):
            FaithPrayerActionRequest('prayer',ledger,paid.slot_result.state,start,ConditionState(),2,
                activation(PrayerId.SHIELD_OF_MYRMIDIA,ledger,start),())
        recovered=actual_recover(start)
        ability=reserve_combat_action_slot(CombatActionSlotRequest('reserve:ability',recovered.round_state,'pc',
            faith_prayer_declaration(PrayerId.SHIELD_OF_MYRMIDIA),ActionSlotGrant.ABILITY,'other:ability'))
        with self.assertRaises(ValueError):
            FaithPrayerActionRequest('prayer',ledger,ability.state,start,ConditionState(),2,
                activation(PrayerId.SHIELD_OF_MYRMIDIA,ledger,start),())

    def test_second_prayer_preserves_current_same_turn_exclusions(self):
        start=started()
        recovered=actual_recover(start)
        ledger=observance(PrayerId.SHIELD_OF_MYRMIDIA)
        # Preparation boundary: a native owner's intervening defeat ACK can
        # exclude an NPC during the turn; this is not a fabricated full journal.
        current=replace(recovered.round_state,excluded_turn_entity_ids=('npc',))
        slot_request=CombatActionSlotRequest('reserve:second',current,'pc',
            faith_prayer_declaration(PrayerId.SHIELD_OF_MYRMIDIA),ActionSlotGrant.FATE)
        fate=spend_fate_for_second_action(FateSecondActionSpendRequest('spend:fate',
            FateSessionState('session','pc',1,1),slot_request))
        current=fate.slot_result.state
        prepared=FaithPrayerActionRequest('prayer',ledger,current,start,ConditionState(),2,
            activation(PrayerId.SHIELD_OF_MYRMIDIA,ledger,start),())
        result=execute_faith_prayer(prepared)
        self.assertEqual(result.round_state.excluded_turn_entity_ids,('npc',))
        self.assertEqual(result.round_state.active_turn.action_slots[0],recovered.slot)
        self.assertTrue(result.slot.executed)

    def test_own_current_round_bank_rejects_unexecuted_or_missing_action_sources(self):
        prepared=request(PrayerId.STAGS_LEAP)
        first=execute_faith_prayer(prepared)
        # A second different Prayer of this actor's same deity needs a later
        # owner. Here use a legal second Improvise of the same source only to
        # test that an alias of action1 cannot be treated as a second action.
        with self.assertRaises(ValueError):
            replace(prepared,previous_prayers=first.prayers)
        previous=replace(prepared.activation,instance_id='previous',activation_action_id='actual:missing')
        with self.assertRaises(ValueError):replace(prepared,previous_prayers=(previous,))

    def test_broken_defenceless_or_inactive_faith_cannot_take_an_ordinary_prayer(self):
        for condition in (Condition.BROKEN,Condition.DEFENCELESS):
            with self.subTest(condition=condition),self.assertRaises(ValueError):
                request(conditions=ConditionState(frozenset((condition,))))
        with self.assertRaises(ValueError):request(ledger=observance(PrayerId.SHIELD_OF_MYRMIDIA,active=False))
        ledger=observance(PrayerId.SHIELD_OF_MYRMIDIA)
        for kind in (FaithObservanceKind.BREACH,FaithObservanceKind.PERMANENT_LOSS):
            changed=observe_faith_event(ledger,FaithObservanceEvent(kind.value,'pc','battle',kind,
                'actual:'+kind.value,'gm:verdict'))
            with self.subTest(kind=kind),self.assertRaises(ValueError):request(ledger=changed)

    def test_current_faith_access_keeps_prior_miracle_spend(self):
        initial=observance(PrayerId.SHIELD_OF_MYRMIDIA)
        used=spend_faith_miracle(initial,use_id='miracle',action_id='before:prayer',scope_id='gm:offer',gm_scope_confirmed=True)
        prepared=request(ledger=used)
        self.assertEqual(prepared.activation.source.miracles_spent,1)
        result=execute_faith_prayer(prepared)
        self.assertEqual(result.observance.miracles.access.available_miracles,0)
        self.assertEqual(result.observance,used)
        with self.assertRaises(ValueError):replace(prepared,activation=replace(prepared.activation,source=initial.miracles.access))

    def test_foreign_actor_battle_turn_action_and_approach_are_rejected(self):
        prepared=request()
        for changes in (dict(battle_id='other'),dict(actor_id='npc',target_ids=('npc',)),
                dict(activation_round=2),dict(activation_turn_id='other'),dict(activation_action_id='other')):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                replace(prepared,activation=replace(prepared.activation,**changes))
        with self.assertRaises(ValueError):replace(prepared,turn_start=started('npc'))
        with self.assertRaises(ValueError):replace(prepared,turn_start=replace(prepared.turn_start,request_id='alias'))
        start=prepared.turn_start
        wrong=reserve_combat_action_slot(CombatActionSlotRequest('wrong:approach',start.state,'pc',
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
        with self.assertRaises(ValueError):replace(prepared,round_state=wrong.state)
        with self.assertRaises(TypeError):replace(prepared,slot_index=True)
        with self.assertRaises(TypeError):faith_prayer_declaration('shield_of_myrmidia')
        with self.assertRaises(ValueError):faith_prayer_declaration(PrayerId.RANALDS_LUCK)

    def test_result_reprojection_rejects_replaced_bank_clock_ledger_and_rules(self):
        prepared=request()
        result=execute_faith_prayer(prepared)
        for changes in (dict(prayers=()),dict(round_state=prepared.round_state),dict(slot=prepared.round_state.active_turn.action_slots[0]),
                dict(applied_rule_ids=()),dict(observance=observance(PrayerId.SHIELD_OF_MYRMIDIA,active=False))):
            with self.subTest(changes=changes),self.assertRaises(ValueError):replace(result,**changes)
        forged=deepcopy(prepared)
        object.__setattr__(forged.observance,'benefits_active',False)
        with self.assertRaises(ValueError):execute_faith_prayer(forged)
        forged=deepcopy(result)
        object.__setattr__(forged,'prayers',())
        with self.assertRaises(ValueError):replace(forged)

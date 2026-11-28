"""Real paid Prayer and canonical mortality/healing sources, without full admission."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.faith_terminal_facts import terminal_facts
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.critical_injury_models import (
    CriticalInjuryTestRequest,CriticalInjuryTestResult,critical_injury_state_after_test,
)
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_morr_contact_models import MorrContactSnapshot,MorrContactLedger,observe_morr_contact
from towr.domain.faith_morr_death_models import (
    MorrMortalityLedger,MorrCharacterWound,MorrFixedCharacterWound,MorrCriticalTest,MorrProfileWound,
    MorrPotionHealing,append_morr_mortality,
)
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.faith_prayer_action_models import FaithPrayerActionRequest,execute_faith_prayer,faith_prayer_declaration
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,ProfileInjuryState,ProfileWoundRequest,ProfileNpcType,ProfileDecapitationCause,
    FixedCharacterWoundRequest,FixedWoundSelection,WoundRecordOrigin,
)
from towr.domain.magic_models import WizardMagicState
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.potion_models import ConsumableItem,ConsumableKind
from towr.domain.potion_recover_models import HealingPotionRecoverSource
from towr.domain.recover_models import (
    RecoverMode,RecoverStandardChoice,RecoverObjectInteractionFollowUp,RecoverActionExecutionRequest,
)
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.test_models import TestRequest,TestProfile
from towr.domain.tool_inventory_models import ToolInventoryState
from towr.domain.turn_models import (
    CombatRoundState,CombatSide,CombatTurnParticipant,CombatTurnStartRequest,CombatActionSlotRequest,
    CombatActionDeclaration,CombatActionKind,ActionSlotGrant,
)
from towr.domain.weapon_inventory_models import WeaponInventoryState,WeaponGrip
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleCompletionRequest,
    FixedCharacterWoundLifecycleRequest,FixedCharacterWoundLifecycleCompletionRequest,
)
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
from towr.rules.wound_lifecycle_resolution import (
    roll_character_wound_lifecycle,complete_character_wound_lifecycle,
    begin_fixed_character_wound_lifecycle,complete_fixed_character_wound_lifecycle,
)
from towr.rules.wound_table import lookup_wound


def protection(initial_state=None,*,battle_id='battle',target_id='hero',terminal_wound_facts=None):
    """An actual paid K1 Prayer→lawful initial contact→mortality ledger."""
    source=FaithFavourSource('priest',battle_id,faith_talents(2,deity=DeityId.MORR),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:morr',True,0))
    observance=FaithObservanceLedger(source)
    spatial=SpatialBattleState(ZoneGraph(('room',)),(
        SpatialEntityPlacement('priest','allies','room'),SpatialEntityPlacement(target_id,'allies','room')))
    battlefield=PcBattlefieldState(spatial,((target_id,'priest'),))
    snapshot=MorrContactSnapshot('contact:initial','priest',target_id,battlefield,WeaponInventoryState(),
        ToolInventoryState(),(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,'gm:awake',True,'prayer:paid',observance)
    participants=(CombatTurnParticipant('priest',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant(target_id,CombatSide.PLAYERS_AND_ALLIES),CombatTurnParticipant('foe',CombatSide.OPPOSITION))
    start=start_combat_turn(CombatTurnStartRequest('turn:priest',CombatRoundState(1,participants),'priest'))
    clock=reserve_combat_action_slot(CombatActionSlotRequest('reserve:prayer',start.state,'priest',
        faith_prayer_declaration(PrayerId.STAY_MORRS_HAND),ActionSlotGrant.STANDARD)).state
    activation=PrayerInstance('morr:prayer','priest',battle_id,PrayerId.STAY_MORRS_HAND,(target_id,),1,start.request_id,
        source=observance.miracles.access,activation_action_id='prayer:paid')
    request=FaithPrayerActionRequest('prayer:paid',observance,clock,start,ConditionState(),1,activation,(),
        morr_contact=snapshot)
    prayer=execute_faith_prayer(request)
    contact=MorrContactLedger(activation,snapshot)
    injury=CharacterInjuryState() if initial_state is None else initial_state
    facts=(terminal_facts(target_id) if type(injury) is CharacterInjuryState else ()) if terminal_wound_facts is None else terminal_wound_facts
    return MorrMortalityLedger(target_id,battle_id,injury,prayer,contact,terminal_wound_facts=facts)


def fatal_wound(total=24,before=None,label='fatal',*,daily_wounds=None):
    """A full real lifecycle; totals below24 are useful nonfatal setup sources."""
    before=CharacterInjuryState() if before is None else before
    count=3+before.untreated_wounds
    values=[1]*count;remaining=total-count
    for index in range(count):
        extra=min(9,remaining);values[index]+=extra;remaining-=extra
    assert remaining==0
    request=CharacterWoundLifecycleRollRequest(label+':roll','hero',CharacterWoundRequest(
        label+':wound',before,base_dice=3))
    rolled=roll_character_wound_lifecycle(request,SequenceRandom(values))
    return complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest(label+':complete',rolled,
        rolled.wound_result.state,DailyWoundState('day','hero') if daily_wounds is None else daily_wounds,
        daily_registration_id=label+':daily'))


def fixed_wound(total=24,before=None,label='fixed',*,daily_wounds=None,consumed=(),target_id='hero',pending_id=None):
    """A real deterministic named-entry lifecycle, without a fictitious roll."""
    before=CharacterInjuryState() if before is None else before
    pending=begin_fixed_character_wound_lifecycle(FixedCharacterWoundLifecycleRequest(
        label+':pending' if pending_id is None else pending_id,target_id,FixedCharacterWoundRequest(
            label+':wound',before,lookup_wound(total).id,total,'RULE-MORR-TEST:fixed-entry')))
    return complete_fixed_character_wound_lifecycle(FixedCharacterWoundLifecycleCompletionRequest(
        label+':complete',pending,pending.wound_result.state,
        DailyWoundState('day',target_id) if daily_wounds is None else daily_wounds,
        label+':daily',consumed))


def fatal_critical(before,label='critical'):
    request=CriticalInjuryTestRequest(label+':cause','hero',before,label+':test')
    test=resolve_test(TestRequest(label+':test',TestProfile(1,1)),SequenceRandom((10,)))
    return CriticalInjuryTestResult(request,test,critical_injury_state_after_test(request,test))


def potion_recover(body,sequence,label='heal',*,item_id=None,quantity=1):
    item=ConsumableItem(label+':potion' if item_id is None else item_id,ConsumableKind.HEALING,quantity,None)
    start=start_combat_turn(CombatTurnStartRequest(label+':turn',CombatRoundState(2,(
        CombatTurnParticipant('hero',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('foe',CombatSide.OPPOSITION))),'hero'))
    clock=reserve_combat_action_slot(CombatActionSlotRequest(label+':reserve',start.state,'hero',
        CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD)).state
    choice=RecoverStandardChoice(WizardMagicState(),object_interaction=RecoverObjectInteractionFollowUp(
        label+':object','hero',item.id,True))
    source=HealingPotionRecoverSource('hero',item,body,sequence)
    request=RecoverActionExecutionRequest(label+':recover',clock,'hero',body.conditions,False,1,
        RecoverMode.STANDARD,choice,healing_potion=source)
    return execute_recover_action(request,SequenceRandom(()))


def released(contact,label='release'):
    snapshot=replace(contact.latest,observation_id=label,touching_confirmed=False,contact_source_id=label)
    return observe_morr_contact(contact,snapshot)


class MorrMortalityTests(TestCase):
    def test_fixed_nonfatal_then_fatal_keeps_named_entry_and_daily_continuity(self):
        first=fixed_wound(22)
        injured=append_morr_mortality(protection(),MorrFixedCharacterWound(first))
        self.assertEqual(injured.pending_causes,())
        second=fixed_wound(24,injured.state,'fixed:second',daily_wounds=first.daily_wounds,
            consumed=first.consumed_pending_ids)
        protected=append_morr_mortality(injured,MorrFixedCharacterWound(second))
        self.assertFalse(protected.dead)
        self.assertEqual(len(protected.state.wounds),2)
        self.assertEqual(len(protected.pending_causes),1)
        self.assertEqual(protected.daily_wounds,second.daily_wounds)
        for wound in protected.state.wounds:
            self.assertIs(wound.origin,WoundRecordOrigin.FIXED_ENTRY)
            self.assertEqual(wound.roll_values,())
        ended=append_morr_mortality(protected,released(protected.contact))
        self.assertTrue(ended.dead)
        self.assertEqual(ended.state,second.state)
        self.assertEqual(pickle.loads(pickle.dumps(ended)),ended)
        stale=replace(second.source_request,consumed_pending_ids=())
        with self.assertRaisesRegex(ValueError,'consumed fixed'):
            append_morr_mortality(injured,MorrFixedCharacterWound(complete_fixed_character_wound_lifecycle(stale)))

    def test_deferred_fatal_then_fixed_nonfatal_harm_and_matching_healing(self):
        first=fatal_wound()
        protected=append_morr_mortality(protection(),MorrCharacterWound(first))
        second=fixed_wound(22,protected.state,'fixed:nonfatal',daily_wounds=first.daily_wounds)
        injured=append_morr_mortality(protected,MorrFixedCharacterWound(second))
        self.assertTrue(injured.state.conditions.has(Condition.CRITICALLY_INJURED))
        healed=append_morr_mortality(injured,MorrPotionHealing(potion_recover(injured.state,2)))
        self.assertTrue(healed.state.wounds[1].healed)
        self.assertFalse(healed.state.wounds[0].healed)
        self.assertEqual(healed.pending_causes,protected.pending_causes)
        self.assertTrue(append_morr_mortality(healed,released(healed.contact)).dead)

    def test_fixed_source_foreign_forged_or_aliased_pending_rejected(self):
        initial=protection()
        receipt=MorrFixedCharacterWound(fixed_wound(22))
        injured=append_morr_mortality(initial,receipt)
        with self.assertRaises(ValueError):append_morr_mortality(injured,receipt)
        with self.assertRaises(ValueError):
            append_morr_mortality(initial,MorrFixedCharacterWound(fixed_wound(target_id='foreign')))
        forged=deepcopy(receipt)
        object.__setattr__(forged.completion,'state',replace(forged.state,dead=True))
        with self.assertRaises(ValueError):append_morr_mortality(initial,forged)
        alias=fixed_wound(22,injured.state,'alias',daily_wounds=receipt.completion.daily_wounds,
            pending_id=receipt.completion.source_request.pending.request_id)
        with self.assertRaisesRegex(ValueError,'injury source'):
            append_morr_mortality(injured,MorrFixedCharacterWound(alias))
        # A different lifecycle family cannot reuse the same actual Wound ID.
        raw=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest('cross:roll','hero',
            CharacterWoundRequest(receipt.completion.source_request.pending.source_request.wound.id,
                injured.state,base_dice=3)),SequenceRandom((10,10,1,1)))
        cross=complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest('cross:complete',raw,
            raw.wound_result.state,DailyWoundState('other:day','hero'),'cross:daily'))
        with self.assertRaisesRegex(ValueError,'injury source'):
            append_morr_mortality(injured,MorrCharacterWound(cross))
        stale=fixed_wound(22,injured.state,'stale',consumed=receipt.completion.consumed_pending_ids)
        with self.assertRaisesRegex(ValueError,'daily'):
            append_morr_mortality(injured,MorrFixedCharacterWound(stale))

    def test_fixed_entry_actual_near_miss_remains_ordinary_lifecycle_without_rng(self):
        from tests.unit.test_k1_wound_lifecycle_resolution import near_miss_request,completion_request
        request=CharacterWoundRequest('fixed:near:wound',CharacterInjuryState(),fixed_entry=FixedWoundSelection(
            lookup_wound(27).id,27,'RULE-MORR-TEST:fixed-entry'))
        raw=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest('fixed:near:roll','hero',request),
            SequenceRandom(()))
        completion=complete_character_wound_lifecycle(completion_request(raw,
            near_miss=near_miss_request(request.id)))
        protected=append_morr_mortality(protection(),MorrCharacterWound(completion))
        self.assertEqual(protected.state,CharacterInjuryState())
        self.assertEqual(protected.pending_causes,())
        self.assertEqual(completion.fate_burn.state.rating,0)
        self.assertFalse(append_morr_mortality(protected,released(protected.contact)).dead)

    def test_fatal_then_nonfatal_wound_continues_actual_harm_without_clearing_mortal_cause(self):
        first=fatal_wound()
        protected=append_morr_mortality(protection(),MorrCharacterWound(first))
        second=fatal_wound(22,protected.state,'later:nonfatal',daily_wounds=first.daily_wounds)
        updated=append_morr_mortality(protected,MorrCharacterWound(second))
        self.assertFalse(updated.dead)
        self.assertEqual(len(updated.state.wounds),2)
        self.assertEqual(len(updated.pending_causes),1)
        self.assertTrue(updated.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(updated.daily_wounds,second.daily_wounds)
        ended=append_morr_mortality(updated,released(updated.contact))
        self.assertTrue(ended.dead)
        self.assertEqual(ended.state.wounds,second.state.wounds)
        stale=fatal_wound(22,protected.state,'stale:daily')
        with self.assertRaisesRegex(ValueError,'daily'):
            append_morr_mortality(protected,MorrCharacterWound(stale))

    def test_nonfatal_wound_then_fatal_transition_uses_full_current_injury_and_daily_sources(self):
        initial=protection()
        first=fatal_wound(22)
        wounded=append_morr_mortality(initial,MorrCharacterWound(first))
        self.assertEqual(wounded.pending_causes,())
        second=fatal_wound(24,wounded.state,'later:fatal',daily_wounds=first.daily_wounds)
        protected=append_morr_mortality(wounded,MorrCharacterWound(second))
        self.assertFalse(protected.dead)
        self.assertEqual(len(protected.pending_causes),1)
        self.assertEqual(protected.state,replace(second.state,dead=False))
        self.assertTrue(append_morr_mortality(protected,released(protected.contact)).dead)

    def test_nonfatal_critical_failure_keeps_defenceless_progression_before_next_fatal_test(self):
        body=fatal_wound(18).state
        self.assertTrue(body.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(body.conditions.has(Condition.DEFENCELESS))
        first=fatal_critical(body,'first:critical')
        self.assertFalse(first.state.dead)
        impaired=append_morr_mortality(protection(body),MorrCriticalTest(first))
        self.assertTrue(impaired.state.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(impaired.pending_causes,())
        second=fatal_critical(impaired.state,'second:critical')
        protected=append_morr_mortality(impaired,MorrCriticalTest(second))
        self.assertEqual(len(protected.pending_causes),1)
        self.assertFalse(protected.dead)
        self.assertTrue(append_morr_mortality(protected,released(protected.contact)).dead)

    def test_actual_profile_w1_continues_before_later_killed_defeat(self):
        body=ProfileInjuryState(0,2)
        request=ProfileWoundRequest('profile:first',ProfileNpcType.BRUTE,body)
        result=resolve_profile_wound(request)
        first=append_morr_mortality(protection(body),MorrProfileWound('hero',request,result))
        self.assertEqual(first.state.wounds,1)
        self.assertFalse(first.state.defeated)
        self.assertEqual(first.pending_causes,())
        second_request=ProfileWoundRequest('profile:second',ProfileNpcType.BRUTE,first.state)
        second_result=resolve_profile_wound(second_request)
        killed=MorrProfileWound('hero',second_request,second_result,
            MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True))
        second=append_morr_mortality(first,killed)
        self.assertEqual(second.state.wounds,2)
        self.assertTrue(second.state.defeated)
        self.assertFalse(second.dead)
        self.assertTrue(append_morr_mortality(second,released(second.contact)).dead)

    def test_actual_near_miss_is_nonfatal_and_retains_its_own_real_fate_spend(self):
        from tests.unit.test_k1_wound_lifecycle_resolution import near_miss_request,completion_request
        body=CharacterInjuryState()
        raw=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest('actual:near-miss:roll','hero',
            CharacterWoundRequest('actual:near-miss:wound',body,base_dice=3)),SequenceRandom((10,10,4)))
        completion=complete_character_wound_lifecycle(completion_request(raw,
            near_miss=near_miss_request(raw.source_request.wound.id)))
        receipt=MorrCharacterWound(completion)
        self.assertFalse(receipt.fatal)
        protected=append_morr_mortality(protection(body),receipt)
        self.assertEqual(protected.state,body)
        self.assertEqual(protected.pending_causes,())
        self.assertIsNotNone(receipt.completion.fate_burn)
        self.assertEqual(receipt.completion.fate_burn.state.rating,0)
        self.assertFalse(append_morr_mortality(protected,released(protected.contact)).dead)
        # A second canonical call cannot alias the already used lifecycle ID,
        # even if its Wound and completion receive different outer identifiers.
        second_roll=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest(raw.request_id,'hero',
            CharacterWoundRequest('different:wound',body,base_dice=3)),SequenceRandom((10,10,4)))
        second_request=completion_request(second_roll,near_miss=near_miss_request('different:wound'))
        second=complete_character_wound_lifecycle(replace(second_request,id='different:completion'))
        with self.assertRaisesRegex(ValueError,'injury source'):
            append_morr_mortality(protected,MorrCharacterWound(second))

    def test_fatal_table_source_is_retained_without_wound_negation_then_executes_on_release(self):
        initial=protection()
        completion=fatal_wound()
        protected=append_morr_mortality(initial,MorrCharacterWound(completion))
        self.assertTrue(completion.state.dead)
        self.assertFalse(protected.dead)
        self.assertFalse(protected.state.dead)
        self.assertEqual(protected.state,replace(completion.state,dead=False))
        self.assertEqual(protected.pending_causes[0].completion,completion)
        self.assertEqual(protected.pending_causes[0].completion.daily_wounds,completion.daily_wounds)
        ended=append_morr_mortality(protected,released(protected.current_contact))
        self.assertTrue(ended.dead)
        self.assertEqual(ended.state,completion.state)
        self.assertEqual(pickle.loads(pickle.dumps(ended)),ended)
        self.assertEqual(append_morr_mortality(initial,MorrCharacterWound(completion)),protected)

    def test_real_potion_heals_the_cause_of_critical_death_before_release(self):
        body=fatal_wound(22).state
        initial=protection(body)
        protected=append_morr_mortality(initial,MorrCriticalTest(fatal_critical(body)))
        self.assertFalse(protected.dead)
        healing=MorrPotionHealing(potion_recover(protected.state,1))
        healed=append_morr_mortality(protected,healing)
        self.assertFalse(healed.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(healed.state.wounds[0].healed)
        self.assertEqual(healed.pending_causes,())
        released_healthy=append_morr_mortality(healed,released(healed.current_contact))
        self.assertFalse(released_healthy.dead)
        self.assertTrue(released_healthy.prayer.slot.executed)
        self.assertTrue(healing.recover.slot.executed)

    def test_healing_one_cause_never_erases_an_independent_fatal_wound(self):
        body=fatal_wound(22).state
        first=append_morr_mortality(protection(body),MorrCriticalTest(fatal_critical(body)))
        second=append_morr_mortality(first,MorrCharacterWound(fatal_wound(24,first.state,'second')))
        healing=MorrPotionHealing(potion_recover(second.state,1))
        healed=append_morr_mortality(second,healing)
        self.assertEqual(len(healed.pending_causes),1)
        self.assertIs(type(healed.pending_causes[0]),MorrCharacterWound)
        self.assertEqual(len(healed.state.wounds),2)
        self.assertTrue(healed.state.wounds[0].healed)
        self.assertFalse(healed.state.wounds[1].healed)
        self.assertTrue(append_morr_mortality(healed,released(healed.current_contact)).dead)

    def test_release_before_healing_does_not_allow_resurrection(self):
        body=fatal_wound(22).state
        protected=append_morr_mortality(protection(body),MorrCriticalTest(fatal_critical(body)))
        ended=append_morr_mortality(protected,released(protected.current_contact))
        with self.assertRaises(ValueError):
            append_morr_mortality(ended,MorrPotionHealing(potion_recover(protected.state,1)))
        with self.assertRaises(ValueError):protection(fatal_wound().state)

    def test_profile_defeat_is_preserved_but_only_explicit_killed_creates_deferred_death(self):
        for kind in ProfileNpcType:
            with self.subTest(kind=kind):
                body=ProfileInjuryState(0,1)
                initial=protection(body)
                request=ProfileWoundRequest('profile:wound',kind,body)
                result=resolve_profile_wound(request)
                decision=MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True)
                protected=append_morr_mortality(initial,MorrProfileWound('hero',request,result,decision))
                self.assertTrue(protected.state.defeated)
                self.assertEqual(protected.state.wounds,1)
                self.assertFalse(protected.dead)
                self.assertTrue(append_morr_mortality(protected,released(protected.current_contact)).dead)
                knocked_out=MorrProfileWound('hero',request,result,replace(
                    decision,disposition=NpcDefeatDisposition.KNOCKED_OUT))
                self.assertFalse(knocked_out.fatal)
                nonlethal=append_morr_mortality(initial,knocked_out)
                self.assertFalse(append_morr_mortality(nonlethal,released(nonlethal.contact)).dead)
                with self.assertRaises(ValueError):MorrProfileWound('hero',request,result,replace(decision,gm_approved=False))

    def test_defeated_profile_life_needs_its_real_disposition(self):
        body=ProfileInjuryState(1,1,defeated=True)
        initial=protection(terminal_wound_facts=())
        with self.assertRaises(ValueError):replace(initial,initial_state=body)
        alive=replace(initial,initial_state=body,initial_profile_decision=MinionDefeatDecision(
            'foe','hero',NpcDefeatDisposition.KNOCKED_OUT,True))
        self.assertFalse(alive.dead)
        with self.assertRaises(ValueError):replace(alive,initial_profile_decision=replace(
            alive.initial_profile_decision,disposition=NpcDefeatDisposition.KILLED))
        with self.assertRaisesRegex(ValueError,'Character terminal anatomy'):
            replace(alive,terminal_wound_facts=terminal_facts('hero'))

    def test_real_profile_decapitation_cannot_be_mislabeled_as_nonlethal_or_borrowed(self):
        body=ProfileInjuryState(0,3,ConditionState(frozenset((Condition.PRONE,))))
        request=ProfileWoundRequest('headsman:wound',ProfileNpcType.BRUTE,body,
            decapitation_cause=ProfileDecapitationCause('headsman:wound','hero'))
        result=resolve_profile_wound(request)
        decision=MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True)
        receipt=MorrProfileWound('hero',request,result,decision)
        protected=append_morr_mortality(protection(body),receipt)
        self.assertEqual(protected.state.wounds,1)
        self.assertTrue(protected.state.defeated)
        self.assertFalse(protected.dead)
        self.assertEqual(protected.state.defeat_cause,request.decapitation_cause)
        self.assertTrue(append_morr_mortality(protected,released(protected.contact)).dead)
        with self.assertRaises(ValueError):replace(receipt,decision=replace(
            decision,disposition=NpcDefeatDisposition.KNOCKED_OUT))
        with self.assertRaises(ValueError):replace(receipt,target_id='borrowed',decision=replace(
            decision,target_id='borrowed'))

    def test_duplicate_aliased_stale_or_foreign_sources_are_rejected(self):
        source=MorrCharacterWound(fatal_wound())
        initial=protection()
        protected=append_morr_mortality(initial,source)
        with self.assertRaises(ValueError):append_morr_mortality(protected,source)
        with self.assertRaises(ValueError):replace(initial,target_id='another')
        with self.assertRaises(ValueError):replace(initial,battle_id='another')
        with self.assertRaises(ValueError):replace(initial,prayer=replace(initial.prayer,
            source_request=replace(initial.prayer.source_request,id='borrowed')))
        with self.assertRaises(ValueError):append_morr_mortality(protected,initial.contact)
        forged=deepcopy(protected)
        object.__setattr__(forged,'dead',True)
        with self.assertRaises(TypeError):append_morr_mortality(forged,released(protected.current_contact))
        forged=deepcopy(source)
        object.__setattr__(forged.completion,'state',replace(forged.state,dead=False))
        with self.assertRaises(ValueError):append_morr_mortality(initial,forged)

    def test_nonfatal_completion_and_fake_healing_flags_are_not_mortality_evidence(self):
        self.assertFalse(MorrCharacterWound(fatal_wound(22)).fatal)
        body=fatal_wound(22).state
        with self.assertRaises(TypeError):MorrPotionHealing(('heal',1))
        proof=MorrPotionHealing(potion_recover(body,1))
        forged=deepcopy(proof)
        object.__setattr__(forged,'state',body)
        initial=protection(body)
        with self.assertRaises(ValueError):append_morr_mortality(initial,forged)
        with self.assertRaises(TypeError):replace(initial,entries=('cleared:all',))

    def test_paid_recover_does_not_refill_a_previously_observed_potion_stack(self):
        first=fatal_wound(22).state
        body=fatal_wound(22,first,'other:injury').state
        protected=append_morr_mortality(protection(body),MorrCriticalTest(fatal_critical(body)))
        healing=MorrPotionHealing(potion_recover(protected.state,1,item_id='actual:stack',quantity=1))
        after=append_morr_mortality(protected,healing)
        self.assertIsNone(healing.remaining_item)
        with self.assertRaisesRegex(ValueError,'refill'):
            append_morr_mortality(after,MorrPotionHealing(potion_recover(after.state,2,'another:recover',
                item_id='actual:stack',quantity=1)))
        actual_two=MorrPotionHealing(potion_recover(protected.state,1,item_id='actual:two',quantity=2))
        first_heal=append_morr_mortality(protected,actual_two)
        self.assertEqual(actual_two.remaining_item.quantity,1)
        final=append_morr_mortality(first_heal,MorrPotionHealing(potion_recover(first_heal.state,2,'last:recover',
            item_id='actual:two',quantity=1)))
        self.assertEqual(final.pending_causes,())

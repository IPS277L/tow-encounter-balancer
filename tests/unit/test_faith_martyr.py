"""C34B: one table obligation, source-complete ordered routing without RNG."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import pickle
from unittest import TestCase

from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_martyr_models import (
    MartyrProfileRecipient,MartyrTransferRequest,MartyrTransferResult,MartyrTransferHop,route_martyr_wound,
)
from towr.domain.faith_models import faith_access
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,CharacterWoundType,FixedWoundSelection,
    ProfileWoundRequest,ProfileNpcType,ProfileInjuryState,
    AdditionalProfileWound,WoundNegationOption,WoundRecord,WoundEntryId,WoundDiceModifier,
)
from towr.domain.talent_models import DeityId
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle
from towr.rules.injury_resolution import resolve_profile_wound


def prayer(caster,target,*,id='first',round=1,battle='battle'):
    return PrayerInstance('prayer:'+id,caster,battle,PrayerId.MARTYR,(target,),round,
        'turn:'+id,source=faith_access(faith_talents(2,deity=DeityId.SHALLYA)),
        activation_action_id='action:'+id)


def prepared(actor,*,champion=False,previous=0,hardy=False,dead=False):
    wounds=tuple(WoundRecord(index+1,WoundEntryId.SUPERFICIAL_INJURY,
        index+1,tuple(1 for _ in range(index+1)),effect_resolved=True) for index in range(previous))
    body=CharacterInjuryState(wounds,conditions=ConditionState(frozenset((Condition.DRAINED,))),dead=dead)
    request=CharacterWoundRequest('wound:'+actor,body,
        CharacterWoundType.CHAMPION if champion else CharacterWoundType.PLAYER,
        (WoundDiceModifier('RULE-TALENT-002:hardy',-1),) if hardy else (),
        base_dice=1)
    return CharacterWoundLifecycleRollRequest('roll:'+actor,actor,request)


def transfer(prayers=(),*,rolls=None,original=None,battle='battle'):
    if rolls is None:rolls=(prepared('A',previous=2),prepared('B',champion=True,previous=1,hardy=True),prepared('C'))
    original=rolls[0] if original is None else original
    return MartyrTransferRequest('incoming:wound',battle,original,prayers,rolls)


def profile_preparation(actor='B',*,kind=ProfileNpcType.MINION,previous=0,limit=None,negations=()):
    limit=(1 if kind is ProfileNpcType.MINION else 3) if limit is None else limit
    body=ProfileInjuryState(previous,limit,ConditionState(frozenset((Condition.DRAINED,))),
        defeated=previous>=limit)
    return MartyrProfileRecipient(actor,ProfileWoundRequest('profile-wound:'+actor,kind,body,
        negation_options=negations))


class RecordingD10:
    def __init__(self):self.calls=[]
    def randint(self,low,high):
        if (low,high)!=(1,10):raise AssertionError('only Wounds Table d10s are expected')
        self.calls.append((low,high))
        return 1


class FaithMartyrTests(TestCase):
    def test_profiles_receive_one_own_type_wound_without_table_or_fate(self):
        for kind in ProfileNpcType:
            with self.subTest(kind=kind):
                target=prepared('A',previous=2)
                own=profile_preparation(kind=kind)
                request=transfer((prayer('B','A'),),rolls=(target,own))
                result=route_martyr_wound(request)
                self.assertIs(result.preparation,own)
                self.assertEqual(result.original_cause_id,target.id)
                self.assertFalse(hasattr(result.preparation,'roll_request'))
                self.assertFalse(hasattr(result.preparation,'fate'))
                # This rule has no RNG argument and creates no Wounds Table
                # dice. W1/defeat ownership gets the genuine state change.
                actual=resolve_profile_wound(result.preparation.wound)
                self.assertEqual(actual.wounds_inflicted,1)
                self.assertEqual((actual.state_change.previous_wounds,actual.state_change.current_wounds),(0,1))
                self.assertEqual(actual.state.defeated,kind is ProfileNpcType.MINION)
                self.assertEqual(actual.state.conditions,own.wound.state.conditions)
                self.assertEqual(target.wound.state.wounds,request.original.wound.state.wounds)

    def test_profile_recipient_ends_chain_and_defeated_recipient_is_skipped(self):
        target=prepared('A')
        own=profile_preparation(kind=ProfileNpcType.BRUTE)
        other=prepared('C')
        bank=(prayer('B','A',id='first'),prayer('C','B',id='would-protect-profile'))
        result=route_martyr_wound(transfer(bank,rolls=(target,own,other)))
        self.assertEqual(result.target_id,'B')
        self.assertEqual(len(result.hops),1)
        self.assertIs(result.preparation,own)
        with self.assertRaises(ValueError):replace(result,preparation=prepared('B',champion=True))
        # The second Prayer never sees another future Wounds Table roll.
        dead=profile_preparation(previous=1)
        bank=(prayer('B','A',id='defeated'),prayer('C','A',id='available'))
        result=route_martyr_wound(transfer(bank,rolls=(target,dead,other)))
        self.assertEqual(result.target_id,'C')
        self.assertEqual(len(result.hops),1)

    def test_profile_uses_only_its_own_existing_ward_and_rejects_extra_attack_effects(self):
        own=profile_preparation(kind=ProfileNpcType.BRUTE,
            negations=(WoundNegationOption('RULE-TALENT-002:lady-near-miss'),))
        result=route_martyr_wound(transfer((prayer('B','A'),),rolls=(prepared('A'),own)))
        class OwnWard:
            def choose_profile_wound_negation(self,*,request,options):
                return options[0].rule_id
        resolved=resolve_profile_wound(result.preparation.wound,decisions=OwnWard())
        self.assertEqual(resolved.wounds_inflicted,0)
        self.assertEqual(resolved.wounds_negated,1)
        self.assertEqual(resolved.state,own.wound.state)
        for changes in ({'base_wounds':2},
                {'additional_wounds':(AdditionalProfileWound('other:attack',1),)},
                {'negation_options':(WoundNegationOption('RULE-FATE-003:near-miss'),)}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                replace(own,wound=replace(own.wound,**changes))
        forged=deepcopy(own)
        object.__setattr__(forged.wound,'base_wounds',2)
        with self.assertRaises(ValueError):transfer(rolls=(prepared('A'),forged))
        forged=deepcopy(own)
        object.__setattr__(forged.wound,'decapitation_cause',object())
        with self.assertRaisesRegex(ValueError,'Decapitation'):replace(forged)

    def test_one_redirect_uses_champions_own_full_preparation_before_real_roll(self):
        request=transfer((prayer('B','A'),))
        result=route_martyr_wound(request)
        self.assertEqual(result.target_id,'B')
        self.assertIs(result.preparation,request.recipient_rolls[1])
        self.assertIs(result.original_roll,request.original)
        self.assertEqual(result.original_cause_id,'roll:A')
        self.assertEqual(result.preparation.wound.subject_type,CharacterWoundType.CHAMPION)
        self.assertEqual(result.preparation.wound.base_dice,1)
        self.assertEqual(result.preparation.wound.dice_modifiers,(WoundDiceModifier('RULE-TALENT-002:hardy',-1),))
        self.assertEqual(result.preparation.wound.state,request.recipient_rolls[1].wound.state)
        self.assertEqual(request.original.wound.base_dice,1)
        # Routing itself accepts no RNG and executes no roll. Only the final
        # recipient's own lifecycle request is rolled, with its own Hardy.
        rng=RecordingD10()
        actual=roll_character_wound_lifecycle(result.preparation,rng)
        self.assertEqual(len(rng.calls),1)
        self.assertFalse(actual.near_miss_eligible)
        self.assertEqual(actual.source_request.target_id,'B')
        self.assertEqual(len(request.original.wound.state.wounds),2)

    def test_cycle_returns_one_obligation_to_a_without_repeating_a_source(self):
        first=prayer('B','A',id='B-protects-A')
        second=prayer('A','B',id='A-protects-B')
        request=transfer((first,second))
        result=route_martyr_wound(request)
        self.assertEqual(tuple((hop.previous_target_id,hop.target_id) for hop in result.hops),(('A','B'),('B','A')))
        self.assertEqual(result.preparation,request.original)
        self.assertEqual(tuple(hop.prayer for hop in result.hops),(first,second))
        self.assertEqual(result.target_id,'A')

    def test_after_a_cycle_a_later_independent_source_can_transfer_to_c(self):
        bank=(prayer('B','A',id='B'),prayer('A','B',id='A'),prayer('C','A',id='C'))
        result=route_martyr_wound(transfer(bank))
        self.assertEqual(result.target_id,'C')
        self.assertEqual(tuple(hop.target_id for hop in result.hops),('B','A','C'))
        self.assertEqual(len({hop.prayer.instance_id for hop in result.hops}),len(result.hops))

    def test_actual_bank_order_is_not_replaced_with_alphabetical_id_order(self):
        earlier=prayer('B','A',id='z-actually-earlier')
        later=prayer('C','A',id='a-actually-later')
        result=route_martyr_wound(transfer((earlier,later)))
        self.assertEqual(result.target_id,'B')
        self.assertEqual(tuple(hop.prayer for hop in result.hops),(earlier,))
        with self.assertRaisesRegex(ValueError,'activation order'):
            transfer((replace(earlier,activation_round=2),later))

    def test_no_source_and_known_dead_caster_do_not_invent_a_transfer(self):
        request=transfer()
        result=route_martyr_wound(request)
        self.assertEqual(result.hops,())
        self.assertIs(result.preparation,request.original)
        bank=(prayer('B','A',id='dead-B'),prayer('C','A',id='living-C'))
        rolls=(prepared('A'),prepared('B',champion=True,dead=True),prepared('C'))
        result=route_martyr_wound(transfer(bank,rolls=rolls))
        self.assertEqual(result.target_id,'C')
        self.assertEqual(len(result.hops),1)
        with self.assertRaisesRegex(ValueError,'already dead'):
            transfer(rolls=(prepared('A',dead=True),))

    def test_missing_recipient_is_an_explicit_source_error_and_original_remains_table_only(self):
        request=transfer((prayer('profile-minion','A'),))
        with self.assertRaisesRegex(ValueError,'own-type Wound preparation'):
            route_martyr_wound(request)
        profile=ProfileWoundRequest('profile',ProfileNpcType.MINION,ProfileInjuryState(0,1))
        with self.assertRaises(TypeError):transfer(original=profile)
        fixed=replace(prepared('A'),wound=replace(prepared('A').wound,
            fixed_entry=FixedWoundSelection(WoundEntryId.SUPERFICIAL_INJURY,1,'fixed:source')))
        with self.assertRaisesRegex(ValueError,'fixed Wound'):transfer(original=fixed,rolls=(fixed,))

    def test_rejects_duplicate_or_aliased_sources_and_changed_original(self):
        instance=prayer('B','A')
        for prayers in ((instance,instance),
                (instance,replace(instance,instance_id='aliased')),
                (replace(instance,battle_id='another'),)):
            with self.subTest(prayers=prayers),self.assertRaises(ValueError):transfer(prayers)
        for rolls in ((prepared('A'),prepared('A')),
                (prepared('A'),replace(prepared('B'),id='roll:A')),
                (prepared('A'),replace(prepared('B'),wound=replace(prepared('B').wound,id='wound:A')))):
            with self.subTest(rolls=rolls),self.assertRaises(ValueError):transfer(rolls=rolls)
        with self.assertRaisesRegex(ValueError,'unchanged prepared roll'):
            transfer(original=replace(prepared('A',previous=2),id='foreign:original'))
        with self.assertRaises(TypeError):replace(transfer(),recipient_rolls=list(transfer().recipient_rolls))

    def test_result_recomputes_hops_target_and_full_recipient_roll(self):
        request=transfer((prayer('B','A'),))
        result=route_martyr_wound(request)
        for changes in ({'hops':()},{'target_id':'C'},
                {'preparation':replace(result.preparation,wound=replace(result.preparation.wound,base_dice=9))}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):replace(result,**changes)
        with self.assertRaises(ValueError):replace(result.hops[0],target_id='C')
        forged=deepcopy(request)
        object.__setattr__(forged.original.wound,'dice_modifiers',list(forged.original.wound.dice_modifiers))
        with self.assertRaises(TypeError):route_martyr_wound(forged)
        forged_roll=deepcopy(result.preparation)
        object.__setattr__(forged_roll.wound,'subject_type','champion')
        with self.assertRaises(TypeError):replace(result,preparation=forged_roll)
        self.assertEqual(pickle.loads(pickle.dumps(result)),result)
        with self.assertRaises(FrozenInstanceError):result.target_id='changed'

"""Live Familiar magic uses actual sources, one table die, and normal Test caps."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_familiar_models import familiar_talent
from tests.support.talent_sources import free_talent
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,FamiliarPresence
from towr.domain.familiar_miscast_models import FamiliarMiscastReroll
from towr.domain.magic_models import MiscastRollRequest,WizardMagicState
from towr.domain.magic_willpower_models import MagicWillpowerPurpose
from towr.domain.pc_familiar_magic_models import (
    FamiliarMagicSource,PcFamiliarMiscastReroll,POISON_TONGUE_RULE_ID,
    familiar_dispel_test,validate_familiar_miscast,choose_familiar_miscast_die,
)
from towr.domain.talent_catalog import FamiliarEffect as E,TalentId
from towr.domain.test_models import TestProfile,TestRequest,DiceModifier
from towr.rules.miscast_resolution import resolve_miscast_roll
from towr.rules.test_resolution import resolve_test


def source(*,presence=FamiliarPresence.MANIFESTED,alive=True,owner='caster'):
    access=FamiliarAccess((free_talent(TalentId.WIZARD),
        familiar_talent(E.CHAOS_SINK,E.POISON_TONGUE,E.SKULKER,E.LINKED)))
    return FamiliarMagicSource(owner,access,FamiliarFacts('actual:familiar','gm:familiar',alive,presence,
        alive and presence is FamiliarPresence.MANIFESTED,False))


def roll(values=(10,9,1)):
    request=MiscastRollRequest('actual:table','actual:trigger','caster',2,1)
    state=WizardMagicState(miscast_dice=2)
    return request,state,resolve_miscast_roll(request,state,SequenceRandom(values))


class FamiliarMagicTests(TestCase):
    def test_poison_bonus_has_two_purposes_and_survives_each_live_presence(self):
        test=TestRequest('actual:test',TestProfile(2,5))
        original=deepcopy(test)
        for presence in FamiliarPresence:
            for purpose in (MagicWillpowerPurpose.COUNTERCASTING,MagicWillpowerPurpose.DISPELLING):
                with self.subTest(presence=presence,purpose=purpose):
                    prepared=familiar_dispel_test(source(presence=presence),test,purpose,ConditionState())
                    self.assertEqual(prepared.dice_modifiers,(DiceModifier(POISON_TONGUE_RULE_ID,1),))
                    self.assertEqual(resolve_test(prepared,SequenceRandom((1,1,1))).trace.rolled_dice,3)
            self.assertIs(familiar_dispel_test(source(presence=presence),test,
                MagicWillpowerPurpose.MAINTAINING,ConditionState()),test)
        self.assertEqual(test,original)

    def test_drained_death_caps_and_duplicate_application_are_not_bypassed(self):
        test=TestRequest('actual:cap',TestProfile(1,5),dice_modifiers=(DiceModifier('other',1),))
        added=familiar_dispel_test(source(),test,MagicWillpowerPurpose.DISPELLING,ConditionState())
        self.assertEqual(resolve_test(added,SequenceRandom((1,1))).trace.rolled_dice,2)
        for current,conditions in ((source(alive=False),ConditionState()),
                (source(),ConditionState(frozenset((Condition.DRAINED,))))):
            self.assertIs(familiar_dispel_test(current,test,MagicWillpowerPurpose.DISPELLING,conditions),test)
        with self.assertRaisesRegex(ValueError,'twice'):
            familiar_dispel_test(source(),added,MagicWillpowerPurpose.DISPELLING,ConditionState())

    def test_actual_bonus_die_can_be_rerolled_and_a_worse_new_result_is_kept(self):
        request,magic,original=roll()
        bound=PcFamiliarMiscastReroll(source(presence=FamiliarPresence.HIDDEN),
            FamiliarMiscastReroll(request,original,2,10))
        self.assertEqual(bound.reroll.result.roll_values,(10,9,10))
        self.assertEqual(bound.reroll.result.total,29)
        validate_familiar_miscast(bound.source,request,magic,bound.reroll.result,bound)
        self.assertEqual(bound.reroll.result.state.miscast_dice,2)
        self.assertEqual(replace(bound),bound)

    def test_reroll_binds_actual_owner_full_original_source_and_current_live_state(self):
        request,magic,original=roll()
        bound=PcFamiliarMiscastReroll(source(),FamiliarMiscastReroll(request,original,0,1))
        for current in (None,source(alive=False),source(owner='other'),
                replace(source(),facts=replace(source().facts,id='other:familiar'))):
            with self.subTest(current=current),self.assertRaisesRegex(ValueError,'borrowed'):
                validate_familiar_miscast(current,request,magic,bound.reroll.result,bound)
        with self.assertRaisesRegex(ValueError,'another owner'):
            PcFamiliarMiscastReroll(source(owner='other'),bound.reroll)
        with self.assertRaisesRegex(ValueError,'final result'):
            validate_familiar_miscast(bound.source,request,magic,original,bound)
        validate_familiar_miscast(None,request,magic,original,None)
        validate_familiar_miscast(source(),request,magic,original,None)

    def test_bounded_tactic_uses_only_original_values_and_can_decline(self):
        _,_,original=roll()
        self.assertEqual(choose_familiar_miscast_die(source(),original),0)
        self.assertIsNone(choose_familiar_miscast_die(source(alive=False),original))
        _,_,small=roll((5,5,5))
        self.assertIsNone(choose_familiar_miscast_die(source(),small))
        self.assertIsNone(choose_familiar_miscast_die(None,original))


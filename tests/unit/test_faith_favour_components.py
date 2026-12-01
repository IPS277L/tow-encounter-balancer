"""Literal Faith components with real acquisitions, held units and turn clocks."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_favour_models import (
    FaithFavourSource,SigmarFavourLedger,SigmarStaggerRecovery,
    FaithFavourTestPurpose,faith_favour_test,faith_favour_weapon_damage,
    ranald_falling_hazard,recover_sigmar_staggered,
    myrmidia_prevents_outnumbering,
)
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.test_models import TestRequest,TestProfile,QualityModifier,TestQuality,DiceModifier
from towr.domain.turn_models import (
    CombatRoundState,CombatSide,CombatTurnParticipant,CombatTurnStartRequest,
)
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponInventoryState,initial_weapon_inventory
from towr.domain.weapon_use_models import build_weapon_use
from towr.rules.turn_resolution import start_combat_turn


def favour(deity=DeityId.SIGMAR,*,active=True,actor='devout',battle='battle'):
    return FaithFavourSource(actor,battle,faith_talents(3,deity=deity),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:faith',active,1))


def clock(actor='devout',side=CombatSide.PLAYERS_AND_ALLIES):
    opposite=CombatSide.OPPOSITION if side is CombatSide.PLAYERS_AND_ALLIES else CombatSide.PLAYERS_AND_ALLIES
    source=CombatRoundState(1,(CombatTurnParticipant(actor,side),CombatTurnParticipant('other',opposite)),
        side_order=(side,opposite))
    return start_combat_turn(CombatTurnStartRequest('turn:start',source,actor)).state


def weapon(kind,*,actor='devout'):
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    grip=RangedWeaponHands.ONE_HANDED if kind is WeaponKind.FOOT_SPEAR else None
    inventory=initial_weapon_inventory(actor,initial_generated_weapons(kind,grip))
    return build_weapon_use(actor,inventory,inventory.items[0].id)


class FaithFavourComponentsTests(TestCase):
    def test_myrmidia_held_shield_prevents_outnumbering_without_a_protection_test(self):
        from towr.domain.faith_observance_models import (
            FaithObservanceLedger,FaithObservanceEvent,FaithObservanceKind,
        )
        for actor in ('pc','npc'):
            source=FaithObservanceLedger(favour(DeityId.MYRMIDIA,actor=actor))
            shield=WeaponInventoryState(shield_hand=WeaponGrip.RIGHT)
            with self.subTest(actor=actor):
                self.assertTrue(myrmidia_prevents_outnumbering(source,actor,shield,(WeaponGrip.RIGHT,)))
                self.assertFalse(myrmidia_prevents_outnumbering(source,actor,shield,(WeaponGrip.LEFT,)))
                self.assertFalse(myrmidia_prevents_outnumbering(source,actor,shield,()))
                self.assertFalse(myrmidia_prevents_outnumbering(source,actor,replace(shield,shield_hand=None),
                    (WeaponGrip.LEFT,WeaponGrip.RIGHT)))
                breach=FaithObservanceEvent('breach',actor,'battle',FaithObservanceKind.BREACH,'act')
                suspended=replace(source,entries=(breach,))
                self.assertFalse(myrmidia_prevents_outnumbering(suspended,actor,shield,(WeaponGrip.RIGHT,)))
                with self.assertRaises(ValueError):
                    myrmidia_prevents_outnumbering(source,'foreign',shield,(WeaponGrip.RIGHT,))
                for hands in (True,[WeaponGrip.RIGHT],(WeaponGrip.BOTH,),(WeaponGrip.RIGHT,WeaponGrip.RIGHT)):
                    with self.assertRaises(TypeError):
                        myrmidia_prevents_outnumbering(source,actor,shield,hands)
        other=FaithObservanceLedger(favour(DeityId.SIGMAR))
        self.assertFalse(myrmidia_prevents_outnumbering(other,'devout',shield,(WeaponGrip.RIGHT,)))
        with self.assertRaises(TypeError):
            myrmidia_prevents_outnumbering(True,'devout',shield,(WeaponGrip.RIGHT,))

    def test_taal_and_shallya_only_make_qualifying_actual_tests_glorious(self):
        test=TestRequest('actual:test',TestProfile(3,5),dice_modifiers=(DiceModifier('scene:rain',-1),),
            quality_modifiers=(QualityModifier('injury:rib',TestQuality.GRIM),))
        for purpose in FaithFavourTestPurpose:
            for deity in (DeityId.TAAL,DeityId.SHALLYA,DeityId.SIGMAR):
                with self.subTest(purpose=purpose,deity=deity):
                    expected=(deity is DeityId.TAAL and purpose in (
                        FaithFavourTestPurpose.HUNT,FaithFavourTestPurpose.TRACK,FaithFavourTestPurpose.WILDERNESS_STEALTH)
                        or deity is DeityId.SHALLYA and purpose in (
                        FaithFavourTestPurpose.IDENTIFY_INJURY_OR_ILLNESS,
                        FaithFavourTestPurpose.TREAT_INJURY_OR_ILLNESS,
                        FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS))
                    source=favour(deity)
                    actual=faith_favour_test(source,test,purpose,ConditionState())
                    self.assertEqual(actual.profile,test.profile)
                    self.assertEqual(actual.dice_modifiers,test.dice_modifiers)
                    self.assertEqual(actual.quality_modifiers[0],test.quality_modifiers[0])
                    self.assertEqual(any(q.quality is TestQuality.GLORIOUS for q in actual.quality_modifiers),expected)
                    self.assertIs(faith_favour_test(source,actual,purpose,ConditionState()),actual)
                    self.assertIs(faith_favour_test(source,test,purpose,
                        ConditionState(frozenset((Condition.DRAINED,)))),test)
                    self.assertIs(faith_favour_test(favour(deity,active=False),test,purpose,ConditionState()),test)
        with self.assertRaises(TypeError):faith_favour_test(favour(),test,'hunt',ConditionState())

    def test_damage_uses_actual_primary_hammer_or_spear_without_making_it_magical(self):
        for deity,kinds in ((DeityId.SIGMAR,(WeaponKind.WARHAMMER,WeaponKind.GREATHAMMER,WeaponKind.GROTARGGS_HAMMER)),
                (DeityId.MYRMIDIA,(WeaponKind.FOOT_SPEAR,WeaponKind.CAVALRY_SPEAR,
                    WeaponKind.THROWING_SPEAR,WeaponKind.UNWAVERING_SPEAR))):
            source=favour(deity)
            for kind in kinds:
                with self.subTest(deity=deity,kind=kind):
                    modifiers=faith_favour_weapon_damage(source,weapon(kind))
                    self.assertEqual(tuple(m.amount for m in modifiers),(1,))
                    self.assertFalse(modifiers[0].magical_source)
            self.assertEqual(faith_favour_weapon_damage(source,weapon(WeaponKind.SWORD)),())
            self.assertEqual(faith_favour_weapon_damage(favour(deity,active=False),weapon(kinds[0])),())
        self.assertEqual(faith_favour_weapon_damage(favour(DeityId.ULRIC),weapon(WeaponKind.WARHAMMER)),())
        with self.assertRaises(ValueError):
            faith_favour_weapon_damage(favour(),weapon(WeaponKind.WARHAMMER,actor='borrowed'))

    def test_morr_damage_requires_confirmed_undead_and_an_actual_wielded_weapon(self):
        source=favour(DeityId.MORR)
        for kind in (WeaponKind.SWORD,WeaponKind.WARHAMMER,WeaponKind.PISTOL):
            use=weapon(kind)
            with self.subTest(kind=kind):
                modifiers=faith_favour_weapon_damage(source,use,target_undead=True)
                self.assertEqual(tuple((value.rule_id,value.amount,value.magical_source) for value in modifiers),
                    (('RULE-FAITH-003:morr-undead-damage',1,False),))
                self.assertEqual(faith_favour_weapon_damage(source,use),())
                self.assertEqual(faith_favour_weapon_damage(source,use,target_undead=False),())
                self.assertEqual(faith_favour_weapon_damage(favour(DeityId.MORR,active=False),use,
                    target_undead=True),())
        inventory=weapon(WeaponKind.SWORD).inventory
        unarmed=build_weapon_use('devout',inventory,None)
        self.assertEqual(faith_favour_weapon_damage(source,unarmed,target_undead=True),())
        with self.assertRaises(ValueError):
            faith_favour_weapon_damage(source,weapon(WeaponKind.SWORD,actor='other'),target_undead=True)
        for value in (0,1,None,'true'):
            with self.subTest(value=value),self.assertRaises(TypeError):
                faith_favour_weapon_damage(source,weapon(WeaponKind.SWORD),target_undead=value)

    def test_morr_damage_does_not_count_two_held_weapons_twice_or_change_other_deities(self):
        from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation
        inventory=initial_weapon_inventory('devout',(
            WeaponItemSource('sword',WeaponKind.SWORD,WeaponItemLocation.HELD,WeaponGrip.LEFT),
            WeaponItemSource('dagger',WeaponKind.DAGGER,WeaponItemLocation.HELD,WeaponGrip.RIGHT)))
        primary,secondary=inventory.items
        use=build_weapon_use('devout',inventory,primary.id,(secondary.id,))
        self.assertEqual(tuple(value.amount for value in faith_favour_weapon_damage(favour(DeityId.MORR),
            use,target_undead=True)),(1,))
        for deity,kind in ((DeityId.SIGMAR,WeaponKind.WARHAMMER),(DeityId.MYRMIDIA,WeaponKind.FOOT_SPEAR)):
            source=favour(deity);held=weapon(kind)
            self.assertEqual(faith_favour_weapon_damage(source,held,target_undead=True),
                faith_favour_weapon_damage(source,held))

    def test_repreparation_removes_only_stale_own_glorious(self):
        from towr.domain.test_models import QualityModifierSource,FATE_GLORIOUS_RULE_ID
        original=TestRequest('actual:medicine',TestProfile(3,5),quality_modifiers=(
            QualityModifier('other:grim',TestQuality.GRIM),
            QualityModifier('other:glorious',TestQuality.GLORIOUS)))
        purpose=FaithFavourTestPurpose.TREAT_INJURY_OR_ILLNESS
        source=favour(DeityId.SHALLYA)
        prepared=faith_favour_test(source,original,purpose,ConditionState())
        self.assertEqual(len(prepared.quality_modifiers),3)
        for current,task,conditions in ((source,purpose,ConditionState(frozenset((Condition.DRAINED,)))),
                (favour(DeityId.SHALLYA,active=False),purpose,ConditionState()),
                (source,FaithFavourTestPurpose.HUNT,ConditionState())):
            with self.subTest(source=current,task=task,conditions=conditions):
                after=faith_favour_test(current,prepared,task,conditions)
                self.assertEqual(after,original)
        fate=TestRequest('actual:fate',TestProfile(3,5),quality_modifiers=(
            QualityModifier(FATE_GLORIOUS_RULE_ID,TestQuality.GLORIOUS,source=QualityModifierSource.FATE,
                source_id='actual:fate-spend'),))
        self.assertIs(faith_favour_test(source,fate,purpose,ConditionState(frozenset((Condition.DRAINED,)))),fate)
        self.assertIs(faith_favour_test(source,fate,purpose,ConditionState()),fate)

    def test_offhand_hammer_does_not_add_a_second_primary_damage_bonus(self):
        from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation
        inventory=initial_weapon_inventory('devout',(
            WeaponItemSource('sword',WeaponKind.SWORD,WeaponItemLocation.HELD,WeaponGrip.LEFT),
            WeaponItemSource('hammer',WeaponKind.WARHAMMER,WeaponItemLocation.HELD,WeaponGrip.RIGHT)))
        primary,secondary=inventory.items
        sword=build_weapon_use('devout',inventory,primary.id,(secondary.id,))
        hammer=build_weapon_use('devout',inventory,secondary.id,(primary.id,))
        self.assertEqual(faith_favour_weapon_damage(favour(),sword),())
        self.assertEqual(tuple(m.amount for m in faith_favour_weapon_damage(favour(),hammer)),(1,))

    def test_ranald_uses_the_accepted_floor_rounding_only_with_active_favour(self):
        for hazard,expected in ((0,0),(1,0),(2,1),(5,2),(10,5)):
            with self.subTest(hazard=hazard):
                self.assertEqual(ranald_falling_hazard(favour(DeityId.RANALD),hazard),expected)
                self.assertEqual(ranald_falling_hazard(favour(DeityId.RANALD,active=False),hazard),hazard)
                self.assertEqual(ranald_falling_hazard(favour(),hazard),hazard)
        for bad in (True,-1,1.5,'5'):
            with self.assertRaises(TypeError):ranald_falling_hazard(favour(DeityId.RANALD),bad)

    def test_sigmar_recovers_once_on_own_turn_for_either_side_without_spending_action(self):
        conditions=ConditionState(frozenset((Condition.STAGGERED,Condition.DRAINED,Condition.BLINDED)))
        for side in CombatSide:
            with self.subTest(side=side):
                before=SigmarFavourLedger(favour())
                round_state=clock(side=side)
                after=recover_sigmar_staggered(before,round_state,conditions)
                self.assertEqual(after.use.round_state,round_state)
                self.assertEqual(after.use.round_state.active_turn.action_slots,())
                self.assertEqual(after.use.conditions,conditions.without_condition(Condition.STAGGERED))
                self.assertEqual(after.use.source.access.available_miracles,0)
                self.assertIs(recover_sigmar_staggered(after,round_state,conditions),after)
                self.assertIsNone(before.use)
                self.assertEqual(pickle.loads(pickle.dumps(after)),after)

    def test_unavailable_recovery_keeps_the_battle_use_and_ongoing_causes(self):
        before=SigmarFavourLedger(favour())
        conditions=ConditionState(frozenset((Condition.STAGGERED,Condition.DRAINED)))
        for causes in (('ongoing:wound',),('ongoing:wound','ongoing:magic')):
            self.assertIs(recover_sigmar_staggered(before,clock(),conditions,
                ongoing_staggered_sources=causes),before)
        self.assertIs(recover_sigmar_staggered(before,clock(),ConditionState()),before)
        suspended=SigmarFavourLedger(favour(active=False))
        self.assertIs(recover_sigmar_staggered(suspended,clock(),conditions),suspended)
        self.assertEqual(suspended.source.access,before.source.access)
        with self.assertRaises(ValueError):recover_sigmar_staggered(before,clock('not-owner'),conditions)
        with self.assertRaises(ValueError):recover_sigmar_staggered(before,clock(),conditions,
            ongoing_staggered_sources=('same','same'))

    def test_ledger_rejects_receipt_from_another_actor_battle_or_source(self):
        before=SigmarFavourLedger(favour())
        conditions=ConditionState(frozenset((Condition.STAGGERED,)))
        receipt=recover_sigmar_staggered(before,clock(),conditions).use
        for source in (favour(actor='other'),favour(battle='other'),favour(active=False)):
            with self.subTest(source=source),self.assertRaises(ValueError):
                SigmarFavourLedger(source,receipt)
        forged=deepcopy(receipt)
        object.__setattr__(forged,'conditions',conditions)
        with self.assertRaises(ValueError):SigmarFavourLedger(before.source,forged)
        with self.assertRaises(ValueError):SigmarStaggerRecovery(favour(),clock(),ConditionState())

    def test_no_favour_without_actual_source_or_when_cached_entitlement_is_forged(self):
        with self.assertRaises(ValueError):
            FaithFavourSource('devout','battle',(),TalentOwnerFacts(),FaithBattleSource('gm',True,0))
        forged=deepcopy(favour())
        object.__setattr__(forged.access,'deity',DeityId.MYRMIDIA)
        with self.assertRaises(ValueError):faith_favour_weapon_damage(forged,weapon(WeaponKind.WARHAMMER))

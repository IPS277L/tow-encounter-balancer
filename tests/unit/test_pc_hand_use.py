"""Real native PC, Champion and profile hands without equipment preparation."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_shield_scenarios import make_pc_shield_scenario
from tests.unit.test_c24_medical_effective_consumers import _source,_wounded_state,_suppress
from towr.domain.condition_models import Condition
from towr.domain.injury_models import (
    CharacterInjuryState,WoundRecord,WoundEntryId,WoundRestrictionEffect,WoundRestriction,
    WoundConditionEffect,WoundEffectDuration,
)
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_hand_use_models import pc_actor_usable_hands,pc_actor_free_hands,pc_injury_after_hand_use
from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_npc_champion_models import npc_champion_updates
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.turn_models import CombatActionKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation


def injured_hands_state(*,npc=False,two=False):
    state,_,target,_=_wounded_state(npc=npc)
    count=2 if two else 1
    wounds=tuple(WoundRecord(index,WoundEntryId.SMASHED_HAND,12,(10,2),effect_resolved=True)
        for index in range(1,count+1))
    injury=CharacterInjuryState(wounds,active_wound_effects=tuple(WoundRestrictionEffect(index,
        WoundRestriction.USING_INJURED_HAND_CAUSES_CRITICAL,WoundEffectDuration.UNTIL_HEALED)
        for index in range(1,count+1)))
    facts=tuple(PcBodyFact(PcBodyFactKind.INJURED_HAND,index,side)
        for index,side in enumerate((PcWeaponHand.LEFT,PcWeaponHand.RIGHT)[:count],1))
    if npc:state=replace(state,**npc_champion_updates(state,target,injury=injury,body_facts=facts))
    else:state=replace(state,party=tuple(replace(row,injury=injury,body_facts=facts)
        if row.actor_id==target else row for row in state.party))
    return state,target


class PcHandUseTests(TestCase):
    def test_music_uses_actual_champion_anatomy_and_current_suppression(self):
        from towr.domain.pc_battlefield_musician_models import musician_usable_hands
        state,medic,target,_=_wounded_state(npc=True)
        self.assertEqual(musician_usable_hands(state,target),(WeaponGrip.LEFT,))
        final,_=_suppress(state,medic,target)
        self.assertEqual(musician_usable_hands(final,target),(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertFalse(pc_actor_injury(final,target).wounds[0].healed)

    def test_one_handed_weapon_and_shield_occupy_both_hands_without_drops(self):
        state=initial_pc_melee_state(make_pc_shield_scenario())
        before=state.participant('pc')
        self.assertEqual(pc_actor_usable_hands(state,'pc'),(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertEqual(pc_actor_free_hands(state,'pc'),())
        self.assertIs(state.participant('pc'),before)
        self.assertEqual(state.history,())

    def test_one_and_two_handed_weapon_occupancy_is_real(self):
        one=initial_pc_melee_state(make_pc_melee_scenario(weapon=PcMeleeWeapon.SWORD))
        both=initial_pc_melee_state(make_pc_melee_scenario(weapon=PcMeleeWeapon.GREATAXE))
        self.assertEqual(pc_actor_free_hands(one,'pc'),(WeaponGrip.RIGHT,))
        self.assertEqual(pc_actor_free_hands(both,'pc'),())

    def test_held_medical_kit_is_occupied_but_can_actually_be_used(self):
        source=make_pc_melee_scenario(weapon=PcMeleeWeapon.SWORD)
        member=source.party[0]
        kit=ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.HELD,WeaponGrip.RIGHT)
        source=replace(source,party=(replace(member,pc=replace(member.pc,tools=(kit,))),))
        state=initial_pc_melee_state(source)
        self.assertEqual(pc_actor_free_hands(state,'pc'),())
        self.assertEqual(pc_injury_after_hand_use(state,'pc',CombatActionKind.RECOVER,(WeaponGrip.RIGHT,)),
            state.participant('pc').injury)
        self.assertIs(state.participant('pc').tool_inventory.items[0].location,WeaponItemLocation.HELD)

    def test_profile_has_real_two_hands_and_no_character_critical_prices(self):
        state=initial_pc_melee_state(make_pc_melee_scenario())
        raw=pc_actor_injury(state,'minion1')
        self.assertEqual(pc_actor_usable_hands(state,'minion1'),(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertEqual(pc_actor_free_hands(state,'minion1'),(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertIs(pc_injury_after_hand_use(state,'minion1',None,(WeaponGrip.LEFT,WeaponGrip.RIGHT)),raw)

    def test_generated_profile_counts_held_kit_and_weapon_without_a_tool_exemption(self):
        source=_source()
        medic=source.enemies[0].definition.generated_components
        held_kit=replace(medic.tools[0],initial_location=WeaponItemLocation.HELD,initial_grip=WeaponGrip.RIGHT)
        medic=replace(medic,tools=(held_kit,))
        source=replace(source,enemies=(medic.participant('minion1'),source.enemies[1]))
        state=initial_pc_melee_state(source)
        self.assertEqual(pc_actor_usable_hands(state,'minion1'),(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertEqual(pc_actor_free_hands(state,'minion1'),())
        self.assertIs(pc_injury_after_hand_use(state,'minion1',CombatActionKind.RECOVER,(WeaponGrip.RIGHT,)),
            state.enemy('minion1').state.injury)
        self.assertIs(state.enemy('minion1').state.tool_inventory.items[0].location,WeaponItemLocation.HELD)

    def test_pc_and_champion_unusable_arm_is_not_an_available_hand(self):
        for npc in (False,True):
            with self.subTest(npc=npc):
                state,_,target,_=_wounded_state(npc=npc)
                self.assertEqual(pc_actor_usable_hands(state,target),(WeaponGrip.LEFT,))
                with self.assertRaises(ValueError):
                    pc_injury_after_hand_use(state,target,CombatActionKind.IMPROVISE,(WeaponGrip.RIGHT,))

    def test_actual_paid_suppression_restores_anatomy_without_healing_or_source_loss(self):
        for npc in (False,True):
            with self.subTest(npc=npc):
                state,medic,target,_=_wounded_state(npc=npc)
                final,proof=_suppress(state,medic,target)
                raw=pc_actor_injury(final,target)
                history=final.history
                self.assertEqual(pc_actor_usable_hands(final,target),(WeaponGrip.LEFT,WeaponGrip.RIGHT))
                after=pc_injury_after_hand_use(final,target,CombatActionKind.RECOVER,(WeaponGrip.RIGHT,))
                self.assertEqual(after,raw)
                self.assertFalse(after.wounds[0].healed)
                self.assertTrue(after.wounds[0].treated)
                self.assertEqual(final.history,history)
                self.assertIn(proof,history)
                self.assertTrue(proof.result.suppression.suppressed_effects)

    def test_lost_arm_stays_unusable_after_actual_suppression(self):
        state,medic,target,_=_wounded_state(permanent=True)
        final,_=_suppress(state,medic,target)
        self.assertEqual(pc_actor_usable_hands(final,target),(WeaponGrip.RIGHT,))
        with self.assertRaises(ValueError):
            pc_injury_after_hand_use(final,target,None,(WeaponGrip.LEFT,))

    def test_one_injured_hand_prices_only_that_actual_hand(self):
        for npc in (False,True):
            with self.subTest(npc=npc):
                state,target=injured_hands_state(npc=npc)
                raw=pc_actor_injury(state,target)
                healthy=pc_injury_after_hand_use(state,target,CombatActionKind.IMPROVISE,(WeaponGrip.RIGHT,))
                self.assertEqual(healthy,raw)
                after=pc_injury_after_hand_use(state,target,CombatActionKind.IMPROVISE,(WeaponGrip.LEFT,))
                expected=WoundConditionEffect(1,Condition.CRITICALLY_INJURED,WoundEffectDuration.UNTIL_TREATED)
                self.assertEqual(after.active_wound_effects,(*raw.active_wound_effects,expected))
                self.assertTrue(after.conditions.has(Condition.CRITICALLY_INJURED))
                self.assertEqual(after.wounds,raw.wounds)
                self.assertFalse(raw.conditions.has(Condition.CRITICALLY_INJURED))

    def test_both_injured_hands_preserve_two_independent_prices(self):
        state,target=injured_hands_state(two=True)
        raw=pc_actor_injury(state,target)
        after=pc_injury_after_hand_use(state,target,None,(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        prices=tuple(effect for effect in after.active_wound_effects
            if type(effect) is WoundConditionEffect and effect.condition is Condition.CRITICALLY_INJURED)
        self.assertEqual(prices,(WoundConditionEffect(1,Condition.CRITICALLY_INJURED,WoundEffectDuration.UNTIL_TREATED),
            WoundConditionEffect(2,Condition.CRITICALLY_INJURED,WoundEffectDuration.UNTIL_TREATED)))
        self.assertEqual(after.wounds,raw.wounds)

    def test_incidental_use_preserves_ordinary_action_prices_without_becoming_recover(self):
        state=initial_pc_melee_state(make_pc_melee_scenario(weapon=PcMeleeWeapon.SWORD))
        raw=CharacterInjuryState((WoundRecord(1,WoundEntryId.SCARRING_STRIKE,15,(10,5),effect_resolved=True),),
            active_wound_effects=(WoundRestrictionEffect(1,WoundRestriction.NON_RECOVER_ACTION_CAUSES_CRITICAL,
                WoundEffectDuration.UNTIL_TREATED),))
        state=replace(state,party=(replace(state.party[0],injury=raw),))
        self.assertEqual(pc_injury_after_hand_use(state,'pc',CombatActionKind.RECOVER,()),raw)
        for action in (CombatActionKind.IMPROVISE,None):
            with self.subTest(action=action):
                after=pc_injury_after_hand_use(state,'pc',action,(WeaponGrip.LEFT,))
                self.assertEqual(after.active_wound_effects,(*raw.active_wound_effects,
                    WoundConditionEffect(1,Condition.CRITICALLY_INJURED,WoundEffectDuration.UNTIL_TREATED)))
                self.assertEqual(after.wounds,raw.wounds)
                self.assertFalse(after.wounds[0].treated)
        self.assertEqual(state.history,())

    def test_rejects_foreign_actor_untyped_actions_and_nonindividual_or_duplicate_hands(self):
        state=initial_pc_melee_state(make_pc_melee_scenario())
        for query in (pc_actor_usable_hands,pc_actor_free_hands):
            with self.assertRaises(ValueError):query(state,'foreign')
        for hands in ([WeaponGrip.LEFT],('left',),(WeaponGrip.BOTH,),
                (WeaponGrip.LEFT,WeaponGrip.LEFT)):
            with self.subTest(hands=hands),self.assertRaises((TypeError,ValueError)):
                pc_injury_after_hand_use(state,'pc',None,hands)
        with self.assertRaises(TypeError):pc_injury_after_hand_use(state,'pc','recover',())
        with self.assertRaises(ValueError):pc_injury_after_hand_use(state,'foreign',None,())

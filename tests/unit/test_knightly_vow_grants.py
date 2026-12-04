from dataclasses import replace
from unittest import TestCase

from tests.support.talent_sources import free_talent
from towr.domain.attack_models import DamageImpactSpec,DamageProfile,DamageModifier,ResilienceProfile,effective_damage_modifiers
from towr.domain.condition_models import Condition,ConditionState,ConditionApplicationRequest,EffectClassification
from towr.domain.lady_blessing_models import LadyBlessingState,LadyOathDecision,OathDecisionKind,record_lady_oath_decision,record_lady_wound_negation,begin_lady_blessing_battle
from towr.domain.pc_oath_models import _initial_oath_actor
from towr.domain.oath_context_models import OathBattleContext
from towr.domain.talent_catalog import TalentId,TalentOrigin
from towr.domain.talent_vow_models import characteristic_maxima,initial_vow_conditions,vow_magical_impact,honour_source_talents,questing_lance_forbidden
from towr.rules.condition_effect_resolution import resolve_condition_application


class KnightlyVowGrantTests(TestCase):
    def test_lance_restriction_reads_actual_weapon_and_grail_supersedes_it(self):
        from tests.integration.test_knightly_vows_native import vow_source
        from towr.domain.pc_melee_models import PcMeleeWeapon
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.weapon_use_models import build_weapon_use
        from towr.domain.pc_oath_models import oath_allows_attack
        from towr.domain.test_models import Skill
        for grail in (False,True):
            source=vow_source(grail=grail)
            member=source.party[0]
            source=replace(source,party=(replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.LANCE)),))
            state=initial_pc_melee_state(source)
            inventory=state.participant('pc1').weapon_inventory
            use=build_weapon_use('pc1',inventory,inventory.active.id)
            self.assertEqual(oath_allows_attack(state,'pc1',Skill.MELEE,weapon_use=use),grail)
            self.assertTrue(oath_allows_attack(state,'pc1',Skill.MELEE))

    def test_grail_rider_does_not_make_an_actual_mount_attack_magical(self):
        from tests.integration.test_knightly_vows_native import vow_source
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_mount_attack_models import prepare_pc_mounted_attack
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source=vow_source()
        source=replace(source,party=(replace(source.party[0],mount=CombatMount.HORSE),),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG),
            facts=replace(source.facts,unmounted=False,can_leave_zone=True))
        state=initial_pc_melee_state(source)
        kernel,_=prepare_pc_mounted_attack(state,'pc1','minion1','actual:mount')
        self.assertIsNone(kernel.attack.magical_attack_talent)
        self.assertFalse(kernel.attack.impact_spec.magical_source)
    def test_native_bodies_reject_lost_grafted_or_other_acquisition_immunity(self):
        from tests.integration.test_knightly_vows_native import vow_source
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        state=initial_pc_melee_state(vow_source())
        member=state.party[0]
        lost=replace(member,injury=replace(member.injury,conditions=ConditionState(member.injury.conditions.conditions)))
        with self.assertRaisesRegex(ValueError,'immunity'):
            replace(state,party=(lost,))
        other=initial_pc_melee_state(automatic_source(pc_count=1,enemy_count=1))
        plain=other.party[0]
        grafted=replace(plain,injury=replace(plain.injury,conditions=member.injury.conditions))
        with self.assertRaisesRegex(ValueError,'immunity'):
            replace(other,party=(grafted,))
        enemy=other.enemies[0]
        grafted_enemy=replace(enemy,state=replace(enemy.state,injury=replace(enemy.state.injury,
            conditions=member.injury.conditions)))
        with self.assertRaisesRegex(ValueError,'immunity'):
            replace(other,enemies=(grafted_enemy,))
    def test_exact_immunity_blocks_unclassified_and_psychological_but_preserves_staggered(self):
        talents=tuple(free_talent(t) for t in (TalentId.GRAIL_VOW,TalentId.QUESTING_VOW))
        state=initial_vow_conditions(ConditionState(),talents)
        for condition in (Condition.BROKEN,Condition.DISTRACTED):
            for classification in (EffectClassification.UNCLASSIFIED,EffectClassification.PSYCHOLOGICAL):
                result=resolve_condition_application(ConditionApplicationRequest('gain',state,condition,'cause',classification))
                self.assertTrue(result.blocked)
                self.assertEqual(result.state,state)
                self.assertIsNotNone(result.blocked_by_rule_id)
        self.assertTrue(state.with_condition(Condition.STAGGERED).has(Condition.STAGGERED))
        self.assertEqual(state.replacing((Condition.BROKEN,Condition.STAGGERED)).immunities,state.immunities)
        self.assertFalse(state.with_condition(Condition.BROKEN).has(Condition.BROKEN))
        with self.assertRaises(ValueError):
            initial_vow_conditions(state,(free_talent(TalentId.QUESTING_VOW),))

    def test_all_eight_maxima_are_derived_from_actual_origin_and_grail(self):
        grail=free_talent(TalentId.GRAIL_VOW)
        for origin,expected in ((TalentOrigin.HUMAN,(8,)*8),
                (TalentOrigin.DWARF,(9,8,8,9,7,7,8,7)),
                (TalentOrigin.HIGH_ELF,(9,9,8,6,9,9,9,8)),
                (TalentOrigin.HALFLING,(7,8,6,6,8,9,8,9))):
            actual=characteristic_maxima(origin,(grail,))
            self.assertEqual(actual.values,expected)
            self.assertEqual(actual.grail_source,grail)
            self.assertEqual(tuple(n+2 for n in characteristic_maxima(origin).values),expected)
        self.assertIsNone(characteristic_maxima(TalentOrigin.OGRE,(grail,)))

    def test_permanent_lady_never_fabricates_prayer_and_retains_oath_bar_and_once(self):
        grail=free_talent(TalentId.GRAIL_VOW)
        lady=LadyBlessingState('knight',grail,'battle',grail_source=grail)
        self.assertTrue(lady.available)
        self.assertEqual(lady.prayers,())
        spent=record_lady_wound_negation(lady,'wound')
        self.assertFalse(spent.available)
        self.assertTrue(spent.permanent_available)
        barred=record_lady_oath_decision(spent,LadyOathDecision('breach','knight',OathDecisionKind.BREACH))
        self.assertFalse(barred.permanent_available)
        restored=record_lady_oath_decision(barred,LadyOathDecision('penance','knight',OathDecisionKind.PENANCE_APPROVED))
        self.assertTrue(restored.permanent_available)
        self.assertFalse(restored.available)
        self.assertTrue(begin_lady_blessing_battle(restored,'next-battle').available)

    def test_implied_oath_is_one_actual_source_and_grail_replaces_only_quest_duties(self):
        quest,grail=(free_talent(t) for t in (TalentId.QUESTING_VOW,TalentId.GRAIL_VOW))
        owner=_initial_oath_actor('knight',(quest,grail),OathBattleContext('gm',True),'battle','session')
        self.assertEqual(owner.honour.talent,grail)
        self.assertEqual(owner.honour.obligations,(grail,))
        self.assertEqual(owner.questing_source,quest)
        self.assertEqual(owner.lady.grail_source,grail)
        self.assertTrue(questing_lance_forbidden((quest,)))
        self.assertFalse(questing_lance_forbidden((quest,grail)))

    def test_magical_whole_attack_preserves_contributor_source_and_original_item_effect(self):
        grail=free_talent(TalentId.GRAIL_VOW)
        impact=DamageImpactSpec(DamageProfile(4),ResilienceProfile(4),
            damage_modifiers=(DamageModifier('axe:armour',1,armour_specific=True),))
        actual=vow_magical_impact(impact,(grail,))
        self.assertTrue(actual.magical_source)
        self.assertEqual(actual.magical_attack_talent,grail)
        self.assertTrue(actual.damage_modifiers[0].magical_source)
        self.assertFalse(impact.magical_source)
        self.assertFalse(impact.damage_modifiers[0].magical_source)

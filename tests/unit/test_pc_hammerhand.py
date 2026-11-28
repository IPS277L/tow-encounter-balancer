"""PG1.4 VIII163 / GM1.1 VII128 Hammerhand at real preparation boundaries.

The native lifetime selector is supplied explicitly here; these tests do not
invent a historical Casting Test or claim an end-to-end native cast journal.
"""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_brawn_weapon_execution import scene
from tests.unit.test_c25_allied_npc_native import allied_source
from towr.domain.armour_models import ArmourLoadout
from towr.domain.attack_models import ConditionImpactSpec, DamageImpactSpec, ResilienceProfile,ImpactOutcome
from towr.domain.brawn_impact_models import BrawnAttackEffect, BrawnDisplacementImpactSpec
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.magic_models import SpellEffectApplicationRequest
from towr.domain.pc_hammerhand_models import hammerhand_impact, selected_hammerhand_effect,hammerhand_cast_value
from towr.domain.pc_melee_models import PcMeleeWeapon
from towr.domain.pc_melee_result_models import initial_pc_melee_state, build_pc_melee_attack
from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent,build_pc_attack_weapon_intent
from towr.domain.pc_npc_weapon_inventory import _utility
from towr.domain.pc_ranged_advice import pc_attack_value
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn
from towr.rules.attack_resolution import resolve_attack


class Ones:
    def randint(self,low,high):
        if (low,high)!=(1,10):raise AssertionError('expected d10')
        return 1


def effect(actor='pc', potency=3):
    return SpellEffectApplicationRequest('actual:hammerhand:effect:'+actor,
        'actual:hammerhand:cast:'+actor,actor,'RULE-SPELL:hammerhand','battle_magic',
        actor,potency,'RULE-MAGIC-005:spell-targets')


def boundary(actor='pc', *, allied=False, player=PcMeleeWeapon.UNARMED):
    if allied:
        ally=GeneratedNpc(2,3,3,2,4,4,(),ArmourLoadout(),defence=4,brawn=4,endurance=4)
        source=allied_source(ally=ally,ally_first=True,rounds=2)
    else:
        source=scene(player=player)
    state=initial_pc_melee_state(source)
    clock=state.round_state
    if actor in source.enemy_activation_order:
        clock=replace(clock,completed_turn_entity_ids=source.player_activation_order)
    clock=start_combat_turn(CombatTurnStartRequest('prepared:start',clock,actor)).state
    return replace(state,round_state=clock)


def active(source):
    return patch('towr.domain.pc_ongoing_spell_models.active_hammerhand_effect',
        side_effect=lambda state,actor: source if source is not None and actor==source.caster_id else None,
        create=True)


class HammerhandConsumerTests(TestCase):
    def test_pc_npc_and_allied_npc_keep_brawn_and_the_complete_spell_source(self):
        for actor,allied in (('pc',False),('minion1',False),('ally',True)):
            with self.subTest(actor=actor):
                state=boundary(actor,allied=allied)
                source=effect(actor)
                with active(source):
                    request,protection=build_pc_melee_attack(state)
                    intent=build_pc_explicit_attack_weapon_intent(state,actor,
                        request.target_id,request.kernel_request.id.removesuffix(':kernel'))
                impact=request.kernel_request.attack.impact_spec
                strength=(state.source.participant(actor).pc.strength if actor=='pc'
                    else state.enemy(actor).definition.generated_components.strength)
                self.assertEqual(impact.damage.base,strength+source.potency)
                self.assertIs(type(impact),DamageImpactSpec)
                self.assertTrue(impact.magical_source)
                self.assertEqual(impact.damage.success_multiplier,1)
                self.assertIs(intent.attack_skill,Skill.BRAWN)
                self.assertIs(intent.hammerhand_effect,source)
                self.assertEqual(intent.attack_use.item_ids,())
                self.assertEqual(intent.attack_use.used_hands,())
                self.assertIn(protection.selected_skill,(Skill.ATHLETICS,Skill.ENDURANCE))

    def test_no_active_source_restores_the_ordinary_staggered_impact(self):
        state=boundary()
        with active(None):
            request,_=build_pc_melee_attack(state)
        self.assertIs(type(request.kernel_request.attack.impact_spec),ConditionImpactSpec)

    def test_actual_damage_resolution_preserves_the_same_brawn_test_and_pool_cap(self):
        state=boundary()
        with active(None):ordinary,_=build_pc_melee_attack(state)
        with active(effect(potency=40)):enhanced,_=build_pc_melee_attack(state)
        before=ordinary.kernel_request.attack
        after=enhanced.kernel_request.attack
        self.assertEqual(after.attacker_test,before.attacker_test)
        result=resolve_attack(replace(after,defender_test=None),Ones())
        self.assertIs(result.impact,ImpactOutcome.WOUND)
        self.assertEqual(result.damage,43+result.success_margin)
        self.assertEqual(result.attacker_test.trace.pool_cap,6)

    def test_held_brawn_or_melee_weapons_do_not_gain_hammerhand(self):
        for weapon in (PcMeleeWeapon.KNUCKLEDUSTERS,PcMeleeWeapon.SWORD):
            with self.subTest(weapon=weapon):
                state=boundary(player=weapon)
                with active(effect()):
                    request,_=build_pc_melee_attack(state)
                self.assertFalse(request.kernel_request.attack.impact_spec.magical_source)

    def test_forged_omitted_and_expired_spell_sources_are_rejected(self):
        state=boundary(); source=effect()
        with active(source):
            intent=build_pc_attack_weapon_intent(state)
            build_pc_melee_attack(state,weapon_intent=intent)
            for changed in (None,replace(source,potency=source.potency+1),
                    replace(source,resolution_id='another:effect')):
                forged=replace(intent,hammerhand_effect=changed)
                with self.subTest(changed=changed),self.assertRaises(ValueError):
                    build_pc_melee_attack(state,weapon_intent=forged)
        with active(None),self.assertRaises(ValueError):
            build_pc_melee_attack(state,weapon_intent=intent)

    def test_displacement_retains_its_own_impact_and_does_not_gain_damage(self):
        state=boundary()
        with active(effect()),patch('towr.domain.pc_brawn_displacement_models.selected_brawn_effect',
                return_value=BrawnAttackEffect.SHOVE):
            request,_=build_pc_melee_attack(state)
            intent=build_pc_explicit_attack_weapon_intent(state,'pc','minion1','pc:attack')
        self.assertIsNone(intent.hammerhand_effect)
        self.assertIs(type(request.kernel_request.attack.impact_spec),BrawnDisplacementImpactSpec)

    def test_damage_and_utility_use_potency_for_both_roles(self):
        for actor in ('pc','minion1'):
            with self.subTest(actor=actor):
                state=boundary(actor)
                utility=(lambda: pc_attack_value(state,actor)[0]) if actor=='pc' else (lambda: _utility(state,actor))
                with active(None):ordinary=utility()
                with active(effect(actor,40)):enhanced=utility()
                self.assertGreater(enhanced,ordinary)

    def test_full_effect_and_actual_unarmed_recipient_are_required(self):
        state=boundary()
        with active(None):
            intent=build_pc_explicit_attack_weapon_intent(state,'pc','minion1','pc:attack')
        for changed in (replace(effect(),caster_id='foreign'),replace(effect(),target_id='foreign'),
                replace(effect(),spell_rule_id='another:spell'),replace(effect(),lore_id='elementalism')):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                hammerhand_impact(changed,'pc',intent.attack_use,3,ResilienceProfile(4))
        with self.assertRaises(TypeError):hammerhand_impact(3,'pc',intent.attack_use,3,ResilienceProfile(4))
        # Unarmed has never required a particular limb. PG163 and GM128 are
        # consumed together without inventing a new hand/fist qualification.
        handless=replace(intent.attack_use,usable_hands=())
        with active(effect()):
            self.assertIsNotNone(selected_hammerhand_effect(state,'pc',handless))

    def test_cast_advice_requires_an_unarmed_source_and_values_only_remaining_turns(self):
        for actor,allied in (('pc',False),('minion1',False),('ally',True)):
            with self.subTest(actor=actor):
                state=boundary(actor,allied=allied)
                before=(state.party,state.enemies,state.history)
                self.assertGreater(hammerhand_cast_value(state,actor,40),0.0)
                self.assertEqual((state.party,state.enemies,state.history),before)
                with active(effect(actor)):
                    self.assertEqual(hammerhand_cast_value(state,actor,40),0.0)
        self.assertEqual(hammerhand_cast_value(boundary(player=PcMeleeWeapon.SWORD),'pc',40),0.0)
        state=boundary()
        terminal=replace(state,round_state=replace(state.round_state,round_number=state.source.max_rounds))
        self.assertEqual(hammerhand_cast_value(terminal,'pc',40),0.0)
        self.assertEqual(hammerhand_cast_value(state,'pc',1),0.0)

    def test_cast_advice_applies_the_self_targets_magic_resistance_before_duration_and_damage(self):
        from tests.support.talent_sources import paid_talent
        from towr.domain.talent_catalog import TalentId
        source=scene()
        source=replace(source,party=(replace(source.party[0],pc=replace(source.party[0].pc,toughness=1)),))
        state=initial_pc_melee_state(source)
        self.assertGreater(hammerhand_cast_value(state,'minion1',1),0.0)
        npc=replace(source.enemies[0].definition.generated_components,
            talents=(paid_talent(TalentId.MAGIC_RESISTANCE),))
        resistant=replace(source,enemies=(npc.participant('minion1'),))
        self.assertEqual(hammerhand_cast_value(initial_pc_melee_state(resistant),'minion1',1),0.0)

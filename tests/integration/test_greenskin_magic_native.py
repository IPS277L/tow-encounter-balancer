"""Intrinsic Weirdboy and Oddgit magic, GM1.1 VII162."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.armour_models import ArmourLoadout,BodyArmour
from towr.domain.condition_models import Condition
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind as Kind
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_greenskin_magic_models import (
    EVIL_SUN,GAZE,BAD_MOON,CURSE,FISTS,PcMorksCurseArmour,
    greenskin_pending_effect,greenskin_spell_plan,chosen_casting_dice,
)
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcWizardProfile,pc_spell_definition
from towr.domain.pc_melee_result_models import PcAttackProof,initial_pc_melee_state
from towr.domain.pc_scene_feature_models import PcVisibilityFact
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide


def scene(kind,*,distance='close',count=1,players=1,rounds=1,reason=6):
    source=magic_battle('sword',distance=distance,count=count,players=players,rounds=rounds,
        pc_ws=1,npc_ws=1)
    originals=source.enemies
    caster=replace(originals[0].definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,
        reason=reason,willpower=5,support=NpcSupportSource('gm:greenskin',spellcasting=kind,arcane_paraphernalia=True))
    others=tuple(replace(x.definition.generated_components,support=NpcSupportSource('gm:same_kind',
        orc=kind is Kind.WEIRDBOY,goblin=kind is Kind.ODDGIT)).participant(x.state.actor_id) for x in originals[1:])
    return replace(source,enemies=(caster.participant(originals[0].state.actor_id),*others),
        facts=replace(source.facts,no_ambush=False),battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


def effects(result,kind=None):
    return tuple(step for step in result.steps if type(step.proof) is PcMagicEffectProof
        and (kind is None or step.proof.task.kind is kind))


class GreenskinMagicNativeTests(PcPreparedAssertions,TestCase):
    def test_exact_kind_cohort_threshold_and_pg_wizard_exclusion(self):
        for kind,count in ((Kind.WEIRDBOY,4),(Kind.ODDGIT,6)):
            with self.subTest(kind=kind):
                for number in (count-1,count):
                    state=initial_pc_melee_state(scene(kind,count=number))
                    actor=state.source.enemy_activation_order[0]
                    self.assertEqual(len(chosen_casting_dice(state,actor,kind)),int(number==count))
                source=scene(kind)
                from towr.domain.pc_magic_actor_models import actor_wizard
                wizard=actor_wizard(initial_pc_melee_state(source),source.enemy_activation_order[0])
                self.assertEqual(wizard.wizard_level,2)
                self.assertEqual(len(wizard.memorised_spells),3)
                for spell in wizard.memorised_spells:
                    with self.assertRaises(ValueError):PcWizardProfile('human',2,('battle_magic',),(spell,),True)

    def test_fists_damage_all_actual_close_enemies_through_magic_owner(self):
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        for kind,spell in zip((Kind.WEIRDBOY,Kind.ODDGIT),FISTS):
            with self.subTest(kind=kind):
                source=scene(kind,players=2,reason=1)
                # One success funds only the CV1 Fist. Both victims are genuinely Close.
                result=run_native(self,source,Constant(3))
                cast,=completed_casting_proofs(result.state.history)
                self.assertIs(cast.spell_id,spell)
                self.assertEqual(tuple(effect.target_id for effect in cast.targets.follow_ups),source.pc_activation_order)
                damage=effects(result,PcMagicTaskKind.DAMAGE)
                self.assertEqual(tuple(step.proof.task.value for step in damage),(5,5))

    def test_gaze_visible_zone_and_actual_stagger(self):
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        source=scene(Kind.WEIRDBOY,distance='medium',players=2)
        actor=source.enemy_activation_order[0]
        field=replace(source.battlefield,visibility=(PcVisibilityFact(actor,'ally:1',False),))
        source=replace(source,battlefield=field)
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,GAZE)
        self.assertEqual(tuple(effect.target_id for effect in cast.targets.follow_ups),('pc',))
        self.assertEqual(cast.targets.selected_target_id,source.facts.zone_id+':zone:0')
        damage,=effects(result,PcMagicTaskKind.DAMAGE)
        self.assertEqual(damage.proof.task.value,10)
        self.assertFalse(damage.proof.task.whole_zone_spell)
        stagger,=effects(result,PcMagicTaskKind.STAGGER)
        self.assertEqual(stagger.proof.task.target_id,actor)
        self.assertTrue(stagger.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_evil_sun_boosts_actual_next_melee_beyond_cap_only_once(self):
        source=scene(Kind.WEIRDBOY,distance='medium',count=2)
        # A separate cohort test covers Chosen. Here one actual recipient
        # is enough to observe and replay the next Melee attack.
        result=run_native(self,source,Constant(3))
        cast=completed_casting_proofs(result.state.history)[0]
        self.assertIs(cast.spell_id,EVIL_SUN)
        self.assertEqual(tuple(effect.target_id for effect in cast.targets.follow_ups),source.enemy_activation_order[1:])
        buff=pc_spell_definition(EVIL_SUN).rule_id
        attacks=[step for step in result.steps if type(step.proof) is PcAttackProof and step.proof.request.actor_id in source.enemy_activation_order[1:]]
        for actor in source.enemy_activation_order[1:]:
            actual=[step for step in attacks if step.proof.request.actor_id==actor]
            self.assertTrue(actual)
            bonus,=tuple(row for row in actual[0].proof.request.kernel_request.attack.attacker_test.dice_modifiers if row.rule_id==buff)
            self.assertTrue(bonus.bypasses_pool_cap)
            self.assertEqual(bonus.amount,6)
            self.assertEqual(greenskin_pending_effect(actual[0].state,actor,EVIL_SUN),0)

    def test_bad_moon_reduces_the_next_actual_protection(self):
        source=scene(Kind.ODDGIT,players=2,count=2,reason=3)
        source=replace(source,battlefield=replace(source.battlefield,ambushing_side=None),
            facts=replace(source.facts,no_ambush=True))
        result=run_native(self,source,Constant(3))
        cast=completed_casting_proofs(result.state.history)[0]
        self.assertIs(cast.spell_id,BAD_MOON)
        rule=pc_spell_definition(BAD_MOON).rule_id
        matches=[step for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.kernel_request.attack.defender_test is not None
            and any(row.rule_id==rule for row in step.proof.request.kernel_request.attack.defender_test.dice_modifiers)]
        self.assertTrue(matches)
        for step in matches:
            self.assertEqual(greenskin_pending_effect(step.state,step.proof.request.target_id,BAD_MOON),0)

    def test_morks_curse_actual_armour_loss_and_distracted(self):
        from towr.domain.pc_shield_models import pc_shield_resilience
        source=scene(Kind.ODDGIT,distance='long')
        pc=source.party[0]
        arm=ArmourLoadout((BodyArmour.FULL_PLATE,),BodyArmour.FULL_PLATE)
        source=replace(source,party=(replace(pc,armour=arm,armour_worn=True,pc=replace(pc.pc,armour_bonus=3)),))
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,CURSE)
        armour,=tuple(step for step in effects(result) if type(step.proof.result) is PcMorksCurseArmour)
        proof=armour.proof.result
        self.assertEqual(proof.loss,3)
        self.assertEqual(proof.result_physical.total,pc.pc.toughness)
        self.assertEqual(pc_shield_resilience(armour.state,'pc').total,pc.pc.toughness)
        self.assertEqual(armour.state.source.participant('pc').armour,arm)
        self.assertTrue(any(step.state.participant('pc').injury.conditions.has(Condition.DISTRACTED) for step in effects(result)))

    def test_morks_curse_updates_real_npc_snapshot_and_preserves_static_source(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        source=scene(Kind.ODDGIT,distance='long')
        actor=source.enemy_activation_order[0]
        base=source.enemies[0].definition.generated_components
        arm=ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY)
        ally=replace(base,armour=arm,support=None,injury_policy=TargetInjuryPolicy.MINION,reason=None,willpower=None
            ).participant('ally:armour',side=CombatSide.PLAYERS_AND_ALLIES)
        source=replace(source,npc_allies=(ally,),enemy_target_priority=('ally:armour','pc'),
            npc_defeat_decisions=(MinionDefeatDecision(actor,'ally:armour',NpcDefeatDisposition.KNOCKED_OUT,True),))
        result=run_native(self,source,Constant(3))
        step,=tuple(step for step in effects(result) if type(step.proof.result) is PcMorksCurseArmour)
        self.assertEqual(step.proof.result.target_id,'ally:armour')
        self.assertEqual(step.proof.result.loss,2)
        self.assertEqual(step.state.enemy('ally:armour').state.current_resilience.total,base.toughness)
        self.assertEqual(step.state.enemy('ally:armour').definition,ally.definition)

    def test_chosen_countercasting_uses_actual_once_per_round_rule_of_nine(self):
        from tests.integration.test_countercasting_native import counter_scene
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_countercasting_models import PcCountercastingProof
        for kind in (Kind.WEIRDBOY,Kind.ODDGIT):
            with self.subTest(kind=kind):
                source=counter_scene(enemies=1)
                original=source.enemies[0]
                npc=replace(original.definition.generated_components,talents=(),injury_policy=TargetInjuryPolicy.CHAMPION,
                    endurance=4,support=NpcSupportSource('gm:counter',spellcasting=kind))
                source=replace(source,enemies=(npc.participant(original.state.actor_id),))
                result=run_native(self,source,PrefixDice((1,1,1,9,10,10)))
                reaction,=tuple(row for row in result.state.history if type(row) is PcCountercastingProof)
                self.assertEqual(reaction.request.wizard_level,2)
                self.assertEqual(reaction.result.miscast_dice_added,1)
                self.assertEqual(reaction.request.test.profile.base_dice,npc.reason)

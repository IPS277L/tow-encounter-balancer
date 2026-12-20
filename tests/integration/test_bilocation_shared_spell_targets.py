"""Shared wounds and inventory are reachable at either actual Bilocation body."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_bilocation import declaration, seed
from tests.integration.test_initial_material_spells import rust, smash
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import steps
from tests.integration.test_pc_morr_combat import Constant
from tests.unit.test_ingestion_models import exposure
from towr.domain.condition_models import Condition
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_bilocation_combat import (
    PcBilocationAppearance, bilocation_body_targets, bilocation_body_view, expected_bilocation_appearance,
)
from towr.domain.pc_fire_spell_models import flaming_sword_plan
from towr.domain.pc_ignite_missiles_models import ignite_missiles_plan
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_rust_models import rust_plan
from towr.domain.pc_smash_models import smash_holder_test, smash_plan
from towr.domain.pc_staunch_models import PcStaunchWound, staunch_plan
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


ALLY = 'ally:1'
CASTER = 'pc'


def ally_wizard(source, *, memorise=False):
    caster, ally = source.party
    ally = replace(ally, talents=caster.talents,pc=replace(ally.pc,reason=6,endurance=1),
        talent_facts=replace(ally.talent_facts,reason=6),wizard=replace(caster.wizard,lores=('illusion',),
            memorised_spells=(PcSpellId.BILOCATION,) if memorise else ()))
    return replace(source,party=(caster,ally))


def opening(source, actor=ALLY):
    state = initial_pc_melee_state(with_spells(source,seed(actor)))
    return complete_pc_melee_step(state,expected_bilocation_appearance(state)).state


def separated(state, actor=ALLY, *, close=True):
    parked, = (placement for placement in bilocation_body_targets(state,actor) if placement != actor)
    field = with_actor_placement(state.battlefield,actor,'arena:zone:3')
    field = with_actor_placement(field,parked,'arena:zone:0',close_to_ids=(CASTER,) if close else ())
    return MorrPhysicalView(state,{'battlefield':field}), parked


class BilocationSharedSpellTargetsTests(TestCase):
    def test_staunch_heals_shared_wound_and_retires_condition_on_both_bodies(self):
        source = scenario_for(command_for(PcSpellId.STAUNCH,count=1,allies=1,initial_range='short',
            bilocations=[declaration(ALLY,zone=1)]))
        source = ally_wizard(source,memorise=True)
        poison = exposure(target=ALLY,anchor_actor_id=ALLY,failure_causes_wound=True,rating=2,
            failure_conditions=())
        source = replace(source,pc_activation_order=(ALLY,CASTER),
            battlefield=replace(source.battlefield,toxin_exposures=(poison,)))
        battle = run_pc_melee_scenario(source,Constant(5))
        appearance, = steps(battle,PcBilocationAppearance)
        wound = appearance.state.participant(ALLY).injury.wounds[0]
        self.assertTrue(appearance.state.participant(ALLY).injury.conditions.has(Condition.DRAINED))
        shared, parked = separated(appearance.state)
        self.assertEqual(staunch_plan(shared,CASTER,3,None).targets,(parked,))
        self.assertIsNone(staunch_plan(shared,CASTER,3,(ALLY,)).spell)
        self.assertEqual(staunch_plan(shared,CASTER,3,(parked,)).targets,(parked,))
        healed, = (step for step in steps(battle,PcMagicEffectProof) if type(step.proof.result) is PcStaunchWound)
        self.assertEqual(healed.proof.result.before.wounds,(wound,))
        for target in bilocation_body_targets(healed.state,ALLY).values():
            injury = bilocation_body_view(healed.state,target).participant(ALLY).injury
            self.assertTrue(injury.wounds[0].healed)
            self.assertFalse(injury.conditions.has(Condition.DRAINED))

    def test_staunch_preserves_independent_ailment_on_both_bodies(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind
        from towr.domain.iron_gut_models import IngestionKind

        source = scenario_for(command_for(PcSpellId.STAUNCH,count=1,allies=1,initial_range='short',
            bilocations=[declaration(ALLY,zone=1)]))
        source = ally_wizard(source,memorise=True)
        poison = exposure(target=ALLY,anchor_actor_id=ALLY,failure_causes_wound=True,rating=2,
            kind=IngestionKind.OTHER_POISON,failure_conditions=(),
            acquired_ailment=FaithAilment('accepted:poison','gm:poison',FaithAilmentKind.POISON,
                frozenset((Condition.DRAINED,))))
        source = replace(source,pc_activation_order=(ALLY,CASTER),
            battlefield=replace(source.battlefield,toxin_exposures=(poison,)))
        battle = run_pc_melee_scenario(source,Constant(5))
        healed, = (step for step in steps(battle,PcMagicEffectProof) if type(step.proof.result) is PcStaunchWound)
        self.assertTrue(healed.proof.result.healed)
        for target in bilocation_body_targets(healed.state,ALLY).values():
            injury = bilocation_body_view(healed.state,target).participant(ALLY).injury
            self.assertTrue(injury.wounds[0].healed)
            self.assertTrue(injury.conditions.has(Condition.DRAINED))

    def test_ignite_missiles_and_flaming_sword_use_one_shared_item_at_parked_body(self):
        from tests.integration.test_battle_object_spells import ammunition_command
        from towr.domain.pc_bilocation_models import PcBilocation, PcBilocationTurn, BilocationBody

        source = scenario_for(ammunition_command(rounds=1))
        source = ally_wizard(source)
        archer = 'archer'
        fact = PcBilocation(archer,'arena:zone:1','gm:copy',(PcBilocationTurn(1,BilocationBody.FIRST),))
        source = replace(source,battlefield=replace(source.battlefield,bilocations=(fact,)))
        state = opening(source,archer)
        view,_ = separated(state,archer)
        self.assertEqual(ignite_missiles_plan(view,CASTER,3,None).targets,('batch',))
        far,_ = separated(state,archer,close=False)
        self.assertIsNone(ignite_missiles_plan(far,CASTER,3,None).spell)
        source = scenario_for(command_for(PcSpellId.FLAMING_SWORD,count=1,allies=1,initial_range='short',
            bilocations=[declaration(ALLY,zone=1)]))
        view,_ = separated(opening(ally_wizard(source)),close=False)
        item, = view.participant(ALLY).weapon_inventory.items
        self.assertEqual(flaming_sword_plan(view,CASTER,(item.id,)).targets,(item.id,))

    def test_smash_and_rust_reach_shared_weapon_with_actual_holder_test(self):
        # Explicit friendly-object target remains legal, as in ordinary Smash.
        source = scenario_for(command_for(PcSpellId.SMASH,count=1,allies=1,initial_range='short',
            bilocations=[declaration(ALLY,zone=1)],
            smash_objects=[smash('held',owner_id=ALLY,weapon_source_id='weapon:1')],
            rust_objects=[rust('blade','weapon',owner_id=ALLY,weapon_source_id='weapon:1')]))
        view,parked = separated(opening(ally_wizard(source)))
        self.assertEqual(smash_plan(view,CASTER,3,None).targets,('held',))
        target,test = smash_holder_test(view,'held','test')
        self.assertEqual(target.owner_id,ALLY)
        body = bilocation_body_targets(view,ALLY)[parked]
        from towr.domain.pc_falling_models import prepare_physical_test
        from towr.domain.test_models import Skill
        self.assertEqual(test,prepare_physical_test(bilocation_body_view(view,body),ALLY,
            'test:smash-athletics',Skill.ATHLETICS))
        rusted = rust_plan(view,CASTER,3,('blade',),'arena:zone:0',None)
        self.assertEqual(rusted.targets,('blade',))
        self.assertEqual(rusted.zone_id,'arena:zone:0')

    def test_smash_reaction_focuses_reached_holder_before_athletics(self):
        from towr.domain.pc_countercasting_models import PcCastingCommitProof
        from towr.domain.pc_smash_models import PcSmashOpposition, expected_smash_bilocation_focus

        source = scenario_for(command_for(PcSpellId.SMASH,count=1,allies=1,initial_range='close',
            bilocations=[declaration(ALLY,zone=1)],
            smash_objects=[smash('held',owner_id=ALLY,weapon_source_id='weapon:1')]))
        source = with_spells(ally_wizard(source),seed(ALLY))
        battle = run_pc_melee_scenario(source,Constant(1))
        opposition, = steps(battle,PcSmashOpposition)
        view,parked = separated(opposition.source)
        focus = expected_smash_bilocation_focus(view)
        self.assertIsNotNone(focus)
        body = bilocation_body_targets(view,ALLY)[parked]
        self.assertEqual(bilocation_body_view(view,body).battlefield,focus.after)
        self.assertIsNone(expected_smash_bilocation_focus(bilocation_body_view(view,body)))
        self.assertTrue(steps(battle,PcCastingCommitProof))

    def test_explicit_recast_can_heal_an_actual_enemy_body(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_necromancy_corpse_spells import ENEMY
        from towr.domain.injury_models import CharacterInjuryState, WoundRecord
        from towr.rules.wound_table import lookup_wound

        source = scenario_for(command_for(PcSpellId.STAUNCH,count=1,initial_range='short',
            bilocations=[declaration(ENEMY,zone=1)]))
        wizard = mage(champion=True)
        enemy = replace(wizard,wizard=replace(wizard.wizard,lores=('illusion',),memorised_spells=()))
        participant = enemy.participant(ENEMY)
        source = replace(source,enemies=(participant,))
        state = opening(source,ENEMY)
        view,parked = separated(state,ENEMY)
        npc = view.enemy(ENEMY)
        self.assertIs(type(npc.state.injury),CharacterInjuryState)
        injury = replace(npc.state.injury,wounds=(WoundRecord(1,lookup_wound(1).id,1,(1,),effect_resolved=True),))
        npc = replace(npc,state=replace(npc.state,injury=injury))
        view = MorrPhysicalView(view,{'enemies':(npc,)})
        self.assertIsNone(staunch_plan(view,CASTER,3,(parked,)).spell)
        choice = staunch_plan(view,CASTER,3,(parked,),recast=True)
        self.assertEqual(choice.targets,(parked,))
        self.assertIsNone(staunch_plan(view,CASTER,3,(ENEMY,),recast=True).spell)

    def test_second_body_can_drink_one_shared_vial_during_its_recover(self):
        from tests.integration.test_initial_necromancy_items import seed as item_seed
        from tests.integration.test_necromancy_item_spells import vitae_source
        from towr.domain.pc_bilocation_combat import active_bilocation_channel
        from towr.domain.pc_bilocation_models import PcBilocation, PcBilocationTurn, BilocationBody
        from towr.domain.pc_necromancy_item_models import VITAE, live_necromancy_items
        from towr.domain.pc_vitae_models import PcVitaeProof
        from towr.domain.turn_models import CombatActionKind

        source = vitae_source()
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','necromancy'),memorised_spells=()))
        fact = PcBilocation(CASTER,'arena:zone:1','gm:copy',(PcBilocationTurn(1,BilocationBody.FIRST),))
        poison = exposure(target=CASTER,anchor_actor_id=CASTER,failure_conditions=(Condition.DRAINED,),rating=9)
        source = replace(source,party=(caster,),max_rounds=1,battlefield=replace(source.battlefield,
            toxin_exposures=(poison,),bilocations=(fact,)))
        source = with_spells(source,seed(CASTER),item_seed(VITAE,('vial',),days=2))
        battle = run_pc_melee_scenario(source,Constant(10))
        drink, = steps(battle,PcVitaeProof)
        self.assertIs(active_bilocation_channel(drink.source).focus.body,BilocationBody.SECOND)
        self.assertTrue(drink.proof.before.conditions.has(Condition.DRAINED))
        self.assertFalse(drink.proof.injury.conditions.has(Condition.DRAINED))
        self.assertIs(drink.proof.result.slot.declaration.kind,CombatActionKind.RECOVER)
        self.assertFalse(live_necromancy_items(drink.state,VITAE))

    def test_skull_order_needs_a_reachable_visible_body_for_defence(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_initial_necromancy_items import seed as item_seed
        from tests.integration.test_necromancy_item_spells import order, skull, ENEMY
        from tests.integration.test_necromancy_corpse_spells import corpse
        from towr.domain.pc_necromancy_item_models import SKULL
        from towr.domain.pc_screaming_skull_models import (
            PcSkullAttackProof, expected_skull_bilocation_focus, selected_skull_order,
        )

        source = scenario_for(command_for(SKULL,count=1,initial_range='short',bilocations=[declaration(ENEMY,zone=1)],
            necromancy_corpses=[corpse('body')],thinking_skulls=[skull()],skull_orders=[order()]))
        caster, = source.party
        wizard = mage()
        enemy = replace(wizard,wizard=replace(wizard.wizard,lores=('illusion',),memorised_spells=()))
        source = replace(source,party=(replace(caster,wizard=replace(caster.wizard,memorised_spells=())),),
            enemies=(enemy.participant(ENEMY),))
        source = with_spells(source,seed(ENEMY),item_seed(SKULL,('skull',)))
        battle = run_pc_melee_scenario(source,Constant(10))
        bash, = steps(battle,PcSkullAttackProof)
        view,parked = separated(bash.source,ENEMY,close=False)
        target = bilocation_body_targets(view,ENEMY)[parked]
        focus = expected_skull_bilocation_focus(view)
        self.assertIsNotNone(focus)
        self.assertIsNone(selected_skull_order(view))
        actual = bilocation_body_view(view,target)
        self.assertEqual(selected_skull_order(actual)[0],bash.proof.order)

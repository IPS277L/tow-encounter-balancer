"""Real Shield equipment and Armour Bane retain independent Oaken sources."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_generated_shield_reload import scene as shield_reload_scene
from tests.integration.test_ongoing_dispelling_native import ward
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_weapon_sources import initial_weapon_items
from tests.support.talent_sources import paid_talent
from towr.domain import talent_actor_models as admission
from towr.domain.armour_models import ArmourLoadout,BodyArmour,ShieldKind
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_armour_bane_models import armour_bane_applications
from towr.domain.pc_melee_models import PcMeleePolicy,PcFatePolicy,PcMeleeWeapon
from towr.domain.pc_melee_result_models import PcAttackProof,PcMeleeStep,initial_pc_melee_state
from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof,PcNpcShieldRecoverProof
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof,ongoing_armour_sources
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatActionKind
from towr.engine.pc_melee_runner import run_pc_melee_scenario,apply_pc_melee_step


def warded_shooter_scene():
    source=shield_reload_scene(helmet_only=True)
    original=source.enemies[0].definition.generated_components
    # Start at the blocked Reload boundary; literal legal rolls below keep
    # this test to Reload -> paid pickup -> Shoot in3rounds.
    original=replace(original,weapons=initial_generated_weapons(GeneratedWeapon.PISTOL,initially_loaded=False),
        initiative=10,dexterity=6)
    knowledge=mage()
    npc=replace(original,reason=3,willpower=5,talents=knowledge.talents,
        wizard=replace(knowledge.wizard,lores=('battle_magic',),memorised_spells=(),arcane_paraphernalia=False))
    actor=source.enemy_activation_order[0]
    source=replace(source,max_rounds=3,enemies=(npc.participant(actor),),
        npc_ranged_policies=(pc_npc_ranged_policy_for_generated(npc,actor),))
    return replace(source,ongoing_spells=(ward(source,caster=actor,accessible=()),))


def armour_bane_dispel_scene():
    source=magic_scenario(pc_count=2,reason=5,willpower=9,level=4,spells=(),rounds=1,enemies=1)
    wizard=source.party[0]
    fighter=replace(wizard,policy=PcMeleePolicy.ATTACK_OR_RECOVER_SELF,
        fate_policy=PcFatePolicy.DECLINE_OPTIONAL_FATE,near_miss_policy=None,glorious_policy=None,
        talents=(paid_talent(TalentId.ARMOUR_BANE),),wizard=None,
        pc=replace(wizard.pc,weapon=PcMeleeWeapon.AXE,weapon_skill=3,melee=6,strength=3,toughness=20),
        combat_equipment=initial_weapon_items(PcMeleeWeapon.AXE,wizard.initial_weapon_hand))
    ally=source.party[1]
    dispeller=replace(ally,talents=(*wizard.talents,free_dispeller()),wizard=wizard.wizard,
        pc=replace(ally.pc,reason=5,willpower=9,weapon_skill=1,melee=1,strength=1,toughness=20))
    npc=mage()
    npc=replace(npc,toughness=20,weapons=initial_generated_weapons(GeneratedWeapon.DAGGER),
        armour=ArmourLoadout((BodyArmour.LIGHT,),BodyArmour.LIGHT,None,ShieldKind.SHIELD),
        wizard=replace(npc.wizard,lores=('battle_magic',),memorised_spells=(),arcane_paraphernalia=False))
    source=replace(source,party=(fighter,dispeller),enemies=(npc.participant('minion1'),))
    return replace(source,ongoing_spells=(ward(source,accessible=('pc2',)),))


class OngoingArmourEquipmentTests(TestCase):
    def execute(self,source,rng):
        result=run_pc_melee_scenario(source,rng)
        self.assertIsNone(result.unsupported)
        state=initial_pc_melee_state(source)
        for step in result.steps:state=apply_pc_melee_step(state,step)
        self.assertEqual(state,result.state)
        return result

    def test_real_shield_reload_and_paid_pickup_keep_the_same_spell_source(self):
        source=warded_shooter_scene()
        result=self.execute(source,PrefixDice((*((10,)*20),*((1,)*10))))
        actor=source.enemy_activation_order[0]
        drops=[step for step in result.steps if type(step.proof) is PcNpcShieldDropProof]
        pickups=[step for step in result.steps if type(step.proof) is PcNpcShieldRecoverProof]
        self.assertTrue(drops)
        self.assertTrue(pickups)
        drop,pickup=drops[0],pickups[0]
        self.assertLess(result.steps.index(drop),result.steps.index(pickup))
        reloads=[step for step in result.steps[result.steps.index(drop)+1:result.steps.index(pickup)]
            if type(step.proof) is PcNpcRangedReloadProof]
        self.assertTrue(reloads)
        self.assertTrue(reloads[-1].proof.result.state.loaded)
        self.assertTrue(any(type(step.proof) is PcAttackProof and step.proof.request.actor_id==actor
            for step in result.steps[result.steps.index(pickup)+1:]))
        self.assertEqual(drop.proof.ongoing_armour_sources,source.ongoing_spells)
        self.assertEqual(pickup.proof.ongoing_armour_sources,source.ongoing_spells)
        # Helmet is physical worn armour: Oaken contributes one point, even
        # after the separately held Shield is dropped for real Reload.
        self.assertEqual(drop.source.enemy(actor).state.current_resilience.bonus,2)
        self.assertEqual(drop.state.enemy(actor).state.current_resilience.bonus,1)
        self.assertEqual(pickup.state.enemy(actor).state.current_resilience.bonus,2)
        self.assertTrue(pickup.proof.result.slot.executed)
        self.assertIs(pickup.proof.result.slot.declaration.kind,CombatActionKind.RECOVER)
        self.assertEqual(result.state.enemy(actor).definition,source.enemies[0].definition)
        with self.assertRaises(ValueError):replace(drop.proof,ongoing_armour_sources=())
        # Equal numeric protection cannot substitute another GM/cast source.
        foreign=replace(source.ongoing_spells[0],gm_confirmation_id='gm:foreign-confirmation')
        forged=deepcopy(drop.proof)
        object.__setattr__(forged,'ongoing_armour_sources',(foreign,))
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(drop.source,forged)

    def test_actual_armour_bane_loss_survives_paid_dispelling(self):
        self.enterContext(patch.object(admission,'PC_EXECUTABLE_TALENTS',
            admission.PC_EXECUTABLE_TALENTS|{TalentId.DISPELLER}))
        source=armour_bane_dispel_scene()
        # Actual Axe attack, missed NPC protection, then the second PC's
        # Willpower and original caster's failed maintenance. No forced policy.
        result=self.execute(source,PrefixDice((1,1,1,10,1,1,1,1,1,10,10,10)))
        hit=next(step for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.armour_bane is not None)
        commit=next(step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof
            and step.proof.result.ended)
        self.assertLess(result.steps.index(hit),result.steps.index(commit))
        losses=armour_bane_applications(commit.source,'minion1')
        self.assertEqual(losses,(hit.proof.armour_bane,))
        self.assertEqual(losses[0].reduction,1)
        self.assertEqual(armour_bane_applications(commit.state,'minion1'),losses)
        self.assertTrue(ongoing_armour_sources(commit.source,'minion1'))
        self.assertFalse(ongoing_armour_sources(commit.state,'minion1'))
        self.assertEqual(commit.source.enemy('minion1').state.current_resilience.bonus,2)
        self.assertEqual(commit.state.enemy('minion1').state.current_resilience.bonus,1)
        self.assertEqual(commit.state.enemy('minion1').definition,source.enemies[0].definition)


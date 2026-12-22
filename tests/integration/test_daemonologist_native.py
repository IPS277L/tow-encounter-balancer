"""Daemonologist actual grimoire spells and attack consequences, GM1.1 VII131."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.grimoire_models import GrimoireSource
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_daemonologist_magic_models import (SUMMONING,DARKNESS,VESSEL,PcDaemonVesselPriceProof,
    pending_daemon_vessel)
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcWizardProfile
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import TestQuality
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import complete_pc_melee_step


def daemon_battle(reason=3,*,count=1,players=1,rounds=1,strong_allies=False):
    source=magic_battle('sword',rounds=rounds,count=count,players=players,pc_strength=1,npc_toughness=20,
        npc_ws=1,pc_toughness=20)
    original=source.enemies[0]
    book=GrimoireSource('daemon-grimoire',(SUMMONING,DARKNESS,VESSEL),True,True)
    tool=ToolItemSource(book.tool_source_id,ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None)
    caster=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,strength=1,
        reason=reason,willpower=5,tools=(tool,),support=NpcSupportSource('gm:Daemonologist',
            spellcasting=NpcSpellcastingKind.DAEMONOLOGIST,arcane_paraphernalia=True,grimoire=book))
    allies=tuple(replace(row.definition.generated_components,weapon_skill=6,melee=5,strength=6).participant(row.state.actor_id)
        if strong_allies else row for row in source.enemies[1:])
    return replace(source,enemies=(caster.participant(original.state.actor_id),*allies),
        facts=replace(source.facts,no_ambush=False),battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


class DaemonologistTests(PcPreparedAssertions, TestCase):
    def test_summoning_broken_only_after_actual_give_ground(self):
        source=daemon_battle(1,rounds=2)
        result=run_native(self,source,Constant(3))
        casts=completed_casting_proofs(result.state.history)
        self.assertEqual(tuple(row.spell_id for row in casts),(SUMMONING,SUMMONING))
        movement,=(step for step in result.steps if type(step.proof) is PcPortalGiveGroundProof)
        self.assertIsNotNone(movement.proof.give_ground_result)
        self.assertFalse(movement.source.participant('pc').injury.conditions.has(Condition.BROKEN))
        self.assertTrue(movement.state.participant('pc').injury.conditions.has(Condition.BROKEN))
        self.assertEqual(len(movement.proof.after_give_ground_results),1)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_gathering_darkness_next_actual_test_is_grim_once(self):
        source=daemon_battle(players=3)
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,DARKNESS)
        effects=tuple(row for row in result.state.history if type(row) is PcMagicEffectProof)
        self.assertEqual(tuple(row.task.target_id for row in effects),source.pc_activation_order)
        attacks=tuple(row for row in result.state.history if type(row) is PcAttackProof)
        self.assertTrue(all(any(mod.quality is TestQuality.GRIM for mod in row.request.kernel_request.attack.attacker_test.quality_modifiers)
            for row in attacks))
        self.assertFalse(result.state.magic_modifiers)

    def test_daemonic_vessel_next_melee_and_real_stagger_price_once(self):
        source=daemon_battle(5,count=3,strong_allies=True)
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,VESSEL)
        attacks=tuple(row for row in result.state.history if type(row) is PcAttackProof
            and row.request.actor_id in source.enemy_activation_order[1:])
        self.assertTrue(all(any(mod.quality is TestQuality.GLORIOUS for mod in row.request.kernel_request.attack.attacker_test.quality_modifiers)
            for row in attacks))
        prices=tuple(step for step in result.steps if type(step.proof) is PcDaemonVesselPriceProof)
        self.assertEqual(tuple(step.proof.attack_id for step in prices),tuple(row.request.id for row in attacks))
        targets=tuple(row for row in result.state.history if type(row) is PcWarpedFormTargetProof)
        self.assertEqual(tuple(row.request.target_id for row in targets),source.enemy_activation_order[1:])
        self.assertTrue(all(not pending_daemon_vessel(result.state,row.request.target_id) for row in targets))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(prices[0].state,prices[0].proof)

    def test_daemonic_vessel_pays_for_actual_attack_on_illusion(self):
        from tests.integration.test_initial_manifestation_spells import manifestation,with_spells
        from tests.integration.test_spatial_illusion_spells import beast_source
        from tests.integration.test_initial_spatial_spells import unmemorised
        from towr.domain.pc_spatial_illusion_models import (BEAST,PcShimmeringBeastAction,BeastSceneAction,
            PcShimmeringBeastProof)
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        source=daemon_battle(5,count=3,strong_allies=True)
        illusion=unmemorised(beast_source('attack'))
        ally=source.enemy_activation_order[1]
        source=replace(source,facts=replace(source.facts,daylight_confirmed=True),party=(replace(illusion.party[0],target_priority=source.party[0].target_priority,defeat_decisions=source.party[0].defeat_decisions),),battlefield=replace(source.battlefield,
            shimmering_beasts=(replace(illusion.battlefield.shimmering_beasts[0],zone=0),),
            shimmering_beast_actions=(PcShimmeringBeastAction('pc',ally,1,BeastSceneAction.ATTACK,'gm:illusion'),)))
        source=with_spells(source,manifestation(BEAST,0))
        result=run_pc_melee_scenario(source,Constant(3))
        attack,=(row for row in result.state.history if type(row) is PcShimmeringBeastProof)
        self.assertTrue(any(mod.quality is TestQuality.GLORIOUS for mod in attack.test.quality_modifiers))
        prices=tuple(row for row in result.state.history if type(row) is PcDaemonVesselPriceProof)
        self.assertIn(attack.id,tuple(row.attack_id for row in prices))

    def test_intrinsic_grimoire_cannot_grant_pc_daemonology(self):
        book=GrimoireSource('book',(SUMMONING,DARKNESS,VESSEL),True,True)
        with self.assertRaisesRegex(ValueError,'intrinsic NPC spell'):
            PcWizardProfile('human',2,('battle_magic',),(),True,grimoire=book)

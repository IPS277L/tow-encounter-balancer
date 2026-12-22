"""Court Astronomer and Hermit Witch sources, GM1.1 VII128/130."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.grimoire_models import GrimoireSource
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_casting_choice_models import PcMixingWinds
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,grimoire_readable
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_spatial_illusion_models import (PcShimmeringTwin,PcShimmeringBeastAction,BeastSceneAction,
    PcShimmeringBeastProof,live_shimmering_beasts,TWIN_RULE_ID)
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_inventory_models import WeaponItemLocation


def human_magic(kind,*,rounds=1):
    source=magic_battle('crossbow',distance='long',rounds=rounds,pc_strength=1,npc_toughness=20,npc_ws=1)
    original=source.enemies[0]; actor=original.state.actor_id
    book=None; tools=()
    if kind is NpcSpellcastingKind.COURT_ASTRONOMER:
        book=GrimoireSource('court-grimoire',(PcSpellId.HAMMERHAND,PcSpellId.FIREBALL,PcSpellId.OAKEN_SHIELD),True,True)
        tools=(ToolItemSource(book.tool_source_id,ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None),)
    npc=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,strength=1,
        reason=3,willpower=5,tools=tools,support=NpcSupportSource('gm:human-magic',spellcasting=kind,
            arcane_paraphernalia=True,grimoire=book))
    return replace(source,enemies=(npc.participant(actor),),facts=replace(source.facts,no_ambush=False),
        party=(replace(source.party[0],pc=replace(source.party[0].pc,reason=3,willpower=5)),),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


class HumanIntrinsicMagicTests(PcPreparedAssertions, TestCase):
    def test_court_reads_actual_grimoire_and_uses_extra_dice(self):
        source=human_magic(NpcSpellcastingKind.COURT_ASTRONOMER)
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,mixing_winds=(PcMixingWinds(actor,1,1),)))
        state=initial_pc_melee_state(source)
        self.assertFalse(grimoire_readable(state,actor))
        result=run_native(self,source,Constant(3))
        step,=(row for row in result.steps if type(row.proof) is PcGrimoireEquipmentProof)
        self.assertTrue(grimoire_readable(step.state,actor))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.FIREBALL)
        self.assertEqual(cast.execution.casting.miscast_dice_added,1)
        self.assertFalse(source.enemies[0].definition.talents)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_twin_is_actual_paid_illusion_attack_and_retained_at_round_limit(self):
        source=human_magic(NpcSpellcastingKind.HERMIT_WITCH)
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,
            shimmering_twins=(PcShimmeringTwin(actor,1,'gm:twin'),),
            shimmering_beast_actions=(PcShimmeringBeastAction(actor,'pc',1,BeastSceneAction.ATTACK,'gm:shoot'),)))
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.SHIMMERING_TWIN)
        self.assertEqual(cast.ongoing_origin.instance.preflight.definition.casting_value,3)
        shot,=(row for row in result.steps if type(row.proof) is PcShimmeringBeastProof)
        self.assertIs(shot.proof.beast.spell,PcSpellId.SHIMMERING_TWIN)
        self.assertEqual(shot.proof.receipt.executor_rule_id,TWIN_RULE_ID)
        self.assertFalse(shot.proof.reload.loaded)
        self.assertEqual(shot.source.enemies,shot.state.enemies)
        self.assertFalse(shot.state.reinforcements)
        self.assertTrue(live_shimmering_beasts(shot.source))
        self.assertTrue(live_shimmering_beasts(result.state))
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_court_rejects_missing_actual_book_and_twin_rejects_other_caster(self):
        source=human_magic(NpcSpellcastingKind.COURT_ASTRONOMER)
        npc=source.enemies[0].definition.generated_components
        with self.assertRaisesRegex(ValueError,'Grimoire tool'):
            replace(npc,tools=())
        source=replace(source,battlefield=replace(source.battlefield,
            shimmering_twins=(PcShimmeringTwin(source.enemy_activation_order[0],1,'gm:twin'),)))
        with self.assertRaisesRegex(ValueError,'Hermit Witch'):
            initial_pc_melee_state(source)

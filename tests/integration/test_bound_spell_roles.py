"""Real allied/opposition item owners pay destruction independently of Dispel."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_ongoing_dispelling_native import scene
from towr.domain import talent_actor_models as admission
from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionMethod as Method
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof,PcBoundSpellCompletionProof
from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof,ongoing_armour_sources
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def binding(source,actor):
    inventory=next(row.state.weapon_inventory for row in initial_pc_npc_weapon_inventories(source)
        if row.state.actor_id==actor)
    unit=inventory.items[0]
    return PcBoundWeaponSeed(actor,unit.source_item_id,unit.unit_index,'gm:physical-method',
        Method.OBVIOUS,None,0)


def allied_owner_scene(*,owner_first):
    original=scene()
    caster=original.enemies[0].definition.generated_components
    owner=replace(caster,wizard=None,talents=(),reason=None,willpower=None,brawn=4)
    ally=owner.participant('ally:owner',side=CombatSide.PLAYERS_AND_ALLIES)
    order=('ally:owner','pc1') if owner_first else ('pc1','ally:owner')
    source=replace(original,ongoing_spells=(),max_rounds=1,npc_allies=(ally,),
        enemy_target_priority=('pc1','ally:owner'),player_side_activation_order=order,
        npc_defeat_decisions=(
            MinionDefeatDecision('ally:owner','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
            MinionDefeatDecision('minion1','ally:owner',NpcDefeatDisposition.KNOCKED_OUT,True)))
    seed=replace(PcInitialSpellSeed.from_initial(original.ongoing_spells[0]),
        bound_object=binding(source,'ally:owner'))
    return replace(source,ongoing_spells=(seed.bind(source),))


def opposition_owner_scene():
    original=scene(include_dispeller=False)
    member=original.party[0]
    member=replace(member,armour_worn=False,pc=replace(member.pc,reason=3,willpower=1),
        wizard=replace(member.wizard,lores=('battle_magic',),memorised_spells=()),
        target_priority=('minion1','minion2'),defeat_decisions=tuple(
            MinionDefeatDecision('pc1',actor,NpcDefeatDisposition.KNOCKED_OUT,True)
            for actor in ('minion1','minion2')))
    components=original.enemies[0].definition.generated_components
    owner=replace(components,wizard=None,talents=(),reason=None,willpower=None,brawn=4)
    dispeller=replace(owner,talents=(*components.talents,free_dispeller()),
        wizard=components.wizard,reason=5,willpower=9)
    source=replace(original,ongoing_spells=(),party=(member,),max_rounds=1,
        enemies=(owner.participant('minion1'),dispeller.participant('minion2')),
        enemy_activation_order=('minion1','minion2'))
    seed=PcInitialSpellSeed('ward:pc','oaken_shield','pc1',2,('pc1',),'gm:prior-spell',('minion2',),
        bound_object=binding(source,'minion1'))
    return replace(source,ongoing_spells=(seed.bind(source),))


class BoundSpellRoleTests(TestCase):
    def setUp(self):
        for name in ('PC_EXECUTABLE_TALENTS','NPC_EXECUTABLE_TALENTS'):
            self.enterContext(patch.object(admission,name,getattr(admission,name)|{TalentId.DISPELLER}))

    def execute(self,source,prefix,*,owner,dispel_actor,target,destruction_first):
        result=run_pc_melee_scenario(source,PrefixDice(prefix))
        self.assertIsNone(result.unsupported)
        physical,=(step for step in result.steps if type(step.proof) is PcBoundWeaponDestructionProof)
        completed,=(step for step in result.steps if type(step.proof) is PcBoundSpellCompletionProof)
        dispels=[step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof]
        dispel=dispels[-1]
        self.assertTrue(dispel.proof.result.awaiting_object_destruction)
        self.assertIsNone(dispel.proof.result.end_request)
        self.assertEqual(physical.proof.actor_id,owner)
        self.assertEqual(dispel.proof.result.action.actor_id,dispel_actor)
        self.assertTrue(physical.proof.result.destroyed)
        self.assertIsNone(physical.proof.fate_decline)
        self.assertIsNone(physical.proof.glorious)
        self.assertEqual(physical.state.enemy(owner).state.weapon_inventory.items[0].location,
            WeaponItemLocation.SPENT)
        self.assertFalse(physical.state.enemy(owner).state.wields_weapon)
        self.assertTrue(ongoing_armour_sources(physical.state,target))
        self.assertFalse(ongoing_armour_sources(completed.state,target))
        before,after=(physical,dispel) if destruction_first else (dispel,physical)
        self.assertLess(result.steps.index(before),result.steps.index(after))
        self.assertLess(result.steps.index(after),result.steps.index(completed))
        actions=(physical.proof.result.action,dispel.proof.result.action)
        self.assertNotEqual(tuple((a.actor_id,a.round_number,a.slot_index) for a in actions)[0],
            tuple((a.actor_id,a.round_number,a.slot_index) for a in actions)[1])
        for step in (physical,dispel):
            self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
        return result

    def test_allied_generated_owner_destroys_after_pc_dispel(self):
        # Actual PC Reason5 succeeds; original caster Reason3 fails Maintaining.
        self.execute(allied_owner_scene(owner_first=False),(1,)*5+(10,)*3,
            owner='ally:owner',dispel_actor='pc1',target='minion1',destruction_first=False)

    def test_allied_generated_owner_without_dispeller_destroys_before_pc_dispel(self):
        source=allied_owner_scene(owner_first=True)
        self.assertFalse(any(row.id is TalentId.DISPELLER for row in source.enemy('ally:owner').definition.talents))
        self.execute(source,(1,)*5+(10,)*3,
            owner='ally:owner',dispel_actor='pc1',target='minion1',destruction_first=True)

    def test_opposition_owner_and_its_distinct_dispeller_complete_without_pc_fate(self):
        # PC's first one-die Attack and one-die NPC defence fail; then the
        # opposition Dispeller's Reason5 succeeds before actual PC Maintaining.
        result=self.execute(opposition_owner_scene(),(10,10)+(1,)*5+(10,)*5,
            owner='minion1',dispel_actor='minion2',target='pc1',destruction_first=True)
        for step in result.steps:
            if type(step.proof) is PcOngoingDispelCommitProof:
                self.assertEqual(step.proof.result.action.actor_id,'minion2')
        self.assertFalse(hasattr(result.state.enemy('minion2').state,'fate'))

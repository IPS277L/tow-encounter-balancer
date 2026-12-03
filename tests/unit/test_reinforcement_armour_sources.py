"""Armour burden follows each complete paid arrival's own Strength source."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.unit.test_faith_miracle_reinforcements import authored
from tests.unit.test_talent_actor_source import npc
from towr.domain.armour_models import ArmourLoadout,BodyArmour,body_resilience_bonus
from towr.domain.condition_models import Condition
from towr.domain.pc_armour_models import actor_armour,external_armour_conditions
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_npc_source_registry import pc_npc_creature_source


def armoured_creature(strength):
    creature=authored()
    armour=ArmourLoadout(body=(BodyArmour.HEAVY,),benefit=BodyArmour.HEAVY)
    return replace(creature,characteristics=replace(creature.characteristics,strength=strength),
        definition=replace(creature.definition,resilience=replace(creature.definition.resilience,
            bonus=body_resilience_bonus(armour))),armour=armour)


class ReinforcementArmourSourceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        description=reinforcement_source()
        context=description.battlefield.faith_context
        offer=context.miracle_offers[0];template=offer.reinforcements[0]
        creatures=(armoured_creature(2),armoured_creature(3),
            replace(npc(),strength=2,armour=ArmourLoadout(body=(BodyArmour.HEAVY,),benefit=BodyArmour.HEAVY)),
            replace(npc(),strength=3,armour=ArmourLoadout(body=(BodyArmour.HEAVY,),benefit=BodyArmour.HEAVY)))
        offer=replace(offer,reinforcements=tuple(replace(template,id='armour:'+str(index),npc=creature)
            for index,creature in enumerate(creatures)))
        description=replace(description,battlefield=replace(description.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(description)
        cls.state=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        cls.actors=tuple(row.source.actor_id for row in cls.state.reinforcements)

    def test_complete_source_without_generated_components_supplies_its_own_strength(self):
        weak,strong=self.actors[:2]
        self.assertIsNone(self.state.enemy(weak).definition.generated_components)
        self.assertIsNone(self.state.enemy(strong).definition.generated_components)
        self.assertEqual(pc_npc_creature_source(self.state,weak).characteristics.strength,2)
        self.assertEqual(pc_npc_creature_source(self.state,strong).characteristics.strength,3)
        self.assertEqual(actor_armour(self.state,weak),actor_armour(self.state,strong))
        self.assertEqual(external_armour_conditions(self.state,weak),frozenset((Condition.BURDENED,)))
        self.assertEqual(external_armour_conditions(self.state,strong),frozenset())

    def test_generated_sources_keep_the_same_strength_boundary(self):
        weak,strong=self.actors[2:]
        self.assertEqual(self.state.enemy(weak).definition.generated_components.strength,2)
        self.assertEqual(external_armour_conditions(self.state,weak),frozenset((Condition.BURDENED,)))
        self.assertEqual(external_armour_conditions(self.state,strong),frozenset())

    def test_independent_armour_source_neither_changes_the_body_nor_borrows_the_invoker(self):
        actor=self.actors[0]
        before=self.state.enemy(actor)
        self.assertEqual(self.state.source.participant('pc').pc.strength,3)
        self.assertEqual(external_armour_conditions(self.state,'pc'),frozenset())
        self.assertEqual(external_armour_conditions(self.state,actor),frozenset((Condition.BURDENED,)))
        self.assertIs(self.state.enemy(actor),before)
        self.assertEqual(before.state.injury.wounds,0)
        with self.assertRaises(ValueError):external_armour_conditions(self.state,'absent:actor')

    def test_barded_mount_uses_its_own_canonical_characteristics(self):
        from tests.unit.test_pc_mount_companion_owner import source
        from towr.domain.pc_companion_effect_models import companion_profile
        description=source()
        rider=description.party[0]
        rider=replace(rider,pc=replace(rider.pc,strength=2),armour=ArmourLoadout(barding=True))
        state=prepare_pc_melee_state(replace(description,party=(rider,)))
        actor=state.companions[0].snapshot.state.actor_id
        companion=companion_profile(state,actor)
        self.assertTrue(actor_armour(state,actor).barding)
        self.assertNotEqual(companion.characteristics.strength,rider.pc.strength)
        self.assertEqual(external_armour_conditions(state,actor),frozenset())
        self.assertEqual(state.companions[0].snapshot.state.injury.wounds,0)

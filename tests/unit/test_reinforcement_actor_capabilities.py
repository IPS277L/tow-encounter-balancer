"""Actual paid arrivals retain their own mount, anatomy and Magic sources.

One genuine first-birth native prefix supplies the runtime source registry.
Later pure proposed views test capability boundaries without fake late frames.
"""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.support.talent_sources import free_talent
from tests.unit.test_faith_miracle_reinforcements import authored
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementSpec
from towr.domain.magic_models import WizardMagicState
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_actor_models import pc_actor_npc_update
from towr.domain.pc_hand_use_models import pc_actor_usable_hands,pc_actor_free_hands,pc_injury_after_hand_use
from towr.domain.pc_magic_actor_models import (
    actor_wizard,actor_willpower_test,actor_magic_hand,actor_magic_state,actor_magic_update,
    actor_magic_capable,actual_magic_count_actors,initial_npc_magic_for_source,validate_npc_magic,
    magic_count_actors,
)
from towr.domain.pc_magic_source_models import PcWizardProfile,PcSpellId
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_mount_models import (
    CombatMount,initial_npc_mount_for_source,pc_is_mounted,mount_resilience_bonus,
    actor_can_fly,pc_mount_speed,validate_pc_mounts,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind
from towr.domain.armour_models import ArmourLoadout,ShieldKind
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip as G,WeaponItemLocation as L,WeaponItemSource


def capability_source():
    base=reinforcement_source()
    context=base.battlefield.faith_context
    original=context.miracle_offers[0]
    arrival=original.reinforcements[0].arrival
    flying=replace(authored(),gm_confirmation_id=context.gm_confirmation_id,
        can_fly=True,speed=MovementSpeed.FAST)
    armed=replace(authored(),gm_confirmation_id=context.gm_confirmation_id,usable_hands=(G.LEFT,),
        weapons=(WeaponItemSource('own:axe',WeaponKind.AXE,L.HELD,G.LEFT),))
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    armed=replace(armed,definition=replace(armed.definition,attacks=(replace(armed.definition.attacks[0],
        id='own:axe:attack',source_rule_id='authored:axe:attack',hands=RangedWeaponHands.ONE_HANDED),)))
    wizard=replace(npc(),talents=(free_talent(TalentId.WIZARD),),reason=3,willpower=4,
        wizard=PcWizardProfile('human',1,('elementalism',),(PcSpellId.LIGHTNING_BLAST,),True),
        mount=CombatMount.HORSE)
    occupied=replace(wizard,mount=None,armour=ArmourLoadout(shield=ShieldKind.SHIELD))
    specs=tuple(MiracleReinforcementSpec(identifier,source,arrival,original.reinforcements[0].disposition,
        nature=original.reinforcements[0].nature) for identifier,source in (
            ('flyer',flying),('armed',armed),('wizard',wizard),('occupied',occupied)))
    return replace(base,battlefield=replace(base.battlefield,
        faith_context=replace(context,miracle_offers=(replace(original,reinforcements=specs),))))


class ReinforcementActorCapabilityTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=prepare_pc_melee_state(capability_source())
        cls.proof=build_pc_miracle(cls.before,'pc','gm:reinforcements')
        cls.state=PcMeleeStep(cls.before,cls.proof).state
        cls.actors={row.source.arrival.spec.id:row.source.actor_id for row in cls.state.reinforcements}

    def test_innate_flight_and_speed_use_full_source_without_inventing_a_ridden_mount(self):
        actor=self.actors['flyer']
        self.assertFalse(pc_is_mounted(self.state,actor))
        self.assertTrue(actor_can_fly(self.state,actor))
        self.assertEqual(pc_mount_speed(self.state,actor,MovementSpeed.NORMAL),MovementSpeed.FAST)
        self.assertEqual(pc_mount_speed(self.state,actor,MovementSpeed.SLOW),MovementSpeed.SLOW)
        self.assertEqual(mount_resilience_bonus(self.state,actor),0)
        self.assertFalse(any(row.actor_id==actor for row in self.state.mounts))
        self.assertIsNone(initial_npc_mount_for_source(self.state.enemy(actor)))

    def test_generated_rider_uses_its_actual_mount_and_cold_bank_membership(self):
        actor=self.actors['wizard']
        mount=initial_npc_mount_for_source(self.state.enemy(actor))
        self.assertIs(mount.mount,CombatMount.HORSE)
        self.assertTrue(pc_is_mounted(self.state,actor))
        self.assertEqual(pc_mount_speed(self.state,actor,MovementSpeed.NORMAL),MovementSpeed.FAST)
        self.assertEqual(mount_resilience_bonus(self.state,actor),1)
        self.assertFalse(actor_can_fly(self.state,actor))
        validate_pc_mounts(self.state)
        missing=MorrPhysicalView(self.state,{'mounts':tuple(row for row in self.state.mounts if row.actor_id!=actor)})
        with self.assertRaises(ValueError):validate_pc_mounts(missing)
        with self.assertRaises(ValueError):pc_is_mounted(missing,actor)

    def test_natural_full_body_has_no_assumed_human_hands_or_casting_hand(self):
        actor=self.actors['flyer']
        self.assertEqual(pc_actor_usable_hands(self.state,actor),())
        self.assertEqual(pc_actor_free_hands(self.state,actor),())
        self.assertIsNone(actor_magic_hand(self.state,actor))
        self.assertIsNone(actor_wizard(self.state,actor))
        self.assertFalse(actor_magic_capable(self.state,actor))
        with self.assertRaises(ValueError):pc_injury_after_hand_use(self.state,actor,CombatActionKind.IMPROVISE,(G.LEFT,))

    def test_explicit_equipped_full_body_uses_only_declared_actual_hand(self):
        actor=self.actors['armed']
        self.assertEqual(pc_actor_usable_hands(self.state,actor),(G.LEFT,))
        self.assertEqual(pc_actor_free_hands(self.state,actor),())
        self.assertIs(actor_magic_hand(self.state,actor),PcWeaponHand.LEFT)
        self.assertIsNone(actor_wizard(self.state,actor))
        self.assertFalse(actor_can_fly(self.state,actor))
        with self.assertRaises(ValueError):pc_injury_after_hand_use(self.state,actor,None,(G.RIGHT,))

    def test_arriving_wizard_owns_separate_pool_and_hand_without_borrowing_priest_resources(self):
        actor=self.actors['wizard'];other=self.actors['occupied']
        source=self.state.enemy(actor).definition.generated_components
        self.assertIs(actor_wizard(self.state,actor),source.wizard)
        self.assertTrue(actor_magic_capable(self.state,actor))
        self.assertEqual(actor_magic_hand(self.state,actor),PcWeaponHand.LEFT)
        self.assertIs(actor_magic_hand(self.state,other),PcWeaponHand.LEFT)
        self.assertEqual(actor_magic_state(self.state,actor),WizardMagicState())
        self.assertEqual(initial_npc_magic_for_source(self.state.enemy(actor)).actor_id,actor)
        self.assertEqual(set(actual_magic_count_actors(self.state)),{actor,other})
        self.assertEqual(magic_count_actors(self.state.source),())
        before=actor_magic_state(self.state,other)
        changed=replace(actor_magic_state(self.state,actor),miscast_dice=2)
        view=MorrPhysicalView(self.state,actor_magic_update(self.state,actor,changed))
        self.assertEqual(actor_magic_state(view,actor),changed)
        self.assertEqual(actor_magic_state(view,other),before)
        self.assertEqual(self.state.participant('pc').fate,self.before.participant('pc').fate)
        validate_npc_magic(self.state)
        missing=MorrPhysicalView(self.state,{'npc_magic':tuple(row for row in self.state.npc_magic if row.actor_id!=actor)})
        with self.assertRaises(ValueError):validate_npc_magic(missing)

    def test_full_and_generated_willpower_keep_their_own_declared_reason_and_skill(self):
        for name,reason,willpower in (('flyer',2,4),('wizard',3,4)):
            actor=self.actors[name]
            with self.subTest(name=name):
                test=actor_willpower_test(self.state,actor,'actual:willpower:'+name)
                self.assertEqual((test.profile.base_dice,test.profile.threshold),(reason,willpower))
                self.assertEqual(test.id,'actual:willpower:'+name)

    def test_foreign_actor_cannot_borrow_a_mount_wizard_or_full_creature_profile(self):
        for query in (pc_is_mounted,actor_can_fly,actor_wizard,pc_actor_usable_hands):
            with self.subTest(query=query.__name__),self.assertRaises(ValueError):query(self.state,'foreign:actor')
        with self.assertRaises(ValueError):actor_willpower_test(self.state,'foreign:actor','foreign:test')
        with self.assertRaises(TypeError):initial_npc_mount_for_source(object())
        with self.assertRaises(TypeError):initial_npc_magic_for_source(object())

"""Pure C55 item/source bindings and ordinary component inventory views."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_reinforcement_json import ranged_creature
from tests.unit.test_faith_miracle_reinforcements import authored
from tests.unit.test_pc_npc_weapon_inventory import component, source_for, view
from towr.domain.attack_models import ConditionOnHitSpec, DamageProfile
from towr.domain.condition_models import Condition
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.pc_npc_ranged_models import (
    initial_pc_npc_inventory_sources, npc_ranged_inventory_updates,
    npc_ranged_weapon_from_unit, pc_active_npc_ranged_profile, validate_pc_npc_ranged_weapons,
)
from towr.domain.pc_npc_ranged_source_models import (
    PcNpcRangedReloadHandPolicy, pc_npc_ranged_policy, pc_npc_ranged_policy_for_creature,
    pc_npc_ranged_profile,
)
from towr.domain.pc_npc_weapon_inventory import npc_equipped_attack_profile, npc_selected_weapon_profile
from towr.domain.ranged_weapon_profiles import RangedWeaponHands, RangedWeaponRange
from towr.domain.reload_models import begin_reload_cycle
from towr.domain.test_models import InlineProfile, Skill
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import (
    WeaponGrip, WeaponItemLocation, WeaponItemSource, weapon_reload_cycle_id,
)


def pistol_creature():
    source=ranged_creature()
    # This fixture declares the actual Pistol armour trait, not an arbitrary
    # authored shot which happens to use the same Damage number.
    return replace(source,definition=replace(source.definition,
        attacks=(replace(source.definition.attacks[0],ignores_armour=True),)))


def axe_creature():
    source=authored()
    weapon=WeaponItemSource('own:axe',WeaponKind.AXE,WeaponItemLocation.HELD,WeaponGrip.LEFT)
    attack=NpcAttackProfile('authored:axe','authored:axe-source',Skill.MELEE,InlineProfile(3,4),
        DamageProfile(5),RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,RangedWeaponHands.ONE_HANDED)
    return replace(source,definition=replace(source.definition,attacks=(attack,)),weapons=(weapon,),
        usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))


class ReinforcementNpcInventoryTests(TestCase):
    def test_full_ranged_profile_uses_actual_high_ratings_and_permissions(self):
        source=pistol_creature()
        policy=pc_npc_ranged_policy_for_creature(source,'arrived:shooter')
        self.assertEqual(policy.actor_id,'arrived:shooter')
        self.assertIs(policy.has_blackpowder_lore,True)
        self.assertIs(policy.has_blackpowder_kit,True)
        self.assertIs(policy.ammunition_supply_confirmed,True)
        self.assertIs(policy.reload_hand_policy,PcNpcRangedReloadHandPolicy.TWO_AVAILABLE_HANDS)
        profile=pc_npc_ranged_profile(source.definition,WeaponKind.PISTOL,creature_source=source)
        self.assertEqual(profile.dexterity_profile.base_dice,source.characteristics.initiative)
        self.assertEqual(profile.dexterity_profile.threshold,source.skills.dexterity)
        self.assertEqual(profile.awareness_profile.threshold,source.skills.awareness)
        self.assertEqual(source.characteristics.ballistic_skill,8)
        self.assertEqual(source.skills.shooting,9)

    def test_full_physical_attack_preserves_exact_declared_identity_and_effect(self):
        source=pistol_creature()
        hit=ConditionOnHitSpec(Condition.DRAINED,'actual:creature:hit')
        source=replace(source,definition=replace(source.definition,
            attacks=(replace(source.definition.attacks[0],secondary_effects=(hit,)),)))
        actual=npc_equipped_attack_profile(source,'own:gun',WeaponGrip.LEFT)
        self.assertIs(actual,source.definition.attacks[0])
        self.assertEqual(actual.id,'authored:shot')
        self.assertEqual(actual.source_rule_id,'authored:shot-source')
        self.assertEqual(actual.secondary_effects,(hit,))
        self.assertEqual(actual.damage,DamageProfile(5))
        self.assertTrue(actual.ignores_armour)

    def test_equipped_primary_damage_trait_and_identity_ambiguity_rejected(self):
        source=pistol_creature()
        for attack in (replace(source.definition.attacks[0],damage=DamageProfile(6)),
                replace(source.definition.attacks[0],ignores_armour=False)):
            wrong=replace(source,definition=replace(source.definition,attacks=(attack,)))
            with self.subTest(attack=attack),self.assertRaises(ValueError):
                npc_equipped_attack_profile(wrong,'own:gun',WeaponGrip.LEFT)
        duplicate=replace(source.definition.attacks[0],id='other:shot')
        ambiguous=replace(source,definition=replace(source.definition,
            attacks=(*source.definition.attacks,duplicate)))
        with self.assertRaises(ValueError):npc_equipped_attack_profile(ambiguous,'own:gun',WeaponGrip.LEFT)

    def test_physical_full_melee_uses_declared_stats_and_real_item(self):
        source=axe_creature()
        actual=npc_equipped_attack_profile(source,'own:axe',WeaponGrip.LEFT)
        self.assertIs(actual,source.definition.attacks[0])
        self.assertEqual(actual.test_profile,InlineProfile(3,4))
        self.assertEqual(actual.damage,DamageProfile(5))
        with self.assertRaises(ValueError):npc_equipped_attack_profile(source,'foreign:axe',WeaponGrip.LEFT)
        with self.assertRaises(ValueError):npc_equipped_attack_profile(source,'own:axe',WeaponGrip.BOTH)
        with self.assertRaises(TypeError):npc_equipped_attack_profile(source,'own:axe','left')
        one_hand=replace(source,usable_hands=(WeaponGrip.LEFT,))
        with self.assertRaises(ValueError):npc_equipped_attack_profile(one_hand,'own:axe',WeaponGrip.RIGHT)

    def test_natural_attack_cannot_be_substituted_for_a_physical_weapon(self):
        source=axe_creature()
        natural=replace(source.definition.attacks[0],hands=None)
        source=replace(source,definition=replace(source.definition,attacks=(natural,)))
        with self.assertRaises(ValueError):npc_equipped_attack_profile(source,'own:axe',WeaponGrip.LEFT)
        with self.assertRaises(ValueError):npc_equipped_attack_profile(authored(),'own:axe',WeaponGrip.LEFT)

    def test_generated_factory_and_source_policy_remain_canonical(self):
        source=component(GeneratedWeapon.PISTOL)
        original=source_for(source)
        state=view(original)
        self.assertIs(pc_npc_ranged_policy(state,'npc1'),original.npc_ranged_policies[0])
        attack=npc_selected_weapon_profile(state,'npc1')
        self.assertEqual(attack,npc_equipped_attack_profile(source,source.weapons[0].id,WeaponGrip.LEFT))
        self.assertEqual(initial_pc_npc_inventory_sources(state),state.enemies)
        self.assertEqual(pc_active_npc_ranged_profile(state,'npc1').strength,source.strength)

    def test_owner_bank_resource_update_preserves_every_other_unit(self):
        state=view(source_for(component(),component()))
        actor=state.enemies[0].state.actor_id
        before=state.enemies[0].state.weapon_inventory.active
        gun=npc_ranged_weapon_from_unit(before)
        spent=begin_reload_cycle(gun,weapon_reload_cycle_id(gun.weapon_instance_id,1))
        updates=npc_ranged_inventory_updates(state,actor,spent)
        self.assertEqual(tuple(updates),('enemies',))
        self.assertEqual(updates['enemies'][1],state.enemies[1])
        self.assertEqual(updates['enemies'][0].state.weapon_inventory.active.reload,spent)
        self.assertTrue(state.enemies[0].state.weapon_inventory.active.reload.loaded)
        self.assertEqual(updates['enemies'][0].state.weapon_inventory.active.source,before.source)

    def test_cold_inventory_rejects_replaced_finite_resource_source(self):
        state=view(source_for(component()))
        validate_pc_npc_ranged_weapons(state)
        forged=deepcopy(state)
        object.__setattr__(forged.enemies[0].state.weapon_inventory.items[0].source,'initially_loaded',False)
        with self.assertRaises((TypeError,ValueError)):validate_pc_npc_ranged_weapons(forged)

    def test_full_source_definition_and_kind_cannot_be_borrowed_by_ranged_profile(self):
        source=pistol_creature()
        with self.assertRaises(ValueError):pc_npc_ranged_profile(
            replace(source.definition,id='authored:other'),WeaponKind.PISTOL,creature_source=source)
        with self.assertRaises(ValueError):pc_npc_ranged_profile(source.definition,WeaponKind.SHORTBOW,creature_source=source)
        with self.assertRaises(ValueError):pc_npc_ranged_policy_for_creature(authored(),'arrived:actor')


class ActualArrivalInventoryTests(TestCase):
    """One actual paid birth; subsequent proposed resource writes are pure views."""

    @classmethod
    def setUpClass(cls):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.faith_creature_source_models import white_wolf_creature_source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_miracle_models import build_pc_miracle
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        specs=tuple(replace(spec,npc=npc) for spec,npc in zip(offer.reinforcements,
            (component(),pistol_creature()),strict=True))
        natural=replace(specs[0],id='natural',npc=white_wolf_creature_source(context.gm_confirmation_id))
        offer=replace(offer,reinforcements=(*specs,natural))
        source=replace(source,battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        cls.before=prepare_pc_melee_state(source)
        cls.proof=build_pc_miracle(cls.before,'pc',offer.id)
        cls.state=PcMeleeStep(cls.before,cls.proof).state

    def test_arrival_policy_and_full_initial_resources_come_from_actual_paid_sources(self):
        state=self.state
        initial=initial_pc_npc_inventory_sources(state)
        self.assertEqual(len(initial),len(state.source.npc_sources)+3)
        self.assertEqual(state.source,self.before.source)
        for row in state.reinforcements[:2]:
            actor=row.source.actor_id
            self.assertNotIn(actor,state.source.npc_activation_order)
            self.assertIs(row.source.proof,self.proof)
            self.assertEqual(next(value for value in initial if value.state.actor_id==actor),
                row.source.initial_snapshot)
            self.assertIsNotNone(pc_npc_ranged_policy(state,actor))
            self.assertEqual(npc_selected_weapon_profile(state,actor),npc_equipped_attack_profile(
                row.source.npc,row.snapshot.state.weapon_inventory.active.source_item_id,
                row.snapshot.state.weapon_inventory.active.grip))
        full=state.reinforcements[1]
        self.assertEqual(pc_active_npc_ranged_profile(state,full.source.actor_id).dexterity_profile.threshold,
            full.source.npc.skills.dexterity)
        self.assertEqual(len(full.snapshot.state.weapon_inventory.items),2)
        validate_pc_npc_ranged_weapons(state)

    def test_arrived_natural_attack_keeps_its_real_profile_without_weapon_use(self):
        from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
        row=self.state.reinforcements[2]
        self.assertIsNone(pc_npc_ranged_policy(self.state,row.source.actor_id))
        self.assertEqual(npc_selected_weapon_profile(self.state,row.source.actor_id),row.source.npc.definition.attacks[0])
        self.assertIsNone(npc_attack_weapon_use(self.state,row.source.actor_id))
        self.assertIsNone(row.snapshot.state.weapon_inventory)

    def test_arrival_resource_write_updates_only_its_actual_body_bank(self):
        state=self.state
        for index,row in enumerate(state.reinforcements[:2]):
            actor=row.source.actor_id
            unit=next(item for item in row.snapshot.state.weapon_inventory.items if item.reload.loaded)
            weapon=npc_ranged_weapon_from_unit(unit)
            spent=begin_reload_cycle(weapon,weapon_reload_cycle_id(unit.id,1))
            updates=npc_ranged_inventory_updates(state,actor,spent)
            self.assertEqual(tuple(updates),('reinforcements',))
            changed=updates['reinforcements'][index]
            self.assertEqual(changed.snapshot.state.weapon_inventory.item(unit.id).reload,spent)
            self.assertIs(changed.source,row.source)
            self.assertEqual(updates['reinforcements'][1-index],state.reinforcements[1-index])
            self.assertEqual(updates['reinforcements'][2],state.reinforcements[2])
            self.assertTrue(row.snapshot.state.weapon_inventory.item(unit.id).reload.loaded)
            self.assertEqual(state.enemies,self.before.enemies)

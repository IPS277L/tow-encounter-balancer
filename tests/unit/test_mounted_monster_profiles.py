"""Physical rideable Monstrosity sources, GM1.1 VII174/177/179/180."""
from dataclasses import fields, replace
from unittest import TestCase

from towr.domain.attack_models import ConditionOnHitSpec, ProneBeforeGiveGroundSpec
from towr.domain.condition_models import Condition
from towr.domain.monstrosity_models import MonstrosityReactionKind
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_mount_companion_sources import (
    MountCompanionCharacteristics, initial_mount_companion_snapshot, mount_companion_profile,
)
from towr.domain.pc_mount_models import CombatMount, MONSTROSITY_MOUNTS
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide


class MountedMonsterProfileTests(TestCase):
    def test_book_characteristics_skills_and_injury_policies(self):
        profiles = {
            CombatMount.BONE_DRAGON: ((4,0,6,6,2,4,2,1), (1,5,4,4,3,4,3), 9,5,3),
            CombatMount.GRIFFON: ((5,0,6,5,4,4,2,1), (1,4,4,3,4,4,4), 7,4,2),
            CombatMount.FOREST_DRAGON: ((6,0,7,6,4,4,3,2), (3,5,4,3,3,4,4), 9,6,3),
            CombatMount.WYVERN: ((5,0,6,6,3,4,1,1), (1,5,4,3,3,3,3), 8,4,3),
        }
        self.assertEqual(set(profiles),set(MONSTROSITY_MOUNTS))
        for kind, (characteristics, skills, resilience, limit, flight_threshold) in profiles.items():
            with self.subTest(kind=kind):
                profile = mount_companion_profile(kind)
                self.assertEqual(tuple(getattr(profile.characteristics, field.name)
                    for field in fields(MountCompanionCharacteristics)), characteristics)
                self.assertEqual((profile.skills.default,profile.skills.melee,profile.skills.brawn,
                    profile.skills.endurance,profile.skills.awareness,profile.skills.athletics,
                    profile.skills.willpower),skills)
                for skill in (Skill.DEFENCE,Skill.SHOOTING,Skill.THROWING,Skill.TOIL,Skill.SURVIVAL,
                        Skill.DEXTERITY,Skill.STEALTH,Skill.RECALL,Skill.LEADERSHIP,Skill.CHARM):
                    self.assertEqual(profile.skill_rating(skill),skills[0])
                definition = profile.definition
                self.assertIs(definition.injury_policy,TargetInjuryPolicy.MONSTROSITY)
                self.assertEqual(definition.resilience.total,resilience)
                self.assertEqual(definition.resilience.without_armour,characteristics[3])
                self.assertTrue(definition.resilience.is_armoured)
                self.assertEqual(definition.wound_limit,limit)
                self.assertEqual(definition.monstrosity.flight_lost_from_wounds,flight_threshold)
                bone_dragon = kind is CombatMount.BONE_DRAGON
                self.assertIs(definition.monstrosity.reaction,MonstrosityReactionKind.UNDEAD
                    if bone_dragon else MonstrosityReactionKind.FLIGHT)
                self.assertTrue(profile.can_fly)
                self.assertEqual(definition.monstrosity.fly,bone_dragon)
                self.assertEqual(profile.undead,bone_dragon)
                self.assertFalse(profile.fearsome)  # Terrifying has its own effect.
                self.assertIs(profile.speed,MovementSpeed.FAST)
                self.assertEqual(len(definition.protection),1)
                self.assertIs(definition.protection[0].skill,Skill.ATHLETICS)
                self.assertEqual(definition.protection[0].test_profile.base_dice,4)
                self.assertEqual(definition.protection[0].test_profile.threshold,3 if kind is CombatMount.WYVERN else 4)

    def test_printed_attacks_retain_distinct_trigger_conditions(self):
        expected = {
            CombatMount.BONE_DRAGON: (('wicked_claws',Skill.MELEE,4,5,7),('stomp_attack',Skill.BRAWN,6,4,5)),
            CombatMount.GRIFFON: (('wicked_claws',Skill.MELEE,5,4,7),('serrated_maw',Skill.MELEE,5,4,6),
                ('stomp_attack',Skill.BRAWN,6,4,5)),
            CombatMount.FOREST_DRAGON: (('wicked_claws',Skill.MELEE,6,5,8),('serrated_maw',Skill.MELEE,6,5,7),
                ('stomp_attack',Skill.BRAWN,7,4,6)),
            CombatMount.WYVERN: (('rancid_bite',Skill.MELEE,5,5,7),('venomous_tail',Skill.BRAWN,6,4,6)),
        }
        for kind, rows in expected.items():
            with self.subTest(kind=kind):
                definition = mount_companion_profile(kind).definition
                self.assertEqual(tuple((attack.id,attack.skill,attack.test_profile.base_dice,
                    attack.test_profile.threshold,attack.damage.base) for attack in definition.attacks),rows)
                self.assertTrue(all(attack.hands is None for attack in definition.attacks))
                self.assertTrue(all(attack.test_profile.maximum_dice == 2*attack.test_profile.base_dice
                    for attack in definition.attacks))
                attacks = definition.monstrosity.natural_attacks
                for source, attack in zip(attacks,definition.attacks,strict=True):
                    prone = source.id == 'wicked_claws' and kind in (CombatMount.BONE_DRAGON,CombatMount.GRIFFON)
                    drained = (source.id == 'serrated_maw' and kind is CombatMount.FOREST_DRAGON
                        or source.id == 'venomous_tail')
                    self.assertEqual(source.prone_on_hit,prone)
                    self.assertEqual(source.drained_on_hit,drained)
                    self.assertEqual(source.prone_only,source.id == 'serrated_maw' and kind is CombatMount.GRIFFON)
                    self.assertEqual(source.untargeted_enemies,source.id == 'stomp_attack' and kind is CombatMount.FOREST_DRAGON)
                    if prone:
                        effect, = attack.secondary_effects
                        self.assertIs(type(effect),ProneBeforeGiveGroundSpec)
                    elif drained:
                        effect, = attack.secondary_effects
                        self.assertIs(type(effect),ConditionOnHitSpec)
                        self.assertIs(effect.condition,Condition.DRAINED)
                    else:
                        self.assertEqual(attack.secondary_effects,())

    def test_separate_companion_snapshots_and_strict_printed_sources(self):
        for kind in MONSTROSITY_MOUNTS:
            for side in CombatSide:
                with self.subTest(kind=kind,side=side):
                    profile = mount_companion_profile(kind)
                    first = initial_mount_companion_snapshot('rider:mount',side,kind)
                    second = initial_mount_companion_snapshot('other:mount',side,kind)
                    self.assertIs(first.state.side,side)
                    self.assertIsNot(first.state.injury,second.state.injury)
                    self.assertEqual(first.state.injury.wounds,0)
                    self.assertEqual(first.state.injury.wound_limit,profile.definition.wound_limit)
                    self.assertEqual(first.state.available_attack_ids,tuple(attack.id for attack in profile.definition.attacks))
                    self.assertFalse(hasattr(first.state,'fate'))
                    self.assertFalse(first.state.wields_weapon)
                    self.assertEqual(first.definition.talents,())
                    with self.assertRaises(ValueError):
                        replace(profile,can_fly=False)
                    with self.assertRaises(ValueError):
                        replace(profile,definition=replace(profile.definition,
                            monstrosity=replace(profile.definition.monstrosity,flight_lost_from_wounds=1)))
                    with self.assertRaises(ValueError):
                        mount_companion_profile(kind,barding=True)

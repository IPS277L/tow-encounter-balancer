"""Crown of Antlers and confirmed Monstrosity Terrifying (GM1.1 VII153,176)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from towr.domain.condition_models import Condition
from towr.domain.monstrosity_models import MonstrosityNaturalAttack,MonstrosityReactionKind,MonstrositySource
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_natural_combat_models import NpcNaturalCombatSource
from towr.domain.pc_crown_models import MIGHTY_ANTLERS_CHARGE_RULE_ID
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
from towr.domain.pc_monstrosity_models import TERRIFYING_RULE_ID
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide,CrownOfAntlersGrant


def battle(kind,*,distance='medium'):
    source=magic_battle('staff',distance=distance,pc_strength=1,pc_ws=1)
    actor=source.enemy_activation_order[0]
    npc=source.enemies[0].definition.generated_components
    if kind=='stag':
        from towr.domain.brute_wound_models import BruteWoundSource
        npc=replace(npc,weapons=(),weapon_skill=4,melee=3,brawn=3,strength=5,toughness=5,agility=5,
            athletics=4,endurance=3,injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3,
            brute_wounds=BruteWoundSource('gm:stag',drained_from_wounds=2),
            natural_combat=NpcNaturalCombatSource('gm:stag',(
                MonstrosityNaturalAttack('mighty_antlers',Skill.MELEE,1),
                MonstrosityNaturalAttack('trample',Skill.BRAWN,0,prone_only=True)),
                MovementSpeed.FAST,fearsome=True,crown_of_antlers=True))
    else:
        npc=replace(npc,weapons=(),weapon_skill=5,melee=4,brawn=4,strength=5,toughness=5,
            injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=4,
            monstrosity=MonstrositySource(1,MonstrosityReactionKind.UNSTEADY,'gm:terrifying',
                (MonstrosityNaturalAttack('claw',Skill.MELEE,1),),terrifying=kind=='terrifying'))
    return replace(source,enemies=(npc.participant(actor),),facts=replace(source.facts,no_ambush=False),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


class StagTerrifyingTests(TestCase):
    def test_charge_creates_actual_prone_then_same_target_paid_trample(self):
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        source=battle('stag')
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        first,second=tuple(event for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is PcAttackProof
            and event.request.actor_id==actor)
        self.assertEqual(first.weapon_intent.natural_attack.id,'mighty_antlers')
        self.assertIsNotNone(first.request.charge_movement)
        self.assertTrue(first.execution.resolution.target_state.conditions.has(Condition.PRONE))
        self.assertIn(MIGHTY_ANTLERS_CHARGE_RULE_ID,tuple(row.rule_id for row in first.request.kernel_request.attack.secondary_effects))
        self.assertIs(type(second.execution.slot.crown_of_antlers),CrownOfAntlersGrant)
        self.assertEqual(second.weapon_intent.natural_attack.id,'trample')
        self.assertEqual(second.weapon_intent.attack_skill,Skill.BRAWN)
        self.assertIsNone(second.request.charge_movement)
        self.assertEqual(second.request.target_id,first.request.target_id)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))

    def test_ordinary_antlers_cannot_invent_prone_or_trample(self):
        source=battle('stag',distance='close')
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        first,=tuple(event for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is PcAttackProof
            and event.request.actor_id==actor)
        self.assertIsNone(first.request.charge_movement)
        self.assertFalse(first.execution.resolution.target_state.conditions.has(Condition.PRONE))
        self.assertTrue(any(row.rule_id.endswith(':fearsome') for row in first.request.kernel_request.attack.secondary_effects))

    def test_crown_actual_give_ground_then_fearsome(self):
        from towr.domain.pc_give_ground_models import PcGiveGroundProof
        from towr.domain.pc_fight_as_one_models import pc_crown_give_ground_destination
        source=replace(battle('stag',distance='close'),max_rounds=2)
        result=run_native(self,source,Constant(1))
        retreat,=tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcGiveGroundProof)
        actor=source.enemy_activation_order[0]
        self.assertEqual(pc_crown_give_ground_destination(retreat.source,'pc',actor,
            ((False,'arena:zone:-1'),(False,'arena:zone:1'))),'arena:zone:-1')
        self.assertEqual(retreat.state.battlefield.spatial.placement_for('pc').zone_id,'arena:zone:-1')
        self.assertTrue(any(step.state.participant('pc').injury.conditions.has(Condition.BROKEN)
            for step in result.steps))

    def test_explicit_terrifying_source_only(self):
        for kind in ('terrifying','ordinary'):
            with self.subTest(kind=kind):
                source=battle(kind,distance='close')
                # The default deliberately high Toughness would produce only
                # the ordinary Staggered condition with no Wound or retreat.
                member=source.party[0]
                source=replace(source,party=(replace(member,pc=replace(member.pc,toughness=5)),))
                actor=source.enemy_activation_order[0]
                first=first_step(source,PcAttackProof,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
                effects=pc_melee_proof_event(first.proof).request.kernel_request.attack.secondary_effects
                self.assertEqual(any(row.rule_id==TERRIFYING_RULE_ID for row in effects),kind=='terrifying')
                # This actual Close hit causes Give Ground or Wound, so run
                # through the ordinary consequence queue to see Broken.
                result=run_native(self,source,Constant(1))
                self.assertEqual(any(step.state.participant('pc').injury.conditions.has(Condition.BROKEN)
                    for step in result.steps),kind=='terrifying')

    def test_full_book_stag_source(self):
        from towr.domain.book_natural_creature_sources import great_stag_creature_source
        from towr.domain.pc_reinforcement_arrival_models import validate_reinforcement_creature_execution_source
        from tests.unit.test_faith_reinforcement_json import spec,parse,validator
        from towr.adapters._faith_reinforcement_json import reinforcements_document
        card=great_stag_creature_source('gm:stag')
        validate_reinforcement_creature_execution_source(card)
        self.assertEqual(card.definition.resilience.total,5)
        self.assertEqual(card.definition.brute_wounds.drained_from_wounds,2)
        self.assertEqual(tuple((row.test_profile.base_dice,row.test_profile.threshold,row.damage.base)
            for row in card.definition.attacks),((4,3,6),(5,3,5)))
        protection,=card.definition.protection
        self.assertEqual((protection.test_profile.base_dice,protection.test_profile.threshold),(5,4))
        specs=(spec(identifier='stag',npc=card),)
        wire=reinforcements_document(specs)
        validator().validate(wire)
        self.assertEqual(parse(wire),specs)

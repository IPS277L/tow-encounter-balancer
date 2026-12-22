"""Tomb King aura and scoped Slow manoeuvre access (GM1.1 VII173–174)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.faith_undead_prayer_models import UndeadMind
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_battlefield_models import PcAirspaceSpec, with_actor_placement
from towr.domain.pc_battlefield_manoeuvre_models import (
    PcBattlefieldChargeProof, pc_battlefield_actor_speed,
)
from towr.domain.pc_melee_result_models import PcAttackProof, initial_pc_melee_state, pc_melee_proof_event
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.pc_my_will_be_done_models import (
    MY_WILL_MELEE_DIE, my_will_manoeuvre_speed, my_will_protection_modifiers,
    actor_is_tomb_king,
)
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.domain.undead_creature_models import UndeadCreature


def kings_battle(*, mounted=False, two=False, distance='close', undead=True, ambush=False):
    source = magic_battle('sword',count=3 if two else 2,distance=distance,pc_strength=1)
    source=replace(source,party=tuple(replace(member,pc=replace(member.pc,reason=3,willpower=4)) for member in source.party))
    target,king,*extra = source.enemies
    name = target.state.actor_id
    kind = king.state.actor_id
    npc = replace(king.definition.generated_components,toughness=30,defence=5,athletics=5)
    commander = replace(npc,injury_policy=TargetInjuryPolicy.CHAMPION,
        support=None if mounted else NpcSupportSource('gm:king',my_will_be_done=True),
        mount=CombatMount.BONE_DRAGON if mounted else None,rider_kind=RiderKind.TOMB_KING if mounted else None)
    others=(commander.participant(extra[0].state.actor_id),) if extra else ()
    fact = UndeadCreature(name,'gm:undead',UndeadMind.MINDLESS,speed=MovementSpeed.SLOW)
    return replace(source,enemies=(target,commander.participant(kind),*others),
        facts=replace(source.facts,unmounted=not mounted,no_ambush=not ambush),
        battlefield=replace(source.battlefield,undead_creatures=(fact,) if undead else (),
            airspace=PcAirspaceSpec() if mounted else None,ambushing_side=CombatSide.OPPOSITION if ambush else None))


def placed(state,actor,zone):
    return MorrPhysicalView(state,{'battlefield':with_actor_placement(state.battlefield,actor,zone)})


class MyWillBeDoneTests(PcPreparedAssertions, TestCase):
    def test_native_bonus_applies_to_melee_attack_and_protection_only_once(self):
        source = kings_battle(two=True)
        actor,king,second = source.enemy_activation_order
        result = run_native(self,source,Constant(10))
        attacks = tuple(pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcAttackProof)
        attacking = next(row for row in attacks if row.request.actor_id==actor)
        protecting = next(row for row in attacks if row.request.target_id==actor)
        self.assertEqual(attacking.request.kernel_request.attack.attacker_test.dice_modifiers.count(MY_WILL_MELEE_DIE),1)
        self.assertEqual(protecting.request.kernel_request.attack.defender_test.dice_modifiers.count(MY_WILL_MELEE_DIE),1)
        for row in attacks:
            if row.request.actor_id in (king,second):
                self.assertNotIn(MY_WILL_MELEE_DIE,row.request.kernel_request.attack.attacker_test.dice_modifiers)

    def test_actual_mounted_range_and_no_movement_speed_increase(self):
        for mounted in (False,True):
            with self.subTest(mounted=mounted):
                state = initial_pc_melee_state(kings_battle(mounted=mounted))
                actor,king = state.source.enemy_activation_order
                self.assertTrue(actor_is_tomb_king(state,king))
                self.assertEqual(pc_battlefield_actor_speed(state,actor),MovementSpeed.SLOW)
                origin = state.battlefield.spatial.placement_for(actor).zone_id
                neighbor=state.source.facts.zone_id+':zone:1'
                further=state.source.facts.zone_id+':zone:2'
                self.assertEqual(my_will_protection_modifiers(state,actor,Skill.MELEE),(MY_WILL_MELEE_DIE,))
                state=placed(state,king,neighbor)
                self.assertEqual(my_will_protection_modifiers(state,actor,Skill.MELEE),
                    (MY_WILL_MELEE_DIE,) if mounted else ())
                self.assertEqual(my_will_manoeuvre_speed(state,actor,MovementSpeed.SLOW,neighbor),MovementSpeed.NORMAL)
                self.assertEqual(my_will_manoeuvre_speed(state,actor,MovementSpeed.SLOW,further),MovementSpeed.SLOW)
                self.assertEqual(my_will_manoeuvre_speed(state,actor,MovementSpeed.SLOW,origin),MovementSpeed.SLOW)
                self.assertEqual(my_will_protection_modifiers(state,actor,Skill.BRAWN),())
                self.assertEqual(my_will_protection_modifiers(state,actor,Skill.SHOOTING),())
                state=placed(state,king,further)
                self.assertEqual(my_will_protection_modifiers(state,actor,Skill.MELEE),())
                self.assertEqual(my_will_manoeuvre_speed(state,actor,MovementSpeed.SLOW,further),MovementSpeed.SLOW)

    def test_paid_charge_leaves_kings_zone_without_granting_permanent_speed(self):
        source=kings_battle(distance='medium',ambush=True)
        actor,king=source.enemy_activation_order
        result=run_native(self,source,Constant(10))
        charge,=(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcBattlefieldChargeProof
            and proof.actor_id==actor)
        self.assertEqual(pc_battlefield_actor_speed(charge.source,actor),MovementSpeed.SLOW)
        proof=pc_melee_proof_event(charge.proof)
        self.assertEqual(proof.request.speed,MovementSpeed.NORMAL)
        self.assertTrue(proof.result.attack_allowed)
        self.assertNotEqual(charge.state.battlefield.spatial.placement_for(actor).zone_id,
            charge.state.battlefield.spatial.placement_for(king).zone_id)
        self.assertEqual(pc_battlefield_actor_speed(charge.state,actor),MovementSpeed.SLOW)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_living_ally_gets_no_bonus_and_explicit_source_requires_champion(self):
        source=kings_battle(undead=False)
        state=initial_pc_melee_state(source)
        actor,king=source.enemy_activation_order
        self.assertFalse(my_will_protection_modifiers(state,actor,Skill.MELEE))
        with self.assertRaises(ValueError):
            replace(source.enemies[0].definition.generated_components,support=NpcSupportSource('gm:fake',my_will_be_done=True))

    def test_scoped_move_carefully_enters_terrain_and_closes_paid_slot(self):
        from tests.integration.test_distract_native import first_step
        from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldCarefulProof
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        source=kings_battle(distance='medium',ambush=True)
        soldier,king=source.enemies
        npc=replace(soldier.definition.generated_components,agility=1,athletics=2)
        source=replace(source,enemies=(npc.participant(soldier.state.actor_id),king))
        source=replace(source,battlefield=replace(source.battlefield,zone_features=(PcZoneFeatures(0,difficult_terrain=True),)))
        actor=source.enemy_activation_order[0]
        step=first_step(source,PcBattlefieldCarefulProof,rng=Constant(1),matches=lambda proof:proof.actor_id==actor)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(pc_battlefield_actor_speed(step.source,actor),MovementSpeed.SLOW)
        self.assertEqual(proof.request.free_movement.speed,MovementSpeed.NORMAL)
        self.assertTrue(step.state.round_state.active_turn.action_slots[-1].closed)
        self.assertEqual(pc_battlefield_actor_speed(step.state,actor),MovementSpeed.SLOW)

    def test_drained_ally_and_defeated_king_no_bonus(self):
        source=kings_battle()
        state=initial_pc_melee_state(source)
        actor,king=source.enemy_activation_order
        body=state.enemy(actor)
        drained=replace(body,state=replace(body.state,injury=replace(body.state.injury,
            conditions=body.state.injury.conditions.with_condition(Condition.DRAINED))))
        view=MorrPhysicalView(state,{'enemies':(drained,state.enemy(king))})
        self.assertEqual(my_will_protection_modifiers(view,actor,Skill.MELEE),())
        unavailable=replace(state.enemy(king),state=replace(state.enemy(king).state,injury=replace(state.enemy(king).state.injury,
            conditions=state.enemy(king).state.injury.conditions.with_condition(Condition.DEFENCELESS))))
        view=MorrPhysicalView(state,{'enemies':(state.enemy(actor),unavailable)})
        self.assertEqual(my_will_protection_modifiers(view,actor,Skill.MELEE),())

    def test_explicit_pc_rider_can_command_undead_npc_without_giving_it_fate(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        from towr.domain.pc_necromancy_models import _undead_identity
        source=magic_battle('sword',fate=1)
        enemy_source=replace(source.enemies[0].definition.generated_components,reason=3,willpower=3)
        source=replace(source,enemies=(enemy_source.participant(source.enemies[0].state.actor_id),))
        member=replace(source.party[0],mount=CombatMount.BONE_DRAGON,rider_kind=RiderKind.TOMB_KING)
        enemy=source.enemies[0].state.actor_id
        ally=source.enemies[0].definition.generated_components.participant('undead:ally',side=CombatSide.PLAYERS_AND_ALLIES)
        battlefield=replace(source.battlefield,airspace=PcAirspaceSpec(),undead_creatures=(
            UndeadCreature('undead:ally','gm:undead',UndeadMind.MINDLESS,speed=MovementSpeed.SLOW),))
        decisions=(MinionDefeatDecision('undead:ally',enemy,NpcDefeatDisposition.KNOCKED_OUT,True),
            MinionDefeatDecision(enemy,'undead:ally',NpcDefeatDisposition.KNOCKED_OUT,True))
        source=replace(source,party=(member,),npc_allies=(ally,),player_side_activation_order=('pc','undead:ally'),
            enemy_target_priority=('pc','undead:ally'),npc_defeat_decisions=decisions,
            battlefield=battlefield,facts=replace(source.facts,unmounted=False))
        state=initial_pc_melee_state(source)
        self.assertTrue(actor_is_tomb_king(state,'pc'))
        self.assertEqual(_undead_identity(state,'pc')[:2],(True,UndeadMind.SENTIENT))
        self.assertEqual(my_will_protection_modifiers(state,'undead:ally',Skill.MELEE),(MY_WILL_MELEE_DIE,))
        self.assertEqual(state.participant('pc').fate,member.fate)
        self.assertFalse(hasattr(state.enemy('undead:ally').state,'fate'))

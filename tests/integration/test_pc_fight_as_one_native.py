"""Real shared-loop mounted Talent actions retain their sources and clocks."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,PcAttackProof
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatSide
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
from towr.simulation.pc_melee_process import PcMeleeProcessSession
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


class Ones:
    def randint(self,low,high):
        if (low,high)!=(1,10):raise AssertionError('only actual d10 Tests expected')
        return 1


def ones_for_seed(seed):
    return Ones()


def raw(step):return step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof


def source(*,role='pc',mount=CombatMount.HORSE,enemies=2):
    base=automatic_source(pc_count=2 if role=='enemy' else 1,enemy_count=1 if role=='enemy' else enemies,rounds=1)
    talent=paid_talent(TalentId.FIGHT_AS_ONE)
    party=tuple(replace(row,pc=replace(row.pc,weapon_skill=1 if role=='enemy' else 6,melee=2 if role=='enemy' else 6,strength=1,toughness=20),
        talents=(talent,) if role=='pc' else (),mount=mount if role=='pc' else None,
        rider_kind=RiderKind.HUMAN if role=='pc' and mount in (CombatMount.DEMIGRYPH,CombatMount.PEGASUS,CombatMount.GREAT_STAG) else None)
        for row in base.party)
    enemies=tuple(replace(npc(),weapon_skill=6 if role=='enemy' else 1,
        melee=6 if role=='enemy' else 2,strength=1,toughness=20,
        talents=(talent,) if role=='enemy' else (),mount=mount if role=='enemy' else None,
        rider_kind=RiderKind.HUMAN if role=='enemy' and mount in (CombatMount.DEMIGRYPH,CombatMount.PEGASUS,CombatMount.GREAT_STAG) else None
        ).participant(old.state.actor_id) for old in base.enemies)
    allies=()
    decisions=()
    if role=='ally':
        ally=replace(npc(),weapon_skill=6,melee=6,strength=1,toughness=20,talents=(talent,),
            mount=mount,rider_kind=RiderKind.HUMAN if mount in (CombatMount.DEMIGRYPH,CombatMount.PEGASUS,CombatMount.GREAT_STAG) else None
            ).participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        allies=(ally,)
        decisions=tuple(MinionDefeatDecision(a,b,NpcDefeatDisposition.KILLED,True)
            for a,b in [('ally',row.state.actor_id) for row in enemies]+[(row.state.actor_id,'ally') for row in enemies])
    return replace(base,party=party,enemies=enemies,npc_allies=allies,npc_defeat_decisions=decisions,
        enemy_target_priority=tuple(row.actor_id for row in (*party,*(ally.state for ally in allies))),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG),
        facts=replace(base.facts,can_leave_zone=True,unmounted=False,outnumbering_bonus_approved=False))


def throwing_source(role='enemy'):
    description = source(role=role, mount=CombatMount.BRETONNIAN_WARHORSE)
    bank = description.enemies if role == 'enemy' else description.npc_allies
    before = bank[0]
    thrower = replace(before.definition.generated_components,
        weapons=initial_generated_weapons(GeneratedWeapon.THROWING_SPEAR),
        ballistic_skill=6, throwing=6)
    participant = thrower.participant(before.state.actor_id, side=before.state.side)
    return replace(description, **{
        'enemies' if role == 'enemy' else 'npc_allies': (participant, *bank[1:])})


class _Reached(Exception):pass


def prefix(description,rng=None,*,index=2):
    rows=[]
    def consume(before,proof):
        step=complete_pc_melee_step(before,proof);rows.append(step)
        actual=raw(step)
        if rng is not None and hasattr(rng,'after_step'):rng.after_step(step)
        if type(actual) is PcAttackProof and actual.execution.slot.index==index and (actual.execution.slot.fight_as_one is not None or actual.execution.slot.crown_of_antlers is not None):raise _Reached
        return step.state
    def terminal(state,stop):raise AssertionError(('expected actual mounted extra Attack',stop,
        [(type(raw(row)).__name__,getattr(raw(row),'actor_id',None),
            (raw(row).execution.slot.index,raw(row).request.target_id,
             None if raw(row).mount_attack is None else raw(row).mount_attack.ability.value)
            if type(raw(row)) is PcAttackProof else '') for row in rows]))
    try:_run_pc_melee_loop(prepare_pc_melee_state(description),rng or Ones(),consume,terminal)
    except _Reached:return rows
    raise AssertionError('shared loop did not produce the actual mounted extra Attack')


class FightAsOneNativeTests(TestCase):
    def test_thrown_last_weapon_cannot_replace_the_reserved_mount_attack_with_pickup(self):
        for role in ('enemy', 'ally'):
            with self.subTest(role=role):
                description = throwing_source(role)
                actor = 'minion1' if role == 'enemy' else 'ally'
                rows = prefix(description)
                step = rows[-1]
                proof = raw(step)
                first, = (raw(row) for row in rows if type(raw(row)) is PcAttackProof
                    and raw(row).request.actor_id == actor and raw(row).execution.slot.index == 1)
                self.assertIsNone(first.mount_attack)
                self.assertIsNotNone(first.throwing_inventory)
                self.assertIsNotNone(proof.mount_attack)
                self.assertEqual(proof.request.actor_id, actor)
                self.assertNotEqual(proof.request.target_id, first.request.target_id)
                self.assertEqual(proof.execution.slot.index, 2)
                self.assertIsNotNone(proof.execution.slot.fight_as_one)
                item, = (item for item in step.state.briarroot_dropped_weapons if item.owner_id == actor)
                self.assertIsNotNone(item.ground)
                self.assertFalse(step.state.enemy(actor).state.wields_weapon)
                self.assertTrue(all(slot.executed for slot in step.state.round_state.active_turn.action_slots))
                self.assertEqual(PcMeleeStep(deepcopy(step.source), deepcopy(step.proof)).state, step.state)
                with self.assertRaises((ValueError, TypeError)):
                    complete_pc_melee_step(step.state, step.proof)

    def test_thrown_weapon_and_mount_attack_complete_from_json_in_sequential_and_process(self):
        description = throwing_source()
        document = dict(schema_version='1', kind='pc_melee_simulation',
            request_id='fight-as-one:throwing', ruleset='towr-pg1.4-gmg1.1',
            scenario=scenario_document(description), simulation=dict(master_seed='42', trials=1),
            execution=dict(mode='process', workers=2, batch_size=1))
        command = parse_pc_melee_simulation_request(json.dumps(document))
        self.assertEqual(command.request.scenario, description)
        sequential = run_pc_melee_simulation(command.request, rng_factory=ones_for_seed)
        with PcMeleeProcessSession(workers=command.execution.workers, batch_size=1) as session:
            parallel = session.run(command.request, rng_factory=ones_for_seed)
        self.assertEqual(parallel, sequential)
        self.assertEqual(sequential.records[0].executed_actions, 4)

    def test_pc_uses_a_separate_actual_mount_attack_against_another_enemy(self):
        rows=prefix(source());step=rows[-1];proof=raw(step)
        grant=proof.execution.slot.fight_as_one
        self.assertEqual(grant.first_target_id,'minion1')
        self.assertEqual(proof.request.target_id,'minion2')
        self.assertIsNotNone(proof.mount_attack)
        self.assertEqual(proof.mount_attack.weapon_instance_id,grant.weapon_instance_id)
        self.assertEqual(proof.execution.slot.index,2)
        self.assertEqual(len(step.state.round_state.active_turn.action_slots),2)
        self.assertTrue(all(slot.executed for slot in step.state.round_state.active_turn.action_slots))
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(step.state,step.proof)

    def test_allied_and_enemy_generated_riders_use_the_same_real_grant(self):
        for role,actor in (('ally','ally'),('enemy','minion1')):
            with self.subTest(role=role):
                rows=prefix(source(role=role));step=rows[-1];proof=raw(step)
                grant=proof.execution.slot.fight_as_one
                self.assertEqual(proof.request.actor_id,actor)
                self.assertNotEqual(proof.request.target_id,grant.first_target_id)
                self.assertEqual(proof.mount_attack.weapon_instance_id,grant.weapon_instance_id)
                self.assertEqual(proof.execution.slot.index,2)
                self.assertFalse(hasattr(step.state.enemy(actor).state,'fate'))
                self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)

    def test_each_existing_single_weapon_steed_uses_its_actual_natural_profile(self):
        for mount in (CombatMount.BRETONNIAN_WARHORSE,CombatMount.ELVEN_STEED,
                CombatMount.SKELETAL_STEED,CombatMount.PEGASUS,CombatMount.DEMIGRYPH):
            with self.subTest(mount=mount):
                rows=prefix(source(mount=mount));proof=raw(rows[-1])
                self.assertEqual(proof.mount_attack.source_mount.mount,mount)
                self.assertEqual(proof.execution.slot.fight_as_one.source_mount.mount,mount)
                self.assertEqual(proof.request.kernel_request.attack.attacker_test.profile.pool_cap,8 if mount is CombatMount.DEMIGRYPH else 6)

    def _great_stag_chain(self,crown_first):
        description=source(role='enemy',mount=CombatMount.GREAT_STAG)
        description=replace(description,
            party=tuple(replace(row,pc=replace(row.pc,toughness=3,weapon_skill=1,defence=1,
                agility=1,athletics=1)) for row in description.party),
            enemies=(replace(npc(),weapon_skill=6,melee=6,strength=6,toughness=20,
                talents=(paid_talent(TalentId.FIGHT_AS_ONE),),mount=CombatMount.GREAT_STAG,
                rider_kind=RiderKind.HUMAN).participant('minion1'),))
        class WoundNine(Ones):
            values=()
            def after_step(self,step):
                from towr.domain.turn_models import CombatActionSlotResult
                actual=raw(step)
                if (type(actual) is CombatActionSlotResult and step.state.round_state.active_turn.actor_id=='minion1'
                        and actual.slot.index==(1 if crown_first else 2)):
                    # Six rider/four Antlers dice, one Staggered Protection die, then Wound9.
                    self.values=iter((*([1]*(7 if crown_first else 5)),9))
            def randint(self,low,high):
                return next(self.values,1) if self.values else super().randint(low,high)
        rows=prefix(description,WoundNine(),index=3)
        attacks=tuple(raw(row) for row in rows if type(raw(row)) is PcAttackProof
            and raw(row).request.actor_id=='minion1')
        self.assertEqual(tuple(row.execution.slot.index for row in attacks),(1,2,3))
        self.assertIsNone(attacks[0].mount_attack)
        self.assertEqual(attacks[1].mount_attack.ability.value,'trample' if crown_first else 'antlers')
        self.assertEqual(attacks[2].mount_attack.ability.value,'antlers' if crown_first else 'trample')
        if crown_first:
            self.assertEqual(attacks[0].request.target_id,attacks[1].request.target_id)
            self.assertNotEqual(attacks[0].request.target_id,attacks[2].request.target_id)
        else:
            self.assertNotEqual(attacks[0].request.target_id,attacks[1].request.target_id)
            self.assertEqual(attacks[1].request.target_id,attacks[2].request.target_id)
        self.assertEqual(PcMeleeStep(deepcopy(rows[-1].source),deepcopy(rows[-1].proof)).state,rows[-1].state)



    def test_great_stag_crown_then_fight_executes_only_its_two_distinct_natural_weapons(self):
        self._great_stag_chain(True)

    def test_great_stag_fight_then_crown_uses_the_second_attacks_actual_prone_target(self):
        self._great_stag_chain(False)

    def test_pc_great_stag_charge_grants_actual_trample_without_repeating_charge_or_needing_talent(self):
        description=source(mount=CombatMount.GREAT_STAG)
        rider=replace(description.party[0],talents=())
        description=replace(description,party=(rider,),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.SHORT,RangedWeaponRange.LONG),
            facts=replace(description.facts,all_opponents_close=False))
        rows=prefix(description);proof=raw(rows[-1])
        self.assertIsNotNone(proof.execution.slot.crown_of_antlers)
        self.assertEqual(proof.mount_attack.ability.value,'trample')
        self.assertIsNone(proof.request.charge_movement)
        self.assertEqual(proof.request.target_id,proof.execution.slot.crown_of_antlers.target_id)
        self.assertEqual(proof.weapon_intent.attack_skill.value,'brawn')
        self.assertNotIn('RULE-COMBAT-003:charge-melee-bonus',
            tuple(row.rule_id for row in proof.request.kernel_request.attack.attacker_test.dice_modifiers))

    def test_demigryph_without_a_second_target_retains_one_paid_action_and_precommitted_grim_pair(self):
        from towr.domain.pc_demigryph_models import PcDemigryphIntentProof,PcDemigryphStrikeProof,DemigryphGrimLeg
        from towr.domain.pc_melee_result_models import PcTurnEndProof
        rows=[]
        def consume(before,proof):
            step=complete_pc_melee_step(before,proof);rows.append(step)
            if type(raw(step)) is PcTurnEndProof and raw(step).result.completed_turn.actor_id=='pc1':raise _Reached
            return step.state
        def terminal(state,stop):raise AssertionError(('expected completed actual paired Attack',stop))
        try:_run_pc_melee_loop(prepare_pc_melee_state(source(mount=CombatMount.DEMIGRYPH,enemies=1)),Ones(),consume,terminal)
        except _Reached:pass
        else:self.fail('paired mounted Attack did not finish its actual turn')
        intent,=tuple(raw(row) for row in rows if type(raw(row)) is PcDemigryphIntentProof)
        self.assertIs(intent.grim_leg,DemigryphGrimLeg.CLAWS)
        first,=tuple(raw(row) for row in rows if type(raw(row)) is PcAttackProof)
        strike,=tuple(raw(row) for row in rows if type(raw(row)) is PcDemigryphStrikeProof)
        self.assertEqual(strike.request.parent_receipt,first.execution.slot.execution)
        self.assertEqual(len(raw(rows[-1]).result.completed_turn.action_slots),1)
        self.assertFalse(any(slot.fight_as_one is not None for slot in raw(rows[-1]).result.completed_turn.action_slots))

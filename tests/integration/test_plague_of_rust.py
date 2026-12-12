"""Permanent equipment damage through the native Casting owner."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import GeneratedWeapon, initial_generated_weapons, mage
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.armour_models import ArmourLoadout, BodyArmour, HelmetKind, ShieldKind
from towr.domain.pc_armour_models import actor_armour
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof, initial_pc_melee_state
from towr.domain.pc_rust_models import RUST_RULE_ID, PcRustEffect, PcRustObject, RustDamage, RustObjectKind, rust_damage
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario

OPPONENT = 'generated-npc:1'
SPELL = PcSpellId.PLAGUE_OF_RUST


def object_fact(identity, kind, **facts):
    return dict(id=identity,kind=kind,gm_confirmation_id='gm:'+identity,**facts)


class PlagueOfRustTests(PcPreparedAssertions, TestCase):
    def test_potency_limits_objects_and_countercasting_can_prevent_damage(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_countercasting_models import PcCountercastingProof

        rows = [object_fact('box:'+str(index),'object',zone=0) for index in range(4)]
        source = scenario_for(command_for(SPELL,initial_range='close',count=1,rust_objects=rows))
        caster = source.party[0]
        source = replace(source,party=(replace(caster,pc=replace(caster.pc,willpower=7)),))
        successful = run_pc_melee_scenario(source,PrefixDice((1,1,10)+(1,)*25))
        self.assertEqual(list(rust_damage(successful.state)),['box:0','box:1'])
        dispeller = mage(champion=True)
        dispeller = replace(dispeller,talents=(*dispeller.talents,free_dispeller()),reason=2,willpower=10)
        opposed = replace(source,enemies=(dispeller.participant(OPPONENT),))
        battle = run_pc_melee_scenario(opposed,PrefixDice((1,1,10)+(1,)*25))
        self.assertTrue(any(type(proof) is PcCountercastingProof for proof in battle.state.history))
        self.assertEqual(rust_damage(battle.state),{})

    def test_selected_zone_weapon_damage_then_destruction(self):
        weapon = object_fact('blade','weapon',owner_id=OPPONENT,weapon_source_id='item:1')
        nearby = object_fact('door','object',zone=0)
        distant = object_fact('gate','mechanism',zone=3)
        source = scenario_for(command_for(SPELL,initial_range='close',count=1,rust_objects=[weapon,nearby,distant]))
        source = replace(source,max_rounds=2)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        casts = completed_casting_proofs(battle.state.history)
        self.assertEqual([(cast.targets.selected_target_id,cast.ongoing_origin) for cast in casts],
            [('arena:zone:0',None),('arena:zone:0',None)])
        changes = [step for step in battle.steps if type(step.proof) is PcMagicEffectProof
            and type(step.proof.result) is PcRustEffect]
        self.assertEqual(rust_damage(changes[1].state),{'blade':RustDamage.RUSTED,'door':RustDamage.RUSTED})
        self.assertEqual(rust_damage(battle.state),{'blade':RustDamage.DESTROYED,'door':RustDamage.DESTROYED})
        item, = battle.state.enemy(OPPONENT).state.weapon_inventory.items
        self.assertEqual(item.location.value,'spent')
        attack, = [step.proof for step in battle.steps if type(step.proof) is PcAttackProof
            and step.source.round_state.round_number == 1 and step.proof.request.actor_id == OPPONENT]
        modifiers = attack.request.kernel_request.attack.impact_spec.damage_modifiers
        self.assertIn((RUST_RULE_ID,-1),[(row.rule_id,row.amount) for row in modifiers])
        first = changes[0]
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.source,replace(first.proof,
                result=replace(first.proof.result,damage=RustDamage.DESTROYED)))
        self.assert_same(restored,factory=lambda seed:Constant(1))

    def test_armour_pieces_rebuild_current_resilience_and_lose_traits(self):
        source = scenario_for(command_for(SPELL,initial_range='close',count=1))
        enemy = source.enemies[0].definition.generated_components
        armour = ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY,HelmetKind.HELMET,ShieldKind.SHIELD)
        enemy = replace(enemy,armour=armour,weapons=initial_generated_weapons(GeneratedWeapon.SWORD))
        rows = tuple(PcRustObject(kind.value,kind,'gm:'+kind.value,owner_id=OPPONENT)
            for kind in (RustObjectKind.BODY_ARMOUR,RustObjectKind.HELMET,RustObjectKind.SHIELD))
        source = replace(source,enemies=(enemy.participant(OPPONENT),),max_rounds=2,
            battlefield=replace(source.battlefield,rust_objects=rows))
        battle = run_pc_melee_scenario(source,Constant(1))
        self.assertEqual(initial_pc_melee_state(source).enemy(OPPONENT).state.current_resilience.bonus,3)
        damaged = next(step.state for step in battle.steps if len(rust_damage(step.state)) == 3)
        self.assertEqual(damaged.enemy(OPPONENT).state.current_resilience.bonus,1)
        self.assertEqual(actor_armour(damaged,OPPONENT),armour)
        self.assertEqual(actor_armour(battle.state,OPPONENT),ArmourLoadout())
        self.assertEqual(battle.state.enemy(OPPONENT).state.current_resilience.bonus,0)
        self.assertIsNone(battle.state.enemy(OPPONENT).state.weapon_inventory.shield_hand)

    def test_repair_is_a_gm_fact_between_battles(self):
        source = scenario_for(command_for(SPELL,initial_range='close',count=1))
        enemy = source.enemies[0].definition.generated_components
        armour = ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY)
        source = replace(source,enemies=(replace(enemy,armour=armour).participant(OPPONENT),))
        damaged = PcRustObject('coat',RustObjectKind.BODY_ARMOUR,'gm:coat',owner_id=OPPONENT,initially_rusted=True)
        for previous, bonus in ((damaged,1),(replace(damaged,repair_confirmation_id='gm:smith'),2)):
            with self.subTest(bonus=bonus):
                encounter = replace(source,battlefield=replace(source.battlefield,rust_objects=(previous,)))
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(encounter))).request.scenario
                self.assertEqual(restored,encounter)
                self.assertEqual(initial_pc_melee_state(restored).enemy(OPPONENT).state.current_resilience.bonus,bonus)
                expected = RustDamage.DESTROYED if bonus == 1 else RustDamage.RUSTED
                self.assertIs(rust_damage(run_pc_melee_scenario(restored,Constant(1)).state)['coat'],expected)

    def test_temporarily_enchanted_weapon_is_outside_the_spell(self):
        from towr.domain.pc_magic_models import spell_plan
        from towr.domain.turn_models import CombatSide

        weapon = object_fact('blade','weapon',owner_id=OPPONENT,weapon_source_id='item:1')
        source = scenario_for(command_for(SPELL,initial_range='close',count=1,rust_objects=[weapon]))
        enemy = mage(champion=True)
        blade, = initial_generated_weapons(GeneratedWeapon.SWORD)
        enemy = replace(enemy,willpower=10,weapons=(replace(blade,id='item:1'),),
            wizard=replace(enemy.wizard,memorised_spells=(PcSpellId.FLAMING_SWORD,)))
        source = replace(source,enemies=(enemy.participant(OPPONENT),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(source,Constant(1))
        cast, = [cast for cast in completed_casting_proofs(battle.state.history) if cast.targets]
        self.assertIs(cast.spell_id,PcSpellId.FLAMING_SWORD)
        self.assertEqual(rust_damage(battle.state),{})
        self.assertIsNone(spell_plan(battle.state,'pc',2,only_spell=SPELL).spell)

    def test_npc_caster_disables_a_declared_chariot_mechanism(self):
        from tests.integration.test_steer_clear_native import chariot_request
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_chariot_models import PcChariotControlProof
        from towr.domain.turn_models import CombatSide

        raw = chariot_request()
        raw['scene']['rust_objects'] = [object_fact('chariot','mechanism',zone=0)]
        source = scenario_for(parse_dynamic_encounter_request(json.dumps(raw)))
        enemy = mage(champion=True)
        enemy = replace(enemy,willpower=10,wizard=replace(enemy.wizard,memorised_spells=(SPELL,)))
        source = replace(source,enemies=(enemy.participant(OPPONENT),),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(source,Constant(1))
        self.assertIs(rust_damage(battle.state)['chariot'],RustDamage.RUSTED)
        self.assertFalse(any(type(step.proof) is PcChariotControlProof for step in battle.steps))
        cast, = [cast for cast in completed_casting_proofs(battle.state.history) if cast.targets]
        self.assertEqual(cast.actor_id,OPPONENT)
        self.assertIsNone(cast.glorious)

    def test_destroyed_barding_is_removed_from_the_rider_and_mount_body(self):
        from towr.domain.pc_companion_models import mount_companion_actor_id
        from towr.domain.pc_mount_models import CombatMount

        source = scenario_for(command_for(SPELL,initial_range='close',count=1))
        enemy = source.enemies[0].definition.generated_components
        enemy = replace(enemy,mount=CombatMount.HORSE,armour=ArmourLoadout(barding=True))
        row = PcRustObject('barding',RustObjectKind.BARDING,'gm:barding',owner_id=OPPONENT)
        source = replace(source,enemies=(enemy.participant(OPPONENT),),max_rounds=2,
            facts=replace(source.facts,unmounted=False),battlefield=replace(source.battlefield,rust_objects=(row,)))
        result = run_pc_melee_scenario(source,Constant(1))
        changes = [step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and type(step.proof.result) is PcRustEffect]
        self.assertEqual(len(changes),2)
        mount = mount_companion_actor_id(OPPONENT)
        initial = next(row.snapshot for row in changes[0].source.companions if row.snapshot.state.actor_id==mount)
        rusted = next(row.snapshot for row in changes[0].state.companions if row.snapshot.state.actor_id==mount)
        self.assertEqual((initial.state.current_resilience.bonus,rusted.state.current_resilience.bonus),(1,0))
        self.assertFalse(actor_armour(changes[1].state,OPPONENT).barding)
        self.assertIs(rust_damage(changes[1].state)['barding'],RustDamage.DESTROYED)

    def test_destroyed_pc_shield_frees_the_actual_hand(self):
        from towr.domain.pc_melee_models import (
            PcShieldHandConflictPolicy, PcShieldLoadout, PcShieldRecoveryPolicy, PcWeaponHand,
        )
        from towr.domain.pc_shield_models import pc_shield_resilience, PcShieldLocation
        from towr.domain.turn_models import CombatSide

        source = scenario_for(command_for(SPELL,initial_range='close',count=1))
        shield = PcShieldLoadout(PcWeaponHand.RIGHT,PcShieldHandConflictPolicy.WEAPON_FIRST,
            PcShieldRecoveryPolicy.RESTORE_BEFORE_ATTACK)
        pc = replace(source.party[0],wizard=None,talents=(),shield=shield,
            armour=ArmourLoadout(shield=ShieldKind.SHIELD))
        enemy = mage(champion=True)
        enemy = replace(enemy,willpower=10,wizard=replace(enemy.wizard,memorised_spells=(SPELL,)))
        rust = PcRustObject('pc-shield',RustObjectKind.SHIELD,'gm:shield',owner_id='pc',initially_rusted=True)
        source = replace(source,party=(pc,),enemies=(enemy.participant(OPPONENT),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,rust_objects=(rust,)))
        before = pc_shield_resilience(initial_pc_melee_state(source),'pc')
        self.assertEqual(before.bonus,0)
        self.assertTrue(before.is_armoured)
        result = run_pc_melee_scenario(source,Constant(1))
        self.assertIs(result.state.participant('pc').shield.location,PcShieldLocation.DESTROYED)
        self.assertIsNone(result.state.participant('pc').weapon_inventory.shield_hand)
        self.assertFalse(pc_shield_resilience(result.state,'pc').is_armoured)

    def test_dynamic_json_replays_same_objects_in_process(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.domain.pc_rust_models import rust_object_disabled

        objects = [object_fact('gate','mechanism',zone=0),object_fact('banner','object',zone=0)]
        command = command_for(SPELL,initial_range='close',count=1,rust_objects=objects)
        battle = run_pc_melee_scenario(scenario_for(command),Constant(1))
        self.assertTrue(rust_object_disabled(battle.state,'gate'))
        self.assertFalse(rust_object_disabled(battle.state,'banner'))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = report['explored'][0]['replay']
        self.assertEqual([row['id'] for row in replay['scenario']['battlefield']['rust_objects']],['gate','banner'])
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))

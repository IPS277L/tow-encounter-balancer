"""Battle Magic buffs through normal Casting, effect ownership and clock."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_countercasting_models import PcCastingCommitProof, completed_casting_proofs
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
from towr.domain.pc_shield_models import pc_shield_resilience
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class FormalBuffTests(PcPreparedAssertions, TestCase):
    def test_oaken_cast_uses_existing_armour_in_the_retained_battle_prefix(self):
        from towr.domain.armour_models import ArmourLoadout, BodyArmour, body_resilience_bonus
        source=scenario_for(command_for(PcSpellId.OAKEN_SHIELD,count=1,allies=1,initial_range='short'))
        ally = source.party[1]
        armour = ArmourLoadout(body=(BodyArmour.LIGHT,), benefit=BodyArmour.LIGHT)
        ally = replace(ally, armour=armour, armour_worn=True,
            pc=replace(ally.pc, armour_bonus=body_resilience_bonus(armour)))
        source = replace(source, party=(source.party[0], ally))
        source=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        # A round cap is censoring, so protection remains in the retained prefix.
        result=run_pc_melee_scenario(source,Constant(1))
        step=next(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        cast=step.proof.casting
        self.assertIs(cast.spell_id,PcSpellId.OAKEN_SHIELD)
        self.assertEqual(pc_shield_resilience(step.state,'pc').total,pc_shield_resilience(step.source,'pc').total+2)
        self.assertEqual(pc_shield_resilience(step.state,'ally:1').total,
            pc_shield_resilience(step.source,'ally:1').total+1)
        self.assertEqual(tuple(row.id for row in ongoing_armour_sources(step.state,'pc')),
            (cast.ongoing_origin.instance.id,))
        self.assertEqual(len(ongoing_armour_sources(result.state,'pc')),1)

    def test_fleetfoot_applies_actual_speed_to_its_target(self):
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        source=scenario_for(command_for(PcSpellId.FLEETFOOT,count=1,initial_range='long'))
        result=run_pc_melee_scenario(source,Constant(1))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.FLEETFOOT)
        step=next(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertIs(pc_battlefield_actor_speed(step.source,'pc'),MovementSpeed.NORMAL)
        self.assertIs(pc_battlefield_actor_speed(step.state,'pc'),MovementSpeed.FAST)

    def test_oaken_cast_ends_once_when_an_ally_wins_the_battle(self):
        from towr.domain.pc_melee_result_models import PcMeleeOutcome
        from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof

        source = scenario_for(command_for(PcSpellId.OAKEN_SHIELD,count=1,allies=1,initial_range='short'))
        caster, ally = source.party
        ally = replace(ally, pc=replace(ally.pc, strength=10, weapon_skill=6, melee=6))
        result = run_pc_melee_scenario(replace(source, party=(caster, ally), max_rounds=2), Constant(1))
        self.assertIs(result.outcome, PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        cast, = completed_casting_proofs(result.state.history)
        end, = (step for step in result.steps if type(step.proof) is PcOngoingBattleEndProof)
        self.assertEqual(end.proof.instance_ids, (cast.ongoing_origin.instance.id,))
        self.assertTrue(ongoing_armour_sources(end.source, 'ally:1'))
        self.assertFalse(ongoing_armour_sources(result.state, 'ally:1'))

    def test_npc_oaken_updates_current_resilience_without_pc_fate(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_scene_feature_models import PcZoneFeatures

        npc=mage()
        npc=replace(npc,willpower=10,wizard=replace(npc.wizard,lores=('battle_magic',),
            memorised_spells=(PcSpellId.OAKEN_SHIELD,)))
        source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
        source=replace(source,enemies=(npc.participant('minion1'),),
            facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True,daylight_confirmed=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.EXTREME,RangedWeaponRange.LONG,
                zone_features=(PcZoneFeatures(2,difficult_terrain=True),)))
        result=run_pc_melee_scenario(source,Constant(1))
        step=next(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        self.assertEqual(step.proof.actor_id,'minion1')
        self.assertIsNone(step.proof.casting.fate_decline)
        self.assertEqual(step.state.enemy('minion1').state.current_resilience.total,
            step.source.enemy('minion1').state.current_resilience.total+2)

    def test_runtime_oaken_dispel_requires_matching_gm_permission(self):
        from tests.integration.test_ongoing_dispelling_native import PrefixDice, scene
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
        from towr.domain.turn_models import CombatSide

        source = scene(wards=0)
        npc = mage()
        npc = replace(npc, willpower=10, wizard=replace(npc.wizard, lores=('battle_magic',),
            memorised_spells=(PcSpellId.OAKEN_SHIELD,)))
        source = replace(source, max_rounds=2, enemies=(npc.participant('minion1'),),
            facts=replace(source.facts, all_opponents_close=False, can_leave_zone=True,
                daylight_confirmed=True, no_ambush=False),
            battlefield=PcBattlefieldSpec(Range.EXTREME, Range.LONG, ambushing_side=CombatSide.OPPOSITION,
                zone_features=(PcZoneFeatures(2, difficult_terrain=True),)))
        document = native_document(source)
        battlefield = document['scenario']['battlefield']
        access = dict(caster_id='minion1', spell='oaken_shield', accessible_actor_ids=['pc1'],
            gm_confirmation_id='gm:recognised-ward')
        battlefield['runtime_dispel_access'] = [dict(access, spell='fleetfoot')]
        denied = parse_pc_melee_simulation_request(json.dumps(document)).request.scenario
        denied_result = run_pc_melee_scenario(denied, PrefixDice((1,)*25))
        self.assertTrue(any(cast.spell_id is PcSpellId.OAKEN_SHIELD
            for cast in completed_casting_proofs(denied_result.state.history)))
        self.assertFalse(any(type(row) is PcOngoingDispelCommitProof for row in denied_result.state.history))

        battlefield['runtime_dispel_access'] = [access]
        allowed = parse_pc_melee_simulation_request(json.dumps(document)).request.scenario
        self.assertEqual(native_document(allowed)['scenario']['battlefield']['runtime_dispel_access'][0]['spell'],
            'oaken_shield')
        result = run_pc_melee_scenario(allowed, PrefixDice((1,)*25))
        cast = next(cast for cast in completed_casting_proofs(result.state.history) if cast.spell_id is PcSpellId.OAKEN_SHIELD)
        dispel, = (step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof
            and step.proof.result.ended)
        self.assertEqual(dispel.proof.result.source.instance, cast.ongoing_origin.instance)
        self.assertEqual(dispel.source.enemy('minion1').state.current_resilience.total,
            dispel.state.enemy('minion1').state.current_resilience.total+2)

    def test_dynamic_access_round_trips_into_a_process_replay(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        access = dict(caster_id='pc', spell='fleetfoot', accessible_actor_ids=['generated-npc:1'],
            gm_confirmation_id='gm:recognised-spell')
        command = command_for(PcSpellId.FLEETFOOT,count=1,initial_range='long',runtime_dispel_access=[access])
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate = report['explored'][0]
        self.assertEqual(candidate['replay']['scenario']['battlefield']['runtime_dispel_access'], [access])
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request
        self.assertEqual(run_pc_melee_simulation(replay),
            run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
        with self.assertRaises(DynamicEncounterInputError):
            command_for(PcSpellId.FLEETFOOT,count=1,runtime_dispel_access=[dict(access,
                accessible_actor_ids=['generated-npc:2'])])

    def test_fleetfoot_respects_wound_slow_and_expires_per_recipient(self):
        from tests.support.talent_sources import paid_talent
        from towr.domain.injury_models import WoundEntryId, WoundRecord, WoundEffectRequest
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.pc_formal_buff_models import active_formal_effects
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        from towr.domain.talent_catalog import TalentId
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.rules.wound_effect_resolution import resolve_wound_effect

        source=scenario_for(command_for(PcSpellId.FLEETFOOT,count=1,allies=1,initial_range='short'))
        caster=source.party[0]
        source=replace(source,party=(replace(caster,talents=(*caster.talents,paid_talent(TalentId.MAGIC_RESISTANCE))),
            source.party[1]),max_rounds=4)
        result=run_pc_melee_scenario(source,Constant(1))
        cast=next(cast for cast in completed_casting_proofs(result.state.history) if cast.spell_id is PcSpellId.FLEETFOOT)
        self.assertEqual({row.target_id:row.potency for row in cast.targets.follow_ups},{'pc':2,'ally:1':3})
        step=next(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        member = step.state.participant('pc')
        entry = WoundEntryId.SEVERED_LEG
        injury = replace(member.injury, wounds=(WoundRecord(1, entry, 21, (7,7,7)),))
        injury = resolve_wound_effect(WoundEffectRequest('severed-leg', 1, entry, 'RULE-WOUND:severed_leg'), injury).state
        wounded = MorrPhysicalView(step.state, {'party': (replace(member, injury=injury), step.state.participant('ally:1'))})
        self.assertIs(pc_battlefield_actor_speed(wounded,'pc'),MovementSpeed.SLOW)
        earlier=next(step.state for step in result.steps if step.state.round_state.round_number==3
            and pc_cast_spell_lifetimes(step.state)[0].future_turn_ends==2)
        self.assertFalse(active_formal_effects(earlier,PcSpellId.FLEETFOOT,'pc'))
        self.assertTrue(active_formal_effects(earlier,PcSpellId.FLEETFOOT,'ally:1'))

    def test_rally_rolls_for_the_actual_ally_without_spending_an_action(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from tests.integration.test_casting_window_native import PrefixDice
        source=scenario_for(command_for(PcSpellId.RALLY,count=1,allies=1,initial_range='close',
            toxin_exposures=[dict(id='fear',gm_confirmation_id='gm:fear',round_number=1,
                phase='before_turn',anchor_actor_id='pc',target_id='ally:1',kind='alcohol',
                avoidance_skill='endurance',rating=6,failure_causes_wound=False,failure_conditions=['broken'])]))
        result=run_pc_melee_scenario(source,PrefixDice((10,10,10,10,10,10,10,10,10)))
        rally=next(step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.RALLY and step.proof.task.target_id=='ally:1')
        self.assertTrue(rally.source.participant('ally:1').injury.conditions.has(Condition.BROKEN))
        self.assertTrue(rally.proof.result.succeeded)
        self.assertFalse(rally.state.participant('ally:1').injury.conditions.has(Condition.BROKEN))
        self.assertEqual(rally.source.round_state,rally.state.round_state)
        self.assert_same(source, factory=lambda seed: PrefixDice((10,)*9))

    def test_failed_immediate_rally_allows_paid_willpower_in_enemy_zone(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
        from towr.domain.pc_broken_battlefield_models import pc_broken_has_enemy_in_zone
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.test_models import Skill

        source=scenario_for(command_for(PcSpellId.RALLY,count=1,allies=1,ally_willpower=4,initial_range='close',
            toxin_exposures=[dict(id='fear',gm_confirmation_id='gm:fear',round_number=1,
                phase='before_turn',anchor_actor_id='pc',target_id='ally:1',kind='alcohol',
                avoidance_skill='endurance',rating=6,failure_causes_wound=False,failure_conditions=['broken'])]))
        result=run_pc_melee_scenario(source,PrefixDice((10,)*9))
        failed=next(row for row in result.state.history if type(row) is PcMagicEffectProof
            and row.task.kind is PcMagicTaskKind.RALLY and row.task.target_id=='ally:1')
        self.assertFalse(failed.result.succeeded)
        step=next(step for step in result.steps if type(step.proof) is PcConditionRecoverProof)
        self.assertTrue(pc_broken_has_enemy_in_zone(step.source,'ally:1'))
        self.assertEqual(step.proof.request.rally.resolution_id,failed.task.id)
        self.assertIs(step.proof.request.choice.test_skill,Skill.WILLPOWER)

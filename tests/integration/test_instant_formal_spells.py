"""Native formal Casting and its concrete target facts, PG1.4 VIII162/166."""
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof, PcPettyHazardExposure, spell_plan
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_extinguish_models import PcExtinguishProof
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def command_for(spell, *, initial_range='medium', count=2, allies=0, ally_willpower=10, **scene):
    raw = json.loads(Path('docs/examples/dynamic/elemental-mage.request.json').read_text(encoding='utf-8'))
    magic = raw['party'][0]['magic']
    magic['memorised_spells'] = [spell.value]
    from towr.domain.pc_magic_source_models import pc_spell_definition
    magic['lores'] = [pc_spell_definition(spell).lore_id]
    raw['party'][0]['characteristics'].update(toughness=10,strength=1)
    raw['party'][0]['skills']['willpower']=10
    for index in range(allies):
        from copy import deepcopy
        member=deepcopy(raw['party'][0])
        member['actor_id']=f'ally:{index+1}'
        member['talents']=[]
        member['skills']['willpower']=ally_willpower
        del member['magic']
        raw['party'].append(member)
    raw['npc_count'] = dict(minimum=count,maximum=count)
    raw['max_rounds'] = 1
    raw['targets']['started_rounds'] = dict(numerator=1,denominator=1)
    raw['scene'].update(range=initial_range,**scene)
    raw['defeat_disposition'] = 'knocked_out'
    return parse_dynamic_encounter_request(json.dumps(raw))


def scenario_for(command):
    request=command.request
    rng=Random(42)
    components=tuple(request.sample_npc(rng) for _ in range(request.minimum_npcs))
    return request.scenario(components,'formal:trial')


class InstantFormalSpellTests(PcPreparedAssertions, TestCase):
    def test_fireball_monstrosity_uses_its_own_weak_damage_decision(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.injury_models import DecisionOwner, MonstrosityImpactChoice
        from towr.domain.pc_magic_models import PcMagicEffectProof

        source=magic_scenario(reason=3,willpower=10,rounds=2,enemies=1,
            spells=(PcSpellId.FIREBALL,),lores=('battle_magic',))
        monster=source.enemies[0]
        monster=replace(monster,definition=replace(monster.definition,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:fixture-monster')))
        source=replace(source,enemies=(monster,),facts=replace(source.facts,all_opponents_close=False,
            can_leave_zone=True),battlefield=PcBattlefieldSpec(RangedWeaponRange.LONG,RangedWeaponRange.LONG))
        result=run_pc_melee_scenario(source,Constant(2))
        impacts=[step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.monstrosity_impact is not None]
        self.assertTrue(impacts[0].monstrosity_impact.staggered_applied)
        self.assertIs(impacts[1].monstrosity_impact.decision_owner,DecisionOwner.MONSTROSITY)
        self.assertIs(impacts[1].monstrosity_impact.selected_choice,MonstrosityImpactChoice.SUFFER_WOUND)
        self.assertEqual(impacts[1].result.wounds_inflicted,1)

    def test_wind_blast_uses_connected_zones_and_exact_shelter_in_json1(self):
        spell=PcSpellId.WIND_BLAST
        command=command_for(spell,wind_shelters=[dict(actor_id='generated-npc:2',zone=1,
            gm_confirmation_id='gm:windbreak')])
        source=scenario_for(command)
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        result=run_pc_melee_scenario(restored,Constant(1))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,spell)
        self.assertEqual(cast.wind_zones,(source.facts.zone_id+':zone:1',))
        self.assertEqual(tuple(row.target_id for row in cast.targets.targets),('generated-npc:1',))
        effects=tuple(row for row in result.state.history if type(row) is PcMagicEffectProof)
        self.assertEqual(tuple(row.result.condition for row in effects),(Condition.PRONE,))

        state=tactical_snapshot(source,'pc')
        zone=source.facts.zone_id
        physical=with_actor_placement(state.battlefield,'generated-npc:2',zone+':zone:2')
        state=MorrPhysicalView(state,{'battlefield':physical})
        small=spell_plan(state,'pc',1,only_spell=spell)
        large=spell_plan(state,'pc',2,only_spell=spell)
        self.assertEqual(small.targets,('generated-npc:1',))
        self.assertEqual(large.targets,('generated-npc:1','generated-npc:2'))
        self.assertEqual(set(large.wind_zones),{zone+':zone:1',zone+':zone:2'})

    def test_combustion_sets_actual_fire_rating_and_one_end_turn_hazard(self):
        spell=PcSpellId.SPONTANEOUS_COMBUSTION
        source=scenario_for(command_for(spell,count=1))
        components=source.enemies[0].definition.generated_components
        self.assertIsNotNone(components.endurance)
        enemy=replace(components,athletics=2,endurance=2).participant('generated-npc:1')
        source=replace(source,enemies=(enemy,))
        rolls=iter((1,1,1))

        class LitThenFail:
            def randint(self,low,high):
                return next(rolls,10)

        result=run_pc_melee_scenario(source,LitThenFail())
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,spell)
        effect=next(row for row in result.state.history if type(row) is PcMagicEffectProof)
        self.assertEqual(effect.result.state.ablaze_rating,3)
        hazards=tuple(row for row in result.state.history if type(row) is PcWeaponHazardProof)
        self.assertEqual(tuple(row.request.exposure.rating for row in hazards),(3,))
        self.assertEqual(hazards[0].request.actor_id,'generated-npc:1')

        recovered=run_pc_melee_scenario(source,Constant(1))
        extinguish=next(step for step in recovered.steps if type(step.proof) is PcExtinguishProof)
        self.assertEqual(extinguish.source.enemy('generated-npc:1').state.injury.conditions.ablaze_rating,3)
        self.assertEqual(extinguish.state.enemy('generated-npc:1').state.injury.conditions.ablaze_rating,0)
        self.assertFalse(any(type(row) is PcWeaponHazardProof for row in recovered.state.history))

    def test_object_ignition_reaches_only_the_explicit_hazard(self):
        spell=PcSpellId.SPONTANEOUS_COMBUSTION
        raw_object=dict(id='gm:cart',zone=1,minimum_potency=3,gm_confirmation_id='gm:cart-size',
            hazard=dict(avoidance_skill='endurance',rating=1,inflicts_wound=False,triggers=['appearance','turn_end'],
                failure_conditions=['staggered'],profile_defeat_disposition='knocked_out'))
        source=scenario_for(command_for(spell,count=1,initial_range='extreme',combustible_objects=[raw_object]))
        source=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        state=tactical_snapshot(source,'pc')
        self.assertFalse(any(row.entity_id=='gm:cart' for row in state.battlefield.spatial.placements))
        self.assertEqual(spell_plan(state,'pc',2,only_spell=spell).targets,())
        self.assertEqual(spell_plan(state,'pc',3,only_spell=spell).targets,('gm:cart',))
        result=run_pc_melee_scenario(source,Constant(1))
        cast,=completed_casting_proofs(result.state.history)
        self.assertEqual(cast.targets.selected_target_id,'gm:cart')
        ignition=next(row for row in result.state.history if type(row) is PcMagicEffectProof)
        self.assertIs(ignition.task.kind,PcMagicTaskKind.IGNITE_OBJECT)
        appearance=next(row for row in result.state.history if type(row) is PcMagicEffectProof
            and row.task.kind is PcMagicTaskKind.SPELL_HAZARD)
        self.assertIn(':appearance:',appearance.task.id)
        exposure,=tuple(row for row in result.state.history if type(row) is PcPettyHazardExposure)
        self.assertEqual(exposure.task.target_id,'pc')
        self.assertEqual(exposure.task.hazard_exposure().rule_id,'RULE-ENV-001:mundane-fire')

    def test_entering_the_burning_object_zone_requires_its_announced_test(self):
        spell=PcSpellId.SPONTANEOUS_COMBUSTION
        fixture=dict(id='gm:cart',zone=2,minimum_potency=3,gm_confirmation_id='gm:cart',
            hazard=dict(avoidance_skill='endurance',rating=1,inflicts_wound=False,triggers=['entry'],
                failure_conditions=['staggered'],profile_defeat_disposition='knocked_out'))
        source=scenario_for(command_for(spell,initial_range='extreme',count=1,combustible_objects=[fixture]))
        result=run_pc_melee_scenario(source,Constant(1))
        exposure,=tuple(step for step in result.steps if type(step.proof) is PcPettyHazardExposure)
        actor=exposure.proof.task.target_id
        self.assertEqual(actor,'generated-npc:1')
        self.assertEqual(exposure.source.battlefield.spatial.placement_for(actor).zone_id,
            source.facts.zone_id+':zone:2')
        self.assertIn(':entry:',exposure.proof.id)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_ordinary_fire_merges_with_potency_and_extinguishing_clears_the_rating(self):
        initial=ConditionState()
        weak=initial.with_condition(Condition.ABLAZE,fire_hazard_rating=1)
        self.assertEqual(weak.ablaze_rating,1)
        ordinary=weak.with_condition(Condition.ABLAZE)
        self.assertEqual(ordinary.ablaze_rating,2)
        high=ordinary.with_condition(Condition.ABLAZE,fire_hazard_rating=5)
        self.assertEqual(high.with_condition(Condition.ABLAZE,fire_hazard_rating=3).ablaze_rating,5)
        self.assertEqual(high.without_condition(Condition.ABLAZE),initial)

    def test_dynamic_mage_sources_replay_in_a_process_worker(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation
        from dataclasses import asdict

        command=command_for(PcSpellId.FIREBALL,initial_range='long')
        result=execute_dynamic_encounter(command)
        report=json.loads(encode_dynamic_encounter_result(command,result))
        candidate=report['explored'][0]
        source=parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request
        regular=run_pc_melee_simulation(source)
        parallel=run_pc_melee_simulation_parallel(source,workers=2,batch_size=1)
        self.assertEqual(regular,parallel)
        summary=summarize_pc_melee_simulation(regular)
        self.assertEqual([asdict(row) for row in summary.magic_counts],candidate['magic_counts'])
        self.assertEqual(source.scenario.party[0].wizard.memorised_spells,(PcSpellId.FIREBALL,))

    def test_opposing_generated_wizard_applies_wind_blast_with_no_fate(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from tests.support.pc_tactics_fixtures import automatic_source

        npc=mage()
        npc=replace(npc,willpower=10,wizard=replace(npc.wizard,memorised_spells=(PcSpellId.WIND_BLAST,)))
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
        member=source.party[0]
        source=replace(source,party=(replace(member,pc=replace(member.pc,weapon_skill=1,melee=1)),),
            enemies=(npc.participant('minion1'),),facts=replace(source.facts,all_opponents_close=False,
                can_leave_zone=True,daylight_confirmed=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.EXTREME,RangedWeaponRange.LONG,
                zone_features=(PcZoneFeatures(2,difficult_terrain=True),)))
        result=run_pc_melee_scenario(source,Constant(1))
        cast,=completed_casting_proofs(result.state.history)
        self.assertEqual((cast.actor_id,cast.spell_id),('minion1',PcSpellId.WIND_BLAST))
        self.assertEqual(tuple(row.target_id for row in cast.targets.targets),('pc1',))
        self.assertIsNone(cast.fate_decline)
        self.assertIsNone(cast.glorious)

    def test_fireball_does_not_remove_friendly_creatures_from_its_splash(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange

        spell=PcSpellId.FIREBALL
        source=magic_scenario(reason=3,willpower=10,pc_count=2,enemies=4,
            spells=(spell,),lores=('battle_magic',))
        caster=source.party[0]
        # The tactic can select the close cluster despite collateral harm.
        # High Resilience keeps the caster alive while the ally can be wounded.
        source=replace(source,party=(replace(caster,pc=replace(caster.pc,toughness=10)),source.party[1]),
            facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG))
        result=run_pc_melee_scenario(source,Constant(1))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,spell)
        self.assertEqual({row.target_id for row in cast.targets.targets},{'pc1','pc2','minion1','minion2','minion3','minion4'})
        self.assertTrue(any(row.task.target_id=='pc2' and row.task.applied_condition is Condition.PRONE
            for row in result.state.history if type(row) is PcMagicEffectProof))

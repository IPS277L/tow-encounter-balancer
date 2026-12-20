"""Confirm both Bilocation bodies before the first actual combat turn."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import SPELL, scenario, steps
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.bilocation_impact_models import BilocationHarm
from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionMethod
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.pc_bilocation_combat import (
    PcBilocationAppearance, PcBilocationChannelEnd, PcBilocationChannelStart, PcBilocationEnd,
    PcBilocationRevealProof, bilocation_available, bilocation_body_targets,
)
from towr.domain.pc_bilocation_models import BilocationBody, PcBilocationTurn
from towr.domain.pc_countercasting_models import PcCastingCommitProof, completed_casting_proofs
from towr.domain.pc_bound_object_models import PcBoundSpellCompletionProof
from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeOutcome, initial_pc_melee_state
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, PcOngoingDispelCommitProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_portal_prayer_models import pc_portal_sides
from towr.domain.pc_ranged_models import PcRangedReloadProof
from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide, CombatTurnStartResult
from towr.engine.pc_melee_runner import apply_pc_melee_step, complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


ENEMY = 'generated-npc:1'


def seed(caster='pc1', *, access=()):
    return prior_spell(SPELL,(caster,),caster=caster,identifier=f'start:bilocation:{caster}',access=access)


def declaration(caster='pc', *, zone=0, body='first'):
    return dict(caster_id=caster,second_zone_id=f'arena:zone:{zone}',gm_confirmation_id='gm:copy',
        turns=[dict(round_number=1,physical_body=body)])


class InitialBilocationTests(PcPreparedAssertions, TestCase):
    def test_appearance_precedes_the_first_turn_and_cannot_be_forged_or_skipped(self):
        source = unmemorised(scenario_for(command_for(SPELL,count=1,initial_range='close',
            bilocations=[declaration()])))
        ordinary = run_pc_melee_scenario(source,Constant(1))
        first_turn = next(step for step in ordinary.steps if type(step.proof) is CombatTurnStartResult)
        source = with_spells(source,seed('pc'))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        initial = initial_pc_melee_state(restored)
        with self.assertRaisesRegex(ValueError,'Bilocation appearance'):
            complete_pc_melee_step(initial,first_turn.proof)
        battle = run_pc_melee_scenario(restored,Constant(1))
        appearance, = steps(battle,PcBilocationAppearance)
        self.assertIs(battle.steps[0],appearance)
        self.assertEqual(appearance.source,initial)
        self.assertEqual(appearance.state.round_state,initial.round_state)
        self.assertEqual(len(bilocation_body_targets(appearance.state,'pc')),2)
        self.assertTrue(steps(battle,PcBilocationChannelStart))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.source,replace(appearance.proof,cast_id='unconfirmed:cast'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.state,appearance.proof)
        self.assertEqual(apply_pc_melee_step(initial,battle.steps[0]),appearance.state)

    def test_first_wound_reveals_one_body_and_preserves_shared_resources(self):
        source = unmemorised(scenario(RangedWeaponRange.CLOSE))
        source = with_spells(source,seed(access=('minion1',)))
        battle = run_pc_melee_scenario(source,PrefixDice((1,)*80))
        appearance, = steps(battle,PcBilocationAppearance)
        reveal, = steps(battle,PcBilocationRevealProof)
        self.assertIs(reveal.proof.impact.harm,BilocationHarm.WOUND)
        self.assertFalse(reveal.state.party[0].injury.wounds)
        self.assertEqual(reveal.state.party[0].fate,reveal.source.party[0].fate)
        self.assertEqual(reveal.state.party[0].weapon_inventory,reveal.source.party[0].weapon_inventory)
        self.assertFalse(bilocation_body_targets(reveal.state,'pc1'))
        self.assertFalse(bilocation_available(reveal.state,'pc1'))
        self.assertFalse(completed_casting_proofs(appearance.state.history))
        from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects
        self.assertFalse(active_initial_spell_effects(reveal.state,source.ongoing_spells[0]))

    def test_second_body_reloads_one_shared_pistol_for_the_first(self):
        source = unmemorised(scenario(RangedWeaponRange.MEDIUM,damage=1))
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=tuple(PcBilocationTurn(number,
            BilocationBody.SECOND if number == 1 else BilocationBody.FIRST) for number in range(1,4)))
        member, = source.party
        pistol, = make_pc_pistol_scenario(ballistic_skill=5,shooting=6).party
        member = replace(member,pc=replace(member.pc,weapon=pistol.pc.weapon,ranged=pistol.pc.ranged,
            initiative=3,dexterity=4),combat_equipment=pistol.combat_equipment,
            initial_weapon_hand=pistol.initial_weapon_hand)
        enemy, = source.enemies
        protection, = enemy.definition.protection
        enemy = replace(enemy,definition=replace(enemy.definition,protection=(replace(protection,skill=Skill.ATHLETICS),)))
        source = replace(source,max_rounds=3,party=(member,),enemies=(enemy,),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        source = with_spells(source,seed())
        battle = run_pc_melee_scenario(source,Constant(1))
        shots = tuple(step for step in steps(battle,PcAttackProof)
            if step.proof.request.actor_id == 'pc1' and step.proof.ranged_shot is not None)
        first, later = shots[:2]
        self.assertEqual(first.source.round_state.round_number,1)
        spent = first.proof.ranged_shot.execution.weapon_state
        reload = next(step for step in steps(battle,PcRangedReloadProof)
            if ':bilocation:second:' in step.proof.request.id)
        self.assertEqual(reload.proof.request.weapon_state,spent)
        self.assertTrue(reload.proof.result.state.loaded)
        self.assertEqual(later.source.party[0].weapon_inventory.item(spent.weapon_instance_id).reload,
            reload.proof.result.state)
        self.assertTrue(steps(battle,PcBilocationChannelEnd))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_first_round_channel_keeps_its_progress_and_shares_miscast_dice(self):
        source = scenario(RangedWeaponRange.CLOSE,damage=1)
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=(SPELL,PcSpellId.GLITTERING_ROBE)))
        source = with_spells(replace(source,party=(caster,)),seed())
        battle = run_pc_melee_scenario(source,PrefixDice((9,)+(1,)*80))
        opening, = steps(battle,PcBilocationChannelStart)
        self.assertTrue(opening.proof.test_available)
        self.assertEqual(opening.state.round_state.round_number,1)
        channel, = (step for step in steps(battle,PcCastingCommitProof) if ':bilocation:second:' in step.proof.casting.source_id)
        self.assertIsNone(channel.proof.casting.spell_id)
        closing, = steps(battle,PcBilocationChannelEnd)
        self.assertGreater(closing.proof.focus.parked_magic.casting_successes,0)
        self.assertEqual(closing.state.party[0].magic.casting_successes,0)
        self.assertEqual(closing.state.party[0].magic.miscast_dice,1)

    def test_dispel_keeps_declared_body_and_battle_end_removes_the_copy(self):
        source = unmemorised(scenario_for(command_for(SPELL,count=1,allies=1,initial_range='close',
            bilocations=[declaration(zone=1,body='second')])))
        caster, ally = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        opposition = replace(source,party=(caster,ally),enemies=(enemy.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(with_spells(opposition,seed('pc',access=(ENEMY,))),Constant(1))
        dispel, = steps(battle,PcOngoingDispelCommitProof)
        ending, = steps(battle,PcBilocationEnd)
        self.assertEqual(dispel.proof.result.source.instance.id,seed('pc').instance_id)
        self.assertTrue(dispel.proof.result.ended)
        self.assertEqual(ending.state.battlefield.spatial.placement_for('pc').zone_id,'arena:zone:1')
        self.assertTrue(bilocation_available(ending.state,'pc'))
        ally = replace(ally,pc=replace(ally.pc,strength=8,weapon_skill=8,melee=9),talent_facts=None)
        weak = replace(source.enemies[0].definition.generated_components,toughness=1,agility=1,defence=2,
            talents=(),talent_facts=None)
        victory = replace(source,party=(caster,ally),enemies=(weak.participant(ENEMY),))
        battle = run_pc_melee_scenario(with_spells(victory,seed('pc')),Constant(1))
        self.assertIs(battle.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        expiry, = steps(battle,PcOngoingBattleEndProof)
        self.assertEqual(expiry.proof.instance_ids,(seed('pc').instance_id,))
        self.assertTrue(steps(battle,PcBilocationEnd))
        self.assertFalse(bilocation_body_targets(battle.state,'pc'))

    def test_destroying_the_bound_weapon_finishes_paid_dispelling(self):
        source = unmemorised(scenario_for(command_for(SPELL,count=1,initial_range='close',
            bilocations=[declaration(ENEMY,zone=1,body='second')])))
        player, = source.party
        player = replace(player,talents=(*player.talents,free_dispeller()),
            pc=replace(player.pc,reason=6,willpower=10),talent_facts=replace(player.talent_facts,reason=6))
        wizard = mage(champion=True)
        enemy = replace(wizard,reason=1,willpower=1,
            wizard=replace(wizard.wizard,lores=('illusion',),memorised_spells=()))
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(*fact.turns,PcBilocationTurn(2,BilocationBody.SECOND)))
        source = replace(source,max_rounds=2,party=(player,),enemies=(enemy.participant(ENEMY),),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        weapon = initial_pc_weapon_inventory(player).items[0]
        binding = PcBoundWeaponSeed('pc',weapon.source_item_id,weapon.unit_index,'gm:binding',
            BoundSpellObjectDestructionMethod.OBVIOUS,None,0)
        source = with_spells(source,replace(seed(ENEMY,access=('pc',)),bound_object=binding))
        battle = run_pc_melee_scenario(source,Constant(1))
        dispel, = steps(battle,PcOngoingDispelCommitProof)
        completion, = steps(battle,PcBoundSpellCompletionProof)
        ending, = steps(battle,PcBilocationEnd)
        self.assertTrue(dispel.proof.result.awaiting_object_destruction)
        self.assertTrue(bilocation_body_targets(dispel.state,ENEMY))
        self.assertEqual(ending.source,completion.state)
        self.assertFalse(bilocation_body_targets(ending.state,ENEMY))

    def test_starting_portal_side_belongs_to_the_second_physical_body(self):
        zone = 'arena:zone:0'
        boundary = 'line'
        scene = dict(gm_confirmation_id='gm:portal',consciousness=[],terminal_wounds=[],
            portal_scene=dict(gm_confirmation_id='gm:portal',
                boundaries=[dict(shape=dict(boundary_id=boundary,gm_confirmation_id='gm:line',kind='line',
                    zone_ids=[zone]),accessible_actor_ids=['pc'],routes=[])],
                initial_sides=[dict(id='gm:side:first',gm_confirmation_id='gm:side',boundary_id=boundary,
                    actor_id='pc',zone_id=zone,side='first')]))
        fact = dict(declaration(body='second'),second_portal_sides=[dict(boundary_id=boundary,side='second')])
        source = unmemorised(scenario_for(command_for(SPELL,count=1,initial_range='close',
            bilocations=[fact],faith_context=scene)))
        source = with_spells(source,seed('pc'))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        appearance, = steps(battle,PcBilocationAppearance)
        copy_id = appearance.state.history[0].bodies.second.placement.entity_id
        sides = {row.actor_id:row.side for row in pc_portal_sides(appearance.state)}
        self.assertEqual(sides,{'pc':PortalSide.FIRST,copy_id:PortalSide.SECOND})
        closing, = steps(battle,PcBilocationChannelEnd)
        sides = {row.actor_id:row.side for row in pc_portal_sides(closing.state)}
        self.assertEqual(sides,{'pc':PortalSide.SECOND,copy_id:PortalSide.FIRST})

    def test_dynamic_uses_guaranteed_illusionist_and_preserves_native_replay(self):
        document = generated_ward_document()
        document['search_space']['allowed_magic_sources'][1]['magic'].update(lores=['illusion'],memorised_spells=[])
        actor = 'generated-npc:2'
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['scene']['range'] = 'close'
        document['scene']['bilocations'] = [declaration(actor,zone=1)]
        document['ongoing_spells'] = [dict(instance_id='start:generated',spell=SPELL.value,caster_id=actor,
            potency=2,recipient_ids=[actor],gm_confirmation_id='gm:prior',accessible_actor_ids=[])]
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        self.assertEqual(command.request._initial_spell_fixed_prefix(),2)
        for edit in ('foreign recipient','missing fact','outside reach','duplicate','wrong Lore'):
            bad = deepcopy(document)
            if edit == 'foreign recipient':
                bad['ongoing_spells'][0]['recipient_ids'] = ['pc']
            elif edit == 'missing fact':
                bad['scene']['bilocations'] = []
            elif edit == 'outside reach':
                bad['scene']['bilocations'][0]['second_zone_id'] = 'arena:zone:3'
            elif edit == 'duplicate':
                bad['ongoing_spells'].append(dict(bad['ongoing_spells'][0],instance_id='start:duplicate'))
            else:
                bad['search_space']['allowed_magic_sources'].pop()
            with self.subTest(edit=edit), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        appearance, = steps(battle,PcBilocationAppearance)
        self.assertEqual(appearance.state.history[0].bodies.source.caster_id,actor)
        self.assertEqual(replay.scenario.enemy(actor).definition.generated_components.wizard.lores,('illusion',))
        self.assertEqual(PcInitialSpellSeed.from_initial(replay.scenario.ongoing_spells[0]),command.request.ongoing_spells[0])
        sequential = run_pc_melee_simulation(replay)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
        for result in sequential.records:
            count, = (row for row in result.magic_counts if row.actor_id == actor)
            self.assertEqual((count.casting_actions,count.spell_casts),(0,0))

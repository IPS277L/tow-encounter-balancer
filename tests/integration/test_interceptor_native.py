"""Actual enemy retreat, off-turn movement and a separately granted Melee."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_familiar_combatant_native import native_prefix
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_interceptor_models import (
    PcInterceptorOpenProof,PcInterceptorDecisionProof,PcInterceptorAdvanceProof,PcInterceptorEndProof,
)
from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof,PcInterceptorTerrainProof
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_result_models import PcMeleeStep,pc_melee_proof_event
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.condition_models import Condition
from towr.domain.pc_scene_feature_models import PcZoneFeatures
from towr.engine.pc_melee_runner import run_pc_melee_scenario,complete_pc_melee_step


def scene():
    source=automatic_source(pc_count=2,enemy_count=1,rounds=1)
    first,interceptor=source.party
    interceptor=replace(interceptor,pc=replace(interceptor.pc,agility=5),
        talents=(paid_talent(TalentId.INTERCEPTOR),))
    enemy=replace(npc(),talents=(paid_talent(TalentId.FEIGNED_FLIGHT),)).participant('minion1')
    return replace(source,party=(first,interceptor),enemies=(enemy,),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.SHORT,RangedWeaponRange.LONG),
        facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True,outnumbering_bonus_approved=False))


def allied_interceptor_scene():
    from towr.domain.turn_models import CombatSide
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    source=scene();first=source.party[0]
    ally=replace(npc(),agility=5,talents=(paid_talent(TalentId.INTERCEPTOR),)).participant(
        'ally',side=CombatSide.PLAYERS_AND_ALLIES)
    source=replace(source,party=(first,),pc_activation_order=('pc1',),enemy_target_priority=('pc1','ally'),
        npc_allies=(ally,),npc_defeat_decisions=(
            MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),
            MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True)))
    return source


def raw(step):return pc_melee_proof_event(step.proof)


def first_interception(source=None):
    return native_prefix(scene() if source is None else source,PrefixDice((10,10,10,1,1,1)),
        predicate=lambda step:type(raw(step)) is PcImmediateStrikeProof
            and type(raw(step).request.decision) is PcInterceptorDecisionProof)


def continue_to_strike(before,rng):
    from towr.engine.pc_melee_runner import _run_pc_melee_loop
    class Reached(Exception):pass
    rows=[]
    def consume(state,proof):
        step=complete_pc_melee_step(state,proof);rows.append(step)
        if type(raw(step)) is PcImmediateStrikeProof and type(raw(step).request.decision) is PcInterceptorDecisionProof:
            raise Reached
        return step.state
    def terminal(state,stop):raise AssertionError(('actual Interceptor not reached',stop))
    try:_run_pc_melee_loop(before,rng,consume,terminal)
    except Reached:return rows
    raise AssertionError('actual native Interceptor was not produced')


def enemy_terrain_interception():
    """The retreating caster is exempt; the real enemy interceptor is not."""
    from tests.unit.test_faith_sources import faith_talents
    from towr.domain.faith_catalog import PrayerId
    from towr.domain.faith_battle_source_models import FaithBattleSource
    from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact
    from towr.domain.faith_world_context_models import FaithWorldContext
    from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone
    from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
    from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
    from towr.domain.pc_melee_result_models import prepare_pc_melee_state
    from towr.domain.talent_models import TalentOwnerFacts,DeityId
    from towr.domain.talent_catalog import TalentOrigin
    source=automatic_source(pc_count=1,enemy_count=2,rounds=1)
    player=source.party[0]
    player=replace(player,talents=(*faith_talents(2,deity=DeityId.TAAL),paid_talent(TalentId.FEIGNED_FLIGHT)),
        faith=FaithBattleSource('gm:taal',True,0),talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
    first=replace(npc(),talents=faith_talents(1,deity=DeityId.TAAL),faith=FaithBattleSource('gm:taal',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),reason=3,willpower=5).participant('minion1')
    interceptor=replace(npc(),agility=5,talents=(paid_talent(TalentId.INTERCEPTOR),)).participant('minion2')
    zone=source.facts.zone_id+':zone:0'
    vegetation=VegetatedPrayerZone('gm:vegetation',zone,True)
    context=FaithSceneContext('gm:scene',(
        FaithConsciousnessFact('gm:pc-awake','pc1',True),FaithConsciousnessFact('gm:npc-awake','minion1',True)),(),
        world=FaithWorldContext('gm:scene',('pc1','minion1','minion2'),vegetation=(vegetation,)))
    source=replace(source,party=(player,),enemies=(first,interceptor),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.SHORT,RangedWeaponRange.LONG,faith_context=context),
        facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True,outnumbering_bonus_approved=False))
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc1',PrayerId.TANGLEFOOT,(zone,)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    return complete_pc_melee_step(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid,vegetation))).state


class InterceptorNativeTests(PcPreparedAssertions,TestCase):
    def test_real_off_turn_strike_retains_parent_clock_and_actual_melee_source(self):
        rows=first_interception()
        strike=rows[-1];proof=raw(strike)
        self.assertEqual(proof.request.actor_id,'pc2')
        self.assertEqual(proof.request.target_id,'minion1')
        self.assertEqual(proof.request.source_round.active_turn.actor_id,'pc1')
        self.assertEqual(strike.state.round_state,strike.source.round_state)
        self.assertIsNone(proof.request.slot_index)
        self.assertEqual(strike.source.battlefield.spatial.free_move_used_entity_ids,
            next(raw(step).source for step in rows if type(raw(step)) is PcInterceptorDecisionProof).battlefield.spatial.free_move_used_entity_ids)
        move=next(raw(step) for step in rows if type(raw(step)) is PcInterceptorMovementProof)
        self.assertEqual(move.actor_id,'pc2')
        self.assertEqual(move.result.request.plan.budget.value,'interceptor')
        self.assertEqual(move.battlefield.spatial.placement_for('pc2').zone_id,
            move.battlefield.spatial.placement_for('minion1').zone_id)
        self.assertEqual(PcMeleeStep(*deepcopy((strike.source,strike.proof))).state,strike.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(strike.state,strike.proof)
        opening=next(step for step in rows if type(raw(step)) is PcInterceptorOpenProof)
        from towr.engine.pc_turn_completion import resolve_pc_turn_end
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(opening.source,resolve_pc_turn_end(opening.source,PrefixDice(()),None))
        forged=deepcopy(strike.source)
        object.__setattr__(forged,'interceptions',())
        with self.assertRaises((ValueError,TypeError)):replace(forged)

    def test_complete_native_restores_parent_and_one_round_use_without_new_action(self):
        result=run_pc_melee_scenario(scene(),PrefixDice((10,10,10,1,1,1)))
        self.assertIsNone(result.unsupported)
        self.assertEqual(result.state.interceptions,())
        decisions=tuple(raw(step) for step in result.steps if type(raw(step)) is PcInterceptorDecisionProof)
        self.assertEqual(sum(proof.grant is not None for proof in decisions),1)
        self.assertTrue(any(type(raw(step)) is PcInterceptorEndProof for step in result.steps))
        self.assertEqual(result.executed_actions,3)

    def test_off_turn_glorious_spends_only_the_interceptors_actual_fate(self):
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        from towr.domain.test_models import Skill
        source=scene();first,member=source.party
        member=replace(member,fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.MELEE,),0,0))
        step=first_interception(replace(source,party=(first,member)))[-1]
        proof=raw(step)
        self.assertIsNotNone(proof.glorious)
        self.assertEqual(proof.glorious.previous_state.actor_id,'pc2')
        self.assertEqual(step.state.participant('pc1').fate,step.source.participant('pc1').fate)
        self.assertEqual(len(step.state.participant('pc2').fate.spends),1)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_multiple_candidates_recheck_in_actual_activation_order(self):
        source=scene();first,second=source.party
        third=replace(second,actor_id='pc3',fate=replace(second.fate,actor_id='pc3'),
            defeat_decisions=tuple(replace(row,attacker_id='pc3') for row in second.defeat_decisions))
        source=replace(source,party=(first,second,third),pc_activation_order=('pc1','pc2','pc3'),
            enemy_target_priority=('pc1','pc2','pc3'))
        result=run_pc_melee_scenario(source,PrefixDice((10,10,10,1,1,1)))
        events=tuple(raw(step) for step in result.steps)
        opening=next(row for row in events if type(row) is PcInterceptorOpenProof)
        self.assertEqual(opening.candidates,('pc2','pc3'))
        strikes=tuple(row for row in events if type(row) is PcImmediateStrikeProof)
        self.assertEqual(tuple(row.request.actor_id for row in strikes),('pc2','pc3'))
        self.assertEqual(result.state.interceptions,())
        self.assertEqual(result.executed_actions,4)

    def test_repeated_stagger_ordinary_give_ground_opens_the_same_native_permission(self):
        from towr.domain.pc_give_ground_models import PcGiveGroundProof
        source=automatic_source(pc_count=1,enemy_count=2,rounds=1)
        member=source.party[0]
        member=replace(member,pc=replace(member.pc,weapon_skill=1,melee=1,defence=1,agility=1,athletics=1,toughness=20))
        first=replace(npc(),weapon_skill=6,melee=6,strength=1,toughness=20).participant('minion1')
        interceptor=replace(npc(),weapon_skill=6,melee=6,agility=5,strength=1,toughness=20,
            talents=(paid_talent(TalentId.INTERCEPTOR),)).participant('minion2')
        source=replace(source,party=(member,),enemies=(first,interceptor),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.SHORT,RangedWeaponRange.LONG),
            facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True,outnumbering_bonus_approved=False))
        rows=native_prefix(source,PrefixDice((*(10,)*7,*(1,)*8)),
            predicate=lambda step:type(raw(step)) is PcImmediateStrikeProof)
        self.assertTrue(any(type(raw(step)) is PcGiveGroundProof for step in rows))
        self.assertEqual(raw(rows[-1]).request.actor_id,'minion2')
        self.assertEqual(raw(rows[-1]).request.source_round.active_turn.actor_id,'minion1')

    def test_allied_npc_uses_its_own_off_turn_permission_without_fate(self):
        source=allied_interceptor_scene()
        rows=first_interception(source)
        strike=rows[-1];proof=raw(strike)
        self.assertEqual(proof.request.actor_id,'ally')
        self.assertEqual(proof.request.source_round.active_turn.actor_id,'pc1')
        self.assertIsNone(proof.glorious)
        self.assertIsNone(proof.fate_decline)
        self.assertEqual(PcMeleeStep(*deepcopy((strike.source,strike.proof))).state,strike.state)

    def test_changeling_retreat_and_interception_finish_before_either_actor_changes(self):
        from tests.support.magic_weapon_battles import native_document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_changeling_models import ChangelingDisguise, ChangelingTransformationProof
        from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
        from towr.domain.pc_interceptor_models import _eligibility, _used
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        from towr.domain.talent_actor_models import actor_has_talent
        import json

        source = allied_interceptor_scene()
        talents = {'minion1': TalentId.FEIGNED_FLIGHT, 'ally': TalentId.INTERCEPTOR}
        forms = tuple(ChangelingDisguise(actor, 'gm:' + actor, 'human',
            murder_aspect_round=1, disguise_round=2) for actor in talents)
        source = replace(source, battlefield=replace(source.battlefield, changelings=forms), max_rounds=2)
        replay = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(replay, source)
        result = run_pc_melee_scenario(replay, PrefixDice((10,10,10,1,1,1)))
        self.assertIsNone(result.unsupported)
        self.assertEqual(result.state.interceptions, ())
        flight, = (raw(s) for s in result.steps if type(raw(s)) is PcFeignedFlightProof)
        opening, = (raw(s) for s in result.steps if type(raw(s)) is PcInterceptorOpenProof)
        decision, = (raw(s) for s in result.steps if type(raw(s)) is PcInterceptorDecisionProof)
        strike, = (s for s in result.steps if type(raw(s)) is PcImmediateStrikeProof)
        closing, = (s for s in result.steps if type(raw(s)) is PcInterceptorEndProof)
        self.assertEqual(flight.ground.mover_id, 'minion1')
        self.assertEqual(opening.trigger.ground, flight.ground)
        self.assertEqual(opening.candidates, ('ally',))
        self.assertEqual(decision.grant.actor_id, 'ally')
        self.assertEqual(raw(strike).request.target_id, flight.actor_id)
        self.assertEqual(strike.state.round_state, opening.source.round_state)
        self.assertEqual(closing.state.pending, opening.source.pending)
        self.assertEqual(closing.state.pending_actor_id, opening.source.pending_actor_id)
        changed = [s for s in result.steps if type(raw(s)) is ChangelingTransformationProof]
        self.assertEqual([raw(s).actor_id for s in changed], ['ally', 'minion1'] * 2)
        for step in changed:
            actor = raw(step).actor_id
            self.assertEqual(actor_has_talent(step.state, actor, talents[actor]), raw(step).aspect is None)
            self.assertFalse(step.state.interceptions)
        self.assertTrue(_used(changed[0].state, 'ally'))
        self.assertIn('minion1', changed[1].state.battlefield.spatial.gave_ground_entity_ids)
        self.assertFalse(_used(changed[2].state, 'ally'))
        self.assertIsNone(_eligibility(changed[2].state, opening.trigger, 'ally'))
        with self.assertRaisesRegex(ValueError, 'Feigned Flight changed its actual spatial prefix'):
            replace(result.state, history=(*result.state.history, flight))
        validate_pc_melee_state_source(result.state)

    def test_difficult_terrain_really_rolls_off_turn_and_retains_prone_failure(self):
        rows=continue_to_strike(enemy_terrain_interception(),PrefixDice((10,10,10,1,1,1)))
        proof=next(raw(step) for step in rows if type(raw(step)) is PcInterceptorTerrainProof)
        self.assertEqual(proof.actor_id,'minion2')
        self.assertFalse(proof.result.succeeded)
        terrain_step=next(step for step in rows if raw(step) is proof)
        self.assertTrue(terrain_step.state.enemy('minion2').state.injury.conditions.has(Condition.PRONE))
        self.assertEqual(terrain_step.state.round_state,terrain_step.source.round_state)
        self.assertEqual(terrain_step.state.battlefield.spatial.difficult_terrain_tested_entity_ids,
            terrain_step.source.battlefield.spatial.difficult_terrain_tested_entity_ids)
        self.assertEqual(PcMeleeStep(*deepcopy((terrain_step.source,terrain_step.proof))).state,terrain_step.state)
        with self.assertRaises((ValueError,TypeError)):PcInterceptorAdvanceProof(terrain_step.source)

    def test_unavailable_ready_weapon_does_not_spend_a_round_permission(self):
        from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
        from towr.domain.weapon_catalog import WeaponKind
        source=scene();first,member=source.party
        # A carried sword is not an out-of-turn draw permission.
        member=replace(member,pc=replace(member.pc,weapon=WeaponKind.UNARMED,brawn=4),initial_weapon_hand=None,
            combat_equipment=(PcWeaponItem('stored',WeaponKind.SWORD,PcItemLocation.CARRIED,None),))
        source=replace(source,party=(first,member))
        rows=native_prefix(source,PrefixDice((10,10,10,1,1,1)),
            predicate=lambda step:type(raw(step)) is PcInterceptorEndProof)
        decisions=tuple(raw(step) for step in rows if type(raw(step)) is PcInterceptorDecisionProof)
        self.assertEqual(len(decisions),1)
        self.assertIsNone(decisions[0].grant)
        self.assertFalse(any(type(raw(step)) is PcInterceptorMovementProof for step in rows))

    def test_water_exposure_settles_before_close_then_reaction_attack(self):
        from towr.domain.water_scene_models import (
            WaterScene,WaterZoneFact,WaterPassageFact,WaterHazardFact,WaterHazardKind,
            WaterHazardScope,WaterHazardFrequency,
        )
        from towr.domain.test_models import Skill
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
        source=scene();origin=source.facts.zone_id+':zone:0'
        source=replace(source,enemies=(replace(source.enemies[0].definition.generated_components,endurance=4).participant('minion1'),))
        zones=tuple(source.facts.zone_id+':zone:'+str(index) for index in (-1,1))
        water=WaterScene(tuple(WaterZoneFact('river:'+str(i),'gm:river:'+str(i),zone,True)
            for i,zone in enumerate(zones)),tuple(
                WaterPassageFact('pass:'+str(i),'gm:pass:'+str(i),origin,zone,zone,True,None)
                for i,zone in enumerate(zones)),hazards=tuple(
                WaterHazardFact('cold:'+str(i),'gm:cold:'+str(i),zone,WaterHazardKind.OTHER_WATER,
                    WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,Skill.ENDURANCE,1,False,
                    (Condition.DRAINED,)) for i,zone in enumerate(zones)))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        rows=first_interception(source)
        events=tuple(raw(step) for step in rows)
        hazards=tuple(row for row in events if type(row) is PcWaterHazardProof)
        self.assertEqual(tuple(row.request.actor_id for row in hazards),('minion1','pc2'))
        self.assertTrue(any(type(row) is PcWaterRouteContinuationProof for row in events))
        strike=rows[-1]
        self.assertTrue(strike.source.participant('pc2').injury.conditions.has(Condition.DRAINED))
        self.assertEqual(strike.state.round_state,strike.source.round_state)
        self.assertEqual(PcMeleeStep(*deepcopy((strike.source,strike.proof))).state,strike.state)

    def test_compiled_path_keeps_identical_proofs_rng_and_observations(self):
        self.assert_same(scene(),factory=lambda seed:PrefixDice((10,10,10,1,1,1)))

    def test_real_morr_contact_ends_when_the_interceptor_leaves_its_priest(self):
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact,FaithCreatureFact
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.talent_models import TalentOwnerFacts,DeityId
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.weapon_catalog import WeaponKind
        source=scene();priest,interceptor=source.party
        attacker=replace(priest,actor_id='attacker',fate=replace(priest.fate,actor_id='attacker'),
            pc=replace(priest.pc,id='attacker-profile'),
            defeat_decisions=tuple(replace(row,attacker_id='attacker') for row in priest.defeat_decisions))
        priest=replace(priest,talents=faith_talents(2,deity=DeityId.MORR),
            faith=FaithBattleSource('gm:priest',True,0),talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
            pc=replace(priest.pc,weapon=WeaponKind.UNARMED,brawn=4),combat_equipment=(),initial_weapon_hand=None)
        context=FaithSceneContext('gm:morr',(
            FaithConsciousnessFact('gm:priest-awake','pc1',True),FaithConsciousnessFact('gm:interceptor-awake','pc2',True)),(),
            (FaithCreatureFact('minion1',False),))
        source=replace(source,party=(priest,attacker,interceptor),pc_activation_order=('pc1','attacker','pc2'),
            enemy_target_priority=('attacker','pc1','pc2'),battlefield=replace(source.battlefield,faith_context=context))
        before=prepare_pc_melee_state(source)
        protection=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(before,'pc1','pc2'))
        active=complete_pc_melee_step(before,protection).state
        self.assertTrue(active.morr_protections[0].current_contact.active)
        rows=continue_to_strike(active,PrefixDice((10,10,10,1,1,1)))
        move=next(step for step in rows if type(raw(step)) is PcInterceptorMovementProof)
        self.assertFalse(move.state.morr_protections[0].current_contact.active)
        self.assertEqual(move.state.participant('pc2').injury,move.state.morr_protections[0].state)
        self.assertEqual(PcMeleeStep(*deepcopy((move.source,move.proof))).state,move.state)


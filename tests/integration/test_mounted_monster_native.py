"""Physical target and rider reaction ownership, PG V124 / GM VII92."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.pc_mounted_monster_target_models import MountedMonsterTarget
from towr.domain.monstrosity_models import MonstrosityReactionChoice
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_battlefield_models import PcAirspaceSpec,battlefield_is_midair


def mounted_target_battle(*,rounds=1,kind=CombatMount.GRIFFON,choose_target=True,choose_reaction=False):
    source=magic_battle('sword',rounds=rounds,pc_strength=20,npc_toughness=1)
    old=source.enemies[0];actor=old.state.actor_id
    npc=replace(old.definition.generated_components,mount=kind,
        rider_kind=RiderKind.HUMAN if kind is CombatMount.GRIFFON else RiderKind.TOMB_KING)
    if kind is CombatMount.BONE_DRAGON:
        source=replace(source,party=tuple(replace(member,pc=replace(member.pc,reason=3,willpower=4)) for member in source.party))
    declaration=(MountedMonsterTarget('pc',actor,1,'gm:target'),) if choose_target else ()
    reaction=(MonstrosityReactionChoice('r1:pc:kernel:monstrosity-impact',actor+':mount' if choose_target else actor),) if choose_reaction else ()
    return replace(source,enemies=(npc.participant(actor),),facts=replace(source.facts,unmounted=False),
        battlefield=replace(source.battlefield,airspace=PcAirspaceSpec()),mounted_monster_targets=declaration,
        monstrosity_reactions=reaction)


class MountedMonsterNativeTests(PcPreparedAssertions,TestCase):
    def test_explicit_mounted_target_uses_own_wounds_and_protection(self):
        source=mounted_target_battle()
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        strike=next(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcAttackProof and proof.request.actor_id=='pc')
        self.assertEqual(pc_melee_proof_event(strike.proof).request.target_id,actor+':mount')
        self.assertEqual(pc_actor_injury(strike.state,actor).wounds,0)
        self.assertEqual(pc_actor_injury(strike.state,actor+':mount').wounds,1)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_default_rider_takes_wound_without_harming_mount(self):
        source=mounted_target_battle(choose_target=False)
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        strike=next(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcAttackProof and proof.request.actor_id=='pc')
        self.assertEqual(pc_melee_proof_event(strike.proof).request.target_id,actor)
        self.assertEqual(pc_actor_injury(strike.state,actor).wounds,1)
        self.assertEqual(pc_actor_injury(strike.state,actor+':mount').wounds,0)

    def test_rider_impact_chooses_actual_mounted_flight(self):
        source=mounted_target_battle(choose_target=False,choose_reaction=True)
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        reaction,=(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcMonstrosityReactionProof)
        self.assertEqual(pc_melee_proof_event(reaction.proof).request.source.target_id,actor+':mount')
        self.assertEqual(pc_actor_injury(reaction.state,actor).wounds,0)
        self.assertTrue(any(battlefield_is_midair(step.state.battlefield,actor) for step in result.steps))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_magic_impact_on_rider_moves_actual_mount(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        source=magic_scenario(reason=3,willpower=10,rounds=2,enemies=1,
            spells=(PcSpellId.LIGHTNING_BLAST,),lores=('elementalism',))
        from tests.support.magic_weapon_battles import magic_battle
        npc=magic_battle('sword',npc_toughness=1).enemies[0].definition.generated_components
        npc=replace(npc,mount=CombatMount.GRIFFON,rider_kind=RiderKind.HUMAN)
        source=replace(source,enemies=(npc.participant('minion1'),),facts=replace(source.facts,all_opponents_close=False,
            can_leave_zone=True,unmounted=False),battlefield=PcBattlefieldSpec(R.LONG,R.LONG,airspace=PcAirspaceSpec()),
            monstrosity_reactions=(MonstrosityReactionChoice(
                'r1:pc1:casting:execute:preflight:targets:target:0:effect:monstrosity-impact','minion1'),))
        result=run_native(self,source,Constant(2))
        effect,=(pc_melee_proof_event(step.proof) for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcMagicEffectProof
            and pc_melee_proof_event(step.proof).monstrosity_reaction is not None)
        retreat,=(pc_melee_proof_event(step.proof) for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcPortalGiveGroundProof
            and pc_melee_proof_event(step.proof).request.pending.reaction is not None)
        self.assertEqual(effect.monstrosity_request.source.target_id,'minion1:mount')
        self.assertEqual(retreat.request.pending.reaction,effect.monstrosity_request)

    def test_undead_reaction_prone_detaches_living_mount(self):
        from towr.domain.resolution_models import UndeadMonstrosityReactionChoice
        from towr.domain.pc_mount_models import pc_is_mounted
        from towr.domain.pc_actor_models import pc_companion
        source=mounted_target_battle(kind=CombatMount.BONE_DRAGON,choose_target=False,choose_reaction=True)
        source=replace(source,monstrosity_reactions=(replace(source.monstrosity_reactions[0],
            undead_outcome=UndeadMonstrosityReactionChoice.FALL_PRONE),))
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        self.assertFalse(pc_is_mounted(result.state,actor))
        self.assertIsNotNone(pc_companion(result.state,actor+':mount').retained_since_round)
        self.assertEqual(pc_actor_injury(result.state,actor).wounds,0)
        self.assertFalse(pc_actor_injury(result.state,actor+':mount').defeated)

    def test_retained_mount_fights_on_next_round_after_rider_defeat(self):
        source=mounted_target_battle(rounds=2,choose_target=False)
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        strikes=tuple(step for step in result.steps
            if type(proof:=pc_melee_proof_event(step.proof)) is PcAttackProof
            and proof.request.actor_id==actor+':mount')
        self.assertTrue(strikes)
        self.assertEqual(strikes[0].source.round_state.round_number,2)
        self.assertTrue(pc_actor_injury(strikes[0].source,actor).defeated)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_mounted_flight_threshold_lands_pair_at_rider_turn(self):
        from towr.domain.pc_monster_landing_models import PcMonsterLandingProof
        from towr.domain.pc_mount_models import actor_can_fly
        source=mounted_target_battle(choose_target=False,choose_reaction=True)
        actor=source.enemy_activation_order[0]
        shooting=magic_battle('handgun',players=3)
        shooters=tuple(replace(p,pc=replace(p.pc,ranged=replace(p.pc.ranged,ballistic_skill=15),ballistic_skill=15),talent_facts=replace(p.talent_facts,ballistic_skill=15)) for p in shooting.party[1:])
        source=replace(source,party=(source.party[0],*shooters),pc_activation_order=shooting.pc_activation_order,enemy_target_priority=shooting.enemy_target_priority,
            mounted_monster_targets=tuple(MountedMonsterTarget(p.actor_id,actor,1,'gm:shoot-mount') for p in shooting.party[1:]))
        result=run_native(self,source,Constant(1))
        landing,=(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcMonsterLandingProof)
        self.assertEqual(pc_melee_proof_event(landing.proof).loss.actor_id,actor+':mount')
        self.assertEqual(landing.source.round_state.active_turn.actor_id,actor)
        self.assertEqual(pc_actor_injury(landing.source,actor+':mount').wounds,2)
        self.assertEqual(pc_actor_injury(landing.source,actor).wounds,0)
        self.assertFalse(actor_can_fly(landing.source,actor))
        self.assertFalse(battlefield_is_midair(landing.state.battlefield,actor))

    def test_dynamic_search_preserves_declared_dragon_and_replay(self):
        import json
        from random import Random
        from tests.integration.test_generated_brutes import brute_request
        from towr.adapters.dynamic_encounter_json import (parse_dynamic_encounter_request,
            execute_dynamic_encounter,encode_dynamic_encounter_result,DynamicEncounterInputError)
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.adapters.character_files import parse_character_file
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        raw=brute_request()
        raw['search_space'].update(mount=[None,'forest_dragon'],rider_kind=['wood_elf'],barding=[False])
        raw['search'].update(max_candidates=2,max_total_trials=3)
        raw['scene']['monster_breaths']=[dict(actor_id='generated-npc:1',round_number=1,zone=0,gm_confirmation_id='gm:breath')]
        raw['mounted_monster_targets']=[dict(actor_id=raw['party'][0]['actor_id'],rider_id='generated-npc:1',
            round_number=1,gm_confirmation_id='gm:target')]
        cmd=parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(4):
            npc=cmd.request.sample_npc(Random(seed),index=0)
            self.assertIs(npc.mount,CombatMount.FOREST_DRAGON)
            self.assertTrue(cmd.request.space.contains(npc))
            mutated=cmd.request._mounted_scene_space(cmd.request.space,0).mutate(npc,Random(seed))
            self.assertIs(mutated.mount,CombatMount.FOREST_DRAGON)
            document=generated_components_document(npc)
            self.assertEqual(parse_character_file(json.dumps(document),'npc'),document)
        report=json.loads(encode_dynamic_encounter_result(cmd,execute_dynamic_encounter(cmd)))
        replay=parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertIs(replay.scenario.enemies[0].definition.generated_components.mount,CombatMount.FOREST_DRAGON)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
        raw['search_space']['mount']=[None]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_pc_rider_ordinary_wound_uses_character_lifecycle(self):
        from towr.domain.turn_models import CombatSide
        from towr.domain.pc_melee_result_models import PcWoundCompletionProof
        source=magic_battle('sword',pc_ws=1,pc_toughness=1,npc_ws=10)
        pc=replace(source.party[0],mount=CombatMount.GRIFFON,rider_kind=RiderKind.HUMAN)
        npc=replace(source.enemies[0].definition.generated_components,strength=20)
        source=replace(source,party=(pc,),enemies=(npc.participant(source.enemy_activation_order[0]),),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION),
            facts=replace(source.facts,unmounted=False,no_ambush=False))
        result=run_native(self,source,Constant(1))
        wound=next(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcWoundCompletionProof
            and proof.completion.source_request.roll.source_request.target_id=='pc')
        self.assertTrue(pc_actor_injury(wound.state,'pc').wounds)
        self.assertEqual(pc_actor_injury(wound.state,'pc:mount').wounds,0)

    def test_liche_mounted_bonus_is_in_actual_casting_pool(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        source=magic_scenario(reason=3,willpower=10,rounds=1,enemies=1,spells=(PcSpellId.LIGHTNING_BLAST,))
        source=replace(source,party=(replace(source.party[0],mount=CombatMount.BONE_DRAGON,rider_kind=RiderKind.LICHE),),
            facts=replace(source.facts,unmounted=False,all_opponents_close=False,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(R.LONG,R.LONG))
        result=run_native(self,source,Constant(1))
        casting=next(pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcCastingTestProof)
        self.assertTrue(any(row.rule_id=='BOOK-GM-GUIDE:1.1:p174:bound-in-death' and row.amount==1
            for row in casting.request.casting_request.test.dice_modifiers))

    def test_undead_reaction_defaults_to_legal_ground(self):
        from towr.domain.resolution_models import MonstrosityReactionOutcome
        source=mounted_target_battle(kind=CombatMount.BONE_DRAGON,choose_target=False,choose_reaction=True)
        result=run_native(self,source,Constant(1))
        reaction=next(pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcMonstrosityReactionProof)
        self.assertIs(reaction.result.outcome,MonstrosityReactionOutcome.GIVE_GROUND)

    def test_actual_miracle_arrival_has_a_separate_mounted_body(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,validate_pc_melee_state_source
        from towr.domain.pc_actor_models import pc_attack_target_ids,pc_companion
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer,=context.miracle_offers
        spec=offer.reinforcements[1]
        mounted=replace(spec.npc,mount=CombatMount.GRIFFON,rider_kind=RiderKind.HUMAN)
        offer=replace(offer,reinforcements=(offer.reinforcements[0],replace(spec,npc=mounted)))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        after=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=after.reinforcements[1].source.actor_id
        body=actor+':mount'
        self.assertEqual(pc_companion(after,body).snapshot.state.injury.wound_limit,4)
        self.assertEqual(after.battlefield.spatial.placement_for(body),after.battlefield.spatial.placement_for(actor))
        self.assertIn(body,pc_attack_target_ids(after,'minion1'))
        validate_pc_melee_state_source(after)

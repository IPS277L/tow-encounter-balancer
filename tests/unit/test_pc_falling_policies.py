"""Prepared real NPC policy sources; no claim of an executed native battle."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_falling import view
from tests.support.pc_melee_scripted import ScriptedD10
from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,CharacterWoundType
from towr.domain.pc_falling_models import expected_pc_falling_request,falling_hazard_request,project_pc_falling_step,PcFallingProof
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test


def champion_view(*,allied=False):
    state=view(npc=True)
    original=state.source.enemies[0].definition.generated_components
    side=CombatSide.PLAYERS_AND_ALLIES if allied else state.enemies[0].state.side
    original=replace(original,injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)
    actor='ally' if allied else 'minion1'
    snapshot=original.participant(actor,side=side)
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    source=(replace(state.source,npc_allies=(snapshot,),enemy_target_priority=(*state.source.enemy_target_priority,actor),
        npc_defeat_decisions=(MinionDefeatDecision(actor,'minion1',state.source.party[0].defeat_decisions[0].disposition,True),)) if allied else
        replace(state.source,enemies=(snapshot,)))
    base=initial_pc_melee_state(source)
    injury=replace(snapshot.state.injury,conditions=snapshot.state.injury.conditions.with_condition(Condition.PRONE))
    state.source=source;state.npc_champions=base.npc_champions
    state.enemies=tuple(replace(row,state=replace(row.state,injury=injury)) if row.state.actor_id==actor else row
        for row in base.enemies)
    state.enemy=lambda actor:next(row for row in state.enemies if row.state.actor_id==actor)
    mount=next(row for row in base.mounts if row.actor_id==actor)
    state.history=(replace(state.history[0],actor_id=actor,source_id=source.id+':dismount:0:'+actor,
        previous=mount,state=replace(mount,mounted=False),source_injury=injury),)
    state.mounts=tuple(replace(row,mounted=False) if row.actor_id==actor else row for row in base.mounts)
    state.battlefield=with_actor_placement(base.battlefield,actor,state.battlefield.spatial.placement_for('minion1').zone_id)
    return state


class FallingPolicyTests(TestCase):
    def test_c49_actual_fatal_source_is_inert_but_real_morr_pending_cause_stays_a_creature(self):
        # Isolated read-only body queries: these component receipts do not
        # claim admission of a native Prayer or an airborne battle history.
        from tests.support.portal_mounts import mounted_portal_scene
        from tests.unit.test_faith_morr_shared_protection import body_ledger
        from tests.unit.test_faith_morr_death import fixed_wound
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_portal_prayer_models import _portal_creature
        from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
        from towr.domain.faith_undead_prayer_models import UndeadMind
        base=prepare_pc_melee_state(mounted_portal_scene(mount=CombatMount.PEGASUS,mind=None,rider_undead=True))
        actual=fixed_wound(24,before=base.participant('pc').injury,target_id='pc')
        self.assertTrue(actual.state.dead)
        dead=MorrPhysicalView(base,{'party':tuple(replace(row,injury=actual.state) if row.actor_id=='pc' else row
            for row in base.party)})
        self.assertIsNone(_portal_creature(dead,'pc',None,effective=True))
        ledger=body_ledger(body=base.participant('pc').injury,target='pc')
        kept=append_morr_mortality(ledger,MorrFixedCharacterWound(actual))
        self.assertFalse(kept.dead)
        self.assertEqual(len(kept.pending_causes),1)
        alive=MorrPhysicalView(base,{'party':tuple(replace(row,injury=kept.state) if row.actor_id=='pc' else row
            for row in base.party),'morr_protections':(kept,)})
        self.assertIs(_portal_creature(alive,'pc',None,effective=True).mind,UndeadMind.SENTIENT)
        self.assertFalse(base.participant('pc').injury.dead)

    def test_prepared_protected_companion_requires_mortality_source_only_if_hazard_can_defeat_it(self):
        from tests.unit.test_faith_morr_shared_protection import body_ledger
        from towr.domain.pc_falling_models import validate_falling_companion_mortality
        state=view();body=state.companions[0]
        actor=body.snapshot.state.actor_id
        state.morr_protections=(body_ledger(body=body.snapshot.state.injury,target=actor),)
        validate_falling_companion_mortality(state,actor,1,True)
        validate_falling_companion_mortality(state,actor,3,False)
        with self.assertRaisesRegex(ValueError,'actual GM mortality source'):
            validate_falling_companion_mortality(state,actor,2,True)
        state.morr_protections=()
        validate_falling_companion_mortality(state,actor,2,True)

    def test_hazard_further_profile_harm_is_bound_to_actual_ledger_and_target_before_rng(self):
        from tests.unit.test_morr_profile_harm import defeated
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        from towr.domain.resolution_models import HazardExposureRequest,HazardResolutionRequest
        from towr.domain.test_models import Skill,TestRequest,TestProfile
        ledger=defeated()
        exposure=HazardExposureRequest('actual:fall','actual:avoid',1,Skill.ATHLETICS,'RULE-HAZARD-001:scene-falling',True,())
        test=resolve_test(TestRequest(exposure.test_id,TestProfile(1,4)),ScriptedD10((10,)))
        permission=MorrProfileHarmPermission(ledger,'actual:fall:wound')
        request=HazardResolutionRequest('actual:fall','hero',exposure,test,TargetInjuryPolicy.MINION,
            ledger.state,living_profile_harm=permission)
        result=resolve_hazard(request,ScriptedD10(()))
        self.assertEqual(result.profile_wound.wounds_inflicted,1)
        self.assertEqual(result.profile_wound.state.wounds,ledger.state.wounds)
        for fields in ({'target_id':'other'},{'id':'other'},{'living_profile_harm':True}):
            with self.subTest(fields=fields),self.assertRaises((TypeError,ValueError)):replace(request,**fields)

    def test_champion_table_wound_keeps_actual_subject_type_and_never_grants_fate(self):
        state=champion_view()
        request=expected_pc_falling_request(state)
        self.assertIs(request.target_policy,TargetInjuryPolicy.CHAMPION)
        self.assertIs(type(request.target_injury),CharacterInjuryState)
        rng=ScriptedD10((10,10,1,1))
        test=resolve_test(request.avoidance_test,rng)
        result=resolve_hazard(falling_hazard_request(request,test),rng)
        self.assertIs(result.pending_character_wound.source_request.wound.subject_type,CharacterWoundType.CHAMPION)
        updates=project_pc_falling_step(state,PcFallingProof(request,test,result))
        self.assertEqual(updates['pending_actor_id'],'minion1')
        self.assertNotIn('party',updates)
        self.assertEqual(updates['pending_wound'],result.pending_character_wound)

    def test_allied_champion_stays_an_npc_with_its_own_table_and_no_fate(self):
        state=champion_view(allied=True)
        request=expected_pc_falling_request(state)
        self.assertIs(request.target_policy,TargetInjuryPolicy.CHAMPION)
        rng=ScriptedD10((1,1))
        test=resolve_test(request.avoidance_test,rng)
        result=resolve_hazard(falling_hazard_request(request,test),rng)
        updates=project_pc_falling_step(state,PcFallingProof(request,test,result))
        self.assertNotIn('party',updates)
        self.assertIs(next(row for row in updates['enemies'] if row.state.actor_id=='ally').state.side,
            CombatSide.PLAYERS_AND_ALLIES)

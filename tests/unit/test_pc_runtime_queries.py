"""Private owned frames reuse pure facts without admitting public snapshots."""
from copy import copy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.unit.test_pc_demigryph import reserved
from towr.domain._pc_runtime_frame import _PcRuntimeOwner, pc_forecast_frame
from towr.domain.condition_models import Condition
from towr.domain.pc_companion_effect_models import companion_profile, companion_test_request
from towr.domain.pc_mount_models import CombatMount
from towr.domain.test_models import Skill
from towr.engine.pc_prepared import prepare_pc_melee_scenario


class PcRuntimeQueryTests(TestCase):
    def setUp(self):
        self.prepared=prepare_pc_melee_scenario(reserved(mount=CombatMount.HORSE).source)
        self.owner=_PcRuntimeOwner(self.prepared._template,self.prepared.features)
        self.addCleanup(self.owner.close)
        self.frame=self.owner.current
        self.actor='pc1:mount'

    def test_npc_sources_belong_to_one_live_frame_and_cold_reads_stay_independent(self):
        from towr.domain import pc_npc_source_registry as registry
        read = registry.pc_npc_source_snapshots
        cold = self.prepared._template
        forecast = pc_forecast_frame(self.frame)
        with patch.object(registry, '_admit_sources', wraps=registry._admit_sources) as admit:
            sources = read(self.frame)
            self.assertTrue(sources)
            self.assertIs(read(self.frame), sources)
            self.assertIs(registry.pc_npc_source(self.frame, sources[0].state.actor_id), sources[0])
            self.assertEqual(admit.call_count, 1)
            self.assertEqual(read(forecast), sources)
            self.assertEqual(read(cold), sources)
            self.assertEqual(read(cold), sources)
            self.assertEqual(admit.call_count, 4)
        with self.assertRaises(ValueError):
            read(copy(self.frame))
        self.owner.release_views()
        with self.assertRaises(ValueError):
            read(forecast)
        self.owner.close()
        with self.assertRaises(ValueError):
            read(self.frame)

    def test_failed_npc_admission_is_never_reused(self):
        from towr.domain import pc_npc_source_registry as registry
        original = registry._admit_sources
        with patch.object(registry, '_admit_sources', side_effect=ValueError('bad source')):
            with self.assertRaisesRegex(ValueError, 'bad source'):
                registry.pc_npc_source_snapshots(self.frame)
        self.assertEqual(registry.pc_npc_source_snapshots(self.frame), original(self.frame))

    def test_owned_profile_queries_do_not_rebuild_all_initial_animals(self):
        with patch('towr.domain.pc_mount_companion_owner.initial_pc_companions',
                side_effect=AssertionError('reconstructed immutable mount roster')):
            first=companion_profile(self.frame,self.actor)
            for _ in range(5):
                self.assertIs(companion_profile(self.frame,self.actor),first)
        self.assertEqual(first.definition.id,'mount-companion:horse:false')

    def test_cached_profile_does_not_cache_live_injury_or_mounted_status(self):
        body=self.frame.companions[0]
        injury=body.snapshot.state.injury
        changed=replace(body,snapshot=replace(body.snapshot,state=replace(body.snapshot.state,
            injury=replace(injury,conditions=injury.conditions.with_condition(Condition.BLINDED)))))
        forecast=pc_forecast_frame(self.frame,companions=(changed,))
        self.assertIs(companion_profile(forecast,self.actor),companion_profile(self.frame,self.actor))
        normal=companion_test_request(self.frame,self.actor,'normal',Skill.MELEE,attack=True)
        blinded=companion_test_request(forecast,self.actor,'blinded',Skill.MELEE,attack=True)
        self.assertEqual(normal.quality_modifiers,())
        self.assertTrue(blinded.quality_modifiers)

    def test_changed_companion_definition_side_and_rider_cannot_borrow_profile(self):
        body=self.frame.companions[0]
        snapshot=body.snapshot
        from towr.domain.turn_models import CombatSide
        alternatives=(replace(body,snapshot=replace(snapshot,definition=replace(snapshot.definition))),
            replace(body,snapshot=replace(snapshot,state=replace(snapshot.state,side=CombatSide.OPPOSITION))))
        for changed in alternatives:
            with self.subTest(body=changed),self.assertRaises(ValueError):
                pc_forecast_frame(self.frame,companions=(changed,))

    def test_profile_rejects_copied_frame_unknown_actor_and_changed_mount_kind(self):
        with self.assertRaises(ValueError):companion_profile(copy(self.frame),self.actor)
        with self.assertRaises(ValueError):companion_profile(self.frame,'not-a-companion')
        with self.assertRaises(TypeError):companion_profile(self.frame,True)
        mounts=(replace(self.frame.mounts[0],mount=CombatMount.ELVEN_STEED),)
        changed=pc_forecast_frame(self.frame,mounts=mounts)
        with self.assertRaises(ValueError):companion_profile(changed,self.actor)

    def test_query_result_lives_only_with_its_exact_issued_frame(self):
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.rules.turn_resolution import start_combat_turn
        from unittest.mock import Mock
        calculate=Mock(return_value=('prepared',))
        first=self.owner.query(self.frame,'test',('actor',),calculate)
        self.assertIs(self.owner.query(self.frame,'test',('actor',),calculate),first)
        self.assertEqual(calculate.call_count,1)
        forecast=pc_forecast_frame(self.frame)
        self.owner.query(forecast,'test',('actor',),calculate)
        self.assertEqual(calculate.call_count,2)
        proof=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(self.frame,'pc1')+':start',
            self.frame.round_state,'pc1'))
        after=self.owner.apply(self.frame,proof)
        self.owner.query(after,'test',('actor',),calculate)
        self.assertEqual(calculate.call_count,3)
        self.owner.release_views()
        self.assertEqual(set(self.owner._queries),{id(after)})
        for stale in (self.frame,forecast,copy(after)):
            with self.assertRaises(ValueError):self.owner.query(stale,'test',('actor',),calculate)
        self.owner.close()
        self.assertEqual(self.owner._queries,{})
        with self.assertRaises(ValueError):self.owner.query(after,'test',('actor',),calculate)

    def test_query_keys_keep_argument_types_and_failed_results_separate(self):
        calls=[]
        for value in (Skill.MELEE,'melee',1,True):
            self.owner.query(self.frame,'typed',(value,),lambda value=value:calls.append(type(value)))
        self.assertEqual(calls,[Skill,str,int,bool])
        def fail():raise ValueError('bad actual source')
        for _ in range(2):
            with self.assertRaises(ValueError):self.owner.query(self.frame,'failed',(),fail)
        self.assertEqual(self.owner.query(self.frame,'failed',(),lambda:7),7)
        self.assertEqual(self.owner.query(self.frame,'failed',(),lambda:8),7)

    def test_npc_help_reuses_none_only_for_live_frame_and_leaves_no_query_context(self):
        from towr.domain.pc_npc_normal_help_models import npc_normal_help_choice
        from towr.domain.pc_actor_models import _actor_query_admissions,_actor_query_tactics
        with patch('towr.domain.pc_npc_normal_help_models._calculate_npc_normal_help_choice',
                return_value=None) as calculate:
            self.assertIsNone(npc_normal_help_choice(self.frame))
            self.assertIsNone(npc_normal_help_choice(self.frame))
            self.assertEqual(calculate.call_count,1)
            # The public cold state has independent calculations even if equal.
            npc_normal_help_choice(self.prepared._template)
            npc_normal_help_choice(self.prepared._template)
            self.assertEqual(calculate.call_count,3)
        self.assertIsNone(_actor_query_admissions.get())
        self.assertIsNone(_actor_query_tactics.get())

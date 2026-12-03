"""Patient-source queries over actual births and explicit component injuries.

These views test preparation, not invented native Wound/retention histories.
Whole paid birth/Wound/healing histories are tested in integration.
"""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_summons import priest_scene,invocation
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.unit.test_c24_champion_native import champion_scenario
from tests.unit.test_reinforcement_medical import injured_component
from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery,resolve_shallya_miracle_recovery
from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind as K
from towr.domain.faith_summon_models import SummonedNpcWound,SummonedNpcBattleEnd
from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,initial_pc_melee_state
from towr.domain.pc_miracle_models import (
    build_pc_miracle,_prepare_recovery,_independent_recovery_conditions,MiracleUnavailable,
)
from towr.domain.pc_miracle_patient_models import (
    miracle_patient_ids,miracle_patient_present,miracle_profile_wound_conditions,
)
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_prayer_effect_models import _independent_conditions
from towr.rules.injury_resolution import resolve_profile_wound


def permission(kind,*,owner=None,same_side=True,offer=None,spec=None):
    return ShallyaMiracleRecovery('gm:patient',None,(),1,(),True,True,
        patient_source=MiraclePatientSource(kind,same_side,owner,offer,spec))


class MiraclePatientQueryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        before=prepare_pc_melee_state(priest_scene())
        cls.howl=PcMeleeStep(before,invocation(before)).state
        before=prepare_pc_melee_state(reinforcement_source())
        cls.before_birth=before
        cls.birth=PcMeleeStep(before,build_pc_miracle(before,'pc','gm:reinforcements')).state

    def wounded_wolf(self):
        row=self.howl.summons[0]
        request=ProfileWoundRequest('component:actual-wolf-wound',ProfileNpcType.BRUTE,
            row.snapshot.state.injury,target_id=row.source.actor_id)
        wounded=SummonedNpcWound(row,request,resolve_profile_wound(request)).after
        return MorrPhysicalView(self.howl,{'summons':(wounded,)})

    def test_paid_howl_source_and_real_wound_prepare_numeric_healing_without_new_resources(self):
        view=self.wounded_wolf();actor=view.summons[0].source.actor_id
        spec=permission(K.PRAYER_SUMMON,owner='pc')
        self.assertEqual(miracle_patient_ids(view,'pc',spec),(actor,))
        self.assertTrue(miracle_patient_present(view,actor))
        self.assertEqual(miracle_profile_wound_conditions(view,actor),frozenset((Condition.DRAINED,)))
        healing=_prepare_recovery(view,'pc',spec,'component:healing')
        self.assertEqual(healing.spec.target_id,actor)
        self.assertIsNone(healing.spec.patient_source)
        self.assertEqual(healing.after.wounds,0)
        self.assertFalse(healing.after.conditions.has(Condition.DRAINED))
        self.assertEqual(pc_actor_injury(view,actor).wounds,1)
        self.assertEqual(view.faith_actors,self.howl.faith_actors)
        self.assertFalse(hasattr(view.summons[0].snapshot.state,'fate'))

    def test_side_filter_and_vanished_history_are_not_healing_permission(self):
        view=self.wounded_wolf();row=view.summons[0];actor=row.source.actor_id
        spec=permission(K.PRAYER_SUMMON)
        self.assertEqual(miracle_patient_ids(view,'minion1',spec),())
        unrestricted=replace(spec,patient_source=replace(spec.patient_source,same_side_only=False))
        self.assertEqual(miracle_patient_ids(view,'minion1',unrestricted),(actor,))
        end=SummonedNpcBattleEnd(view.source.id,'component:actual-end',row.source.prayer.payment.round_state)
        gone=MorrPhysicalView(view,{'summons':(replace(row,battle_end=end),)})
        self.assertEqual(pc_actor_injury(gone,actor).wounds,1)
        self.assertFalse(miracle_patient_present(gone,actor))
        with self.assertRaises(MiracleUnavailable):_prepare_recovery(gone,'pc',spec,'component:healing')

    def test_reinforcement_reference_matches_paid_offer_and_spec_only_after_birth(self):
        spec=permission(K.MIRACLE_REINFORCEMENT,owner='pc',offer='gm:reinforcements',spec='beast')
        self.assertEqual(miracle_patient_ids(self.before_birth,'pc',spec),())
        self.assertEqual(miracle_patient_ids(self.birth,'pc',spec),(self.birth.reinforcements[0].source.actor_id,))
        wrong=replace(spec,patient_source=replace(spec.patient_source,reinforcement_id='another'))
        self.assertEqual(miracle_patient_ids(self.birth,'pc',wrong),())
        with self.assertRaises(MiracleUnavailable):_prepare_recovery(self.birth,'pc',spec,'component:healing')

    def test_arrived_patient_can_query_ordinary_actions_and_its_proposed_inventory(self):
        from towr.domain.pc_hammer_recover_models import hammer_retrieval_option
        from towr.domain.pc_extinguish_models import extinguish_value
        from towr.domain.pc_npc_weapon_inventory import _view
        row=self.birth.reinforcements[1];actor=row.source.actor_id
        self.assertIsNone(hammer_retrieval_option(self.birth,actor))
        self.assertEqual(extinguish_value(self.birth,actor),0.)
        proposal=_view(self.birth,actor,row.snapshot.state.weapon_inventory)
        self.assertEqual(proposal.enemy(actor),row.snapshot)
        self.assertEqual(pc_actor_injury(proposal,actor),row.snapshot.state.injury)

    def test_multiple_actual_births_choose_first_matching_injured_body_in_bank_order(self):
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.talent_models import DeityId
        from towr.domain.pc_npc_wound_models import pc_creature_profile_wound_state
        source=reinforcement_source()
        source=replace(source,party=(replace(source.party[0],talents=faith_talents(4,deity=DeityId.TAAL)),))
        state=prepare_pc_melee_state(source)
        for _ in range(2):state=PcMeleeStep(state,build_pc_miracle(state,'pc','gm:reinforcements')).state
        spec=permission(K.MIRACLE_REINFORCEMENT,offer='gm:reinforcements',spec='beast')
        targets=miracle_patient_ids(state,'pc',spec)
        self.assertEqual(len(targets),2)
        rows=[]
        for row in state.reinforcements:
            if row.source.actor_id in targets:
                request=ProfileWoundRequest('component:wound:'+row.source.actor_id,ProfileNpcType.BRUTE,
                    row.snapshot.state.injury,target_id=row.source.actor_id)
                result=resolve_profile_wound(request)
                injury=pc_creature_profile_wound_state(row.source,result.state,request,result)
                row=replace(row,snapshot=replace(row.snapshot,state=replace(row.snapshot.state,injury=injury)))
            rows.append(row)
        view=MorrPhysicalView(state,{'reinforcements':tuple(rows)})
        healing=_prepare_recovery(view,'pc',spec,'component:healing')
        self.assertEqual(healing.spec.target_id,targets[0])
        from towr.domain.pc_actor_models import pc_actor_npc_update
        updated=MorrPhysicalView(view,pc_actor_npc_update(view,targets[0],injury=healing.after))
        self.assertEqual(_prepare_recovery(updated,'pc',spec,'component:next').spec.target_id,targets[1])

    def test_mount_is_a_patient_only_when_retained_as_a_separate_body(self):
        from tests.unit.test_pc_mount_companion_owner import source
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
        from towr.domain.spatial_models import SpatialEntityPlacement
        state=prepare_pc_melee_state(source(CombatMount.DEMIGRYPH))
        row=state.companions[0];target=row.snapshot.state.actor_id
        self.assertFalse(miracle_patient_present(state,target))
        request=ProfileWoundRequest('component:mount-wound',ProfileNpcType.BRUTE,
            row.snapshot.state.injury,target_id=target)
        result=resolve_profile_wound(request)
        injury=companion_wound_band_injury(companion_profile(state,target),result.state)
        retained=replace(row,retained_since_round=1,
            snapshot=replace(row.snapshot,state=replace(row.snapshot.state,injury=injury)))
        origin=state.battlefield.spatial.placement_for(row.rider_id)
        field=replace(state.battlefield,spatial=replace(state.battlefield.spatial,
            placements=(*state.battlefield.spatial.placements,SpatialEntityPlacement(target,origin.side_id,origin.zone_id))))
        view=MorrPhysicalView(state,{'companions':(retained,), 'battlefield':field,
            'mounts':tuple(replace(mount,mounted=False) if mount.actor_id==row.rider_id else mount for mount in state.mounts)})
        spec=permission(K.MOUNT_COMPANION,owner=row.rider_id)
        self.assertTrue(miracle_patient_present(view,target))
        healing=_prepare_recovery(view,row.rider_id,spec,'component:mount-healing')
        self.assertEqual(healing.spec.target_id,target)
        self.assertEqual(healing.after.wounds,0)
        self.assertFalse(healing.after.conditions.has(Condition.DRAINED))
        self.assertEqual(pc_actor_injury(view,target).wounds,1)
        second=ProfileWoundRequest('component:second-mount-wound',ProfileNpcType.BRUTE,injury,target_id=target)
        second_result=resolve_profile_wound(second)
        twice=replace(retained,snapshot=replace(retained.snapshot,
            state=replace(retained.snapshot.state,injury=second_result.state)))
        partial_view=MorrPhysicalView(view,{'companions':(twice,)})
        partial=_prepare_recovery(partial_view,row.rider_id,spec,'component:partial-mount-healing')
        self.assertEqual(partial.after.wounds,1)
        self.assertTrue(partial.after.conditions.has(Condition.DRAINED))

    def test_champion_healing_preserves_independent_armour_burden(self):
        from towr.domain.armour_models import ArmourLoadout,BodyArmour
        source=champion_scenario()
        npc=replace(source.enemies[0].definition.generated_components,strength=2,
            armour=ArmourLoadout(body=(BodyArmour.HEAVY,),benefit=BodyArmour.HEAVY))
        source=replace(source,enemies=(npc.participant('minion1'),))
        view=injured_component(initial_pc_melee_state(source),'minion1')
        before=pc_actor_injury(view,'minion1')
        self.assertEqual(tuple(w.table_total for w in before.wounds),(10,18))
        self.assertIn(Condition.BURDENED,_independent_conditions(view,'minion1'))
        spec=ShallyaMiracleRecovery('gm:heal-champion','minion1',(1,2),0,(),True,True)
        healing=resolve_shallya_miracle_recovery(spec,before,_independent_conditions(view,'minion1'))
        self.assertTrue(all(w.healed for w in healing.after.wounds))
        self.assertTrue(healing.after.conditions.has(Condition.BURDENED))
        self.assertFalse(healing.after.conditions.has(Condition.DRAINED))

    def test_champion_gm_unconsciousness_is_independent_of_healed_wounds(self):
        from tests.unit.test_faith_morr_consciousness import change
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.pc_npc_champion_models import npc_champion_updates
        frame=initial_pc_melee_state(champion_scenario())
        body=injured_component(frame,'minion1')
        injury=pc_actor_injury(body,'minion1')
        ledger=protection(injury,battle_id=frame.source.id,target_id='minion1')
        ledger=append_morr_mortality(ledger,change(injury,FaithConsciousnessFact('gm:awake','minion1',True),False))
        view=MorrPhysicalView(body,{'morr_protections':(ledger,),**npc_champion_updates(body,'minion1',injury=ledger.state)})
        self.assertIn(Condition.DEFENCELESS,_independent_conditions(view,'minion1'))
        spec=ShallyaMiracleRecovery('gm:heal-champion','minion1',(1,2),0,(),True,True)
        independent=_independent_recovery_conditions(view,'minion1',spec)
        healing=resolve_shallya_miracle_recovery(spec,ledger.state,independent)
        self.assertTrue(healing.after.conditions.has(Condition.DEFENCELESS))

    def test_explicit_miracle_consciousness_does_not_remove_independent_ailment_symptoms(self):
        from tests.unit.test_pc_prayer_action import description
        from tests.unit.test_talent_actor_source import npc
        from tests.unit.test_faith_morr_consciousness import change
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind,FaithAilmentState
        from towr.domain.faith_miracle_healing_models import MiracleBodyFunction
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.domain.pc_npc_champion_models import npc_champion_updates
        source=description(PrayerId.BITTER_CARTHASIS)
        patient=replace(npc(),injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)
        symptoms=frozenset((Condition.DEFENCELESS,Condition.DRAINED))
        disease=FaithAilment('gm:disease','gm:symptoms',FaithAilmentKind.DISEASE,symptoms,())
        context=replace(source.battlefield.faith_context,ailments=(FaithAilmentState('minion1',(disease,)),))
        source=replace(source,enemies=(patient.participant('minion1'),),
            battlefield=replace(source.battlefield,faith_context=context))
        frame=prepare_pc_melee_state(source)
        body=injured_component(frame,'minion1');injury=pc_actor_injury(body,'minion1')
        ledger=protection(injury,battle_id=frame.source.id,target_id='minion1')
        ledger=append_morr_mortality(ledger,change(injury,FaithConsciousnessFact('gm:awake','minion1',True),False,
            independent=frozenset((Condition.DEFENCELESS,))))
        view=MorrPhysicalView(body,{'morr_protections':(ledger,),**npc_champion_updates(body,'minion1',injury=ledger.state)})
        spec=ShallyaMiracleRecovery('gm:heal-champion','minion1',(1,2),0,(),True,True,
            MiracleBodyFunction(True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,True))
        independent=_independent_recovery_conditions(view,'minion1',spec)
        self.assertTrue(symptoms<=independent)
        healing=resolve_shallya_miracle_recovery(spec,ledger.state,independent)
        self.assertTrue(symptoms<=healing.after.conditions.conditions)

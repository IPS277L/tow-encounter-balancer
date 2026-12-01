"""Literal wave Conditions, real Wounds and printed destruction under Morr."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.talent_sources import paid_talent
from tests.unit.test_faith_chill_prayers import Choose
from tests.unit.test_faith_hammer_trigger import witness
from tests.unit.test_faith_weapon_prayers import use_for
from tests.unit.test_faith_morr_death import protection,released
from towr.domain.condition_models import Condition,ConditionState,StaggerChoice
from towr.domain.faith_morr_cleaving_models import MorrCleavingConditions,MorrCleavingMinionDefeat
from towr.domain.faith_morr_death_models import append_morr_mortality,MorrProfileWound
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.pc_cleaving_blow_models import CleavingBlowTrigger,PcCleavingStartProof,PcCleavingTargetProof
from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.undead_minion_models import UndeadMinionSource,undead_minion_stagger_defeat_spec
from towr.domain.weapon_catalog import WeaponKind
from towr.rules.stagger_impact_resolution import resolve_stagger_impact,profile_wound_request_for_impact


def wave_impact(*,repeated=False,undead=False):
    use=use_for(WeaponKind.GREATAXE)
    weapon=witness(use,damage=10)
    trigger=CleavingBlowTrigger(0,0,weapon.resolution.profile_wound.request_id,0,
        use.actor_id,weapon.request.target_id,use,paid_talent(TalentId.CLEAVING_BLOW))
    wave=PcCleavingStartProof(trigger,('npc',))
    conditions=ConditionState(frozenset((Condition.STAGGERED,))) if repeated else ConditionState()
    before=ProfileInjuryState(0,1 if undead else 3,conditions)
    spec=undead_minion_stagger_defeat_spec(UndeadMinionSource('npc'),'npc') if undead else None
    request=StaggerImpactRequest(wave.wave_id+':target:npc','npc',
        TargetInjuryPolicy.MINION if undead else TargetInjuryPolicy.BRUTE,before,False,False,
        minion_stagger_defeat=spec)
    result=resolve_stagger_impact(request,SequenceRandom(()),decisions=Choose(StaggerChoice.SUFFER_WOUND))
    return wave,PcCleavingTargetProof(wave.wave_id,request,result)


class FaithCleavingMortalityTests(TestCase):
    def test_existing_wave_profile_ack_keeps_its_actual_brewguard_focus_without_another_wound(self):
        from tests.support.pc_melee_fixtures import make_pc_melee_party_scenario
        from tests.support.pc_weapon_sources import initial_weapon_items
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcTwoHandedGrip
        from towr.domain.pc_npc_catalog import create_pc_book_npc,PcBookNpcProfile
        from towr.domain.pc_npc_distraction_models import PcNpcCleavingDistractionSource
        from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof
        from towr.domain.faith_morr_profile_ack_models import MorrProfileAcknowledgement
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        source=make_pc_melee_party_scenario(pc_count=2,enemy_count=3,max_rounds=1)
        members=tuple(replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.GREATAXE,
            weapon_skill=1,strength=5,toughness=20),initial_weapon_hand=PcTwoHandedGrip.BOTH,
            combat_equipment=initial_weapon_items(PcMeleeWeapon.GREATAXE,PcTwoHandedGrip.BOTH),
            talents=(paid_talent(TalentId.CLEAVING_BLOW),)) for member in source.party)
        guard=create_pc_book_npc(PcBookNpcProfile.DWARF_BREWGUARD_WARHAMMER,'minion3')
        source=replace(source,party=members,enemies=(*source.enemies[:2],guard),
            facts=replace(source.facts,outnumbering_bonus_approved=False))
        result=run_pc_melee_scenario(source,SequenceRandom([1,10,10]*2+[10]*800))
        step=next(step for step in result.steps if type(step.proof) is PcCleavingProfileProof
            and step.proof.target_id=='minion3')
        receipt=MorrProfileAcknowledgement(step.source,step.proof)
        self.assertIs(type(receipt.distraction_source),PcNpcCleavingDistractionSource)
        self.assertEqual(receipt.distraction_source.focus_actor_id,'pc2')
        self.assertEqual(receipt.previous_state.wounds,1)
        self.assertEqual(receipt.state.wounds,1)
        protected=protection(receipt.previous_state,battle_id=source.id,target_id='minion3')
        after=append_morr_mortality(protected,receipt)
        self.assertTrue(after.state.conditions.has(Condition.DISTRACTED))
        self.assertFalse(after.dead)

    def test_actual_new_condition_preserves_health_and_rejects_foreign_or_replayed_wave(self):
        wave,target=wave_impact()
        protected=protection(target.request.target_state,target_id='npc')
        receipt=MorrCleavingConditions('battle',wave,target)
        after=append_morr_mortality(protected,receipt)
        self.assertTrue(after.state.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.state.wounds,0)
        self.assertFalse(after.dead)
        self.assertTrue(after.current_contact.active)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(after,receipt)
        with self.assertRaises((ValueError,TypeError)):
            MorrCleavingConditions('battle',replace(wave,target_ids=('foreign',)),target)
        with self.assertRaises((ValueError,TypeError)):
            MorrCleavingConditions('battle',wave,replace(target,result=replace(target.result,
                state=target.request.target_state)))
        with self.assertRaises(ValueError):
            append_morr_mortality(protected,replace(receipt,battle_id='foreign'))

    def test_repeated_stagger_uses_its_real_profile_wound_without_new_attack_or_health_delta(self):
        wave,target=wave_impact(repeated=True)
        self.assertIsNotNone(target.result.profile_wound)
        protected=protection(target.request.target_state,target_id='npc')
        conditions=MorrCleavingConditions('battle',wave,target)
        source=profile_wound_request_for_impact(target.request,
            replace(target.request.target_state,conditions=target.result.stagger.state))
        after=append_morr_mortality(append_morr_mortality(protected,conditions),
            MorrProfileWound('npc',source,target.result.profile_wound))
        self.assertEqual(after.state.wounds,1)
        self.assertFalse(after.dead)
        self.assertEqual(after.pending_causes,())
        with self.assertRaises(ValueError):MorrCleavingMinionDefeat('battle',wave,target)

    def test_printed_undead_destruction_is_a_deferred_fatal_cause_without_wounds_or_body_destruction(self):
        wave,target=wave_impact(repeated=True,undead=True)
        self.assertIsNotNone(target.result.minion_stagger_defeat)
        self.assertIsNone(target.result.profile_wound)
        protected=protection(target.request.target_state,target_id='npc')
        direct=MorrCleavingMinionDefeat('battle',wave,target)
        after=append_morr_mortality(protected,direct)
        self.assertEqual(after.state.wounds,0)
        self.assertTrue(after.state.defeated)
        self.assertFalse(after.dead)
        self.assertFalse(after.body_destroyed)
        self.assertEqual(after.pending_causes,(direct,))
        with self.assertRaises(ValueError):append_morr_mortality(after,direct)
        self.assertTrue(append_morr_mortality(after,released(after.contact)).dead)

"""Body-specific Stupidity and Grudge attention under actual Bilocation."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_initial_bilocation import seed
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_pc_bilocation_combat import scenario
from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_c26_npc_magic_native import mage
from tests.support.magic_weapon_battles import run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.pc_bilocation_combat import bilocation_body_targets,bilocation_body_view
from towr.domain.pc_cooler_heads_models import CoolerHeadsUse,CoolerHeadsBodyTarget,PcCoolerHeadsActionProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_npc_grudge_policy_models import PcNpcGrudgePolicy
from towr.domain.pc_npc_grudge_models import grudge_for_body
from towr.domain.pc_troll_stupidity_models import active_stupidity,PcTrollStupidityProof
from towr.domain.condition_models import Condition
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


def attention_source(*,grudge=False, body=BilocationBody.SECOND):
    source=unmemorised(scenario(RangedWeaponRange.CLOSE,damage=1))
    old_mage=mage(champion=grudge)
    options=dict(injury_policy=TargetInjuryPolicy.CHAMPION if grudge else TargetInjuryPolicy.BRUTE,
        wound_limit=None if grudge else 4,toughness=20,
        wizard=replace(old_mage.wizard,lores=('illusion',),memorised_spells=()))
    if grudge:
        options['support']=NpcSupportSource('gm:miner',grudges_to_settle=True)
    else:
        options['brute_wounds']=BruteWoundSource('gm:troll',stupidity=True)
    actor=replace(old_mage,**options)
    ally=actor.participant('mage',side=CombatSide.PLAYERS_AND_ALLIES)
    guard=replace(mage(),wizard=None,talents=(),fellowship=1,leadership=4,
        support=NpcSupportSource('gm:guard',cooler_heads=True)).participant('guard',side=CombatSide.PLAYERS_AND_ALLIES)
    opponent=replace(mage(champion=True),wizard=None,talents=()).participant('minion1')
    fact,=source.battlefield.bilocations
    fact=replace(fact,caster_id='mage',second_zone_id='arena:zone:0')
    use=CoolerHeadsUse('order','gm:order','guard',1,('mage',),
        (CoolerHeadsBodyTarget('mage',body),))
    source=replace(source,npc_allies=(guard,ally),enemies=(opponent,),
        player_side_activation_order=('guard','mage','pc1'),enemy_target_priority=('pc1','mage','guard'),
        npc_defeat_decisions=(MinionDefeatDecision('minion1','guard',NpcDefeatDisposition.KNOCKED_OUT,True),
            *((MinionDefeatDecision('minion1','mage',NpcDefeatDisposition.KNOCKED_OUT,True),) if not grudge else ())),
        npc_grudge_policies=(PcNpcGrudgePolicy('mage','minion1'),) if grudge else (),
        battlefield=replace(source.battlefield,bilocations=(fact,),cooler_heads_uses=(use,)))
    return with_spells(source,seed('mage'))


class BilocatedNpcAttentionTests(PcPreparedAssertions, TestCase):
    def test_first_wound_focus_replaces_grudge_without_erasing_relationship(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_npc_distraction_models import PcNpcDistractionSource,npc_distraction_for_body
        from towr.domain.pc_npc_grudge_models import pc_npc_grudge_melee_modifiers
        from towr.domain.pc_npc_grudge_policy_models import GRUDGES_TO_SETTLE_RULE_ID
        source=magic_battle('sword',players=2,pc_strength=10,npc_toughness=3)
        original=source.enemies[0]
        actor=original.state.actor_id
        profile=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.BRUTE,
            wound_limit=5,support=NpcSupportSource('gm:grudge',grudges_to_settle=True),
            brute_wounds=BruteWoundSource('gm:wound',distract_attacker=True))
        source=replace(source,enemies=(profile.participant(actor),),
            npc_grudge_policies=(PcNpcGrudgePolicy(actor,'ally:1'),))
        result=run_native(self,source,Constant(1))
        focus,=result.state.npc_distractions
        self.assertIs(type(focus),PcNpcDistractionSource)
        self.assertEqual(focus.focus_actor_id,'pc')
        self.assertEqual(npc_distraction_for_body(result.state,actor,None),focus)
        self.assertIsNone(grudge_for_body(result.state,actor))
        self.assertEqual(pc_npc_grudge_melee_modifiers(result.state,actor,'ally:1')[0].rule_id,
            GRUDGES_TO_SETTLE_RULE_ID)

    def test_spatial_refocus_spends_real_recover_and_preserves_grudge_relationship(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_distraction_models import PcDistractRecovery
        from towr.domain.pc_npc_grudge_models import pc_npc_grudge_melee_modifiers
        from towr.domain.test_models import Skill
        source=magic_battle('sword',distance='long',pc_strength=1,npc_toughness=3)
        original=source.enemies[0]
        actor=original.state.actor_id
        profile=replace(original.definition.generated_components,reason=3,willpower=4,
            support=NpcSupportSource('gm:grudge',grudges_to_settle=True))
        source=replace(source,enemies=(profile.participant(actor),),
            npc_grudge_policies=(PcNpcGrudgePolicy(actor,'pc'),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        result=run_native(self,source,Constant(3))
        step,=(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcDistractRecovery)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.request.choice.test_skill,Skill.WILLPOWER)
        self.assertTrue(proof.result.resolution.removed)
        self.assertTrue(step.source.npc_distractions)
        self.assertEqual(step.state.npc_distractions,())
        self.assertFalse(step.state.enemy(actor).state.injury.conditions.has(Condition.DISTRACTED))
        self.assertTrue(pc_npc_grudge_melee_modifiers(step.state,actor,'pc'))

    def test_confirmed_focus_death_preserves_independent_stupidity(self):
        from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
        source=attention_source(grudge=True)
        original=source.npc_allies[1]
        mage=replace(original.definition.generated_components,
            injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=5,
            brute_wounds=BruteWoundSource('gm:stupidity',stupidity=True),wizard=None,talents=()).participant(
                'mage',side=CombatSide.PLAYERS_AND_ALLIES)
        original_enemy=source.enemies[0].definition.generated_components
        focus=replace(original_enemy,injury_policy=TargetInjuryPolicy.MINION,toughness=1,
            defence=2,agility=1).participant('minion1')
        other=replace(original_enemy,toughness=20).participant('minion2')
        player=replace(source.party[0],pc=replace(source.party[0].pc,strength=20,weapon_skill=6,melee=6),
            target_priority=('minion1','minion2'),defeat_decisions=tuple(
                MinionDefeatDecision('pc1',target,NpcDefeatDisposition.KILLED,True)
                for target in ('minion1','minion2')))
        decisions=tuple(MinionDefeatDecision(attacker,target,NpcDefeatDisposition.KNOCKED_OUT,True)
            for attacker,target in (('guard','minion1'),('mage','minion1'),('minion1','guard'),
                ('minion2','guard'),('minion1','mage'),('minion2','mage')))
        source=replace(source,ongoing_spells=(),battlefield=replace(source.battlefield,bilocations=(),cooler_heads_uses=()),
            party=(player,),npc_allies=(source.npc_allies[0],mage),enemies=(focus,other),
            enemy_activation_order=('minion1','minion2'),player_side_activation_order=('pc1','guard','mage'),
            npc_defeat_decisions=decisions)
        result=run_native(self,source,Constant(1))
        step,=(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcNpcDistractionExpiredProof)
        self.assertEqual(step.state.npc_distractions,())
        self.assertTrue(active_stupidity(step.state,'mage'))
        self.assertTrue(step.state.enemy('mage').state.injury.conditions.has(Condition.DISTRACTED))
    def test_delayed_necropolis_curse_keeps_spell_releasing_body(self):
        from tests.integration.test_nehekharan_native import king_defeat_battle
        from towr.domain.pc_bilocation_models import PcBilocation,PcBilocationTurn
        from towr.domain.pc_magic_source_models import PcWizardProfile
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponAreaEndProof
        from towr.domain.pc_necropolis_curse_models import NECROPOLIS_CURSE_RULE_ID
        from towr.domain.pc_improvised_spell_models import PcImprovisedSpell,PettyEffect,PettyHazard,PettyHazardTrigger,PettyDuration
        from towr.domain.magic_models import SpellRange
        from towr.domain.test_models import Skill
        from towr.domain.talent_catalog import TalentId
        from tests.support.talent_sources import paid_talent
        from towr.domain.pc_bilocation_combat import current_bilocation_target
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        source=king_defeat_battle()
        caster=source.party[1]
        caster=replace(caster,talents=(paid_talent(TalentId.WIZARD),),talent_facts=None,
            wizard=PcWizardProfile('human',1,('illusion',),(),True),pc=replace(caster.pc,reason=8,willpower=4,melee=1,weapon_skill=1))
        declaration=PcBilocation(caster.actor_id,'arena:zone:0','gm:copy',(PcBilocationTurn(1,BilocationBody.FIRST),))
        hazard=PettyHazard(Skill.ATHLETICS,10,True,(),(PettyHazardTrigger.TURN_END,),NpcDefeatDisposition.KILLED)
        spell=PcImprovisedSpell('pit',caster.actor_id,'gm:spell','illusion',source.enemy_activation_order[0],
            PettyEffect.HAZARD,'Illusory dangerous terrain',SpellRange.MEDIUM,arcane_paraphernalia=True,
            hazard=hazard,duration=PettyDuration(0))
        source=replace(source,party=(source.party[0],caster),facts=replace(source.facts,daylight_confirmed=True),
            battlefield=replace(source.battlefield,bilocations=(declaration,),improvised_spells=(spell,)))
        source=with_spells(source,seed(caster.actor_id))
        from tests.integration.test_casting_window_native import PrefixDice
        # The caster's release body is revealed by its own subsequent Hazard;
        # the surviving physical body must not inherit its particular curse.
        result=run_native(self,source,PrefixDice((1,)*25+(3,)*35+(6,)*60))
        curse,=result.state.necropolis_curses
        cast,=tuple(row for row in completed_casting_proofs(result.state.history) if row.spell_id==spell)
        # A nonphysical channel may build progress, but the actual releasing
        # body must be the one cursed even though the delayed Hazard is later.
        event=next(step for step in result.steps if cast in completed_casting_proofs((pc_melee_proof_event(step.proof),)))
        self.assertEqual(curse.body_target,current_bilocation_target(event.source,caster.actor_id))
        from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
        self.assertFalse(frozen_bilocation_body_present(result.state,curse.body_target))
        self.assertFalse(any(type(proof:=pc_melee_proof_event(step.proof)) is PcWeaponHazardProof
            and proof.request.exposure.rule_id==NECROPOLIS_CURSE_RULE_ID for step in result.steps))
        self.assertTrue(any(type(proof:=pc_melee_proof_event(step.proof)) is PcWeaponAreaEndProof
            and proof.action_id==curse.id for step in result.steps))
    def test_necropolis_hazard_uses_actual_attacking_second_body(self):
        from tests.integration.test_nehekharan_native import king_defeat_battle
        from towr.domain.pc_bilocation_models import PcBilocation,PcBilocationTurn
        from towr.domain.pc_magic_source_models import PcWizardProfile
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        from towr.domain.pc_necropolis_curse_models import NECROPOLIS_CURSE_RULE_ID
        from towr.domain.talent_catalog import TalentId
        from tests.support.talent_sources import paid_talent
        source=king_defeat_battle()
        killer=source.party[1]
        killer=replace(killer,talents=(paid_talent(TalentId.WIZARD),),talent_facts=None,
            wizard=PcWizardProfile('human',1,('illusion',),(),True),pc=replace(killer.pc,reason=3,willpower=4))
        declaration=PcBilocation(killer.actor_id,'arena:zone:0','gm:copy',(PcBilocationTurn(1,BilocationBody.SECOND),))
        source=replace(source,party=(source.party[0],killer),facts=replace(source.facts,daylight_confirmed=True),
            battlefield=replace(source.battlefield,bilocations=(declaration,)))
        source=with_spells(source,seed(killer.actor_id))
        result=run_native(self,source,Constant(3))
        curse,=result.state.necropolis_curses
        self.assertEqual(curse.enemy_id,killer.actor_id)
        self.assertIsNotNone(curse.body_target)
        self.assertNotEqual(curse.body_target.body_id,killer.actor_id)
        hazard,=(pc_melee_proof_event(step.proof) for step in result.steps
            if type(proof:=pc_melee_proof_event(step.proof)) is PcWeaponHazardProof
            and proof.request.exposure.rule_id==NECROPOLIS_CURSE_RULE_ID)
        self.assertEqual(hazard.request.bilocation_target,curse.body_target)
    def test_stupidity_is_inherited_but_cooler_heads_removes_only_parked_body(self):
        source=attention_source()
        result=run_native(self,source,Constant(1))
        suppress=next(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcTrollStupidityProof
            and proof.body is not None and proof.result.ability_state.suppressed_until_battle_end)
        body=pc_melee_proof_event(suppress.proof).body
        self.assertNotEqual(body.body_id,'mage')
        targets=tuple(bilocation_body_targets(suppress.state,'mage').values())
        first=next(row for row in targets if row.body_id=='mage')
        self.assertTrue(active_stupidity(suppress.state,'mage',body=first))
        self.assertFalse(active_stupidity(suppress.state,'mage',body=body))
        self.assertFalse(bilocation_body_view(suppress.state,body).enemy('mage').state.injury.conditions.has(Condition.DISTRACTED))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_grudge_source_is_inherited_and_removal_is_body_specific(self):
        source=attention_source(grudge=True)
        result=run_native(self,source,Constant(1))
        step=next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcCoolerHeadsActionProof)
        effect,=pc_melee_proof_event(step.proof).effects
        body=effect.target.body
        first=next(row for row in bilocation_body_targets(step.state,'mage').values() if row.body_id=='mage')
        self.assertIsNotNone(grudge_for_body(step.state,'mage',first))
        self.assertIsNone(grudge_for_body(step.state,'mage',body))
        self.assertTrue(bilocation_body_view(step.state,first).enemy('mage').state.injury.conditions.has(Condition.DISTRACTED))
        self.assertFalse(bilocation_body_view(step.state,body).enemy('mage').state.injury.conditions.has(Condition.DISTRACTED))

    def test_grudge_source_follows_restored_physical_body(self):
        source=attention_source(grudge=True,body=BilocationBody.FIRST)
        result=run_native(self,source,Constant(1))
        step=next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcCoolerHeadsActionProof)
        targets=tuple(bilocation_body_targets(step.state,'mage').values())
        first=next(row for row in targets if row.body_id=='mage')
        second=next(row for row in targets if row.body_id!='mage')
        self.assertIsNone(grudge_for_body(step.state,'mage',first))
        self.assertIsNotNone(grudge_for_body(step.state,'mage',second))
        self.assertFalse(any(row.actor_id=='mage' for row in step.state.npc_distractions))
        parked=bilocation_body_view(step.state,second)
        self.assertTrue(any(row.actor_id=='mage' for row in parked.npc_distractions))

    def test_grudge_confirmed_focus_death_expires_both_physical_sources(self):
        from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
        source=attention_source(grudge=True)
        # A separate real attack defeats the exact opposing focus while
        # both Miner bodies still carry their inherited encounter source.
        original=source.enemies[0]
        enemy=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.MINION,
            toughness=1,defence=2,agility=1).participant('minion1')
        player=replace(source.party[0],pc=replace(source.party[0].pc,strength=20,weapon_skill=6,melee=6),
            defeat_decisions=tuple(replace(row,disposition=NpcDefeatDisposition.KILLED) for row in source.party[0].defeat_decisions))
        # Party goes first and leaves both grudge targets available for expiry.
        other=replace(original.definition.generated_components,toughness=20).participant('minion2')
        source=replace(source,ongoing_spells=(),party=(replace(player,target_priority=('minion1','minion2'),defeat_decisions=(*player.defeat_decisions,
                    MinionDefeatDecision('pc1','minion2',NpcDefeatDisposition.KILLED,True))),),
            enemies=(enemy,other),enemy_activation_order=('minion1','minion2'),
            player_side_activation_order=('pc1','guard','mage'),
            npc_defeat_decisions=(*source.npc_defeat_decisions,
                MinionDefeatDecision('guard','minion1',NpcDefeatDisposition.KILLED,True),
                MinionDefeatDecision('mage','minion1',NpcDefeatDisposition.KILLED,True),
                MinionDefeatDecision('minion2','guard',NpcDefeatDisposition.KNOCKED_OUT,True)))
        source=with_spells(source,seed('mage'))
        result=run_native(self,source,Constant(1))
        expiry=tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcNpcDistractionExpiredProof)
        self.assertEqual(len(expiry),2)
        self.assertEqual(len({pc_melee_proof_event(step.proof).body.body_id for step in expiry}),2)
        self.assertFalse(any(row.actor_id=='mage' for row in result.state.npc_distractions))

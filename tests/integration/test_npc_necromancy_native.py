"""Intrinsic GM Wizard sources, Necromancer/Liche healing (GM1.1 VII133/171)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.faith_undead_prayer_models import UndeadMind
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_casting_choice_models import PcMixingWinds
from towr.domain.pc_countercasting_models import completed_casting_proofs,PcCountercastingProof
from towr.domain.pc_magic_actor_models import actor_wizard
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId,PcWizardProfile
from towr.domain.pc_melee_result_models import pc_melee_proof_event,initial_pc_melee_state
from towr.domain.pc_npc_necromancy_models import PcNecromancyHeal
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.undead_creature_models import UndeadCreature,UndeadForm
from towr.engine.pc_melee_runner import complete_pc_melee_step


def necromancy_battle(kind,*,rounds=2,extra=0):
    source=magic_battle('sword',count=2,rounds=rounds,pc_ws=6,pc_strength=20,pc_toughness=20,
        npc_ws=1,npc_toughness=1)
    skeleton,mage=source.enemies
    skeleton_npc=skeleton.definition.generated_components
    caster_npc=replace(mage.definition.generated_components, injury_policy=TargetInjuryPolicy.CHAMPION,
        toughness=20,reason=6,willpower=5,support=NpcSupportSource('gm:npc-magic',spellcasting=kind,
            arcane_paraphernalia=True,nehekharan_immortal=kind is NpcSpellcastingKind.MORTUARY_CULTIST))
    caster_id=mage.state.actor_id
    skeleton_id=skeleton.state.actor_id
    field=replace(source.battlefield,undead_creatures=(UndeadCreature(skeleton_id,'gm:skeleton',UndeadMind.MINDLESS,
        form=UndeadForm.SKELETON),),mixing_winds=(PcMixingWinds(caster_id,1,extra),) if extra else ())
    player=source.party[0]
    decisions=tuple(replace(row,disposition=NpcDefeatDisposition.KILLED) for row in player.defeat_decisions)
    player=replace(player,defeat_decisions=decisions)
    return replace(source,party=(player,),enemies=(skeleton_npc.participant(skeleton_id),caster_npc.participant(caster_id)),
        battlefield=field)


class NpcNecromancyNativeTests(PcPreparedAssertions, TestCase):
    def test_intrinsic_spells_cannot_be_acquired_by_generic_pc_wizard(self):
        for spell in (PcSpellId.INVOCATION_OF_NEHEK,PcSpellId.ARISE):
            with self.assertRaisesRegex(ValueError,'intrinsic NPC spell'):
                PcWizardProfile('human',2,('necromancy',),(spell,),True)
        source=necromancy_battle(NpcSpellcastingKind.NECROMANCER)
        wizard=actor_wizard(initial_pc_melee_state(source),source.enemy_activation_order[1])
        self.assertEqual(wizard.wizard_level,2)
        self.assertIn(PcSpellId.INVOCATION_OF_NEHEK,wizard.memorised_spells)
        self.assertFalse(source.enemies[1].definition.talents)

    def test_invocation_revives_actual_defeated_minion_for_next_round(self):
        source=necromancy_battle(NpcSpellcastingKind.NECROMANCER)
        result=run_native(self,source,Constant(3))
        target,caster=source.enemy_activation_order
        step=next(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcMagicEffectProof
            and type(proof.result) is PcNecromancyHeal and proof.result.revived)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.result.target_id,target)
        self.assertTrue(step.source.enemy(target).state.injury.defeated)
        self.assertFalse(step.state.enemy(target).state.injury.defeated)
        self.assertEqual(step.state.enemy(target).state.injury.wounds,0)
        self.assertEqual(step.state.enemy(target).definition,step.source.enemy(target).definition)
        self.assertIn(target,step.state.round_state.excluded_turn_entity_ids)
        self.assertFalse(step.state.reinforcements)
        self.assertEqual(step.state.party[0].fate,step.source.party[0].fate)
        self.assertTrue(any(row.actor_id==caster and row.spell_id is PcSpellId.INVOCATION_OF_NEHEK
            for row in completed_casting_proofs(step.state.history)))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.state,step.proof)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_mortuary_ritual_adds_stationary_die_and_uses_arise(self):
        source=necromancy_battle(NpcSpellcastingKind.MORTUARY_CULTIST,rounds=1)
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.ARISE)
        self.assertEqual(tuple(row.amount for row in cast.request.casting_request.test.dice_modifiers
            if row.rule_id=='RULE-NPC-MAGIC:mortuary-cultist'),(1,))

    def test_necromancer_declared_bonus_adds_actual_miscast_dice(self):
        source=necromancy_battle(NpcSpellcastingKind.NECROMANCER,rounds=1,extra=1)
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.INVOCATION_OF_NEHEK)
        self.assertEqual(cast.execution.casting.miscast_dice_added,1)
        self.assertEqual(cast.execution.casting.follow_ups[0].rule_id,'RULE-NPC-MAGIC:spellcaster-extra-dice')

    def test_existing_living_brute_heals_one_real_wound(self):
        source=necromancy_battle(NpcSpellcastingKind.NECROMANCER,rounds=1)
        target,caster=source.enemies
        brute=replace(target.definition.generated_components,injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=2)
        source=replace(source,enemies=(brute.participant(target.state.actor_id),caster))
        result=run_native(self,source,Constant(3))
        healing=next(row.result for row in result.state.history if type(row) is PcMagicEffectProof
            and type(row.result) is PcNecromancyHeal)
        self.assertFalse(healing.revived)
        self.assertEqual((healing.before.wounds,healing.state.wounds),(1,0))

    def test_intrinsic_countercast_has_real_level_two_pool_without_dispeller_talent(self):
        from tests.integration.test_countercasting_native import counter_scene
        from tests.integration.test_casting_window_native import PrefixDice
        source=counter_scene(enemies=1)
        original=source.enemies[0]
        npc=replace(original.definition.generated_components,talents=(),injury_policy=TargetInjuryPolicy.CHAMPION,
            endurance=4,support=NpcSupportSource('gm:counter',spellcasting=NpcSpellcastingKind.NECROMANCER))
        source=replace(source,enemies=(npc.participant(original.state.actor_id),))
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        result=run_pc_melee_scenario(source,PrefixDice((1,1,1,9,10,10)))
        reaction,=(row for row in result.state.history if type(row) is PcCountercastingProof)
        self.assertEqual(reaction.request.wizard_level,2)
        self.assertEqual(reaction.request.test.profile.base_dice,npc.reason)
        self.assertEqual(reaction.request.test.profile.threshold,npc.willpower)
        self.assertEqual(reaction.result.miscast_dice_added,1)
        self.assertFalse(hasattr(result.state.enemy(original.state.actor_id).state,'fate'))

    def test_djaf_zone_snapshot_and_usekhp_conditions_use_actual_lifetimes(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_necromancy_models import vanhel_melee_test
        from towr.domain.pc_npc_necromancy_models import DJAF,USEKHP,djaf_melee_modifiers
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        source=necromancy_battle(NpcSpellcastingKind.MORTUARY_CULTIST,rounds=2)
        target,caster=source.enemies
        source=replace(source,enemies=(replace(target.definition.generated_components,toughness=80).participant(target.state.actor_id),caster),
            party=(replace(source.party[0],pc=replace(source.party[0].pc,strength=1)),),
            battlefield=replace(source.battlefield,undead_creatures=(UndeadCreature(target.state.actor_id,'gm:undead',UndeadMind.SENTIENT),)))
        result=run_native(self,source,Constant(3))
        casts=completed_casting_proofs(result.state.history)
        self.assertEqual(tuple(cast.spell_id for cast in casts),(DJAF,USEKHP))
        self.assertEqual(tuple(effect.target_id for effect in casts[0].targets.follow_ups),source.enemy_activation_order)
        self.assertEqual(casts[0].targets.selected_target_id,source.facts.zone_id+':zone:0')
        self.assertEqual(len(djaf_melee_modifiers(result.state,target.state.actor_id)),1)
        self.assertFalse(djaf_melee_modifiers(result.state,'pc'))
        self.assertTrue(result.state.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertEqual(len(tuple(row for row in pc_cast_spell_lifetimes(result.state) if row.active)),2)

    def test_intrinsic_vanhel_buffs_sentient_undead_without_pg_form_requirement(self):
        from towr.domain.pc_necromancy_models import vanhel_effects
        source=necromancy_battle(NpcSpellcastingKind.NECROMANCER,rounds=1)
        target,caster=source.enemies
        source=replace(source,enemies=(replace(target.definition.generated_components,toughness=80).participant(target.state.actor_id),caster),
            party=(replace(source.party[0],pc=replace(source.party[0].pc,strength=1)),),
            battlefield=replace(source.battlefield,undead_creatures=(UndeadCreature(target.state.actor_id,'gm:undead',UndeadMind.SENTIENT),)))
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.NPC_VANHELS_DANSE_MACABRE)
        self.assertEqual(len(vanhel_effects(result.state,target.state.actor_id)),1)
        self.assertFalse(vanhel_effects(result.state,caster.state.actor_id))

    def test_dwellers_variant_has_real_zone_hazard_appearance_entry_and_turn_end(self):
        from towr.domain.pc_improvised_spell_models import PettyHazardTrigger
        from towr.domain.pc_npc_dwellers_models import NpcDwellersHazard
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.pc_scene_feature_models import scene_zone_features
        from towr.domain.pc_necromancy_battlefield_models import dwellers_prevent_standing
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.turn_models import CombatSide
        source=necromancy_battle(NpcSpellcastingKind.NECROMANCER,rounds=2)
        other,caster=source.enemies
        declaration=NpcDwellersHazard(caster.state.actor_id,'gm:dwellers',tuple(PettyHazardTrigger),NpcDefeatDisposition.KILLED)
        source=replace(source,enemies=(replace(other.definition.generated_components,toughness=80).participant(other.state.actor_id),caster),
            enemy_activation_order=(caster.state.actor_id,other.state.actor_id),
            party=(replace(source.party[0],pc=replace(source.party[0].pc,strength=1)),),
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.LONG,ambushing_side=CombatSide.OPPOSITION,
                undead_creatures=(),npc_dwellers_hazards=(declaration,)),
            facts=replace(source.facts,all_opponents_close=False,no_ambush=False))
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,PcSpellId.NPC_THE_DWELLERS_BELOW)
        self.assertEqual(cast.ongoing_origin.instance.preflight.definition.casting_value,3)
        zone=cast.targets.selected_target_id
        self.assertTrue(scene_zone_features(result.state,zone).difficult_terrain)
        self.assertFalse(dwellers_prevent_standing(result.state,'pc'))
        exposures=tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcPettyHazardExposure)
        proofs=tuple(pc_melee_proof_event(step.proof) for step in exposures)
        self.assertEqual(len(proofs),6)
        self.assertTrue(any(':appearance:' in row.id for row in proofs))
        self.assertTrue(any(':entry:' in row.id for row in proofs))
        self.assertTrue(any(':turn-end:' in row.id for row in proofs))
        self.assertTrue(all(row.task.spell_hazard.rating==6 and row.cast_id==cast.source_id for row in proofs))
        self.assertEqual(len(set(row.id for row in proofs)),len(proofs))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(exposures[0].state,exposures[0].proof)

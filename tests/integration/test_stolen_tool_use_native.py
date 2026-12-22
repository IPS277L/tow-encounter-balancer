"""Actual custody changes admit the holder's own tool and reading permissions."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_prebattle_people_native import people_scene
from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_distract_native import first_step
from tests.integration.test_physical_theft_native import physical
from tests.support.magic_weapon_battles import run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.grimoire_models import GrimoireSource
from towr.domain.medical_preparation_models import MedicalPreparationFacts
from towr.domain.pc_magic_source_models import PcSpellId, PcWizardProfile
from towr.domain.pc_grimoire_models import grimoire_available_spells, grimoire_unfamiliar_grim
from towr.domain.pc_medical_models import available_medical_kit, medical_tool_penalty
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_prebattle_people_models import PcPrebattlePickpocket, PcPrebattlePeopleProof
from towr.domain.pc_thieving_blighter_models import ThievablePhysicalKind
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, TalentAcquisition, TalentAcquisitionPhase, TalentFunding
from towr.domain.tool_inventory_models import ToolItemSource, ToolKind, tool_item_id
from towr.domain.weapon_inventory_models import WeaponItemLocation


def wizard_talent():
    return AcquiredTalent(TalentId.WIZARD,(TalentAcquisition(TalentAcquisitionPhase.ADVANCEMENT,TalentFunding.XP),))


def declare_tool_theft(source, tool):
    owner=source.enemy_activation_order[0]
    item=physical('loot',owner,ThievablePhysicalKind.TOOL,tool_item_id(owner,tool.id))
    scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
        PcPrebattlePickpocket('lift','pc',owner,item.id,'gm:pick-tool'),))
    return replace(source,battlefield=scene),item.physical.unit_id


class StolenToolUseTests(PcPreparedAssertions, TestCase):
    def test_stolen_medical_kit_uses_holders_own_anatomy_lore(self):
        for knows_anatomy in (True,False):
            with self.subTest(knows_anatomy=knows_anatomy):
                source=people_scene('streetwise')
                member=source.party[0]
                member=replace(member,pc=replace(member.pc,reason=3,recall=4,
                    medical=MedicalPreparationFacts(knows_anatomy,True,False,makeshift_modifier=-2)))
                donor=source.enemies[0]
                kit=ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None)
                npc=replace(donor.definition.generated_components,tools=(kit,))
                source=replace(source,party=(member,),enemies=(npc.participant(donor.state.actor_id),),
                    facts=replace(source.facts,daylight_confirmed=True))
                source,identifier=declare_tool_theft(source,kit)
                step=first_step(source,PcPrebattlePeopleProof,rng=Constant(2))
                self.assertTrue(pc_melee_proof_event(step.proof).successful)
                item=available_medical_kit(step.state,'pc')
                self.assertEqual(item.id,identifier)
                self.assertEqual(item.initial_actor_id,donor.state.actor_id)
                self.assertIsNone(available_medical_kit(step.state,donor.state.actor_id))
                self.assertEqual(medical_tool_penalty(step.state,'pc'),0 if knows_anatomy else -2)
                self.assertEqual(replace(step.state),step.state)

    def test_foreign_grimoire_uses_holders_literacy_and_lore(self):
        for literacy in (True,False):
            with self.subTest(literacy=literacy):
                source=people_scene('streetwise')
                member=source.party[0]
                own=ToolItemSource('own-book',ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None)
                wizard=PcWizardProfile('human',1,('elementalism',),(),True,
                    grimoire=GrimoireSource(own.id,(PcSpellId.FIERY_AEGIS,),True,literacy))
                member=replace(member,talents=(wizard_talent(),),wizard=wizard,pc=replace(member.pc,
                    reason=6,willpower=5,tools=(own,)))
                donor=source.enemies[0]
                foreign=ToolItemSource('foreign-book',ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None)
                npc=replace(donor.definition.generated_components,toughness=3,reason=3,willpower=4,tools=(foreign,),
                    talents=(wizard_talent(),),wizard=PcWizardProfile('human',1,('elementalism',),(),True,
                        grimoire=GrimoireSource(foreign.id,(PcSpellId.LIGHTNING_BLAST,),True,True)))
                source=replace(source,party=(member,),enemies=(npc.participant(donor.state.actor_id),),
                    facts=replace(source.facts,daylight_confirmed=True))
                source,identifier=declare_tool_theft(source,foreign)
                step=first_step(source,PcPrebattlePeopleProof,rng=Constant(2))
                self.assertTrue(pc_melee_proof_event(step.proof).successful)
                self.assertEqual(step.state.participant('pc').tool_inventory.item(identifier).source,foreign)
                self.assertEqual(grimoire_available_spells(step.state,donor.state.actor_id,preparable=True),())
                available=grimoire_available_spells(step.state,'pc',preparable=True)
                self.assertEqual(set(available),{PcSpellId.FIERY_AEGIS,PcSpellId.LIGHTNING_BLAST} if literacy else set())
                self.assertEqual(grimoire_unfamiliar_grim(step.state,'pc',PcSpellId.LIGHTNING_BLAST,preparable=True),literacy)
                self.assertEqual(replace(step.state),step.state)
                if literacy:
                    from towr.domain.pc_countercasting_models import PcCastingTestProof
                    from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof
                    result=run_native(self,source,Constant(2))
                    actual=tuple(pc_melee_proof_event(row.proof) for row in result.steps)
                    preparation,=tuple(proof for proof in actual if type(proof) is PcGrimoireEquipmentProof)
                    cast,=tuple(proof for proof in actual if type(proof) is PcCastingTestProof)
                    self.assertEqual(preparation.equipment.item_id,identifier)
                    self.assertIs(cast.intent.spell_id,PcSpellId.LIGHTNING_BLAST)
                    self.assertTrue(any(row.rule_id=='RULE-GRIMOIRE:unfamiliar'
                        for row in cast.request.casting_request.test.quality_modifiers))
                    self.assert_same(source,factory=lambda _:Constant(2))

    def test_npc_uses_stolen_grimoire_and_completes_character_wound(self):
        source=people_scene('streetwise',rounds=2)
        member=source.party[0]
        foreign=ToolItemSource('foreign-book',ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None)
        member=replace(member,talents=(wizard_talent(),),wizard=PcWizardProfile('human',1,('elementalism',),(),True,
            grimoire=GrimoireSource(foreign.id,(PcSpellId.LIGHTNING_BLAST,),True,True)),pc=replace(member.pc,
                reason=3,willpower=5,tools=(foreign,),initiative=1,awareness=1,toughness=3,melee=1))
        donor=source.enemies[0]
        actor=donor.state.actor_id
        own=ToolItemSource('own-book',ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None)
        npc=replace(donor.definition.generated_components,weapon_skill=1,melee=2,strength=1,
            reason=6,willpower=5,initiative=5,dexterity=5,tools=(own,),talents=(wizard_talent(),),
            wizard=PcWizardProfile('human',1,('elementalism',),(),True,
                grimoire=GrimoireSource(own.id,(PcSpellId.FIERY_AEGIS,),True,True)))
        item=physical('loot','pc',ThievablePhysicalKind.TOOL,tool_item_id('pc',foreign.id))
        scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift',actor,'pc',item.id,'gm:pick-tool'),))
        source=replace(source,party=(member,),enemies=(npc.participant(actor),),battlefield=scene,
            facts=replace(source.facts,daylight_confirmed=True))
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        from towr.domain.pc_melee_result_models import PcWoundCompletionProof
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        class AcceptedFollowUp(Exception):pass
        events=[]
        def observe(prior,event,current):
            event=pc_melee_proof_event(event)
            events.append(event)
            if any(type(proof) is PcWoundCompletionProof for proof in events[:-1]):
                # The actual Character Wound queue has advanced after the completion.
                raise AcceptedFollowUp
        with self.assertRaises(AcceptedFollowUp):
            run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(2),on_transition=observe)
        casts=tuple(proof for proof in events if type(proof) is PcCastingTestProof)
        self.assertTrue(casts)
        self.assertTrue(all(cast.actor_id==actor for cast in casts))
        self.assertIs(casts[0].intent.spell_id,PcSpellId.LIGHTNING_BLAST)

    def test_defeated_thief_drops_tool_and_original_holder_recovers_it(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_thieving_blighter_models import PcStolenItemDropProof,PcStolenItemPickupProof
        source=people_scene('streetwise','streetwise',rounds=3)
        member=source.party[0]
        kit=ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None)
        member=replace(member,pc=replace(member.pc,initiative=1,awareness=1,weapon_skill=6,strength=8,melee=5,
            tools=(kit,)),defeat_decisions=tuple(replace(row,disposition=NpcDefeatDisposition.KILLED)
                for row in member.defeat_decisions))
        original=source.enemies[0]
        actor=original.state.actor_id
        thief=replace(original.definition.generated_components,initiative=5,dexterity=5,toughness=1)
        identifier=tool_item_id('pc',kit.id)
        item=physical('loot','pc',ThievablePhysicalKind.TOOL,identifier)
        scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift',actor,'pc',item.id,'gm:pick-tool'),))
        source=replace(source,party=(member,),enemies=(thief.participant(actor),source.enemies[1]),battlefield=scene)
        result=run_native(self,source,Constant(2))
        dropped,=tuple(step for step in result.steps if type(step.proof) is PcStolenItemDropProof)
        picked,=tuple(step for step in result.steps if type(step.proof) is PcStolenItemPickupProof)
        unit=dropped.state.enemy(actor).state.tool_inventory.item(identifier)
        self.assertIs(unit.location,WeaponItemLocation.DROPPED)
        self.assertEqual(unit.dropped_zone_id,dropped.source.battlefield.spatial.placement_for(actor).zone_id)
        self.assertIsNotNone(picked.proof.result)
        self.assertFalse(picked.state.enemy(actor).state.tool_inventory.items)
        recovered=picked.state.participant('pc').tool_inventory.item(identifier)
        self.assertEqual(recovered,replace(unit,location=WeaponItemLocation.CARRIED,dropped_zone_id=None))
        self.assertEqual(replace(picked.state),picked.state)

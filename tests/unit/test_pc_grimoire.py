"""Actual formal-book knowledge, physical holding and pre-roll quality, PG160."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_magic_scenarios import magic_scenario
from tests.unit.test_grimoire_physical import book
from tests.unit.test_familiar_models import familiar_talent
from towr.domain.grimoire_models import GrimoireSource
from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
from towr.domain.familiar_models import FamiliarFacts,FamiliarPresence
from towr.domain.pc_casting_intent_models import prepare_casting_intent
from towr.domain.pc_grimoire_models import (grimoire_available_spells,grimoire_readable,
    expected_grimoire_preparation,build_grimoire_recover,complete_grimoire_recover)
from towr.domain.pc_magic_actor_models import actor_willpower_test
from towr.domain.pc_magic_models import build_pc_casting_request
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import initial_pc_melee_state,prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id
from towr.domain.talent_catalog import FamiliarEffect
from towr.domain.test_models import TestQuality
from towr.domain.turn_models import CombatTurnStartRequest
from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
from towr.rules.turn_resolution import start_combat_turn


def source(*,location=WeaponItemLocation.HELD,own=True,literacy=True,familiar=False,readable=True,reachable=True):
    scene=magic_scenario(reason=3,willpower=5,rounds=1,enemies=1,spells=())
    member=scene.party[0]
    holder='actual:familiar' if location is WeaponItemLocation.FAMILIAR_HELD else None
    tool=book(location=location,holder=holder)
    if location is WeaponItemLocation.HELD:tool=replace(tool,initial_grip=WeaponGrip.RIGHT)
    changes=dict(pc=replace(member.pc,tools=(tool,)),
        wizard=replace(member.wizard,grimoire=GrimoireSource('book',(PcSpellId.LIGHTNING_BLAST,),own,literacy)))
    if familiar:
        changes.update(talents=(*member.talents,familiar_talent(FamiliarEffect.BOOKREST)),
            familiar=FamiliarBattleSource(FamiliarFacts('actual:familiar','gm:familiar',True,
                FamiliarPresence.MANIFESTED,True,False,holding_grimoire_id='book' if holder else None),
                FamiliarLocation(FamiliarLocationKind.BESIDE_OWNER),readable,reachable))
    member=replace(member,**changes)
    return replace(scene,party=(member,))


def started(scene):
    state=(prepare_pc_melee_state(scene) if any(row.familiar is not None for row in scene.party)
        else initial_pc_melee_state(scene))
    from towr.engine.pc_melee_runner import complete_pc_melee_step
    return complete_pc_melee_step(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,'pc1')+':start',state.round_state,'pc1'))).state


class PcGrimoireTests(TestCase):
    def test_bookrest_handoff_occurs_in_real_shared_loop_before_casting(self):
        from copy import deepcopy
        from tests.integration.test_familiar_magic_native import prefix,raw
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof
        rows,rng=prefix(source(familiar=True),(1,1,1),PcCastingTestProof)
        preparations=[row for row in rows if type(raw(row)) is PcGrimoireEquipmentProof]
        self.assertEqual(len(preparations),1)
        self.assertIs(preparations[0].state.participant('pc1').tool_inventory.items[0].location,
            WeaponItemLocation.FAMILIAR_HELD)
        self.assertEqual(rows[-1].source.familiars[0].facts.holding_grimoire_id,'book')
        self.assertTrue(grimoire_readable(rows[-1].source,'pc1'))
        self.assertEqual(PcMeleeStep(deepcopy(rows[-1].source),deepcopy(rows[-1].proof)).state,rows[-1].state)

    def test_profile_and_allied_champion_read_their_real_books_without_extra_empty_hand_or_fate(self):
        from tests.integration.test_c26_npc_magic_native import scene,Ones
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        for champion,ally in ((False,False),(True,True)):
            with self.subTest(champion=champion,ally=ally):
                scenario=scene(champion=champion,ally=ally)
                old=scenario.npc_allies[0] if ally else scenario.enemies[0]
                component=old.definition.generated_components
                component=replace(component,tools=(book(),),wizard=replace(component.wizard,
                    memorised_spells=(),grimoire=GrimoireSource('book',(PcSpellId.LIGHTNING_BLAST,),True,True)))
                snapshot=component.participant(old.state.actor_id,side=old.state.side)
                scenario=replace(scenario,**{'npc_allies' if ally else 'enemies':(snapshot,)})
                result=run_pc_melee_scenario(scenario,Ones())
                casts=completed_casting_proofs(result.state.history)
                self.assertEqual(tuple(row.actor_id for row in casts),(old.state.actor_id,))
                self.assertIsNone(casts[0].fate_decline)
                self.assertFalse(hasattr(result.state.enemy(old.state.actor_id).state,'fate'))
                self.assertEqual(replace(result),result)

    def test_carried_book_is_really_prepared_before_native_casting(self):
        from tests.helpers import SequenceRandom
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        result=run_pc_melee_scenario(source(location=WeaponItemLocation.CARRIED),SequenceRandom((1,)*100))
        history=result.state.history
        preparation=next(index for index,proof in enumerate(history) if type(proof) is PcGrimoireEquipmentProof)
        casting=next(index for index,proof in enumerate(history) if type(proof) is PcCastingTestProof)
        self.assertLess(preparation,casting)
        self.assertIs(result.state.participant('pc1').tool_inventory.items[0].location,WeaponItemLocation.HELD)
        self.assertEqual(replace(result),result)

    def test_only_actual_held_readable_book_grants_formal_spell(self):
        held=started(source())
        self.assertTrue(grimoire_readable(held,'pc1'))
        self.assertEqual(grimoire_available_spells(held,'pc1'),(PcSpellId.LIGHTNING_BLAST,))
        carried=started(source(location=WeaponItemLocation.CARRIED))
        self.assertEqual(grimoire_available_spells(carried,'pc1'),())
        self.assertEqual(grimoire_available_spells(carried,'pc1',preparable=True),(PcSpellId.LIGHTNING_BLAST,))
        self.assertIsNotNone(expected_grimoire_preparation(carried))
        with self.assertRaisesRegex(ValueError,'Casting requires'):
            build_pc_casting_request(carried)
        illiterate=started(source(literacy=False))
        self.assertEqual(grimoire_available_spells(illiterate,'pc1',preparable=True),())

    def test_foreign_reading_is_committed_grim_before_dice_and_own_book_is_not(self):
        for own in (True,False):
            state=started(source(own=own))
            test=actor_willpower_test(state,'pc1','actual:read',casting=True)
            intent,prepared=prepare_casting_intent(state,'pc1','elementalism',test)
            self.assertEqual(any(row.quality is TestQuality.GRIM for row in prepared.quality_modifiers),not own)
            self.assertIs(intent.spell_id,PcSpellId.LIGHTNING_BLAST)

    def test_foreign_grim_survives_actual_casting_window_and_cold_result(self):
        from tests.helpers import SequenceRandom
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        result=run_pc_melee_scenario(source(own=False),SequenceRandom((1,)*100))
        cast=next(proof for proof in result.state.history if type(proof) is PcCastingTestProof)
        self.assertIs(cast.intent.spell_id,PcSpellId.LIGHTNING_BLAST)
        self.assertTrue(any(row.rule_id=='RULE-GRIMOIRE:unfamiliar' and row.quality is TestQuality.GRIM
            for row in cast.request.casting_request.test.quality_modifiers))
        self.assertEqual(replace(result),result)

    def test_bookrest_requires_matching_real_book_and_current_readability(self):
        state=started(source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True))
        self.assertTrue(grimoire_readable(state,'pc1'))
        self.assertEqual(state.participant('pc1').tool_inventory.occupied_hands,())
        hidden_text=started(source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True,readable=False))
        self.assertFalse(grimoire_readable(hidden_text,'pc1'))
        take=expected_grimoire_preparation(hidden_text)
        self.assertIsNotNone(take)
        self.assertIs(take.tools.items[0].location,WeaponItemLocation.HELD)
        out_of_reach=started(source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True,readable=False,reachable=False))
        self.assertEqual(grimoire_available_spells(out_of_reach,'pc1',preparable=True),())
        self.assertIsNone(expected_grimoire_preparation(out_of_reach))

    def test_hand_off_uses_actual_item_and_explicit_reach(self):
        state=started(source(familiar=True))
        give=expected_grimoire_preparation(state)
        self.assertIsNotNone(give)
        self.assertIs(give.tools.items[0].location,WeaponItemLocation.FAMILIAR_HELD)
        self.assertEqual(give.tools.items[0].familiar_holder_id,'actual:familiar')
        from copy import deepcopy
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        handed=complete_pc_melee_step(state,give)
        self.assertEqual(handed.state.familiars[0].facts.holding_grimoire_id,'book')
        self.assertEqual(handed.state.round_state,state.round_state)
        self.assertTrue(grimoire_readable(handed.state,'pc1'))
        self.assertEqual(PcMeleeStep(deepcopy(state),deepcopy(handed.proof)).state,handed.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(handed.state,give)
        blocked=started(source(familiar=True,reachable=False))
        self.assertIsNone(expected_grimoire_preparation(blocked))

    def test_dead_holder_leaves_real_book_for_exactly_one_paid_standard_recover(self):
        from copy import deepcopy
        from tests.helpers import SequenceRandom
        from towr.domain.familiar_lifecycle_models import FamiliarDestructionRequest,FamiliarDestructionResult,FamiliarGmDestruction
        from towr.domain.pc_familiar_lifecycle_models import PcFamiliarDestructionProof
        from towr.domain.pc_melee_result_models import pc_melee_action_declaration
        from towr.domain.turn_models import CombatActionKind,CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.turn_resolution import reserve_combat_action_slot
        from towr.rules.recover_resolution import execute_recover_action
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        state=started(source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True))
        current=state.familiars[0]
        death=FamiliarDestructionResult(FamiliarDestructionRequest('actual:death','pc1',current.access,current.facts,
            gm_event=FamiliarGmDestruction('gm:death','gm:familiar','actual:source')))
        dead=complete_pc_melee_step(state,PcFamiliarDestructionProof(state,death)).state
        self.assertEqual(grimoire_available_spells(dead,'pc1'),())
        self.assertIsNone(expected_grimoire_preparation(dead))
        declaration=pc_melee_action_declaration(dead)
        self.assertIs(declaration.kind,CombatActionKind.RECOVER)
        reserve=reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(dead,'pc1')+':reserve',
            dead.round_state,'pc1',declaration,ActionSlotGrant.STANDARD))
        before=complete_pc_melee_step(dead,reserve).state
        request=build_grimoire_recover(before)
        paid=execute_recover_action(request,SequenceRandom(()))
        proof=complete_grimoire_recover(before,paid)
        picked=complete_pc_melee_step(before,proof)
        self.assertIs(picked.state.participant('pc1').tool_inventory.items[0].location,WeaponItemLocation.HELD)
        self.assertTrue(picked.state.round_state.active_turn.action_slots[0].executed)
        self.assertTrue(grimoire_readable(picked.state,'pc1'))
        self.assertEqual(picked.state.participant('pc1').fate,before.participant('pc1').fate)
        self.assertEqual(PcMeleeStep(deepcopy(before),deepcopy(picked.proof)).state,picked.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(picked.state,proof)

    def test_skulk_drops_book_at_previous_physical_place_without_granting_a_hidden_bookrest(self):
        from tests.integration.test_familiar_lifecycle_native import observe
        from towr.domain.pc_familiar_lifecycle_models import current_familiar_scene
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        scene=source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True)
        member=scene.party[0]
        member=replace(member,talents=(*member.talents[:-1],
            familiar_talent(FamiliarEffect.BOOKREST,FamiliarEffect.SKULKER)))
        state=started(replace(scene,party=(member,)))
        current=state.familiars[0]
        hidden=replace(current_familiar_scene(current),facts=replace(current.facts,
            presence=FamiliarPresence.HIDDEN,nearby_confirmed=False,holding_grimoire_id=None),
            location=None,readable_grimoire_confirmed=False,grimoire_transfer_reachable_confirmed=False)
        after=complete_pc_melee_step(state,observe(state,hidden)).state
        item=after.participant('pc1').tool_inventory.items[0]
        self.assertIs(item.location,WeaponItemLocation.DROPPED)
        self.assertEqual(item.dropped_zone_id,current.location.zone_id)
        self.assertFalse(grimoire_readable(after,'pc1'))
        self.assertEqual(grimoire_available_spells(after,'pc1'),())
        self.assertIsNone(expected_grimoire_preparation(after))


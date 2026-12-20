"""Existing concrete inventory/action owners inside an actual Faith prefix."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_sources import faith_talents
from tests.integration.test_pc_morr_combat import Constant
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,pc_melee_action_id,pc_melee_action_declaration
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts,DeityId
from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_melee_runner import complete_pc_melee_step,_Decisions
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def commit(state,proof):return complete_pc_melee_step(state,proof).state


def neutral_faith(source):
    from towr.domain.pc_melee_models import PcMeleePolicy
    member=source.party[0]
    member=replace(member,talents=(*member.talents,*faith_talents(1,deity=DeityId.TAAL)),
        faith=FaithBattleSource('gm:ordinary-priest',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),policy=PcMeleePolicy.AUTOMATIC_COMBAT)
    spec=source.battlefield or PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG)
    context=FaithSceneContext('gm:ordinary-scene',(
        FaithConsciousnessFact('gm:ordinary-awake',member.actor_id,True),),())
    return replace(source,party=(member,*source.party[1:]),battlefield=replace(spec,faith_context=context),
        facts=replace(source.facts,can_leave_zone=True))


def priest_alongside(source):
    """Faith and Wizard are different real actors, preserving PG acquisition."""
    from tests.integration.test_pc_initial_morr_prayer import allied_source
    from towr.domain.pc_melee_models import PcMeleePolicy
    priest=allied_source().npc_allies[0]
    context=FaithSceneContext('gm:mixed-ordinary',(
        FaithConsciousnessFact('gm:mixed-priest-awake','ally',True),),())
    field=source.battlefield or PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG)
    return replace(source,party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in source.party),
        npc_allies=(priest,),player_side_activation_order=(*source.pc_activation_order,'ally'),
        enemy_target_priority=(*source.enemy_target_priority,'ally'),
        npc_defeat_decisions=allied_source().npc_defeat_decisions,
        battlefield=replace(field,faith_context=context),facts=replace(source.facts,can_leave_zone=True))


def reserve(state):
    actor=state.source.pc_activation_order[0]
    state=commit(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,actor)+':start',state.round_state,actor)))
    return commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
        pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))


def protected_inventory(*,potion=False,shield=False,swap=False,reserve_action=True):
    from tests.integration.test_pc_initial_morr_prayer import allied_source
    from tests.integration.test_pc_morr_combat import finish_turn
    from tests.support.pc_potion_scenarios import enhancement_source
    from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario
    from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
    from towr.domain.pc_melee_models import PcMeleePolicy
    base=allied_source()
    enhancement=enhancement_source() if potion else None
    member=(enhancement.party[0] if potion else make_pc_pistol_scenario().party[0])
    member=replace(member,actor_id='pc',fate=replace(member.fate,actor_id='pc'),
        target_priority=('minion1',),defeat_decisions=base.party[0].defeat_decisions,
        policy=PcMeleePolicy.AUTOMATIC_COMBAT)
    if not potion:member=replace(member,combat_equipment=tuple(replace(item,initially_loaded=False)
        for item in member.combat_equipment))
    if shield:
        from tests.support.pc_shield_scenarios import shield_loadout
        from towr.domain.pc_melee_models import PcWeaponHand
        member=replace(member,shield=shield_loadout(PcWeaponHand.RIGHT))
    if swap:
        from tests.support.pc_weapon_sources import initial_weapon_items
        from towr.domain.pc_melee_models import PcBackupWeaponPolicy,PcMeleeWeapon,PcWeaponHand
        backup=PcBackupWeaponPolicy(PcMeleeWeapon.SWORD,PcWeaponHand.RIGHT)
        member=replace(member,pc=replace(member.pc,weapon_skill=6,melee=6,strength=4,
            ranged=replace(member.pc.ranged,ballistic_skill=1,shooting=1)),backup_weapon_policy=backup,
            combat_equipment=initial_weapon_items(member.pc.weapon,member.initial_weapon_hand,backup,initially_loaded=False))
    if potion:
        ids=enhancement.enemy_activation_order
        member=replace(member,target_priority=ids,defeat_decisions=tuple(
            replace(row,attacker_id='pc') for row in enhancement.party[0].defeat_decisions))
        decisions=tuple(replace(row,target_id=actor) if row.attacker_id=='ally' else replace(row,attacker_id=actor)
            for actor in ids for row in base.npc_defeat_decisions)
        source=replace(base,party=(member,),enemies=enhancement.enemies,enemy_activation_order=ids,
            npc_defeat_decisions=decisions,max_rounds=4)
    else:source=replace(base,party=(member,),max_rounds=3)
    state=prepare_pc_melee_state(source)
    prayer=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'ally','pc'))
    ready=finish_turn(commit(state,prayer))
    if reserve_action:return reserve(ready)
    return commit(ready,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(ready,'pc')+':start',ready.round_state,'pc')))


class FaithOrdinaryNativeTests(TestCase):
    def test_formal_magic_receipts_keep_the_actual_faith_prefix(self):
        from tests.integration.test_earth_spirit_spell import earth_battle, order
        from tests.integration.test_spatial_illusion_spells import column_source, beast_source, ENEMY
        from tests.integration.test_social_illusion_spells import GOLD_DECLARATION, command_for, scenario_for
        from towr.domain.pc_earth_spirit_models import EarthSpiritOrderKind, PcEarthSpiritOrderProof
        from towr.domain.pc_scene_feature_models import scene_zone_features
        from towr.domain.pc_spatial_illusion_models import (
            PcCrystalColumnCrossing, PcShimmeringBeastProof, live_columns, live_shimmering_beasts,
        )
        from towr.domain.pc_social_illusion_models import GOLD, PcSocialIllusionInspectionProof, fools_gold_appearance
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof, faith_combat_proof_id
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.engine.pc_melee_runner import run_pc_melee_scenario

        gold = scenario_for(command_for(GOLD,count=1,initial_range='close',fools_gold=[GOLD_DECLARATION],
            social_illusion_inspections=[dict(spell=GOLD.value,caster_id='pc',observer_id=ENEMY,
                round_number=1,gm_confirmation_id='gm:inspect')]))
        cases = (
            (earth_battle(order(1,EarthSpiritOrderKind.COVER)), PcEarthSpiritOrderProof),
            (replace(column_source(),max_rounds=2), PcCrystalColumnCrossing),
            (beast_source('inspect'), PcShimmeringBeastProof),
            (gold, PcSocialIllusionInspectionProof),
        )
        for source, proof_type in cases:
            with self.subTest(proof=proof_type.__name__):
                # The priest and wizard are actual distinct opponents. Faith
                # cannot be added to the wizard merely to enable journalling.
                npc = source.enemies[0].definition.generated_components
                priest = replace(npc,talents=(*npc.talents,*faith_talents(1,deity=DeityId.TAAL)),
                    talent_facts=replace(npc.talent_facts,origin=TalentOrigin.EMPIRE_HUMAN),
                    faith=FaithBattleSource('gm:formal-priest',True,0),initiative=4,awareness=5)
                context = FaithSceneContext('gm:formal-faith-scene',(
                    FaithConsciousnessFact('gm:formal-awake',ENEMY,True),),())
                source = replace(source,enemies=(priest.participant(ENEMY),),
                    battlefield=replace(source.battlefield,faith_context=context))
                battle = run_pc_melee_scenario(source,Constant(1))
                step, = (row for row in battle.steps if type(pc_melee_proof_event(row.proof)) is proof_type)
                receipt = step.proof
                self.assertIs(type(receipt),PcFaithCombatProof)
                self.assertEqual(receipt.after_step_count,len(step.source.history))
                self.assertEqual(step.state.history[-1],receipt.proof)
                self.assertEqual(faith_combat_proof_id(receipt.proof,step.source),
                    faith_combat_proof_id(step.state.faith_combat_steps[-1].proof,step.source))
                self.assertEqual(step.state.faith_actors,step.source.faith_actors)
                owner, = step.state.faith_actors
                self.assertEqual(owner.actor_id,ENEMY)
                self.assertEqual(owner.observance.source.faith,priest.faith)
                if proof_type is PcEarthSpiritOrderProof:
                    self.assertTrue(scene_zone_features(step.state,receipt.proof.zone_id).cover)
                elif proof_type is PcCrystalColumnCrossing:
                    self.assertTrue(live_columns(step.source))
                    self.assertFalse(live_columns(step.state))
                elif proof_type is PcShimmeringBeastProof:
                    beast, = live_shimmering_beasts(step.state)
                    self.assertIn(ENEMY,beast.recognized_by)
                else:
                    self.assertTrue(receipt.proof.recognized)
                    self.assertEqual(fools_gold_appearance(step.source,'coins',ENEMY),'gold')
                    self.assertEqual(fools_gold_appearance(step.state,'coins',ENEMY),'brass')

    def test_protected_automatic_weapon_swap_preserves_real_items_hands_and_paid_action(self):
        from towr.domain.pc_weapon_inventory import expected_pc_weapon_swap
        from towr.domain.faith_morr_inventory_preparation_models import MorrInventoryPreparation
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponGrip
        before=protected_inventory(swap=True,reserve_action=False)
        proof=expected_pc_weapon_swap(before)
        self.assertIsNotNone(proof)
        after=commit(before,proof)
        self.assertIs(after.participant('pc').weapon_inventory.active.kind,WeaponKind.SWORD)
        self.assertEqual({item.id for item in after.participant('pc').weapon_inventory.items},
            {item.id for item in before.participant('pc').weapon_inventory.items})
        receipt=next(row for row in after.morr_protections[0].entries if type(row) is MorrInventoryPreparation)
        self.assertEqual(receipt.proof,proof)
        self.assertEqual(receipt.used_hands,(WeaponGrip.RIGHT,))
        self.assertEqual(receipt.state,after.participant('pc').injury)
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(replace(after),after)

    def test_protected_shield_release_retains_the_real_incidental_hands_and_inventory(self):
        from towr.domain.pc_shield_models import expected_pc_shield_release,PcShieldLocation
        from towr.domain.faith_morr_inventory_preparation_models import MorrInventoryPreparation
        before=protected_inventory(shield=True,reserve_action=False)
        proof=expected_pc_shield_release(before)
        self.assertIsNotNone(proof)
        after=commit(before,proof)
        self.assertIs(after.participant('pc').shield.location,PcShieldLocation.DROPPED)
        self.assertEqual(after.participant('pc').weapon_inventory.active,
            before.participant('pc').weapon_inventory.active)
        receipt=next(row for row in after.morr_protections[0].entries if type(row) is MorrInventoryPreparation)
        self.assertEqual(receipt.proof,proof)
        self.assertEqual(len(receipt.used_hands),1)
        self.assertEqual(receipt.state,after.participant('pc').injury)
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(replace(after),after)
        with self.assertRaises((ValueError,TypeError)):commit(after,proof)

    def test_existing_hochland_aim_uses_its_actual_awareness_and_faith_bound_owner(self):
        from tests.support.pc_hochland_scenarios import make_pc_hochland_scenario
        from towr.domain.pc_aim_models import PcAimProof,current_pc_aim
        from towr.domain.pc_melee_models import PcMeleePolicy
        source=make_pc_hochland_scenario(backup=False,use_second_action=False)
        source=replace(source,party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in source.party),
            short_range_opening=None,battlefield=PcBattlefieldSpec(RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG),
            facts=replace(source.facts,can_leave_zone=True,all_opponents_close=False))
        state=reserve(prepare_pc_melee_state(neutral_faith(source)))
        proof=resolve_reserved_pc_step(state,Constant(1),_Decisions())
        self.assertIs(type(proof),PcAimProof)
        after=commit(state,proof)
        self.assertGreater(current_pc_aim(after,proof.request.actor_id).bonus.bonus_dice,0)
        self.assertTrue(after.round_state.active_turn.action_slots[0].closed)
        self.assertEqual(replace(after),after)

    def test_existing_ongoing_dispeller_keeps_real_opposition_commit_and_miscast_order(self):
        from tests.integration.test_ongoing_dispelling_native import scene
        from towr.domain.pc_ongoing_spell_models import (PcOngoingDispelTestProof,PcOngoingMaintenanceProof,
            PcOngoingDispelCommitProof,ongoing_armour_sources)
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        state=reserve(prepare_pc_melee_state(priest_alongside(scene())))
        start=resolve_reserved_pc_step(state,Constant(1),_Decisions())
        self.assertIs(type(start),PcOngoingDispelTestProof)
        state=commit(state,start)
        receipts=[]
        for _ in range(12):
            proof=resolve_pc_reaction_step(state,Constant(10),_Decisions())
            if proof is None:break
            receipts.append(proof);state=commit(state,proof)
        else:self.fail('actual ongoing dispelling did not settle')
        self.assertTrue(any(type(proof) is PcOngoingDispelCommitProof for proof in receipts))
        self.assertTrue(any(type(proof) is PcOngoingMaintenanceProof for proof in receipts))
        self.assertIsNone(state.ongoing_dispel_window)
        self.assertIsNone(state.magic_pending)
        self.assertEqual(ongoing_armour_sources(state,'minion1'),())
        self.assertTrue(state.round_state.active_turn.action_slots[0].closed)
        self.assertEqual(replace(state),state)

    def test_paid_healing_potion_heals_the_actual_accepted_wound_under_morr(self):
        from tests.integration.test_pc_deferred_tears import wounded_healer
        from tests.integration.test_pc_morr_combat import start_attack,strike,finish_turn
        from towr.domain.condition_models import Condition
        from towr.domain.potion_models import ConsumableItem,ConsumableKind
        from towr.domain.pc_melee_result_models import PcAttackerStaggerProof,pc_melee_round_participants
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.rules.turn_resolution import advance_combat_round
        from towr.domain.faith_morr_inventory_recover_models import MorrInventoryRecover
        from towr.domain.pc_potion_models import PcPotionRecoverProof
        def supply(source):
            member=replace(source.party[0],combat_equipment=(),
                consumables=(ConsumableItem('actual:healing',ConsumableKind.HEALING,1,None),))
            return replace(source,party=(member,))
        state=wounded_healer(source_transform=supply,wound_values=(7,))
        self.assertTrue(state.participant('pc').injury.conditions.has(Condition.BLINDED))
        state=strike(start_attack(state),attacker_value=10)
        for request in state.pending:state=commit(state,PcAttackerStaggerProof(request))
        state=finish_turn(state)
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
            state.source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
        state=reserve(state)
        proof=resolve_reserved_pc_step(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(proof),PcPotionRecoverProof)
        after=commit(state,proof)
        self.assertTrue(after.participant('pc').injury.wounds[0].healed)
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.BLINDED))
        self.assertEqual(after.participant('pc').potions,())
        healing=next(row for row in after.morr_protections[0].entries if type(row) is MorrInventoryRecover)
        self.assertEqual(healing.wound_sequence,1)
        self.assertEqual(healing.state,after.participant('pc').injury)
        self.assertEqual(replace(after),after)

    def test_protected_pc_reload_keeps_its_real_test_hands_and_morr_body_source(self):
        from towr.domain.faith_morr_ranged_action_models import MorrRangedAction
        from towr.domain.pc_ranged_models import PcRangedReloadProof
        state=protected_inventory()
        proof=resolve_reserved_pc_step(state,Constant(1),_Decisions())
        self.assertIs(type(proof),PcRangedReloadProof)
        after=commit(state,proof)
        entries=tuple(row for row in after.morr_protections[0].entries if type(row) is MorrRangedAction)
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0].proof,proof)
        self.assertEqual(entries[0].state,after.participant('pc').injury)
        self.assertEqual(len(entries[0].used_hands),2)
        self.assertTrue(after.morr_protections[0].current_contact.active)
        self.assertEqual(replace(after),after)

    def test_protected_pc_consumes_the_actual_potion_without_a_fake_healing_cause(self):
        from towr.domain.faith_morr_inventory_recover_models import MorrInventoryRecover
        from towr.domain.pc_potion_models import PcPotionRecoverProof
        state=protected_inventory(potion=True)
        proof=resolve_reserved_pc_step(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(proof),PcPotionRecoverProof)
        after=commit(state,proof)
        entries=tuple(row for row in after.morr_protections[0].entries if type(row) is MorrInventoryRecover)
        self.assertEqual(len(entries),1)
        self.assertIsNone(entries[0].wound_sequence)
        self.assertFalse(entries[0].heals_profile_wound)
        self.assertEqual(entries[0].state,after.participant('pc').injury)
        self.assertEqual(after.participant('pc').potions[0].quantity,1)
        self.assertTrue(after.morr_protections[0].current_contact.active)
        self.assertEqual(replace(after),after)

    def test_existing_unloaded_pistol_executes_its_paid_reload_without_a_public_gate_fallback(self):
        from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario
        from towr.domain.pc_ranged_models import PcRangedReloadProof
        source=make_pc_pistol_scenario()
        member=source.party[0]
        source=neutral_faith(replace(source,party=(replace(member,combat_equipment=tuple(
            replace(item,initially_loaded=False) for item in member.combat_equipment)),)))
        state=reserve(prepare_pc_melee_state(source))
        proof=resolve_reserved_pc_step(state,Constant(1),_Decisions())
        self.assertIs(type(proof),PcRangedReloadProof)
        after=commit(state,proof)
        self.assertTrue(after.participant(source.pc_activation_order[0]).ranged.loaded)
        self.assertTrue(after.round_state.active_turn.action_slots[0].closed)
        self.assertEqual(replace(after),after)

    def test_actual_enhancement_potion_is_consumed_by_the_existing_paid_recover(self):
        from tests.support.pc_potion_scenarios import enhancement_source
        from towr.domain.pc_potion_models import PcPotionRecoverProof
        source=neutral_faith(enhancement_source())
        state=reserve(prepare_pc_melee_state(source))
        proof=resolve_reserved_pc_step(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(proof),PcPotionRecoverProof)
        after=commit(state,proof)
        actor=source.pc_activation_order[0]
        self.assertEqual(after.participant(actor).potions[0].quantity,state.participant(actor).potions[0].quantity-1)
        self.assertEqual(after.participant(actor).enhancements,('weapon_skill',))
        self.assertEqual(replace(after),after)

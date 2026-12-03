"""First paid Morr kernel from actual native sources, without full admission."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.faith_terminal_facts import terminal_facts
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_morr_death_models import MorrCharacterWound,MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact
from towr.domain.injury_models import CharacterWoundRequest
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_models import PcMeleePolicy,PcMeleeWeapon
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,initial_pc_melee_state
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts,DeityId
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleCompletionRequest
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle,complete_character_wound_lifecycle
from towr.domain.infection_models import DailyWoundState


def source(*,held=False,conscious=True,scene=True,rank=2,deity=DeityId.MORR):
    result=make_pc_melee_scenario(max_rounds=1)
    pc=result.party[0]
    equipment=None if held else (PcWeaponItem('staff:carried',pc.pc.weapon,PcItemLocation.CARRIED,None),)
    pc=replace(pc,talents=faith_talents(rank,deity=deity),faith=FaithBattleSource('gm:priest',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
        policy=PcMeleePolicy.AUTOMATIC_COMBAT,combat_equipment=equipment,
        pc=pc.pc if held else replace(pc.pc,weapon=PcMeleeWeapon.UNARMED,brawn=4),
        initial_weapon_hand=pc.initial_weapon_hand if held else None)
    context=FaithSceneContext('gm:initial',(FaithConsciousnessFact('gm:awake','pc',conscious),),terminal_facts('pc'))
    return replace(result,party=(pc,),enemies=(npc().participant('minion1'),),facts=replace(result.facts,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            faith_context=context) if scene else None)


def allied_source(*,champion=False):
    creature=npc()
    carried=tuple(replace(item,initial_location=PcItemLocation.CARRIED,initial_grip=None) for item in creature.weapons)
    priest=replace(creature,weapons=carried,brawn=4,talents=faith_talents(2,deity=DeityId.MORR),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),faith=FaithBattleSource('gm:ally',True,0),
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION,endurance=4)
    base=source();ordinary=replace(base.party[0],talents=(),talent_facts=None,faith=None)
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),)
    if not champion:decisions=(*decisions,MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True))
    context=FaithSceneContext('gm:ally-scene',(FaithConsciousnessFact('gm:ally-awake','ally',True),),terminal_facts('pc'))
    description=replace(base,party=(ordinary,),npc_allies=(priest.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
        enemy_target_priority=('ally','pc'),player_side_activation_order=('ally','pc'),
        npc_defeat_decisions=decisions,battlefield=replace(base.battlefield,faith_context=context))
    return description


class InitialMorrPrayerTests(TestCase):
    def test_actual_unconsciousness_breaks_self_contact_even_if_both_hands_survive(self):
        from tests.unit.test_faith_morr_death import fixed_wound
        from towr.domain.injury_models import WoundEntryId
        description=source();context=description.battlefield.faith_context
        outcomes=tuple(replace(fact,conscious=False,usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),
            voluntary_actions_allowed=False,voluntary_movement_allowed=False)
            if fact.entry_id is WoundEntryId.PIERCED_HEART else fact for fact in context.terminal_wounds)
        description=replace(description,battlefield=replace(description.battlefield,
            faith_context=replace(context,terminal_wounds=outcomes)))
        state=prepare_pc_melee_state(description)
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'pc','pc'))
        receipt=MorrFixedCharacterWound(fixed_wound(26,paid.protection.state,target_id='pc',
            daily_wounds=DailyWoundState(description.day_id,'pc')))
        ended=append_morr_mortality(paid.protection,receipt)
        self.assertTrue(ended.dead)
        self.assertEqual(ended.current_contact.latest.usable_hands,(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertFalse(ended.current_contact.latest.caster_conscious)
        self.assertFalse(ended.current_contact.active)

    def test_real_native_source_pays_one_action_and_binds_current_hands_gm_and_target(self):
        state=prepare_pc_melee_state(source())
        result=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'pc','minion1'))
        self.assertTrue(result.prayer.slot.executed)
        self.assertEqual(len(result.prayer.round_state.active_turn.action_slots),1)
        self.assertEqual(result.reservation.slot.index,1)
        self.assertEqual(result.protection.initial_state,state.enemy('minion1').state.injury)
        self.assertEqual(result.prayer.source_request.morr_contact.inventory,state.participant('pc').weapon_inventory)
        self.assertEqual(result.prayer.observance,state.faith_actors[0].observance)
        self.assertEqual(result.actor_injury,state.participant('pc').injury)
        self.assertEqual(result.protection.current_contact.latest.consciousness_source_id,'gm:awake')
        self.assertTrue(result.protection.current_contact.active)
        self.assertEqual(state.history,())
        self.assertIsNone(state.round_state.active_turn)
        self.assertEqual(state.participant('pc').fate,result.source_request.source.participant('pc').fate)
        with self.assertRaisesRegex(ValueError,'Morr weapon Favour requires actual creature nature'):
            initial_pc_melee_state(state.source)

    def test_no_free_hand_release_no_faked_awareness_and_no_unowned_prayer(self):
        for description in (source(held=True),source(conscious=False),source(rank=1),source(deity=DeityId.SIGMAR)):
            with self.subTest(description=description.party[0].faith),self.assertRaises((TypeError,ValueError)):
                state=prepare_pc_melee_state(description)
                execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'pc','minion1'))
        state=prepare_pc_melee_state(source())
        no_fact=replace(state.source,battlefield=replace(state.source.battlefield,
            faith_context=FaithSceneContext('gm:missing',(),())))
        with self.assertRaisesRegex(ValueError,'explicit current GM consciousness'):
            build_initial_pc_morr_prayer(prepare_pc_melee_state(no_fact),'pc','minion1')

    def test_legacy_close_claim_cannot_replace_the_actual_battlefield(self):
        with self.assertRaisesRegex(ValueError,'actual battlefield'):
            build_initial_pc_morr_prayer(prepare_pc_melee_state(source(scene=False)),'pc','minion1')

    def test_target_identity_result_and_action_source_cannot_be_forged(self):
        state=prepare_pc_melee_state(source())
        request=build_initial_pc_morr_prayer(state,'pc','minion1')
        with self.assertRaisesRegex(ValueError,'native action identity'):replace(request,id='alias')
        with self.assertRaises(ValueError):replace(request,target_id='absent')
        result=execute_initial_pc_morr_prayer(request)
        with self.assertRaises(ValueError):replace(result,actor_injury=replace(result.actor_injury,dead=True))
        with self.assertRaises(ValueError):replace(result,prayer=replace(result.prayer,
            round_state=result.reservation.state))
        forged=deepcopy(result)
        object.__setattr__(forged.reservation.slot,'execution',result.prayer.slot.execution)
        with self.assertRaises(ValueError):replace(forged)
        forged=deepcopy(result)
        object.__setattr__(forged.protection.current_contact.latest,'caster_conscious',1)
        with self.assertRaises(TypeError):replace(forged)

    def test_self_protection_cannot_keep_using_a_hand_lost_in_its_actual_terminal_wound(self):
        state=prepare_pc_melee_state(source())
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'pc','pc'))
        # A deterministic named entry is a real table lifecycle, without
        # invented random d10 values to reach a fatal total from a fresh body.
        from towr.domain.injury_models import FixedWoundSelection,WoundEntryId
        request=CharacterWoundRequest('actual:self:wound',paid.protection.state,
            fixed_entry=FixedWoundSelection(WoundEntryId.APPALLING_STRIKE,24,'RULE-TEST:fixed-incoming'))
        rolled=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest('actual:self:roll','pc',request),SequenceRandom(()))
        completed=complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest(
            'actual:self:complete',rolled,rolled.wound_result.state,DailyWoundState(state.source.day_id,'pc'),
            daily_registration_id='actual:self:registration'))
        ended=append_morr_mortality(paid.protection,MorrCharacterWound(completed))
        self.assertTrue(ended.dead)
        self.assertFalse(ended.current_contact.active)
        self.assertTrue(ended.current_contact.physically_broken)
        self.assertEqual(ended.terminal_wounds[0].facts,terminal_facts('pc')[0])

    def test_profile_and_champion_allied_priests_pay_their_own_actual_first_turn_without_fate(self):
        for champion in (False,True):
            description=allied_source(champion=champion)
            state=prepare_pc_melee_state(description)
            with self.subTest(champion=champion):
                paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'ally','pc'))
                self.assertEqual(paid.prayer.slot.execution.actor_id,'ally')
                self.assertTrue(paid.protection.current_contact.active)
                self.assertFalse(hasattr(paid.actor_injury,'fate'))
                self.assertEqual(paid.protection.terminal_wound_facts,terminal_facts('pc'))
                with self.assertRaisesRegex(ValueError,'next actor and side priority'):
                    build_initial_pc_morr_prayer(state,'pc','ally')

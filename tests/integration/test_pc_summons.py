"""A paid invocation inserts a real body, never a free turn or roster rewrite."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_actor_models import pc_active_actor_ids,pc_opponent_ids
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_summon_models import prepare_pc_summon
from towr.domain.pc_summon_registry_models import pc_summon_turn_eligible
from towr.domain.turn_models import CombatSide


def priest_scene(*,toughness=10):
    from tests.unit.test_talent_actor_source import npc
    from tests.unit.test_faith_sources import faith_talents
    from towr.domain.talent_models import DeityId
    from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
    from towr.domain.minion_defeat_models import NpcDefeatDisposition
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    base=description(PrayerId.HOWL_OF_THE_WOLF)
    member=base.party[0]
    priest=replace(npc(),toughness=toughness,reason=4,willpower=6,
        talents=faith_talents(2,deity=DeityId.ULRIC),faith=member.faith,talent_facts=member.talent_facts)
    context=replace(base.battlefield.faith_context,
        consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:enemy-priest-awake','minion1',True)),
        creatures=(FaithCreatureFact('pc',False),FaithCreatureFact('minion1',False)),
        summon_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
    return replace(base,enemies=(priest.participant('minion1'),),max_rounds=3,
        facts=replace(base.facts,all_opponents_close=False),
        battlefield=replace(base.battlefield,initial_range=RangedWeaponRange.SHORT,faith_context=context))


def first_wolf_turn(scene=None):
    from tests.integration.test_pc_morr_combat import commit,finish_turn
    from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_round_participants
    from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatTurnStartRequest
    from towr.rules.turn_resolution import advance_combat_round,start_combat_turn
    state=prepare_pc_melee_state(priest_scene() if scene is None else scene)
    state=finish_turn(PcMeleeStep(state,invocation(state)).state)
    state=finish_turn(PcMeleeStep(state,invocation(state,'minion1')).state)
    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(state.source.id+':r1:advance',
        state.round_state,pc_melee_round_participants(state))))
    state=finish_turn(PcMeleeStep(state,invocation(state)).state)
    wolf=state.summons[0].source.actor_id
    return commit(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,wolf)+':start',state.round_state,wolf)))


def invocation(before,actor='pc'):
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.HOWL_OF_THE_WOLF,(actor,)))
    return PcPrayerEffectProof(action,prepare_pc_summon(before,action))


class PcSummonNativeTests(TestCase):
    def test_incoming_real_wound_drains_wolf_and_its_own_recover_preserves_wound(self):
        from tests.integration.test_pc_morr_combat import commit,finish_turn,Constant
        from tests.helpers import SequenceRandom
        from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_action_declaration,pc_melee_round_participants
        from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant,CombatRoundAdvanceRequest,CombatTurnStartRequest
        from towr.rules.turn_resolution import reserve_combat_action_slot,advance_combat_round,start_combat_turn
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_faith_combat_models import faith_combat_proof_types
        from towr.domain.condition_models import Condition
        scene=priest_scene()
        enemy=replace(scene.enemies[0].definition.generated_components,strength=6).participant('minion1')
        state=first_wolf_turn(replace(scene,enemies=(enemy,)))
        wolf=state.round_state.active_turn.actor_id
        def action(current,rng):
            actor=current.round_state.active_turn.actor_id
            current=commit(current,reserve_combat_action_slot(CombatActionSlotRequest(
                pc_melee_action_id(current,actor)+':reserve',current.round_state,actor,
                pc_melee_action_declaration(current),ActionSlotGrant.STANDARD)))
            for _ in range(12):
                proof=resolve_pc_reaction_step(current,rng,_Decisions())
                if proof is None:proof=resolve_pending_pc_step(current,rng,_Decisions())
                if proof is None:
                    if current.round_state.active_turn.action_slots[-1].closed:return current
                    proof=resolve_reserved_pc_step(current,rng,_Decisions())
                current=(commit(current,proof) if type(proof) in faith_combat_proof_types()
                    else PcMeleeStep(current,proof).state)
            self.fail('actual reserved action did not finish')
        state=finish_turn(action(state,Constant(10)))
        state=commit(state,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(state,'minion1')+':start',state.round_state,'minion1')))
        state=action(state,SequenceRandom((1,1,1,10,10,10,10)))
        self.assertEqual(state.enemy(wolf).state.injury.wounds,1)
        self.assertTrue(state.enemy(wolf).state.injury.conditions.has(Condition.DRAINED))
        state=finish_turn(state)
        other=state.summons[1].source.actor_id
        state=commit(state,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(state,other)+':start',state.round_state,other)))
        state=finish_turn(action(state,Constant(10)))
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(scene.id+':r2:advance',
            state.round_state,pc_melee_round_participants(state))))
        state=finish_turn(PcMeleeStep(state,invocation(state)).state)
        state=commit(state,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(state,wolf)+':start',state.round_state,wolf)))
        state=action(state,Constant(1))
        injury=state.enemy(wolf).state.injury
        self.assertEqual(injury.wounds,1)
        self.assertTrue(injury.conditions.has(Condition.DRAINED))
        self.assertFalse(injury.conditions.has(Condition.STAGGERED))

    def test_actual_enemy_defeat_expires_paid_summon_once_without_a_free_turn(self):
        from tests.integration.test_pc_initial_morr_prayer import source
        from tests.integration.test_pc_morr_combat import commit,finish_turn,Constant
        from towr.domain.talent_models import DeityId
        from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant,CombatRoundAdvanceRequest,CombatTurnStartRequest
        from towr.rules.turn_resolution import reserve_combat_action_slot,advance_combat_round,start_combat_turn
        from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_action_declaration,pc_melee_round_participants
        from towr.domain.pc_faith_combat_models import faith_combat_proof_types
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_faith_battle_end_models import expected_pc_faith_battle_end
        from towr.domain.pc_summon_models import expected_pc_summon_battle_end
        from towr.domain.pc_melee_result_models import validate_pc_melee_terminal,PcMeleeOutcome
        scene=replace(source(held=True,deity=DeityId.ULRIC),max_rounds=2)
        state=prepare_pc_melee_state(scene)
        state=finish_turn(PcMeleeStep(state,invocation(state)).state)
        wolf=state.summons[0].source.actor_id
        def reserve_and_strike(current,rng):
            actor=current.round_state.active_turn.actor_id
            current=commit(current,reserve_combat_action_slot(CombatActionSlotRequest(
                pc_melee_action_id(current,actor)+':reserve',current.round_state,actor,
                pc_melee_action_declaration(current),ActionSlotGrant.STANDARD)))
            current=commit(current,resolve_reserved_pc_step(current,rng,_Decisions()))
            for _ in range(10):
                reaction=resolve_pc_reaction_step(current,rng,_Decisions())
                if reaction is None:reaction=resolve_pending_pc_step(current,rng,_Decisions())
                if reaction is None:return current
                current=(commit(current,reaction) if type(reaction) in faith_combat_proof_types()
                    else PcMeleeStep(current,reaction).state)
            self.fail('actual attack consequences did not terminate')
        state=commit(state,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(state,'minion1')+':start',state.round_state,'minion1')))
        state=finish_turn(reserve_and_strike(state,Constant(10)))
        self.assertIsNone(expected_pc_summon_battle_end(state))
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(scene.id+':r1:advance',
            state.round_state,pc_melee_round_participants(state))))
        state=commit(state,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(state,'pc')+':start',state.round_state,'pc')))
        state=reserve_and_strike(state,Constant(1))
        self.assertFalse(state.live_enemies)
        prayer_end=expected_pc_faith_battle_end(state)
        self.assertIsNotNone(prayer_end)
        state=PcMeleeStep(state,prayer_end).state
        ending=expected_pc_summon_battle_end(state)
        self.assertIsNotNone(ending)
        with self.assertRaises(ValueError):
            validate_pc_melee_terminal(state,PcMeleeOutcome.OBJECTIVE_ACHIEVED,None)
        state=PcMeleeStep(state,ending).state
        self.assertTrue(state.summons[0].vanished)
        self.assertNotIn(wolf,tuple(row.entity_id for row in state.battlefield.spatial.placements))
        self.assertIsNone(expected_pc_summon_battle_end(state))
        validate_pc_melee_terminal(state,PcMeleeOutcome.OBJECTIVE_ACHIEVED,None)
        stopped=resolve_pc_reaction_step(state,Constant(1),_Decisions())
        self.assertIs(stopped.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        with self.assertRaisesRegex(ValueError,'battle already ended'):
            finish_turn(state)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,ending)

    def test_real_next_round_charge_jaws_then_granted_same_target_claws(self):
        from tests.integration.test_pc_morr_combat import commit,Constant
        from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_action_declaration
        from towr.domain.pc_npc_extra_attack_models import build_pc_npc_extra_attack_slot
        from towr.domain.condition_models import Condition
        from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant,ManoeuvreKind
        from towr.rules.turn_resolution import reserve_combat_action_slot
        from towr.engine.pc_action_execution import _resolve_manoeuvre_step,resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        state=first_wolf_turn()
        actor=state.round_state.active_turn.actor_id
        self.assertEqual(len(state.summons),3)
        self.assertTrue(pc_summon_turn_eligible(state,actor))
        self.assertFalse(pc_summon_turn_eligible(state,state.summons[2].source.actor_id))
        state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
            pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
        self.assertIs(state.round_state.active_turn.action_slots[0].declaration.manoeuvre,ManoeuvreKind.CHARGE)
        movement=_resolve_manoeuvre_step(state,Constant(1),_Decisions())
        state=commit(state,movement)
        first=resolve_reserved_pc_step(state,Constant(1),_Decisions())
        self.assertEqual(first.request.kernel_request.attack.impact_spec.damage.base,5)
        self.assertFalse(first.request.kernel_request.can_target_leave_zone)
        state=commit(state,first)
        extra=build_pc_npc_extra_attack_slot(state)
        self.assertIsNotNone(extra)
        self.assertEqual(extra.pin_and_tear.target_id,first.request.target_id)
        state=commit(state,reserve_combat_action_slot(extra))
        from tests.helpers import SequenceRandom
        second=resolve_reserved_pc_step(state,SequenceRandom((1,1,1,10,10,10,10)),_Decisions())
        self.assertEqual(second.request.target_id,first.request.target_id)
        self.assertIsNone(second.request.charge_movement)
        self.assertEqual(second.request.kernel_request.attack.impact_spec.damage.base,6)
        state=commit(state,second)
        from towr.domain.pc_portal_give_ground_models import build_pc_portal_give_ground,execute_pc_portal_give_ground
        retreat=build_pc_portal_give_ground(state)
        self.assertIsNotNone(retreat)
        state=PcMeleeStep(state,execute_pc_portal_give_ground(retreat,Constant(1),_Decisions())).state
        self.assertTrue(state.enemy(first.request.target_id).state.injury.conditions.has(Condition.BROKEN))
        self.assertIsNone(build_pc_npc_extra_attack_slot(state))

    def test_paid_howl_introduces_actual_body_position_and_targets_without_a_current_turn(self):
        before=prepare_pc_melee_state(description(PrayerId.HOWL_OF_THE_WOLF))
        proof=invocation(before)
        after=PcMeleeStep(before,proof).state
        wolf,=after.summons
        actor=wolf.source.actor_id
        self.assertEqual(after.source,before.source)
        self.assertEqual(after.enemies,before.enemies)
        self.assertEqual(after.round_state.participants,before.round_state.participants)
        self.assertEqual(after.round_state.active_turn.action_slots,(proof.action.prayer.slot,))
        self.assertNotIn(actor,{row.entity_id for row in after.round_state.participants})
        self.assertFalse(pc_summon_turn_eligible(after,actor))
        self.assertIn(actor,pc_active_actor_ids(after,CombatSide.PLAYERS_AND_ALLIES))
        self.assertIn(actor,pc_opponent_ids(after,'minion1'))
        self.assertIs(after.enemy(actor),wolf.snapshot)
        self.assertEqual(wolf.placement,after.battlefield.spatial.placement_for(actor))
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(wolf.snapshot.state.injury.wounds,0)
        from towr.domain.pc_summon_models import expected_pc_summon_battle_end,PcSummonBattleEndProof
        from towr.domain.faith_summon_models import SummonedNpcBattleEnd
        self.assertEqual(after.source.max_rounds,1)
        self.assertIsNone(expected_pc_summon_battle_end(after))
        with self.assertRaises(ValueError):
            PcSummonBattleEndProof(after,SummonedNpcBattleEnd(after.source.id,
                after.source.id+':summons:battle-end',after.round_state))
        with self.assertRaises((TypeError,ValueError)):
            PcMeleeStep(after,proof)
        malformed=deepcopy(after)
        object.__setattr__(malformed,'summons',())
        with self.assertRaises((TypeError,ValueError)):
            replace(malformed)

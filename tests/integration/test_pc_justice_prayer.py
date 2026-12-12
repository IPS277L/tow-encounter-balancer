"""Justice defeats a living creature through the actual blessed sword Wound."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from tests.integration.test_pc_morr_combat import commit,start_attack,strike
from tests.integration.test_pc_world_prayers import next_pc_round
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_weapon_prayer_models import (
    FaithWeaponPrayerSource,SwordJusticeOutcome,
)
from towr.domain.faith_world_context_models import FaithWorldContext,SwordJusticeJudgementFact
from towr.domain.pc_justice_models import (
    expected_pc_justice_defeat,pc_justice_defeated_actor_ids,pc_justice_conditions,
    pc_justice_morr_receipt,validate_pc_justice_defeat,
)
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcWoundCompletionProof,build_pc_wound_completion,prepare_pc_melee_state,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def ready(outcome=SwordJusticeOutcome.DEFENCELESS,*,judged=True,role='pc',profile=False,
        keep_enemy=False,initial_ward=False):
    source=description(PrayerId.SWORD_OF_JUSTICE)
    creature=replace(source.enemies[0].definition.generated_components,
        toughness=2,agility=5,endurance=2,injury_policy=TargetInjuryPolicy.CHAMPION)
    source=replace(source,max_rounds=3,enemies=(creature.participant('minion1'),))
    if profile:
        from tests.support.pc_melee_fixtures import make_pc_melee_scenario
        from towr.domain.injury_models import ProfileInjuryState
        original=make_pc_melee_scenario().enemies[0]
        definition=replace(original.definition,id='authored:justice-brute',
            injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3)
        source=replace(source,enemies=(replace(original,definition=definition,
            state=replace(original.state,definition_id=definition.id,injury=ProfileInjuryState(0,3))),))
    if keep_enemy:
        member=source.party[0]
        ids=('minion1','minion2')
        source=replace(source,enemies=(*source.enemies,creature.participant('minion2')),
            enemy_activation_order=ids,party=(replace(member,target_priority=ids,
                defeat_decisions=tuple(replace(member.defeat_decisions[0],target_id=actor) for actor in ids)),))
    actor,target='pc','minion1'
    if role!='pc':
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.generated_npc_models import GeneratedWeapon
        from tests.support.generated_weapon_sources import initial_generated_weapons
        from towr.domain.talent_models import DeityId,TalentOwnerFacts
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.turn_models import CombatSide
        actor='ally' if role=='ally' else 'minion1'
        target='minion1' if role=='ally' else 'pc'
        priest=replace(creature,weapons=initial_generated_weapons(GeneratedWeapon.SWORD),
            talents=faith_talents(2,deity=DeityId.VERENA),
            faith=FaithBattleSource('gm:priest',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),reason=4,willpower=5)
        member=replace(source.party[0],talents=(),faith=None,talent_facts=None)
        source=replace(source,party=(member,))
        if role=='enemy':source=replace(source,enemies=(priest.participant(actor),))
        else:
            source=replace(source,npc_allies=(priest.participant(actor,side=CombatSide.PLAYERS_AND_ALLIES),),
                player_side_activation_order=('ally','pc'),enemy_target_priority=('pc','ally'),
                npc_defeat_decisions=())
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(
            source.battlefield.faith_context,consciousness=(FaithConsciousnessFact('gm:awake',actor,True),))))
    context=source.battlefield.faith_context
    world=FaithWorldContext(context.gm_confirmation_id,('pc','minion1',*(('minion2',) if keep_enemy else ()),
        *(('ally',) if role=='ally' else ())),justice_judgements=(
        SwordJusticeJudgementFact('gm:criminal',target,outcome),) if judged else ())
    source=replace(source,battlefield=replace(source.battlefield,
        faith_context=replace(context,world=world)))
    if initial_ward:
        from tests.integration.test_ongoing_dispelling_native import ward
        from tests.support.talent_sources import paid_talent
        from towr.domain.pc_magic_source_models import PcWizardProfile
        from towr.domain.talent_catalog import TalentId
        mage=replace(creature,talents=(paid_talent(TalentId.WIZARD),),reason=3,willpower=4,
            wizard=PcWizardProfile('human',1,('battle_magic',),(),False))
        source=replace(source,enemies=(mage.participant('minion1'),))
        source=replace(source,ongoing_spells=(ward(source,accessible=()),))
    before=prepare_pc_melee_state(source)
    from tests.integration.test_pc_world_prayers import miss_turn
    from towr.domain.pc_actor_models import pc_actor_inventory
    if role=='enemy':before=miss_turn(before)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.SWORD_OF_JUSTICE,
        (pc_actor_inventory(before,actor).active_item_id,)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    active=PcMeleeStep(before,PcPrayerEffectProof(action,FaithWeaponPrayerSource(paid,paid.activation.weapon_use))).state
    if role=='pc' and not keep_enemy:return start_attack(next_pc_round(active))
    from tests.integration.test_pc_morr_combat import finish_turn
    from towr.domain.pc_melee_result_models import pc_melee_next_actor,pc_melee_round_participants
    from towr.domain.turn_models import CombatRoundAdvanceRequest
    from towr.rules.turn_resolution import advance_combat_round
    ended=finish_turn(active)
    while True:
        try:pc_melee_next_actor(ended)
        except StopIteration:break
        ended=miss_turn(ended)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(ended.source.id+':r1:advance',
        ended.round_state,pc_melee_round_participants(ended))))
    while pc_melee_next_actor(advanced)!=actor:advanced=miss_turn(advanced)
    return start_attack(advanced)


def wounded(before):
    pending=strike(before,(1,))
    if pending.pending_wound is None:
        from towr.domain.pc_melee_result_models import PcProfileWoundProof
        if pending.pending:pending=commit(pending,PcProfileWoundProof(pending.pending[0],None))
        return pending
    completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
    decline=None
    if pending.pending_actor_id in pending.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import PcFateDecline
        actor=pending.pending_actor_id
        decline=PcFateDecline(actor,pending.pending_wound.request_id,'wound',pending.source.participant(actor).fate_policy)
    return commit(pending,PcWoundCompletionProof(completion,decline))


class PcJusticePrayerTests(TestCase):
    def test_defeating_a_living_foe_expires_its_battle_duration_spell(self):
        from towr.domain.pc_actor_models import pc_active_actor_ids
        from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, ongoing_armour_sources
        from towr.engine.pc_melee_runner import _Decisions
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from tests.integration.test_pc_morr_combat import Constant
        before=wounded(ready(SwordJusticeOutcome.DEFEATED,initial_ward=True))
        after=PcMeleeStep(before,expected_pc_justice_defeat(before)).state
        self.assertIn('minion1',pc_active_actor_ids(after))
        self.assertFalse(after.live_enemies)
        self.assertTrue(ongoing_armour_sources(after,'minion1'))
        expiry=resolve_pc_reaction_step(after,Constant(10),_Decisions())
        self.assertIs(type(expiry),PcOngoingBattleEndProof)
        expired=commit(after,expiry)
        self.assertFalse(ongoing_armour_sources(expired,'minion1'))
        self.assertFalse(expired.enemy('minion1').state.injury.dead)

    def test_defenceless_and_otherwise_defeated_preserve_actual_health_and_consciousness(self):
        from towr.domain.pc_actor_models import pc_active_actor_ids,pc_combatant_actor_ids,pc_opponent_ids
        for outcome in SwordJusticeOutcome:
            with self.subTest(outcome=outcome):
                before=wounded(ready(outcome))
                effect=expected_pc_justice_defeat(before)
                self.assertIsNotNone(effect)
                injury=before.enemy('minion1').state.injury
                self.assertFalse(injury.dead)
                after=PcMeleeStep(before,effect).state
                actual=after.enemy('minion1').state.injury
                self.assertEqual(actual.wounds,injury.wounds)
                self.assertFalse(actual.dead)
                self.assertEqual(after.faith_actors,before.faith_actors)
                self.assertEqual(after.round_state,before.round_state)
                self.assertEqual(pc_justice_defeated_actor_ids(after),('minion1',))
                self.assertIn('minion1',pc_active_actor_ids(after))
                self.assertNotIn('minion1',pc_combatant_actor_ids(after))
                self.assertNotIn('minion1',pc_opponent_ids(after,'pc'))
                self.assertEqual(actual.conditions.has(Condition.DEFENCELESS),
                    outcome is SwordJusticeOutcome.DEFENCELESS)
                self.assertEqual(pc_justice_conditions(after,'minion1'),
                    frozenset((Condition.DEFENCELESS,)) if outcome is SwordJusticeOutcome.DEFENCELESS else frozenset())
                self.assertIsNone(expected_pc_justice_defeat(after))
                with self.assertRaises((ValueError,TypeError)):PcMeleeStep(after,effect)

    def test_missing_judgement_cannot_invent_a_criminal_from_actual_wound(self):
        before=wounded(ready(judged=False))
        self.assertIsNone(expected_pc_justice_defeat(before))

    def assert_profile_priest(self,role):
        before=wounded(ready(SwordJusticeOutcome.DEFEATED,role=role))
        proof=expected_pc_justice_defeat(before)
        self.assertIsNotNone(proof)
        after=PcMeleeStep(before,proof).state
        target=proof.target_id
        from towr.domain.pc_actor_models import pc_actor_injury
        self.assertEqual(pc_actor_injury(after,target),pc_actor_injury(before,target))
        self.assertFalse(pc_actor_injury(after,target).dead)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        if role=='enemy':self.assertEqual(after.live_party,())
        else:self.assertEqual(after.live_enemies,())

    def test_allied_priest_applies_the_same_consequence_without_npc_fate(self):
        self.assert_profile_priest('ally')

    def test_enemy_priest_defeats_the_living_pc_without_killing_or_borrowing_fate(self):
        self.assert_profile_priest('enemy')

    def test_profile_brute_retains_its_accepted_wound_and_a_real_actionless_turn(self):
        from tests.integration.test_pc_morr_combat import finish_turn,Constant
        from towr.domain.pc_actor_models import pc_active_actor_ids
        from towr.domain.pc_melee_result_models import pc_melee_next_actor,pc_melee_action_id
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.rules.turn_resolution import start_combat_turn
        from towr.engine.pc_turn_completion import resolve_pc_turn_end
        from towr.engine.pc_melee_runner import _Decisions
        before=wounded(ready(SwordJusticeOutcome.DEFEATED,profile=True,keep_enemy=True))
        proof=expected_pc_justice_defeat(before)
        self.assertIsNotNone(proof)
        self.assertEqual(proof.effect.profile_request.target_id,'minion1')
        after=PcMeleeStep(before,proof).state
        self.assertEqual(after.enemy('minion1').state.injury.wounds,1)
        self.assertFalse(after.enemy('minion1').state.injury.defeated)
        self.assertIn('minion1',pc_active_actor_ids(after))
        self.assertEqual(tuple(row.state.actor_id for row in after.live_enemies),('minion2',))
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_allows_outnumbering
        self.assertTrue(pc_battlefield_allows_outnumbering(before,'minion2'))
        self.assertFalse(pc_battlefield_allows_outnumbering(after,'minion2'))
        ended=finish_turn(after)
        self.assertEqual(pc_melee_next_actor(ended),'minion1')
        started=commit(ended,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(ended,'minion1')+':start',ended.round_state,'minion1')))
        from towr.domain.pc_justice_models import pc_justice_empty_turn
        self.assertTrue(pc_justice_empty_turn(started))
        empty=commit(started,resolve_pc_turn_end(started,Constant(10),_Decisions()))
        self.assertEqual(empty.enemy('minion1').state.injury,after.enemy('minion1').state.injury)
        self.assertEqual(empty.history[-1].result.completed_turn.action_slots,())
        self.assertEqual(pc_melee_next_actor(empty),'minion2')

    def test_pending_wound_waits_for_actual_near_miss_completion_and_foreign_receipts_fail(self):
        pending=strike(ready(),(1,))
        self.assertIsNone(expected_pc_justice_defeat(pending))
        before=commit(pending,PcWoundCompletionProof(
            complete_character_wound_lifecycle(build_pc_wound_completion(pending)),None))
        proof=expected_pc_justice_defeat(before)
        receipt=pc_justice_morr_receipt(before,proof)
        self.assertEqual(receipt.previous_state,before.enemy('minion1').state.injury)
        self.assertEqual(receipt.state.wounds,receipt.previous_state.wounds)
        self.assertFalse(receipt.state.dead)
        # The shared mortality owner receives the same actual accepted sword
        # Wound and then the independent nonfatal Condition. Protection pays
        # its own real Prayer; it does not cancel living battle defeat.
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.faith_morr_death_models import MorrCharacterWound,append_morr_mortality
        initial_body=proof.effect.wound.source_request.roll.source_request.wound.state
        protected=protection(initial_body,battle_id=proof.battle_id,target_id=proof.target_id,
            terminal_wound_facts=())
        wounded_body=append_morr_mortality(protected,MorrCharacterWound(proof.effect.wound))
        self.assertEqual(wounded_body.state,receipt.previous_state)
        retained=append_morr_mortality(wounded_body,receipt)
        self.assertEqual(retained.state,receipt.state)
        self.assertFalse(retained.dead)
        self.assertTrue(retained.current_contact.active)
        self.assertEqual(retained.pending_causes,())
        with self.assertRaises((TypeError,ValueError)):replace(proof,attack_id='foreign')
        forged=deepcopy(proof)
        object.__setattr__(forged.effect.judgement,'target_id','pc')
        with self.assertRaises((TypeError,ValueError)):validate_pc_justice_defeat(before,forged)

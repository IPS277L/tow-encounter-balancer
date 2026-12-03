"""Real external Hoarfrost reactions across sides, without self/MISS inference."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from tests.unit.test_faith_sources import faith_talents
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike,Constant
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_hoarfrost_models import pending_pc_hoarfrost
from towr.domain.pc_hoarfrost_sources import pc_hoarfrost_staggers
from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
from towr.domain.test_models import Skill
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcWoundCompletionProof,PcFateDecline,build_pc_wound_completion,
    prepare_pc_melee_state,pc_melee_next_actor,pc_melee_round_participants,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.turn_models import CombatSide,CombatRoundAdvanceRequest
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.engine.pc_hoarfrost_execution import execute_pc_hoarfrost_reaction
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.turn_resolution import advance_combat_round
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def hit_turn(before):
    """Real superficial Wounds spend other turns without inventing Staggered.

    High actual Strength exceeds Resilience; the recorded table dice are all
    ones. No body flags or admission frames are injected for preparation.
    """
    struck=strike(start_attack(before),(1,)*10)
    if struck.pending_wound is not None:
        target=struck.pending_actor_id
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(struck))
        decline=(PcFateDecline(target,struck.pending_wound.request_id,'wound',
            struck.source.participant(target).fate_policy) if target in struck.source.pc_activation_order else None)
        struck=commit(struck,PcWoundCompletionProof(completion,decline))
    return finish_turn(struck)


def missed_turn(before):
    from towr.domain.pc_melee_result_models import PcAttackerStaggerProof
    from towr.domain.turn_models import CombatActionKind
    prepared=start_attack(before)
    if prepared.round_state.active_turn.action_slots[-1].declaration.kind is CombatActionKind.ATTACK:
        missed=strike(prepared,attacker_value=10,test_decisions=_Decisions())
    else:
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        missed=commit(prepared,resolve_reserved_pc_step(prepared,Constant(10),_Decisions()))
    if missed.pending:missed=commit(missed,PcAttackerStaggerProof(missed.pending[0]))
    return finish_turn(missed)


def ready(role='pc',*,prepare_only=False,glorious=False,wild=False,source_transform=None):
    source=description(PrayerId.HOARFROSTS_CHILL)
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF,toughness=7,reason=3,willpower=4),
        combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
    if glorious:
        from towr.domain.pc_melee_models import PcGloriousPolicy,PcFatePolicy
        member=replace(member,fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),0,0))
    creature=replace(source.enemies[0].definition.generated_components,strength=10,
        toughness=7,reason=3,willpower=4,endurance=4,injury_policy=TargetInjuryPolicy.CHAMPION)
    if wild:
        from tests.support.talent_sources import paid_talent
        from towr.domain.talent_catalog import TalentId
        member=replace(member,pc=replace(member.pc,strength=4,toughness=20),
            talents=(*member.talents,paid_talent(TalentId.WILD_ATTACK)))
        creature=replace(creature,weapon_skill=1,strength=1,toughness=20,melee=2)
    source=replace(source,max_rounds=3,party=(member,),enemies=(creature.participant('minion1'),))
    actor,target='pc','minion1'
    if role!='pc':
        actor='ally' if role=='ally' else 'minion1'
        target='minion1' if role=='ally' else 'pc'
        priest=replace(creature,strength=3,talents=faith_talents(2,deity=DeityId.ULRIC),
            faith=FaithBattleSource('gm:priest',True,0),talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        if wild:
            priest=replace(priest,weapon_skill=3,strength=4,melee=5,
                talents=(*priest.talents,paid_talent(TalentId.WILD_ATTACK)))
        source=replace(source,party=(replace(member,pc=replace(member.pc,strength=10),talents=(),faith=None,talent_facts=None),))
        if role=='enemy':source=replace(source,enemies=(priest.participant(actor),))
        else:source=replace(source,npc_allies=(priest.participant(actor,side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=('ally','pc'),enemy_target_priority=('pc','ally'),npc_defeat_decisions=())
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(
            source.battlefield.faith_context,consciousness=(FaithConsciousnessFact('gm:awake',actor,True),))))
    if source_transform is not None:source=source_transform(source)
    before=prepare_pc_melee_state(source)
    spend_turn=missed_turn if wild else hit_turn
    if role=='enemy':before=spend_turn(before)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.HOARFROSTS_CHILL,(actor,)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    active=PcMeleeStep(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state
    if prepare_only:return active,target
    ended=finish_turn(active)
    while True:
        try:pc_melee_next_actor(ended)
        except StopIteration:break
        ended=spend_turn(ended)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
        ended.round_state,pc_melee_round_participants(ended))))
    while pc_melee_next_actor(advanced)!=actor:advanced=spend_turn(advanced)
    return start_attack(advanced),target


def ready_cleaving():
    """Two real enemies; the first accepted 2H Wound owns the second impact."""
    from tests.support.talent_sources import paid_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.pc_melee_models import PcTwoHandedGrip
    source=description(PrayerId.HOARFROSTS_CHILL)
    member=source.party[0]
    ids=('minion1','minion2')
    member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.GREATAXE,strength=5,toughness=7),
        combat_equipment=None,initial_weapon_hand=PcTwoHandedGrip.BOTH,target_priority=ids,
        talents=(*member.talents,paid_talent(TalentId.CLEAVING_BLOW)),
        defeat_decisions=tuple(replace(member.defeat_decisions[0],target_id=actor) for actor in ids))
    creature=replace(source.enemies[0].definition.generated_components,strength=10,
        toughness=7,reason=3,willpower=4,endurance=4,injury_policy=TargetInjuryPolicy.CHAMPION)
    source=replace(source,max_rounds=3,party=(member,),enemy_activation_order=ids,
        enemies=tuple(creature.participant(actor) for actor in ids))
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.HOARFROSTS_CHILL,('pc',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    ended=finish_turn(PcMeleeStep(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state)
    for _ in ids:ended=hit_turn(ended)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
        ended.round_state,pc_melee_round_participants(ended))))
    return start_attack(advanced)


def ready_wild_against_empty_pistol(*,bash=False):
    """Real Reload spends the opening turn; narrow passages block flight.

    The next actual Close shot can invoke Melee Protection even while Broken,
    proving that an interrupted paid Wild source survives the turn boundary.
    """
    from tests.support.generated_weapon_sources import initial_generated_weapons
    from tests.support.talent_sources import paid_talent
    from tests.unit.test_generated_npc_ranged_execution import component
    from towr.domain.generated_npc_models import GeneratedWeapon
    from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
    from towr.domain.talent_catalog import TalentId
    from towr.engine.pc_action_execution import resolve_reserved_pc_step
    source=description(PrayerId.HOARFROSTS_CHILL)
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF,strength=4,
        toughness=20,reason=3,willpower=4),combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT,
        talents=(*member.talents,paid_talent(TalentId.WILD_ATTACK)))
    from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
    member=replace(member,fate_policy=PcFatePolicy.CONFIGURED,
        glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),0,0))
    if bash:
        from tests.support.pc_bash_scenarios import pc_source
        fighter=pc_source().party[0]
        member=replace(member,pc=replace(fighter.pc,reason=3,willpower=4),
            initial_weapon_hand=fighter.initial_weapon_hand,combat_equipment=fighter.combat_equipment,
            talents=(*member.talents,paid_talent(TalentId.BASH_ATTACK)))
    npc=component(bs=1,shooting=2,initiative=3,dexterity=5)
    npc=replace(npc,weapons=initial_generated_weapons(GeneratedWeapon.PISTOL,initially_loaded=False),
        reason=3,willpower=4)
    source=replace(source,max_rounds=3,party=(member,),enemies=(npc.participant('minion1'),),
        npc_ranged_policies=(pc_npc_ranged_policy_for_generated(npc,'minion1'),),
        battlefield=replace(source.battlefield,enemy_zone_blocking=True))
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.HOARFROSTS_CHILL,('pc',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    ended=finish_turn(PcMeleeStep(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state)
    reload_ready=start_attack(ended)
    reloaded=commit(reload_ready,resolve_reserved_pc_step(reload_ready,Constant(1),_Decisions()))
    ended=finish_turn(reloaded)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
        ended.round_state,pc_melee_round_participants(ended))))
    return start_attack(advanced)


def paid_bash_price():
    """Independent actual Brawn→target reaction→Bash grant→Wild price prefix."""
    from towr.domain.pc_bash_attack_models import expected_bash_decision
    from towr.domain.pc_generated_talents import expected_wild_attack
    from towr.engine.pc_action_execution import resolve_reserved_pc_step
    before=ready_wild_against_empty_pistol(bash=True)
    brawn=resolve_reserved_pc_step(before,Constant(1),_Decisions())
    struck=commit(before,brawn)
    clear=PcMeleeStep(struck,execute_pc_hoarfrost_reaction(struck,Constant(1),_Decisions())).state
    decision=expected_bash_decision(clear)
    granted=commit(clear,decision)
    price=expected_wild_attack(granted)
    return commit(granted,price),brawn,decision,price


def ready_wild_help():
    """Existing automatic weak-helper advice with an actual paid Ulric prayer."""
    from tests.unit.test_pc_combat_talent_execution import help_source
    from tests.support.talent_sources import free_talent
    from towr.domain.talent_catalog import TalentId
    source=help_source()
    priest=description(PrayerId.HOARFROSTS_CHILL)
    original=priest.party[0]
    helper=replace(source.party[0],pc=replace(source.party[0].pc,reason=3,willpower=4),
        talents=(*source.party[0].talents,*original.talents,free_talent(TalentId.ALLIES_IN_ARMS)),
        faith=original.faith,talent_facts=original.talent_facts)
    context=replace(priest.battlefield.faith_context,
        consciousness=(FaithConsciousnessFact('gm:helper-awake','pc1',True),),terminal_wounds=())
    source=replace(source,max_rounds=3,party=(helper,source.party[1]),
        battlefield=replace(priest.battlefield,faith_context=context),facts=replace(source.facts,can_leave_zone=True))
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc1',PrayerId.HOARFROSTS_CHILL,('pc1',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    ended=finish_turn(PcMeleeStep(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state)
    ended=missed_turn(ended)
    ended=missed_turn(ended)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
        ended.round_state,pc_melee_round_participants(ended))))
    return start_attack(advanced)


class PcHoarfrostPrayerTests(TestCase):
    def assert_reaction(self,role,*,value=10,glorious=False):
        ready_state,target=ready(role,glorious=glorious)
        staggered=strike(ready_state,test_decisions=_Decisions())
        self.assertIsNone(staggered.pending_wound)
        trigger=pending_pc_hoarfrost(staggered)
        self.assertIsNotNone(trigger)
        self.assertEqual(trigger.target_id,target)
        self.assertEqual(len(pc_hoarfrost_staggers(staggered)),1)
        from towr.domain.pc_actor_models import pc_actor_injury
        old=pc_actor_injury(staggered,target)
        self.assertTrue(old.conditions.has(Condition.STAGGERED))
        with self.assertRaisesRegex(ValueError,'immediate Hoarfrost'):finish_turn(staggered)
        proof=execute_pc_hoarfrost_reaction(staggered,Constant(value),_Decisions())
        after=PcMeleeStep(staggered,proof).state
        body=pc_actor_injury(after,target)
        self.assertEqual(body.wounds,old.wounds)
        self.assertEqual(after.round_state,staggered.round_state)
        self.assertEqual(body.conditions.has(Condition.BROKEN),value==10)
        if glorious:
            self.assertIsNotNone(proof.glorious)
            self.assertEqual(after.participant('pc').fate,proof.glorious.state)
            self.assertEqual(len(after.participant('pc').fate.spends),len(staggered.participant('pc').fate.spends)+1)
        else:self.assertEqual(after.participant('pc').fate,staggered.participant('pc').fate)
        self.assertIsNone(pending_pc_hoarfrost(after))
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(after,proof)
        return after

    def test_pc_inflictor_and_actual_failed_npc_willpower_without_another_action(self):
        after=self.assert_reaction('pc')
        from towr.domain.pc_broken_battlefield_models import expected_pc_broken_battlefield_step,PcBrokenMoveProof
        from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_action_declaration
        from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant,CombatActionKind
        from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
        from tests.integration.test_pc_morr_npc_patients import champion_recover
        ended=finish_turn(after)
        actor=pc_melee_next_actor(ended)
        started=commit(ended,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(ended,actor)+':start',ended.round_state,actor)))
        movement=expected_pc_broken_battlefield_step(started)
        self.assertIs(type(movement),PcBrokenMoveProof)
        moved=commit(started,movement)
        declaration=pc_melee_action_declaration(moved)
        self.assertIs(declaration.kind,CombatActionKind.RECOVER)
        reserved=commit(moved,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(moved,actor)+':reserve',moved.round_state,actor,declaration,ActionSlotGrant.STANDARD)))
        recovered=champion_recover(reserved)
        self.assertTrue(recovered.enemy(actor).state.injury.conditions.has(Condition.BROKEN))
        self.assertFalse(recovered.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(recovered.enemy(actor).state.injury.wounds,after.enemy(actor).state.injury.wounds)
        self.assertIsNone(pending_pc_hoarfrost(recovered))
        finish_turn(recovered)

    def test_allied_npc_inflictor_and_actual_successful_npc_willpower(self):
        self.assert_reaction('ally',value=1)

    def test_enemy_priest_and_actual_pc_willpower_fate_window(self):
        self.assert_reaction('enemy',glorious=True)

    def test_actual_miss_price_does_not_assign_the_priest_defender_as_inflictor(self):
        from towr.domain.pc_melee_result_models import PcAttackerStaggerProof
        active,target=ready(prepare_only=True)
        missed=strike(start_attack(finish_turn(active)),attacker_value=10)
        self.assertTrue(missed.pending)
        after=commit(missed,PcAttackerStaggerProof(missed.pending[0]))
        self.assertTrue(after.enemy(target).state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.BROKEN))
        self.assertIsNone(pending_pc_hoarfrost(after))

    def assert_self_price(self,role):
        from towr.domain.pc_generated_talents import expected_wild_attack,pending_wild_glorious
        from towr.domain.faith_chill_prayer_models import HoarfrostWildStagger
        from towr.domain.test_models import TestQuality
        before,_=ready(role,wild=True)
        price=expected_wild_attack(before)
        self.assertIsNotNone(price)
        priced=commit(before,price)
        trigger=pending_pc_hoarfrost(priced)
        self.assertIs(type(trigger.effect),HoarfrostWildStagger)
        self.assertEqual(trigger.target_id,price.actor_id)
        self.assertEqual(trigger.inflictor_actor_id,price.actor_id)
        self.assertEqual(priced.round_state,before.round_state)
        self.assertIsNone(expected_wild_attack(priced))
        with self.assertRaisesRegex(ValueError,'immediate Hoarfrost'):
            commit(priced,price)
        reacted=PcMeleeStep(priced,execute_pc_hoarfrost_reaction(priced,Constant(1),_Decisions())).state
        self.assertIsNone(pending_pc_hoarfrost(reacted))
        self.assertIs(pending_wild_glorious(reacted,price.actor_id),price)
        attacked=strike(reacted,attacker_value=10,test_decisions=_Decisions())
        test=attacked.history[-1].execution.resolution.attack.attacker_test
        self.assertIs(test.trace.quality,TestQuality.GLORIOUS)
        self.assertIsNone(pending_wild_glorious(attacked,price.actor_id))
        self.assertIsNone(pending_pc_hoarfrost(attacked))
        self.assertEqual(attacked.participant('pc').fate,reacted.participant('pc').fate)

    def test_pc_wild_price_reacts_once_then_the_actual_melee_consumes_it(self):
        self.assert_self_price('pc')

    def test_enemy_wild_price_reacts_once_then_the_actual_melee_consumes_it(self):
        self.assert_self_price('enemy')

    def test_allied_wild_price_reacts_once_then_the_actual_melee_consumes_it(self):
        self.assert_self_price('ally')

    def test_self_broken_abandons_actual_budget_and_retains_paid_next_melee_protection(self):
        from towr.domain.pc_generated_talents import expected_wild_attack,pending_wild_attack,pending_wild_glorious
        from towr.domain.pc_hoarfrost_wild_models import expected_pc_hoarfrost_wild_interruption,HoarfrostWildInterruption
        from towr.domain.pc_broken_battlefield_models import expected_pc_broken_battlefield_step,PcBrokenBlockedProof
        from towr.domain.pc_melee_result_models import PcAttackerStaggerProof
        from towr.domain.test_models import TestQuality
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        before=ready_wild_against_empty_pistol()
        price=expected_wild_attack(before)
        self.assertIsNotNone(price)
        priced=commit(before,price)
        reaction=execute_pc_hoarfrost_reaction(priced,Constant(10),_Decisions())
        self.assertIsNotNone(reaction.glorious)
        reacted=PcMeleeStep(priced,reaction).state
        self.assertTrue(reacted.participant('pc').injury.conditions.has(Condition.BROKEN))
        interruption=expected_pc_hoarfrost_wild_interruption(reacted)
        self.assertIs(interruption.kind,HoarfrostWildInterruption.SLOT)
        after=PcMeleeStep(reacted,interruption).state
        slot=after.round_state.active_turn.action_slots[0]
        self.assertTrue(slot.closed)
        self.assertFalse(slot.executed)
        self.assertIsNone(slot.execution)
        self.assertIsNotNone(slot.abandonment)
        self.assertIsNone(pending_wild_attack(after))
        self.assertIs(pending_wild_glorious(after,'pc'),price)
        self.assertEqual(after.participant('pc').fate,reacted.participant('pc').fate)
        self.assertEqual(len(after.participant('pc').fate.spends),len(priced.participant('pc').fate.spends)+1)
        blocked=expected_pc_broken_battlefield_step(after)
        self.assertIs(type(blocked),PcBrokenBlockedProof)
        blocked_state=commit(after,blocked)
        ended=finish_turn(blocked_state)
        self.assertIs(pending_wild_glorious(ended,'pc'),price)
        firing=start_attack(ended)
        shot=resolve_reserved_pc_step(firing,Constant(10),_Decisions())
        self.assertIs(shot.weapon_intent.protection_skill,Skill.MELEE)
        self.assertIs(shot.execution.resolution.attack.defender_test.trace.quality,TestQuality.GLORIOUS)
        defended=commit(firing,shot)
        self.assertIsNone(pending_wild_glorious(defended,'pc'))
        self.assertEqual(sum(type(proof) is type(price) for proof in defended.history),1)
        if defended.pending:defended=commit(defended,PcAttackerStaggerProof(defended.pending[0]))
        self.assertIsNone(pending_pc_hoarfrost(defended))

    def test_self_broken_abandons_only_the_real_free_bash_grant_after_its_accepted_brawn_parent(self):
        from towr.domain.pc_bash_attack_models import expected_bash_decision,pending_bash_decision
        from towr.domain.pc_generated_talents import expected_wild_attack,pending_wild_glorious
        from towr.domain.pc_hoarfrost_wild_models import expected_pc_hoarfrost_wild_interruption,HoarfrostWildInterruption
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        before=ready_wild_against_empty_pistol(bash=True)
        self.assertIsNone(expected_wild_attack(before))
        brawn=resolve_reserved_pc_step(before,Constant(1),_Decisions())
        self.assertIs(brawn.weapon_intent.attack_skill,Skill.BRAWN)
        struck=commit(before,brawn)
        self.assertIsNotNone(pending_pc_hoarfrost(struck))
        clear=PcMeleeStep(struck,execute_pc_hoarfrost_reaction(struck,Constant(1),_Decisions())).state
        decision=expected_bash_decision(clear)
        self.assertIsNotNone(decision.selection)
        granted=commit(clear,decision)
        price=expected_wild_attack(granted)
        self.assertIsNotNone(price)
        self.assertEqual(price.action_id,decision.grant.id)
        priced=commit(granted,price)
        broken=PcMeleeStep(priced,execute_pc_hoarfrost_reaction(priced,Constant(10),_Decisions())).state
        interrupted=expected_pc_hoarfrost_wild_interruption(broken)
        self.assertIs(interrupted.kind,HoarfrostWildInterruption.BASH)
        after=PcMeleeStep(broken,interrupted).state
        self.assertEqual(after.round_state,brawn.execution.state)
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertIsNone(after.round_state.active_turn.action_slots[0].abandonment)
        self.assertIsNone(pending_bash_decision(after))
        self.assertIs(pending_wild_glorious(after,'pc'),price)
        self.assertFalse(any(type(proof) is PcImmediateStrikeProof for proof in after.history))
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(after,interrupted)

    def test_self_willpower_success_executes_the_actual_faith_free_strike_and_consumes_paid_glorious(self):
        from towr.domain.pc_bash_attack_models import build_pc_bash_strike,pending_bash_decision
        from towr.domain.pc_generated_talents import pending_wild_glorious
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        from towr.domain.test_models import TestQuality
        from towr.engine.pc_free_strike_execution import execute_immediate_strike
        priced,brawn,decision,price=paid_bash_price()
        allowed=PcMeleeStep(priced,execute_pc_hoarfrost_reaction(priced,Constant(1),_Decisions())).state
        request,protection=build_pc_bash_strike(allowed)
        strike=execute_immediate_strike(allowed,request,protection,Constant(10),_Decisions())
        self.assertIs(type(strike),PcImmediateStrikeProof)
        self.assertEqual(strike.request.grant,decision.grant)
        self.assertEqual(strike.weapon_intent,price.attack_weapon_intent)
        self.assertIs(strike.resolution.attack.attacker_test.trace.quality,TestQuality.GLORIOUS)
        after=commit(allowed,strike)
        self.assertEqual(after.round_state,brawn.execution.state)
        self.assertEqual(after.participant('pc').fate,allowed.participant('pc').fate)
        self.assertIsNone(pending_bash_decision(after))
        self.assertIsNone(pending_wild_glorious(after,'pc'))
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)
        self.assertEqual(sum(type(proof) is PcImmediateStrikeProof for proof in after.history),1)

    def test_self_willpower_success_keeps_committed_melee_help_and_actual_allies_removal(self):
        from towr.domain.pc_generated_talents import expected_wild_attack,pending_wild_glorious
        from towr.domain.pc_melee_result_models import PcHelpProof
        from towr.domain.test_models import TestQuality
        from towr.domain.turn_models import CombatActionKind
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        before=ready_wild_help()
        self.assertIs(before.round_state.active_turn.action_slots[0].declaration.kind,CombatActionKind.HELP)
        price=expected_wild_attack(before)
        self.assertIsNotNone(price)
        self.assertIs(price.intent.action,CombatActionKind.HELP)
        priced=commit(before,price)
        allowed=PcMeleeStep(priced,execute_pc_hoarfrost_reaction(priced,Constant(1),_Decisions())).state
        proof=resolve_reserved_pc_step(allowed,Constant(10),_Decisions())
        self.assertIs(type(proof),PcHelpProof)
        self.assertEqual(proof.request.beneficiary_id,price.intent.help_policy.beneficiary_id)
        self.assertEqual(proof.weapon_use,price.help_weapon_use)
        self.assertIs(proof.execution.help_test_result.trace.quality,TestQuality.GLORIOUS)
        self.assertIsNotNone(proof.allies_in_arms)
        after=commit(allowed,proof)
        self.assertIsNone(pending_wild_glorious(after,'pc1'))
        self.assertFalse(after.participant(proof.allies_in_arms.target_id).injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.participant('pc1').fate,allowed.participant('pc1').fate)
        self.assertEqual(sum(type(row) is type(price) for row in after.history),1)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        with self.assertRaises((ValueError,TypeError)):commit(after,proof)

    def test_actual_cleaving_wave_reacts_without_fabricating_another_attack(self):
        from towr.domain.pc_cleaving_blow_models import (
            expected_cleaving_start,next_cleaving_target,PcCleavingTargetProof,PcCleavingEndProof,
        )
        from towr.domain.faith_chill_prayer_models import HoarfrostOwnedStagger
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        attacked=strike(ready_cleaving(),(1,)*10,test_decisions=_Decisions())
        self.assertIsNotNone(attacked.pending_wound)
        accepted=commit(attacked,PcWoundCompletionProof(
            complete_character_wound_lifecycle(build_pc_wound_completion(attacked)),None))
        wave=expected_cleaving_start(accepted)
        self.assertEqual(wave.target_ids,('minion2',))
        started=commit(accepted,wave)
        request=next_cleaving_target(started)
        actual=resolve_stagger_impact(request,Constant(1),decisions=_Decisions())
        staggered=commit(started,PcCleavingTargetProof(wave.wave_id,request,actual))
        trigger=pending_pc_hoarfrost(staggered)
        self.assertIs(type(trigger.effect),HoarfrostOwnedStagger)
        self.assertEqual(trigger.inflictor_actor_id,'pc')
        self.assertEqual(trigger.target_id,'minion2')
        with self.assertRaisesRegex(ValueError,'immediate Hoarfrost'):
            commit(staggered,PcCleavingEndProof(wave.wave_id))
        attacks=tuple(proof for proof in staggered.history if type(proof) is PcAttackProof)
        reacted=PcMeleeStep(staggered,execute_pc_hoarfrost_reaction(staggered,Constant(10),_Decisions())).state
        self.assertTrue(reacted.enemy('minion2').state.injury.conditions.has(Condition.BROKEN))
        self.assertEqual(reacted.enemy('minion2').state.injury.wounds,())
        self.assertEqual(tuple(proof for proof in reacted.history if type(proof) is PcAttackProof),attacks)
        completed=commit(reacted,PcCleavingEndProof(wave.wave_id))
        self.assertIsNone(pending_pc_hoarfrost(completed))
        self.assertEqual(completed.round_state,accepted.round_state)


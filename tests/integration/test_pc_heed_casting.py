"""Actual paid Heed Not the Witch and existing native Casting continuations."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_prayer_action import description
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_pc_morr_combat import finish_turn,start_attack,commit
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_magic_source_models import PcSpellId,PcWizardProfile
from towr.domain.pc_magic_models import build_pc_casting_request,guarded_casting_test,build_magic_effect,PcMagicCleanupProof
from towr.domain.pc_countercasting_models import complete_pc_casting_test,build_pc_casting_commit
from towr.domain.test_models import TestQuality
from towr.rules.test_resolution import resolve_test,KeepAllFailures


def warded_scene(*,ally=False,level=4,spells=(PcSpellId.LIGHTNING_BLAST,)):
    from towr.domain.turn_models import CombatSide
    from towr.domain.talent_models import AcquiredTalent,TalentAcquisition,TalentAcquisitionPhase,TalentFunding
    from towr.domain.talent_catalog import TalentId
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    base=description(PrayerId.HEED_NOT_THE_WITCH)
    base=replace(base,facts=replace(base.facts,daylight_confirmed=True))
    lores=tuple(dict.fromkeys('battle_magic' if spell is PcSpellId.HAMMERHAND else 'elementalism' for spell in spells))
    wizard=replace(mage(),wizard=PcWizardProfile('human',level,lores,spells,True),
        talents=(AcquiredTalent(TalentId.WIZARD,tuple(TalentAcquisition(
            TalentAcquisitionPhase.ADVANCEMENT,TalentFunding.XP) for _ in range(level))),))
    if spells==(PcSpellId.HAMMERHAND,):
        wizard=replace(wizard,weapons=(),strength=4,brawn=5,reason=5)
    if not ally:return replace(base,max_rounds=3,enemies=(wizard.participant('minion1'),))
    return replace(base,max_rounds=3,npc_allies=(wizard.participant('ally:mage',side=CombatSide.PLAYERS_AND_ALLIES),),
        player_side_activation_order=('pc','ally:mage'),enemy_target_priority=('pc','ally:mage'),
        npc_defeat_decisions=(MinionDefeatDecision('ally:mage','minion1',NpcDefeatDisposition.KILLED,True),
            MinionDefeatDecision('minion1','ally:mage',NpcDefeatDisposition.KILLED,True)))


def warded_casting_boundary(source=None,*,protect=None):
    """A real paid Prayer, actual end and the next Wizard's reserved action."""
    state=prepare_pc_melee_state(warded_scene() if source is None else source)
    if protect is not None:
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        paid=execute_pc_morr_prayer(build_pc_morr_prayer(state,'morr',protect))
        state=finish_turn(PcMeleeStep(state,paid).state)
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.HEED_NOT_THE_WITCH,('pc',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,state.battlefield)
    state=PcMeleeStep(state,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state
    return start_attack(finish_turn(state))


def protected_scene(*,ally=False,level=4):
    from tests.integration.test_pc_initial_morr_prayer import source as morr_source
    from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
    base=warded_scene(ally=ally,level=level)
    priest=morr_source().party[0]
    priest=replace(priest,actor_id='morr',pc=replace(priest.pc,id='morr-profile'),
        fate=replace(priest.fate,actor_id='morr'),defeat_decisions=tuple(
            replace(row,attacker_id='morr') for row in priest.defeat_decisions))
    context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
        FaithConsciousnessFact('gm:morr-awake','morr',True)),creatures=tuple(
            FaithCreatureFact(row.state.actor_id,False) for row in base.npc_sources))
    return replace(base,party=(priest,*base.party),pc_activation_order=('morr','pc'),
        player_side_activation_order=('morr','pc',*(('ally:mage',) if ally else ())),
        enemy_target_priority=('pc','morr',*(('ally:mage',) if ally else ())),
        battlefield=replace(base.battlefield,faith_context=context))


def pc_warded_caster_boundary():
    from tests.unit.test_pc_prayer_action import profile_priest_scene
    from towr.domain.talent_models import DeityId
    from towr.domain.turn_models import CombatSide
    from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
    from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
    from towr.domain.test_models import Skill
    base=warded_scene(ally=True,spells=(PcSpellId.HAMMERHAND,))
    wizard=base.npc_allies[0].definition.generated_components
    pc=replace(base.party[0],talents=wizard.talents,faith=None,wizard=wizard.wizard,combat_equipment=(),
        pc=replace(base.party[0].pc,reason=5,willpower=5,strength=4,brawn=5),
        fate_policy=PcFatePolicy.CONFIGURED,
        glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),minimum_remaining_spends=0,maximum_initial_successes=1))
    priest=profile_priest_scene(deity=DeityId.SIGMAR).npc_allies[0].definition.generated_components
    context=replace(base.battlefield.faith_context,consciousness=(FaithConsciousnessFact('gm:ward-awake','ward',True),),
        creatures=(FaithCreatureFact('ward',False),FaithCreatureFact('minion1',False)))
    source=replace(base,party=(pc,),npc_allies=(priest.participant('ward',side=CombatSide.PLAYERS_AND_ALLIES),),
        player_side_activation_order=('ward','pc'),enemy_target_priority=('pc','ward'),
        npc_defeat_decisions=tuple(replace(row,attacker_id='ward') if row.attacker_id=='ally:mage' else
            replace(row,target_id='ward') for row in base.npc_defeat_decisions),
        battlefield=replace(base.battlefield,faith_context=context),facts=replace(base.facts,daylight_confirmed=True))
    state=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'ward',PrayerId.HEED_NOT_THE_WITCH,('ward',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,state.battlefield)
    state=PcMeleeStep(state,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state
    return start_attack(finish_turn(state))


def cast_test(before,values):
    request=build_pc_casting_request(before)
    actual=resolve_test(guarded_casting_test(request.casting_request),SequenceRandom(values),decisions=KeepAllFailures())
    proof=complete_pc_casting_test(before,actual,None,None)
    return proof,commit(before,proof)


class HeedCastingNativeTests(TestCase):
    def test_actual_countercasting_keeps_pre_test_ward_intent_and_raw_potency(self):
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_countercasting_models import next_pc_countercasting_request,complete_pc_countercasting
        from towr.domain.magic_willpower_models import guarded_magic_willpower_test
        from towr.engine.pc_test_execution import resolve_pc_test,PcCombatDecisions
        from towr.domain.test_models import Skill
        from towr.domain.pc_magic_actor_models import actor_magic_state
        source=warded_scene();pc=source.party[0]
        source=replace(source,party=(replace(pc,talents=(*pc.talents,free_dispeller()),
            pc=replace(pc.pc,reason=3,willpower=6)),))
        before=warded_casting_boundary(source)
        start,rolled=cast_test(before,(1,1,1,1,1,1))
        request=next_pc_countercasting_request(rolled)
        self.assertEqual(request.actor_id,'pc')
        test,decline,glorious,_=resolve_pc_test(rolled,'pc',Skill.WILLPOWER,
            guarded_magic_willpower_test(request),SequenceRandom((1,1,10)),PcCombatDecisions())
        reaction=complete_pc_countercasting(rolled,test,decline,glorious)
        opposed=commit(rolled,reaction)
        self.assertEqual(opposed.round_state,rolled.round_state)
        self.assertEqual(opposed.casting_window.start.intent,start.intent)
        self.assertEqual(reaction.comparison.contribution,1)
        release=build_pc_casting_commit(opposed)
        after=commit(opposed,release)
        self.assertEqual(release.casting.execution.casting.latest_roll_successes,3)
        self.assertEqual(release.casting.intent,start.intent)
        self.assertIsNone(release.casting.spell_id)
        self.assertEqual(actor_magic_state(after,'minion1').casting_successes,1)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)

    def test_pc_casts_under_actual_npc_ward_and_pays_glorious_once_before_commit(self):
        from towr.engine.pc_test_execution import resolve_pc_test,PcCombatDecisions
        from towr.domain.test_models import Skill
        before=pc_warded_caster_boundary()
        request=build_pc_casting_request(before)
        self.assertTrue(any(row.quality is TestQuality.GRIM for row in request.casting_request.test.quality_modifiers))
        test,decline,glorious,_=resolve_pc_test(before,'pc',Skill.WILLPOWER,
            guarded_casting_test(request.casting_request),SequenceRandom((1,10,10,10,10,10)),PcCombatDecisions())
        self.assertIsNotNone(glorious)
        self.assertIs(test.trace.quality,TestQuality.NORMAL)
        proof=complete_pc_casting_test(before,test,decline,glorious)
        rolled=commit(before,proof)
        after=commit(rolled,build_pc_casting_commit(rolled))
        self.assertEqual(rolled.participant('pc').fate,glorious.state)
        self.assertEqual(after.participant('pc').fate,rolled.participant('pc').fate)
        self.assertEqual(after.round_state,rolled.round_state)
        self.assertEqual(rolled.casting_window.start.intent.target_priority,('pc',))

    def test_bound_native_test_cannot_omit_the_actual_ward_intent(self):
        before=warded_casting_boundary()
        request=build_pc_casting_request(before)
        test=resolve_test(guarded_casting_test(request.casting_request),SequenceRandom((10,10,10)),decisions=KeepAllFailures())
        proof=complete_pc_casting_test(before,test,None,None)
        with self.assertRaisesRegex(ValueError,'Casting phase changed'):
            commit(before,replace(proof,intent=None))

    def test_real_triggered_miscast_changes_protected_caster_sight_and_keeps_actual_pool(self):
        from towr.domain.pc_magic_models import PcMiscastRollProof
        from towr.domain.pc_magic_actor_models import actor_magic_state
        from towr.domain.magic_models import MiscastTableEntryId
        from towr.domain.condition_models import Condition
        from towr.rules.miscast_resolution import resolve_miscast_roll
        from towr.domain.pc_sunlight_blindness_models import pc_sunlight_blindness, scene_dark_for
        before=warded_casting_boundary(protected_scene(level=1),protect='minion1')
        test,rolled=cast_test(before,(9,9,9))
        self.assertIs(test.execution.casting.test.trace.quality,TestQuality.GRIM)
        self.assertEqual(test.execution.casting.miscast_dice_added,3)
        committed=commit(rolled,build_pc_casting_commit(rolled))
        request=committed.magic_pending.miscast_request
        roll=resolve_miscast_roll(request,actor_magic_state(committed,'minion1'),SequenceRandom((9,9,1)))
        self.assertIs(roll.entry.id,MiscastTableEntryId.SUNLIGHT_BLINDNESS)
        state=commit(committed,PcMiscastRollProof(request,roll))
        effect=build_magic_effect(state,SequenceRandom(()))
        blinded=commit(state,effect)
        final=commit(blinded,PcMagicCleanupProof(blinded.magic_pending.source_id))
        ledger=final.morr_protections[0]
        self.assertFalse(ledger.state.conditions.has(Condition.BLINDED))
        self.assertEqual(ledger.state,final.enemy('minion1').state.injury)
        self.assertIsNotNone(pc_sunlight_blindness(final,'minion1'))
        self.assertTrue(scene_dark_for(final,'minion1',final.battlefield.spatial.placement_for('pc').zone_id))
        self.assertFalse(ledger.dead)
        self.assertEqual(actor_magic_state(final,'minion1').miscast_dice,0)
        self.assertIsNone(final.magic_pending)

    def test_actual_spell_wound_preserves_protected_character_body_and_daily_registration(self):
        from towr.domain.pc_melee_result_models import build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        before=warded_casting_boundary(protected_scene(),protect='pc')
        _,rolled=cast_test(before,(1,1,1,1,1,1))
        committed=commit(rolled,build_pc_casting_commit(rolled))
        wounded=commit(committed,build_magic_effect(committed,SequenceRandom((3,))))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
        decline=PcFateDecline('pc',wounded.pending_wound.request_id,'wound',before.source.participant('pc').fate_policy)
        completed=commit(wounded,PcWoundCompletionProof(completion,decline))
        after=commit(completed,PcMagicCleanupProof(completed.magic_pending.source_id))
        self.assertEqual(after.morr_protections[0].state,after.participant('pc').injury)
        self.assertEqual(after.participant('pc').injury.wounds[0].table_total,3)
        self.assertEqual(after.participant('pc').daily_wounds.wound_count,1)
        self.assertFalse(after.morr_protections[0].dead)

    def test_mind_razor_resistance_keeps_protected_body_and_mortality_in_sync(self):
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.condition_models import Condition
        from towr.domain.faith_morr_magic_models import MorrMagicConditions
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_melee_runner import _Decisions

        source = protected_scene()
        npc = source.enemies[0].definition.generated_components
        npc = replace(npc,wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=(PcSpellId.MIND_RAZOR,)))
        party = tuple(replace(member,pc=replace(member.pc,toughness=20,reason=3,willpower=1))
            for member in source.party)
        source = replace(source,party=party,enemies=(npc.participant('minion1'),))
        before = warded_casting_boundary(source,protect='pc')
        _,rolled = cast_test(before,(1,)*6)
        state = commit(rolled,build_pc_casting_commit(rolled))
        rng = Constant(10)
        decisions = _Decisions()
        while state.magic_pending is not None:
            state = commit(state,resolve_pc_reaction_step(state,rng,decisions))
        protection, = state.morr_protections
        self.assertTrue(protection.state.conditions.has(Condition.BROKEN))
        self.assertEqual(protection.state,state.participant('pc').injury)
        receipt, = (row for row in protection.entries if type(row) is MorrMagicConditions
            and row.task.kind is PcMagicTaskKind.MIND_RAZOR_RESISTANCE)
        self.assertTrue(receipt.state.conditions.has(Condition.BROKEN))

    def test_actual_spell_profile_wound_uses_causer_and_real_morr_health_source(self):
        from towr.domain.faith_morr_magic_models import MorrMagicProfileWound
        before=warded_casting_boundary(protected_scene(ally=True),protect='minion1')
        proof,rolled=cast_test(before,(1,1,1))
        self.assertIs(proof.execution.casting.test.trace.quality,TestQuality.NORMAL)
        committed=commit(rolled,build_pc_casting_commit(rolled))
        applied=commit(committed,build_magic_effect(committed,SequenceRandom(())))
        after=commit(applied,PcMagicCleanupProof(applied.magic_pending.source_id))
        ledger=after.morr_protections[0]
        self.assertEqual(ledger.state,after.enemy('minion1').state.injury)
        self.assertEqual(ledger.state.wounds,1)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertTrue(any(type(row) is MorrMagicProfileWound for row in ledger.entries))
        self.assertEqual(ledger.pending_causes[0].proof.decision.attacker_id,'ally:mage')

    def test_allied_damage_spell_outside_the_wards_side_is_normal_with_fixed_intent(self):
        before=warded_casting_boundary(warded_scene(ally=True))
        proof,rolled=cast_test(before,(1,1,1))
        self.assertIs(proof.execution.casting.test.trace.quality,TestQuality.NORMAL)
        self.assertEqual(proof.intent.target_priority,('minion1',))
        after=commit(rolled,build_pc_casting_commit(rolled))
        self.assertEqual(after.round_state,rolled.round_state)

    def test_actual_npc_casting_test_is_grim_before_dice_and_commit_keeps_intent(self):
        before=warded_casting_boundary()
        original_fate=before.participant('pc').fate
        proof,rolled=cast_test(before,(1,1,1,1,1,1))
        self.assertIs(proof.execution.casting.test.trace.quality,TestQuality.GRIM)
        self.assertEqual(len(proof.execution.casting.test.trace.rerolls),3)
        self.assertIsNotNone(proof.intent)
        self.assertEqual(proof.intent.target_priority,('pc',))
        self.assertIsNone(proof.glorious);self.assertIsNone(proof.fate_decline)
        released=build_pc_casting_commit(rolled)
        after=commit(rolled,released)
        self.assertEqual(released.casting.intent,proof.intent)
        self.assertEqual(released.casting.execution.casting,proof.execution.casting)
        self.assertEqual(after.round_state,rolled.round_state)
        self.assertEqual(after.participant('pc').fate,original_fate)
        self.assertEqual(tuple(row.target_id for row in released.casting.targets.targets),('pc',))
        effect=build_magic_effect(after,SequenceRandom((3,)))
        wounded=commit(after,effect)
        from towr.domain.pc_melee_result_models import build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
        decline=PcFateDecline('pc',wounded.pending_wound.request_id,'wound',before.source.participant('pc').fate_policy)
        completed=commit(wounded,PcWoundCompletionProof(completion,decline))
        final=commit(completed,PcMagicCleanupProof(completed.magic_pending.source_id))
        self.assertEqual(final.participant('pc').injury.wounds[0].table_total,3)
        self.assertEqual(final.participant('pc').daily_wounds.wound_count,1)
        self.assertIsNone(final.magic_pending)
        self.assertFalse(hasattr(final.enemy('minion1').state,'fate'))

    def test_beneficial_allied_hammerhand_is_also_warded_and_committed_once(self):
        before=warded_casting_boundary(warded_scene(ally=True,spells=(PcSpellId.HAMMERHAND,)))
        proof,rolled=cast_test(before,(1,)*10)
        self.assertIs(proof.execution.casting.test.trace.quality,TestQuality.GRIM)
        self.assertEqual(proof.intent.target_priority,('ally:mage',))
        release=build_pc_casting_commit(rolled)
        after=commit(rolled,release)
        self.assertIs(release.casting.spell_id,PcSpellId.HAMMERHAND)
        self.assertEqual(tuple(row.target_id for row in release.casting.targets.targets),('ally:mage',))
        self.assertIsNotNone(release.casting.ongoing_origin)
        self.assertEqual(after.round_state,rolled.round_state)
        self.assertFalse(hasattr(after.enemy('ally:mage').state,'fate'))

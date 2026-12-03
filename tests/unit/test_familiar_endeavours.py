"""Literal complete-source PG75/134–135 study and ritual Endeavours."""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.talent_sources import free_talent,paid_talent
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.familiar_endeavour_models import (
    SpellStudySource,SpellStudyOrigin,SpellStudyOperation,SpellStudyRequest,
    SpellStudyResult,SpellStudyCompletion,FamiliarResummonRequest,FamiliarResummonResult,
    BABBLER_RULE_ID,BOOKREST_RULE_ID,
)
from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,FamiliarPresence
from towr.domain.magic_models import FormalSpellDefinition
from towr.domain.pc_magic_source_models import pc_spell_definition,PcSpellId
from towr.domain.talent_catalog import FamiliarEffect,TalentId
from towr.domain.talent_models import (
    AcquiredTalent,TalentAcquisition,TalentAcquisitionPhase,TalentFunding,FamiliarEffectChoice,
    TalentOwnerFacts,TalentLoreFact,
)
from towr.domain.test_models import TestRequest,TestProfile,DiceModifier
from towr.rules.familiar_endeavour_resolution import resolve_spell_study,resolve_familiar_resummon


def talents(effects=(FamiliarEffect.BABBLER,FamiliarEffect.BOOKREST)):
    familiar=AcquiredTalent(TalentId.FAMILIAR,tuple(TalentAcquisition(
        TalentAcquisitionPhase.ADVANCEMENT,TalentFunding.XP,FamiliarEffectChoice(effect)) for effect in effects))
    return (free_talent(TalentId.WIZARD),familiar)


def facts(*,alive=True):
    return FamiliarFacts('familiar','gm:familiar',alive,FamiliarPresence.MANIFESTED,alive,False)


def study_source(origin=SpellStudyOrigin.WITNESSED_FORMAL,*,cv=2):
    spell=replace(pc_spell_definition(PcSpellId.LIGHTNING_BLAST),casting_value=cv)
    return SpellStudySource('lightning-study','gm:study',spell,origin,'actual:spell-source',
        'actual:book' if origin in (SpellStudyOrigin.OWN_GRIMOIRE,SpellStudyOrigin.OTHER_GRIMOIRE) else None,
        'wizard' if origin is SpellStudyOrigin.OWN_GRIMOIRE else None,
        'wizard' if origin is SpellStudyOrigin.IMPROVISED else
            'other:wizard' if origin is SpellStudyOrigin.WITNESSED_FORMAL else None)


def request(*,operation=SpellStudyOperation.FORMALISE,study=None,history=(),id='study:1',**changes):
    source=dict(id=id,actor_id='wizard',downtime_id='downtime:1',endeavour_id=id,
        operation=operation,study=study or study_source(),talents=talents(),owner_facts=TalentOwnerFacts(),
        known_lore_ids=('elementalism',),literacy_lore=TalentLoreFact('literacy'),
        test=TestRequest(id+':recall',TestProfile(2,5)),
        destination_grimoire_id='own:book' if operation is SpellStudyOperation.FORMALISE else None,
        familiar=facts(),history=history)
    source.update(changes)
    return SpellStudyRequest(**source)


def ritual(*,history=(),id='ritual:1',**changes):
    source=dict(id=id,actor_id='wizard',downtime_id='downtime:1',endeavour_id=id,
        access=FamiliarAccess(talents()),owner_facts=TalentOwnerFacts(),familiar=facts(alive=False),
        ritual_confirmation_id='gm:suitable-ritual',arrival=facts(),test=TestRequest(id+':willpower',TestProfile(2,5)),
        history=history)
    source.update(changes)
    return FamiliarResummonRequest(**source)


class FamiliarEndeavourTests(TestCase):
    def test_plain_study_does_not_invent_a_familiar_and_free_familiar_can_be_resummoned_without_wizard(self):
        plain=request(talents=(free_talent(TalentId.WIZARD),),familiar=None)
        result=resolve_spell_study(plain,SequenceRandom((1,10)))
        self.assertEqual(result.test_result.trace.rolled_dice,2)
        self.assertEqual(result.progress.accumulated_successes,1)
        acquired=AcquiredTalent(TalentId.FAMILIAR,(TalentAcquisition(
            TalentAcquisitionPhase.CREATION,TalentFunding.FREE,FamiliarEffectChoice(FamiliarEffect.BABBLER)),))
        restored=resolve_familiar_resummon(ritual(access=FamiliarAccess((acquired,))),SequenceRandom((1,10)))
        self.assertTrue(restored.familiar.alive)

    def test_live_remote_and_hidden_study_bonuses_follow_accepted_c62c(self):
        acquired=talents((FamiliarEffect.BABBLER,FamiliarEffect.BOOKREST,
            FamiliarEffect.LINKED,FamiliarEffect.SKULKER))
        for presence in (FamiliarPresence.LINKED_AWAY,FamiliarPresence.HIDDEN):
            remote=replace(facts(),presence=presence,nearby_confirmed=False)
            for operation,rule in ((SpellStudyOperation.FORMALISE,BOOKREST_RULE_ID),
                    (SpellStudyOperation.MEMORISE,BABBLER_RULE_ID)):
                with self.subTest(presence=presence,operation=operation):
                    source=request(operation=operation,talents=acquired,familiar=remote)
                    self.assertIn(DiceModifier(rule,1),source.prepared_test.dice_modifiers)
                    result=resolve_spell_study(source,SequenceRandom((1,10,10)))
                    self.assertEqual(result.progress.accumulated_successes,1)

    def test_formalise_has_real_four_success_progress_and_bookrest_does_not_finish_it_for_free(self):
        first=request();before=deepcopy(first)
        self.assertEqual(first.progress.required_successes,4)
        self.assertEqual(first.prepared_test.dice_modifiers,(DiceModifier(BOOKREST_RULE_ID,1),))
        result=resolve_spell_study(first,SequenceRandom((1,1,10)))
        self.assertEqual(result.progress.accumulated_successes,2)
        self.assertIsNone(result.completion)
        second=request(history=(result,),id='study:2')
        final=resolve_spell_study(second,SequenceRandom((1,1,10)))
        self.assertTrue(final.progress.completed)
        self.assertEqual(final.completion.casting_value,Fraction(2))
        self.assertEqual(final.completion.grimoire_id,'own:book')
        self.assertEqual(first,before)
        self.assertEqual(replace(final),final)
        with self.assertRaisesRegex(ValueError,'completed spell study'):
            request(history=(result,final),id='study:3')

    def test_memorise_uses_eight_or_own_book_four_and_no_literacy_requirement(self):
        outside=request(operation=SpellStudyOperation.MEMORISE,literacy_lore=None)
        own=request(operation=SpellStudyOperation.MEMORISE,
            study=study_source(SpellStudyOrigin.OWN_GRIMOIRE),literacy_lore=None)
        self.assertEqual(outside.progress.required_successes,8)
        self.assertEqual(own.progress.required_successes,4)
        self.assertEqual(own.prepared_test.dice_modifiers,(DiceModifier(BABBLER_RULE_ID,1),))
        with self.assertRaisesRegex(ValueError,'another actor'):
            replace(own,actor_id='another')
        with self.assertRaisesRegex(ValueError,'Literacy'):
            request(literacy_lore=None)

    def test_improvised_odd_casting_value_halves_exactly_without_new_spell_catalogue(self):
        source=request(study=study_source(SpellStudyOrigin.IMPROVISED,cv=3),
            test=TestRequest('study:1:recall',TestProfile(4,10)))
        result=resolve_spell_study(source,SequenceRandom((1,2,3,4,5)))
        self.assertEqual(result.completion.casting_value,Fraction(3,2))
        self.assertEqual(result.completion.spell,source.study.spell)
        self.assertIs(type(result.completion.spell),FormalSpellDefinition)
        self.assertEqual(result.completion.source,result)

    def test_completed_odd_formal_spell_remains_fractional_when_memorised_from_its_real_book(self):
        original=request(study=study_source(SpellStudyOrigin.IMPROVISED,cv=3),
            test=TestRequest('study:1:recall',TestProfile(4,10)))
        learned=resolve_spell_study(original,SequenceRandom((1,2,3,4,5)))
        book=SpellStudySource('own-book:spell','gm:own-book',original.study.spell,
            SpellStudyOrigin.OWN_GRIMOIRE,'actual:written-spell','own:book','wizard',
            completed_study=learned.completion)
        memorise=request(id='memorise:1',operation=SpellStudyOperation.MEMORISE,study=book,
            test=TestRequest('memorise:1:recall',TestProfile(4,10)),history=(learned,))
        final=resolve_spell_study(memorise,SequenceRandom((1,2,3,4,5)))
        self.assertEqual(final.completion.casting_value,Fraction(3,2))
        self.assertIs(final.completion.operation,SpellStudyOperation.MEMORISE)
        self.assertEqual(replace(final.completion),final.completion)
        with self.assertRaisesRegex(ValueError,'actual book and author'):
            replace(book,grimoire_id='different:book')

    def test_drained_uses_common_preparation_and_caps_all_study_bonus_dice(self):
        normal=request(test=TestRequest('study:1:recall',TestProfile(1,5),
            (DiceModifier('actual:help',3),)))
        result=resolve_spell_study(normal,SequenceRandom((1,10)))
        self.assertEqual(result.test_result.trace.rolled_dice,2)
        drained=replace(normal,conditions=ConditionState(frozenset((Condition.DRAINED,))))
        self.assertEqual(drained.prepared_test.dice_modifiers,())
        result=resolve_spell_study(drained,SequenceRandom((10,)))
        self.assertEqual(result.test_result.trace.rolled_dice,1)
        self.assertEqual(result.progress.accumulated_successes,0)
        dead=replace(normal,familiar=facts(alive=False))
        self.assertNotIn(BOOKREST_RULE_ID,tuple(row.rule_id for row in dead.prepared_test.dice_modifiers))

    def test_full_source_lore_and_wizard_requirements_cannot_be_substituted(self):
        with self.assertRaisesRegex(ValueError,'Requirements'):
            request(talents=(paid_talent(TalentId.WIZARD),*talents()[1:]))
        only_familiar=AcquiredTalent(TalentId.FAMILIAR,(TalentAcquisition(
            TalentAcquisitionPhase.CREATION,TalentFunding.FREE,FamiliarEffectChoice(FamiliarEffect.BABBLER)),))
        with self.assertRaisesRegex(ValueError,'operatively requires'):
            request(talents=(only_familiar,))
        with self.assertRaisesRegex(ValueError,'known Magic Lore'):
            request(known_lore_ids=('battle_magic',))
        with self.assertRaisesRegex(ValueError,'learner actually cast'):
            request(study=replace(study_source(SpellStudyOrigin.IMPROVISED),source_actor_id='another'))
        with self.assertRaisesRegex(ValueError,'classification'):
            request(owner_facts=TalentOwnerFacts(lores=(TalentLoreFact('literacy',True),)))
        base=request()
        with self.assertRaisesRegex(ValueError,'actual owner'):
            replace(base,test=replace(base.test,dice_modifiers=(DiceModifier(BOOKREST_RULE_ID,1),)))

    def test_history_binds_one_test_per_actual_endeavour_and_exact_prior_prefix(self):
        first=resolve_spell_study(request(),SequenceRandom((10,10,10)))
        with self.assertRaisesRegex(ValueError,'one Endeavour'):
            ritual(history=(first,),endeavour_id='study:1')
        second=resolve_spell_study(request(id='study:2',history=(first,)),SequenceRandom((10,10,10)))
        with self.assertRaisesRegex(ValueError,'ordered source prefix'):
            request(id='study:3',history=(second,))
        with self.assertRaisesRegex(ValueError,'consumed twice'):
            request(history=(first,))
        with self.assertRaisesRegex(ValueError,'actual activity source'):
            request(test=TestRequest('foreign:test',TestProfile(2,5)))

    def test_ritual_failure_and_success_preserve_source_and_never_grant_a_combat_recover(self):
        before=ritual();unchanged=deepcopy(before)
        failure=resolve_familiar_resummon(before,SequenceRandom((10,10)))
        self.assertEqual(failure.familiar,before.familiar)
        second=ritual(history=(failure,),id='ritual:2')
        success=resolve_familiar_resummon(second,SequenceRandom((1,10)))
        self.assertEqual(success.familiar,second.arrival)
        self.assertTrue(success.familiar.alive)
        self.assertIsNone(success.familiar.holding_grimoire_id)
        self.assertEqual(replace(success),success)
        self.assertEqual(before,unchanged)
        with self.assertRaisesRegex(ValueError,'already re-summoned'):
            ritual(history=(failure,success),id='ritual:3')

    def test_ritual_cannot_resurrect_a_different_or_living_familiar_or_refill_an_item(self):
        with self.assertRaisesRegex(ValueError,'actually destroyed'):
            ritual(familiar=facts())
        with self.assertRaisesRegex(ValueError,'same real Familiar'):
            ritual(arrival=replace(facts(),id='other:familiar'))
        with self.assertRaisesRegex(ValueError,'does not pick up'):
            ritual(arrival=replace(facts(),holding_grimoire_id='book:stolen'))
        with self.assertRaises((ValueError,TypeError)):
            ritual(ritual_confirmation_id='')

    def test_second_resummon_needs_the_actual_new_destruction_and_cannot_reuse_it(self):
        from towr.domain.familiar_lifecycle_models import (
            FamiliarGmDestruction,FamiliarDestructionRequest,FamiliarDestructionResult,
        )
        first=resolve_familiar_resummon(ritual(),SequenceRandom((1,10)))
        destroyed=FamiliarDestructionResult(FamiliarDestructionRequest('destroy:2','wizard',
            first.source_request.access,first.familiar,FamiliarGmDestruction('event:2','gm:familiar','actual:danger')))
        second=ritual(id='ritual:2',history=(first,),familiar=destroyed.state,destruction_source=destroyed)
        restored=resolve_familiar_resummon(second,SequenceRandom((1,10)))
        self.assertTrue(restored.familiar.alive)
        self.assertEqual(restored.source_request.destruction_source,destroyed)
        self.assertEqual(replace(restored),restored)
        with self.assertRaisesRegex(ValueError,'two successful'):
            ritual(id='ritual:3',history=(first,restored),familiar=destroyed.state,destruction_source=destroyed)
        foreign=FamiliarDestructionResult(replace(destroyed.source,owner_id='other'))
        with self.assertRaisesRegex(ValueError,'actual owner'):
            replace(second,destruction_source=foreign)
        stale=FamiliarDestructionResult(replace(destroyed.source,previous=replace(first.familiar,nearby_confirmed=False)))
        with self.assertRaisesRegex(ValueError,'actual restored'):
            replace(second,destruction_source=stale)
        forged=deepcopy(destroyed);object.__setattr__(forged,'state',first.familiar)
        with self.assertRaises((TypeError,ValueError)):
            replace(second,destruction_source=forged)

    def test_resummon_observation_destruction_resummon_keeps_actual_intervening_chain(self):
        from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
        from towr.domain.familiar_observation_models import FamiliarObservationRequest,FamiliarObservationResult
        from towr.domain.familiar_lifecycle_models import FamiliarDestructionRequest,FamiliarDestructionResult,FamiliarGmDestruction
        first=resolve_familiar_resummon(ritual(),SequenceRandom((1,10)))
        initial=FamiliarBattleSource(first.familiar,FamiliarLocation(FamiliarLocationKind.ZONE,zone_id='actual:arrival'))
        away=replace(initial,facts=replace(first.familiar,nearby_confirmed=False),
            location=FamiliarLocation(FamiliarLocationKind.ZONE,zone_id='actual:next-zone'))
        observation=FamiliarObservationResult(FamiliarObservationRequest('actual:observation','wizard',
            'gm:movement',first.source_request.access,initial,away))
        death=FamiliarDestructionResult(FamiliarDestructionRequest('actual:second-death','wizard',
            first.source_request.access,observation.state.facts,
            FamiliarGmDestruction('gm:second-death','gm:familiar','actual:danger')))
        second=ritual(id='ritual:2',history=(first,),familiar=death.state,
            destruction_source=death,observations=(observation,))
        restored=resolve_familiar_resummon(second,SequenceRandom((1,10)))
        self.assertTrue(restored.familiar.alive)
        self.assertEqual(restored.source_request.observations,(observation,))
        self.assertIsNone(restored.familiar.holding_grimoire_id)
        self.assertEqual(replace(restored),restored)
        with self.assertRaisesRegex(ValueError,'actual restored'):
            replace(second,observations=())
        with self.assertRaisesRegex(ValueError,'preceding|repeat'):
            replace(second,observations=(observation,observation))
        stale=FamiliarObservationResult(replace(observation.source,
            previous=replace(initial,facts=replace(first.familiar,nearby_confirmed=False))))
        with self.assertRaisesRegex(ValueError,'actual preceding'):
            replace(second,observations=(stale,))

    def test_resummon_actual_book_handoff_destruction_resummon_preserves_item_and_chain(self):
        from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
        from towr.domain.familiar_book_handoff_models import FamiliarBookHandoffRequest,FamiliarBookHandoffResult
        from towr.domain.familiar_lifecycle_models import FamiliarDestructionRequest,FamiliarDestructionResult,FamiliarGmDestruction
        from towr.domain.tool_inventory_models import (ToolItemSource,ToolKind,initial_tool_inventory,
            give_grimoire_to_familiar,take_grimoire_from_familiar,drop_familiar_tool)
        from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
        first=resolve_familiar_resummon(ritual(),SequenceRandom((1,10)))
        initial=FamiliarBattleSource(first.familiar,FamiliarLocation(FamiliarLocationKind.ZONE,zone_id='actual:arrival'),
            readable_grimoire_confirmed=True,grimoire_transfer_reachable_confirmed=True)
        item=ToolItemSource('actual:book',ToolKind.GRIMOIRE,1,WeaponItemLocation.HELD,WeaponGrip.RIGHT)
        bank=initial_tool_inventory('wizard',(item,));identifier=bank.items[0].id
        transition=give_grimoire_to_familiar('wizard',bank,identifier,first.familiar.id)
        handoff=FamiliarBookHandoffResult(FamiliarBookHandoffRequest('actual:give','wizard',
            first.source_request.access,initial,transition))
        self.assertEqual(handoff.state.facts.holding_grimoire_id,item.id)
        self.assertEqual(handoff.state.location,initial.location)
        self.assertEqual(handoff.source.transition.after.items[0].source,item)
        taken=take_grimoire_from_familiar('wizard',transition.after,identifier,first.familiar.id,WeaponGrip.LEFT)
        returned=FamiliarBookHandoffResult(FamiliarBookHandoffRequest('actual:take','wizard',
            first.source_request.access,handoff.state,taken))
        self.assertIsNone(returned.state.facts.holding_grimoire_id)
        death=FamiliarDestructionResult(FamiliarDestructionRequest('actual:second-death','wizard',
            first.source_request.access,handoff.state.facts,
            FamiliarGmDestruction('gm:second-death','gm:familiar','actual:danger')))
        dropped=drop_familiar_tool('wizard',transition.after,identifier,first.familiar.id,zone_id=initial.location.zone_id)
        second=ritual(id='ritual:2',history=(first,),familiar=death.state,
            destruction_source=death,observations=(handoff,))
        restored=resolve_familiar_resummon(second,SequenceRandom((1,10)))
        self.assertTrue(restored.familiar.alive)
        self.assertIsNone(restored.familiar.holding_grimoire_id)
        self.assertIs(dropped.after.items[0].location,WeaponItemLocation.DROPPED)
        self.assertEqual(dropped.after.items[0].source,item)
        self.assertEqual(replace(restored),restored)
        with self.assertRaisesRegex(ValueError,'actual restored'):
            replace(second,observations=())
        with self.assertRaisesRegex(ValueError,'actual preceding'):
            replace(second,observations=(returned,))
        for changes,pattern in ((dict(owner_id='other'),'actual owner'),
                (dict(previous=replace(initial,grimoire_transfer_reachable_confirmed=False)),'explicit actual reach'),
                (dict(previous=replace(initial,facts=replace(first.familiar,holding_grimoire_id='phantom'))),'preceding held')):
            with self.subTest(changes=changes),self.assertRaisesRegex(ValueError,pattern):
                replace(handoff.source,**changes)
        forged=deepcopy(transition)
        phantom=initial_tool_inventory('wizard',(replace(item,id='phantom'),))
        object.__setattr__(forged,'after',phantom)
        with self.assertRaises((ValueError,TypeError)):
            replace(handoff.source,transition=forged)

    def test_book_handoff_evidence_survives_failed_ritual_retry_but_not_a_consumed_successful_cycle(self):
        from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
        from towr.domain.familiar_book_handoff_models import FamiliarBookHandoffRequest,FamiliarBookHandoffResult
        from towr.domain.familiar_lifecycle_models import FamiliarDestructionRequest,FamiliarDestructionResult,FamiliarGmDestruction
        from towr.domain.tool_inventory_models import ToolItemSource,ToolKind,initial_tool_inventory,give_grimoire_to_familiar
        from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
        first=resolve_familiar_resummon(ritual(),SequenceRandom((1,10)))
        scene=FamiliarBattleSource(first.familiar,FamiliarLocation(FamiliarLocationKind.ZONE,zone_id='actual:arrival'),
            grimoire_transfer_reachable_confirmed=True)
        bank=initial_tool_inventory('wizard',(
            ToolItemSource('actual:book',ToolKind.GRIMOIRE,1,WeaponItemLocation.HELD,WeaponGrip.RIGHT),))
        transfer=give_grimoire_to_familiar('wizard',bank,bank.items[0].id,first.familiar.id)
        handoff=FamiliarBookHandoffResult(FamiliarBookHandoffRequest('actual:give','wizard',
            first.source_request.access,scene,transfer))
        death=FamiliarDestructionResult(FamiliarDestructionRequest('actual:second-death','wizard',
            first.source_request.access,handoff.state.facts,
            FamiliarGmDestruction('gm:second-death','gm:familiar','actual:danger')))
        failed=resolve_familiar_resummon(ritual(id='ritual:2',history=(first,),familiar=death.state,
            destruction_source=death,observations=(handoff,)),SequenceRandom((10,10)))
        self.assertFalse(failed.familiar.alive)
        retry=ritual(id='ritual:3',history=(first,failed),familiar=death.state,
            destruction_source=death,observations=(handoff,))
        restored=resolve_familiar_resummon(retry,SequenceRandom((1,10)))
        self.assertTrue(restored.familiar.alive)
        newer_death=FamiliarDestructionResult(replace(death.source,id='actual:third-death',
            gm_event=FamiliarGmDestruction('gm:third-death','gm:familiar','actual:new-danger')))
        with self.assertRaisesRegex(ValueError,'reused after a successful'):
            ritual(id='ritual:4',history=(first,failed,restored),familiar=newer_death.state,
                destruction_source=newer_death,observations=(handoff,))

    def test_completed_results_reject_foreign_dice_and_cached_progress_or_life_tampering(self):
        result=resolve_spell_study(request(),SequenceRandom((1,10,10)))
        forged=deepcopy(result)
        object.__setattr__(forged,'progress',replace(result.progress,required_successes=1))
        with self.assertRaises((TypeError,ValueError)):
            request(id='study:2',history=(forged,))
        forged=deepcopy(result)
        object.__setattr__(forged.contribution.contribution,'successes',True)
        with self.assertRaises(TypeError):
            request(id='study:2',history=(forged,))
        foreign=replace(result.test_result,trace=replace(result.test_result.trace,request_id='foreign:test'))
        with self.assertRaises((TypeError,ValueError)):
            SpellStudyResult(result.source_request,foreign)
        failed=resolve_familiar_resummon(ritual(),SequenceRandom((10,10)))
        forged=deepcopy(failed);object.__setattr__(forged,'familiar',facts())
        with self.assertRaises((TypeError,ValueError)):
            ritual(id='ritual:2',history=(forged,))
        with self.assertRaisesRegex(ValueError,'completed Exacting'):
            SpellStudyCompletion(result)

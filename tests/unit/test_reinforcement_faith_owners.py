"""Faith/Oath owners from actual paid Miracle births, without invented frames."""
from copy import copy,deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.support.oath_sources import honour, lady, context
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_pc_faith_observations import judgement, consciousness
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_faith_models import (
    initial_npc_faith_for_source, initial_pc_faith, fold_pc_faith_actors, validate_native_faith,
)
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,validate_pc_melee_state_source
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_oath_history_models import fold_native_oaths
from towr.domain.pc_oath_models import (
    initial_npc_oath_for_source,initial_pc_oaths,oath_context_for,lady_prayer_selected,
)
from towr.domain.pc_reinforcement_arrival_models import reinforcement_consciousness
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts, DeityId


def arriving_owners_source():
    source=reinforcement_source()
    scene=source.battlefield.faith_context
    offer=scene.miracle_offers[0]
    facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN)
    first=replace(npc(),talents=(*faith_talents(1,deity=DeityId.SIGMAR),honour(),lady(free=True)),
        talent_facts=facts,faith=FaithBattleSource('gm:arriving:faith',True,0),
        oath_context=context(lady_prayer_before_battle_confirmed=True,honour_bound_used_this_session=True))
    second=replace(npc(),talents=faith_talents(3,deity=DeityId.MYRMIDIA),talent_facts=facts,
        faith=FaithBattleSource('gm:arriving:other-faith',False,1))
    template=offer.reinforcements[1]
    offers=(replace(offer,reinforcements=(replace(template,id='faith-oath',npc=first,conscious=False),
        replace(template,id='faith-other',npc=second))),)
    return replace(source,battlefield=replace(source.battlefield,faith_context=replace(scene,miracle_offers=offers)))


class ReinforcementFaithOwnerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=arriving_owners_source()
        cls.before=prepare_pc_melee_state(cls.source)
        cls.proof=build_pc_miracle(cls.before,'pc','gm:reinforcements')
        cls.history=(*cls.before.history,cls.proof)
        cls.first,cls.second=cls.proof.reinforcements

    def test_single_actual_generated_source_keeps_acquisition_and_no_pc_resources(self):
        snapshot=self.first.initial_snapshot
        generated=self.first.spec.npc
        row=initial_npc_faith_for_source(snapshot,self.source.id)
        self.assertEqual(row.actor_id,snapshot.state.actor_id)
        self.assertEqual(row.observance.source.talents,generated.talents)
        self.assertEqual(row.observance.source.faith,generated.faith)
        self.assertEqual(row.observance.source.battle_id,self.source.id)
        self.assertEqual(row.observance.entries,())
        self.assertIsNone(row.current_consciousness)
        self.assertFalse(hasattr(row,'fate'))
        self.assertIsNone(initial_npc_faith_for_source(npc().participant('ordinary'),self.source.id))

    def test_query_reuse_keeps_cold_and_next_operation_faith_admission_complete(self):
        from towr.domain.pc_actor_models import _actor_query_operation
        from towr.domain.pc_faith_models import actor_faith
        rows=fold_pc_faith_actors(self.source,self.history)
        row=copy(rows[-1]);actor=row.actor_id
        component=SimpleNamespace(source=self.source,history=self.history,faith_actors=(*rows[:-1],row))
        @_actor_query_operation
        def guarded():
            self.assertIs(actor_faith(component,actor),row)
            self.assertIs(actor_faith(component,actor),row)
            object.__setattr__(row,'initial_consciousness',FaithConsciousnessFact('forged:awake','foreign',True))
            with self.assertRaises((TypeError,ValueError)):validate_native_faith(component)
        guarded()
        @_actor_query_operation
        def read_again():return actor_faith(component,actor)
        with self.assertRaises((TypeError,ValueError)):read_again()

    def test_consciousness_requires_explicit_same_actor_fact(self):
        snapshot=self.first.initial_snapshot
        fact=FaithConsciousnessFact('gm:arrived:unconscious',snapshot.state.actor_id,False)
        row=initial_npc_faith_for_source(snapshot,self.source.id,consciousness=fact)
        self.assertIs(row.initial_consciousness,fact)
        self.assertFalse(row.current_consciousness.conscious)
        with self.assertRaises(ValueError):
            initial_npc_faith_for_source(snapshot,self.source.id,consciousness=replace(fact,actor_id='pc'))
        with self.assertRaises(TypeError):
            initial_npc_faith_for_source(snapshot,self.source.id,consciousness=True)

    def test_real_birth_appends_faith_in_source_order_after_actual_payment(self):
        initial=initial_pc_faith(self.source)
        rows=fold_pc_faith_actors(self.source,self.history)
        self.assertEqual(tuple(row.actor_id for row in rows),
            (*tuple(row.actor_id for row in initial),self.first.actor_id,self.second.actor_id))
        self.assertEqual(rows[0].observance.entries,(*initial[0].observance.entries,self.proof.payment))
        self.assertEqual(rows[-2],initial_npc_faith_for_source(self.first.initial_snapshot,self.source.id,
            consciousness=reinforcement_consciousness(self.first)))
        self.assertFalse(rows[-2].current_consciousness.conscious)
        self.assertIsNone(rows[-1].current_consciousness)
        self.assertFalse(rows[-1].observance.benefits_active)
        self.assertEqual(rows[-1].observance.miracles.access.miracles_spent,1)
        self.assertEqual(initial_pc_faith(self.source),initial)
        prepared=SimpleNamespace(source=self.source,history=self.history,faith_actors=rows)
        validate_native_faith(prepared)
        for bad in (rows[:-1],(*rows,rows[-1]),tuple(reversed(rows))):
            with self.subTest(bank=bad),self.assertRaises(ValueError):
                validate_native_faith(SimpleNamespace(source=self.source,history=self.history,faith_actors=bad))

    def test_real_birth_is_required_before_arrived_owner_observations(self):
        index=len(self.history)
        breach=judgement(self.source,index,actor=self.first.actor_id,identifier='gm:arrived:breach')
        awake=consciousness(self.source,index+1,True,actor=self.first.actor_id,identifier='gm:arrived:awake')
        rows=fold_pc_faith_actors(self.source,(*self.history,breach,awake))
        self.assertFalse(rows[-2].observance.benefits_active)
        self.assertEqual(rows[-2].observance.entries,(breach.event,))
        self.assertTrue(rows[-2].current_consciousness.conscious)
        with self.assertRaises(ValueError):
            fold_pc_faith_actors(self.source,(*self.before.history,replace(breach,after_step_count=len(self.before.history))))
        with self.assertRaises(ValueError):
            fold_pc_faith_actors(self.source,(*self.history,self.proof))

    def test_oath_initializes_actual_session_spend_and_prebattle_lady_receipt(self):
        row=initial_npc_oath_for_source(self.first.initial_snapshot,self.source.id,self.source.party[0].fate.session_id)
        self.assertEqual(row.context,self.first.spec.npc.oath_context)
        self.assertFalse(row.honour.available)
        self.assertEqual(row.honour.session_id,self.source.party[0].fate.session_id)
        self.assertEqual(row.honour.activation_id,'external-use:'+row.context.gm_confirmation_id)
        self.assertTrue(row.lady.available)
        self.assertEqual(row.lady.battle_id,self.source.id)
        self.assertEqual(row.lady.prayers,(row.context.gm_confirmation_id+':pre-battle-prayer',))
        self.assertFalse(hasattr(row,'fate'))
        self.assertIsNone(initial_npc_oath_for_source(self.second.initial_snapshot,self.source.id,'session'))

    def test_oath_fold_creates_arrival_owner_even_with_no_original_owner(self):
        self.assertEqual(initial_pc_oaths(self.source),())
        expected=initial_npc_oath_for_source(self.first.initial_snapshot,self.source.id,self.source.party[0].fate.session_id)
        self.assertEqual(fold_native_oaths(self.source,self.history),(expected,))
        self.assertIsNone(oath_context_for(self.source,self.first.actor_id))
        from towr.domain.pc_reinforcement_models import PcReinforcementSource,PcReinforcementState
        bank=tuple(PcReinforcementState(PcReinforcementSource(self.proof,index),arrival.initial_snapshot,
            arrival.initial_placement) for index,arrival in enumerate(self.proof.reinforcements))
        owner_view=SimpleNamespace(source=self.source,reinforcements=bank)
        self.assertEqual(oath_context_for(owner_view,self.first.actor_id),expected.context)
        with self.assertRaises(ValueError):fold_native_oaths(self.source,(*self.history,self.proof))

    def test_initializers_refuse_malformed_snapshots_and_identifiers(self):
        forged=deepcopy(self.first.initial_snapshot)
        object.__setattr__(forged.definition.generated_components,'faith',None)
        for factory,args in ((initial_npc_faith_for_source,(forged,self.source.id)),
                (initial_npc_oath_for_source,(forged,self.source.id,'session')),
                (initial_npc_faith_for_source,(self.first.initial_snapshot,True)),
                (initial_npc_oath_for_source,(self.first.initial_snapshot,self.source.id,True))):
            with self.subTest(factory=factory,args=args),self.assertRaises((TypeError,ValueError)):
                factory(*args)

    def test_real_native_birth_keeps_all_banks_and_cold_readmits(self):
        after=PcMeleeStep(self.before,self.proof).state
        self.assertEqual(after.faith_actors,fold_pc_faith_actors(self.source,self.history))
        self.assertEqual(after.oaths,fold_native_oaths(self.source,self.history))
        validate_pc_melee_state_source(after)
        for field in ('faith_actors','oaths'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                validate_pc_melee_state_source(replace(after,**{field:()}))

    def test_arrived_ulric_ledger_starts_at_its_actual_birth(self):
        from towr.domain.pc_ulric_favour_models import pc_ulric_ledger
        from towr.domain.pc_faith_models import actor_faith
        from towr.domain.talent_catalog import TalentId
        source=arriving_owners_source()
        scene=source.battlefield.faith_context;offer=scene.miracle_offers[0]
        first=offer.reinforcements[0]
        creature=replace(first.npc,talents=(*faith_talents(1,deity=DeityId.ULRIC),
            *(talent for talent in first.npc.talents if talent.id is not TalentId.FAITH)))
        offer=replace(offer,reinforcements=(replace(first,npc=creature),*offer.reinforcements[1:]))
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(scene,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        after=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=after.reinforcements[0].source.actor_id
        ledger=pc_ulric_ledger(after,actor)
        self.assertEqual(ledger.source,actor_faith(after,actor).observance)
        self.assertEqual(ledger.events,())
        self.assertEqual(ledger.pending_wounds,())

    def test_real_birth_preserves_original_oath_alongside_arrival_owner(self):
        member=replace(self.source.party[0],talents=(*self.source.party[0].talents,honour(),lady(free=True)),
            oath_context=context(honour_bound_used_this_session=True))
        source=replace(self.source,party=(member,))
        before=prepare_pc_melee_state(source)
        proof=build_pc_miracle(before,'pc','gm:reinforcements')
        after=PcMeleeStep(before,proof).state
        self.assertEqual(tuple(row.actor_id for row in after.oaths),('pc',proof.reinforcements[0].actor_id))
        self.assertEqual(after.oaths[0],before.oaths[0])
        self.assertEqual(after.oaths,fold_native_oaths(source,after.history))
        self.assertIsNotNone(proof.turn_start)
        self.assertTrue(lady_prayer_selected(after))
        validate_pc_melee_state_source(after)

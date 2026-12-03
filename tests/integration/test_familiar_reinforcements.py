"""One actual C55 payment binds an arrived NPC's independent Familiar source."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.unit.test_generated_familiar_sources import source as familiar_source
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle


def description():
    base=reinforcement_source()
    context=base.battlefield.faith_context
    offer=context.miracle_offers[0]
    spec=offer.reinforcements[1]
    familiar=familiar_source()
    npc=replace(spec.npc,talents=(*spec.npc.talents,familiar.talent),familiar=familiar.familiar)
    offer=replace(offer,reinforcements=(replace(spec,npc=npc),))
    return replace(base,battlefield=replace(base.battlefield,
        faith_context=replace(context,miracle_offers=(offer,))))


class FamiliarReinforcementTests(TestCase):
    def test_paid_arrival_retains_its_bound_source_armoured_bonus_and_cold_journal(self):
        before=prepare_pc_melee_state(description())
        proof=build_pc_miracle(before,'pc','gm:reinforcements')
        after=PcMeleeStep(before,proof).state
        self.assertEqual(len(after.reinforcements),1)
        row=after.reinforcements[0]
        familiar=after.familiars[0]
        self.assertEqual(familiar.owner_id,row.source.actor_id)
        self.assertEqual(familiar.source,row.source.initial_snapshot.definition.generated_components.familiar)
        self.assertNotEqual(familiar.facts.id,row.source.actor_id)
        self.assertEqual(row.snapshot.state.current_resilience.total,
            row.source.initial_snapshot.state.current_resilience.total+1)
        self.assertEqual(row.snapshot.state.current_resilience.non_armour_bonus,1)
        self.assertEqual(actor_faith(after,'pc').observance.miracles.uses,(proof.payment,))
        self.assertNotIn(row.source.actor_id,after.source.npc_activation_order)
        self.assertEqual(after.enemies,before.enemies)
        self.assertEqual(replace(deepcopy(after)),after)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)

    def test_actual_arrival_cannot_alias_a_previously_declared_familiar_identity(self):
        original=description()
        initial=prepare_pc_melee_state(original)
        planned=build_pc_miracle(initial,'pc','gm:reinforcements')
        future_id=planned.reinforcements[0].actor_id
        familiar=familiar_source()
        actual_source=replace(familiar.familiar,facts=replace(familiar.familiar.facts,id=future_id))
        original=replace(original,party=tuple(replace(member,
            talents=(*member.talents,familiar.talent),familiar=actual_source)
            if member.actor_id=='pc' else member for member in original.party))
        before=prepare_pc_melee_state(original)
        proof=build_pc_miracle(before,'pc','gm:reinforcements')
        self.assertEqual(proof.reinforcements[0].actor_id,future_id)
        self.assertEqual(before.familiars[0].facts.id,future_id)
        with self.assertRaisesRegex(ValueError,'cannot alias.*physical body'):
            PcMeleeStep(before,proof)

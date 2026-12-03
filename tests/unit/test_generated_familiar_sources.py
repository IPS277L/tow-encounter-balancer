"""Full permitted Familiar bundles, generated ratings and per-owner identities."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.unit.test_c26_magic_sources import magic_source
from tests.unit.test_generated_faith_sources import faith_source,space
from tests.unit.test_familiar_models import familiar_talent
from towr.application.generated_component_compatibility import compatible_preparation_sources
from towr.application.generated_familiar_sources import GeneratedFamiliarSource,matches_familiar_source
from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
from towr.domain.familiar_models import FamiliarFacts,FamiliarPresence
from towr.domain.grimoire_models import GrimoireSource
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.talent_catalog import FamiliarEffect as E,TalentId,TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.weapon_inventory_models import WeaponItemLocation


def source(*effects,wizard=False):
    effects=effects or (E.ARMOURED,)
    return GeneratedFamiliarSource(familiar_talent(*effects),TalentOwnerFacts(),
        FamiliarBattleSource(FamiliarFacts('local:familiar','gm:familiar',True,
            FamiliarPresence.MANIFESTED,True,E.COMBATANT in effects),
            FamiliarLocation(FamiliarLocationKind.BESIDE_OWNER)),
        magic_source() if wizard else None)


def book_source():
    base=source(E.BOOKREST,wizard=True)
    grimoire=GrimoireSource('book',(PcSpellId.LIGHTNING_BLAST,),True,True)
    tool=ToolItemSource('book',ToolKind.GRIMOIRE,1,WeaponItemLocation.FAMILIAR_HELD,None,
        initial_familiar_holder_id=base.familiar.facts.id)
    return replace(base,wizard=replace(base.wizard,wizard=replace(base.wizard.wizard,
        grimoire=grimoire)),tools=(tool,),familiar=replace(base.familiar,
            facts=replace(base.familiar.facts,holding_grimoire_id='book'),
            readable_grimoire_confirmed=True,grimoire_transfer_reachable_confirmed=True))


class GeneratedFamiliarSourceTests(TestCase):
    def test_all_nine_actual_choices_and_paid_wizard_prerequisite_are_preserved(self):
        allowed=source(*E,wizard=True)
        self.assertEqual(len(allowed.talent.acquisitions),9)
        self.assertEqual(replace(allowed),allowed)
        with self.assertRaises((TypeError,ValueError)):
            replace(allowed,wizard=None)
        with self.assertRaisesRegex(ValueError,'ratings'):
            replace(allowed,talent_facts=TalentOwnerFacts(strength=5))
        with self.assertRaises((TypeError,ValueError)):
            replace(allowed,talent=allowed.wizard.talent)
        forged=deepcopy(allowed)
        object.__setattr__(forged.familiar.facts,'alive',1)
        with self.assertRaises((TypeError,ValueError)):
            space(allowed_familiar_sources=(forged,))
        with self.assertRaisesRegex(ValueError,'allowed_familiar_sources'):
            replace(space(),allowed_talents=(TalentId.FAMILIAR,))

    def test_default_empty_bundle_changes_no_rng_draws(self):
        first,second=space(),space(allowed_familiar_sources=())
        left,right=Random(42),Random(42)
        for _ in range(5):
            self.assertEqual(first.sample(left),second.sample(right))
            self.assertEqual(left.getstate(),right.getstate())

    def test_optional_sampling_generates_real_numerics_and_full_membership(self):
        allowed=source(*E,wizard=True)
        search=space(allowed_familiar_sources=(allowed,),reason=(2,6),willpower=(2,7))
        members=tuple(search.sample(Random(seed)) for seed in range(16))
        self.assertTrue(any(row.familiar is None for row in members))
        selected=tuple(row for row in members if row.familiar is not None)
        self.assertTrue(selected)
        for npc in selected:
            self.assertTrue(search.contains(npc))
            self.assertTrue(matches_familiar_source(npc,allowed))
            self.assertIn(npc.reason,(2,6));self.assertIn(npc.willpower,(2,7))
            self.assertEqual(npc.wizard,allowed.wizard.wizard)
            self.assertFalse(space().contains(npc))
            foreign=replace(npc,familiar=replace(npc.familiar,
                facts=replace(npc.familiar.facts,gm_confirmation_id='gm:foreign')))
            self.assertFalse(search.contains(foreign))
        npc=selected[0]
        no_familiar=replace(npc,familiar=None,talents=tuple(entry for entry in npc.talents if entry.id is not TalentId.FAMILIAR))
        self.assertFalse(search.contains(no_familiar))  # Bundled Wizard is not a standalone Magic permission.

    def test_free_familiar_and_actual_faith_can_coexist_without_a_wizard(self):
        familiar=source(E.COMBATANT)
        faith=faith_source()
        self.assertTrue(compatible_preparation_sources(None,None,None,faith,familiar))
        self.assertFalse(compatible_preparation_sources(None,None,None,faith,source(E.ARMOURED,wizard=True)))
        search=space(allowed_familiar_sources=(familiar,),allowed_faith_sources=(faith,))
        npc=search.sample(Random(1),required_familiar=familiar,required_faith=faith)
        self.assertIsNotNone(npc.familiar);self.assertIsNotNone(npc.faith)
        self.assertIsNone(npc.wizard)
        self.assertTrue(search.contains(npc))

    def test_bookrest_keeps_actual_grimoire_and_injective_owner_holder_binding(self):
        allowed=book_source()
        search=space(allowed_familiar_sources=(allowed,))
        npc=search.sample(Random(1),required_familiar=allowed)
        self.assertTrue(search.contains(npc))
        left,right=npc.participant('first'),npc.participant('second')
        a,b=left.definition.generated_components,right.definition.generated_components
        self.assertNotEqual(a.familiar.facts.id,b.familiar.facts.id)
        self.assertEqual(a.tools[0].initial_familiar_holder_id,a.familiar.facts.id)
        self.assertEqual(b.tools[0].initial_familiar_holder_id,b.familiar.facts.id)
        self.assertEqual(a.participant('first'),left)
        self.assertEqual(npc.familiar.facts.id,'local:familiar')
        with self.assertRaisesRegex(ValueError,'reassigned'):
            a.participant('second')
        with self.assertRaisesRegex(ValueError,'template'):
            replace(allowed,familiar=a.familiar,tools=a.tools)
        with self.assertRaises((TypeError,ValueError)):
            replace(allowed,tools=())

    def test_mutation_and_numeric_resampling_retain_only_full_admitted_sources(self):
        allowed=(source(E.ARMOURED),book_source())
        search=space(allowed_familiar_sources=allowed)
        npc=search.sample(Random(1),required_familiar=allowed[1])
        outcomes=tuple(search.mutate(npc,Random(seed)) for seed in range(24))
        self.assertTrue(all(search.contains(row) for row in outcomes))
        self.assertTrue(any(row.familiar!=npc.familiar for row in outcomes))
        changed=search.resample_numeric((npc,),Random(91)).composition[0]
        self.assertEqual((changed.familiar,changed.tools,changed.talents,changed.wizard),
            (npc.familiar,npc.tools,npc.talents,npc.wizard))
        self.assertTrue(search.contains(changed))
        with self.assertRaises((TypeError,ValueError)):
            search.sample(Random(1),required_familiar=source(E.COMBATANT))

    def test_explicit_and_bundled_wizard_origins_constrain_actual_mount_riders(self):
        elf=replace(source(),talent_facts=TalentOwnerFacts(origin=TalentOrigin.WOOD_ELF))
        with self.assertRaisesRegex(ValueError,'Familiar Origin'):
            space(allowed_familiar_sources=(elf,),mount=(CombatMount.DEMIGRYPH,),rider_kind=(RiderKind.HUMAN,))
        allowed=space(allowed_familiar_sources=(elf,),mount=(CombatMount.PEGASUS,),
            rider_kind=(RiderKind.HUMAN,RiderKind.ELF))
        for seed in range(4):
            npc=allowed.sample(Random(seed),required_familiar=elf)
            self.assertIs(npc.rider_kind,RiderKind.ELF)
            self.assertTrue(allowed.contains(npc))
            self.assertFalse(allowed.contains(replace(npc,rider_kind=RiderKind.HUMAN)))
            self.assertTrue(allowed.contains(allowed.mutate(npc,Random(seed))))
        human=replace(elf,talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN))
        other=replace(npc,talent_facts=replace(npc.talent_facts,origin=TalentOrigin.HUMAN),rider_kind=RiderKind.HUMAN)
        self.assertFalse(allowed.contains(other))
        alternatives=replace(allowed,allowed_familiar_sources=(elf,human))
        self.assertTrue(alternatives.contains(other))
        self.assertTrue(alternatives.contains(alternatives.sample(Random(1),required_familiar=human)))
        wizard=source(wizard=True)
        with self.assertRaisesRegex(ValueError,'Familiar Origin'):
            space(allowed_familiar_sources=(wizard,),mount=(CombatMount.PEGASUS,),rider_kind=(RiderKind.ELF,))

    def test_free_unknown_origin_preserves_actual_rider_choices_without_inventing_ancestry(self):
        free=source()
        allowed=space(allowed_familiar_sources=(free,),mount=(CombatMount.PEGASUS,),
            rider_kind=(RiderKind.HUMAN,RiderKind.ELF))
        members=tuple(allowed.sample(Random(seed),required_familiar=free) for seed in range(16))
        self.assertEqual({npc.rider_kind for npc in members},{RiderKind.HUMAN,RiderKind.ELF})
        self.assertTrue(all(npc.talent_facts.origin is None and allowed.contains(npc) for npc in members))

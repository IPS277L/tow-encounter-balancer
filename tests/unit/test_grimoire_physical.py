from dataclasses import replace
from unittest import TestCase

from towr.domain.grimoire_models import GrimoireSource,validate_grimoire_tool
from towr.domain.pc_magic_source_models import PcSpellId,PcWizardProfile
from towr.domain.tool_inventory_models import (ToolKind,ToolItemSource,initial_tool_inventory,
    give_grimoire_to_familiar,take_grimoire_from_familiar,drop_familiar_tool,pickup_tool)
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation


def book(*,location=WeaponItemLocation.CARRIED,holder=None):
    return ToolItemSource('book',ToolKind.GRIMOIRE,1,location,
        WeaponGrip.LEFT if location is WeaponItemLocation.HELD else None,initial_familiar_holder_id=holder)


class GrimoirePhysicalTests(TestCase):
    def test_book_knowledge_retains_real_tool_and_known_lore(self):
        source=GrimoireSource('book',(PcSpellId.LIGHTNING_BLAST,),True,True)
        wizard=PcWizardProfile('human',1,('elementalism',),(),True,grimoire=source)
        validate_grimoire_tool(source,(book(),))
        self.assertEqual(replace(wizard),wizard)
        with self.assertRaisesRegex(ValueError,'physical Grimoire'):
            validate_grimoire_tool(source,())
        with self.assertRaisesRegex(ValueError,'known Magic Lore'):
            replace(wizard,lores=('illusion',))
        with self.assertRaisesRegex(ValueError,'exactly one'):
            replace(book(),hands_required=2)

    def test_initial_familiar_holder_is_an_explicit_item_source_not_an_automatic_conversion(self):
        source=book(location=WeaponItemLocation.FAMILIAR_HELD,holder='familiar')
        state=initial_tool_inventory('caster',(source,))
        self.assertEqual(state.items[0].familiar_holder_id,'familiar')
        self.assertEqual(state.occupied_hands,())
        with self.assertRaises((ValueError,TypeError)):
            replace(source,initial_familiar_holder_id=None)
        with self.assertRaisesRegex(ValueError,'actual grimoire'):
            replace(source,kind=ToolKind.PHYSICKERS_KIT)

    def test_handoff_and_take_preserve_one_actual_item_and_real_hands(self):
        initial=initial_tool_inventory('caster',(book(location=WeaponItemLocation.HELD),))
        item=initial.items[0]
        given=give_grimoire_to_familiar('caster',initial,item.id,'familiar')
        self.assertEqual(given.after.occupied_hands,())
        self.assertEqual(given.after.items[0].source,item.source)
        taken=take_grimoire_from_familiar('caster',given.after,item.id,'familiar',WeaponGrip.RIGHT)
        self.assertEqual(taken.after.occupied_hands,(WeaponGrip.RIGHT,))
        self.assertEqual(replace(taken),taken)
        with self.assertRaisesRegex(ValueError,'actual Familiar holder'):
            take_grimoire_from_familiar('caster',given.after,item.id,'other',WeaponGrip.RIGHT)

    def test_familiar_loss_keeps_actual_ground_or_external_location_without_free_pickup(self):
        initial=initial_tool_inventory('caster',(book(location=WeaponItemLocation.FAMILIAR_HELD,holder='familiar'),))
        item=initial.items[0]
        dropped=drop_familiar_tool('caster',initial,item.id,'familiar',zone_id='actual:zone')
        self.assertEqual(dropped.after.items[0].dropped_zone_id,'actual:zone')
        self.assertEqual(dropped.after.items[0].familiar_holder_id,None)
        picked=pickup_tool('caster',dropped.after,item.id,WeaponGrip.LEFT,actor_zone_id='actual:zone')
        self.assertEqual(picked.after.occupied_hands,(WeaponGrip.LEFT,))
        external=drop_familiar_tool('caster',initial,item.id,'familiar',external_location_id='gm:actual:elsewhere')
        self.assertIs(external.after.items[0].location,WeaponItemLocation.UNAVAILABLE)
        self.assertEqual(external.after.items[0].external_location_id,'gm:actual:elsewhere')
        with self.assertRaises(ValueError):
            pickup_tool('caster',external.after,item.id,WeaponGrip.LEFT,actor_zone_id='invented')


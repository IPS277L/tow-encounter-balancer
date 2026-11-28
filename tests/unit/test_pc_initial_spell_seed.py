"""A GM spell fact binds to actual candidate sources, never to a foreign battle."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_ongoing_dispelling_native import scene
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_melee_result_models import initial_pc_melee_state


class PcInitialSpellSeedTests(TestCase):
    def test_rebinding_preserves_gm_facts_and_uses_each_actual_battle(self):
        source = scene(include_dispeller=False)
        original = source.ongoing_spells[0]
        seed = PcInitialSpellSeed.from_initial(original)
        self.assertEqual(seed.bind(source), original)
        for battle_id in ('candidate:explore', 'candidate:validation'):
            bare = replace(source, id=battle_id, ongoing_spells=())
            bound = seed.bind(bare)
            scenario = replace(bare, ongoing_spells=(bound,))
            self.assertEqual(bound.instance.battle_id, battle_id)
            self.assertEqual(PcInitialSpellSeed.from_initial(bound), seed)
            state = initial_pc_melee_state(scenario)
            self.assertEqual(state.enemy('minion1').state.current_resilience.total, 12)
            with self.assertRaises(ValueError):
                replace(bare, ongoing_spells=(original,))

    def test_binding_rederives_target_magic_resistance_from_actual_source(self):
        from towr.domain.talent_catalog import TalentId
        from towr.domain.generated_npc_models import generated_talent_acquisition
        source = scene(include_dispeller=False)
        seed = PcInitialSpellSeed.from_initial(source.ongoing_spells[0])
        components = source.enemies[0].definition.generated_components
        resistant = replace(components, talents=(*components.talents,
            generated_talent_acquisition(TalentId.MAGIC_RESISTANCE)))
        bare = replace(source, ongoing_spells=(), enemies=(resistant.participant('minion1'),))
        bound = seed.bind(bare)
        self.assertNotEqual(bound.instance.preflight, source.ongoing_spells[0].instance.preflight)
        self.assertTrue(bound.instance.preflight.affected_targets[0].potency_modifiers)
        replace(bare, ongoing_spells=(bound,))
        with self.assertRaises(ValueError):
            replace(bare, ongoing_spells=source.ongoing_spells)

    def test_invalid_gm_facts_and_impossible_recipient_lists_are_rejected(self):
        seed = PcInitialSpellSeed.from_initial(scene(include_dispeller=False).ongoing_spells[0])
        for changes in ({'potency': True}, {'potency': 0}, {'gm_confirmation_id': ''},
                {'spell': 'unknown'}, {'recipient_ids': ()},
                {'recipient_ids': ('minion1', 'minion1')},
                {'recipient_ids': ('minion1', 'a', 'b', 'c')},
                {'accessible_actor_ids': ('pc1', 'pc1')}):
            with self.subTest(changes=changes), self.assertRaises((TypeError, ValueError)):
                replace(seed, **changes)

"""Current JSON1 and generated knowledge preserve the actual timed spell."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from tests.integration.test_hammerhand_lifetime_native import hammerhand_scene
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, DynamicEncounterInputError
from towr.adapters._pc_melee_scenario_json import scenario_document, _parse_scenario
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition, pc_spell_damage
from towr.domain.magic_models import SpellDuration, SpellTargetKind


class HammerhandSourceTests(TestCase):
    def test_printed_cv_self_target_and_duration_are_explicit_not_direct_damage(self):
        definition=pc_spell_definition(PcSpellId.HAMMERHAND)
        self.assertEqual((definition.casting_value,definition.lore_id),(1,'battle_magic'))
        self.assertIs(definition.target_kind,SpellTargetKind.SELF)
        self.assertIs(definition.duration,SpellDuration.POTENCY_TURNS)
        with self.assertRaises(ValueError):pc_spell_damage(PcSpellId.HAMMERHAND,2,False)

    def test_native_current_wire_retains_the_real_self_spell(self):
        source=hammerhand_scene()
        document=scenario_document(source)
        parsed=_parse_scenario(document,path_prefix='/scenario',error_type=PcMeleeInputError)
        self.assertEqual(parsed,source)
        self.assertEqual(document['party'][0]['wizard']['memorised_spells'],['hammerhand'])

    def test_dynamic_sampling_mutation_and_numeric_resampling_keep_valid_magic_sources(self):
        document=json.loads(Path('docs/examples/dynamic/hammerhand.request.json').read_text(encoding='utf-8'))
        command=parse_dynamic_encounter_request(json.dumps(document))
        space=command.request.space
        mage=next(member for seed in range(12) if (member:=space.sample(Random(seed))).wizard is not None)
        self.assertEqual(mage.weapons,())
        self.assertEqual(mage.wizard.memorised_spells,(PcSpellId.HAMMERHAND,))
        self.assertTrue(space.contains(mage))
        self.assertIsNotNone(mage.brawn)
        altered=space.mutate(mage,Random(42))
        self.assertTrue(space.contains(altered))
        resampled=space.resample_numeric((mage,),Random(42)).composition[0]
        self.assertEqual(resampled.wizard,mage.wizard)
        self.assertTrue(space.contains(resampled))
        scenario=command.request.scenario((mage,),'sampled:hammerhand')
        self.assertEqual(scenario.enemies[0].definition.generated_components,mage)

    def test_unknown_battle_magic_knowledge_cannot_be_inferred_from_a_spell_name(self):
        document=json.loads(Path('docs/examples/dynamic/hammerhand.request.json').read_text(encoding='utf-8'))
        bad=deepcopy(document)
        bad['party'][0]['magic']['lores']=['elementalism']
        with self.assertRaises(DynamicEncounterInputError):parse_dynamic_encounter_request(json.dumps(bad))
        profile=hammerhand_scene().party[0].wizard
        with self.assertRaises(ValueError):replace(profile,lores=('elementalism',))

    def test_declared_lore_is_not_reselected_after_the_action_was_reserved(self):
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_magic_models import casting_lore_choice,build_pc_casting_request
        from towr.domain.turn_models import (CombatTurnStartRequest,CombatActionSlotRequest,
            CombatActionDeclaration,CombatActionKind,ImproviseKind,ActionSlotGrant)
        from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
        source=hammerhand_scene()
        member=replace(source.party[0],wizard=replace(source.party[0].wizard,
            lores=('battle_magic','elementalism'),memorised_spells=(PcSpellId.HAMMERHAND,PcSpellId.LIGHTNING_BLAST)))
        source=replace(source,party=(member,))
        state=initial_pc_melee_state(source)
        started=start_combat_turn(CombatTurnStartRequest('prepared:lore:start',state.round_state,'pc1'))
        state=replace(state,round_state=started.state)
        self.assertEqual(casting_lore_choice(state,'pc1'),'elementalism')
        slot=reserve_combat_action_slot(CombatActionSlotRequest('prepared:lore:reserve',state.round_state,'pc1',
            CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.SPELL,
                improvise_approach_id='battle_magic'),ActionSlotGrant.STANDARD))
        # A legal prepared action boundary; this does not replace the native AI.
        state=replace(state,round_state=slot.state)
        self.assertEqual(casting_lore_choice(state,'pc1'),'battle_magic')
        self.assertEqual(build_pc_casting_request(state).casting_request.lore_id,'battle_magic')

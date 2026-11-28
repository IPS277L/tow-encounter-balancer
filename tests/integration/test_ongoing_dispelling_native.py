"""Actual paid ongoing Dispelling with a real PG163 Oaken Shield effect."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_magic_scenarios import magic_scenario
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_casting_window_native import PrefixDice
from towr.domain import talent_actor_models as admission
from towr.domain.talent_catalog import TalentId
from towr.domain.pc_ongoing_spell_models import (PcInitialOngoingSpell,OAKEN_SHIELD,
    PcOngoingDispelTestProof,PcOngoingMaintenanceProof,PcOngoingDispelCommitProof)
from towr.domain.magic_models import SpellCastRequest,SpellTargetPreflightRequest,SpellTargetKind,IdentifiedSpellTarget
from towr.domain.ongoing_spell_models import OngoingSpellInstance
from towr.rules.spell_target_preflight import resolve_spell_target_preflight
from towr.rules.spell_cast_execution import resolve_spell_cast_targets
from towr.domain.pc_magic_models import PcMiscastRollProof
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.engine.pc_melee_runner import run_pc_melee_scenario,apply_pc_melee_step


def ward(source,*,identifier='ward',caster='minion1',targets=None,accessible=('pc1',)):
    cast=SpellCastRequest(identifier+':cast',caster,OAKEN_SHIELD.rule_id,OAKEN_SHIELD.lore_id,3,2,
        'RULE-MAGIC-004:cast-or-wait')
    preflight=SpellTargetPreflightRequest(identifier+':preflight',cast,OAKEN_SHIELD,caster,
        SpellTargetKind.SELF,True,tuple(IdentifiedSpellTarget(actor) for actor in (targets or (caster,))))
    execution=resolve_spell_cast_targets(resolve_spell_target_preflight(preflight).execution_request)
    return PcInitialOngoingSpell(OngoingSpellInstance(identifier,source.id,preflight,execution),
        'gm:previously-cast:'+identifier,accessible)


def scene(*,wards=1,pc_count=1,caster_level=2,include_dispeller=True):
    source=magic_scenario(reason=5,willpower=9,level=4,enemies=1,spells=(),pc_count=pc_count)
    first=source.party[0]
    party=tuple(replace(member,talents=(*first.talents,*((free_dispeller(),) if include_dispeller else ())),wizard=first.wizard,
        pc=replace(member.pc,reason=5,willpower=9,weapon_skill=1,melee=1,toughness=10)) for member in source.party)
    caster=mage()
    caster=replace(caster,talents=(replace(caster.talents[0],acquisitions=caster.talents[0].acquisitions[:caster_level]),),
        wizard=replace(caster.wizard,wizard_level=caster_level,lores=('battle_magic',),memorised_spells=(),arcane_paraphernalia=False))
    source=replace(source,party=party,enemies=(caster.participant('minion1'),))
    return replace(source,ongoing_spells=tuple(ward(source,identifier='ward'+str(i),
        accessible=source.pc_activation_order) for i in range(wards)))


class OngoingDispellingNativeTests(TestCase):
    def setUp(self):
        for name in ('PC_EXECUTABLE_TALENTS','NPC_EXECUTABLE_TALENTS'):
            self.enterContext(patch.object(admission,name,getattr(admission,name)|{TalentId.DISPELLER}))

    def execute(self,source,prefix):
        result=run_pc_melee_scenario(source,PrefixDice(prefix))
        self.assertIsNone(result.unsupported)
        state=initial_pc_melee_state(source)
        for step in result.steps:state=apply_pc_melee_step(state,step)
        self.assertEqual(state,result.state)
        return result

    def test_initial_real_spell_changes_npc_resilience_without_changing_physical_source(self):
        source=scene()
        state=initial_pc_melee_state(source)
        self.assertEqual(source.enemies[0].state.current_resilience.total,10)
        self.assertEqual(state.enemy('minion1').state.current_resilience.total,12)
        self.assertEqual(state.enemy('minion1').definition,source.enemies[0].definition)

    def test_held_shield_does_not_count_as_worn_body_armour_for_spell_bonus(self):
        from towr.domain.armour_models import ArmourLoadout,ShieldKind
        source=scene()
        components=replace(source.enemies[0].definition.generated_components,
            armour=ArmourLoadout(shield=ShieldKind.SHIELD))
        source=replace(source,ongoing_spells=(),enemies=(components.participant('minion1'),))
        source=replace(source,ongoing_spells=(ward(source),))
        state=initial_pc_melee_state(source)
        # Toughness10 + actual Shield1 + Oaken2, not Oaken1.
        self.assertEqual(state.enemy('minion1').state.current_resilience.total,13)

    def test_paid_dispel_ends_effect_before_both_actual_miscasts_in_initiator_order(self):
        result=self.execute(scene(),(9,9,9,9,9,9,9,9,1,1,1,2,2,1,1,1))
        starts=[s for s in result.steps if type(s.proof) is PcOngoingDispelTestProof]
        maintains=[s for s in result.steps if type(s.proof) is PcOngoingMaintenanceProof]
        commits=[s for s in result.steps if type(s.proof) is PcOngoingDispelCommitProof]
        self.assertEqual((len(starts),len(maintains),len(commits)),(1,1,1))
        commit=commits[0]
        self.assertTrue(commit.proof.result.ended)
        self.assertEqual(commit.state.enemy('minion1').state.current_resilience.total,10)
        self.assertTrue(commit.state.round_state.active_turn.action_slots[0].executed)
        rolls=[s for s in result.steps if type(s.proof) is PcMiscastRollProof]
        self.assertEqual([s.proof.actor_id for s in rolls],['pc1','minion1'])
        self.assertEqual([s.proof.request.pool_dice_count for s in rolls],[5,3])
        self.assertEqual([s.proof.request.bonus_dice for s in rolls],[0,0])
        self.assertLess(result.steps.index(commit),result.steps.index(rolls[0]))

    def test_initiator_death_does_not_erase_already_triggered_maintenance_miscast(self):
        result=self.execute(scene(),(*((9,)*8),8,8,8,8,8,1,1,1))
        rolls=[s for s in result.steps if type(s.proof) is PcMiscastRollProof]
        self.assertEqual([s.proof.actor_id for s in rolls],['pc1','minion1'])
        self.assertTrue(rolls[1].source.participant('pc1').injury.dead)
        self.assertFalse(result.state.live_party)
        self.assertEqual(result.executed_actions,1)
        self.assertIsNone(result.state.magic_pending)

    def test_c29_dispelling_one_ward_preserves_other_independent_source(self):
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
        from towr.domain.pc_melee_result_models import PcMeleeStep
        source=scene(wards=2)
        state=initial_pc_melee_state(source)
        self.assertEqual(state.enemy('minion1').state.current_resilience.total,12)
        result=self.execute(source,(1,1,1,1,1,10,10,10))
        commit,=(s for s in result.steps if type(s.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(commit.proof.result.ended)
        self.assertEqual(commit.state.enemy('minion1').state.current_resilience.total,12)
        self.assertEqual(tuple(row.instance.id for row in ongoing_armour_sources(commit.state,'minion1')),('ward1',))
        start=next(s for s in result.steps if type(s.proof) is PcOngoingDispelTestProof)
        with self.assertRaises(ValueError):PcMeleeStep(start.source,replace(start.proof,instance_id='ward1'))

    def test_current_pc_json_retains_initial_full_source(self):
        from towr.adapters._pc_melee_scenario_json import scenario_document,_parse_scenario
        from towr.adapters.pc_melee_json_errors import PcMeleeInputError
        source=scene()
        document=scenario_document(source)
        restored=_parse_scenario(document,path_prefix='/scenario',error_type=PcMeleeInputError)
        self.assertEqual(restored,source)
        self.assertEqual(document['ongoing_spells'][0]['spell'],'oaken_shield')
        import json
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        envelope=dict(schema_version='1',kind='pc_melee_simulation',request_id='ongoing-roundtrip',
            ruleset='towr-pg1.4-gmg1.1',scenario=document,simulation=dict(master_seed='42',trials=1),
            execution=dict(mode='sequential'))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(envelope)).request.scenario,source)

    def test_maintenance_can_trigger_twice_in_one_round_without_borrowing_own_actions(self):
        from towr.simulation.pc_melee_simulation import run_pc_melee_trial
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.domain.pc_single_combat_models import PcSingleCombatPair,single_combat_active
        source=replace(scene(pc_count=2,caster_level=1),single_combat_pairs=(PcSingleCombatPair('pc1','minion1'),))
        # Each dispeller adds1net success; each maintenance adds two actual9s
        # and finishes its own Miscast before the second paid action begins.
        prefix=(1,1,10,10,10,9,9,1,1,2,1,1,10,10,10,9,9,1,1,2)
        result=self.execute(source,prefix)
        commits=[s for s in result.steps if type(s.proof) is PcOngoingDispelCommitProof]
        self.assertEqual([s.proof.result.progress.accumulated_successes for s in commits],[1,2])
        self.assertEqual([s.proof.result.source.maintaining.source.actor_id for s in commits],['minion1','minion1'])
        self.assertTrue(single_combat_active(commits[0].state,'pc1','minion1'))
        self.assertFalse(single_combat_active(commits[1].state,'pc1','minion1'))
        rolls=[s for s in result.steps if type(s.proof) is PcMiscastRollProof]
        self.assertEqual([s.proof.actor_id for s in rolls],['minion1','minion1'])
        record=run_pc_melee_trial(PcMeleeSimulationRequest(source,42,1),0,rng_factory=lambda seed:PrefixDice(prefix))
        self.assertEqual(next(row.miscasts for row in record.magic_counts if row.actor_id=='minion1'),2)

    def test_battle_expiry_requires_actual_combat_end_not_a_round_limit(self):
        from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof,ongoing_armour_sources
        source=scene()
        fighter=replace(source.party[0],talents=(),wizard=None,
            pc=replace(source.party[0].pc,weapon_skill=6,melee=6,strength=10))
        result=self.execute(replace(source,party=(fighter,)),(1,)*30)
        self.assertFalse(result.state.live_enemies)
        self.assertTrue(any(type(s.proof) is PcOngoingBattleEndProof for s in result.steps))
        self.assertFalse(ongoing_armour_sources(result.state,'minion1'))
        self.assertEqual(result.state.enemy('minion1').state.current_resilience.total,10)
        weak=replace(source.party[0],talents=(),wizard=None)
        limited=self.execute(replace(source,party=(weak,)),())
        self.assertTrue(limited.state.live_enemies)
        self.assertTrue(ongoing_armour_sources(limited.state,'minion1'))
        self.assertFalse(any(type(s.proof) is PcOngoingBattleEndProof for s in limited.steps))

    def test_npc_dispels_pc_protection_and_pc_maintains_without_a_new_action(self):
        from towr.domain.pc_shield_models import pc_shield_resilience
        source=scene()
        pc=replace(source.party[0],armour_worn=False,
            pc=replace(source.party[0].pc,reason=3,willpower=5),
            wizard=replace(source.party[0].wizard,lores=('battle_magic',)))
        components=source.enemies[0].definition.generated_components
        components=replace(components,reason=5,willpower=9,talents=(*components.talents,free_dispeller()))
        source=replace(source,ongoing_spells=(),party=(pc,),enemies=(components.participant('minion1'),))
        source=replace(source,ongoing_spells=(ward(source,caster='pc1',accessible=('minion1',)),))
        result=self.execute(source,(10,10,1,1,1,1,1,10,10,10))
        commit,=(s for s in result.steps if type(s.proof) is PcOngoingDispelCommitProof)
        self.assertEqual(commit.proof.actor_id,'minion1')
        self.assertEqual(commit.proof.result.source.maintaining.source.actor_id,'pc1')
        self.assertEqual(pc_shield_resilience(commit.source,'pc1').total,12)
        self.assertEqual(pc_shield_resilience(commit.state,'pc1').total,10)

    def test_spell_armour_does_not_make_real_casting_grim(self):
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.test_models import TestQuality
        source=scene()
        pc=replace(source.party[0],armour_worn=False,
            wizard=replace(source.party[0].wizard,lores=('elementalism','battle_magic'),
                memorised_spells=(PcSpellId.LIGHTNING_BLAST,)))
        source=replace(source,ongoing_spells=(),party=(pc,))
        source=replace(source,ongoing_spells=(ward(source,caster='pc1',accessible=()),))
        result=self.execute(source,(1,)*5)
        cast=next(s for s in result.steps if type(s.proof) is PcCastingTestProof)
        self.assertIs(cast.proof.execution.casting.test.trace.quality,TestQuality.NORMAL)

    def test_actual_tests_cannot_be_repeated_or_detached_from_gm_access(self):
        from towr.domain.pc_melee_result_models import PcMeleeStep
        result=self.execute(scene(),(1,1,1,1,1,10,10,10))
        start=next(s for s in result.steps if type(s.proof) is PcOngoingDispelTestProof)
        commit=next(s for s in result.steps if type(s.proof) is PcOngoingDispelCommitProof)
        with self.assertRaises(ValueError):PcMeleeStep(start.state,start.proof)
        with self.assertRaises(ValueError):PcMeleeStep(commit.state,commit.proof)
        restricted=replace(start.source.source,ongoing_spells=(replace(start.source.source.ongoing_spells[0],accessible_actor_ids=()),))
        with self.assertRaises(ValueError):PcMeleeStep(replace(start.source,source=restricted),start.proof)

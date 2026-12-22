"""Intrinsic Bray-Shaman spell effects, GM1.1 VII151."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_bray_magic_models import BORN_INTO_MAGIC_RULE_ID,DEVOLVE,MANTLE,VILETIDE,born_into_magic_dice,devolved
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_elemental_weather_models import PcEnvironmentBoundary,EnvironmentMoment
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_melee_result_models import PcAttackProof,PcIncapacitatedTurnEndProof,initial_pc_melee_state,pc_melee_proof_event
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


def bray_battle(*,reason=6,wp=5,distance='medium',rounds=1,players=1,ambush=False,pc_toughness=20,
        pc_willpower=1,count=1):
    source=magic_battle('sword',rounds=rounds,distance=distance,pc_strength=1,pc_toughness=pc_toughness,
        npc_toughness=20,pc_ws=1,npc_ws=1,players=players,count=count)
    original=source.enemies[0]
    caster=replace(original.definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,
        strength=1,reason=reason,willpower=wp,support=NpcSupportSource('gm:Bray',
            spellcasting=NpcSpellcastingKind.BRAY_SHAMAN,arcane_paraphernalia=True))
    return replace(source,enemies=(caster.participant(original.state.actor_id),*source.enemies[1:]),
        party=tuple(replace(p,pc=replace(p.pc,reason=3,willpower=pc_willpower)) for p in source.party),
        facts=replace(source.facts,no_ambush=not ambush),battlefield=replace(source.battlefield,
            ambushing_side=CombatSide.OPPOSITION if ambush else None))


class BrayMagicNativeTests(PcPreparedAssertions, TestCase):
    def test_devolve_resists_then_blocks_actual_turn_and_sunrise_restores_action(self):
        source=bray_battle(rounds=3)
        source=replace(source,battlefield=replace(source.battlefield,environment_boundaries=(
            PcEnvironmentBoundary('rise','gm:rise',3,EnvironmentMoment.SUNRISE),)))
        result=run_native(self,source,Constant(3))
        first=next(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcMagicEffectProof
            and proof.task.kind is PcMagicTaskKind.DEVOLVE_RESISTANCE)
        proof=pc_melee_proof_event(first.proof)
        self.assertEqual(proof.task.value,6)
        self.assertLess(proof.result.effective_successes,proof.task.value)
        self.assertTrue(devolved(first.state,'pc'))
        self.assertFalse(first.state.participant('pc').injury.conditions.has(Condition.DEFENCELESS))
        empty,=(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcIncapacitatedTurnEndProof
            and step.source.round_state.active_turn.actor_id=='pc')
        self.assertEqual(empty.source.round_state.round_number,2)
        ordinary=tuple(step.source.round_state.round_number for step in result.steps if type(proof:=pc_melee_proof_event(step.proof))
            is PcAttackProof and proof.request.actor_id=='pc')
        self.assertEqual(ordinary,(1,3))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.state,first.proof)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_mantle_includes_every_own_zone_body_and_the_caster(self):
        source=bray_battle(reason=1,wp=3,distance='close',players=3,ambush=True,pc_toughness=3,pc_willpower=5)
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,MANTLE)
        self.assertEqual(tuple(effect.target_id for effect in cast.targets.follow_ups),
            (*source.pc_activation_order,*source.enemy_activation_order))
        effects=tuple(row for row in result.state.history if type(row) is PcMagicEffectProof
            and row.task.kind is PcMagicTaskKind.STAGGER)
        self.assertEqual(tuple(row.task.target_id for row in effects),(*source.pc_activation_order,*source.enemy_activation_order))
        self.assertEqual(effects[-1].task.target_id,cast.actor_id)

    def test_viletide_uses_potency_damage_without_armour_and_full_zone(self):
        source=bray_battle(reason=3,wp=5,players=3,ambush=True,pc_toughness=3,pc_willpower=5)
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,VILETIDE)
        effects=tuple(row for row in result.state.history if type(row) is PcMagicEffectProof
            and row.task.kind is PcMagicTaskKind.DAMAGE)
        self.assertEqual(tuple(row.task.target_id for row in effects),source.pc_activation_order)
        self.assertTrue(all(row.task.value==3 and row.task.ignores_armour and row.task.whole_zone_spell for row in effects))

    def test_born_into_magic_uses_nearby_actual_pool_and_woodland(self):
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.magic_models import WizardMagicState
        from towr.domain.pc_taal_priest_models import PcWildernessZone,wilderness_static_terrain_ignored
        from towr.domain.pc_magic_actor_models import actor_magic_state
        source=bray_battle(count=2)
        actor,other=source.enemy_activation_order
        npc=replace(source.enemies[1].definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION,
            reason=3,willpower=3,support=NpcSupportSource('gm:second',spellcasting=NpcSpellcastingKind.NECROMANCER))
        source=replace(source,enemies=(source.enemies[0],npc.participant(other)))
        state=initial_pc_melee_state(source)
        self.assertFalse(born_into_magic_dice(state,actor))
        for donor in (actor,other):
            with self.subTest(donor=donor):
                view=MorrPhysicalView(state,{'npc_magic':tuple(replace(row,magic=WizardMagicState(miscast_dice=1))
                    if row.actor_id==donor else row for row in state.npc_magic)})
                die,=born_into_magic_dice(view,actor)
                self.assertEqual((die.rule_id,die.amount),(BORN_INTO_MAGIC_RULE_ID,1))
                self.assertEqual(actor_magic_state(view,donor).miscast_dice,1)
        zone=PcWildernessZone(0,'gm:woods',True,True,True,True)
        self.assertTrue(wilderness_static_terrain_ignored(state,actor,zone,woodland_cause=True))
        self.assertFalse(wilderness_static_terrain_ignored(state,other,zone,woodland_cause=True))

    def test_devolve_requires_actual_resistance_source(self):
        source=bray_battle()
        player=source.party[0]
        with self.assertRaisesRegex(ValueError,'Devolve.*willpower'):
            initial_pc_melee_state(replace(source,party=(replace(player,pc=replace(player.pc,reason=None,willpower=None)),)))

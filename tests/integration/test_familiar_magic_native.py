"""Real PC/ally/enemy Familiar magic in the shared phase loop, without admission patches."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_magic_scenarios import magic_scenario
from tests.integration.test_c26_npc_magic_native import scene as npc_magic_scene
from tests.integration.test_countercasting_native import counter_scene
from tests.integration.test_casting_window_native import PrefixDice
from tests.unit.test_familiar_models import familiar_talent
from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
from towr.domain.familiar_models import FamiliarFacts,FamiliarPresence
from towr.domain.pc_countercasting_models import PcCountercastingProof
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_familiar_magic_models import (
    complete_pc_miscast_roll,pc_familiar_magic_source,POISON_TONGUE_RULE_ID,
)
from towr.domain.pc_magic_models import PcMiscastRollProof
from towr.domain.pc_magic_actor_models import actor_willpower_test
from towr.domain.magic_willpower_models import MagicWillpowerPurpose
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.talent_catalog import FamiliarEffect as E
from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step


def familiar_source(identifier,hidden=True):
    return FamiliarBattleSource(FamiliarFacts(identifier,'gm:'+identifier,True,
        FamiliarPresence.HIDDEN if hidden else FamiliarPresence.MANIFESTED,False,False),
        None if hidden else FamiliarLocation(FamiliarLocationKind.BESIDE_OWNER))


def add_familiar(source,actor,effects=(E.CHAOS_SINK,E.POISON_TONGUE,E.SKULKER)):
    talent=familiar_talent(*effects)
    component=familiar_source('familiar:'+actor,E.SKULKER in effects)
    if actor in source.pc_activation_order:
        party=tuple(replace(row,talents=(*row.talents,talent),familiar=component)
            if row.actor_id==actor else row for row in source.party)
        return replace(source,party=party)
    def updated(rows):
        return tuple(replace(row.definition.generated_components,
            talents=(*row.definition.generated_components.talents,talent),
            familiar=component).participant(actor,side=row.state.side)
            if row.state.actor_id==actor else row for row in rows)
    return replace(source,enemies=updated(source.enemies),npc_allies=updated(source.npc_allies))


class _Reached(Exception):pass


def prefix(source,values,kind,actor=None):
    rows=[]
    def consume(before,proof):
        step=complete_pc_melee_step(before,proof);rows.append(step)
        actual=step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof
        if type(actual) is kind and (actor is None or actual.actor_id==actor):raise _Reached
        return step.state
    def terminal(state,stop):raise AssertionError(('expected actual proof before terminal',kind,stop))
    rng=PrefixDice(values)
    try:_run_pc_melee_loop(prepare_pc_melee_state(source),rng,consume,terminal)
    except _Reached:return rows,rng
    raise AssertionError('shared loop did not produce the real requested proof')


def raw(step):return step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof


class FamiliarMagicNativeTests(TestCase):
    def test_pc_table_reroll_retains_original_replacement_component_and_once_only_prefix(self):
        source=add_familiar(magic_scenario(reason=2),'pc1')
        rows,rng=prefix(source,(9,9,10,9,1),PcMiscastRollProof)
        step=rows[-1];proof=raw(step)
        self.assertEqual(rng.calls,5)
        self.assertEqual(proof.familiar_reroll.reroll.original.roll_values,(10,9))
        self.assertEqual(proof.result.roll_values,(1,9))
        self.assertEqual(proof.familiar_reroll.source.component,step.source.familiars[0])
        self.assertEqual(proof.result.state.miscast_dice,2)
        self.assertEqual(replace(step.state),step.state)
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(step.state,step.proof)
        forged=deepcopy(step.proof)
        object.__setattr__(forged.proof.familiar_reroll.reroll,'replacement',2)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(step.source,forged)

    def test_native_choice_can_replace_any_die_or_decline_without_an_extra_draw(self):
        source=add_familiar(magic_scenario(reason=2),'pc1')
        rows,_=prefix(source,(9,9,10,9,1),PcMiscastRollProof)
        before=rows[-1].source;original=raw(rows[-1]).familiar_reroll.reroll.original
        declined_rng=PrefixDice(())
        declined=complete_pc_miscast_roll(before,original,None,declined_rng)
        self.assertEqual(declined.result,original);self.assertEqual(declined_rng.calls,0)
        chosen=complete_pc_miscast_roll(before,original,1,PrefixDice((10,)))
        self.assertEqual(chosen.result.roll_values,(10,10))
        changed=complete_pc_melee_step(before,chosen)
        self.assertNotEqual(changed.state.magic_pending.tasks,rows[-1].state.magic_pending.tasks)
        self.assertEqual(PcMeleeStep(deepcopy(changed.source),deepcopy(changed.proof)).state,changed.state)

    def test_enemy_and_ally_miscasts_use_the_same_real_familiar_without_fate(self):
        for ally,actor in ((False,'minion1'),(True,'ally:mage')):
            with self.subTest(ally=ally):
                source=add_familiar(npc_magic_scene(ally=ally),actor)
                rows,_=prefix(source,(9,)*100,PcMiscastRollProof)
                step=rows[-1];proof=raw(step)
                self.assertEqual(proof.actor_id,actor)
                self.assertEqual(proof.familiar_reroll.source.owner_id,actor)
                self.assertIsNotNone(proof.familiar_reroll.source.component)
                self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)

    def test_actual_countercasting_prepares_poison_before_pool_and_never_grants_maintaining_bonus(self):
        source=add_familiar(counter_scene(enemies=1),'minion1',(E.POISON_TONGUE,))
        rows,_=prefix(source,(1,1,1,1,10,10,10),PcCountercastingProof)
        step=rows[-1];proof=raw(step)
        self.assertEqual(tuple(mod.amount for mod in proof.request.test.dice_modifiers
            if mod.rule_id==POISON_TONGUE_RULE_ID),(1,))
        self.assertEqual(proof.result.test.trace.rolled_dice,4)
        self.assertIsNone(proof.glorious);self.assertIsNone(proof.fate_decline)
        for purpose in (MagicWillpowerPurpose.DISPELLING,MagicWillpowerPurpose.MAINTAINING):
            test=actor_willpower_test(step.source,'minion1','actual:'+purpose.value,magical_purpose=purpose)
            self.assertEqual(any(mod.rule_id==POISON_TONGUE_RULE_ID for mod in test.dice_modifiers),
                purpose is MagicWillpowerPurpose.DISPELLING)
        self.assertEqual(pc_familiar_magic_source(step.source,'minion1').component,step.source.familiars[0])

    def test_countercasting_miscast_uses_the_same_original_then_one_replacement_window(self):
        source=add_familiar(counter_scene(enemies=1),'minion1',(E.CHAOS_SINK,))
        rows,rng=prefix(source,(1,1,1,9,9,9,10,9,8,1),PcMiscastRollProof)
        step=rows[-1];proof=raw(step)
        self.assertEqual(proof.actor_id,'minion1')
        self.assertEqual(proof.familiar_reroll.reroll.original.roll_values,(10,9,8))
        self.assertEqual(proof.result.roll_values,(1,9,8))
        self.assertEqual(rng.calls,10)
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)

    def test_ongoing_maintenance_miscast_rerolls_without_poison_bonus_to_maintaining(self):
        from tests.integration.test_ongoing_dispelling_native import scene
        from towr.domain.pc_ongoing_spell_models import PcOngoingMaintenanceProof
        source=add_familiar(scene(),'minion1')
        rows,_=prefix(source,(*((1,)*5),9,9,9,10,9,8,1),PcMiscastRollProof,'minion1')
        maintenance=next(raw(step) for step in rows if type(raw(step)) is PcOngoingMaintenanceProof)
        self.assertFalse(any(mod.rule_id==POISON_TONGUE_RULE_ID for mod in maintenance.result.source.test.dice_modifiers))
        proof=raw(rows[-1])
        self.assertEqual(proof.familiar_reroll.reroll.original.roll_values,(10,9,8))
        self.assertEqual(proof.result.roll_values,(1,9,8))
        self.assertEqual(PcMeleeStep(deepcopy(rows[-1].source),deepcopy(rows[-1].proof)).state,rows[-1].state)

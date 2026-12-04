"""Actual shared-loop retreats retain their attack source, Condition and replay."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_frightening_models import FRIGHTENING_RULE_ID
from towr.domain.pc_give_ground_models import PcAfterGiveGroundProof,PcGiveGroundProof
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,PcAttackProof
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step


class Ones:
    def randint(self,low,high):
        if (low,high)!=(1,10):raise AssertionError('only actual d10 Tests expected')
        return 1


def raw(step):return step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof


def source(*,role='pc',frightening_first=False,fearsome_target=False):
    base=automatic_source(pc_count=2 if role=='pc' else 1,enemy_count=1,rounds=1)
    talent=paid_talent(TalentId.FRIGHTENING)
    if role=='enemy':
        party=tuple(replace(row,pc=replace(row.pc,weapon_skill=1,melee=2,strength=1,
            toughness=20,agility=1,defence=2,athletics=2)) for row in base.party)
        enemy=replace(npc(),weapon_skill=6,melee=6,strength=1,toughness=20,
            agility=6,athletics=6,defence=6,talents=(talent,)).participant('minion1')
    else:
        party=tuple(replace(row,pc=replace(row.pc,weapon_skill=6,melee=6,strength=1,toughness=20),
            talents=(talent,) if role=='pc' and index==(0 if frightening_first else 1) else ())
            for index,row in enumerate(base.party))
        enemy=replace(npc(),weapon_skill=1,melee=2,strength=1,toughness=20,
            agility=1,athletics=2,defence=2,mount=CombatMount.DEMIGRYPH if fearsome_target else None,
            rider_kind=RiderKind.HUMAN if fearsome_target else None).participant('minion1')
    allies=()
    decisions=()
    if role=='ally':
        ally=replace(npc(),weapon_skill=6,melee=6,strength=1,toughness=20,
            talents=(talent,)).participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        allies=(ally,)
        decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),
            MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True))
    return replace(base,party=party,enemies=(enemy,),npc_allies=allies,npc_defeat_decisions=decisions,
        enemy_target_priority=tuple(row.actor_id for row in (*party,*(ally.state for ally in allies))),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG),
        facts=replace(base.facts,can_leave_zone=True,unmounted=not fearsome_target,outnumbering_bonus_approved=False))


class _Reached(Exception):pass


def prefix(description,rng,*,after_condition=True):
    rows=[]
    kind=PcAfterGiveGroundProof if after_condition else PcGiveGroundProof
    def consume(before,proof):
        step=complete_pc_melee_step(before,proof);rows.append(step)
        if type(raw(step)) is kind:raise _Reached
        return step.state
    def terminal(state,stop):raise AssertionError(('expected actual retreat',stop,
        [(type(raw(row)).__name__,getattr(raw(row),'actor_id',None)) for row in rows]))
    try:_run_pc_melee_loop(prepare_pc_melee_state(description),rng,consume,terminal)
    except _Reached:return rows
    raise AssertionError('shared loop did not produce the actual requested retreat')


class FrighteningNativeTests(TestCase):
    def test_pc_and_allied_npc_apply_broken_only_after_their_actual_retreat(self):
        for role in ('pc','ally'):
            with self.subTest(role=role):
                rows=prefix(source(role=role),Ones());step=rows[-1];proof=raw(step)
                self.assertEqual(proof.request.rule_id,FRIGHTENING_RULE_ID)
                self.assertFalse(proof.previous.conditions.has(Condition.BROKEN))
                self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.BROKEN))
                retreat=next(row for row in reversed(rows[:-1]) if type(raw(row)) is PcGiveGroundProof)
                self.assertFalse(retreat.state.enemy('minion1').state.injury.conditions.has(Condition.BROKEN))
                self.assertEqual(step.state.round_state,retreat.state.round_state)
                self.assertEqual(step.state.battlefield,retreat.state.battlefield)
                self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
                with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(step.state,step.proof)

    def test_enemy_source_breaks_actual_pc_after_miss_then_repeated_stagger(self):
        from itertools import chain,repeat
        rows=prefix(source(role='enemy'),SequenceRandom(chain((10,),repeat(1))))
        step=rows[-1];proof=raw(step)
        self.assertEqual(proof.actor_id,'pc1')
        self.assertTrue(step.state.participant('pc1').injury.conditions.has(Condition.BROKEN))
        self.assertEqual(proof.attack.request.actor_id,'minion1')
        self.assertFalse(hasattr(step.state.enemy('minion1').state,'fate'))
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)

    def test_actual_unarmed_brawn_attack_reuses_the_same_retreat_condition_owner(self):
        from towr.domain.pc_melee_models import PcMeleeWeapon
        from towr.domain.test_models import Skill
        description=source()
        actor=description.party[1]
        actor=replace(actor,pc=replace(actor.pc,weapon=PcMeleeWeapon.UNARMED,strength=6,brawn=6),
            initial_weapon_hand=None,combat_equipment=())
        description=replace(description,party=(description.party[0],actor))
        rows=prefix(description,Ones());step=rows[-1];proof=raw(step)
        self.assertIs(proof.attack.weapon_intent.attack_skill,Skill.BRAWN)
        self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.BROKEN))
        self.assertEqual(proof.request.rule_id,FRIGHTENING_RULE_ID)
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)

    def test_fearsome_target_and_an_earlier_non_retreat_attack_do_not_trigger_frightening(self):
        for options in (dict(fearsome_target=True),dict(frightening_first=True)):
            with self.subTest(options=options):
                rows=prefix(source(**options),Ones(),after_condition=False)
                step=rows[-1]
                self.assertFalse(step.state.enemy('minion1').state.injury.conditions.has(Condition.BROKEN))
                self.assertFalse(any(getattr(pending,'rule_id',None)==FRIGHTENING_RULE_ID for pending in step.state.pending))
                if options.get('frightening_first'):
                    first=next(row for row in rows if type(raw(row)) is PcAttackProof)
                    self.assertTrue(any(effect.rule_id==FRIGHTENING_RULE_ID
                        for effect in raw(first).request.kernel_request.attack.secondary_effects))
                self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)

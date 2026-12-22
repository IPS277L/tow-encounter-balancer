"""Actual arriving monster abilities and full C55 source admission."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_daemon_rift_native import daemon_scene,DAEMON_ROLL,BattleDice,DAEMON,effects
from tests.support.magic_weapon_battles import run_native
from tests.unit.test_faith_reinforcement_json import spec,parse,validator
from towr.adapters._faith_reinforcement_json import reinforcements_document
from towr.domain.book_brute_sources import skin_wolf_creature_source,dragon_ogre_creature_source
from towr.domain.book_monstrosity_sources import giant_creature_source,ghorgon_creature_source
from towr.domain.condition_models import Condition
from towr.domain.faith_creature_source_models import CreatureCharacteristics
from towr.domain.giant_models import GiantAttackRow
from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
from towr.domain.pc_giant_models import PcGiantRollProof
from towr.domain.pc_gullet_models import PcGulletCaptureProof
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
from towr.domain.pc_quickening_storm_models import PcQuickeningStormActivationProof,PcQuickeningStormCleanupProof
from towr.domain.pc_warped_form_models import PcWarpedFormActivationProof,PcWarpedFormProfileProof
from towr.domain.minion_defeat_models import NpcDefeatDisposition


def event(step):
    return pc_melee_proof_event(step.proof)


class ArrivedMonsterAbilityTests(TestCase):
    def test_exact_book_cards_roundtrip_and_bad_printed_giant_row_rejected(self):
        giant=giant_creature_source('gm:giant',size=2)
        ghorgon=ghorgon_creature_source('gm:ghorgon',size=2)
        wolf=skin_wolf_creature_source('gm:wolf')
        self.assertEqual(giant.characteristics,CreatureCharacteristics(3,1,6,6,2,3,2,1))
        self.assertEqual(ghorgon.characteristics,CreatureCharacteristics(4,0,6,6,4,3,4,2))
        self.assertEqual(wolf.characteristics,CreatureCharacteristics(5,0,4,4,4,4,2,1))
        for card,expected in ((giant,((6,5),(2,3),(6,5),(3,3),(6,5))),
                (ghorgon,((4,4),(6,4),(3,4))),(wolf,((5,3),))):
            self.assertEqual(tuple((row.test_profile.dice,row.test_profile.threshold)
                for row in card.definition.attacks),expected)
        values=tuple(spec(identifier=f'card:{index}',npc=card)
            for index,card in enumerate((giant,ghorgon,wolf)))
        wire=reinforcements_document(values)
        validator().validate(wire)
        self.assertEqual(parse(json.loads(json.dumps(wire))),values)
        first,*others=giant.definition.attacks
        bad=replace(first,test_profile=replace(first.test_profile,dice=7))
        with self.assertRaisesRegex(ValueError,'complete printed attack table'):
            replace(giant,definition=replace(giant.definition,attacks=(bad,*others)))

    def test_real_arriving_giant_table_and_independent_stomp(self):
        card=giant_creature_source('gm:giant',size=2)
        result=run_native(self,daemon_scene(npc=card),BattleDice(DAEMON_ROLL,follow_up=1))
        actor=effects(result,DAEMON)[0].proof.result.actor_id
        roll=next(event(step) for step in result.steps if type(event(step)) is PcGiantRollProof)
        primary=next(event(step) for step in result.steps if type(event(step)) is PcAttackProof
            and event(step).request.actor_id==actor)
        stomp=next(event(step) for step in result.steps if type(event(step)) is PcImmediateStrikeProof
            and event(step).request.actor_id==actor)
        self.assertIs(roll.row,GiantAttackRow.HEADBUTT)
        self.assertEqual(roll.actor_id,actor)
        self.assertEqual(primary.weapon_intent.natural_attack,card.definition.attacks[0])
        self.assertEqual(stomp.weapon_intent.natural_attack,card.definition.attacks[-1])

    def test_real_arriving_ghorgon_three_paid_series_attacks_and_capture(self):
        card=ghorgon_creature_source('gm:ghorgon',size=2)
        result=run_native(self,daemon_scene(npc=card),BattleDice(DAEMON_ROLL,follow_up=1))
        actor=effects(result,DAEMON)[0].proof.result.actor_id
        attacks=tuple(event(step) for step in result.steps if type(event(step)) in (PcAttackProof,PcImmediateStrikeProof)
            and event(step).request.actor_id==actor)
        self.assertEqual(tuple(row.weapon_intent.natural_attack for row in attacks),card.definition.attacks)
        capture=next(event(step) for step in result.steps if type(event(step)) is PcGulletCaptureProof)
        self.assertEqual((capture.captor_id,capture.actor_id,capture.attack_id),(actor,'pc1',attacks[-1].request.id))

    def test_arrived_dragon_ogre_actual_charge_wave_and_daemon_specific_defeat(self):
        source=daemon_scene(npc=dragon_ogre_creature_source('gm:ogre'))
        fact,=source.battlefield.daemon_rifts
        source=replace(source,battlefield=replace(source.battlefield,daemon_rifts=(replace(fact,zone=1,close_actor_ids=()),)))
        result=run_native(self,source,BattleDice(DAEMON_ROLL,follow_up=1))
        actor=effects(result,DAEMON)[0].proof.result.actor_id
        wave=next(event(step) for step in result.steps if type(event(step)) is PcQuickeningStormActivationProof)
        ack=next(event(step) for step in result.steps if type(event(step)) is PcWarpedFormProfileProof)
        cleanup=next(event(step) for step in result.steps if type(event(step)) is PcQuickeningStormCleanupProof)
        self.assertEqual(wave.actor_id,actor)
        self.assertEqual(wave.target_ids,('pc1','minion1'))
        self.assertTrue(ack.source.defeated)
        self.assertEqual((ack.decision.attacker_id,ack.decision.target_id),(actor,'minion1'))
        self.assertIs(ack.decision.disposition,NpcDefeatDisposition.KNOCKED_OUT)
        self.assertIsNone(ack.defeat_source)
        self.assertEqual(cleanup.actor_id,actor)
        self.assertFalse(cleanup.injury.conditions.has(Condition.STAGGERED))

    def test_arrived_skin_wolf_actual_nonfire_heal_preserves_accepted_wound_bank(self):
        source=daemon_scene(rounds=3,npc=skin_wolf_creature_source('gm:wolf'))
        result=run_native(self,source,BattleDice(DAEMON_ROLL,follow_up=1))
        actor=effects(result,DAEMON)[0].proof.result.actor_id
        rages=tuple(event(step) for step in result.steps if type(event(step)) is PcNpcBloodRageProof)
        heals=tuple(step for step in result.steps if type(event(step)) is PcWarpedFormActivationProof)
        self.assertTrue(rages)
        heal,=heals
        self.assertEqual(event(heal).actor_id,actor)
        self.assertEqual(event(heal).previous_injury.wounds-event(heal).injury.wounds,1)
        self.assertFalse(event(heal).previous_injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(event(heal).injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(heal.source.round_state,heal.state.round_state)

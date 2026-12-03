"""PG75 physical Familiar effects compose with real equipment and body guards."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_tactics_fixtures import automatic_source
from tests.unit.test_familiar_models import familiar_talent
from tests.unit.test_pc_npc_shield import view
from tests.unit.test_pc_npc_resilience import selected_reload_drop
from towr.domain.attack_models import ResilienceProfile
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind
from towr.domain.familiar_models import FamiliarFacts,FamiliarPresence
from towr.domain.pc_battlefield_movement_models import pc_battlefield_allows_outnumbering
from towr.domain.pc_familiar_models import initial_pc_familiars
from towr.domain.pc_familiar_resilience_models import (
    PcFamiliarResilienceWitness,pc_familiar_resilience,initial_familiar_resilience_snapshots,
    refresh_pc_familiar_resilience,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_mount_models import CombatMount,PcMountedState
from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
from towr.domain.pc_npc_resilience_models import npc_current_resilience
from towr.domain.pc_shield_models import pc_shield_resilience
from towr.domain.talent_catalog import FamiliarEffect as E
from towr.domain.turn_models import CombatSide


def battle_familiar(actor,effect=E.ARMOURED):
    return FamiliarBattleSource(FamiliarFacts('familiar:'+actor,'gm:'+actor,True,
        FamiliarPresence.MANIFESTED,True,effect is E.COMBATANT),
        FamiliarLocation(FamiliarLocationKind.BESIDE_OWNER))


def add_pc_familiar(source,actor,effect=E.ARMOURED):
    return replace(source,party=tuple(replace(row,talents=(*row.talents,familiar_talent(effect)),
        familiar=battle_familiar(actor,effect)) if row.actor_id==actor else row for row in source.party))


def npc_view(*,effect=E.ARMOURED,mount=None):
    state=view(mount=mount)
    original=state.source.enemies[0]
    component=replace(original.definition.generated_components,
        talents=(familiar_talent(effect),),familiar=battle_familiar('enemy',effect))
    initial=component.participant('enemy')
    state.source.enemies=(initial,);state.source.npc_sources=(initial,)
    state.source.enemy=lambda actor:initial
    state.source.party=()
    state.familiars=initial_pc_familiars(state.source,state.battlefield)
    current=state.enemies[0]
    state.enemies=(replace(current,definition=initial.definition),)
    current=state.enemies[0]
    state.enemies=(replace(current,state=replace(current.state,current_resilience=npc_current_resilience(state,'enemy'))),)
    return state


class FamiliarProtectionTests(TestCase):
    def test_pc_non_armour_protection_is_actual_nearby_source_not_an_armour_item(self):
        source=add_pc_familiar(automatic_source(pc_count=1),'pc1')
        state=prepare_pc_melee_state(source)
        ordinary=prepare_pc_melee_state(automatic_source(pc_count=1))
        before=pc_shield_resilience(ordinary,'pc1')
        protection=pc_shield_resilience(state,'pc1')
        self.assertEqual(protection.total,before.total+1)
        self.assertEqual(protection.without_armour,before.without_armour+1)
        self.assertEqual(protection.is_armoured,before.is_armoured)
        actual=state.familiars[0]
        dead=replace(actual,facts=replace(actual.facts,alive=False,nearby_confirmed=False,participation_confirmed=False))
        # A query-only projected view: the canonical journal owns the actual death.
        query=SimpleNamespace(familiars=(dead,))
        self.assertEqual(pc_familiar_resilience(query,'pc1',before),before)
        far=replace(actual,facts=replace(actual.facts,nearby_confirmed=False))
        self.assertEqual(pc_familiar_resilience(SimpleNamespace(familiars=(far,)),'pc1',before),before)

    def test_npc_shield_proof_keeps_distinct_canonical_familiar_source_and_mount(self):
        state=npc_view(mount=CombatMount.HORSE)
        proof=selected_reload_drop(state)
        self.assertIsNone(proof.prayer_resilience)
        self.assertIsInstance(proof.familiar_resilience,PcFamiliarResilienceWitness)
        self.assertEqual(proof.familiar_resilience.familiar,state.familiars[0])
        self.assertEqual(proof.enemy.state.current_resilience.total,
            proof.previous_enemy.state.current_resilience.total-1)
        self.assertEqual(proof.enemy.state.current_resilience.non_armour_bonus,1)
        self.assertEqual(replace(deepcopy(proof)),proof)
        with self.assertRaises((TypeError,ValueError)):
            replace(proof,familiar_resilience=None)
        foreign=replace(proof.familiar_resilience.familiar,owner_id='foreign')
        with self.assertRaises((TypeError,ValueError)):
            replace(proof,familiar_resilience=PcFamiliarResilienceWitness(foreign))
        forged=deepcopy(proof.familiar_resilience)
        object.__setattr__(forged.familiar.facts,'alive',1)
        with self.assertRaises((TypeError,ValueError)):
            replace(proof,familiar_resilience=forged)

    def test_initial_npc_bonus_is_once_and_immutable_definition_does_not_change(self):
        state=npc_view()
        initial=initial_pc_npc_weapon_inventories(state.source)
        enhanced=initial_familiar_resilience_snapshots(state.source,initial,state.familiars)
        self.assertEqual(enhanced[0].definition,initial[0].definition)
        self.assertEqual(enhanced[0].state.current_resilience.total,initial[0].state.current_resilience.total+1)
        self.assertEqual(initial_familiar_resilience_snapshots(state.source,initial,state.familiars),enhanced)
        with self.assertRaisesRegex(ValueError,'unmodified'):
            initial_familiar_resilience_snapshots(state.source,enhanced,state.familiars)

    def test_initial_npc_protection_rejects_later_gm_facts_even_with_same_immutable_source(self):
        state=npc_view()
        initial=initial_pc_npc_weapon_inventories(state.source)
        actual=state.familiars[0]
        later=(replace(actual,facts=replace(actual.facts,nearby_confirmed=False)),
            replace(actual,speech_confirmed=not actual.speech_confirmed),
            replace(actual,readable_grimoire_confirmed=not actual.readable_grimoire_confirmed))
        for current in later:
            with self.subTest(current=current),self.assertRaisesRegex(ValueError,'later runtime facts'):
                initial_familiar_resilience_snapshots(state.source,initial,(current,))

    def test_npc_rebuild_preserves_shield_mount_and_removes_only_dead_familiar_bonus(self):
        state=npc_view(mount=CombatMount.HORSE)
        actual=state.familiars[0]
        old=state.enemy('enemy').state.current_resilience
        dead=replace(actual,facts=replace(actual.facts,alive=False,nearby_confirmed=False,participation_confirmed=False))
        updates=dict(familiars=(dead,))
        refresh_pc_familiar_resilience(state,updates)
        self.assertEqual(updates['enemies'][0].state.current_resilience.total,old.total-1)
        self.assertEqual(updates['enemies'][0].state.current_resilience.non_armour_bonus,0)
        # Repeated recomposition derives from actual equipment, never the old number.
        refresh_pc_familiar_resilience(state,updates)
        self.assertEqual(updates['enemies'][0].state.current_resilience.total,old.total-1)
        updates=dict(mounts=(PcMountedState('enemy',CombatMount.HORSE,False),))
        refresh_pc_familiar_resilience(state,updates)
        self.assertEqual(updates['enemies'][0].state.current_resilience.total,old.total-1)
        self.assertEqual(updates['enemies'][0].state.current_resilience.non_armour_bonus,1)

    def test_oaken_shield_and_armour_bane_keep_the_independent_familiar_source(self):
        from tests.integration.test_ongoing_dispelling_native import ward
        from tests.unit.test_armour_bane_equipment import application
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_resilience_from_sources
        from towr.domain.pc_npc_shield_models import _with_shield
        from towr.domain.pc_npc_resilience_models import npc_base_equipment_resilience
        from towr.domain.pc_armour_bane_models import armour_bane_resilience_from_sources
        state=npc_view(mount=CombatMount.HORSE)
        spell=ward(state.source,caster='enemy',accessible=())
        familiar=PcFamiliarResilienceWitness(state.familiars[0])
        physical=npc_base_equipment_resilience(state,'enemy')
        raw=familiar.apply(ongoing_armour_resilience_from_sources(physical,(spell,),worn=False))
        bane=(application(raw,target='enemy'),)
        enemy=replace(state.enemy('enemy'),state=replace(state.enemy('enemy').state,
            current_resilience=armour_bane_resilience_from_sources(raw,bane)))
        result=_with_shield(enemy,False,mount_source=state.mounts[0],armour_bane_sources=bane,
            ongoing_armour_sources=(spell,),familiar_resilience=familiar)
        self.assertEqual(result.state.current_resilience.total,raw.total-2)
        self.assertEqual(result.state.current_resilience.without_armour,physical.toughness)
        dead=replace(familiar.familiar,facts=replace(familiar.familiar.facts,alive=False,
            nearby_confirmed=False,participation_confirmed=False))
        raw_dead=ongoing_armour_resilience_from_sources(physical,(spell,),worn=False)
        lowered=replace(enemy,state=replace(enemy.state,
            current_resilience=armour_bane_resilience_from_sources(raw_dead,bane)))
        after=_with_shield(lowered,False,mount_source=state.mounts[0],armour_bane_sources=bane,
            ongoing_armour_sources=(spell,),familiar_resilience=PcFamiliarResilienceWitness(dead))
        self.assertEqual(after.state.current_resilience.total,result.state.current_resilience.total-1)

    def test_generated_ally_and_enemy_combatants_use_their_own_current_side(self):
        from tests.integration.test_c42_prayer_armour_bane_equipment import scene
        source=scene()
        def enhanced(row):
            actor=row.state.actor_id
            component=replace(row.definition.generated_components,
                talents=(familiar_talent(E.COMBATANT),),familiar=battle_familiar(actor,E.COMBATANT))
            return component.participant(actor,side=row.state.side)
        enemy=enhanced(source.enemies[0])
        source=replace(source,enemies=(enemy,))
        state=prepare_pc_melee_state(source)
        # PC + ally versus enemy weighted two: the actual Zone is tied.
        self.assertFalse(pc_battlefield_allows_outnumbering(state,'pc'))
        self.assertFalse(pc_battlefield_allows_outnumbering(state,enemy.state.actor_id))
        source=replace(source,npc_allies=(enhanced(source.npc_allies[0]),))
        state=prepare_pc_melee_state(source)
        self.assertTrue(pc_battlefield_allows_outnumbering(state,'ally'))
        self.assertFalse(pc_battlefield_allows_outnumbering(state,enemy.state.actor_id))

    def test_combatant_weights_actual_owner_instead_of_inserting_an_actor(self):
        source=add_pc_familiar(automatic_source(pc_count=1),'pc1',E.COMBATANT)
        state=prepare_pc_melee_state(source)
        self.assertEqual(len(state.round_state.participants),2)
        self.assertTrue(pc_battlefield_allows_outnumbering(state,'pc1'))
        self.assertFalse(pc_battlefield_allows_outnumbering(state,state.enemies[0].state.actor_id))
        actual=state.familiars[0]
        absent=replace(actual,facts=replace(actual.facts,participation_confirmed=False))
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        query=MorrPhysicalView(state,dict(familiars=(absent,)))
        self.assertFalse(pc_battlefield_allows_outnumbering(query,'pc1'))

    def test_combatant_does_not_restore_defenceless_or_other_zone_eligibility(self):
        source=add_pc_familiar(automatic_source(pc_count=1),'pc1',E.COMBATANT)
        state=prepare_pc_melee_state(source)
        from towr.domain.injury_models import CharacterInjuryState
        with patch('towr.domain.pc_actor_models.pc_actor_injury',side_effect=lambda frame,actor:
                CharacterInjuryState(conditions=ConditionState(frozenset((Condition.DEFENCELESS,))))
                    if actor=='pc1' else frame.enemy(actor).state.injury):
            self.assertFalse(pc_battlefield_allows_outnumbering(state,'pc1'))
        # Numeric side membership comes from the actual original bodies as before.
        self.assertIs(state.enemies[0].state.side,CombatSide.OPPOSITION)

"""PG190 W12 charges the actual reading hand, not another healthy hand."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_grimoire import source,started
from tests.unit.test_c24_medical_equipment import view
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.injury_models import (CharacterInjuryState,WoundRecord,WoundEntryId,
    WoundRestriction,WoundRestrictionEffect,WoundEffectDuration)
from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_magic_actor_models import actor_magic_hand,actor_magic_state,actor_willpower_test
from towr.domain.pc_grimoire_models import casting_used_hands
from towr.domain.pc_casting_intent_models import prepare_casting_intent
from towr.domain.pc_magic_models import casting_test_actor_updates
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation


def smashed_right(state,actor='pc1',*,treated=False):
    """Explicit preparation-only anatomy; not an invented native Wound journal."""
    record=WoundRecord(1,WoundEntryId.SMASHED_HAND,12,(10,2),treated=treated,effect_resolved=True)
    injury=CharacterInjuryState((record,),ConditionState(),() if treated else (
        WoundRestrictionEffect(1,WoundRestriction.USING_INJURED_HAND_CAUSES_CRITICAL,
            WoundEffectDuration.UNTIL_TREATED),))
    facts=(PcBodyFact(PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.RIGHT),)
    if actor in state.source.pc_activation_order:
        return view(state,party=tuple(replace(row,injury=injury,body_facts=facts)
            if row.actor_id==actor else row for row in state.party))
    return view(state,enemies=tuple(replace(row,state=replace(row.state,injury=injury))
            if row.state.actor_id==actor else row for row in state.enemies),
        npc_champions=tuple(replace(row,body_facts=facts) if row.actor_id==actor else row
            for row in state.npc_champions))


def intent(state,actor):
    return prepare_casting_intent(state,actor,'elementalism',
        actor_willpower_test(state,actor,'actual:casting-test',casting=True))[0]


class GrimoireHandUseTests(TestCase):
    def test_own_and_foreign_reading_charge_injured_book_hand_despite_healthy_casting_hand(self):
        for own in (True,False):
            with self.subTest(own=own):
                state=smashed_right(started(source(own=own)))
                self.assertIs(actor_magic_hand(state,'pc1'),PcWeaponHand.LEFT)
                committed=intent(state,'pc1')
                self.assertIs(committed.spell_id,PcSpellId.LIGHTNING_BLAST)
                self.assertEqual(casting_used_hands(state,'pc1',committed),(WeaponGrip.LEFT,WeaponGrip.RIGHT))
                updates=casting_test_actor_updates(state,'pc1',actor_magic_state(state,'pc1'),
                    state.participant('pc1').fate,intent=committed)
                self.assertTrue(updates['party'][0].injury.conditions.has(Condition.CRITICALLY_INJURED))
                self.assertEqual(updates['party'][0].injury.wounds,state.participant('pc1').injury.wounds)

    def test_memorised_alternative_and_familiar_held_book_do_not_use_owners_injured_book_hand(self):
        from towr.domain.test_models import TestQuality
        scene=source(own=False)
        member=scene.party[0]
        member=replace(member,wizard=replace(member.wizard,memorised_spells=(PcSpellId.LIGHTNING_BLAST,),
            grimoire=replace(member.wizard.grimoire,spells=(PcSpellId.FIRE_BREATH,))))
        memory=smashed_right(started(replace(scene,party=(member,))))
        request=actor_willpower_test(memory,'pc1','actual:memory',casting=True)
        committed,prepared=prepare_casting_intent(memory,'pc1','elementalism',request)
        self.assertIs(committed.spell_id,PcSpellId.LIGHTNING_BLAST)
        self.assertFalse(any(row.quality is TestQuality.GRIM for row in prepared.quality_modifiers))
        bookrest=smashed_right(started(source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True)))
        for state,selected in ((memory,committed),(bookrest,intent(bookrest,'pc1'))):
            with self.subTest(state=state):
                self.assertEqual(casting_used_hands(state,'pc1',selected),(WeaponGrip.LEFT,))
                updates=casting_test_actor_updates(state,'pc1',actor_magic_state(state,'pc1'),
                    state.participant('pc1').fate,intent=selected)
                self.assertFalse(updates['party'][0].injury.conditions.has(Condition.CRITICALLY_INJURED))

    def test_treated_book_hand_and_actual_champion_use_the_same_hand_rule(self):
        treated=smashed_right(started(source()),treated=True)
        updates=casting_test_actor_updates(treated,'pc1',actor_magic_state(treated,'pc1'),
            treated.participant('pc1').fate,intent=intent(treated,'pc1'))
        self.assertFalse(updates['party'][0].injury.conditions.has(Condition.CRITICALLY_INJURED))
        from tests.integration.test_c26_npc_magic_native import scene
        from tests.unit.test_grimoire_physical import book
        from towr.domain.grimoire_models import GrimoireSource
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        scenario=scene(champion=True)
        component=scenario.enemies[0].definition.generated_components
        component=replace(component,tools=(replace(book(location=WeaponItemLocation.HELD),initial_grip=WeaponGrip.RIGHT),),
            wizard=replace(component.wizard,memorised_spells=(),
                grimoire=GrimoireSource('book',(PcSpellId.LIGHTNING_BLAST,),True,True)))
        state=smashed_right(prepare_pc_melee_state(replace(scenario,enemies=(component.participant('minion1'),))),'minion1')
        self.assertIs(actor_magic_hand(state,'minion1'),PcWeaponHand.LEFT)
        updates=casting_test_actor_updates(state,'minion1',actor_magic_state(state,'minion1'),None,
            intent=intent(state,'minion1'))
        self.assertTrue(updates['enemies'][0].state.injury.conditions.has(Condition.CRITICALLY_INJURED))


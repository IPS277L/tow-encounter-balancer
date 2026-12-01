"""Native preparation binds the actual target fact and current Faith source."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.faith_favour_models import MORR_DAMAGE_RULE_ID
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_faith_favour_models import pc_faith_weapon_damage
from towr.domain.weapon_use_models import build_weapon_use


def prepared(*facts,observed=True):
    description=source(held=True)
    member=description.party[0]
    member=replace(member,faith=replace(member.faith,strictures_observed=observed))
    context=replace(description.battlefield.faith_context,creatures=facts)
    state=prepare_pc_melee_state(replace(description,party=(member,),
        battlefield=replace(description.battlefield,faith_context=context)))
    inventory=state.participant('pc').weapon_inventory
    return state,build_weapon_use('pc',inventory,inventory.active_item_id)


class PcFaithFavourTests(TestCase):
    def test_explicit_undead_mind_is_already_an_undeath_fact_without_duplicate_fields(self):
        from towr.domain.faith_portal_scene_models import FaithPortalScene
        from towr.domain.faith_undead_prayer_models import FaithUndeadCreatureFact,UndeadMind
        state,_=prepared()
        context=state.source.battlefield.faith_context
        context=replace(context,portal_scene=FaithPortalScene(context.gm_confirmation_id,
            undead_minds=(FaithUndeadCreatureFact('gm:mind','minion1',UndeadMind.SENTIENT),)))
        state=prepare_pc_melee_state(replace(state.source,battlefield=replace(state.source.battlefield,faith_context=context)))
        inventory=state.participant('pc').weapon_inventory
        use=build_weapon_use('pc',inventory,inventory.active_item_id)
        self.assertEqual(context.creatures,())
        self.assertEqual(tuple((row.rule_id,row.amount) for row in pc_faith_weapon_damage(state,use,'minion1')),
            ((MORR_DAMAGE_RULE_ID,1),))

    def test_actual_target_controls_one_damage_bonus_without_blessing_the_weapon(self):
        for undead in (False,True):
            with self.subTest(undead=undead):
                state,use=prepared(FaithCreatureFact('minion1',undead))
                before=use.inventory
                modifiers=pc_faith_weapon_damage(state,use,'minion1')
                self.assertEqual(tuple((row.rule_id,row.amount) for row in modifiers),
                    ((MORR_DAMAGE_RULE_ID,1),) if undead else ())
                self.assertEqual(use.inventory,before)

    def test_unknown_target_is_not_classified_as_living(self):
        state,use=prepared(FaithCreatureFact('pc',True))
        with self.assertRaisesRegex(ValueError,'actual target creature fact'):
            pc_faith_weapon_damage(state,use,'minion1')

    def test_suspended_faith_and_unarmed_have_no_weapon_bonus(self):
        state,use=prepared(observed=False)
        self.assertEqual(pc_faith_weapon_damage(state,use,'minion1'),())
        state=prepare_pc_melee_state(source())
        use=build_weapon_use('pc',state.participant('pc').weapon_inventory,None)
        self.assertEqual(pc_faith_weapon_damage(state,use,'minion1'),())

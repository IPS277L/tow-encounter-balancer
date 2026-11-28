"""C32 pre-roll guards on prepared real sources, without replaying a battle."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.integration.test_ongoing_dispelling_native import scene
from tests.unit.test_c24_medical_equipment import view
from tests.unit.test_c24_medical_effective_consumers import _wounded_state
from towr.domain import talent_actor_models as admission
from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionMethod as Method
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.crushed_rib_test_models import CRUSHED_RIB_TEST_RULE_ID
from towr.domain.injury_models import (
    CharacterInjuryState,WoundRecord,WoundEntryId,WoundRestrictionEffect,
    WoundRestriction,WoundEffectDuration,
)
from towr.domain.pc_bound_object_models import _brawn,_hands_for,selected_bound_weapon_instance
from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_melee_models import PcWeaponHand,PcMeleePolicy
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_npc_champion_models import npc_champion_after_test
from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import TestQuality
from towr.domain.turn_models import CombatTurnStartRequest
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import start_combat_turn


def bound_source(*,champion=False):
    source=scene(pc_count=2 if not champion else 1)
    if champion:
        components=replace(source.enemies[0].definition.generated_components,
            brawn=4,endurance=4,injury_policy=TargetInjuryPolicy.CHAMPION)
        source=replace(source,enemies=(components.participant('minion1'),))
        actor='minion1'
        inventory=next(row.state.weapon_inventory for row in initial_pc_npc_weapon_inventories(source)
            if row.state.actor_id==actor)
    else:
        first=source.party[0]
        first=replace(first,pc=replace(first.pc,brawn=4),
            talents=tuple(value for value in first.talents if value.id is not TalentId.DISPELLER))
        source=replace(source,party=(first,*source.party[1:]))
        actor=first.actor_id
        inventory=initial_pc_weapon_inventory(first)
    unit=inventory.items[0]
    seed=PcBoundWeaponSeed(actor,unit.source_item_id,unit.unit_index,'gm:bound-guards',
        Method.BRAWN if champion else Method.OBVIOUS,1 if champion else None,1 if champion else 0)
    ongoing=replace(PcInitialSpellSeed.from_initial(source.ongoing_spells[0]),bound_object=seed)
    return replace(source,ongoing_spells=(ongoing.bind(source),))


class BoundActionGuardsTests(TestCase):
    def setUp(self):
        # Preparatory Dispeller integration keeps public Talent admission closed.
        for name in ('PC_EXECUTABLE_TALENTS','NPC_EXECUTABLE_TALENTS'):
            self.enterContext(patch.object(admission,name,getattr(admission,name)|{TalentId.DISPELLER}))

    def test_broken_owner_keeps_mandatory_behaviour_instead_of_new_destruction(self):
        state=initial_pc_melee_state(bound_source())
        clock=start_combat_turn(CombatTurnStartRequest('bound:guard-turn',state.round_state,'pc1')).state
        # This is a prepared phase probe; no synthetic native turn proof is claimed.
        state=replace(state,round_state=clock)
        self.assertEqual(selected_bound_weapon_instance(state),'ward0')
        member=state.participant('pc1')
        broken=replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.BROKEN)))
        ready=view(state,party=(broken,*state.party[1:]))
        self.assertIsNone(selected_bound_weapon_instance(ready))
        self.assertTrue(ready.participant('pc1').injury.conditions.has(Condition.BROKEN))

    def test_fixed_pc_policy_does_not_acquire_automatic_destruction(self):
        source=bound_source()
        first=replace(source.party[0],policy=PcMeleePolicy.ATTACK_OR_RECOVER_SELF,wizard=None,talents=())
        source=replace(source,party=(first,*source.party[1:]))
        state=initial_pc_melee_state(source)
        clock=start_combat_turn(CombatTurnStartRequest('bound:fixed-turn',state.round_state,'pc1')).state
        state=replace(state,round_state=clock)
        self.assertIsNone(selected_bound_weapon_instance(state))

    def test_champion_brawn_executes_next_test_grim_before_consuming_it_once(self):
        state=initial_pc_melee_state(bound_source(champion=True))
        enemy=state.enemy('minion1')
        penalty=WoundRestrictionEffect(1,WoundRestriction.NEXT_TEST_IS_GRIM,WoundEffectDuration.NEXT_TEST)
        injury=CharacterInjuryState((WoundRecord(1,WoundEntryId.CRUSHED_RIB,8,(8,),effect_resolved=True),),
            ConditionState(),(penalty,))
        before=view(state,enemies=(replace(enemy,state=replace(enemy.state,injury=injury)),))
        request=_brawn(before,'minion1','bound:brawn:with-rib')
        markers=tuple(value for value in request.quality_modifiers if value.rule_id==CRUSHED_RIB_TEST_RULE_ID)
        self.assertEqual(len(markers),1)
        self.assertIs(markers[0].quality,TestQuality.GRIM)
        actual=resolve_test(request,SequenceRandom([1]*20))
        self.assertIn(CRUSHED_RIB_TEST_RULE_ID,actual.trace.applied_rule_ids)
        after=npc_champion_after_test(before,'minion1',injury)
        self.assertNotIn(penalty,after.active_wound_effects)
        ready=view(state,enemies=(replace(enemy,state=replace(enemy.state,injury=after)),))
        next_test=_brawn(ready,'minion1','bound:brawn:next')
        self.assertFalse(any(value.rule_id==CRUSHED_RIB_TEST_RULE_ID for value in next_test.quality_modifiers))
        self.assertEqual(next_test.profile,request.profile)

    def test_healthy_hand_has_priority_over_usable_injured_hand(self):
        state=initial_pc_melee_state(bound_source())
        member=state.participant('pc1')
        injury=CharacterInjuryState((WoundRecord(1,WoundEntryId.SMASHED_HAND,12,(10,2),effect_resolved=True),),
            ConditionState(),(WoundRestrictionEffect(1,WoundRestriction.USING_INJURED_HAND_CAUSES_CRITICAL,
                WoundEffectDuration.UNTIL_HEALED),))
        member=replace(member,injury=injury,body_facts=(PcBodyFact(
            PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.LEFT),))
        ready=view(state,party=(member,*state.party[1:]))
        self.assertEqual(_hands_for(ready,'pc1',1),(WeaponGrip.RIGHT,))
        self.assertEqual(set(_hands_for(ready,'pc1',2)),{WeaponGrip.LEFT,WeaponGrip.RIGHT})
        self.assertEqual(_hands_for(ready,'pc1',0),())

    def test_zero_hand_gm_method_does_not_invent_anatomical_hands(self):
        state,_,patient,_=_wounded_state(permanent=True)
        self.assertEqual(_hands_for(state,patient,0),())
        self.assertIsNone(_hands_for(state,patient,1))
        self.assertIsNone(_hands_for(state,patient,2))

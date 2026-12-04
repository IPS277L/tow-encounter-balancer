"""PG76 uses the actual acquired source and actual Fearsome target capability."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition,EffectClassification
from towr.domain.pc_frightening_models import (
    FRIGHTENING_RULE_ID,pc_actor_fearsome,pc_frightening_attack_effects,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.pc_mount_models import CombatMount,RiderKind,pc_mounted_attack_effects,SKELETAL_STEED_FRIGHTENING_RULE_ID
from towr.domain.pc_npc_catalog import PcBookNpcProfile,create_pc_book_npc
from towr.domain.talent_catalog import TalentId
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide


def description(*,role='pc',target_mount=None):
    source=automatic_source(pc_count=1,enemy_count=1)
    source=replace(source,facts=replace(source.facts,can_leave_zone=True),battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG))
    talent=paid_talent(TalentId.FRIGHTENING)
    if role=='pc':
        source=replace(source,party=(replace(source.party[0],talents=(talent,)),))
        attacker,target='pc1','minion1'
    elif role=='enemy':
        enemy=replace(npc(),talents=(talent,)).participant('minion1')
        source=replace(source,enemies=(enemy,))
        attacker,target='minion1','pc1'
    elif role=='ally':
        ally=replace(npc(),talents=(talent,)).participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        source=replace(source,npc_allies=(ally,),enemy_target_priority=(*source.enemy_target_priority,'ally'),
            npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),
                MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True)))
        attacker,target='ally','minion1'
    else:raise AssertionError(role)
    if target_mount is not None:
        if target=='pc1':
            source=replace(source,facts=replace(source.facts,unmounted=False),party=(replace(source.party[0],mount=target_mount,
                rider_kind=RiderKind.HUMAN if target_mount in (CombatMount.DEMIGRYPH,CombatMount.GREAT_STAG) else None),))
        else:
            enemy=replace(npc(),mount=target_mount,
                rider_kind=RiderKind.HUMAN if target_mount in (CombatMount.DEMIGRYPH,CombatMount.GREAT_STAG) else None).participant(target)
            source=replace(source,facts=replace(source.facts,unmounted=False),enemies=(enemy,))
    return source,attacker,target


class FrighteningSourceTests(TestCase):
    def test_pc_enemy_and_allied_npc_share_conditional_melee_brawn_only_effect(self):
        for role in ('pc','ally','enemy'):
            source,actor,target=description(role=role);state=prepare_pc_melee_state(source)
            with self.subTest(role=role):
                for skill in (Skill.MELEE,Skill.BRAWN):
                    effect,=pc_frightening_attack_effects(state,actor,target,skill)
                    self.assertIs(effect.condition,Condition.BROKEN)
                    self.assertEqual(effect.rule_id,FRIGHTENING_RULE_ID)
                    self.assertIs(effect.classification,EffectClassification.PSYCHOLOGICAL)
                for skill in (Skill.SHOOTING,Skill.THROWING):
                    self.assertEqual(pc_frightening_attack_effects(state,actor,target,skill),())
                self.assertFalse(pc_actor_fearsome(state,actor))
                self.assertFalse(pc_actor_fearsome(state,target))

    def test_only_real_fearsome_mount_confers_immunity_not_another_frightening_source(self):
        for role in ('pc','enemy'):
            for mount in (CombatMount.DEMIGRYPH,CombatMount.GREAT_STAG,CombatMount.SKELETAL_STEED,CombatMount.HORSE):
                source,actor,target=description(role=role,target_mount=mount)
                state=prepare_pc_melee_state(source)
                with self.subTest(role=role,mount=mount):
                    fearsome=mount in (CombatMount.DEMIGRYPH,CombatMount.GREAT_STAG)
                    self.assertEqual(pc_actor_fearsome(state,target),fearsome)
                    self.assertEqual(bool(pc_frightening_attack_effects(state,actor,target,Skill.MELEE)),
                        not fearsome)
        source,actor,target=description(role='enemy')
        source=replace(source,party=(replace(source.party[0],talents=(paid_talent(TalentId.FRIGHTENING),)),))
        state=prepare_pc_melee_state(source)
        self.assertFalse(pc_actor_fearsome(state,target))
        self.assertTrue(pc_frightening_attack_effects(state,actor,target,Skill.BRAWN))

    def test_canonical_book_fearsome_requires_complete_source_not_merely_its_identity(self):
        source,actor,target=description()
        source=replace(source,battlefield=None,facts=replace(source.facts,can_leave_zone=False),party=(replace(source.party[0],policy=PcMeleePolicy.ATTACK_OR_RECOVER_SELF),))
        for profile in (PcBookNpcProfile.BEAR_SWEEPING_CLAWS,PcBookNpcProfile.GREAT_STAG,
                PcBookNpcProfile.IMPERIAL_OGRE_GREATHAMMER):
            creature=create_pc_book_npc(profile,target)
            state=prepare_pc_melee_state(replace(source,enemies=(creature,)))
            with self.subTest(profile=profile):
                self.assertTrue(pc_actor_fearsome(state,target))
                self.assertEqual(pc_frightening_attack_effects(state,actor,target,Skill.MELEE),())
        creature=create_pc_book_npc(PcBookNpcProfile.BEAR_SWEEPING_CLAWS,target)
        # A foreign descriptor cannot acquire a printed Ability by stealing
        # only the catalog's ID; here the changed source rule is unambiguous.
        forged=replace(creature,definition=replace(creature.definition,source_rule_id='authored:foreign'))
        from types import SimpleNamespace
        from unittest.mock import patch
        with patch('towr.domain.pc_actor_models.pc_actor_side',side_effect=lambda state,actor: CombatSide.PLAYERS_AND_ALLIES
                if actor=='pc1' else CombatSide.OPPOSITION),patch('towr.domain.pc_actor_models.pc_companion',return_value=None),patch(
                'towr.domain.pc_mount_models._active_mount',return_value=None),patch(
                'towr.domain.pc_summon_registry_models.pc_summon',return_value=None),patch(
                'towr.domain.pc_npc_source_registry.pc_npc_creature_source',return_value=None),patch(
                'towr.domain.pc_actor_models.pc_actor_npc_snapshot',return_value=forged):
            view=SimpleNamespace(source=SimpleNamespace(pc_activation_order=('pc1',)))
            self.assertFalse(pc_actor_fearsome(view,target))

    def test_skeletal_steed_uses_same_actual_fearsome_immunity_without_becoming_fearsome(self):
        source,actor,target=description(target_mount=CombatMount.DEMIGRYPH)
        source=replace(source,party=(replace(source.party[0],talents=(),mount=CombatMount.SKELETAL_STEED),))
        state=prepare_pc_melee_state(source)
        self.assertFalse(pc_actor_fearsome(state,actor))
        self.assertEqual(pc_mounted_attack_effects(state,actor,target,is_charge=False),())
        ordinary=prepare_pc_melee_state(replace(source,enemies=(npc().participant(target),)))
        effect,=pc_mounted_attack_effects(ordinary,actor,target,is_charge=False)
        self.assertEqual(effect.rule_id,SKELETAL_STEED_FRIGHTENING_RULE_ID)
        self.assertIs(effect.classification,EffectClassification.PSYCHOLOGICAL)
        self.assertEqual(pc_mounted_attack_effects(ordinary,actor,target,is_charge=False,using_mount_attack=True),())

    def test_same_side_and_foreign_skill_types_cannot_create_a_trait_effect(self):
        source,actor,target=description(role='ally');state=prepare_pc_melee_state(source)
        with self.assertRaises(ValueError):pc_frightening_attack_effects(state,actor,'pc1',Skill.MELEE)
        with self.assertRaises(TypeError):pc_frightening_attack_effects(state,actor,target,'melee')

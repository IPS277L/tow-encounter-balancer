"""Pure C55 full sources and actual arrival geometry, without native frames."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, fields, replace
import pickle
from unittest import TestCase

from towr.domain.armour_models import ArmourLoadout, ShieldKind
from towr.domain.attack_models import ResilienceProfile
from towr.domain.condition_models import Condition
from towr.domain.faith_creature_source_models import (
    CreatureCharacteristics, CreatureSkills, FullCreatureSource,CreatureRangedFacts,
    initial_creature_snapshot, white_wolf_creature_source,
)
from towr.domain.faith_miracle_reinforcement_models import (
    CreatureNature, MiracleArrival, MiraclePortalSide, MiracleReinforcementArrival,
    MiracleReinforcementDisposition as Disposition, MiracleReinforcementSpec,
)
from towr.domain.faith_summon_models import WhiteWolfAbilities
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.pc_npc_catalog import PcBookNpcProfile
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.spatial_models import SpatialBattleState, SpatialEntityPlacement, ZoneConnection, ZoneGraph
from towr.domain.test_models import Skill
from towr.domain.tool_inventory_models import ToolItemSource, ToolKind
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, WeaponItemSource


def components(*,champion=False):
    weapons=(WeaponItemSource('axe',WeaponKind.AXE,WeaponItemLocation.HELD,WeaponGrip.LEFT),
        WeaponItemSource('scarab:one',WeaponKind.SCARAB_KNIFE,WeaponItemLocation.CARRIED,None,initial_charges=3),
        WeaponItemSource('scarab:two',WeaponKind.SCARAB_KNIFE,WeaponItemLocation.CARRIED,None,initial_charges=3))
    tool=ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None)
    return GeneratedNpc(3,3,3,3,3,3,weapons,ArmourLoadout(shield=ShieldKind.SHIELD),
        defence=3,endurance=3,tools=(tool,),injury_policy=(TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION))


def field():
    return PcBattlefieldState(SpatialBattleState(ZoneGraph(('ground','other'),
        (ZoneConnection('ground','other'),)),(
            SpatialEntityPlacement('priest','players','ground'),
            SpatialEntityPlacement('ally','players','ground'),
            SpatialEntityPlacement('foe','opposition','other'))),())


def spec(*,npc=None,identifier='first',zone='ground',close=(),nature=CreatureNature.CORPOREAL,
        disposition=Disposition.LEAVE_AT_BATTLE_END,portal=()):
    return MiracleReinforcementSpec(identifier,white_wolf_creature_source('gm:body') if npc is None else npc,
        MiracleArrival(zone,close,portal),disposition,nature=nature)


def arrive(selected=None,*,battlefield=None,invocation='paid:miracle',side=CombatSide.PLAYERS_AND_ALLIES):
    return MiracleReinforcementArrival(spec() if selected is None else selected,invocation,'battle','priest',side,
        field() if battlefield is None else battlefield,1)


def authored():
    wolf=white_wolf_creature_source('gm:body')
    definition=replace(wolf.definition,id='authored:beast',source_rule_id='authored:beast',
        attacks=(replace(wolf.definition.attacks[0],id='bite',source_rule_id='authored:beast:bite'),),
        protection=tuple(replace(row,source_rule_id='authored:beast:protection') for row in wolf.definition.protection))
    return replace(wolf,definition=definition,white_wolf_abilities=None,speed=MovementSpeed.NORMAL)


class MiracleReinforcementTests(TestCase):
    def test_full_creature_enchanted_sources_roundtrip(self):
        from towr.adapters._faith_reinforcement_json import _npc, _npc_document
        from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
        from towr.domain.enchanted_item_models import EnchantedItems, WhisperUse
        from towr.domain.potion_models import ConsumableItem, ConsumableKind
        from towr.domain.weapon_inventory_models import WeaponGrip
        creature=replace(authored(),usable_hands=(WeaponGrip.LEFT,),
            consumables=(ConsumableItem('dose',ConsumableKind.HEALING,1,None),),
            enchanted_items=EnchantedItems(whisper_uses=(WhisperUse('bottle',1),)))
        self.assertEqual(_npc(_npc_document(creature),path='/npc',error_type=DynamicEncounterInputError),creature)

    def test_complete_white_wolf_adapter_retains_full_book_source(self):
        source=white_wolf_creature_source('gm:body')
        self.assertEqual(source.characteristics,CreatureCharacteristics(3,0,5,5,4,4,2,1))
        self.assertEqual({skill:source.skill_rating(skill) for skill in Skill},dict(
            melee=4,defence=1,shooting=1,throwing=1,brawn=3,toil=1,survival=1,endurance=3,
            awareness=4,dexterity=1,athletics=4,stealth=3,willpower=4,recall=1,leadership=1,charm=1))
        self.assertEqual(source.characteristic_for_skill(Skill.SURVIVAL),5)
        self.assertEqual(source.characteristic_for_skill(Skill.SHOOTING),0)
        self.assertEqual(source.white_wolf_abilities,WhiteWolfAbilities())
        self.assertEqual(tuple(row.id for row in source.definition.attacks),('clamping_jaws','rending_claws'))
        self.assertEqual(pickle.loads(pickle.dumps(source)),source)
        with self.assertRaises(ValueError):replace(source,usable_hands=(WeaponGrip.LEFT,))

    def test_full_stats_have_no_implicit_skill_default_or_book_loadout_inference(self):
        self.assertEqual({row.name for row in fields(CreatureSkills)},{skill.value for skill in Skill})
        with self.assertRaises(TypeError):CreatureSkills(melee=4)
        for value in (PcBookNpcProfile.GREAT_STAG,{},object()):
            with self.subTest(value=value),self.assertRaises(TypeError):spec(npc=value)
        source=authored()
        self.assertEqual(source.skill_rating(Skill.WILLPOWER),4)
        self.assertIsNone(source.white_wolf_abilities)

    def test_exact_scalar_types_and_canonical_combat_stat_binding(self):
        source=authored()
        for changes in ({'undead':1},{'can_fly':0},{'speed':'normal'},
                {'characteristics':replace(source.characteristics,weapon_skill=4)},
                {'skills':replace(source.skills,melee=3)},
                {'characteristics':replace(source.characteristics,toughness=4)}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):replace(source,**changes)
        for value in (True,1.0,'3',None):
            with self.subTest(value=value),self.assertRaises(TypeError):replace(source.characteristics,weapon_skill=value)
            with self.subTest(value=value),self.assertRaises(TypeError):replace(source.skills,melee=value)
        with self.assertRaises(TypeError):source.skill_rating('melee')
        with self.assertRaises(TypeError):source.characteristic_for_skill('melee')

    def test_white_wolf_abilities_cannot_be_borrowed_or_have_missing_source(self):
        source=white_wolf_creature_source('gm:body')
        for changes in ({'white_wolf_abilities':None},{'speed':MovementSpeed.NORMAL},
                {'undead':True},{'can_fly':True},{'skills':replace(source.skills,willpower=3)}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):replace(source,**changes)
        with self.assertRaises(ValueError):replace(authored(),white_wolf_abilities=WhiteWolfAbilities())

    def test_generated_snapshot_preserves_finite_equipment_tools_and_independent_ids(self):
        source=components()
        first=arrive(spec(npc=source))
        second=arrive(spec(npc=source,identifier='second'),battlefield=first.battlefield_after)
        a=first.initial_snapshot.state;b=second.initial_snapshot.state
        self.assertEqual(len(a.weapon_inventory.items),3)
        self.assertEqual(tuple(row.charges for row in a.weapon_inventory.items if row.kind is WeaponKind.SCARAB_KNIFE),(3,3))
        self.assertEqual(a.weapon_inventory.shield_hand,WeaponGrip.RIGHT)
        self.assertEqual(a.tool_inventory.items[0].source.id,'kit')
        self.assertFalse({row.id for row in a.weapon_inventory.items}&{row.id for row in b.weapon_inventory.items})
        self.assertNotEqual(a.tool_inventory.items[0].id,b.tool_inventory.items[0].id)
        self.assertIs(first.spec.npc,source)
        self.assertFalse(hasattr(a,'fate'))
        self.assertFalse(hasattr(first,'payment'))

    def test_generated_champion_uses_character_body_without_npc_fate(self):
        result=arrive(spec(npc=components(champion=True)))
        self.assertIs(type(result.initial_snapshot.state.injury),CharacterInjuryState)
        self.assertFalse(hasattr(result.initial_snapshot.state,'fate'))
        self.assertIs(result.initial_snapshot.definition.generated_components,result.spec.npc)

    def test_equipment_sources_are_not_silently_discarded_for_authored_full_body(self):
        axe=WeaponItemSource('own:axe',WeaponKind.AXE,WeaponItemLocation.HELD,WeaponGrip.LEFT)
        base=authored()
        source=replace(base,definition=replace(base.definition,resilience=ResilienceProfile(5,1)),
            weapons=(axe,),armour=ArmourLoadout(shield=ShieldKind.SHIELD),
            shield_hand=WeaponGrip.RIGHT,usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        snapshot=initial_creature_snapshot(source,'new:beast',CombatSide.OPPOSITION)
        self.assertTrue(snapshot.state.wields_weapon)
        self.assertTrue(snapshot.state.holds_shield)
        self.assertEqual(snapshot.state.weapon_inventory.active.source,axe)
        self.assertEqual(snapshot.state.weapon_inventory.shield_hand,WeaponGrip.RIGHT)
        with self.assertRaises((TypeError,ValueError)):replace(source,shield_hand=WeaponGrip.LEFT)
        with self.assertRaises(ValueError):replace(source,shield_hand=None)
        with self.assertRaises(TypeError):replace(source,shield_hand='right')
        with self.assertRaises(ValueError):replace(source,definition=base.definition)

    def test_initial_gun_load_and_finite_stock_are_real_item_sources(self):
        gun=WeaponItemSource('own:pistol',WeaponKind.PISTOL,WeaponItemLocation.CARRIED,None,initially_loaded=False)
        base=authored()
        source=replace(base,weapons=(gun,),usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),
            characteristics=replace(base.characteristics,ballistic_skill=3),
            ranged=CreatureRangedFacts(True,True,True))
        first=initial_creature_snapshot(source,'one',CombatSide.PLAYERS_AND_ALLIES)
        second=initial_creature_snapshot(source,'two',CombatSide.PLAYERS_AND_ALLIES)
        a=first.state.weapon_inventory.items[0];b=second.state.weapon_inventory.items[0]
        self.assertEqual(len(first.state.weapon_inventory.items),1)
        self.assertFalse(a.reload.loaded)
        self.assertEqual(len(a.reload.reload_cycle_ids),1)
        self.assertEqual(a.reload.weapon_instance_id,a.id)
        self.assertNotEqual(a.id,b.id)
        self.assertNotEqual(a.reload.reload_cycle_id,b.reload.reload_cycle_id)
        loaded=replace(source,weapons=(replace(gun,initially_loaded=True),))
        self.assertTrue(initial_creature_snapshot(loaded,'three',CombatSide.OPPOSITION).state.weapon_inventory.items[0].reload.loaded)

    def test_initial_body_is_fresh_and_not_a_supplied_wounded_snapshot(self):
        source=authored()
        snapshot=initial_creature_snapshot(source,'new:beast',CombatSide.OPPOSITION)
        self.assertEqual(snapshot.state.injury.wounds,0)
        self.assertEqual(snapshot.state.injury.wound_limit,2)
        self.assertFalse(snapshot.state.injury.defeated)
        self.assertFalse(snapshot.state.injury.conditions.has(Condition.DRAINED))
        with self.assertRaises(TypeError):spec(npc=snapshot)
        forged=deepcopy(source)
        object.__setattr__(forged.characteristics,'toughness',True)
        with self.assertRaises((TypeError,ValueError)):spec(npc=forged)

    def test_first_turn_is_next_round_and_appearance_spends_no_clock_or_move(self):
        before=field();result=arrive(battlefield=before)
        self.assertEqual(result.actor_id,'paid:miracle:reinforcement:first')
        self.assertEqual(result.first_turn_round,2)
        self.assertEqual(result.initial_placement,SpatialEntityPlacement(result.actor_id,'players','ground'))
        self.assertEqual(result.battlefield_after.spatial.round_number,1)
        self.assertEqual(result.battlefield_after.spatial.free_move_used_entity_ids,before.spatial.free_move_used_entity_ids)
        self.assertFalse(hasattr(result,'round_state'))
        self.assertFalse(hasattr(result,'execution'))
        self.assertEqual(before,field())
        with self.assertRaises(FrozenInstanceError):result.actor_id='replacement'

    def test_arrival_close_is_explicit_and_never_transitive(self):
        empty=arrive()
        self.assertEqual(empty.battlefield_after.close_pairs,())
        close=arrive(spec(close=('priest',)))
        self.assertEqual(close.battlefield_after.close_pairs,((close.actor_id,'priest'),))
        self.assertNotIn((close.actor_id,'ally'),close.battlefield_after.close_pairs)
        for targets in (('absent',),('foe',),('ally','ally')):
            with self.subTest(targets=targets),self.assertRaises((KeyError,ValueError)):
                arrive(spec(close=targets))

    def test_multibody_arrival_order_and_unique_actual_invocation_identity(self):
        first=arrive(spec(identifier='wolf:one'))
        second=arrive(spec(identifier='wolf:two',close=(first.actor_id,)),battlefield=first.battlefield_after)
        self.assertEqual(tuple(row.entity_id for row in second.battlefield_after.spatial.placements)[-2:],
            (first.actor_id,second.actor_id))
        self.assertNotEqual(first.actor_id,arrive(spec(identifier='wolf:one'),invocation='another:miracle').actor_id)
        with self.assertRaises(ValueError):arrive(first.spec,battlefield=first.battlefield_after)

    def test_nature_does_not_infer_disappearance_or_a_prayer_source(self):
        for nature in CreatureNature:
            for disposition in Disposition:
                result=arrive(spec(nature=nature,disposition=disposition))
                self.assertIs(result.spec.nature,nature)
                self.assertIs(result.spec.disposition,disposition)
                self.assertFalse(hasattr(result,'prayer'))
                self.assertFalse(hasattr(result,'vanished'))
        with self.assertRaises(TypeError):spec(nature='corporeal')
        with self.assertRaises(TypeError):spec(disposition='remain')

    def test_portal_facts_are_exact_and_cannot_be_inferred_from_zone(self):
        side=MiraclePortalSide('actual:boundary',PortalSide.FIRST)
        result=arrive(spec(portal=(side,)))
        self.assertEqual(result.spec.arrival.portal_sides,(side,))
        for selected in ((side,side),(side,replace(side,side=PortalSide.SECOND))):
            with self.subTest(selected=selected),self.assertRaises(ValueError):spec(portal=selected)
        with self.assertRaises(TypeError):MiraclePortalSide('actual:boundary','first')
        with self.assertRaises(TypeError):spec(portal=[side])

    def test_malformed_round_position_sources_and_derived_cache_are_rejected(self):
        result=arrive()
        for changes in ({'round_number':True},{'round_number':2},{'side':'players_and_allies'},
                {'invocation_id':True},{'battle_id':''},{'summoner_id':'absent'},{'battlefield':object()}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError,KeyError)):replace(result,**changes)
        with self.assertRaises(ValueError):arrive(spec(zone='unavailable'))
        forged=deepcopy(result.spec)
        object.__setattr__(forged,'nature','corporeal')
        with self.assertRaises(TypeError):replace(result,spec=forged)
        forged=deepcopy(result.spec.npc)
        object.__setattr__(forged.definition.resilience,'toughness',True)
        with self.assertRaises((TypeError,ValueError)):spec(npc=forged)

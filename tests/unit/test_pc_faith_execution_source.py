"""Faith source dependencies are checked before frames, choices or dice."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_pc_initial_morr_prayer import source, allied_source
from tests.integration.test_pc_world_prayers import initial as world_initial
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.pc_faith_admission_models import validate_pc_faith_execution_source
from towr.domain.pc_melee_models import validate_pc_melee_scenario_source
from towr.domain.talent_models import DeityId


def configured(scene, *, reason=3, willpower=5):
    member = scene.party[0]
    return replace(scene, party=(replace(member, pc=replace(member.pc, reason=reason, willpower=willpower)),))


def context(scene, **changes):
    return replace(scene, battlefield=replace(scene.battlefield,
        faith_context=replace(scene.battlefield.faith_context, **changes)))


def water_hazard(scene,skill,*,critical=False,drowning=False):
    from towr.domain.condition_models import Condition
    from towr.domain.water_scene_models import (
        WaterScene,WaterZoneFact,WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency,
    )
    water=WaterScene((WaterZoneFact('river','gm:river','arena:zone:0',True),),hazards=(
        WaterHazardFact('water-test','gm:water-test','arena:zone:0',
            WaterHazardKind.PURE_DROWNING if drowning else WaterHazardKind.OTHER_WATER,
            WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.END_OWN_TURN,
            skill,1,False,(Condition.CRITICALLY_INJURED,) if critical else (Condition.DRAINED,)),))
    return replace(scene,battlefield=replace(scene.battlefield,water=water))


class PcFaithAdmissionTests(TestCase):
    def test_partial_book_reinforcement_is_rejected_before_arrival_frame_or_dice(self):
        from towr.domain.faith_creature_source_models import FullCreatureSource,CreatureCharacteristics,CreatureSkills
        from towr.domain.pc_npc_catalog import create_pc_book_npc,PcBookNpcProfile
        from towr.domain.armour_models import ArmourLoadout,ShieldKind
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource
        from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
        from towr.domain.faith_miracle_reinforcement_models import (
            MiracleReinforcementSpec,MiracleArrival,MiracleReinforcementDisposition,CreatureNature,
        )
        scene=source(rank=3,deity=DeityId.TAAL)
        gm=scene.battlefield.faith_context.gm_confirmation_id
        # This is a legitimate descriptive full card matching printed combat
        # numbers. It still lacks the separate canonical ability component.
        creature=FullCreatureSource(gm,CreatureCharacteristics(2,2,3,3,3,3,3,3),
            CreatureSkills(3,3,3,3,3,3,3,3,3,3,2,3,3,3,3,3),MovementSpeed.NORMAL,
            create_pc_book_npc(PcBookNpcProfile.GOBLIN_WARRIOR_SPEAR,'card:goblin').definition,
            (WeaponItemSource('spear',WeaponKind.FOOT_SPEAR,WeaponItemLocation.HELD,WeaponGrip.LEFT),),
            ArmourLoadout(shield=ShieldKind.SHIELD),(),WeaponGrip.RIGHT,False,False,
            usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        spec=MiracleReinforcementSpec('goblin',creature,
            MiracleArrival(scene.facts.zone_id,(),()),MiracleReinforcementDisposition.REMAIN,
            nature=CreatureNature.CORPOREAL)
        offer=FaithMiracleOffer('partial-card',gm,DeityId.TAAL,MiracleTiming.OWN_TURN,
            MiracleCost.FREE,(),('pc',),reinforcements=(spec,))
        scene=context(scene,miracle_offers=(offer,))
        validate_pc_melee_scenario_source(scene)
        original=deepcopy(scene)
        with (patch('towr.domain.pc_melee_result_models.prepare_pc_melee_state',side_effect=AssertionError('no frame')),
                patch('towr.domain.pc_reinforcement_arrival_models._arrival',side_effect=AssertionError('no birth'))):
            with self.assertRaisesRegex(ValueError,'printed combat loadout requires its complete creature ability source'):
                validate_pc_faith_execution_source(scene)
        self.assertEqual(scene,original)

    def test_initial_fire_and_critical_use_actual_generated_endurance_before_any_frame(self):
        from towr.domain.condition_models import Condition
        from towr.domain.faith_ailment_prayer_models import FaithAilmentState,FaithAilment,FaithAilmentKind
        base=source(rank=1,deity=DeityId.TAAL)
        plain=replace(base.party[0],talents=(),faith=None,talent_facts=None)
        base=replace(base,party=(plain,),enemies=(npc().participant('minion1'),))
        for condition in (Condition.ABLAZE,Condition.CRITICALLY_INJURED):
            ailment=FaithAilment('illness','gm:illness',FaithAilmentKind.DISEASE,frozenset((condition,)))
            scene=context(base,ailments=(FaithAilmentState('minion1',(ailment,)),))
            with self.subTest(condition=condition):
                with self.assertRaisesRegex(ValueError,'initial ailment.*endurance.*minion1'):
                    validate_pc_faith_execution_source(scene)
                ready=replace(scene,enemies=(replace(npc(),endurance=4).participant('minion1'),))
                with patch('towr.domain.pc_melee_result_models.prepare_pc_melee_state',side_effect=AssertionError('source only')):
                    validate_pc_faith_execution_source(ready)

    def test_water_uses_declared_skill_and_requires_the_actual_critical_follow_up(self):
        from towr.domain.test_models import Skill
        scene=water_hazard(source(rank=1,deity=DeityId.TAAL),Skill.ATHLETICS,critical=True)
        with self.assertRaisesRegex(ValueError,'water Critical.*endurance.*minion1'):
            validate_pc_faith_execution_source(scene)
        ready=replace(scene,enemies=(replace(npc(),endurance=4).participant('minion1'),))
        validate_pc_faith_execution_source(ready)
        recall=water_hazard(ready,Skill.RECALL)
        with self.assertRaisesRegex(ValueError,'water Hazard.*recall.*pc'):
            validate_pc_faith_execution_source(recall)
        recall=replace(recall,party=(replace(recall.party[0],pc=replace(recall.party[0].pc,reason=3,recall=4)),),
            enemies=(replace(npc(),reason=3,recall=5).participant('minion1'),))
        with patch('towr.domain.pc_melee_result_models.prepare_pc_melee_state',side_effect=AssertionError('source only')):
            validate_pc_faith_execution_source(recall)
        with self.assertRaisesRegex(ValueError,'water Hazard.*survival.*pc'):
            validate_pc_faith_execution_source(water_hazard(recall,Skill.SURVIVAL))

    def test_guaranteed_manann_drowning_suppresses_only_its_actual_body_test(self):
        from towr.domain.test_models import Skill
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_favour_models import ManannWaterFacts
        scene=water_hazard(source(rank=1,deity=DeityId.MANANN),Skill.RECALL,drowning=True)
        world=FaithWorldContext(scene.battlefield.faith_context.gm_confirmation_id,('pc','minion1'),
            manann_water=(ManannWaterFacts(scene.battlefield.faith_context.gm_confirmation_id,
                'pc','river',False,True,False,None,False),))
        scene=context(scene,world=world)
        with self.assertRaisesRegex(ValueError,'water Hazard.*recall.*minion1'):
            validate_pc_faith_execution_source(scene)
        ready=replace(scene,enemies=(replace(npc(),reason=3,recall=4).participant('minion1'),))
        validate_pc_faith_execution_source(ready)
        without=context(ready,world=replace(world,manann_water=(replace(world.manann_water[0],fallen_into_open_water=False),)))
        with self.assertRaisesRegex(ValueError,'water Hazard.*recall.*pc'):
            validate_pc_faith_execution_source(without)

    def test_declared_swimming_requires_athletics_without_borrowing_an_opaque_defence(self):
        from tests.support.pc_melee_fixtures import make_pc_melee_scenario
        from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact,WaterSwimmingTest
        scene=source(rank=1,deity=DeityId.TAAL,held=True)
        scene=replace(scene,enemies=make_pc_melee_scenario().enemies)
        water=WaterScene((WaterZoneFact('river','gm:river','arena:zone:0',True),),(
            WaterPassageFact('shore','gm:shore','arena:zone:0','arena:zone:1','arena:zone:0',
                True,WaterSwimmingTest(2,'arena:zone:0')),))
        scene=replace(scene,battlefield=replace(scene.battlefield,water=water))
        with self.assertRaisesRegex(ValueError,'water swimming.*athletics.*minion1'):
            validate_pc_faith_execution_source(scene)

    def test_typed_future_manann_fact_keeps_actual_offer_and_summoner_scope(self):
        from towr.domain.test_models import Skill
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_favour_models import ManannWaterFacts
        from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
        from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleTiming,MiracleCost
        from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementSpec,MiracleArrival,MiracleReinforcementDisposition,CreatureNature
        from towr.domain.talent_models import TalentOwnerFacts
        from towr.domain.talent_catalog import TalentOrigin
        scene=context(configured(source(rank=3,deity=DeityId.SHALLYA)),shallya_merciful_actor_ids=())
        scene=replace(scene,party=(replace(scene.party[0],pc=replace(scene.party[0].pc,recall=4)),),
            enemies=(replace(npc(),reason=3,recall=4).participant('minion1'),))
        sailor=replace(npc(),talents=faith_talents(1,deity=DeityId.MANANN),faith=FaithBattleSource('gm:sailor',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        spec=MiracleReinforcementSpec('sailor',sailor,MiracleArrival('arena:zone:0',(),()),
            MiracleReinforcementDisposition.REMAIN,nature=CreatureNature.CORPOREAL,shallya_merciful=False)
        gm=scene.battlefield.faith_context.gm_confirmation_id
        offer=FaithMiracleOffer('birth',gm,DeityId.SHALLYA,MiracleTiming.OWN_TURN,MiracleCost.ACTION,(),('pc',),reinforcements=(spec,))
        reference=MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,True,'pc','birth','sailor')
        facts=ManannWaterFacts(gm,None,'river',False,True,False,None,False,body_source=reference)
        world=FaithWorldContext(gm,('pc','minion1'),manann_water=(facts,))
        scene=water_hazard(context(scene,world=world,miracle_offers=(offer,)),Skill.RECALL,drowning=True)
        validate_pc_faith_execution_source(scene)
        wrong=context(scene,world=replace(world,manann_water=(replace(facts,
            body_source=replace(reference,owner_id='minion1')),)))
        with self.assertRaisesRegex(ValueError,'water Hazard.*recall.*Miracle birth/sailor'):
            validate_pc_faith_execution_source(wrong)

    def test_neutral_favour_and_absent_optional_world_opportunities_need_no_invented_profiles(self):
        for deity, rank in ((DeityId.TAAL, 1), (DeityId.TAAL, 2),
                (DeityId.RHYA, 2), (DeityId.RANALD, 2), (DeityId.VERENA, 2), (DeityId.MYRMIDIA, 2)):
            with self.subTest(deity=deity, rank=rank):
                scene = source(rank=rank, deity=deity)
                scene = replace(scene, battlefield=replace(scene.battlefield, faith_context=None))
                validate_pc_melee_scenario_source(scene)
                original = deepcopy(scene)
                with patch('towr.domain.pc_melee_result_models.prepare_pc_melee_state', side_effect=AssertionError('no frames')):
                    validate_pc_faith_execution_source(scene)
                self.assertEqual(scene, original)

    def test_beacon_needs_only_its_actual_owner_willpower_not_blanket_consciousness(self):
        scene = source(deity=DeityId.SIGMAR)
        with self.assertRaisesRegex(ValueError, 'Willpower'):
            validate_pc_faith_execution_source(scene)
        scene = configured(scene)
        scene = replace(scene, battlefield=replace(scene.battlefield, faith_context=None))
        validate_pc_faith_execution_source(scene)
        self.assertIsNone(scene.battlefield.faith_context)

    def test_lord_requires_profile_only_for_a_real_accessible_usable_order(self):
        state, actor = world_initial(PrayerId.LORD_OF_THE_WILD)
        scene = configured(state.source, reason=None, willpower=None)
        with self.assertRaisesRegex(ValueError, 'Willpower'):
            validate_pc_faith_execution_source(scene)
        world = scene.battlefield.faith_context.world
        unusable = replace(world.beast_orders[0], great_danger=True)
        validate_pc_faith_execution_source(context(scene, world=replace(world, beast_orders=(unusable,))))
        validate_pc_faith_execution_source(context(scene, world=replace(world, beast_orders=())))
        self.assertEqual(actor, 'pc')

    def test_hoarfrost_requires_real_victim_willpower_before_any_possible_reaction(self):
        scene = source(deity=DeityId.ULRIC)
        with self.assertRaisesRegex(ValueError, 'Hoarfrost.*minion1'):
            validate_pc_faith_execution_source(scene)
        scene = replace(scene, enemies=(replace(npc(), reason=2, willpower=4).participant('minion1'),))
        validate_pc_faith_execution_source(scene)
        self.assertIsNone(scene.party[0].pc.reason)

    def test_drowned_requires_both_real_skills_and_preserves_no_npc_fate(self):
        scene = configured(source(deity=DeityId.MANANN))
        with self.assertRaisesRegex(ValueError, 'Drowned.*endurance.*minion1'):
            validate_pc_faith_execution_source(scene)
        scene = replace(scene, enemies=(replace(npc(), endurance=4).participant('minion1'),))
        validate_pc_faith_execution_source(scene)
        self.assertFalse(hasattr(scene.enemies[0].state, 'fate'))

    def test_morr_weapon_favour_requires_actual_target_nature_and_never_assumes_living(self):
        scene = source(rank=1, held=True)
        with self.assertRaisesRegex(ValueError, 'Morr weapon Favour.*minion1'):
            validate_pc_faith_execution_source(scene)
        for undead in (False, True):
            with self.subTest(undead=undead):
                known = context(scene, creatures=(FaithCreatureFact('minion1', undead),))
                validate_pc_faith_execution_source(known)
                self.assertIs(known.battlefield.faith_context.creatures[0].undead, undead)

    def test_morr_ward_requires_real_consciousness_and_all_four_terminal_outcomes(self):
        scene = context(source(), creatures=(FaithCreatureFact('minion1', False),))
        validate_pc_faith_execution_source(scene)
        with self.assertRaisesRegex(ValueError, 'explicit current consciousness'):
            validate_pc_faith_execution_source(context(scene, consciousness=()))
        with self.assertRaisesRegex(ValueError, 'all four.*pc'):
            validate_pc_faith_execution_source(context(scene,
                terminal_wounds=scene.battlefield.faith_context.terminal_wounds[:-1]))
        # A supplied false fact disables a voluntary ward; it is retained,
        # rather than replaced by an inferred awake fact.
        asleep = replace(scene.battlefield.faith_context.consciousness[0], conscious=False)
        validate_pc_faith_execution_source(context(scene, consciousness=(asleep,), terminal_wounds=()))

    def test_profile_priest_does_not_need_character_terminal_outcomes_for_its_own_body(self):
        scene = context(allied_source(), creatures=(FaithCreatureFact('minion1', False),))
        validate_pc_faith_execution_source(scene)
        self.assertTrue(all(row.target_id == 'pc' for row in scene.battlefield.faith_context.terminal_wounds))

    def test_profile_only_shallyan_side_does_not_require_an_inapplicable_tears_test(self):
        before, _ = world_initial(PrayerId.BITTER_CARTHASIS, role='enemy')
        scene = before.source
        priest = replace(scene.enemies[0].definition.generated_components, reason=None, willpower=None)
        scene = context(replace(scene, enemies=(priest.participant('minion1'),)),shallya_merciful_actor_ids=())
        validate_pc_faith_execution_source(scene)
        allied, _ = world_initial(PrayerId.BITTER_CARTHASIS, role='ally')
        priest = replace(allied.source.npc_allies[0].definition.generated_components, reason=None, willpower=None)
        scene = context(replace(allied.source, npc_allies=(priest.participant('ally', side=allied.source.npc_allies[0].state.side),)),
            shallya_merciful_actor_ids=())
        with self.assertRaisesRegex(ValueError, 'Shallya.*ally'):
            validate_pc_faith_execution_source(scene)

    def test_hoarfrost_includes_the_declared_same_side_command_victim(self):
        from tests.integration.test_pc_beast_commands import command_scene
        from towr.domain.faith_beast_goal_models import BeastGoalKind
        from towr.domain.talent_models import TalentOwnerFacts
        from towr.domain.talent_catalog import TalentOrigin
        before, _ = command_scene(BeastGoalKind.ATTACK, same_side=True)
        scene = before.source
        priest = replace(scene.enemies[0].definition.generated_components,
            talents=faith_talents(2, deity=DeityId.ULRIC), faith=FaithBattleSource('gm:ulric-beast', True, 0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        scene = replace(scene, enemies=(priest.participant('minion1'), scene.enemies[1]))
        with self.assertRaisesRegex(ValueError, 'Hoarfrost.*minion2'):
            validate_pc_faith_execution_source(scene)
        world = scene.battlefield.faith_context.world
        validate_pc_faith_execution_source(context(scene, world=replace(world, beast_orders=())))
        victim = replace(scene.enemies[1].definition.generated_components, reason=2, willpower=4)
        validate_pc_faith_execution_source(replace(scene, enemies=(scene.enemies[0], victim.participant('minion2'))))

    def test_declared_reinforcement_faith_profile_is_checked_without_arrival_or_future_ids(self):
        from towr.domain.faith_miracle_models import FaithMiracleOffer, MiracleCost, MiracleTiming
        from towr.domain.faith_miracle_reinforcement_models import (
            MiracleReinforcementSpec, MiracleArrival, MiracleReinforcementDisposition, CreatureNature,
        )
        from towr.domain.talent_models import TalentOwnerFacts
        from towr.domain.talent_catalog import TalentOrigin
        scene = context(configured(source(rank=3, deity=DeityId.SHALLYA)),shallya_merciful_actor_ids=())
        field = scene.facts.zone_id
        priest = replace(npc(), talents=faith_talents(2, deity=DeityId.SIGMAR),
            faith=FaithBattleSource('gm:arriving-priest', True, 0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        spec = MiracleReinforcementSpec('priest', priest, MiracleArrival(field, (), ()),
            MiracleReinforcementDisposition.REMAIN, nature=CreatureNature.CORPOREAL,shallya_merciful=False)
        offer = FaithMiracleOffer('birth', scene.battlefield.faith_context.gm_confirmation_id,
            DeityId.SHALLYA, MiracleTiming.OWN_TURN, MiracleCost.ACTION, (), ('pc',), reinforcements=(spec,))
        scene = context(scene, miracle_offers=(offer,))
        with self.assertRaisesRegex(ValueError, 'beacon.*Miracle birth/priest'):
            validate_pc_faith_execution_source(scene)
        priest = replace(priest, reason=3, willpower=5)
        ready = context(scene, miracle_offers=(replace(offer, reinforcements=(replace(spec, npc=priest),)),))
        validate_pc_faith_execution_source(ready)
        self.assertEqual(ready.npc_activation_order, ('minion1',))
        self.assertEqual(tuple(row.actor_id for row in ready.battlefield.faith_context.consciousness), ('pc',))
        unknown = context(ready,miracle_offers=(replace(offer,reinforcements=(replace(spec,npc=priest,shallya_merciful=None),)),))
        with self.assertRaisesRegex(ValueError,'GM mercy classification.*Miracle birth/priest'):
            validate_pc_faith_execution_source(unknown)

    def test_active_shallya_needs_explicit_initial_mercy_source_even_for_human_origin(self):
        scene = source(rank=1,deity=DeityId.SHALLYA)
        with self.assertRaisesRegex(ValueError,'explicit initial GM merciful attacker list'):
            validate_pc_faith_execution_source(scene)
        validate_pc_faith_execution_source(context(scene,shallya_merciful_actor_ids=()))
        validate_pc_faith_execution_source(context(scene,shallya_merciful_actor_ids=('minion1',)))

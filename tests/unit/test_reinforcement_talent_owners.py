"""Paid arrival sources and real K1 receipts in explicit component views.

Only birth is a native frame. Own-turn clocks and later body proposals are
component inputs, never a fabricated later native journal or trusted frame.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.talent_sources import paid_talent
from tests.unit.test_faith_miracle_reinforcements import authored
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_summon_defeat_consumer import prepare_attack
from towr.domain.armour_models import ArmourLoadout,BodyArmour
from towr.domain.attack_models import DamageProfile,DamageImpactSpec
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_creature_source_models import CreatureRangedFacts
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.pc_actor_models import pc_actor_npc_update
from towr.domain.pc_generated_talents import has_generated_talent,wild_attack_available,actor_stagger_removable
from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
from towr.domain.ranged_weapon_profiles import (
    RangedWeaponHands,RangedWeaponRange,RangedWeaponId,ranged_weapon_combat_profile,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import InlineProfile,Skill
from towr.domain.turn_models import (
    CombatRoundState,CombatTurnParticipant,CombatTurnStartRequest,CombatActionSlotRequest,
    CombatActionDeclaration,CombatActionKind,ActionSlotGrant,
)
from towr.domain.weapon_catalog import WeaponKind,weapon_printed_damage
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


class TalentOwnerView:
    def __init__(self,before,**changes):self.before=before;self.changes=changes
    def __getattr__(self,name):return self.changes[name] if name in self.changes else getattr(self.before,name)
    def enemy(self,actor):
        original=next((row for row in self.enemies if row.state.actor_id==actor),None)
        if original is not None:return original
        return next(row.snapshot for row in self.reinforcements if row.source.actor_id==actor)


def full_fighter():
    source=authored()
    talents=tuple(paid_talent(talent) for talent in (TalentId.WILD_ATTACK,TalentId.BASH_ATTACK,TalentId.ARMOUR_BANE))
    items=(WeaponItemSource('knuckles',WeaponKind.KNUCKLEDUSTERS,WeaponItemLocation.HELD,WeaponGrip.LEFT),
        WeaponItemSource('axe',WeaponKind.AXE,WeaponItemLocation.CARRIED,None))
    attacks=tuple(NpcAttackProfile('authored:'+item.id,'authored:actual:'+item.id,skill,
        InlineProfile(source.characteristic_for_skill(skill),source.skill_rating(skill)),
        DamageProfile(weapon_printed_damage(item.kind,strength=source.characteristics.strength)),
        RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,RangedWeaponHands.ONE_HANDED)
        for item,skill in zip(items,(Skill.BRAWN,Skill.MELEE),strict=True))
    facts=TalentOwnerFacts(weapon_skill=3,strength=5,toughness=5,agility=4,initiative=4,reason=2,fellowship=1)
    return replace(source,weapons=items,armour=ArmourLoadout((BodyArmour.LIGHT,),BodyArmour.LIGHT),
        usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),definition=replace(source.definition,
            attacks=attacks,talents=talents,talent_facts=facts,resilience=replace(source.definition.resilience,bonus=1)))


def full_shooter():
    source=authored()
    characteristics=replace(source.characteristics,ballistic_skill=8,reason=4)
    skills=replace(source.skills,shooting=9,dexterity=5)
    weapon=WeaponItemSource('crossbow',WeaponKind.CROSSBOW,WeaponItemLocation.HELD,WeaponGrip.BOTH,initially_loaded=False)
    printed=ranged_weapon_combat_profile(RangedWeaponId.CROSSBOW)
    attack=NpcAttackProfile('authored:crossbow','authored:actual:crossbow',Skill.SHOOTING,InlineProfile(8,9),
        DamageProfile(weapon_printed_damage(WeaponKind.CROSSBOW,strength=characteristics.strength)),
        printed.optimum_range_min,printed.optimum_range_max,printed.hands,ignores_armour=printed.ignores_armour)
    facts=TalentOwnerFacts(weapon_skill=3,ballistic_skill=8,strength=5,toughness=5,agility=4,initiative=4,reason=4,fellowship=1)
    return replace(source,characteristics=characteristics,skills=skills,weapons=(weapon,),
        usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),ranged=CreatureRangedFacts(True,None,None),
        definition=replace(source.definition,attacks=(attack,),
            talents=(paid_talent(TalentId.RAPID_RELOAD),paid_talent(TalentId.CAREFUL_AIM)),talent_facts=facts))


def own_turn(state,actor,kind=CombatActionKind.ATTACK,*,declaration=None):
    from towr.domain.pc_actor_models import pc_actor_side
    foe=state.source.enemy_activation_order[0]
    clock=CombatRoundState(2,(CombatTurnParticipant(actor,pc_actor_side(state,actor)),
        CombatTurnParticipant(foe,pc_actor_side(state,foe))))
    start=start_combat_turn(CombatTurnStartRequest('component:talent:start',clock,actor))
    view=TalentOwnerView(state,round_state=start.state,history=(*state.history,start))
    if kind is None:return view
    slot=reserve_combat_action_slot(CombatActionSlotRequest('component:talent:reserve',start.state,actor,
        declaration or CombatActionDeclaration(kind),ActionSlotGrant.STANDARD))
    return TalentOwnerView(view,round_state=slot.state)


class ReinforcementTalentOwnerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_miracle_models import build_pc_miracle
        source=reinforcement_source();context=source.battlefield.faith_context
        offer=context.miracle_offers[0];template=offer.reinforcements[0]
        holder=replace(npc(),weapons=(WeaponItemSource('spear',WeaponKind.FOOT_SPEAR,
            WeaponItemLocation.HELD,WeaponGrip.BOTH),),talents=(paid_talent(TalentId.DEEP_FORMATION),))
        specs=tuple(replace(template,id=identifier,npc=(replace(creature,gm_confirmation_id=context.gm_confirmation_id)
            if hasattr(creature,'gm_confirmation_id') else creature)) for identifier,creature in (
                ('fighter',full_fighter()),('shooter',full_shooter()),('holder',holder)))
        enemy=replace(source.enemies[0].definition.generated_components,strength=4,toughness=5,
            armour=ArmourLoadout((BodyArmour.LIGHT,),BodyArmour.LIGHT),
            weapons=(WeaponItemSource('axe',WeaponKind.AXE,WeaponItemLocation.HELD,WeaponGrip.LEFT),),
            talents=(paid_talent(TalentId.ARMOUR_BANE),))
        source=replace(source,enemies=(enemy.participant(source.enemy_activation_order[0]),),
            battlefield=replace(source.battlefield,faith_context=replace(context,
                miracle_offers=(replace(offer,reinforcements=specs),))))
        before=prepare_pc_melee_state(source)
        cls.birth=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        cls.fighter,cls.shooter,cls.holder=(row.source.actor_id for row in cls.birth.reinforcements)

    def test_complete_full_npc_acquisitions_do_not_require_generated_components(self):
        definition=self.birth.enemy(self.fighter).definition
        self.assertIsNone(definition.generated_components)
        self.assertTrue(has_generated_talent(definition,TalentId.WILD_ATTACK))
        self.assertTrue(wild_attack_available(definition,ConditionState()))
        self.assertFalse(wild_attack_available(definition,ConditionState(frozenset((Condition.DRAINED,)))))
        self.assertFalse(has_generated_talent(definition,TalentId.FAITH))

    def test_full_arrival_bash_selects_only_its_actual_declared_carried_melee_unit(self):
        from towr.domain.pc_bash_weapon_models import select_bash_weapon
        foe=self.birth.source.enemy_activation_order[0]
        state=own_turn(self.birth,self.fighter)
        selected=select_bash_weapon(state,self.fighter,foe)
        self.assertIsNotNone(selected)
        self.assertEqual(selected.use.primary.source_item_id,'axe')
        self.assertEqual(selected.use.actor_id,self.fighter)
        self.assertIsNotNone(selected.equip)
        self.assertEqual(selected.equip.before,state.enemy(self.fighter).state.weapon_inventory)
        self.assertNotIn(self.fighter,state.source.npc_activation_order)

    def test_actual_first_stagger_grants_arrival_bash_and_real_npc_equip(self):
        from towr.domain.pc_bash_attack_models import expected_bash_decision,expected_bash_npc_equip
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.rules.attack_action_execution import execute_attack_action
        foe=self.birth.source.enemy_activation_order[0]
        request,protection,intent=prepare_attack(self.birth,self.fighter,foe)
        use=npc_attack_weapon_use(self.birth,self.fighter,foe)
        intent=replace(intent,attack_use=use)
        execution=execute_attack_action(request,SequenceRandom((1,1,10,10,10)))
        self.assertIsNotNone(execution.resolution.stagger)
        self.assertIsNone(execution.resolution.profile_wound)
        proof=PcAttackProof(request,protection,execution,None,weapon_intent=intent)
        state=TalentOwnerView(self.birth,**pc_actor_npc_update(self.birth,foe,injury=execution.resolution.target_state),
            round_state=execution.state,history=(*self.birth.history,proof),pending=execution.resolution.follow_ups)
        decision=expected_bash_decision(state)
        self.assertIsNotNone(decision)
        self.assertIsNotNone(decision.selection)
        state=TalentOwnerView(state,history=(*state.history,decision))
        equip=expected_bash_npc_equip(state)
        self.assertIsNotNone(equip)
        self.assertEqual(equip.actor_id,self.fighter)
        self.assertEqual(equip.transition,decision.selection.equip)
        self.assertEqual(len(state.round_state.active_turn.action_slots),1)

    def test_armour_bane_composes_actual_attack_wound_and_only_arrival_resilience(self):
        from towr.domain.pc_armour_bane_models import build_armour_bane_application,armour_bane_attack_updates,armour_bane_applications
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.weapon_use_models import build_weapon_use
        from towr.domain.weapon_effect_preparation import weapon_damage_preparation
        from towr.rules.protection_preparation import prepare_protection
        from towr.rules.attack_action_execution import execute_attack_action
        actor=self.birth.source.enemy_activation_order[0]
        request,protection,intent=prepare_attack(self.birth,actor,self.fighter)
        inventory=self.birth.enemy(actor).state.weapon_inventory
        use=build_weapon_use(actor,inventory,inventory.active.id)
        intrinsic=weapon_damage_preparation(use,4,request.kernel_request.attack.impact_spec.resilience)
        attack=replace(protection.source_request.attack,impact_spec=DamageImpactSpec(intrinsic.damage,
            request.kernel_request.attack.impact_spec.resilience,damage_modifiers=intrinsic.modifiers,
            ignores_armour=intrinsic.ignores_armour,magical_source=intrinsic.magical_source))
        protection=prepare_protection(replace(protection.source_request,attack=attack))
        request=replace(request,kernel_request=replace(request.kernel_request,attack=protection.attack))
        execution=execute_attack_action(request,SequenceRandom((1,)*3))
        application=build_armour_bane_application(self.birth,request,execution,use)
        self.assertIsNotNone(application)
        updates=pc_actor_npc_update(self.birth,self.fighter,injury=execution.resolution.target_state)
        changes=armour_bane_attack_updates(self.birth,application,updates)
        body=changes['reinforcements'][0].snapshot.state
        self.assertEqual(body.injury,execution.resolution.target_state)
        self.assertEqual(body.current_resilience.bonus,0)
        self.assertEqual(changes['reinforcements'][1:],self.birth.reinforcements[1:])
        self.assertNotIn('enemies',changes)
        proof=PcAttackProof(request,protection,execution,None,weapon_intent=replace(intent,attack_use=use),armour_bane=application)
        after=TalentOwnerView(self.birth,**changes,history=(*self.birth.history,proof))
        self.assertEqual(armour_bane_applications(after,self.fighter),(application,))
        with self.assertRaises(ValueError):armour_bane_attack_updates(after,application,{})

    def test_full_arrival_rapid_reload_grants_bind_same_actual_held_item(self):
        from towr.domain.pc_npc_ranged_models import (
            npc_ranged_reload_declaration,build_pc_npc_ranged_reload,npc_ranged_inventory_updates,PcNpcRangedReloadProof,
        )
        from towr.domain.pc_rapid_reload_models import rapid_reload_options,pending_rapid_reload
        from towr.rules.reload_resolution import execute_reload_action
        state=own_turn(self.birth,self.shooter,kind=None)
        declaration=npc_ranged_reload_declaration(state,self.shooter)
        slot=reserve_combat_action_slot(CombatActionSlotRequest('component:reload:reserve',state.round_state,
            self.shooter,declaration,ActionSlotGrant.STANDARD))
        state=TalentOwnerView(state,round_state=slot.state)
        request=build_pc_npc_ranged_reload(state)
        result=execute_reload_action(request,SequenceRandom((1,)*4))
        proof=PcNpcRangedReloadProof(request,result)
        after=TalentOwnerView(state,**npc_ranged_inventory_updates(state,self.shooter,result.state),
            round_state=result.round_state,history=(*state.history,proof))
        options=rapid_reload_options(after)
        self.assertTrue(options)
        self.assertTrue(all(option.rapid_reload.weapon_instance_id==request.weapon_state.weapon_instance_id for option in options))
        reserved=reserve_combat_action_slot(options[0])
        grant=pending_rapid_reload(TalentOwnerView(after,round_state=reserved.state))
        self.assertEqual(grant.actor_id,self.shooter)
        self.assertEqual(grant.source_reload,result)

    def test_arrived_deep_formation_holder_uses_a_real_charge_and_actual_short_weapon(self):
        from towr.domain.charge_models import ChargeMovementRequest
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof,battlefield_after_manoeuvre
        from towr.domain.pc_deep_formation_models import deep_formation_supports
        from towr.domain.turn_models import CombatSide,ManoeuvreKind
        from towr.rules.charge_action_execution import execute_charge_movement
        actor=self.birth.source.enemy_activation_order[0]
        clock=CombatRoundState(2,(CombatTurnParticipant('pc',pc_actor_side(self.birth,'pc')),
            CombatTurnParticipant(actor,pc_actor_side(self.birth,actor))),
            side_order=(CombatSide.OPPOSITION,CombatSide.PLAYERS_AND_ALLIES))
        start=start_combat_turn(CombatTurnStartRequest('component:charge:start',clock,actor))
        reserved=reserve_combat_action_slot(CombatActionSlotRequest('component:charge:reserve',start.state,
            actor,CombatActionDeclaration(CombatActionKind.MANOEUVRE,manoeuvre=ManoeuvreKind.CHARGE),ActionSlotGrant.STANDARD))
        field=replace(self.birth.battlefield,spatial=replace(self.birth.battlefield.spatial,round_number=2))
        origin=field.spatial.placement_for('pc').zone_id
        field=with_actor_placement(field,actor,field.spatial.graph.adjacent_zone_ids(origin)[0])
        view=TalentOwnerView(self.birth,round_state=reserved.state,battlefield=field,
            history=(*self.birth.history,start))
        request=ChargeMovementRequest('component:charge',view.round_state,field.spatial,actor,'pc',1,
            MovementSpeed.NORMAL,ConditionState(),RangedWeaponRange.MEDIUM,False)
        result=execute_charge_movement(request,SequenceRandom(()))
        after=battlefield_after_manoeuvre(view,result,'pc')
        proof=PcBattlefieldChargeProof(request,result,field,after)
        view=TalentOwnerView(view,round_state=result.round_state,battlefield=after,history=(*view.history,proof))
        supports=deep_formation_supports(view,'pc',actor,Skill.MELEE)
        self.assertEqual(tuple(row.holder_id for row in supports),(self.holder,))
        self.assertEqual(supports[0].weapon_use.inventory,view.enemy(self.holder).state.weapon_inventory)
        self.assertEqual(supports[0].acquisition,view.reinforcements[2].source.npc.talents[0])
        self.assertEqual(deep_formation_supports(view,'pc',actor,Skill.SHOOTING),())

    def test_full_careful_aim_application_uses_actual_completed_awareness(self):
        from towr.domain.pc_npc_aim_models import _awareness_test,_target
        from towr.domain.aim_models import AimActionExecutionRequest
        from towr.domain.talent_careful_aim_models import careful_aim_application
        from towr.rules.aim_resolution import execute_aim_action
        row=self.birth.reinforcements[1]
        injury=replace(row.snapshot.state.injury,conditions=ConditionState(frozenset((Condition.STAGGERED,))))
        view=TalentOwnerView(self.birth,**pc_actor_npc_update(self.birth,self.shooter,injury=injury))
        view=own_turn(view,self.shooter,CombatActionKind.AIM)
        self.assertTrue(actor_stagger_removable(view,self.shooter))
        target=_target(view,self.shooter)
        request=AimActionExecutionRequest('component:actual:aim',view.round_state,self.shooter,target,1,
            _awareness_test(view,self.shooter,target,'component:actual:awareness'))
        result=execute_aim_action(request,SequenceRandom((1,)*4))
        application=careful_aim_application(view,result)
        self.assertIsNotNone(application)
        self.assertIs(application.execution,result)
        self.assertFalse(application.conditions.has(Condition.STAGGERED))
        self.assertTrue(view.enemy(self.shooter).state.injury.conditions.has(Condition.STAGGERED))

"""Independent actual scene descriptions for Portal manoeuvre integration."""
from dataclasses import replace

from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import FaithPortalScene,PortalBoundaryOffer,PortalRouteFact,PortalRouteRelation,PortalActorSideFact
from towr.domain.faith_undead_prayer_models import PortalThresholdShape,PortalShapeKind,PortalSide,FaithUndeadCreatureFact,UndeadMind
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill


def portal_manoeuvre_source(*,distance=RangedWeaponRange.MEDIUM,mover='minion1',mind=UndeadMind.SENTIENT,
        shooting=False,careful=False,configured=False):
    source=description(PrayerId.PORTALS_THRESHOLD)
    if mover=='pc':
        from tests.integration.test_pc_initial_morr_prayer import allied_source
        source=allied_source()
        ally=source.npc_allies[0]
        priest=replace(ally.definition.generated_components,reason=3,willpower=5)
        source=replace(source,npc_allies=(priest.participant('ally',side=ally.state.side),))
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,reason=3,willpower=5,
        **({'agility':1,'athletics':2} if careful else {})),fate_policy=PcFatePolicy.DECLINE_OPTIONAL_FATE,
        glorious_policy=None,near_miss_policy=None)
    if configured:
        member=replace(member,fate_policy=PcFatePolicy.CONFIGURED,glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),0,0))
    enemy=source.enemies[0].definition.generated_components
    policies=source.npc_ranged_policies
    if shooting:
        from tests.unit.test_generated_npc_ranged_execution import component
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        enemy=component()
        policies=(pc_npc_ranged_policy_for_generated(enemy,'minion1'),)
    enemy=replace(enemy,reason=3,willpower=4,athletics=3)
    from towr.domain.pc_scene_feature_models import PcZoneFeatures
    spec=replace(source.battlefield,initial_range=distance,
        zone_features=(PcZoneFeatures(1,difficult_terrain=True),) if careful else ())
    source=replace(source,party=(member,),enemies=(enemy.participant('minion1'),),npc_ranged_policies=policies,
        max_rounds=3,battlefield=spec,facts=replace(source.facts,all_opponents_close=distance is RangedWeaponRange.CLOSE,can_leave_zone=True))
    initial=prepare_pc_melee_state(source)
    field=initial.battlefield;origin=field.spatial.placement_for('pc').zone_id
    neighbour=next(zone for zone in field.spatial.graph.adjacent_zone_ids(origin) if zone.endswith(':1'))
    # PC moves outward; an opposing shooter eventually approaches the line.
    first,last=(origin,neighbour) if mover=='pc' else (neighbour,origin)
    shape=PortalThresholdShape('actual:manoeuvre-line','gm:line',PortalShapeKind.LINE,(origin,))
    paths=(PortalRouteFact('actual:forward','gm:forward',first,last,PortalRouteRelation.CROSSING,origin,
        PortalSide.FIRST,PortalSide.SECOND,1),)
    if mover=='pc':
        paths=(*paths,PortalRouteFact('actual:local-step','gm:local-step',origin,origin,PortalRouteRelation.CROSSING,origin,
            PortalSide.FIRST,PortalSide.SECOND,1),
            PortalRouteFact('actual:forward-return','gm:forward-return',first,last,PortalRouteRelation.CROSSING,origin,
                PortalSide.SECOND,PortalSide.FIRST,1))
    if shooting:
        away=next(zone for zone in field.spatial.graph.adjacent_zone_ids(origin) if zone.endswith(':-1'))
        paths=(*paths,PortalRouteFact('actual:caster-step','gm:caster-step',origin,away,PortalRouteRelation.CLEAR))
    context=source.battlefield.faith_context
    scene=FaithPortalScene(context.gm_confirmation_id,(PortalBoundaryOffer(shape,('ally',) if mover=='pc' else ('pc',),paths),),
        (FaithUndeadCreatureFact('gm:mover-undead',mover,mind),),
        (PortalActorSideFact('actual:initial-side','gm:initial-side',shape.boundary_id,mover,
            field.spatial.placement_for(mover).zone_id,PortalSide.FIRST),))
    context=replace(context,portal_scene=scene,creatures=tuple(
        FaithCreatureFact(actor,actor==mover) for actor in (*source.pc_activation_order,*source.npc_activation_order)))
    return replace(source,battlefield=replace(source.battlefield,faith_context=context))


def paid_portal_manoeuvre_scene(**kwargs):
    source=portal_manoeuvre_source(**kwargs)
    before=prepare_pc_melee_state(source)
    actor='ally' if kwargs.get('mover')=='pc' else 'pc'
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.PORTALS_THRESHOLD,('actual:manoeuvre-line',)))
    return PcMeleeStep(before,PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action))).state


def actual_self_broken_portal_phase():
    """Two priests act normally; Wild's real self-WP failure creates Broken."""
    from tests.unit.test_faith_sources import faith_talents
    from tests.support.talent_sources import paid_talent
    from tests.integration.test_pc_hoarfrost_prayer import missed_turn
    from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,Constant
    from towr.domain.faith_battle_source_models import FaithBattleSource
    from towr.domain.faith_scene_models import FaithConsciousnessFact
    from towr.domain.pc_generated_talents import expected_wild_attack
    from towr.domain.pc_hoarfrost_models import pending_pc_hoarfrost
    from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
    from towr.domain.pc_melee_result_models import pc_melee_round_participants
    from towr.domain.talent_catalog import TalentId
    from towr.domain.talent_models import DeityId
    from towr.domain.turn_models import CombatRoundAdvanceRequest
    from towr.engine.pc_hoarfrost_execution import execute_pc_hoarfrost_reaction
    from towr.engine.pc_melee_runner import _Decisions
    from towr.rules.turn_resolution import advance_combat_round
    source=portal_manoeuvre_source(distance=RangedWeaponRange.CLOSE,mover='pc')
    original=description(PrayerId.HOARFROSTS_CHILL).party[0]
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF,strength=4,toughness=20),
        combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT,
        talents=(*faith_talents(2,deity=DeityId.ULRIC),paid_talent(TalentId.WILD_ATTACK)),
        faith=FaithBattleSource('gm:ulric-priest',True,0),talent_facts=original.talent_facts)
    npc=replace(source.enemies[0].definition.generated_components,weapon_skill=1,strength=1,toughness=20,melee=2)
    context=source.battlefield.faith_context
    origin=context.portal_scene.initial_sides[0].zone_id
    preview=prepare_pc_melee_state(source)
    offer=context.portal_scene.boundaries[0]
    routes=tuple(PortalRouteFact('actual:escape:'+str(index),'gm:escape:'+str(index),origin,zone,
        PortalRouteRelation.CROSSING,origin,PortalSide.FIRST,PortalSide.SECOND,1)
        for index,zone in enumerate(preview.battlefield.spatial.graph.adjacent_zone_ids(origin)))
    context=replace(context,consciousness=(*context.consciousness,FaithConsciousnessFact('gm:ulric-awake','pc',True)),
        portal_scene=replace(context.portal_scene,boundaries=(replace(offer,routes=routes),)))
    source=replace(source,party=(member,),enemies=(npc.participant('minion1'),),
        battlefield=replace(source.battlefield,faith_context=context))
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'ally',PrayerId.PORTALS_THRESHOLD,('actual:manoeuvre-line',)))
    before=finish_turn(PcMeleeStep(before,PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action))).state)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.HOARFROSTS_CHILL,('pc',)))
    from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
    from towr.domain.pc_prayer_effect_models import PcOngoingPrayerEffect
    ended=finish_turn(PcMeleeStep(before,PcPrayerEffectProof(action,
        PcOngoingPrayerEffect(PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)))).state)
    ended=missed_turn(ended)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',ended.round_state,
        pc_melee_round_participants(ended))))
    advanced=missed_turn(advanced)  # Actual next allied priest turn.
    before=start_attack(advanced)
    price=expected_wild_attack(before)
    if price is None:raise AssertionError('the actual automatic source must choose its paid Wild Attack')
    priced=commit(before,price)
    if pending_pc_hoarfrost(priced) is None:raise AssertionError('actual own Staggered must require its Hoarfrost reaction')
    return PcMeleeStep(priced,execute_pc_hoarfrost_reaction(priced,Constant(10),_Decisions())).state

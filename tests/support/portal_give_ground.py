"""Independent actual scene descriptions for Portal retreat-price checks."""
from dataclasses import replace

from tests.integration.test_pc_initial_morr_prayer import allied_source, source as priest_source
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_scene_models import FaithConsciousnessFact, FaithCreatureFact
from towr.domain.faith_portal_scene_models import FaithPortalScene, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation, PortalActorSideFact
from towr.domain.faith_undead_prayer_models import PortalThresholdShape, PortalShapeKind, PortalSide, FaithUndeadCreatureFact, UndeadMind


def portal_retreat_source(*, lines=2, mind=UndeadMind.SENTIENT, fate=0, first_crossing_at_origin=False, extra_enemy=False):
    from towr.domain.pc_melee_result_models import prepare_pc_melee_state
    source = allied_source()
    pc = priest_source(held=True).party[0]
    pc = replace(pc, pc=replace(pc.pc, reason=3, willpower=5, toughness=20),
        fate=replace(pc.fate, rating=fate, session_spend_limit=fate))
    if fate:
        from towr.domain.pc_melee_models import PcFatePolicy, PcGloriousPolicy
        from towr.domain.test_models import Skill
        pc=replace(pc,fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),0,0))
    original = source.npc_allies[0]
    generated = replace(original.definition.generated_components, reason=3, willpower=5)
    if extra_enemy:
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        second=source.enemies[0].definition.generated_components.participant('minion2')
        pc=replace(pc,target_priority=(*pc.target_priority,'minion2'),
            defeat_decisions=(*pc.defeat_decisions,replace(pc.defeat_decisions[0],target_id='minion2')))
        decisions=tuple(replace(row,attacker_id='minion2') if row.attacker_id=='minion1'
            else replace(row,target_id='minion2') for row in source.npc_defeat_decisions)
        source=replace(source,party=(pc,),enemies=(*source.enemies,second),
            enemy_activation_order=(*source.enemy_activation_order,'minion2'),
            npc_defeat_decisions=(*source.npc_defeat_decisions,*decisions),
            battlefield=replace(source.battlefield,zone_features=(PcZoneFeatures(1,difficult_terrain=True),)))
    source = replace(source, party=(pc,), max_rounds=3, enemy_target_priority=('pc', 'ally'),
        npc_allies=(generated.participant('ally', side=original.state.side),))
    initial = prepare_pc_melee_state(source)
    origin = initial.battlefield.spatial.placement_for('pc').zone_id
    destination = initial.battlefield.spatial.graph.adjacent_zone_ids(origin)[0]
    offers = tuple(PortalBoundaryOffer(PortalThresholdShape('line:' + str(index), 'gm:line:' + str(index),
        PortalShapeKind.LINE, (origin, destination)), ('ally', 'pc'), (
            PortalRouteFact('actual:directed-path', 'gm:route:' + str(index), origin, destination,
                PortalRouteRelation.CROSSING, origin if first_crossing_at_origin and index==1 else destination,
                PortalSide.FIRST, PortalSide.SECOND, index),))
        for index in range(1, lines+1))
    context = source.battlefield.faith_context
    portal = FaithPortalScene(context.gm_confirmation_id, offers,
        (FaithUndeadCreatureFact('gm:undead', 'pc', mind),), tuple(
            PortalActorSideFact('side:' + str(index), 'gm:initial', 'line:' + str(index),
                'pc', origin, PortalSide.FIRST) for index in range(1, lines+1)))
    context = replace(context, portal_scene=portal,
        consciousness=(*context.consciousness, FaithConsciousnessFact('gm:pc-awake', 'pc', True)),
        creatures=(FaithCreatureFact('minion1', False), FaithCreatureFact('ally', False)))
    return replace(source, battlefield=replace(source.battlefield, faith_context=context)), destination


def paid_portal_retreat(*, lines=2, mind=UndeadMind.SENTIENT, fate=0, first_crossing_at_origin=False,
        extra_enemy=False, source_transform=None):
    from tests.integration.test_pc_morr_combat import finish_turn
    from towr.domain.pc_melee_result_models import prepare_pc_melee_state, PcMeleeStep
    from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect
    source, destination = portal_retreat_source(lines=lines, mind=mind, fate=fate,
        first_crossing_at_origin=first_crossing_at_origin,extra_enemy=extra_enemy)
    if source_transform is not None:
        source = source_transform(source)
    state = prepare_pc_melee_state(source)
    activations = (('ally', 'line:1'), ('pc', 'line:2')) if lines == 2 else (('ally', 'line:1'),)
    for actor, boundary in activations:
        action = execute_pc_prayer_action(build_pc_prayer_action(state, actor, PrayerId.PORTALS_THRESHOLD, (boundary,)))
        state = PcMeleeStep(state, PcPrayerEffectProof(action, prepare_pc_portal_effect(state, action))).state
        if lines == 2 and actor == 'ally': state = finish_turn(state)
    return state, destination

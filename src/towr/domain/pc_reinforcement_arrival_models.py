"""Actual environmental admission for the finite C55 arrival tuple.

Pure arrivals own their geometry. This owner binds that geometry to the
current body's complete namespace, real airspace and explicit Portal facts.
It neither inserts future actors in the scenario nor spends a Miracle use.
"""
from dataclasses import replace

from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival
from towr.domain.faith_portal_scene_models import FaithPortalScene,PortalActorSideFact
from towr.domain.faith_prayer_test_models import _same


def _arrival(arrival):
    if type(arrival) is not MiracleReinforcementArrival:
        raise TypeError('reinforcement arrival requires its exact actual pure transition')
    if not _same(arrival,replace(arrival)):
        raise ValueError('reinforcement arrival changed its complete canonical source or geometry')


def reinforcement_arrival_sides(context,arrival)->tuple[PortalActorSideFact,...]:
    """Every relevant physical boundary needs its own explicit arrival side."""
    _arrival(arrival)
    scene=None if context is None else context.portal_scene
    facts=arrival.spec.arrival.portal_sides
    if scene is None:
        if facts:raise ValueError('reinforcement arrival cannot invent a Portal boundary')
        return ()
    if type(scene) is not FaithPortalScene or not _same(scene,replace(scene)):
        raise TypeError('reinforcement arrival requires its exact actual GM Portal scene')
    if scene.gm_confirmation_id!=context.gm_confirmation_id:
        raise ValueError('reinforcement Portal sides belong to another actual GM scene')
    zone=arrival.initial_placement.zone_id
    relevant=tuple(offer.shape.boundary_id for offer in scene.boundaries if zone in offer.shape.zone_ids)
    supplied={fact.boundary_id:fact.side for fact in facts}
    if set(supplied)!=set(relevant):
        raise ValueError('reinforcement arrival needs exactly its relevant Portal boundaries and explicit sides')
    return tuple(PortalActorSideFact(arrival.actor_id+':arrival-side:'+boundary,
        context.gm_confirmation_id,boundary,arrival.actor_id,zone,supplied[boundary]) for boundary in relevant)


def _actors(state):
    # These are retained identities, not a living/active roster. Inactive
    # mounts, vanished Howl bodies and departed arrivals still own their IDs.
    return {*state.source.pc_activation_order,*state.source.npc_activation_order,
        *(row.snapshot.state.actor_id for row in getattr(state,'companions',())),
        *(row.source.actor_id for row in getattr(state,'summons',())),
        *(row.source.actor_id for row in getattr(state,'reinforcements',()))}


def validate_reinforcement_creature_execution_source(npc)->None:
    """The actual arrival's finite creature restrictions, before frames or dice."""
    from towr.domain.faith_creature_source_models import FullCreatureSource,validate_creature_source
    from towr.domain.generated_npc_models import GeneratedNpc
    from towr.domain.talent_actor_models import NPC_EXECUTABLE_TALENTS,validate_npc_definition_talent_scope
    from towr.domain.talent_catalog import TalentId
    validate_creature_source(npc)
    if type(npc) is FullCreatureSource:
        validate_npc_definition_talent_scope(npc.definition,NPC_EXECUTABLE_TALENTS|{TalentId.FAITH})
    elif type(npc) is GeneratedNpc:
        unsupported={row.id for row in npc.talents}-(NPC_EXECUTABLE_TALENTS|{TalentId.FAITH})
        if unsupported:
            raise ValueError('NPC Talent execution is not connected in this owner: '
                +', '.join(sorted(value.value for value in unsupported)))
    if type(npc) is FullCreatureSource:
        # A printed combat loadout alone omits several special actions,
        # policies and biological facts. It is not a complete creature.
        if npc.definition.id.startswith('pc-book-npc:'):
            raise ValueError('printed combat loadout requires its complete creature ability source, not a partial card')
        dependent={TalentId.FAITH,TalentId.WIZARD,TalentId.COMBAT_SURGEON,
            TalentId.BATTLEFIELD_MUSICIAN,TalentId.HONOUR_BOUND,TalentId.BLESSINGS_OF_THE_LADY}
        if any(row.id in dependent for row in npc.definition.talents):
            raise ValueError('creature Talent requires its complete acquisition/context component source')
        from towr.domain.pc_npc_weapon_inventory import npc_equipped_attack_profile
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.domain.weapon_catalog import weapon_profile
        from towr.domain.ranged_weapon_profiles import RangedWeaponHands
        for item in npc.weapons:
            weapon=weapon_profile(item.kind)
            grips=tuple(hand for hand in npc.usable_hands) if weapon.hands is RangedWeaponHands.ONE_HANDED else ()
            if set(npc.usable_hands)=={WeaponGrip.LEFT,WeaponGrip.RIGHT} and (
                    weapon.variable_grip or weapon.hands is RangedWeaponHands.TWO_HANDED):
                grips=(*grips,WeaponGrip.BOTH)
            for grip in grips:npc_equipped_attack_profile(npc,item.id,grip)


def validate_pc_reinforcement_arrivals(state,arrivals:tuple[MiracleReinforcementArrival,...])->None:
    from towr.domain.faith_creature_source_models import FullCreatureSource
    from towr.domain.generated_npc_models import GeneratedNpc
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_battlefield_models import PcAirspaceSpec,battlefield_is_midair
    from towr.domain.pc_companion_models import mount_companion_actor_id
    from towr.domain.pc_mount_models import CombatMount,CarpetMount,initial_npc_mount_for_source
    if type(arrivals) is not tuple:
        raise TypeError('reinforcement arrivals retain their exact immutable invocation tuple')
    for arrival in arrivals:_arrival(arrival)
    if not arrivals:return
    field=state.battlefield
    actors=_actors(state)
    occupied=actors|{row.entity_id for row in field.spatial.placements}
    mounts=[];new=[]
    for arrival in arrivals:
        mount=initial_npc_mount_for_source(arrival.initial_snapshot,creature_source=arrival.spec.npc)
        mounts.append(mount)
        from towr.domain.pc_weighted_net_models import initial_npc_weighted_nets_for_source
        markers=tuple(item.marker_id for item in initial_npc_weighted_nets_for_source(arrival.initial_snapshot))
        ids=((arrival.actor_id,) if mount is None or mount.mount is CarpetMount.FLYING_CARPET else (arrival.actor_id,mount_companion_actor_id(arrival.actor_id)))
        ids=(*ids,*markers)
        for actor in ids:
            if actor in occupied:
                raise ValueError('reinforcement arrival aliases an existing actor, mount or ground marker')
            occupied.add(actor);new.append(actor)
    context=state.source.battlefield.faith_context
    scene=None if context is None else context.portal_scene
    if scene is not None:
        # Reuse the existing actor/physical-geometry identity boundary. This
        # validates descriptors only; the original scene roster is unchanged.
        scene.validate_scene(context.gm_confirmation_id,tuple(sorted(actors|set(new))),field.spatial.graph)
    first=arrivals[0]
    for arrival,mount in zip(arrivals,mounts,strict=True):
        from towr.domain.talent_actor_models import NPC_EXECUTABLE_TALENTS,validate_npc_definition_talent_scope
        from towr.domain.talent_catalog import TalentId
        validate_npc_definition_talent_scope(arrival.initial_snapshot.definition,NPC_EXECUTABLE_TALENTS|{TalentId.FAITH})
        npc=arrival.spec.npc
        if scene is not None:
            undeath=npc.undead if type(npc) is FullCreatureSource else arrival.spec.undead
            if undeath is None or undeath and arrival.spec.undead_mind is None:
                raise ValueError('reinforcement in a Portal scene needs explicit undeath and applicable mind facts before payment')
        validate_reinforcement_creature_execution_source(npc)
        if (arrival.battle_id!=state.source.id or arrival.round_number!=state.round_state.round_number
                or arrival.summoner_id!=first.summoner_id or arrival.invocation_id!=first.invocation_id
                or arrival.side is not pc_actor_side(state,arrival.summoner_id)
                or not _same(arrival.battlefield,field)):
            raise ValueError('reinforcement arrival changed its actual battle, summoner, round or preceding geometry')
        if not set(arrival.spec.arrival.close_actor_ids)<=actors:
            raise ValueError('reinforcement Close facts require actual preceding bodies, not future actors or ground markers')
        if battlefield_is_midair(field,arrival.initial_placement.zone_id,zone=True):
            airspace=state.source.battlefield.airspace
            if type(airspace) is not PcAirspaceSpec or not _same(airspace,replace(airspace)):
                raise ValueError('an airborne reinforcement needs the actual scene airspace')
            npc=arrival.spec.npc
            flight=(npc.can_fly if type(npc) is FullCreatureSource else
                type(npc) is GeneratedNpc and mount is not None and mount.mount is CombatMount.PEGASUS)
            from towr.domain.brute_wound_models import brute_wound_source
            definition = arrival.initial_snapshot.definition
            monster = definition.monstrosity
            bands = brute_wound_source(definition)
            if monster is not None and monster.has_flight or bands is not None and bands.fly:
                flight=True
            if mount is not None and mount.mount is CarpetMount.FLYING_CARPET:flight=True
            if not flight:
                raise ValueError('an airborne reinforcement needs its actual full flight or Pegasus source')
        reinforcement_arrival_sides(context,arrival)
        actors.add(arrival.actor_id)
        field=arrival.battlefield_after


def reinforcement_consciousness(arrival):
    """The paid explicit fact; absence never invents current consciousness."""
    if arrival.spec.conscious is None:return None
    from towr.domain.faith_scene_models import FaithConsciousnessFact
    return FaithConsciousnessFact(arrival.actor_id+':arrival-consciousness',arrival.actor_id,arrival.spec.conscious)

"""Finite source admission for automatic Faith, without frames or random dice.

Mandatory reactions need their real profiles even when their future target is
not selected yet. Optional GM opportunities remain unavailable when absent;
this boundary never supplies a profile, creature fact or terminal anatomy.
"""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_battle_source_models import validate_faith_battle_source
from towr.domain.faith_creature_source_models import FullCreatureSource
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.pc_mount_companion_sources import MountCompanionProfile
from towr.domain.injury_models import WoundEntryId
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_actor_models import pc_talent_owner_facts, generated_talent_owner_facts
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import DeityId, has_talent
from towr.domain.test_models import Skill, TestProfile
from towr.domain.turn_models import CombatSide

if TYPE_CHECKING:
    from towr.domain.faith_models import FaithAccess
    from towr.domain.npc_roster_models import NpcDefinition
    from towr.domain.pc_melee_models import PcMeleeParticipant, PcMeleeScenario


_TERMINAL = frozenset((WoundEntryId.APPALLING_STRIKE, WoundEntryId.BISECTION,
    WoundEntryId.PIERCED_HEART, WoundEntryId.DECAPITATION))


@dataclass(frozen=True, slots=True)
class _BodySource:
    label: str
    side: CombatSide
    actor_id: str | None
    pc: PcMeleeParticipant | None = None
    npc: GeneratedNpc | FullCreatureSource | MountCompanionProfile | None = None
    definition: NpcDefinition | None = None
    access: FaithAccess | None = None
    active: bool = False
    conscious: bool | None = None
    undead: bool | None = None
    terminal_entries: frozenset[WoundEntryId] = frozenset()
    shallya_merciful: bool | None = None
    arrival:tuple[str,str]|None=None
    summoners:frozenset[str|None]=frozenset()
    component_owner:str|None=None
    component_kind:str|None=None

    @property
    def character(self):
        return (self.pc is not None or (self.npc.injury_policy if self.definition is None
            else self.definition.injury_policy) is TargetInjuryPolicy.CHAMPION)


def _pc_source(scenario, member, context):
    access = validate_faith_battle_source(member.talents, member.faith,
        owner_facts=pc_talent_owner_facts(member), caster_capable=member.wizard is not None)
    actor = member.actor_id
    from towr.domain.pc_necromancy_models import scene_undead_creature
    from towr.domain.pc_mount_models import RiderKind
    immortal = getattr(member,'rider_kind',None) in (RiderKind.TOMB_KING,RiderKind.LICHE)
    if immortal and context is not None and context.undead_status(actor) is False:
        raise ValueError('Nehekharan Immortal cannot contradict its confirmed undeath')
    return _BodySource(actor, CombatSide.PLAYERS_AND_ALLIES, actor, pc=member,
        access=access, active=access is not None and member.faith.strictures_observed,
        conscious=None if context is None else next((row.conscious for row in context.consciousness
            if row.actor_id == actor), None),
        undead=True if immortal or scene_undead_creature(scenario.battlefield, actor) is not None
            else None if context is None else context.undead_status(actor),
        shallya_merciful=(None if context is None or context.shallya_merciful_actor_ids is None
            else actor in context.shallya_merciful_actor_ids),
        terminal_entries=frozenset(() if context is None else (row.entry_id for row in context.terminal_wounds
            if row.target_id == actor)))


def _npc_source(label, side, actor, npc, definition, *, conscious=None, undead=None,
        terminal_entries=frozenset(),shallya_merciful=None,arrival=None,summoners=frozenset()):
    access = None
    if type(npc) is GeneratedNpc:
        access = validate_faith_battle_source(npc.talents, npc.faith,
            owner_facts=generated_talent_owner_facts(npc), caster_capable=npc.wizard is not None)
    bands = getattr(definition,'brute_wounds',None) or getattr(npc,'brute_wounds',None)
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_mount_models import RiderKind
    support = getattr(npc,'support',None) if definition is None else npc_support_source(definition)
    from towr.domain.pc_vampire_models import vampire_source
    if (vampire_source(support) or bands is not None and bands.undead_warlord
            or any(getattr(support,flag,False) for flag in ('my_will_be_done','nehekharan_immortal','curse_of_necropolis'))
            or getattr(npc,'rider_kind',None) in (RiderKind.TOMB_KING,RiderKind.LICHE)):
        if undead is False:
            raise ValueError('undead ruler cannot contradict its confirmed undeath')
        undead = True
    return _BodySource(label, side, actor, npc=npc, definition=definition,
        access=access, active=access is not None and npc.faith.strictures_observed,
        conscious=conscious, undead=undead, terminal_entries=terminal_entries,shallya_merciful=shallya_merciful,
        arrival=arrival,summoners=summoners)


def _sources(scenario, context):
    from towr.domain.pc_necromancy_models import scene_undead_creature
    bodies = [_pc_source(scenario, member, context) for member in scenario.party]
    for snapshot in scenario.npc_sources:
        actor = snapshot.state.actor_id
        bodies.append(_npc_source(actor, snapshot.state.side, actor, snapshot.definition.generated_components,
            snapshot.definition, conscious=None if context is None else next((row.conscious
                for row in context.consciousness if row.actor_id == actor), None),
            undead=True if scene_undead_creature(scenario.battlefield, actor) is not None
                else None if context is None else context.undead_status(actor),
            shallya_merciful=(None if context is None or context.shallya_merciful_actor_ids is None
                else actor in context.shallya_merciful_actor_ids),
            terminal_entries=frozenset(() if context is None else (row.entry_id for row in context.terminal_wounds
                if row.target_id == actor))))
    # Inspect declared descriptor dependencies. No arrival identity, position,
    # snapshot, turn or journal is manufactured for these potential bodies.
    seen = {}
    if context is not None:
        cursor = 0
        while cursor < len(bodies):
            owner = bodies[cursor]
            cursor += 1
            if not owner.active or owner.access.available_miracles < 1:
                continue
            for offer in context.miracle_offers:
                if offer.deity is not owner.access.deity or (offer.actor_ids and owner.actor_id not in offer.actor_ids):
                    continue
                for spec in offer.reinforcements:
                    key = (offer.id, spec.id, owner.side)
                    if key in seen:
                        index=seen[key]
                        bodies[index]=replace(bodies[index],summoners=bodies[index].summoners|{owner.actor_id})
                        continue
                    seen[key]=len(bodies)
                    npc = spec.npc
                    from towr.domain.pc_reinforcement_arrival_models import validate_reinforcement_creature_execution_source
                    validate_reinforcement_creature_execution_source(npc)
                    from towr.domain.pc_shallya_target_models import canonical_nonhuman_creature
                    bodies.append(_npc_source('Miracle '+offer.id+'/'+spec.id, owner.side, None, npc,
                        npc.definition if type(npc) is FullCreatureSource else None,
                        conscious=spec.conscious, undead=npc.undead if type(npc) is FullCreatureSource else spec.undead,
                        shallya_merciful=False if canonical_nonhuman_creature(npc) else spec.shallya_merciful,
                        arrival=(offer.id,spec.id),summoners=frozenset((owner.actor_id,))))
    # Their printed profiles/nature already belong to accepted components;
    # keeping these descriptors does not insert a new actor in the roster.
    component_sources = []
    for owner in bodies:
        rider = owner.pc if owner.pc is not None else owner.npc
        mount = getattr(rider, 'mount', None)
        if mount is not None:
            from towr.domain.pc_mount_companion_sources import mount_companion_profile
            armour = rider.armour
            profile = mount_companion_profile(mount, barding=armour is not None and armour.barding)
            component_sources.append(replace(_npc_source('mount of '+owner.label, owner.side, None, profile,
                profile.definition, undead=profile.undead,shallya_merciful=False),
                component_owner=owner.actor_id,component_kind='mount_companion'))
        if (context is not None and owner.active and PrayerId.HOWL_OF_THE_WOLF in owner.access.prayers
                and context.summon_defeat_disposition is not None):
            from towr.domain.faith_creature_source_models import white_wolf_creature_source
            wolf = white_wolf_creature_source(context.gm_confirmation_id)
            component_sources.append(replace(_npc_source('Howl White Wolf of '+owner.label, owner.side, None,
                wolf, wolf.definition, undead=wolf.undead,shallya_merciful=False),
                component_owner=owner.actor_id,component_kind='prayer_summon'))
    if context is not None and context.world is not None:
        # A selector may also make a declared daemon the target or source of
        # a lawful same-side command. Check that finite descriptor when its
        # actual occurrence would matter; no actor ID is assigned here.
        original={row.actor_id:row for row in bodies if row.actor_id is not None}
        selectors=tuple(selector for offer in context.world.beast_orders for selector in
            (offer.beast_arrival_source,*(goal.target_arrival_source for goal in
                (offer.combat_goal,offer.misunderstood_goal) if goal is not None)) if selector is not None)
        from towr.domain.pc_platter_models import PlatterArrivalKind
        from towr.domain.miscast_effect_models import MiscastDaemonInitialCourse
        for owner_id in {row.owner_id for row in selectors if row.kind is PlatterArrivalKind.DAEMON_RIFT}:
            declaration=next((row for row in scenario.battlefield.daemon_rifts
                if row.caster_id==owner_id),None)
            if declaration is None or declaration.course is not MiscastDaemonInitialCourse.ACT_IMMEDIATELY:
                continue
            owner=original.get(owner_id)
            if owner is None:continue
            side=next(value for value in CombatSide if value is not owner.side)
            creature=declaration.npc
            component_sources.append(replace(_npc_source('Daemon of '+owner.label,side,None,creature,
                creature.definition if type(creature) is FullCreatureSource else None,
                undead=creature.undead if type(creature) is FullCreatureSource else None),active=False,
                component_owner=owner_id,component_kind='daemon_rift'))
        for owner_id,source_id in {(row.owner_id,row.source_id) for row in selectors
                if row.kind is PlatterArrivalKind.RAISED_SKELETON}:
            owner=original.get(owner_id)
            corpse=next((row for row in scenario.battlefield.necromancy_corpses
                if row.corpse_id==source_id and row.raising is not None),None)
            if owner is None or corpse is None:continue
            from towr.domain.pc_raise_dead_models import skeleton_warrior
            creature=skeleton_warrior(corpse.raising.weapon)
            component_sources.append(replace(_npc_source('Raised Skeleton of '+owner.label,owner.side,None,
                creature,creature.definition,undead=True,shallya_merciful=False),
                component_owner=owner_id,component_kind='raised_skeleton',arrival=(source_id,'')))
        for owner_id,source_id in {(row.owner_id,row.source_id) for row in selectors
                if row.kind is PlatterArrivalKind.SPECTRAL_STEED}:
            steed=next((row for row in scenario.battlefield.spectral_steeds if row.id==source_id
                and row.caster_id==owner_id),None)
            rider=None if steed is None else original.get(steed.rider_id)
            if rider is None:continue
            from towr.domain.pc_mount_companion_sources import mount_companion_profile
            profile=mount_companion_profile(steed.mount)
            component_sources.append(replace(_npc_source('Spectral Steed of '+rider.label,rider.side,None,
                profile,profile.definition,undead=profile.undead,shallya_merciful=False),
                component_owner=owner_id,component_kind='spectral_steed',arrival=(source_id,'')))
    return (*bodies, *component_sources)


def _require_test(body, skill, reason):
    def declared_profile(source,name):
        try:return getattr(source,name)
        except ValueError as error:
            raise ValueError(reason+' requires actual '+skill.value+' profile for '+body.label+': '+str(error)) from error
    if body.pc is not None:
        pc=body.pc.pc
        if skill is Skill.SHOOTING:
            profile=None if pc.ranged is None else pc.ranged.shooting_profile
        else:
            names={Skill.MELEE:'melee_profile',Skill.DEFENCE:'defence_profile',Skill.ATHLETICS:'athletics_profile',
                Skill.ENDURANCE:'endurance_profile',Skill.WILLPOWER:'willpower_profile',Skill.RECALL:'recall_profile',
                Skill.DEXTERITY:'dexterity_profile',Skill.LEADERSHIP:'leadership_profile',Skill.AWARENESS:'awareness_profile',Skill.STEALTH:'stealth_profile',Skill.CHARM:'charm_profile',
                Skill.BRAWN:'brawn_profile',Skill.THROWING:'throwing_profile'}
            name=names.get(skill)
            profile=None if name is None else declared_profile(pc,name)
    elif type(body.npc) in (FullCreatureSource, MountCompanionProfile):
        profile = TestProfile(body.npc.characteristic_for_skill(skill), body.npc.skill_rating(skill))
    elif body.npc is not None:
        npc=body.npc
        ranged=npc.ranged
        names={Skill.ENDURANCE:'endurance_profile',Skill.WILLPOWER:'willpower_profile',Skill.RECALL:'recall_profile',
            Skill.DEXTERITY:'dexterity_profile',Skill.LEADERSHIP:'leadership_profile',Skill.AWARENESS:'awareness_profile',Skill.STEALTH:'stealth_profile',Skill.CHARM:'charm_profile'}
        name=names.get(skill)
        if name is not None:profile=declared_profile(npc,name)
        else:
            pairs={Skill.MELEE:(npc.weapon_skill,npc.melee),Skill.DEFENCE:(npc.weapon_skill,npc.defence),
                Skill.ATHLETICS:(npc.agility,npc.athletics),Skill.BRAWN:(npc.strength,npc.brawn),
                Skill.THROWING:(npc.ballistic_skill if npc.ballistic_skill is not None else
                    None if ranged is None else ranged.ballistic_skill,npc.throwing),
                Skill.SHOOTING:(None,None) if ranged is None else (ranged.ballistic_skill,ranged.shooting)}
            selected=pairs.get(skill)
            profile=None if selected is None or any(value is None for value in selected) else TestProfile(*selected)
    else:
        # Native Willpower uses the creature's real Reason/Willpower card,
        # not a borrowed combat Protection option.
        profile = (next((row.test_profile for row in body.definition.protection if row.skill is skill), None)
            if skill is not Skill.WILLPOWER else None)
        if profile is None and skill is Skill.ENDURANCE:
            from towr.domain.pc_book_npc_test_sources import book_prayer_endurance_profile
            profile = book_prayer_endurance_profile(body.definition)
    if profile is None:
        raise ValueError(reason+' requires actual '+skill.value+' profile for '+body.label)
    return profile


def _drowning_suppressed(body,water,world,fact):
    from towr.domain.water_scene_models import WaterHazardKind
    from towr.domain.faith_miracle_patient_models import MiraclePatientKind
    if (fact.kind is not WaterHazardKind.PURE_DROWNING or not body.active
            or body.access.deity is not DeityId.MANANN or world is None
            or not any(row.zone_id==fact.water_zone_id and row.open_water for row in water.zones)):
        return False
    for row in world.manann_water:
        if not row.fallen_into_open_water:continue
        if body.actor_id is not None:
            if row.actor_id==body.actor_id:return True
        elif body.arrival is not None and row.body_source is not None:
            reference=row.body_source
            if (reference.kind is MiraclePatientKind.MIRACLE_REINFORCEMENT
                    and (reference.offer_id,reference.reinforcement_id)==body.arrival
                    and (reference.owner_id is None or body.summoners==frozenset((reference.owner_id,)))):
                return True
    return False


def _water_test_sources(scenario,bodies,world):
    from towr.domain.condition_models import Condition
    water=None if scenario.battlefield is None else scenario.battlefield.water
    if water is None:return
    if any(row.swimming_test is not None for row in water.passages):
        for body in bodies:_require_test(body,Skill.ATHLETICS,'water swimming')
    for fact in water.hazards:
        for body in bodies:
            if _drowning_suppressed(body,water,world,fact):continue
            _require_test(body,fact.avoidance_skill,'water Hazard '+fact.id)
            if Condition.CRITICALLY_INJURED in fact.failure_conditions:
                _require_test(body,Skill.ENDURANCE,'water Critical consequence '+fact.id)


def _has_weapon(body):
    if body.pc is not None:
        from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
        return bool(initial_pc_weapon_inventory(body.pc).items)
    return body.npc is not None and bool(body.npc.weapons)


def _item_kinds(body):
    if body.pc is not None:
        from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
        items=initial_pc_weapon_inventory(body.pc).items
    else:items=getattr(body.npc,'weapons',())
    return tuple(item.kind for item in items)


def _targets(body, bodies, world):
    targets = [row for row in bodies if row.side is not body.side]
    if world is not None:
        from towr.domain.faith_beast_goal_models import BeastGoalKind
        from towr.domain.pc_platter_models import PlatterArrivalKind
        def matches(row,actor,selector):
            if selector is None:return row.actor_id is not None and row.actor_id==actor
            if selector.kind is PlatterArrivalKind.MIRACLE_REINFORCEMENT:
                return (row.arrival==(selector.source_id,selector.reinforcement_id)
                    and selector.owner_id in row.summoners)
            return (row.component_kind==selector.kind.value and row.component_owner==selector.owner_id
                and (selector.source_id is None or row.arrival==(selector.source_id,'')))
        for offer in world.beast_orders:
            if not matches(body,offer.beast_id,offer.beast_arrival_source):continue
            if not offer.within_understanding or offer.great_danger or offer.far_from_hunting_grounds: continue
            if not any(row.active and row.access is not None and PrayerId.LORD_OF_THE_WILD in row.access.prayers
                    and row.actor_id in offer.accessible_actor_ids for row in bodies): continue
            for goal in (offer.combat_goal, offer.misunderstood_goal):
                if goal is None or goal.kind is not BeastGoalKind.ATTACK: continue
                for row in bodies:
                    if matches(row,goal.target_id,goal.target_arrival_source) and not any(existing is row for existing in targets):
                        targets.append(row)
    return tuple(targets)


def _talents(body):
    return (body.pc.talents if body.pc is not None else
        body.npc.talents if body.npc is not None and type(body.npc) is not FullCreatureSource else
        body.definition.talents)


def _morr_ward(owner, bodies):
    if owner.conscious is None:
        raise ValueError('Stay Morr\u2019s Hand requires explicit current consciousness for '+owner.label)
    if not owner.conscious: return
    for target in bodies:
        if target.side is not owner.side or not target.character: continue
        if not _TERMINAL <= target.terminal_entries:
            raise ValueError('Stay Morr\u2019s Hand requires all four actual terminal Wound outcomes for '+target.label)


def _morr_nearby_outcomes(scenario,owner,bodies,context):
    """Potential nearby profile harm needs a real exact or C61 GM outcome."""
    if owner.conscious is False or context.nearby_profile_defeat_disposition is not None:return
    from towr.domain.weapon_catalog import WeaponKind
    decisions=(*(row for member in scenario.party for row in member.defeat_decisions),
        *scenario.npc_defeat_decisions)
    protected=tuple(body for body in bodies if body.side is owner.side and not body.character)
    for attacker in bodies:
        if WeaponKind.BLUNDERBUSS not in _item_kinds(attacker):continue
        for target in protected:
            if target is attacker:continue
            if attacker.actor_id is not None and target.actor_id is not None and any(
                    row.attacker_id==attacker.actor_id and row.target_id==target.actor_id for row in decisions):continue
            raise ValueError('nearby profile harm under Morr requires an exact GM outcome or '
                'nearby_profile_defeat_disposition for '+target.label)


def validate_pc_faith_execution_source(scenario: PcMeleeScenario)->None:
    """Check mandatory dependencies after descriptive source validation.

    This allocates no combat frames. Absent world offers, optional Tests and
    terminal healing outcomes remain unavailable choices; mandatory reactions
    and damage under a possible Morr ward must be executable before RNG.
    """
    from towr.domain.pc_melee_models import PcMeleeScenario
    if type(scenario) is not PcMeleeScenario:
        raise TypeError('Faith execution admission requires its actual PcMeleeScenario')
    context = None if scenario.battlefield is None else scenario.battlefield.faith_context
    world = None if context is None else context.world
    bodies = _sources(scenario, context)
    from towr.domain.pc_ailment_prayer_models import validate_pc_initial_ailments
    validate_pc_initial_ailments(scenario)
    _water_test_sources(scenario,bodies,world)
    if any(row.active and row.access.deity is DeityId.SHALLYA for row in bodies):
        if context is None or context.shallya_merciful_actor_ids is None:
            raise ValueError('active Shallya Favour requires an explicit initial GM merciful attacker list')
        for body in bodies:
            if body.shallya_merciful is None:
                raise ValueError('active Shallya Favour requires explicit GM mercy classification for '+body.label)
    for owner in bodies:
        if not owner.active: continue
        access = owner.access
        targets = _targets(owner, bodies, world)
        if access.deity is DeityId.MORR and _has_weapon(owner):
            for target in targets:
                if target.undead is None:
                    raise ValueError('Morr weapon Favour requires actual creature nature for '+target.label)
        prayers = access.prayers
        if not prayers: continue
        if scenario.battlefield is None:
            raise ValueError('automatic Prayers require their actual explicit battlefield')
        for prayer in (PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE, PrayerId.DROWNED_MANS_FACE):
            if prayer in prayers:
                _require_test(owner, Skill.WILLPOWER, prayer.value)
        if PrayerId.SHALLYAS_TEARS in prayers and any(row.side is owner.side and row.character for row in bodies):
            _require_test(owner, Skill.WILLPOWER, 'Shallya\u2019s Tears')
        if PrayerId.BITTER_CARTHASIS in prayers and context is not None and any(
                row.actor_id == owner.actor_id for row in context.ailment_treatments):
            _require_test(owner, Skill.ENDURANCE, 'Bitter Carthasis')
        if PrayerId.LORD_OF_THE_WILD in prayers and world is not None and any(
                owner.actor_id in row.accessible_actor_ids and row.within_understanding
                and not row.great_danger and not row.far_from_hunting_grounds for row in world.beast_orders):
            _require_test(owner, Skill.WILLPOWER, 'Lord of the Wild')
        if PrayerId.PORTALS_THRESHOLD in prayers and context is not None and context.portal_scene is not None and any(
                owner.actor_id in row.accessible_actor_ids for row in context.portal_scene.boundaries):
            _require_test(owner, Skill.WILLPOWER, 'Portal\u2019s Threshold')
        if PrayerId.DROWNED_MANS_FACE in prayers:
            for target in targets: _require_test(target, Skill.ENDURANCE, 'Drowned Man\u2019s Face')
        if PrayerId.HOARFROSTS_CHILL in prayers:
            for target in targets: _require_test(target, Skill.WILLPOWER, 'Hoarfrost\u2019s Chill')
            if has_talent(_talents(owner), TalentId.WILD_ATTACK):
                _require_test(owner, Skill.WILLPOWER, 'Hoarfrost Wild Attack self-price')
        if PrayerId.STAY_MORRS_HAND in prayers:
            _morr_ward(owner, bodies)
            _morr_nearby_outcomes(scenario,owner,bodies,context)

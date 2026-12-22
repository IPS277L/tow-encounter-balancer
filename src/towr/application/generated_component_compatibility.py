"""One finite component-compatibility owner for sampling and full membership.

These helpers do not draw RNG or repair admitted sources. Choices, ordering and
full GeneratedNpc validation are shared by construction, mutation and resampling.
"""

from dataclasses import replace
from towr.application.generated_magic_sources import matches_magic_source
from towr.application.generated_oath_sources import OATH_TALENT_IDS, merge_oath_facts, matches_oath_source
from towr.application.generated_medical_sources import matches_medical_source
from towr.application.generated_faith_sources import matches_faith_source
from towr.application.generated_familiar_sources import matches_familiar_source
from towr.application.generated_voice_sources import matches_voice_source
from towr.application.generated_scrutiny_sources import matches_scrutiny_source
from towr.application.generated_perception_sources import matches_perception_source
from towr.domain.generated_npc_models import GeneratedNpc, GeneratedWeapon, TalentId, generated_weapon_grips, GENERATED_VARIABLE_GRIP_WEAPONS, GENERATED_TWO_HANDED_RANGED_WEAPONS
from towr.domain.armour_models import ArmourLoadout, BodyArmour
from towr.domain.talent_models import TalentOwnerFacts, TalentLoreFact
from towr.domain.tool_inventory_models import ToolKind
from towr.domain.weapon_catalog import WeaponKind, WeaponGroup, weapon_profile
from towr.domain.weapon_inventory_models import WeaponItemLocation, WeaponGrip
from towr.domain.weapon_capability_models import weapon_ranged_requirements
from towr.domain.ranged_weapon_profiles import RangedWeaponHands
from towr.domain.pc_mount_models import CombatMount, RiderKind


def compatible_preparation_sources(magic,medical,oath,faith=None,familiar=None,voice=None,scrutiny=None,perception=None) -> bool:
    """Select compatible declared sources before constructing an actor.

    Facts inferred by the shared Wizard owner are used only for admission;
    neither the selected bundles nor their acquisition provenance are edited.
    """
    from towr.domain.talent_actor_models import wizard_talent_facts
    for source in (magic,medical,oath,faith,familiar,voice,scrutiny,perception):
        if source is not None:
            replace(source)
    try:
        if familiar is not None and familiar.wizard is not None:
            if magic is not None and magic!=familiar.wizard:return False
            magic=familiar.wizard
        if magic is not None and faith is not None:
            return False
        facts=TalentOwnerFacts() if magic is None else magic.talent_facts
        if familiar is not None:facts=merge_oath_facts(facts,familiar.talent_facts)
        if voice is not None:facts=merge_oath_facts(facts,voice.talent_facts or TalentOwnerFacts())
        if scrutiny is not None:facts=merge_oath_facts(facts,scrutiny.talent_facts or TalentOwnerFacts())
        if perception is not None:facts=merge_oath_facts(facts,perception.talent_facts or TalentOwnerFacts())
        if oath is not None:
            facts=merge_oath_facts(facts,oath.talent_facts)
        if magic is not None:
            facts=wizard_talent_facts(facts,magic.wizard)
        if faith is not None:
            from towr.domain.faith_battle_source_models import validate_faith_battle_source
            facts=merge_oath_facts(facts,faith.talent_facts)
            validate_faith_battle_source(faith.talents,faith.faith,owner_facts=facts)
        if voice is not None and facts.fellowship is not None:
            from towr.domain.talent_models import validate_acquired_talents
            validate_acquired_talents(voice.talents,facts)
        if scrutiny is not None and facts.initiative is not None:
            from towr.domain.talent_models import validate_acquired_talents
            validate_acquired_talents(scrutiny.talents,facts)
        if medical is not None:
            anatomy=next((lore for lore in facts.lores if lore.id=='anatomy'),None)
            if anatomy is not None and (anatomy.magic or not medical.medical.anatomy_lore):
                return False
        if perception is not None and facts.initiative is not None:
            from towr.domain.talent_models import validate_acquired_talents
            validate_acquired_talents(perception.talents,facts)
        tools=tuple(tool for source in (magic,medical,familiar) if source is not None for tool in source.tools)
        by_id={}
        for tool in tools:
            if tool.id in by_id and tool!=by_id[tool.id]:return False
            by_id[tool.id]=tool
    except ValueError:
        return False
    return True



def origin_sources_compatible(origin,*sources):
    """An independently generated Origin must respect concrete acquisition sources."""
    if origin is None:return True
    from towr.domain.talent_actor_models import wizard_talent_facts
    try:
        facts=TalentOwnerFacts(origin=origin)
        for source in sources:
            if source is None:continue
            supplied=getattr(source,'talent_facts',None)
            if supplied is not None:facts=merge_oath_facts(facts,supplied)
            wizard=getattr(source,'wizard',None)
            if wizard is not None and hasattr(wizard,'origin'):facts=wizard_talent_facts(facts,wizard)
        return True
    except (ValueError,TypeError):return False


def generated_origin_is_permitted(space,npc):
    """None adds no Origin; a contextual Origin needs its actual selected source."""
    from towr.domain.talent_actor_models import wizard_talent_facts
    origin=(wizard_talent_facts(npc.talent_facts,npc.wizard) or TalentOwnerFacts()).origin
    if origin in space.allowed_origins:return True
    if None not in space.allowed_origins:return False
    banks=((space.allowed_magic_sources,matches_magic_source),
        (space.allowed_oath_sources,matches_oath_source),
        (space.allowed_faith_sources,matches_faith_source),
        (space.allowed_familiar_sources,matches_familiar_source),
        (space.allowed_voice_sources,matches_voice_source),
        (space.allowed_scrutiny_sources,matches_scrutiny_source),
        (space.allowed_perception_sources,matches_perception_source))
    for sources,matches in banks:
        for source in sources:
            facts=getattr(source,'talent_facts',None) or TalentOwnerFacts()
            wizard=getattr(source,'wizard',None)
            if wizard is not None and not hasattr(wizard,'origin'):
                facts=merge_oath_facts(facts,wizard.talent_facts)
                wizard=wizard.wizard
            facts=wizard_talent_facts(facts,wizard)
            if facts.origin==origin and matches(npc,source):return True
    return False


def ranged_rating_names(weapons=None):
    if weapons is None:
        return ('ballistic_skill','shooting','dexterity')
    requirements=weapon_ranged_requirements(tuple(item.kind for item in weapons))
    if requirements is None:
        return ()
    return (('ballistic_skill','shooting')
        + (('dexterity',) if requirements.exacting else ()))


def common_rating_names(weapons,talents=()):
    requirements=weapon_ranged_requirements(tuple(item.kind for item in weapons))
    aim=(any(GeneratedWeapon(item.kind.value) in GENERATED_TWO_HANDED_RANGED_WEAPONS
        for item in weapons) or any(entry.id is TalentId.CAREFUL_AIM for entry in talents)
        and (requirements is not None or has_throwing_weapons(weapons))
        or requirements is not None and any(entry.id is TalentId.STAND_AND_SHOOT for entry in talents))
    medical=any(entry.id is TalentId.COMBAT_SURGEON for entry in talents)
    initiative=any(entry.id in (TalentId.EXCEPTIONAL_HEARING,TalentId.KEEN_EYED,
        TalentId.STAND_AND_SHOOT,TalentId.LIGHTNING_REFLEXES) for entry in talents)
    return (('initiative',) if initiative or medical or aim or requirements is not None and requirements.exacting else ())+(('awareness',) if aim or any(row.id is TalentId.KEEN_EYED for row in talents) else ())+(
        ('reason','recall','dexterity') if medical else ())


def ordinary_component_names():
    return ('weapon_skill','strength','toughness','agility','melee','athletics','defence',
        'armour','secondary_armour','helmet','shield','barding','abilities','mount','brawn','endurance','talisman','enchanted_items','consumables')


def secondary_armour_choices(space, body, weapon=None):
    choices=[]
    for layer in space.secondary_armour:
        if max(space.weapon_count)>0 and not any(initial_weapon_grips(space,kind,shield,
                chivalric=BodyArmour.AGILULF in (body,layer))
                for kind in space.weapon for shield in space.shield):
            continue
        # A one-item proposal must be able to select this exact pool member.
        if (max(space.weapon_count)==1 and weapon is not None
                and BodyArmour.AGILULF in (body,layer)
                and weapon_profile(WeaponKind(weapon.value)).group in (WeaponGroup.SHOOTING,WeaponGroup.THROWING)):
            continue
        try:
            ArmourLoadout(tuple(item for item in (body,layer) if item is not None),body)
        except (ValueError,TypeError):
            continue
        choices.append(layer)
    return tuple(choices)


def body_armour_choices(space, weapon=None):
    return tuple(body for body in space.armour if secondary_armour_choices(space,body,weapon))


def rider_choices(space, mount):
    from towr.domain.pc_mount_models import mount_rider_kinds
    allowed = mount_rider_kinds(mount)
    return allowed if allowed == (None,) else tuple(kind for kind in space.rider_kind if kind in allowed)


def component_values(npc):
    return {**{name:getattr(npc,name) for name in ordinary_component_names()
            if name not in ('armour','secondary_armour','helmet','shield','barding')},
        'armour':npc.armour.benefit,
        'secondary_armour':next((body for body in npc.armour.body
            if body is not npc.armour.benefit),None),
        'helmet':npc.armour.helmet,'shield':npc.armour.shield,'barding':npc.armour.barding}


def weapon_grip_choices(space, weapon):
    return (space.weapon_grip if weapon in GENERATED_VARIABLE_GRIP_WEAPONS
        else generated_weapon_grips(weapon))


def initial_weapon_grips(space,kind,shield,*,chivalric=False):
    if chivalric and weapon_profile(WeaponKind(kind.value)).group in (WeaponGroup.SHOOTING,WeaponGroup.THROWING):
        return ()
    profile=weapon_profile(WeaponKind(kind.value))
    grips=(tuple(WeaponGrip.BOTH if grip is RangedWeaponHands.TWO_HANDED else WeaponGrip.LEFT
            for grip in space.weapon_grip) if profile.variable_grip else
        (WeaponGrip.BOTH,) if profile.hands is RangedWeaponHands.TWO_HANDED else (WeaponGrip.LEFT,))
    return tuple(grip for grip in grips if shield is None or grip is not WeaponGrip.BOTH)


def has_throwing_weapons(weapons):
    return any(weapon_profile(item.kind).group is WeaponGroup.THROWING for item in weapons)


def initial_inventory_pose(space,items,shield,*,chivalric=False,tools=()):
    """Choose a legal initial pose, retaining physical IDs and charges."""
    occupied=set()
    for tool in tools:
        if tool.initial_location is WeaponItemLocation.HELD:
            occupied.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if tool.initial_grip is WeaponGrip.BOTH else (tool.initial_grip,))
    if occupied:
        if shield is not None:
            if WeaponGrip.RIGHT in occupied:
                raise ValueError('initial held medical tools conflict with the Shield hand')
            occupied.add(WeaponGrip.RIGHT)
        result=[]
        for item in items:
            legal=initial_weapon_grips(space,GeneratedWeapon(item.kind.value),None,chivalric=chivalric)
            options=tuple(grip for initial in legal for grip in
                ((WeaponGrip.LEFT,WeaponGrip.RIGHT) if initial is WeaponGrip.LEFT else (initial,))
                if not occupied.intersection((WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH else (grip,)))
            grip=(item.initial_grip if item.initial_grip in options else options[0] if options else None)
            result.append(replace(item,initial_location=WeaponItemLocation.HELD if grip is not None else WeaponItemLocation.CARRIED,
                initial_grip=grip))
            if grip is not None:
                occupied.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH else (grip,))
        return tuple(result)
    if not items:
        return ()
    primary=next((item for item in items if item.initial_location is WeaponItemLocation.HELD
        and initial_weapon_grips(space,GeneratedWeapon(item.kind.value),shield,chivalric=chivalric)),None)
    if primary is None:
        primary=next((item for item in items
            if initial_weapon_grips(space,GeneratedWeapon(item.kind.value),shield,chivalric=chivalric)),None)
    if primary is None:
        raise ValueError('inventory has no legal initially selected implement')
    grips=initial_weapon_grips(space,GeneratedWeapon(primary.kind.value),shield,chivalric=chivalric)
    grip=(primary.initial_grip if primary.initial_grip in grips or
        primary.initial_grip is WeaponGrip.RIGHT and WeaponGrip.LEFT in grips else grips[0])
    used={WeaponGrip.LEFT,WeaponGrip.RIGHT} if grip is WeaponGrip.BOTH else {grip}
    if shield is not None:
        used.add(WeaponGrip.LEFT if grip is WeaponGrip.RIGHT else WeaponGrip.RIGHT)
    result=[]
    # The first HELD source is the primary, even when an old primary was removed.
    ordered=(primary,)+tuple(item for item in items if item is not primary)
    for item in ordered:
        if item is primary:
            current=replace(item,initial_location=WeaponItemLocation.HELD,initial_grip=grip)
        else:
            single=next((hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT) if hand not in used),None)
            can_hold=(single is not None and WeaponGrip.LEFT in initial_weapon_grips(space,
                GeneratedWeapon(item.kind.value),None,chivalric=chivalric))
            current=replace(item,initial_location=WeaponItemLocation.HELD if can_hold else WeaponItemLocation.CARRIED,
                initial_grip=single if can_hold else None)
            if can_hold:
                used.add(single)
        result.append(current)
    return tuple(result)


def contains_generated_components(space,npc:GeneratedNpc)->bool:
    if type(npc) is not GeneratedNpc:
        return False
    try:
        replace(npc)
    except (ValueError,TypeError):
        return False
    facts=component_values(npc)
    return (npc.injury_policy in space.injury_policy
        and (npc.wound_limit is None or npc.wound_limit in space.wound_limit)
        and (npc.monstrosity is None or npc.monstrosity in space.allowed_monstrosity_sources)
        and (npc.brute_wounds is None or npc.brute_wounds in space.allowed_brute_wound_sources)
        and (npc.support is None or npc.support in space.allowed_support_sources)
        and (npc.swarm is None or npc.swarm in space.allowed_swarm_sources)
        and (npc.natural_combat is None or npc.natural_combat in space.allowed_natural_combat_sources)
        and all(facts[name] in getattr(space,name) or name in ('brawn','endurance')
            and getattr(npc,name) is None for name in ordinary_component_names())
        and len(npc.weapons) in space.weapon_count
        and all(GeneratedWeapon(item.kind.value) in space.weapon and item.quantity==1
            and (item.initially_loaded is None or item.initially_loaded in space.initial_loaded)
            and (item.kind is not WeaponKind.SCARAB_KNIFE or item.initial_charges in space.scarab_initial_charges)
            and (item.kind is not WeaponKind.OGRE_PISTOL or item.gm_fit_confirmed is space.ogre_fit_confirmed)
            and (not weapon_profile(item.kind).variable_grip or item.initial_grip is None
                or (RangedWeaponHands.TWO_HANDED if item.initial_grip is WeaponGrip.BOTH
                    else RangedWeaponHands.ONE_HANDED) in space.weapon_grip) for item in npc.weapons)
        and npc.rider_kind in rider_choices(space,npc.mount)
        and (not has_throwing_weapons(npc.weapons) or npc.throwing in space.throwing
            and (npc.ranged is not None or npc.ballistic_skill in space.ballistic_skill))
        and (npc.ranged is None or all((npc.dexterity if name=='dexterity' else getattr(npc.ranged,name)) in getattr(space,name)
            for name in ranged_rating_names(npc.weapons)))
        and (npc.ballistic_skill is None or npc.ballistic_skill in space.ballistic_skill)
        and (npc.initiative is None or npc.initiative in space.initiative)
        and (npc.awareness is None or npc.awareness in space.awareness)
        and (npc.reason is None or npc.reason in space.reason)
        and (npc.recall is None or npc.recall in space.recall)
        and (npc.willpower is None or npc.willpower in space.willpower)
        and (npc.wizard is None or any(matches_magic_source(npc,source) for source in (
            *space.allowed_magic_sources,*(source.wizard for source in space.allowed_familiar_sources
                if source.wizard is not None and matches_familiar_source(npc,source)))))
        and npc.groups in ((),*space.allowed_group_sources)
        and (npc.charm is None or npc.charm in space.charm)
        and (npc.stealth is None or npc.stealth in space.stealth)
        and generated_origin_is_permitted(space,npc)
        and (space.allowed_statuses == (None,) or getattr(npc.talent_facts,'status',None) in space.allowed_statuses)
        and all(getattr(acquisition.choice,'bloodline_id',None) in space.allowed_bloodlines
            for entry in npc.talents if entry.id is TalentId.SECRET_BLOODLINE for acquisition in entry.acquisitions)
        and (not any(entry.id is TalentId.QUICK_CHANGE for entry in npc.talents)
            or any(item in space.allowed_grooming_kits for item in npc.tools))
        and ((npc.scrutiny is None and not any(entry.id is TalentId.INTENSE_SCRUTINY for entry in npc.talents))
            or any(matches_scrutiny_source(npc,source) for source in space.allowed_scrutiny_sources))
        and (not any(entry.id is TalentId.HATRED for entry in npc.talents)
            or any(tuple(entry for entry in npc.talents if entry.id is TalentId.HATRED)==(source,) for source in space.allowed_hatred_sources))
        and ((npc.perception is None and (TalentId.KEEN_EYED in space.allowed_talents
                or not any(entry.id is TalentId.KEEN_EYED for entry in npc.talents)))
            or any(matches_perception_source(npc,source) for source in space.allowed_perception_sources))
        and ((npc.voice is None and not any(entry.id is TalentId.GOLDEN_VOICE for entry in npc.talents))
            or any(matches_voice_source(npc,source) for source in space.allowed_voice_sources))
        and ((npc.familiar is None and not any(entry.id is TalentId.FAMILIAR for entry in npc.talents))
            or any(matches_familiar_source(npc,source) for source in space.allowed_familiar_sources))
        and ((npc.faith is None and not any(entry.id is TalentId.FAITH for entry in npc.talents))
            or npc.reason in space.reason and npc.willpower in space.willpower and npc.endurance in space.endurance
            and any(matches_faith_source(npc,source) for source in space.allowed_faith_sources))
        and (npc.dexterity is None or npc.dexterity in space.dexterity)
        and (npc.talent_facts is None or npc.talent_facts.fellowship is None
            or npc.talent_facts.fellowship in space.fellowship)
        and (npc.talent_facts is None or npc.talent_facts.reason is None
            or npc.talent_facts.reason in space.reason)
        and (npc.fellowship is None or npc.fellowship in space.fellowship)
        and (npc.leadership is None or npc.leadership in space.leadership)
        and all(item.kind is ToolKind.MUSICIANS_GEAR
            and item.hands_required in space.musician_instrument_hands
            or any(item in source.tools for source in space.allowed_medical_sources)
            or any(item in source.tools and matches_magic_source(npc,source) for source in space.allowed_magic_sources)
            or any((item in source.tools or source.wizard is not None and item in source.wizard.tools)
                and matches_familiar_source(npc,source) for source in space.allowed_familiar_sources)
            or npc.support is not None and npc.support.grimoire is not None and item.kind is ToolKind.GRIMOIRE
                and item.id==npc.support.grimoire.tool_source_id
            or item in space.allowed_grooming_kits for item in npc.tools)
        and (npc.medical is None and not any(item.kind.value=='physickers_kit' for item in npc.tools)
            or any(matches_medical_source(npc,source) for source in space.allowed_medical_sources))
        and (TalentId.BATTLEFIELD_MUSICIAN not in {entry.id for entry in npc.talents}
            or bool(npc.tools) and npc.fellowship is not None and npc.leadership is not None
            and npc.talent_facts is not None
            and TalentLoreFact('music',False) in npc.talent_facts.lores)
        and all(entry.acquisitions[0].choice.lore_id in space.allowed_touched_lore_ids
            for entry in npc.talents if entry.id is TalentId.TOUCHED_BY_THE_WINDS)
        and {entry.id for entry in npc.talents if entry.id not in OATH_TALENT_IDS
            and entry.id not in (TalentId.WIZARD,TalentId.FAITH,TalentId.FAMILIAR,TalentId.GOLDEN_VOICE,TalentId.HATRED,TalentId.INTENSE_SCRUTINY,TalentId.KEEN_EYED,TalentId.SECRET_BLOODLINE,TalentId.QUICK_CHANGE,TalentId.TOUCHED_BY_THE_WINDS)}
            <= (set(space.allowed_talents) | {entry.id for source in space.allowed_perception_sources
                if npc.perception is not None and matches_perception_source(npc,source) for entry in source.talents})
        and ((npc.oath_context is None and not any(entry.id in OATH_TALENT_IDS for entry in npc.talents))
            or any(matches_oath_source(npc,source) for source in space.allowed_oath_sources)))

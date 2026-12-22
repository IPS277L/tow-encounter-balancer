"""Closed C55 reinforcement sources; no snapshots or implicit creature stats."""
from dataclasses import asdict,fields,replace
from enum import Enum

from towr.adapters._json_common import resilience_document
from towr.adapters._talisman_json import parse_talisman, talisman_document
from towr.adapters._enchanted_item_json import parse_enchanted_items, enchanted_items_document, parse_consumables, consumables_document
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code
from towr.domain.attack_models import (
    DamageProfile,ResilienceProfile,ConditionImpactSpec,HazardImpactSpec,
    ProneBeforeGiveGroundSpec,NearbyTargetsStaggerSpec,ConditionAfterGiveGroundSpec,
    ConditionOnHitSpec,ConditionOnGiveGroundOrWoundSpec,
)
from towr.domain.condition_models import Condition,EffectClassification,RepeatedConditionReplacement
from towr.domain.faith_creature_source_models import (
    CreatureCharacteristics,CreatureSkills,CreatureRangedFacts,FullCreatureSource,validate_creature_source,
)
from towr.domain.faith_miracle_reinforcement_models import (
    MiracleReinforcementSpec,MiracleArrival,MiraclePortalSide,CreatureNature,MiracleReinforcementDisposition,
)
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_summon_models import WhiteWolfAbilities,white_wolf_definition
from towr.domain.faith_undead_prayer_models import PortalSide,UndeadMind
from towr.domain.undead_creature_models import UndeadForm
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.npc_roster_models import NpcDefinition,NpcProtectionProfile
from towr.domain.ranged_weapon_profiles import RangedWeaponHands,RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import InlineProfile,Skill
from towr.domain.weapon_inventory_models import WeaponGrip


_EFFECTS={
    'prone_before_give_ground':ProneBeforeGiveGroundSpec,
    'nearby_targets_stagger':NearbyTargetsStaggerSpec,
    'condition_after_give_ground':ConditionAfterGiveGroundSpec,
    'condition_on_hit':ConditionOnHitSpec,
    'condition_on_give_ground_or_wound':ConditionOnGiveGroundOrWoundSpec,
}
_ATTACK={'id','source_rule_id','skill','test_profile','damage','range_min','range_max',
    'hands','ignores_armour','secondary_effects','condition_impact','hazard_impact'}
_CREATURE={'kind','gm_confirmation_id','characteristics','skills','speed','definition',
    'weapons','armour','tools','shield_hand','undead','can_fly','usable_hands','ranged','white_wolf_abilities'}


def _closed(raw,required,optional=()):
    if type(raw) is not dict:raise TypeError('source requires its exact JSON object')
    if not set(required)<=raw.keys() or raw.keys()-set(required)-set(optional):
        raise ValueError('source requires its complete closed declared fields')
    return raw


def _array(raw):
    if type(raw) is not list:raise TypeError('source requires its exact JSON array')
    return raw


def _enum(raw,kind):
    if type(raw) is not str:raise TypeError('source enum requires an exact JSON string')
    return kind(raw)


def _json(raw):
    if type(raw) is dict:
        if any(type(key) is not str for key in raw):raise TypeError('JSON source keys require exact strings')
        for value in raw.values():_json(value)
    elif type(raw) is list:
        for value in raw:_json(value)
    elif raw is not None and type(raw) not in (str,int,bool):
        raise TypeError('source requires exact JSON values and integer number tokens')


def _plain(raw):
    if isinstance(raw,Enum):return raw.value
    if type(raw) is dict:return {key:_plain(value) for key,value in raw.items()}
    if type(raw) in (tuple,list):return [_plain(value) for value in raw]
    return raw


def _profile(raw):
    raw=_closed(raw,{'dice','threshold','pool_cap'})
    return InlineProfile(raw['dice'],raw['threshold'],raw['pool_cap'])


def _condition(raw):
    raw=_closed(raw,{'condition','rule_id','classification'})
    return ConditionImpactSpec(_enum(raw['condition'],Condition),raw['rule_id'],
        _enum(raw['classification'],EffectClassification))


def _hazard(raw):
    raw=_closed(raw,{'rating','avoidance_skill','rule_id','inflicts_wound','failure_conditions',
        'classification','repeated_condition_replacements'})
    replacements=[]
    for row in _array(raw['repeated_condition_replacements']):
        row=_closed(row,{'condition','replacement','rule_id'})
        replacements.append(RepeatedConditionReplacement(_enum(row['condition'],Condition),
            _enum(row['replacement'],Condition),row['rule_id']))
    return HazardImpactSpec(raw['rating'],_enum(raw['avoidance_skill'],Skill),raw['rule_id'],
        raw['inflicts_wound'],tuple(_enum(value,Condition) for value in _array(raw['failure_conditions'])),
        _enum(raw['classification'],EffectClassification),tuple(replacements))


def _effect(raw):
    raw=_closed(raw,{'kind','rule_id'},{'condition','classification','affects_monstrosities','broken_recovery_threshold','also_when_staggered'})
    kind=raw['kind']
    if type(kind) is not str or kind not in _EFFECTS:raise ValueError('unknown finite secondary effect kind')
    if kind=='prone_before_give_ground':
        _closed(raw,{'kind','rule_id','affects_monstrosities'})
        return ProneBeforeGiveGroundSpec(raw['rule_id'],raw['affects_monstrosities'])
    if kind=='nearby_targets_stagger':
        _closed(raw,{'kind','rule_id'})
        return NearbyTargetsStaggerSpec(raw['rule_id'])
    extra = {}
    if kind == 'condition_after_give_ground':
        extra['broken_recovery_threshold'] = raw.get('broken_recovery_threshold',1)
    elif kind == 'condition_on_give_ground_or_wound':
        extra['also_when_staggered'] = raw.get('also_when_staggered',False)
    _closed(raw,{'kind','rule_id','condition','classification'},set(extra))
    return _EFFECTS[kind](_enum(raw['condition'],Condition),raw['rule_id'],
        _enum(raw['classification'],EffectClassification),**extra)


def _attack(raw):
    raw=_closed(raw,_ATTACK,{'gullet_impact','giant_throw_impact'})
    damage=raw['damage']
    if damage is not None:
        damage=_closed(damage,{'base','success_multiplier'})
        damage=DamageProfile(damage['base'],damage['success_multiplier'])
    return NpcAttackProfile(raw['id'],raw['source_rule_id'],_enum(raw['skill'],Skill),
        _profile(raw['test_profile']),damage,_enum(raw['range_min'],RangedWeaponRange),
        _enum(raw['range_max'],RangedWeaponRange),
        None if raw['hands'] is None else _enum(raw['hands'],RangedWeaponHands),
        raw['ignores_armour'],tuple(_effect(value) for value in _array(raw['secondary_effects'])),
        condition_impact=None if raw['condition_impact'] is None else _condition(raw['condition_impact']),
        hazard_impact=None if raw['hazard_impact'] is None else _hazard(raw['hazard_impact']),
        gullet_impact=raw.get('gullet_impact',False),giant_throw_impact=raw.get('giant_throw_impact',False))


def _definition(raw,*,path,error_type):
    from towr.adapters._talent_json import parse_acquired_talents,parse_talent_owner_facts
    raw=_closed(raw,{'kind'},{'id','source_rule_id','injury_policy','wound_limit','resilience',
        'attacks','protection','talents','talent_facts','groups','scrutiny','perception','monstrosity','brute_wounds','support','swarm','natural_combat'})
    if raw['kind']=='white_wolf':
        _closed(raw,{'kind'})
        return white_wolf_definition()
    if raw['kind']!='authored':raise ValueError('unknown finite creature definition kind')
    _closed(raw,{'kind','id','source_rule_id','injury_policy','wound_limit','resilience',
        'attacks','protection','talents','talent_facts'},{'groups','scrutiny','perception','monstrosity','brute_wounds','support','swarm','natural_combat'})
    resilience=_closed(raw['resilience'],{'toughness','bonus'},
        {'armoured','mundane_armour_ward','non_armour_bonus'})
    protection=[]
    for row in _array(raw['protection']):
        row=_closed(row,{'source_rule_id','skill','test_profile'})
        protection.append(NpcProtectionProfile(row['source_rule_id'],_enum(row['skill'],Skill),_profile(row['test_profile'])))
    from towr.adapters._hatred_json import parse_groups
    from towr.adapters._scrutiny_json import parse_scrutiny
    from towr.adapters._perception_json import parse_perception
    from towr.adapters._pc_melee_scenario_json import parse_monstrosity,parse_brute_wounds,parse_npc_support,parse_swarm,parse_natural_combat
    return NpcDefinition(raw['id'],raw['source_rule_id'],_enum(raw['injury_policy'],TargetInjuryPolicy),
        raw['wound_limit'],ResilienceProfile(**resilience),tuple(_attack(value) for value in _array(raw['attacks'])),
        tuple(protection),monstrosity=parse_monstrosity(raw.get('monstrosity'),path_prefix=path+'/monstrosity',error_type=error_type),
        brute_wounds=parse_brute_wounds(raw.get('brute_wounds'),path_prefix=path+'/brute_wounds',error_type=error_type),
        support=parse_npc_support(raw.get('support'),path_prefix=path+'/support',error_type=error_type),
        swarm=parse_swarm(raw.get('swarm'),path_prefix=path+'/swarm',error_type=error_type),
        natural_combat=parse_natural_combat(raw.get('natural_combat'),path_prefix=path+'/natural_combat',error_type=error_type),
        talents=parse_acquired_talents(raw['talents'],path=path+'/talents',error_type=error_type),
        talent_facts=None if raw['talent_facts'] is None else parse_talent_owner_facts(
            raw['talent_facts'],path=path+'/talent_facts',error_type=error_type),
        groups=parse_groups(raw.get('groups',[]),path=path+'/groups',error_type=error_type),
        scrutiny=parse_scrutiny(raw.get('scrutiny'),path=path+'/scrutiny',error_type=error_type),
        perception=parse_perception(raw.get('perception'),path=path+'/perception',error_type=error_type))


def _npc(raw,*,path,error_type):
    from towr.adapters._pc_melee_scenario_json import (
        parse_generated_components,parse_weapon_item_source,parse_armour_loadout,
    )
    from towr.adapters._tool_json import parse_tool_item_sources
    raw=_closed(raw,{'kind'},{'components','talisman','enchanted_items','consumables',*(_CREATURE-{'kind'})})
    if raw['kind']=='generated':
        _closed(raw,{'kind','components'})
        allowed={item.name for item in fields(GeneratedNpc)}-{'wizard'}|{'magic'}
        _closed(raw['components'],{'weapons','abilities','talents'},allowed)
        return parse_generated_components(raw['components'],path_prefix=path+'/components',error_type=error_type)
    if raw['kind']!='creature':raise ValueError('unknown finite reinforcement NPC source kind')
    _closed(raw,_CREATURE,{'talisman','enchanted_items','consumables'})
    stats=_closed(raw['characteristics'],{item.name for item in fields(CreatureCharacteristics)})
    skills=_closed(raw['skills'],{item.name for item in fields(CreatureSkills)})
    abilities=raw['white_wolf_abilities']
    if abilities is not None:
        _closed(abilities,{'kind'})
        if abilities['kind']!='white_wolf':raise ValueError('unknown canonical creature ability marker')
        abilities=WhiteWolfAbilities()
    ranged=raw['ranged']
    if ranged is not None:
        ranged=_closed(ranged,{'ammunition_supply_confirmed','has_blackpowder_lore','has_blackpowder_kit'})
        ranged=CreatureRangedFacts(ranged['ammunition_supply_confirmed'],ranged['has_blackpowder_lore'],
            ranged['has_blackpowder_kit'])
    return FullCreatureSource(raw['gm_confirmation_id'],CreatureCharacteristics(**stats),CreatureSkills(**skills),
        _enum(raw['speed'],MovementSpeed),_definition(raw['definition'],path=path+'/definition',error_type=error_type),
        tuple(parse_weapon_item_source(value,path_prefix=path+f'/weapons/{index}',error_type=error_type)
            for index,value in enumerate(_array(raw['weapons']))),
        parse_armour_loadout(raw['armour'],path_prefix=path+'/armour',error_type=error_type),
        parse_tool_item_sources(raw['tools'],path_prefix=path+'/tools',error_type=error_type),
        None if raw['shield_hand'] is None else _enum(raw['shield_hand'],WeaponGrip),raw['undead'],raw['can_fly'],
        usable_hands=tuple(_enum(hand,WeaponGrip) for hand in _array(raw['usable_hands'])),
        ranged=ranged,
        talisman=parse_talisman(raw.get('talisman'),path=path+'/talisman',error_type=error_type),
        enchanted_items=parse_enchanted_items(raw.get('enchanted_items'),path=path+'/enchanted_items',error_type=error_type),
        consumables=parse_consumables(raw.get('consumables',[]),path=path+'/consumables',error_type=error_type),
        white_wolf_abilities=abilities)


def parse_reinforcements(raw,*,path,error_type)->tuple[MiracleReinforcementSpec,...]:
    try:
        _json(raw)
        result=[];seen=set()
        for index,row in enumerate(_array(raw)):
            item_path=path+'/'+str(index)
            row=_closed(row,{'id','npc','arrival','disposition','nature'},optional={'conscious','undead','undead_mind','undead_form','shallya_merciful','beast_or_monster'})
            arrival=_closed(row['arrival'],{'zone_id','close_actor_ids','portal_sides'})
            sides=[]
            for side in _array(arrival['portal_sides']):
                side=_closed(side,{'boundary_id','side'})
                sides.append(MiraclePortalSide(side['boundary_id'],_enum(side['side'],PortalSide)))
            spec=MiracleReinforcementSpec(row['id'],_npc(row['npc'],path=item_path+'/npc',error_type=error_type),
                MiracleArrival(arrival['zone_id'],tuple(_array(arrival['close_actor_ids'])),tuple(sides)),
                _enum(row['disposition'],MiracleReinforcementDisposition),nature=_enum(row['nature'],CreatureNature),
                conscious=row.get('conscious'),undead=row.get('undead'),shallya_merciful=row.get('shallya_merciful'),
                beast_or_monster=row.get('beast_or_monster'),undead_mind=(None
                    if row.get('undead_mind') is None else _enum(row['undead_mind'],UndeadMind)),
                undead_form=None if 'undead_form' not in row else _enum(row['undead_form'],UndeadForm))
            if spec.id in seen:raise ValueError('reinforcement sources cannot duplicate their actual IDs')
            seen.add(spec.id);result.append(spec)
        return tuple(result)
    except error_type:raise
    except (TypeError,ValueError,KeyError) as error:
        raise error_type(Code.INVALID_INPUT,str(error),path=locals().get('item_path',path)) from error


def _definition_document(definition):
    from towr.adapters._talent_json import acquired_talents_document,talent_owner_facts_document
    if _same(definition,white_wolf_definition()):return {'kind':'white_wolf'}
    attacks=[]
    for attack in definition.attacks:
        row=_plain(asdict(attack));effects=[]
        if not attack.gullet_impact:del row['gullet_impact']
        if not attack.giant_throw_impact:del row['giant_throw_impact']
        for effect in attack.secondary_effects:
            kind=next((key for key,cls in _EFFECTS.items() if type(effect) is cls),None)
            if kind is None:raise TypeError('unsupported finite creature secondary effect')
            effects.append(dict(kind=kind,**_plain(asdict(effect))))
        row['secondary_effects']=effects;attacks.append(row)
    from towr.adapters._hatred_json import groups_document
    from towr.adapters._scrutiny_json import scrutiny_document
    from towr.adapters._perception_json import perception_document
    return dict(kind='authored',id=definition.id,source_rule_id=definition.source_rule_id,
        injury_policy=definition.injury_policy.value,wound_limit=definition.wound_limit,
        resilience=resilience_document(definition.resilience),attacks=attacks,
        protection=_plain([asdict(value) for value in definition.protection]),
        talents=acquired_talents_document(definition.talents),
        talent_facts=None if definition.talent_facts is None else talent_owner_facts_document(definition.talent_facts),
        groups=groups_document(definition.groups),scrutiny=scrutiny_document(definition.scrutiny),
        perception=perception_document(definition.perception),
        **({'brute_wounds':_plain(asdict(definition.brute_wounds))} if definition.brute_wounds is not None else {}),
        **({'support':_plain(asdict(definition.support))} if definition.support is not None else {}),
        **({'swarm':_plain(asdict(definition.swarm))} if definition.swarm is not None else {}),
        **({'natural_combat':_plain(asdict(definition.natural_combat))} if definition.natural_combat is not None else {}),
        **({'monstrosity':_plain(asdict(definition.monstrosity))} if definition.monstrosity is not None else {}))


def _npc_document(source):
    from towr.adapters._pc_melee_scenario_json import generated_components_document,weapon_item_source_document
    from towr.adapters._tool_json import tool_item_sources_document
    validate_creature_source(source)
    if type(source) is GeneratedNpc:return dict(kind='generated',components=generated_components_document(source))
    document = dict(kind='creature',gm_confirmation_id=source.gm_confirmation_id,
        characteristics=asdict(source.characteristics),skills=asdict(source.skills),speed=source.speed.value,
        definition=_definition_document(source.definition),weapons=[weapon_item_source_document(item) for item in source.weapons],
        armour=_plain(asdict(source.armour)),tools=tool_item_sources_document(source.tools),
        shield_hand=None if source.shield_hand is None else source.shield_hand.value,undead=source.undead,
        can_fly=source.can_fly,usable_hands=[hand.value for hand in source.usable_hands],
        ranged=None if source.ranged is None else asdict(source.ranged),
        white_wolf_abilities=None if source.white_wolf_abilities is None else {'kind':'white_wolf'})
    items=enchanted_items_document(source.enchanted_items)
    if items:document['enchanted_items']=items
    if source.consumables:document['consumables']=consumables_document(source.consumables)
    if source.talisman is not None:
        document['talisman']=talisman_document(source.talisman)
    return document


def reinforcements_document(specs)->list:
    if type(specs) is not tuple:raise TypeError('reinforcement output retains its immutable source bank')
    result=[];seen=set()
    for spec in specs:
        if type(spec) is not MiracleReinforcementSpec or not _same(spec,replace(spec)):
            raise TypeError('reinforcement output retains its full exact canonical source')
        if spec.id in seen:raise ValueError('reinforcement output cannot duplicate its actual ID')
        seen.add(spec.id)
        result.append(dict(id=spec.id,npc=_npc_document(spec.npc),arrival=dict(zone_id=spec.arrival.zone_id,
            close_actor_ids=list(spec.arrival.close_actor_ids),portal_sides=[dict(boundary_id=row.boundary_id,side=row.side.value)
                for row in spec.arrival.portal_sides]),disposition=spec.disposition.value,nature=spec.nature.value,
            conscious=spec.conscious,undead=spec.undead,shallya_merciful=spec.shallya_merciful,
            undead_mind=None if spec.undead_mind is None else spec.undead_mind.value))
        if spec.beast_or_monster is not None:
            result[-1]['beast_or_monster'] = spec.beast_or_monster
        if spec.undead_form is not None:
            result[-1]['undead_form'] = spec.undead_form.value
    return result

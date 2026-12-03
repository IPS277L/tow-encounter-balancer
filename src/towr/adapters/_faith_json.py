"""Current JSON1 owner/scene Faith facts; no execution or implicit defaults."""
from dataclasses import replace

from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact,FaithSceneContext
from towr.domain.faith_terminal_wound_models import MorrLimb,MorrTorsoOutcome,MorrTerminalWoundFacts,FaithTerminalRestorationOutcome
from towr.domain.injury_models import WoundEntryId
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentState,FaithAilmentKind,FaithAilmentPenalty,FaithBitterTreatmentFacts
from towr.domain.condition_models import Condition
from towr.domain.test_models import Skill
from towr.domain.minion_defeat_models import NpcDefeatDisposition


_FIELDS=frozenset(('gm_confirmation_id','strictures_observed','miracles_spent'))


def parse_faith_battle_source(raw)->FaithBattleSource|None:
    if raw is None:
        return None
    if type(raw) is not dict:
        raise TypeError('faith requires its explicit object or null')
    if raw.keys()!=_FIELDS:
        raise ValueError('faith requires exactly gm_confirmation_id, strictures_observed and miracles_spent')
    return FaithBattleSource(raw['gm_confirmation_id'],raw['strictures_observed'],raw['miracles_spent'])


def faith_battle_source_document(source:FaithBattleSource|None)->dict|None:
    if source is None:
        return None
    if type(source) is not FaithBattleSource:
        raise TypeError('faith output requires its actual typed source or None')
    replace(source)
    return dict(gm_confirmation_id=source.gm_confirmation_id,
        strictures_observed=source.strictures_observed,miracles_spent=source.miracles_spent)


_SCENE_FIELDS=frozenset(('gm_confirmation_id','consciousness','terminal_wounds'))
_CREATURE_FIELDS=frozenset(('actor_id','undead'))
_CONSCIOUSNESS_FIELDS=frozenset(('id','actor_id','conscious'))
_TERMINAL_FIELDS=frozenset(('id','gm_confirmation_id','target_id','entry_id','crushed_limbs',
    'severed_limbs','torso','conscious','usable_hands','voluntary_actions_allowed',
    'voluntary_movement_allowed','body_destroyed'))
_RESTORATION_FIELDS=frozenset(('id','gm_confirmation_id','target_id','entry_id','conscious',
    'usable_hands','voluntary_actions_allowed','voluntary_movement_allowed'))
_AILMENT_FIELDS=frozenset(('id','gm_confirmation_id','kind','conditions','penalties'))
_TREATMENT_FIELDS=frozenset(('id','gm_confirmation_id','actor_id','target_id',
    'available_ailment_ids','complication_on_success_counts'))


def _object(raw,fields,label):
    if type(raw) is not dict:raise TypeError(label+' requires an exact JSON object')
    if raw.keys()!=fields:raise ValueError(label+' requires exactly its declared fields')
    return raw


def _array(raw,label):
    if type(raw) is not list:raise TypeError(label+' requires an exact JSON array')
    return raw


def _enum(raw,kind,label):
    if type(raw) is not str:raise TypeError(label+' requires an exact enum string')
    return kind(raw)


def _terminal_facts(raw):
    row=_object(raw,_TERMINAL_FIELDS,'terminal Wound facts')
    return MorrTerminalWoundFacts(row['id'],row['gm_confirmation_id'],row['target_id'],
        _enum(row['entry_id'],WoundEntryId,'Wound entry'),
        tuple(_enum(value,MorrLimb,'crushed limb') for value in _array(row['crushed_limbs'],'crushed limbs')),
        tuple(_enum(value,MorrLimb,'severed limb') for value in _array(row['severed_limbs'],'severed limbs')),
        _enum(row['torso'],MorrTorsoOutcome,'torso outcome'),row['conscious'],
        tuple(_enum(value,WeaponGrip,'usable hand') for value in _array(row['usable_hands'],'usable hands')),
        row['voluntary_actions_allowed'],row['voluntary_movement_allowed'],row['body_destroyed'])


def _ailment_state(raw):
    row=_object(raw,frozenset(('actor_id','ailments')),'initial ailment body')
    ailments=[]
    for value in _array(row['ailments'],'actual ailments'):
        value=_object(value,_AILMENT_FIELDS,'actual ailment')
        conditions=tuple(_enum(item,Condition,'ailment Condition') for item in _array(value['conditions'],'ailment Conditions'))
        if len(set(conditions))!=len(conditions):raise ValueError('initial ailment Conditions cannot repeat')
        penalties=[]
        for penalty in _array(value['penalties'],'ailment penalties'):
            penalty=_object(penalty,frozenset(('skill','amount')),'ailment penalty')
            penalties.append(FaithAilmentPenalty(_enum(penalty['skill'],Skill,'ailment Skill'),penalty['amount']))
        ailments.append(FaithAilment(value['id'],value['gm_confirmation_id'],
            _enum(value['kind'],FaithAilmentKind,'ailment kind'),frozenset(conditions),tuple(penalties)))
    return FaithAilmentState(row['actor_id'],tuple(ailments))


def _bitter_treatment(raw):
    if type(raw) is not dict:raise TypeError('actual GM treatment context requires an exact JSON object')
    if not _TREATMENT_FIELDS<=raw.keys() or raw.keys()-_TREATMENT_FIELDS-{'priest_defeat_disposition'}:
        raise ValueError('actual GM treatment context requires its declared fields')
    row=raw
    disposition=row.get('priest_defeat_disposition')
    return FaithBitterTreatmentFacts(row['id'],row['gm_confirmation_id'],row['actor_id'],row['target_id'],
        tuple(_array(row['available_ailment_ids'],'available treatment ailments')),
        tuple(_array(row['complication_on_success_counts'],'GM Complication success counts')),
        None if disposition is None else _enum(disposition,NpcDefeatDisposition,'GM priest defeat disposition'))


def parse_faith_scene_context(raw)->FaithSceneContext|None:
    if raw is None:return None
    if type(raw) is not dict:raise TypeError('Faith scene requires an exact JSON object')
    if not _SCENE_FIELDS<=raw.keys() or raw.keys()-_SCENE_FIELDS-{'creatures','terminal_restorations','world','ailments','ailment_treatments','portal_scene','summon_defeat_disposition','summon_arrival_same_portal_side_confirmed','martyr_defeat_disposition','nearby_profile_defeat_disposition','miracle_offers','shallya_merciful_actor_ids'}:
        raise ValueError('Faith scene requires its declared fields and optional creatures')
    row=raw
    consciousness=[]
    for value in _array(row['consciousness'],'consciousness facts'):
        value=_object(value,_CONSCIOUSNESS_FIELDS,'consciousness fact')
        consciousness.append(FaithConsciousnessFact(value['id'],value['actor_id'],value['conscious']))
    creatures=[]
    for value in _array(row.get('creatures',[]),'creature facts'):
        value=_object(value,_CREATURE_FIELDS,'creature fact')
        creatures.append(FaithCreatureFact(value['actor_id'],value['undead']))
    restorations=[]
    for value in _array(row.get('terminal_restorations',[]),'terminal restoration outcomes'):
        value=_object(value,_RESTORATION_FIELDS,'terminal restoration outcome')
        restorations.append(FaithTerminalRestorationOutcome(value['id'],value['gm_confirmation_id'],
            value['target_id'],_enum(value['entry_id'],WoundEntryId,'restored Wound entry'),value['conscious'],
            tuple(_enum(hand,WeaponGrip,'restored usable hand') for hand in _array(value['usable_hands'],'restored hands')),
            value['voluntary_actions_allowed'],value['voluntary_movement_allowed']))
    from towr.adapters._faith_world_json import parse_faith_world_context
    from towr.adapters.ranged_json_errors import RangedInputError
    try:world=parse_faith_world_context(row.get('world'))
    except RangedInputError as error:raise ValueError(str(error)) from error
    from towr.adapters._faith_portal_json import parse_faith_portal_scene
    from towr.adapters._faith_miracle_json import parse_faith_miracle_offers
    disposition=row.get('summon_defeat_disposition')
    return FaithSceneContext(row['gm_confirmation_id'],tuple(consciousness),
        tuple(_terminal_facts(value) for value in _array(row['terminal_wounds'],'terminal Wound facts')),
        tuple(creatures),tuple(restorations),world,
        tuple(_ailment_state(value) for value in _array(row.get('ailments',[]),'initial ailment bodies')),
        tuple(_bitter_treatment(value) for value in _array(row.get('ailment_treatments',[]),'GM treatment contexts')),
        portal_scene=parse_faith_portal_scene(row.get('portal_scene')),
        miracle_offers=parse_faith_miracle_offers(row.get('miracle_offers')),
        shallya_merciful_actor_ids=(None if row.get('shallya_merciful_actor_ids') is None else
            tuple(_array(row['shallya_merciful_actor_ids'],'Shallya merciful Human attackers'))),
        summon_arrival_same_portal_side_confirmed=row.get('summon_arrival_same_portal_side_confirmed',False),
        martyr_defeat_disposition=None if row.get('martyr_defeat_disposition') is None else
            _enum(row['martyr_defeat_disposition'],NpcDefeatDisposition,'GM Martyr profile defeat disposition'),
        nearby_profile_defeat_disposition=None if row.get('nearby_profile_defeat_disposition') is None else
            _enum(row['nearby_profile_defeat_disposition'],NpcDefeatDisposition,'GM nearby profile defeat disposition'),
        summon_defeat_disposition=None if disposition is None else
            _enum(disposition,NpcDefeatDisposition,'GM summoned profile defeat disposition'))


def faith_scene_context_document(source:FaithSceneContext|None)->dict|None:
    if source is None:return None
    if type(source) is not FaithSceneContext:
        raise TypeError('Faith scene output requires its exact typed source or None')
    if replace(source)!=source:raise ValueError('Faith scene output changed its canonical facts')
    document=dict(gm_confirmation_id=source.gm_confirmation_id,
        consciousness=[dict(id=fact.id,actor_id=fact.actor_id,conscious=fact.conscious)
            for fact in source.consciousness],
        terminal_wounds=[dict(id=fact.id,gm_confirmation_id=fact.gm_confirmation_id,target_id=fact.target_id,
            entry_id=fact.entry_id.value,crushed_limbs=[limb.value for limb in fact.crushed_limbs],
            severed_limbs=[limb.value for limb in fact.severed_limbs],torso=fact.torso.value,
            conscious=fact.conscious,usable_hands=[hand.value for hand in fact.usable_hands],
            voluntary_actions_allowed=fact.voluntary_actions_allowed,
            voluntary_movement_allowed=fact.voluntary_movement_allowed,body_destroyed=fact.body_destroyed)
            for fact in source.terminal_wounds])
    if source.creatures:
        document['creatures']=[dict(actor_id=fact.actor_id,undead=fact.undead) for fact in source.creatures]
    if source.shallya_merciful_actor_ids is not None:
        document['shallya_merciful_actor_ids']=list(source.shallya_merciful_actor_ids)
    if source.terminal_restorations:
        document['terminal_restorations']=[dict(id=fact.id,gm_confirmation_id=fact.gm_confirmation_id,
            target_id=fact.target_id,entry_id=fact.entry_id.value,conscious=fact.conscious,
            usable_hands=[hand.value for hand in fact.usable_hands],
            voluntary_actions_allowed=fact.voluntary_actions_allowed,
            voluntary_movement_allowed=fact.voluntary_movement_allowed) for fact in source.terminal_restorations]
    if source.world is not None:
        from towr.adapters._faith_world_json import faith_world_context_document
        document['world']=faith_world_context_document(source.world)
    if source.ailments:
        if any(row.transferred for row in source.ailments):
            raise ValueError('initial ailments cannot invent transferred Prayer symptoms')
        document['ailments']=[dict(actor_id=row.actor_id,ailments=[dict(
            id=item.id,gm_confirmation_id=item.gm_confirmation_id,kind=item.kind.value,
            conditions=sorted(condition.value for condition in item.conditions),
            penalties=[dict(skill=penalty.skill.value,amount=penalty.amount) for penalty in item.penalties])
            for item in row.ailments]) for row in source.ailments]
    if source.ailment_treatments:
        document['ailment_treatments']=[dict(id=row.id,gm_confirmation_id=row.gm_confirmation_id,
            actor_id=row.actor_id,target_id=row.target_id,available_ailment_ids=list(row.available_ailment_ids),
            complication_on_success_counts=list(row.complication_on_success_counts),
            priest_defeat_disposition=None if row.priest_defeat_disposition is None else row.priest_defeat_disposition.value)
            for row in source.ailment_treatments]
    if source.portal_scene is not None:
        from towr.adapters._faith_portal_json import faith_portal_scene_document
        document['portal_scene']=faith_portal_scene_document(source.portal_scene)
    if source.summon_defeat_disposition is not None:
        document['summon_defeat_disposition']=source.summon_defeat_disposition.value
    if source.martyr_defeat_disposition is not None:
        document['martyr_defeat_disposition']=source.martyr_defeat_disposition.value
    if source.nearby_profile_defeat_disposition is not None:
        document['nearby_profile_defeat_disposition']=source.nearby_profile_defeat_disposition.value
    if source.summon_arrival_same_portal_side_confirmed:
        document['summon_arrival_same_portal_side_confirmed']=True
    if source.miracle_offers:
        from towr.adapters._faith_miracle_json import faith_miracle_offers_document
        document['miracle_offers']=faith_miracle_offers_document(source.miracle_offers)
    return document

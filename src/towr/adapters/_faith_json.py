"""Current JSON1 owner/scene Faith facts; no execution or implicit defaults."""
from dataclasses import replace

from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithSceneContext
from towr.domain.faith_terminal_wound_models import MorrLimb,MorrTorsoOutcome,MorrTerminalWoundFacts
from towr.domain.injury_models import WoundEntryId
from towr.domain.weapon_inventory_models import WeaponGrip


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
_CONSCIOUSNESS_FIELDS=frozenset(('id','actor_id','conscious'))
_TERMINAL_FIELDS=frozenset(('id','gm_confirmation_id','target_id','entry_id','crushed_limbs',
    'severed_limbs','torso','conscious','usable_hands','voluntary_actions_allowed',
    'voluntary_movement_allowed','body_destroyed'))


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


def parse_faith_scene_context(raw)->FaithSceneContext|None:
    if raw is None:return None
    row=_object(raw,_SCENE_FIELDS,'Faith scene')
    consciousness=[]
    for value in _array(row['consciousness'],'consciousness facts'):
        value=_object(value,_CONSCIOUSNESS_FIELDS,'consciousness fact')
        consciousness.append(FaithConsciousnessFact(value['id'],value['actor_id'],value['conscious']))
    return FaithSceneContext(row['gm_confirmation_id'],tuple(consciousness),
        tuple(_terminal_facts(value) for value in _array(row['terminal_wounds'],'terminal Wound facts')))


def faith_scene_context_document(source:FaithSceneContext|None)->dict|None:
    if source is None:return None
    if type(source) is not FaithSceneContext:
        raise TypeError('Faith scene output requires its exact typed source or None')
    if replace(source)!=source:raise ValueError('Faith scene output changed its canonical facts')
    return dict(gm_confirmation_id=source.gm_confirmation_id,
        consciousness=[dict(id=fact.id,actor_id=fact.actor_id,conscious=fact.conscious)
            for fact in source.consciousness],
        terminal_wounds=[dict(id=fact.id,gm_confirmation_id=fact.gm_confirmation_id,target_id=fact.target_id,
            entry_id=fact.entry_id.value,crushed_limbs=[limb.value for limb in fact.crushed_limbs],
            severed_limbs=[limb.value for limb in fact.severed_limbs],torso=fact.torso.value,
            conscious=fact.conscious,usable_hands=[hand.value for hand in fact.usable_hands],
            voluntary_actions_allowed=fact.voluntary_actions_allowed,
            voluntary_movement_allowed=fact.voluntary_movement_allowed,body_destroyed=fact.body_destroyed)
            for fact in source.terminal_wounds])

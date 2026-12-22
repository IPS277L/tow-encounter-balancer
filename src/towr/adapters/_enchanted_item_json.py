"""Shared closed source of Enchanted Items and potion supplies."""
from dataclasses import asdict
from enum import Enum

from towr.adapters._json_common import build_value
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code
from towr.domain.enchanted_item_models import (EnchantedItems, TankardEvent, TankardEventKind,
    WhisperBreath, WhisperBreathKind, WhisperUse, GauntletChallenge, GauntletPickup, HailArrowUse)
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.potion_models import ConsumableItem, ConsumableKind


def parse_consumables(rows, *, path, error_type):
    if type(rows) is not list:
        raise error_type(Code.INVALID_INPUT,'Consumables require an explicit array.',path=path)
    result=[]
    for index,row in enumerate(rows):
        entry=f'{path}/{index}'
        if type(row) is not dict or set(row)!={'id','kind','quantity','characteristic'}:
            raise error_type(Code.INVALID_INPUT,'Consumable requires its complete closed source.',path=entry)
        kind=build_value(error_type,entry+'/kind',ConsumableKind,row['kind'])
        result.append(build_value(error_type,entry,ConsumableItem,**dict(row,kind=kind)))
    return tuple(result)


def consumables_document(rows):
    return [dict(id=row.id,kind=row.kind.value,quantity=row.quantity,characteristic=row.characteristic) for row in rows]


def _closed_item(raw, required, optional, path, error_type):
    if type(raw) is not dict or not required <= raw.keys() or raw.keys()-required-optional:
        raise error_type(Code.INVALID_INPUT,'Enchanted item requires its closed source.',path=path)
    return dict(raw)


def _item_body(fields,key,path,error_type):
    if key in fields:
        fields[key]=build_value(error_type,f'{path}/{key}',BilocationBody,fields[key])


def parse_platter_arrival_source(raw, *, path, error_type):
    from towr.domain.pc_platter_models import PlatterArrivalKind, PlatterArrivalSource
    reference = _closed_item(raw, {'kind', 'owner_id'}, {'occurrence', 'source_id', 'reinforcement_id'},
        path, error_type)
    reference['kind'] = build_value(error_type, path+'/kind', PlatterArrivalKind, reference['kind'])
    return build_value(error_type, path, PlatterArrivalSource, **reference)


def parse_platter(raw, *, path, error_type):
    if raw is None:
        return None
    from towr.domain.pc_platter_models import (PlatterOfPeace,PlatterDiner,PlatterEndReason)
    fields=_closed_item(raw,{'id','gm_confirmation_id','diners'}, {'end_round','end_reason'},path,error_type)
    diners=[]
    for index,row in enumerate(fields['diners']):
        entry=f'{path}/diners/{index}'
        diner=_closed_item(row,set(),{'actor_id','arrival_source','first_round','last_round','body'},entry,error_type)
        if 'arrival_source' in diner:
            diner['arrival_source'] = parse_platter_arrival_source(diner['arrival_source'],
                path=entry+'/arrival_source', error_type=error_type)
        _item_body(diner,'body',entry,error_type)
        diners.append(build_value(error_type,entry,PlatterDiner,**diner))
    fields['diners']=tuple(diners)
    if 'end_reason' in fields:
        fields['end_reason']=build_value(error_type,path+'/end_reason',PlatterEndReason,fields['end_reason'])
    return build_value(error_type,path,PlatterOfPeace,**fields)


def _source_document(value):
    if isinstance(value,Enum):
        return value.value
    if isinstance(value,dict):
        return {key:_source_document(item) for key,item in value.items() if item is not None}
    if isinstance(value,(tuple,list)):
        return [_source_document(item) for item in value]
    return value


def platter_document(source):
    return _source_document(asdict(source))


def parse_ring(raw,*,path,error_type):
    from towr.domain.pc_taal_ring_models import RingOfTaal,RingOfTaalCast,RingOfTaalObservance
    fields=_closed_item(raw,{'strictures_observed'},{'casts','observance_events'},path,error_type)
    casts=[]
    for index,row in enumerate(fields.get('casts',())):
        entry=f'{path}/casts/{index}'
        cast=_closed_item(row,{'id','round_number'},{'body'},entry,error_type)
        _item_body(cast,'body',entry,error_type)
        casts.append(build_value(error_type,entry,RingOfTaalCast,**cast))
    observances=tuple(build_value(error_type,f'{path}/observance_events/{index}',RingOfTaalObservance,
        **_closed_item(row,{'id','round_number','strictures_observed'},set(),f'{path}/observance_events/{index}',error_type))
        for index,row in enumerate(fields.get('observance_events',())))
    return build_value(error_type,path,RingOfTaal,fields['strictures_observed'],tuple(casts),observances)


def parse_horn_use(raw,*,path,error_type):
    from towr.domain.pc_silver_horn_models import SilverHornUse,SilverHornRecipient,SilverHornChoice
    fields=_closed_item(raw,{'id','round_number','recipients'},{'body'},path,error_type)
    _item_body(fields,'body',path,error_type)
    recipients=[]
    for index,row in enumerate(fields['recipients']):
        entry=f'{path}/recipients/{index}'
        recipient=_closed_item(row,{'actor_id','choice'},{'enemy_id','zone_id','body','enemy_body'},entry,error_type)
        for key in ('body','enemy_body'):
            _item_body(recipient,key,entry,error_type)
        recipient['choice']=build_value(error_type,entry+'/choice',SilverHornChoice,recipient['choice'])
        recipients.append(build_value(error_type,entry,SilverHornRecipient,**recipient))
    fields['recipients']=tuple(recipients)
    return build_value(error_type,path,SilverHornUse,**fields)


def parse_enchanted_items(raw, *, path, error_type):
    if raw is None:
        return EnchantedItems()
    if type(raw) is not dict or raw.keys()-{'tankard','tankard_events','whisper_uses','whisper_breaths',
            'flying_carpet','carpet_body','carpet_mount_rounds','carpet_dismount_rounds','gauntlet','gauntlet_challenges','gauntlet_pickups','hail_arrows','ring_of_taal','silver_horn','silver_horn_uses'}:
        raise error_type(Code.INVALID_INPUT,'Enchanted Items require their closed source.',path=path)
    values=dict(raw)
    if 'carpet_body' in values:
        values['carpet_body']=build_value(error_type,path+'/carpet_body',BilocationBody,values['carpet_body'])
    for key in ('carpet_mount_rounds','carpet_dismount_rounds'):
        rows=raw.get(key,[])
        if type(rows) is not list:
            raise error_type(Code.INVALID_INPUT,'Carpet declarations require an array.',path=path+'/'+key)
        values[key]=tuple(rows)
    for key, cls, enum in (('tankard_events',TankardEvent,TankardEventKind),
            ('whisper_uses',WhisperUse,None),('whisper_breaths',WhisperBreath,WhisperBreathKind),
            ('gauntlet_challenges',GauntletChallenge,None),('gauntlet_pickups',GauntletPickup,None),
            ('hail_arrows',HailArrowUse,None)):
        rows=raw.get(key,[])
        if type(rows) is not list:
            raise error_type(Code.INVALID_INPUT,'Enchanted Item events require an array.',path=path+'/'+key)
        result=[]
        for index,row in enumerate(rows):
            entry=f'{path}/{key}/{index}'
            required={'id','round_number'} if enum is None else {'id','round_number','kind','gm_confirmation_id'}
            required |= ({'target_id'} if cls is GauntletChallenge else {'owner_id'} if cls is GauntletPickup
                else {'weapon_source_id','target_id'} if cls is HailArrowUse else set())
            allowed=required|{'body'}|({'liquid_id','potable','alcohol_exposure_id'} if cls is TankardEvent else set())
            if cls in (GauntletChallenge,HailArrowUse):allowed.add('target_body')
            if cls is HailArrowUse:allowed.update(('sturdy_bow_confirmation_id','window'))
            if type(row) is not dict or not required<=row.keys() or row.keys()-allowed:
                raise error_type(Code.INVALID_INPUT,'Enchanted Item event requires its complete closed source.',path=entry)
            fields=dict(row)
            if cls is HailArrowUse and 'window' in fields:
                from towr.domain.enchanted_item_models import HailArrowWindow
                fields['window']=build_value(error_type,entry+'/window',HailArrowWindow,fields['window'])
            for name in ('body','target_body'):
                if name in fields:
                    fields[name]=build_value(error_type,entry+'/'+name,BilocationBody,fields[name])
            if enum is not None:
                fields['kind']=build_value(error_type,entry+'/kind',enum,fields['kind'])
            result.append(build_value(error_type,entry,cls,**fields))
        values[key]=tuple(result)
    if 'ring_of_taal' in raw:
        values['ring_of_taal']=parse_ring(raw['ring_of_taal'],path=path+'/ring_of_taal',error_type=error_type)
    values['silver_horn_uses']=tuple(parse_horn_use(row,path=f'{path}/silver_horn_uses/{index}',error_type=error_type)
        for index,row in enumerate(raw.get('silver_horn_uses',())))
    return build_value(error_type,path,EnchantedItems,**values)


def enchanted_items_document(source):
    document={key:True for key in ('tankard','flying_carpet','gauntlet','silver_horn') if getattr(source,key)}
    if source.ring_of_taal is not None:
        document['ring_of_taal']=_source_document(asdict(source.ring_of_taal))
    if source.silver_horn_uses:
        document['silver_horn_uses']=_source_document(tuple(asdict(row) for row in source.silver_horn_uses))
    if source.carpet_body is not None:document['carpet_body']=source.carpet_body.value
    for key in ('carpet_mount_rounds','carpet_dismount_rounds'):
        if getattr(source,key):document[key]=list(getattr(source,key))
    for key in ('tankard_events','whisper_uses','whisper_breaths','gauntlet_challenges','gauntlet_pickups','hail_arrows'):
        rows=getattr(source,key)
        if rows:
            document[key]=[{name:(value.value if isinstance(value,Enum) else value)
                for name,value in asdict(row).items() if value is not None} for row in rows]
    return document

"""Current PC JSON1 initial GM spells, rebuilt from canonical book components."""
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_bilocation_models import InitialSpellBody, PcInitialSpellBody
from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionMethod
from towr.adapters.ranged_json_errors import RangedInputErrorCode


def _parse_bound_weapon(raw):
    if raw is None:
        return None
    if type(raw) is not dict or raw.get('kind')!='weapon':
        raise ValueError('bound_object requires the actual weapon binding object')
    return PcBoundWeaponSeed(raw['owner_actor_id'],raw['source_item_id'],raw['unit_index'],
        raw['gm_confirmation_id'],BoundSpellObjectDestructionMethod(raw['method']),
        raw['required_successes'],raw['hands_required'],raw.get('obstacle_confirmation_id'))


def parse_initial_spell_seeds(raw,*,path,error_type):
    seeds=[]
    for index,item in enumerate(raw):
        try:
            seeds.append(PcInitialSpellSeed(item['instance_id'],item['spell'],item['caster_id'],item['potency'],
                tuple(item['recipient_ids']),item['gm_confirmation_id'],tuple(item['accessible_actor_ids']),
                bound_object=_parse_bound_weapon(item.get('bound_object')),
                remaining_turns=item.get('remaining_turns'), cast_zone_id=item.get('cast_zone_id'),
                weapon_source_item_id=item.get('weapon_source_item_id'),
                ammunition_batch_id=item.get('ammunition_batch_id'),
                target_zone_ids=tuple(item.get('target_zone_ids',())),
                target_item_ids=tuple(item.get('target_item_ids',())),
                recipient_bodies=tuple(PcInitialSpellBody(row['actor_id'],InitialSpellBody(row['body']))
                    for row in item.get('recipient_bodies',())),
                remaining_days=item.get('remaining_days'),ring_cast=item.get('ring_cast',False)))
        except (TypeError,ValueError,KeyError) as error:
            raise error_type(RangedInputErrorCode.INVALID_INPUT,str(error),path=f'{path}/{index}') from error
    return tuple(seeds)


def parse_initial_ongoing_spells(raw,scenario,*,path,error_type):
    rows=[]
    for index,seed in enumerate(parse_initial_spell_seeds(raw,path=path,error_type=error_type)):
        try:
            rows.append(seed.bind(scenario))
        except (TypeError,ValueError,KeyError) as error:
            raise error_type(RangedInputErrorCode.INVALID_INPUT,str(error),path=f'{path}/{index}') from error
    return tuple(rows)


def initial_ongoing_spells_document(rows):
    result=[]
    for row in rows:
        seed=PcInitialSpellSeed.from_initial(row)
        item=dict(instance_id=seed.instance_id,spell=seed.spell,caster_id=seed.caster_id,potency=seed.potency,
            recipient_ids=list(seed.recipient_ids),gm_confirmation_id=seed.gm_confirmation_id,
            accessible_actor_ids=list(seed.accessible_actor_ids))
        if seed.ring_cast:
            item['ring_cast']=True
        if seed.remaining_turns is not None:
            item['remaining_turns']=seed.remaining_turns
        if seed.remaining_days is not None:
            item['remaining_days']=seed.remaining_days
        if seed.cast_zone_id is not None:
            item['cast_zone_id']=seed.cast_zone_id
        if seed.weapon_source_item_id is not None:
            item['weapon_source_item_id']=seed.weapon_source_item_id
        if seed.ammunition_batch_id is not None:
            item['ammunition_batch_id']=seed.ammunition_batch_id
        if seed.target_zone_ids:
            item['target_zone_ids']=list(seed.target_zone_ids)
        if seed.target_item_ids:
            item['target_item_ids']=list(seed.target_item_ids)
        if seed.recipient_bodies:
            item['recipient_bodies']=[dict(actor_id=row.actor_id,body=row.body.value) for row in seed.recipient_bodies]
        bound=seed.bound_object
        if bound is not None:
            item['bound_object']=dict(kind='weapon',owner_actor_id=bound.owner_actor_id,
                source_item_id=bound.source_item_id,unit_index=bound.unit_index,
                gm_confirmation_id=bound.gm_confirmation_id,method=bound.method.value,
                required_successes=bound.required_successes,hands_required=bound.hands_required)
            if bound.obstacle_confirmation_id is not None:
                item['bound_object']['obstacle_confirmation_id']=bound.obstacle_confirmation_id
        result.append(item)
    return result

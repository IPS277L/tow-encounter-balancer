"""Current PC JSON1 initial GM spells, rebuilt from canonical book components."""
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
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
        raw['required_successes'],raw['hands_required'])


def parse_initial_spell_seeds(raw,*,path,error_type):
    seeds=[]
    for index,item in enumerate(raw):
        try:
            seeds.append(PcInitialSpellSeed(item['instance_id'],item['spell'],item['caster_id'],item['potency'],
                tuple(item['recipient_ids']),item['gm_confirmation_id'],tuple(item['accessible_actor_ids']),
                bound_object=_parse_bound_weapon(item.get('bound_object'))))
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
        bound=seed.bound_object
        if bound is not None:
            item['bound_object']=dict(kind='weapon',owner_actor_id=bound.owner_actor_id,
                source_item_id=bound.source_item_id,unit_index=bound.unit_index,
                gm_confirmation_id=bound.gm_confirmation_id,method=bound.method.value,
                required_successes=bound.required_successes,hands_required=bound.hands_required)
        result.append(item)
    return result

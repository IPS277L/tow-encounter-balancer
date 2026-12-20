"""Closed Arcane Item sources shared by native and dynamic Wizard profiles."""
from dataclasses import asdict

from towr.adapters._json_common import build_value
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code
from towr.domain.arcane_item_models import ArcaneItems, CrystalBallStudy, WyrdstoneUse
from towr.domain.pc_bilocation_models import BilocationBody


def parse_arcane_items(raw, *, path, error_type):
    if raw is None:
        return ArcaneItems()
    allowed = {'book_of_ashur', 'book_literacy_confirmed', 'crystal_ball', 'crystal_ball_studies',
        'dispel_scrolls', 'staff_of_power', 'wyrdstone'}
    if type(raw) is not dict or raw.keys()-allowed:
        raise error_type(Code.INVALID_INPUT, 'Arcane Items require their closed Wizard source.', path=path)
    values = dict(raw)
    for key in ('crystal_ball_studies', 'dispel_scrolls', 'wyrdstone'):
        rows = values.get(key, [])
        if type(rows) is not list:
            raise error_type(Code.INVALID_INPUT, 'Arcane Item declarations require an array.', path=path+'/'+key)
        if key == 'dispel_scrolls':
            values[key] = tuple(rows)
            continue
        result = []
        for index, row in enumerate(rows):
            row_path = f'{path}/{key}/{index}'
            fields = {'round_number', 'attack_id', 'body'} if key == 'crystal_ball_studies' else {'test_id', 'successes'}
            required = {'round_number', 'attack_id'} if key == 'crystal_ball_studies' else {'test_id'}
            if type(row) is not dict or not required <= row.keys() or row.keys()-fields:
                raise error_type(Code.INVALID_INPUT, 'Arcane Item declaration requires its complete source.', path=row_path)
            if key == 'crystal_ball_studies':
                body = row.get('body')
                body = None if body is None else build_value(error_type,row_path+'/body',BilocationBody,body)
                result.append(build_value(error_type,row_path,CrystalBallStudy,**dict(row,body=body)))
            else:
                result.append(build_value(error_type,row_path,WyrdstoneUse,**row))
        values[key] = tuple(result)
    return build_value(error_type,path,ArcaneItems,**values)


def arcane_items_document(source):
    result = {key: value for key, value in asdict(source).items() if value is not None and value is not False and value != ()}
    if source.crystal_ball_studies:
        result['crystal_ball_studies'] = [dict(round_number=row.round_number, attack_id=row.attack_id,
            **({} if row.body is None else {'body':row.body.value})) for row in source.crystal_ball_studies]
    if source.dispel_scrolls:
        result['dispel_scrolls'] = list(source.dispel_scrolls)
    if source.wyrdstone:
        result['wyrdstone'] = [asdict(row) for row in source.wyrdstone]
    return result

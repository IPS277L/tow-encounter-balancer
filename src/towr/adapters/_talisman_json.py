"""Shared closed source for the one active Talisman slot."""
from towr.adapters._json_common import build_value
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code
from towr.domain.talisman_models import LuckstoneDeclaration, TalismanKind, TalismanSource
from towr.domain.test_models import LuckstoneTiming


def parse_talisman(raw, *, path, error_type):
    if raw is None:
        return None
    if type(raw) is not dict or 'kind' not in raw or raw.keys()-{'kind', 'initial_lucky_dice', 'uses'}:
        raise error_type(Code.INVALID_INPUT, 'Talisman requires its complete closed source.', path=path)
    kind = build_value(error_type, path+'/kind', TalismanKind, raw['kind'])
    uses = raw.get('uses', [])
    if type(uses) is not list:
        raise error_type(Code.INVALID_INPUT, 'Luckstone uses require an array.', path=path+'/uses')
    declarations = []
    for index, row in enumerate(uses):
        use_path = f'{path}/uses/{index}'
        required = {'test_id', 'count', 'timing'}
        if type(row) is not dict or not required <= row.keys() or row.keys()-required-{'dawn_id'}:
            raise error_type(Code.INVALID_INPUT, 'Luckstone declaration requires its complete closed source.', path=use_path)
        if 'dawn_id' in row and row['dawn_id'] is None:
            raise error_type(Code.INVALID_INPUT, 'Luckstone dawn_id must name its actual dawn.', path=use_path+'/dawn_id')
        timing = build_value(error_type, use_path+'/timing', LuckstoneTiming, row['timing'])
        declarations.append(build_value(error_type, use_path, LuckstoneDeclaration, row['test_id'], row['count'], timing,
            dawn_id=row.get('dawn_id')))
    return build_value(error_type, path, TalismanSource, kind, raw.get('initial_lucky_dice', 0), uses=tuple(declarations))


def talisman_document(source):
    if source is None:
        return None
    document = dict(kind=source.kind.value, initial_lucky_dice=source.initial_lucky_dice)
    if source.uses:
        document['uses'] = [dict(test_id=row.test_id, count=row.count, timing=row.timing.value,
            **({} if row.dawn_id is None else {'dawn_id':row.dawn_id})) for row in source.uses]
    return document

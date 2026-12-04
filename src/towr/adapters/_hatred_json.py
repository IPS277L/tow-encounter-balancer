"""Current semantic group facts and complete Hatred acquisitions."""
from dataclasses import asdict

from towr.adapters._json_common import build_value
from towr.adapters._talent_json import _array, _object, parse_acquired_talents, acquired_talents_document
from towr.domain.hatred_models import GroupMembership, HatredGroupKind, hatred_group_id, validate_group_memberships


def parse_groups(value, *, path, error_type):
    result = []
    for index, row in enumerate(_array(value, path=path, error_type=error_type)):
        entry = path + '/' + str(index)
        row = _object(row, allowed=('group_id', 'kind', 'gm_confirmation_id'),
            required=('group_id', 'kind', 'gm_confirmation_id'), path=entry, error_type=error_type)
        result.append(build_value(error_type, entry, GroupMembership, row['group_id'],
            build_value(error_type, entry+'/kind', HatredGroupKind, row['kind']), row['gm_confirmation_id']))
    result = tuple(result)
    build_value(error_type, path, validate_group_memberships, result)
    return result


def groups_document(groups):
    validate_group_memberships(groups)
    return [dict(asdict(row), kind=row.kind.value) for row in groups]


def parse_group_sources(value, *, path, error_type):
    return tuple(parse_groups(row, path=path+'/'+str(index), error_type=error_type)
        for index, row in enumerate(_array(value, path=path, error_type=error_type)))


def group_sources_document(sources):
    return [groups_document(row) for row in sources]


def parse_hatred_sources(value, *, path, error_type):
    result = []
    for index, row in enumerate(_array(value, path=path, error_type=error_type)):
        entry = path+'/'+str(index)
        talent = parse_acquired_talents([row], path=entry, error_type=error_type)[0]
        build_value(error_type, entry, hatred_group_id, talent)
        result.append(talent)
    return tuple(result)


def hatred_sources_document(sources):
    for source in sources:
        hatred_group_id(source)
    # This bank contains alternative acquisitions, not one actor's purchases.
    return [acquired_talents_document((row,))[0] for row in sources]

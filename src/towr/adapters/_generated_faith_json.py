"""Current JSON1 allowed Faith bundles; no implicit deity or Origin repair."""
from dataclasses import replace

from towr.adapters._faith_json import parse_faith_battle_source, faith_battle_source_document
from towr.adapters._json_common import build_value
from towr.adapters._talent_json import (
    parse_acquired_talents, acquired_talents_document,
    parse_talent_owner_facts, talent_owner_facts_document,
)
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code
from towr.application.generated_faith_sources import GeneratedFaithSource


def parse_generated_faith_sources(raw, *, path, error_type):
    if type(raw) is not list:
        raise error_type(Code.INVALID_INPUT, 'Allowed Faith sources require an array.', path=path)
    result = []
    for index, item in enumerate(raw):
        entry = path + '/' + str(index)
        if type(item) is not dict or item.keys() != {'talents', 'talent_facts', 'faith'}:
            raise error_type(Code.INVALID_INPUT, 'Faith requires its full acquisitions/facts/current GM bundle.', path=entry)
        result.append(build_value(error_type, entry, GeneratedFaithSource,
            parse_acquired_talents(item['talents'], path=entry + '/talents', error_type=error_type),
            parse_talent_owner_facts(item['talent_facts'], path=entry + '/talent_facts', error_type=error_type),
            build_value(error_type, entry + '/faith', parse_faith_battle_source, item['faith'])))
    return tuple(result)


def generated_faith_sources_document(sources):
    if type(sources) is not tuple:
        raise TypeError('allowed Faith output retains its exact immutable source tuple')
    result = []
    for source in sources:
        if type(source) is not GeneratedFaithSource or replace(source) != source:
            raise TypeError('allowed Faith output requires its actual complete canonical source')
        result.append(dict(talents=acquired_talents_document(source.talents),
            talent_facts=talent_owner_facts_document(source.talent_facts),
            faith=faith_battle_source_document(source.faith)))
    return result

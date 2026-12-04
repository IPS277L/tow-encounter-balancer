"""Current JSON1 full heard-sound and concrete Golden Voice sources."""
from dataclasses import asdict, replace
from enum import Enum

from towr.adapters._json_common import build_value
from towr.adapters._talent_json import (
    _object, _array, parse_acquired_talents, acquired_talents_document,
    parse_talent_owner_facts, talent_owner_facts_document,
)
from towr.domain.golden_voice_models import (
    HeardSound, GoldenVoiceSource, GoldenVoiceOpportunity, GoldenVoiceKind, GoldenVoiceCost,
)
from towr.application.generated_voice_sources import GeneratedVoiceSource


def parse_golden_voice(value, *, path, error_type):
    if value is None:
        return None
    raw = _object(value, allowed=('gm_confirmation_id', 'voice_available_confirmed', 'heard_sounds', 'opportunities'),
        required=('gm_confirmation_id', 'voice_available_confirmed'), path=path, error_type=error_type)
    sounds = []
    for index, row in enumerate(_array(raw.get('heard_sounds', []), path=path+'/heard_sounds', error_type=error_type)):
        entry = path+'/heard_sounds/'+str(index)
        row = _object(row, allowed=('id', 'gm_confirmation_id', 'description'),
            required=('id', 'gm_confirmation_id', 'description'), path=entry, error_type=error_type)
        sounds.append(build_value(error_type, entry, HeardSound, **row))
    opportunities = []
    for index, row in enumerate(_array(raw.get('opportunities', []), path=path+'/opportunities', error_type=error_type)):
        entry = path+'/opportunities/'+str(index)
        row = _object(row, allowed=('id', 'gm_confirmation_id', 'kind', 'cost', 'sound_id'),
            required=('id', 'gm_confirmation_id', 'kind', 'cost'), path=entry, error_type=error_type)
        opportunities.append(build_value(error_type, entry, GoldenVoiceOpportunity, **dict(row,
            kind=build_value(error_type, entry+'/kind', GoldenVoiceKind, row['kind']),
            cost=build_value(error_type, entry+'/cost', GoldenVoiceCost, row['cost']))))
    return build_value(error_type, path, GoldenVoiceSource, raw['gm_confirmation_id'],
        raw['voice_available_confirmed'], tuple(sounds), tuple(opportunities))


def _plain(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _plain(row) for key, row in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(row) for row in value]
    return value


def golden_voice_document(value):
    if value is None:
        return None
    if type(value) is not GoldenVoiceSource or replace(value) != value:
        raise TypeError('Golden Voice export retains its exact complete source')
    return _plain(asdict(value))


def parse_generated_voice_sources(value, *, path, error_type):
    result = []
    for index, row in enumerate(_array(value, path=path, error_type=error_type)):
        entry = path+'/'+str(index)
        row = _object(row, allowed=('talents', 'voice', 'talent_facts'),
            required=('talents', 'voice'), path=entry, error_type=error_type)
        facts = row.get('talent_facts')
        result.append(build_value(error_type, entry, GeneratedVoiceSource,
            parse_acquired_talents(row['talents'], path=entry+'/talents', error_type=error_type),
            parse_golden_voice(row['voice'], path=entry+'/voice', error_type=error_type),
            None if facts is None else parse_talent_owner_facts(facts, path=entry+'/talent_facts', error_type=error_type)))
    return tuple(result)


def generated_voice_sources_document(sources):
    if type(sources) is not tuple:
        raise TypeError('allowed voice export retains its immutable complete source bank')
    result = []
    for source in sources:
        if type(source) is not GeneratedVoiceSource or replace(source) != source:
            raise TypeError('allowed voice export retains its canonical complete bundle')
        result.append(dict(talents=acquired_talents_document(source.talents), voice=golden_voice_document(source.voice),
            talent_facts=None if source.talent_facts is None else talent_owner_facts_document(source.talent_facts)))
    return result

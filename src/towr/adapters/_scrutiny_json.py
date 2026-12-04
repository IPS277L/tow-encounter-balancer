"""Current Scrutinise source codec, without an interpretation of GM answers."""
from dataclasses import asdict, replace
from enum import Enum

from towr.adapters._json_common import build_value
from towr.adapters._talent_json import (
    _object, _array, parse_acquired_talents, acquired_talents_document,
    parse_talent_owner_facts, talent_owner_facts_document,
)
from towr.application.generated_scrutiny_sources import GeneratedScrutinySource
from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_patient_models import MiraclePatientKind, MiraclePatientSource
from towr.domain.scrutiny_models import (
    ScrutinyAnswer, ScrutinyDisclosure, ScrutinyOpportunity, ScrutinyQuestion, ScrutinySource,
)
from towr.domain.test_models import Skill


def parse_scrutiny(value, *, path, error_type):
    if value is None:
        return None
    raw = _object(value, allowed=('gm_confirmation_id', 'opportunities'),
        required=('gm_confirmation_id', 'opportunities'), path=path, error_type=error_type)
    opportunities = []
    names = ('id', 'gm_confirmation_id', 'target_id', 'closely_inspect_confirmed', 'skill',
        'opposed', 'answers', 'question_priority', 'complication_disclosure', 'round_number',
        'target_wounds', 'target_condition_snapshot', 'hearing_required', 'sight_required', 'target_source')
    for index, row in enumerate(_array(raw['opportunities'], path=path+'/opportunities', error_type=error_type)):
        entry = path+'/opportunities/'+str(index)
        row = _object(row, allowed=names, required=names[:8], path=entry, error_type=error_type)
        answers = []
        for answer_index, answer in enumerate(_array(row['answers'], path=entry+'/answers', error_type=error_type)):
            target = entry+'/answers/'+str(answer_index)
            answer = _object(answer, allowed=('question', 'value', 'gm_confirmation_id'),
                required=('question', 'value', 'gm_confirmation_id'), path=target, error_type=error_type)
            answers.append(build_value(error_type, target, ScrutinyAnswer,
                build_value(error_type, target+'/question', ScrutinyQuestion, answer['question']),
                answer['value'], answer['gm_confirmation_id']))
        priority = tuple(build_value(error_type, entry+'/question_priority/'+str(number), ScrutinyQuestion, question)
            for number, question in enumerate(_array(row['question_priority'],
                path=entry+'/question_priority', error_type=error_type)))
        snapshot = row.get('target_condition_snapshot')
        if snapshot is not None:
            snapshot = tuple(build_value(error_type, entry+'/target_condition_snapshot/'+str(number), Condition, condition)
                for number, condition in enumerate(_array(snapshot,
                    path=entry+'/target_condition_snapshot', error_type=error_type)))
        disclosure = row.get('complication_disclosure')
        if disclosure is not None:
            disclosure = build_value(error_type, entry+'/complication_disclosure', ScrutinyDisclosure, disclosure)
        target_source = row.get('target_source')
        if target_source is not None:
            target_source = _object(target_source, allowed=('kind', 'same_side_only', 'owner_id', 'offer_id', 'reinforcement_id'),
                required=('kind', 'same_side_only'), path=entry+'/target_source', error_type=error_type)
            target_source = build_value(error_type, entry+'/target_source', MiraclePatientSource, **dict(target_source,
                kind=build_value(error_type, entry+'/target_source/kind', MiraclePatientKind, target_source['kind'])))
        opportunities.append(build_value(error_type, entry, ScrutinyOpportunity,
            row['id'], row['gm_confirmation_id'], row['target_id'], row['closely_inspect_confirmed'],
            build_value(error_type, entry+'/skill', Skill, row['skill']), row['opposed'], tuple(answers), priority,
            disclosure, round_number=row.get('round_number', 1), target_wounds=row.get('target_wounds'),
            target_condition_snapshot=snapshot, hearing_required=row.get('hearing_required', False),
            sight_required=row.get('sight_required', True), target_source=target_source))
    return build_value(error_type, path, ScrutinySource, raw['gm_confirmation_id'], tuple(opportunities))


def _plain(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _plain(row) for key, row in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(row) for row in value]
    return value


def scrutiny_document(value):
    if value is None:
        return None
    if type(value) is not ScrutinySource or replace(value) != value:
        raise TypeError('Scrutinise export retains its canonical complete source')
    return _plain(asdict(value))


def parse_generated_scrutiny_sources(value, *, path, error_type):
    result = []
    for index, row in enumerate(_array(value, path=path, error_type=error_type)):
        entry = path+'/'+str(index)
        row = _object(row, allowed=('talents', 'scrutiny', 'talent_facts'),
            required=('talents', 'scrutiny'), path=entry, error_type=error_type)
        result.append(build_value(error_type, entry, GeneratedScrutinySource,
            parse_acquired_talents(row['talents'], path=entry+'/talents', error_type=error_type),
            parse_scrutiny(row['scrutiny'], path=entry+'/scrutiny', error_type=error_type),
            None if row.get('talent_facts') is None else parse_talent_owner_facts(
                row['talent_facts'], path=entry+'/talent_facts', error_type=error_type)))
    return tuple(result)


def generated_scrutiny_sources_document(sources):
    if type(sources) is not tuple:
        raise TypeError('Scrutinise export retains its immutable full source bank')
    result = []
    for source in sources:
        if type(source) is not GeneratedScrutinySource or replace(source) != source:
            raise TypeError('Scrutinise export retains each canonical complete bundle')
        result.append(dict(talents=acquired_talents_document(source.talents), scrutiny=scrutiny_document(source.scrutiny),
            talent_facts=None if source.talent_facts is None else talent_owner_facts_document(source.talent_facts)))
    return result

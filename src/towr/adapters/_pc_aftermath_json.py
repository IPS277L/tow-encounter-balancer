"""Current native and dynamic scenario JSON for declared aftermath."""
from dataclasses import asdict

from towr.adapters._faith_miracle_json import _patient_source, _patient_source_document
from towr.adapters._json_common import build_value
from towr.domain.accelerated_recovery_models import AcceleratedRecoveryDowntime, AcceleratedRecoveryState
from towr.domain.condition_models import Condition
from towr.domain.corruption_models import ChaosExposure, ChaosExposureDegree, CorruptionStage, DailyChaosExposure
from towr.domain.pc_aftermath_models import PcAftermathOpportunity


def _parse_opportunity(raw):
    fields = dict(raw)
    for key in ('raise_dead_failure_condition', 'vitae_failure_condition', 'wyrdstone_failure_condition'):
        if key in fields:
            fields[key] = Condition(fields[key])
    if 'target_source' in fields:
        fields['target_source'] = _patient_source(fields['target_source'])
    if 'recovery_state' in fields:
        source = fields['recovery_state']
        fields['recovery_state'] = AcceleratedRecoveryState(raw['target_id'], **dict(source,
            previous_downtime_ids=tuple(source.get('previous_downtime_ids', ()))))
    if 'downtime' in fields:
        fields['downtime'] = AcceleratedRecoveryDowntime(actor_id=raw['target_id'], **fields['downtime'])
    if 'chaos' in fields:
        source = fields['chaos']
        fields['chaos'] = DailyChaosExposure(
            tuple(ChaosExposure(row['id'], ChaosExposureDegree(row['degree'])) for row in source['exposures']),
            Condition(source['failure_condition']), source.get('additional_penalty', 0),
            CorruptionStage(source.get('previous_stage', 'unaffected')))
    return PcAftermathOpportunity(**fields)


def parse_aftermath(rows, *, path, error_type):
    return tuple(build_value(error_type, f'{path}/{index}', _parse_opportunity, row)
        for index, row in enumerate(rows))


def aftermath_document(rows):
    result = []
    for row in rows:
        document = {key: value for key, value in asdict(row).items() if value is not None}
        if row.target_source is not None:
            document['target_source'] = _patient_source_document(row.target_source)
        for key in ('recovery_state', 'downtime'):
            if key in document:
                document[key] = {field: value for field, value in document[key].items()
                    if field != 'actor_id' and value is not None}
        result.append(document)
    return result

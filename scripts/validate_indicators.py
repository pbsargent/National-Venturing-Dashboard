"""Independently reconcile published indicator values and types to saved cells."""
from datetime import date, datetime
import math


FLAGS = {
    'Size': 'sizeHealthy', 'Growth': 'growthHealthy',
    'Youth Leadership': 'leadershipHealthy', 'Outdoor': 'outdoorHealthy',
    'Trained': 'trained', 'UL Trained': 'unitLeaderTrained',
    'CC Trained': 'committeeChairTrained',
}


def validate_indicators(workbook, crews):
    def identifier(value):
        return '' if value is None else ' '.join(str(value).split())

    def records(sheet, key):
        iterator = iter(workbook[sheet].values)
        headers = next(iterator)
        names = [identifier(value) for value in headers]
        nonblank = [value for value in names if value]
        if len(nonblank) != len(set(nonblank)):
            raise ValueError(f'{sheet} has duplicate headers')
        result = {}
        for row in iterator:
            unit_id = identifier(row[names.index(key)])
            if not unit_id:
                continue
            if unit_id in result:
                raise ValueError(f'{sheet} has duplicate Unit IDs')
            result[unit_id] = dict(zip(names, row))
        return result

    metrics = records('UnitMetric', 'UnitID')
    source_crews = records('Crews', 'Unit_ID')
    ids = [crew.get('unitId') for crew in crews]
    if len(ids) != len(set(ids)) or set(ids) != set(source_crews):
        raise ValueError('Published crew IDs do not match the exact source population')
    required = set(FLAGS.values()) | {'officersTrained', 'retentionHealthy', 'renewalWorkflow', 'unitMetric'}
    for crew in crews:
        if not required.issubset(crew):
            raise ValueError('Published crew is missing indicator fields')
        raw = metrics.get(crew['unitId'], {})
        for source, output in FLAGS.items():
            value = raw.get(source)
            text = '' if value is None else str(value).strip().casefold()
            if text not in ('', 'yes', 'no'):
                raise ValueError(f'{source} must be Yes, No or blank')
            expected = None if not text else text == 'yes'
            if crew.get(output) is not expected:
                raise ValueError(f'{source} indicator does not match saved source')
        value = raw.get('Officers Trained')
        if value is None or (isinstance(value, str) and not value.strip()):
            expected = None
        elif isinstance(value, (date, datetime)):
            expected = value.strftime('%Y-%m-%d')
        else:
            raise ValueError('Officers Trained must be a saved date or blank')
        if crew.get('officersTrained') != expected:
            raise ValueError('Officer training date differs from saved source')
        value = raw.get('Retention')
        if value is None or (isinstance(value, str) and not value.strip()):
            expected = None
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError('Source Retention must be a finite number or blank')
        else:
            expected = value
        actual = crew.get('retentionHealthy')
        if isinstance(actual, bool) or actual != expected:
            raise ValueError('Source continuation number differs from saved source')
        workflow = source_crews[crew['unitId']]['Renewal Status']
        expected = ' '.join(str(workflow).split()) if workflow is not None else ''
        if crew.get('renewalWorkflow') != (expected or None):
            raise ValueError('Renewal workflow differs from saved source')
        score = crew.get('unitMetric')
        if score is not None and (isinstance(score, bool) or not isinstance(score, (int, float))
                                  or not math.isfinite(score) or not 0 <= score <= 5):
            raise ValueError('Unit Metric must be an available score between zero and five')
        def saved_score(value):
            if value is None or (isinstance(value, str) and not value.strip()):
                return None
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 5:
                raise ValueError('Source Unit Metric must be a finite score from zero to five')
            return value
        primary = saved_score(source_crews[crew['unitId']].get('Unit Metric'))
        fallback = saved_score(raw.get('UnitMetric'))
        if score != (primary if primary is not None else fallback):
            raise ValueError('Published Unit Metric differs from saved source score')

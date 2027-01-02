#!/usr/bin/env python3
"""Build and validate dashboard data without publishing it."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import csv
import tempfile
import os
import shutil
from pathlib import Path
import openpyxl


REPO = Path(__file__).resolve().parents[2]
PYTHON = Path(sys.executable)
sys.path.insert(0, str(REPO / 'scripts'))
from report_summary import validate_report_summary
from validate_indicators import validate_indicators
from refresh_data import newest_source
from workbook_cache import validate_saved_results


def validate_snapshot(source, dashboard_path, csv_path):
    dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
    rows = dashboard.get("crews", [])
    meta = dashboard.get("meta", {})
    if meta.get("rowCount") != len(rows):
        raise RuntimeError("Dashboard row count does not match the generated crew records")
    coming_soon_ids = dashboard["comingSoonUnitIds"]
    if (
        len(set(coming_soon_ids)) != len(coming_soon_ids)
        or not set(coming_soon_ids).issubset(row["unitId"] for row in rows)
        or meta.get("comingSoonCount") != len(coming_soon_ids)
        or meta.get("activeCrewCount") != len(rows) - len(coming_soon_ids)
    ):
        raise RuntimeError("Coming Soon flags and crew counts do not reconcile")
    if meta.get("metricJoinMatched", 0) + meta.get("metricJoinMissing", 0) != len(rows):
        raise RuntimeError("UnitMetric join counts do not reconcile")
    if not csv_path.is_file() or csv_path.stat().st_size == 0:
        raise RuntimeError("Generated CSV is missing or empty")
    workbook = openpyxl.load_workbook(source, data_only=True, read_only=True)
    try:
        validate_saved_results(source, workbook)
        validate_report_summary(workbook, rows, coming_soon_ids, dashboard['reportSummary'])
        validate_indicators(workbook, rows)
        schema = json.loads((REPO / 'schema/workbook-schema.json').read_text())
        if type(meta.get('contractVersion')) is not int or meta['contractVersion'] != schema['contractVersion']:
            raise RuntimeError('Generated contract version differs from the schema')
        if meta.get('asOf') != workbook['Dashboard']['B2'].value.strftime('%Y-%m-%d'):
            raise RuntimeError('Generated snapshot date differs from the saved workbook')
        iterator = iter(workbook['Crews'].values)
        headers = [' '.join(str(v).split()) if v is not None else '' for v in next(iterator)]
        unit_index, coming_index = headers.index('Unit_ID'), headers.index('Coming')
        source_flags = set()
        for raw in iterator:
            unit_id = '' if raw[unit_index] is None else ' '.join(str(raw[unit_index]).split())
            if not unit_id:
                continue
            value = '' if raw[coming_index] is None else str(raw[coming_index]).strip().casefold()
            if value not in ('', 'coming'):
                raise RuntimeError('Workbook has an unsupported Coming flag')
            if value == 'coming':
                source_flags.add(unit_id)
        if source_flags != set(coming_soon_ids):
            raise RuntimeError('Published Coming Soon IDs differ from the saved source flags')
        fields = {column['output'] for sheet in schema['workbook']['sheets'].values()
                  for column in sheet['columns'] if 'output' in column} - {'comingSoonUnitIds', 'unitMetric-fallback'}
        if any(set(row) != fields for row in rows):
            raise RuntimeError('Generated crew fields differ from the public schema allowlist')
    finally:
        workbook.close()
    with csv_path.open(newline='', encoding='utf-8') as stream:
        csv_rows = list(csv.DictReader(stream))
    if csv_rows != [{k: '' if v is None else str(v) for k, v in row.items()} for row in rows]:
        raise RuntimeError('CSV and JSON crew records differ')

    forbidden = {"beascoutcontact", "beascoutemail", "beascoutphone", "beascoutaddress", "crewwebsite", "charterorg"}
    exposed = forbidden.intersection({key.casefold() for row in rows for key in row})
    if exposed:
        raise RuntimeError(f"Private workbook columns were exposed: {', '.join(sorted(exposed))}")

    result = {
        "status": "built",
        "sourceCaptureName": meta.get("sourceCaptureName"),
        "asOf": meta.get("asOf"),
        "rowCount": len(rows),
        "activeCrewCount": meta["activeCrewCount"],
        "comingSoonCount": meta["comingSoonCount"],
        "metricJoinMatched": meta.get("metricJoinMatched"),
        "metricJoinMissing": meta.get("metricJoinMissing"),
        "reportSummary": dashboard['reportSummary'],
        "generatedFiles": ["data/crews.csv", "data/dashboard-data.json"],
    }
    return result


def promote_outputs(stage, destination):
    names = ('dashboard-data.json', 'crews.csv')
    def normalized(path):
        payload = json.loads(path.read_text())
        payload['meta'].pop('generatedAt', None)
        return payload
    if all((destination / name).is_file() for name in names) and (
        normalized(stage / names[0]) == normalized(destination / names[0])
        and (stage / names[1]).read_bytes() == (destination / names[1]).read_bytes()
    ):
        return False  # Do not churn a validated snapshot for generatedAt alone.
    destination.mkdir(parents=True, exist_ok=True)
    backups = {}
    for name in names:
        path = destination / name
        backups[name] = stage / (name + '.previous') if path.exists() else None
        if backups[name] is not None:
            shutil.copy2(path, backups[name])
    replaced = []
    try:
        for name in names:
            os.replace(stage / name, destination / name)
            replaced.append(name)
    except OSError:
        for name in reversed(replaced):
            if backups[name] is None:
                (destination / name).unlink()
            else:
                os.replace(backups[name], destination / name)
        raise
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--result-json', type=Path)
    args = parser.parse_args()
    source = (args.source or newest_source()).expanduser().resolve()
    with tempfile.TemporaryDirectory(prefix='.venturing-build-', dir=REPO) as directory:
        stage = Path(directory)
        command = [str(PYTHON), str(REPO / 'scripts/refresh_data.py'),
                   '--source', str(source), '--output-dir', str(stage)]
        subprocess.run(command, cwd=REPO, check=True, timeout=240)
        result = validate_snapshot(source, stage / 'dashboard-data.json', stage / 'crews.csv')
        result['outputsChanged'] = promote_outputs(stage, REPO / 'data')
    if args.result_json:
        args.result_json.parent.mkdir(parents=True, exist_ok=True)
        args.result_json.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

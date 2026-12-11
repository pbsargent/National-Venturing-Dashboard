"""Reconcile membership report totals to saved Dashboard values, without crew joins."""
from collections import Counter
from datetime import date, datetime
import math


def records(workbook, name, required):
    values = iter(workbook[name].values)
    headers = next(values)
    if not set(required).issubset(headers):
        raise ValueError(f"{name} is missing report-summary columns")
    # Reports have unrelated header notes to the right of their data tables.
    return [dict(zip(headers, row)) for row in values if row[headers.index(required[0])] is not None]


def numeric(value):
    if value is None:
        return 0  # SUM ignores missing measurements; coverage is reported below.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Report summary requires a finite saved numeric measurement")
    return value


def report_summary(workbook, crews, coming_ids):
    primary = records(workbook, 'Primary_Youth', ['CST', 'Youth', 'Last_Yr', 'UnitID'])
    metrics = records(workbook, 'UnitMetric', ['CST', 'Total Youth', 'UnitID'])
    renewal = records(workbook, 'Renewal', ['CST', 'Total Adults', 'Unit_ID'])
    flags = set(coming_ids)
    # Never silently mix Coming Soon registrations into the main report totals.
    for rows, key, measurements in [(primary, 'UnitID', ['Youth', 'Last_Yr']),
                                     (metrics, 'UnitID', ['Total Youth']),
                                     (renewal, 'Unit_ID', ['Total Adults'])]:
        for row in rows:
            if str(row[key]) in flags and any(numeric(row[k]) != 0 for k in measurements):
                raise ValueError('Coming Soon has nonzero report measurements; summary scope requires reconciliation')
    active = [r for r in crews if r['unitId'] not in flags]
    csts = sorted({r['cst'] for r in active}, key=int)
    def totals(cst=None):
        def select(rows):
            return rows if cst is None else [r for r in rows if str(r['CST']) == cst]
        return {'crewCount': len(active) if cst is None else sum(r['cst'] == cst for r in active),
                'youth': sum(numeric(r['Total Youth']) for r in select(metrics)),
                'adults': sum(numeric(r['Total Adults']) for r in select(renewal)),
                'primaryYouth': sum(numeric(r['Youth']) for r in select(primary)),
                'priorPrimaryYouth': sum(numeric(r['Last_Yr']) for r in select(primary))}
    national = totals()
    per_cst = {cst: totals(cst) for cst in csts}
    for summary in [national, *per_cst.values()]:
        summary['primaryChange'] = summary['primaryYouth'] - summary['priorPrimaryYouth']
        summary['primaryChangePercent'] = (100 * summary['primaryChange'] / summary['priorPrimaryYouth']
                                           if summary['priorPrimaryYouth'] else None)
    dashboard = workbook['Dashboard']
    comparison = dashboard['F2'].value
    if not isinstance(comparison, (date, datetime)):
        raise ValueError('Dashboard!F2 requires a saved comparison date')
    found = set()
    for row in dashboard.iter_rows(min_row=3, max_col=7):
        label = str(row[0].value)
        summary = national if label == 'Total' else per_cst.get(label)
        if summary is None:
            continue
        if any(c.value is None for c in row[1:7]):
            raise ValueError('Dashboard requires saved numeric summary results')
        actual = [numeric(c.value) for c in row[1:7]]
        expected = [summary[k] for k in ['crewCount', 'youth', 'adults', 'primaryYouth', 'priorPrimaryYouth', 'primaryChange']]
        if actual != expected:
            raise ValueError(f'Dashboard report reconciliation failed for {label}: {actual} != {expected}')
        found.add(label)
    if found != set(csts) | {'Total'}:
        raise ValueError('Dashboard is missing a national or CST report summary')
    for key in national:
        if key != 'primaryChangePercent' and sum(s[key] for s in per_cst.values()) != national[key]:
            raise ValueError(f'CST totals do not add to national {key}')
    unmapped = [r for r in primary if r['UnitID'] is None or str(r['UnitID']).strip() == '']
    ids = Counter(str(r['UnitID']) for r in primary if r['UnitID'] is not None and str(r['UnitID']).strip())
    linked = {k: sum(r[k] or 0 for r in active) for k in ['youth', 'primaryYouth', 'primaryYoY']}
    return {'comparisonDate': comparison.strftime('%Y-%m-%d'), 'national': national, 'csts': per_cst,
            'coverage': {'primaryReportRows': len(primary), 'unmappedPrimaryRows': len(unmapped),
                         'missingMetricYouthRows': sum(r['Total Youth'] is None for r in metrics),
                         'unmappedCurrentPrimaryYouth': sum(numeric(r['Youth']) for r in unmapped),
                         'unmappedPriorPrimaryYouth': sum(numeric(r['Last_Yr']) for r in unmapped),
                         'duplicatePrimaryUnitIds': sum(v > 1 for v in ids.values()),
                         'missingCrewPrimaryYouth': sum(r['primaryYouth'] is None for r in active),
                         'crewLinkedTotals': linked}}


def validate_report_summary(workbook, crews, coming_ids, published):
    if published != report_summary(workbook, crews, coming_ids):
        raise ValueError('Published report summary or coverage differs from the reconciled workbook')

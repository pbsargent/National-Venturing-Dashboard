"""Build guard must reject the previously published Boolean conversions."""
import sys
import unittest
from datetime import datetime
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from validate_indicators import FLAGS, validate_indicators


class IndicatorValidationTests(unittest.TestCase):
    def setUp(self):
        self.w = openpyxl.Workbook()
        self.w.active.title = 'Crews'
        self.w['Crews'].append(['Unit_ID', 'Renewal Status', 'Unit Metric'])
        self.w['Crews'].append([1, None, 5])
        sheet = self.w.create_sheet('UnitMetric')
        sheet.append(['UnitID', *FLAGS, 'Officers Trained', 'Retention', 'UnitMetric'])
        sheet.append([1, *['Yes'] * len(FLAGS), datetime(2026, 8, 5), 0, 5])
        self.crew = dict(unitId='1', unitMetric=5, officersTrained='2026-08-05',
                         retentionHealthy=0, renewalWorkflow=None,
                         **{field: True for field in FLAGS.values()})

    def test_correct_saved_date_and_zero_number_pass(self):
        validate_indicators(self.w, [self.crew])

    def test_boolean_corruption_and_inferred_workflow_are_rejected(self):
        for field, value in [('officersTrained', False), ('retentionHealthy', False),
                             ('renewalWorkflow', 'Not in renewal workflow'), ('growthHealthy', None)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_indicators(self.w, [{**self.crew, field: value}])

    def test_in_range_but_wrong_score_is_rejected(self):
        for value in [3, None, True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_indicators(self.w, [{**self.crew, 'unitMetric': value}])

    def test_missing_extra_duplicate_records_and_missing_fields_are_rejected(self):
        missing = {k: v for k, v in self.crew.items() if k != 'retentionHealthy'}
        for rows in [[], [self.crew, self.crew], [{**self.crew, 'unitId': '2'}], [missing]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_indicators(self.w, rows)

    def test_duplicate_source_keys_are_not_silently_overwritten(self):
        self.w['UnitMetric'].append([' 1 ', *['Yes'] * len(FLAGS), datetime(2026, 8, 5), 0, 5])
        with self.assertRaisesRegex(ValueError, 'duplicate Unit IDs'):
            validate_indicators(self.w, [self.crew])

    def test_score_fallback_and_whitespace_blanks(self):
        self.w['Crews']['C2'] = None
        sheet = self.w['UnitMetric']
        headers = [c.value for c in sheet[1]]
        for field in ['Officers Trained', 'Retention']:
            sheet.cell(2, headers.index(field) + 1, '   ')
        validate_indicators(self.w, [{**self.crew, 'officersTrained': None, 'retentionHealthy': None}])


if __name__ == '__main__':
    unittest.main()

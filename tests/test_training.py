"""Overall source training must survive disagreements and missing leader flags."""
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import refresh_data


class TrainingImportTests(unittest.TestCase):
    def build(self, include_trained=True):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            w = openpyxl.Workbook()
            w.active.title = 'Dashboard'
            w['Dashboard']['B2'] = datetime(2026, 12, 20)
            schema = json.loads((refresh_data.ROOT / 'schema/workbook-schema.json').read_text())
            for name in ['Crews', 'UnitMetric']:
                sheet = w.create_sheet(name)
                headers = [c['header'] for c in schema['workbook']['sheets'][name]['columns']]
                if not include_trained and name == 'UnitMetric':
                    headers.remove('Trained')
                sheet.append(headers)
                for uid in range(1, 5 if name == 'Crews' else 4):
                    values = {'Unit_ID': uid, 'UnitID': uid, 'CST': 1, 'Council': 'Example', 'Crew': uid,
                              'Trained': ['Yes', '', 'No'][uid - 1] if uid < 4 else None,
                              'UL Trained': 'Yes' if uid > 1 else '', 'CC Trained': 'Yes',
                              'Officers Trained': datetime(2026, 8, 5) if uid == 1 else None,
                              'Retention': [-7.1, 0, 10][uid - 1] if uid < 4 else None}
                    sheet.append([values.get(h) for h in headers])
            for name in ['Primary_Youth', 'Renewal']:
                w.create_sheet(name)
            source = root / 'test.xlsx'
            w.save(source)
            with patch.object(refresh_data, 'DATA_DIR', root), patch.object(refresh_data, 'JSON_OUTPUT', root / 'data.json'), patch.object(refresh_data, 'CSV_OUTPUT', root / 'data.csv'), patch.object(refresh_data, 'report_summary', return_value={}):
                refresh_data.build(source)
            return json.loads((root / 'data.json').read_text())['crews']

    def test_overall_indicator_is_not_inferred_from_leader_flags(self):
        rows = self.build()
        self.assertIs(rows[0]['trained'], True)  # Overall Yes with missing UL.
        self.assertIsNone(rows[0]['unitLeaderTrained'])
        self.assertIsNone(rows[1]['trained'])  # Both leaders Yes cannot fill overall blank.
        self.assertIs(rows[2]['trained'], False)  # Explicit No survives both leaders Yes.
        self.assertIsNone(rows[3]['trained'])  # Unmatched crew remains unknown.

    def test_missing_overall_column_stops_build(self):
        with self.assertRaisesRegex(ValueError, 'missing columns: Trained'):
            self.build(include_trained=False)

    def test_raw_date_and_numeric_values_survive_without_boolean_conversion(self):
        rows = self.build()
        self.assertEqual(rows[0]['officersTrained'], '2026-08-05')
        self.assertIsNone(rows[1]['officersTrained'])
        self.assertEqual([row['retentionHealthy'] for row in rows], [-7.1, 0, 10, None])
        self.assertTrue(all(row['renewalWorkflow'] is None for row in rows))

    def test_wrong_source_types_fail_instead_of_silently_becoming_false(self):
        for value in [True, 'Yes', 3, '2026-08-05']:
            with self.subTest(date=value), self.assertRaises(ValueError):
                refresh_data.saved_training_date(value)
        for value in [False, 'Yes', '0.5', float('nan'), float('inf')]:
            with self.subTest(number=value), self.assertRaises(ValueError):
                refresh_data.saved_continuation_value(value)


if __name__ == '__main__':
    unittest.main()

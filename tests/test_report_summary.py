"""Regression checks for unmatched history and mismatched national/CST totals."""
import sys
import unittest
from datetime import datetime
from pathlib import Path
import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from report_summary import report_summary, validate_report_summary


class ReportSummaryTests(unittest.TestCase):
    def setUp(self):
        self.w = openpyxl.Workbook()
        self.w.active.title = 'Dashboard'
        for name, rows in {
            'Primary_Youth': [('CST', 'Youth', 'Last_Yr', 'UnitID'), (1, 8, 9, 10), (1, 2, 6, None)],
            'UnitMetric': [('CST', 'Total Youth', 'UnitID'), (1, 20, 10)],
            'Renewal': [('CST', 'Total Adults', 'Unit_ID'), (1, 5, 10), (1, 0, 11)],
        }.items():
            sheet = self.w.create_sheet(name)
            for row in rows: sheet.append(row)
        self.w['Dashboard']['F2'] = datetime(2025, 12, 31)
        for row, name in [(3, 1), (4, 'Total')]:
            for col, value in enumerate([name, 1, 20, 5, 10, 15, -5], 1):
                self.w['Dashboard'].cell(row, col, value)
        self.crews = [dict(unitId='10', cst='1', youth=21, primaryYouth=8, primaryYoY=-1),
                      dict(unitId='11', cst='1', youth=None, primaryYouth=None, primaryYoY=None)]
        self.flags = ['11']

    def test_unmatched_history_stays_in_report(self):
        result = report_summary(self.w, self.crews, self.flags)
        self.assertEqual(result['national']['primaryChange'], -5)
        self.assertEqual(result['coverage']['crewLinkedTotals']['primaryYoY'], -1)
        self.assertEqual(result['coverage']['unmappedPriorPrimaryYouth'], 6)

    def test_old_crew_totals_cannot_replace_report_totals(self):
        result = report_summary(self.w, self.crews, self.flags)
        result['national']['primaryChange'] = -1
        with self.assertRaises(ValueError):
            validate_report_summary(self.w, self.crews, self.flags, result)

    def test_saved_dashboard_and_raw_report_must_agree(self):
        for cell in ['E3', 'E4']:
            with self.subTest(cell=cell):
                original = self.w['Dashboard'][cell].value
                self.w['Dashboard'][cell] = 8
                with self.assertRaises(ValueError): report_summary(self.w, self.crews, self.flags)
                self.w['Dashboard'][cell] = original

    def test_missing_saved_summary_is_not_zero(self):
        self.w['Dashboard']['E4'] = None
        with self.assertRaises(ValueError): report_summary(self.w, self.crews, self.flags)

    def test_nonzero_coming_measurements_stop_build(self):
        self.w['Renewal']['B3'] = 2
        with self.assertRaises(ValueError): report_summary(self.w, self.crews, self.flags)

    def test_zero_baseline_has_no_percentage(self):
        for row in [2, 3]: self.w['Primary_Youth'].cell(row, 3, 0)
        for row in [3, 4]:
            self.w['Dashboard'].cell(row, 6, 0)
            self.w['Dashboard'].cell(row, 7, 10)
        self.assertIsNone(report_summary(self.w, self.crews, self.flags)['national']['primaryChangePercent'])


if __name__ == '__main__': unittest.main()

"""Missing caches are different from genuine saved empty-string results."""
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from workbook_cache import validate_saved_results
from refresh_data import rows_by_header, yes


class WorkbookCacheTests(unittest.TestCase):
    def check(self, field, cache=None, cell_type=None, remove_cache=False):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'synthetic.xlsx'
            w = openpyxl.Workbook()
            w.active.title = 'Dashboard'
            for name in ['Crews', 'Primary_Youth', 'Renewal']:
                w.create_sheet(name)
            sheet = w.create_sheet('UnitMetric')
            sheet.append([field])
            sheet.append(['=1'])
            w.save(source)
            ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            with zipfile.ZipFile(source) as archive:
                files = {name: archive.read(name) for name in archive.namelist()}
            root = ET.fromstring(files['xl/worksheets/sheet5.xml'])
            cell = root.find('.//m:c[@r="A2"]', ns)
            if cell_type:
                cell.set('t', cell_type)
            saved = cell.find('m:v', ns)
            if remove_cache:
                cell.remove(saved)
            else:
                saved.text = cache
            files['xl/worksheets/sheet5.xml'] = ET.tostring(root)
            with zipfile.ZipFile(source, 'w') as archive:
                for name, content in files.items():
                    archive.writestr(name, content)
            cached = openpyxl.load_workbook(source, data_only=True, read_only=True)
            validate_saved_results(source, cached)
            cached.close()

    def test_missing_formula_caches_stop_each_indicator_family(self):
        for field in ['Trained', 'Growth', 'UnitMetric', 'Officers Trained', 'Retention']:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'no usable saved result'):
                self.check(field)

    def test_saved_empty_string_and_numeric_zero_are_valid(self):
        self.check('Growth', cell_type='str')
        self.check('Retention', cache='0')
        with self.assertRaisesRegex(ValueError, 'no usable saved result'):
            self.check('Growth', cell_type='str', remove_cache=True)

    def test_excel_error_cache_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Excel error'):
            self.check('Retention', cache='#DIV/0!', cell_type='e')

    def test_ambiguous_headers_and_invalid_flag_types_fail(self):
        w = openpyxl.Workbook()
        w.active.append(['Growth', ' Growth '])
        with self.assertRaisesRegex(ValueError, 'duplicate headers'):
            rows_by_header(w, w.active.title)
        for value in [0, True, '2026-01-01', 'unknown']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                yes(value)
        self.assertIs(yes(' YES '), True)
        self.assertIs(yes('No'), False)
        self.assertIsNone(yes('   '))

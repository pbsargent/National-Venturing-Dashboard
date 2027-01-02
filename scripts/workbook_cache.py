"""Reject Excel errors and absent formula caches in consumed source cells."""
import posixpath
import xml.etree.ElementTree as ET
import zipfile

from openpyxl.utils import get_column_letter


FIELDS = {
    'Crews': {'Unit_ID', 'CST', 'Council', 'District', 'Crew', 'Renewal', 'Total Youth',
              'Total Adults', 'Crew Name', 'Primary Youth', 'Primary YOY', 'Primary to YE',
              'Unit Metric', 'Renewal Status', 'Coming'},
    'UnitMetric': {'UnitID', 'CST', 'Total Youth', 'UnitMetric', 'Trained', 'Size', 'Growth',
                   'Youth Leadership', 'Outdoor', 'UL Trained', 'CC Trained',
                   'Officers Trained', 'Retention'},
    'Primary_Youth': {'CST', 'Youth', 'Last_Yr', 'UnitID'},
    'Renewal': {'CST', 'Total Adults', 'Unit_ID'},
}


def validate_saved_results(source, workbook):
    ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    watched = {}
    for name, fields in FIELDS.items():
        headers = next(workbook[name].iter_rows(min_row=1, max_row=1, values_only=True), ())
        watched[name] = {get_column_letter(i) for i, value in enumerate(headers, 1)
                         if value is not None and ' '.join(str(value).split()) in fields}
    dashboard = {'B2', 'F2'}
    for cells in workbook['Dashboard'].iter_rows(min_row=3, max_col=1):
        cell = cells[0]
        if str(cell.value) == 'Total' or str(cell.value).isdigit():
            dashboard.update(f'{column}{cell.row}' for column in 'BCDEFG')
    with zipfile.ZipFile(source) as archive:
        book = ET.fromstring(archive.read('xl/workbook.xml'))
        relationships = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
        targets = {r.attrib['Id']: r.attrib['Target'] for r in relationships}
        for sheet in book.find('m:sheets', ns):
            name = sheet.attrib['name']
            if name not in watched and name != 'Dashboard':
                continue
            rid = sheet.attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id']
            target = targets[rid]
            target = target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/' + target)
            root = ET.fromstring(archive.read(target))
            for cell in root.findall('.//m:c', ns):
                coordinate = cell.attrib['r']
                column = coordinate.rstrip('0123456789')
                consumed = coordinate in dashboard if name == 'Dashboard' else (
                    column in watched[name] and int(coordinate[len(column):]) > 1)
                if not consumed:
                    continue
                if cell.attrib.get('t') == 'e':
                    raise ValueError(f'{name}!{coordinate} contains an Excel error')
                if cell.find('m:f', ns) is not None:
                    saved = cell.find('m:v', ns)
                    if saved is None or (saved.text is None and cell.attrib.get('t') != 'str'):
                        raise ValueError(f'{name}!{coordinate} formula has no usable saved result')
